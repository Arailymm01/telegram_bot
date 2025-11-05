import asyncio
import logging
import requests
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove, BotCommand
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, ContextTypes, filters
)

# === ТВОИ ДАННЫЕ ===
BOT_TOKEN = "8543493949:AAG3YWqZb1Tesj1XYjaR8Wsx2Hh8qp4QBhk"
APPS_SCRIPT_URL = "https://script.google.com/macros/s/AKfycbzMQTRBIckwcrrmyqaviqH_zoyNRkx2fpaTTfTVTQJyMUWR5THy5rVu0bxwvDrsU-x7/exec"
# ====================

logging.basicConfig(format="%(asctime)s [%(levelname)s] %(name)s: %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.INFO)  # оставить только полезные логи бота
log = logging.getLogger("capedu-bot")

# Кнопки
BTN_NEW = "➕ Новая запись"
BTN_ACADEM = "Академ. отдел"
BTN_SALES  = "Отдел продаж"
BTN_CANCEL = "❌ Отмена"

# Состояния
DATE, DEPT, FIO, AMOUNT, REASON, CONFIRM = range(6)


# ---------- Главное меню ----------
async def show_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[BTN_NEW]]
    await update.message.reply_text(
        "Выберите действие:",
        reply_markup=ReplyKeyboardMarkup(kb, resize_keyboard=True)
    )

# Запуск новой записи (через /new или кнопку)
async def start_new(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📅 Введите дату (например: 05.11.2025):",
        reply_markup=ReplyKeyboardRemove()
    )
    return DATE


# ---------- Дата → выбор отдела кнопками ----------
async def got_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["Дата"] = update.message.text.strip()

    kb = [[BTN_ACADEM, BTN_SALES], [BTN_CANCEL]]
    await update.message.reply_text(
        "🏢 Выберите отдел:",
        reply_markup=ReplyKeyboardMarkup(kb, resize_keyboard=True)
    )
    return DEPT

async def got_dept(update: Update, context: ContextTypes.DEFAULT_TYPE):
    dep = update.message.text.strip()
    if dep not in (BTN_ACADEM, BTN_SALES):
        await update.message.reply_text("Пожалуйста, выберите отдел кнопкой ниже.")
        return DEPT

    context.user_data["Отдел"] = dep
    await update.message.reply_text("👤 Введите ФИО полностью:", reply_markup=ReplyKeyboardRemove())
    return FIO


# ---------- Остальной сбор ----------
async def ask_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["ФИО"] = update.message.text.strip()
    await update.message.reply_text("💰 Введите сумму аванса (число):")
    return AMOUNT

async def ask_reason(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["Сумма"] = update.message.text.strip()
    await update.message.reply_text("📝 Введите причину:")
    return REASON

async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["Причина"] = update.message.text.strip()
    d = context.user_data
    text = (
        "Проверьте данные перед отправкой:\n"
        f"📅 Дата: {d['Дата']}\n"
        f"🏢 Отдел: {d['Отдел']}\n"
        f"👤 ФИО: {d['ФИО']}\n"
        f"💰 Сумма: {d['Сумма']}\n"
        f"📝 Причина: {d['Причина']}\n\n"
        "Отправить эти данные? (Да / Нет)"
    )
    await update.message.reply_text(text)
    return CONFIRM

async def save(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text.strip().lower() != "да":
        await update.message.reply_text("❌ Отменено.", reply_markup=ReplyKeyboardRemove())
        await show_menu(update, context)
        return ConversationHandler.END

    d = context.user_data
    payload = {
        "date": d["Дата"],
        "department": d["Отдел"],
        "fullname": d["ФИО"],
        "amount": d["Сумма"],
        "reason": d["Причина"]
    }

    try:
        r = requests.post(APPS_SCRIPT_URL, json=payload, timeout=15)
        if r.ok and r.text.upper().startswith("OK"):
            await update.message.reply_text("✅ Успешно записано в таблицу!")
        else:
            await update.message.reply_text(f"⚠️ Ответ скрипта: {r.status_code} {r.text}")
            log.warning("Script response: %s %s", r.status_code, r.text)
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка соединения: {e}")
        log.exception("Send error")

    await show_menu(update, context)
    return ConversationHandler.END


# ---------- Отмена ----------
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Отменено.", reply_markup=ReplyKeyboardRemove())
    await show_menu(update, context)
    return ConversationHandler.END


# ---------- Пост-инициализация ----------
async def post_init(app: Application):
    try:
        await app.bot.delete_webhook(drop_pending_updates=True)
    except Exception:
        pass
    # Меню команд в Telegram
    await app.bot.set_my_commands([
        BotCommand("start", "Главное меню"),
        BotCommand("new",   "Новая запись"),
        BotCommand("cancel","Отмена ввода")
    ])


# ---------- Асинхронный запуск (устойчиво на Python 3.14) ----------
async def amain():
    app = Application.builder().token(BOT_TOKEN).build()
    app.post_init = post_init

    # Главное меню
    app.add_handler(CommandHandler("start", show_menu))

    # Диалог «Новая запись»
    conv = ConversationHandler(
        entry_points=[
            CommandHandler("new", start_new),
            MessageHandler(filters.TEXT & filters.Regex(f"^{BTN_NEW}$"), start_new),
        ],
        states={
            DATE:   [MessageHandler(filters.TEXT & ~filters.COMMAND, got_date)],
            DEPT:   [MessageHandler(filters.TEXT & ~filters.COMMAND, got_dept)],
            FIO:    [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_amount)],
            AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_reason)],
            REASON: [MessageHandler(filters.TEXT & ~filters.COMMAND, confirm)],
            CONFIRM:[MessageHandler(filters.TEXT & ~filters.COMMAND, save)],
        },
        fallbacks=[
            CommandHandler("cancel", cancel),
            MessageHandler(filters.TEXT & filters.Regex(f"^{BTN_CANCEL}$"), cancel)
        ],
        allow_reentry=True
    )
    app.add_handler(conv)

    logging.info("Starting polling...")
    await app.initialize()
    await app.start()
    await app.updater.start_polling()

    try:
        await asyncio.Event().wait()
    finally:
        await app.updater.stop()
        await app.stop()
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(amain())
