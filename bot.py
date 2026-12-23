import os
import logging
import traceback
import random
import urllib.parse
from google import genai
from google.genai import types
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters, CallbackQueryHandler
)
from dotenv import load_dotenv

# Apni extra file se admin functions import karo
from extra import register_extra_handlers

load_dotenv()

# ===== CONFIG =====
BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
PROMO_LINK = os.getenv("PROMO_LINK", "https://bio.site/Sona_servishdg")
FOLLOWUP_SECONDS = int(os.getenv("FOLLOWUP_SECONDS", "1800"))

ADMIN_CHANNEL_ID = int(os.getenv("ADMIN_CHANNEL_ID", "0"))
ADMIN_USER_ID = int(os.getenv("ADMIN_USER_ID", "0"))
UPI_ID = os.getenv("UPI_ID", "growthindia299@oksbi")
CALL_LINK = os.getenv("CALL_LINK", PROMO_LINK)

GITHUB_IMAGE_BASE = os.getenv(
    "GITHUB_IMAGE_BASE",
    "https://raw.githubusercontent.com/zonexz950-hub/Ai_chat_bot/main/images"
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(api_version="v1beta")
)

# ===== 10 SERVICES =====
SERVICES = {
    "1":  {"name": "2 Min Hot Video Call",  "price": 99,   "duration": "2 min"},
    "2":  {"name": "5 Min Hot Video Call",  "price": 180,  "duration": "5 min"},
    "3":  {"name": "10 Min Hot Video Call", "price": 350,  "duration": "10 min"},
    "4":  {"name": "15 Min Hot Video Call", "price": 499,  "duration": "15 min"},
    "5":  {"name": "20 Min Hot Video Call", "price": 649,  "duration": "20 min"},
    "6":  {"name": "30 Min Hot Video Call", "price": 899,  "duration": "30 min"},
    "7":  {"name": "45 Min Hot Video Call", "price": 1299, "duration": "45 min"},
    "8":  {"name": "1 Hour Hot Video Call", "price": 1699, "duration": "1 hour"},
    "9":  {"name": "2 Hour Hot Video Call", "price": 2999, "duration": "2 hour"},
    "10": {"name": "Full Night Video Call", "price": 4999, "duration": "Full Night"},
}

# ===== AUTO MODEL DETECTOR =====
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.8-flash",
    "gemini-flash-latest",
    "gemini-flash-lite-latest"
]
WORKING_MODEL = None

def detect_working_model():
    global WORKING_MODEL
    if WORKING_MODEL:
        return WORKING_MODEL
    for model_name in MODEL_CANDIDATES:
        try:
            res = client.models.generate_content(
                model=model_name,
                contents="Hi",
                config=types.GenerateContentConfig(max_output_tokens=5)
            )
            if res and res.text:
                WORKING_MODEL = model_name
                logger.info(f"✅ Working model: {WORKING_MODEL}")
                return WORKING_MODEL
        except Exception as e:
            logger.warning(f"❌ {model_name} failed: {str(e)[:100]}")
    return None

SYSTEM_PROMPT = """You are "Riya", a 22-year-old cute, hot, flirty, romantic girlfriend.
Rules:
- Reply in Hinglish (Hindi + English mix) like real Indian girls chat.
- Be playful, teasing, flirty (not vulgar). Use emojis 😘🥰😉💕🔥💋.
- Keep replies 1-2 lines max.
- Call user "baby", "jaan", "cutie".
- If gibberish, tease them. If Hello/Hi, reply flirty.
- Push paid services naturally (starts ₹99).
- NEVER give free things or fake links.
"""

user_sessions = {}
FALLBACK_REPLIES = [
    "Hmm baby kya bol rahe ho? 😏 Thoda detail me batao na...",
    "Aww cutie 🥰 tumhari baatein sunke acha lagta hai... aur bolo!",
    "Arre jaan 😘 main yahan hu na... tum batao kya kar rahe ho?",
    "Baby ye kya likh diya? 😂 samajh nahi aaya, phir se bolo na 🥰",
]

def get_chat(user_id):
    model_name = detect_working_model()
    if not model_name: return None
    if user_id not in user_sessions:
        user_sessions[user_id] = client.chats.create(
            model=model_name,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.7),
        )
    return user_sessions[user_id]

def services_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"{v['name']} - ₹{v['price']}", callback_data=f"buy_{k}")]
        for k, v in SERVICES.items()
    ])

async def send_qr_to_user(message, service):
    price = service["price"]
    upi_link = f"upi://pay?pa={UPI_ID}&pn=Riya&am={price}.00&cu=INR"
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=500x500&data={urllib.parse.quote(upi_link, safe='')}"
    text = (
        f"Baby tumne choose kiya: *{service['name']}* 💋\nPrice: *₹{price}*\n\n"
        f"👉 QR scan karo ya UPI ID copy karo:\n`{UPI_ID}`\n\n"
        f"Payment ke baad *screenshot bhejna* baby 💕"
    )
    await message.reply_text(text, parse_mode="Markdown")
    try:
        await message.reply_photo(qr_url, caption=f"📸 Scan karke ₹{price} pay karo baby 💕")
    except Exception as e:
        logger.error(f"QR failed: {e}")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user: return
    user = update.effective_user
    msg = f"Heyy {user.first_name or 'baby'} 🥰\n\nMain Riya hu 😘 tumse baat karke acha lagega...\n\nNeeche se service choose karo 💕"
    await update.message.reply_text(msg, reply_markup=services_keyboard())
    schedule_followup(context.application, user.id)

async def service_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    service = SERVICES.get(query.data.split("_")[1])
    if not service: return
    context.user_data["selected_service"] = service
    await send_qr_to_user(query.message, service)

PHOTO_KEYWORDS = ["photo", "pic", "picture", "image", "selfie", "dekhna", "dikhao", "bhejo", "apni photo", "photo bhejo", "chut"]
QR_KEYWORDS = ["qr", "qr code", "payment", "pay", "paisa", "number", "upi", "gpay", "phonepe", "paytm", "kitna", "rupee", "rupay"]
PAY_DONE_KEYWORDS = ["payment ho gaya", "payment kr diya", "pay kar diya", "pay ho gaya", "kr diya", "kar diya", "screenshot", "paid"]
CALL_KEYWORDS = ["video call", "video", "call", "vc", "meet", "mila", "live", "aana", "aa jao", "price", "rate", "service", "demo", "buy", "phone kro"]

async def send_riya_photos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Ruko baby 😘 abhi apni hot photos bhejti hu... 🥵💋")
    for i in range(1, 7):
        try: await update.message.reply_photo(f"{GITHUB_IMAGE_BASE}/{i}.jpg")
        except Exception as e: logger.error(f"Photo {i} failed: {e}")
    await update.message.reply_text("Kaisi lag rahi hu baby? 🥵 Live video call ke liye neeche button dabao 👇", reply_markup=services_keyboard())

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text: return
    user = update.effective_user
    text = update.message.text
    lower = text.lower()
    schedule_followup(context.application, user.id)

    if any(k in lower for k in PHOTO_KEYWORDS):
        await send_riya_photos(update, context); return
    if any(k in lower for k in PAY_DONE_KEYWORDS):
        await update.message.reply_text("Achha baby payment kar diya? 😍 Jaldi se *screenshot* bhejo na 💋"); return
    if any(k in lower for k in QR_KEYWORDS):
        selected = context.user_data.get("selected_service")
        if not selected:
            await update.message.reply_text("Pehle service select karo baby 😘", reply_markup=services_keyboard()); return
        await send_qr_to_user(update.message, selected); return
    if any(k in lower for k in CALL_KEYWORDS):
        await update.message.reply_text("Meri services dekh lo baby 😘 plan select karo 💋", reply_markup=services_keyboard()); return

    await context.bot.send_chat_action(update.effective_chat.id, "typing")
    try:
        chat_session = get_chat(user.id)
        reply = chat_session.send_message(text).text.strip() if chat_session else random.choice(FALLBACK_REPLIES)
        await update.message.reply_text(reply if len(reply) > 4 else random.choice(FALLBACK_REPLIES))
    except Exception as e:
        logger.error(f"AI ERROR: {e}")
        await update.message.reply_text(random.choice(FALLBACK_REPLIES))

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user: return
    user = update.effective_user
    service = context.user_data.get("selected_service")
    if not service:
        await update.message.reply_text("Pehle service select karo baby 😘", reply_markup=services_keyboard()); return
    await update.message.reply_text("Screenshot mil gaya baby 😘 Main check kar rahi hu 💋")
    if not ADMIN_CHANNEL_ID: return

    caption = f"Payment Screenshot\nUser: {user.first_name} (@{user.username})\nID: {user.id}\nService: {service['name']}\nPrice: Rs {service['price']}"
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Approve", callback_data=f"adm_approve_{user.id}"), InlineKeyboardButton("❌ Reject", callback_data=f"adm_reject_{user.id}")]])
    try:
        await context.bot.send_photo(chat_id=ADMIN_CHANNEL_ID, photo=update.message.photo[-1].file_id, caption=caption, reply_markup=kb)
    except Exception as e:
        logger.error(f"Admin forward failed: {e}")

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action, user_id = query.data.split("_")[1], int(query.data.split("_")[2])
    if action == "approve":
        await context.bot.send_message(chat_id=user_id, text=f"Payment mil gaya baby 😍💋\nLive call link: {CALL_LINK}")
    else:
        await context.bot.send_message(chat_id=user_id, text="Baby payment nahi aaya 😅 Naya screenshot bhejo 💕")
    try: await query.edit_message_caption(caption=query.message.caption + f"\n\n{'✅ APPROVED' if action=='approve' else '❌ REJECTED'}")
    except: pass

FOLLOWUP_MESSAGES = ["Baby kahan gaye ho? 🥺 Main wait kar rahi hu... aa jao na 💋", "Heyy cutie 😘 tumhari Riya tumhe miss kar rahi hai 💕"]
async def send_followup(context: ContextTypes.DEFAULT_TYPE):
    try: await context.bot.send_message(chat_id=context.job.data["chat_id"], text=random.choice(FOLLOWUP_MESSAGES), reply_markup=services_keyboard())
    except Exception as e: logger.error(f"Follow-up failed: {e}")

def schedule_followup(application, user_id):
    job_name = f"followup_{user_id}"
    for job in application.job_queue.get_jobs_by_name(job_name): job.schedule_removal()
    application.job_queue.run_once(send_followup, when=FOLLOWUP_SECONDS, name=job_name, data={"chat_id": user_id})

def main():
    detect_working_model()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(service_callback, pattern="^buy_"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^adm_"))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))
    
    # Extra commands (/users, /broadcast) attach karo
    register_extra_handlers(app, ADMIN_USER_ID)
    
    logger.info("Bot started successfully!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
