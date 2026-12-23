import os
import logging
import traceback
import random
import urllib.parse
import sqlite3
import asyncio
from google import genai
from google.genai import types
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters, CallbackQueryHandler
)
from dotenv import load_dotenv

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

# ===== USER DATABASE =====
conn = sqlite3.connect("users.db", check_same_thread=False)
cursor = conn.cursor()
cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        first_name TEXT,
        username TEXT
    )
""")
conn.commit()

def save_user(user):
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO users (user_id, first_name, username) VALUES (?, ?, ?)",
            (user.id, user.first_name or "Unknown", user.username or "no_username")
        )
        conn.commit()
    except Exception as e:
        logger.error(f"DB save error: {e}")

def get_all_users():
    cursor.execute("SELECT user_id, first_name, username FROM users")
    return cursor.fetchall()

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
    logger.info("🔍 Testing Gemini models...")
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
    logger.error("⚠️ Koi model kaam nahi kar raha!")
    return None

# ===== AI PERSONA =====
SYSTEM_PROMPT = """You are "Riya", a 22-year-old cute, hot, flirty, romantic girlfriend.
Rules:
- Reply in Hinglish (Hindi + English mix) like real Indian girls chat.
- Be playful, teasing, flirty (not vulgar).
- Use emojis naturally 😘🥰😉💕🔥💋.
- Keep replies 1-2 lines max, like WhatsApp.
- Call user "baby", "jaan", "cutie".
- If user sends gibberish or random letters, playfully tease them.
- If user says Hello/Hi, reply flirty.
- NEVER give boring one-word replies. Always add a question or flirty line.
- NATURALLY push paid services (video call starts ₹99).
- If user asks photos, say you're sending hot pics.
- If user asks video call/demo/QR/payment, give service menu.
- NEVER give anything free.
- NEVER generate any links/URLs.
"""

user_sessions = {}

FALLBACK_REPLIES = [
    "Hmm baby kya bol rahe ho? 😏 Thoda detail me batao na...",
    "Aww cutie 🥰 tumhari baatein sunke acha lagta hai... aur bolo!",
    "Arre jaan 😘 main yahan hu na... tum batao kya kar rahe ho?",
    "Baby tum bohot cute ho yaar 😉 aise hi baat karte raho na...",
    "Hmm... sach batao, meri yaad aa rahi thi kya? 🥺💕",
    "Baby ye kya likh diya? 😂 samajh nahi aaya, phir se bolo na 🥰",
    "Aise chhote message mat bhejo na baby 😜 kuch aur baat karo!",
]

def get_chat(user_id):
    model_name = detect_working_model()
    if not model_name:
        return None
    if user_id not in user_sessions:
        user_sessions[user_id] = client.chats.create(
            model=model_name,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.7,
            ),
        )
    return user_sessions[user_id]

def services_keyboard():
    buttons = []
    for key, val in SERVICES.items():
        buttons.append([
            InlineKeyboardButton(
                f"{val['name']} - ₹{val['price']}",
                callback_data=f"buy_{key}"
            )
        ])
    return InlineKeyboardMarkup(buttons)

# ===== QR SEND HELPER =====
async def send_qr_to_user(message, service):
    price = service["price"]
    upi_link = f"upi://pay?pa={UPI_ID}&pn=Riya&am={price}.00&cu=INR"
    encoded_upi = urllib.parse.quote(upi_link, safe="")
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=500x500&margin=10&data={encoded_upi}"

    text = (
        f"Baby tumne choose kiya: *{service['name']}* 💋\n"
        f"Price: *₹{price}*\n\n"
        f"👉 Neeche QR scan karo (ya gallery me save karke UPI app se scan karo)\n"
        f"👉 Ya UPI ID copy karke pay karo:\n"
        f"`{UPI_ID}`\n\n"
        f"⚠️ Amount *₹{price}* automatic set ho jayega, bas PIN daalna 😘\n\n"
        f"Payment ke baad *screenshot bhejna* baby 💕"
    )
    await message.reply_text(text, parse_mode="Markdown")

    try:
        await message.reply_photo(
            qr_url,
            caption=f"📸 Scan karke ₹{price} pay karo baby 💕"
        )
    except Exception as e:
        logger.error(f"QR send failed: {e}")
        await message.reply_text(
            f"QR load nahi hua, UPI ID `{UPI_ID}` par ₹{price} pay kar do baby 💋",
            parse_mode="Markdown"
        )

# ===== HANDLERS =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    user = update.effective_user
    save_user(user)

    first_name = user.first_name or "baby"
    msg = (
        f"Heyy {first_name} 🥰\n\n"
        f"Main Riya hu 😘 tumse baat karke acha lagega...\n\n"
        f"Meri services dekhna chahoge? 🎁👇\n"
        f"Hot video call ke liye neeche button dabao 💕"
    )
    await update.message.reply_text(msg, reply_markup=services_keyboard())
    schedule_followup(context.application, user.id)

async def service_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split("_")[1]
    service = SERVICES.get(data)
    if not service:
        return

    context.user_data["selected_service"] = service
    await send_qr_to_user(query.message, service)

# ===== PHOTO REQUEST =====
PHOTO_KEYWORDS = [
    "photo", "pic", "picture", "image", "selfie",
    "dekhna", "dikhao", "bhejo", "apni photo", "photo bhejo", "chut"
]

async def send_riya_photos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Ruko baby 😘 abhi apni hot photos bhejti hu... 🥵💋"
    )
    for i in range(1, 7):
        photo_url = f"{GITHUB_IMAGE_BASE}/{i}.jpg"
        try:
            await update.message.reply_photo(photo_url)
        except Exception as e:
            logger.error(f"Photo {i} failed: {e}")

    msg = (
        "Kaisi lag rahi hu baby? 🥵💋 Thik hai na?\n\n"
        "Aur bhi kuch chahiye to meri services buy karlo 😘\n"
        "Live video call ke liye neeche button dabao 👇"
    )
    await update.message.reply_text(msg, reply_markup=services_keyboard())

# ===== KEYWORDS =====
QR_KEYWORDS = ["qr", "qr code", "qrcode", "payment", "pay", "paisa", "paise", "number", "upi", "gpay", "phonepe", "paytm", "kitna", "rupee", "rupay"]
PAY_DONE_KEYWORDS = ["payment ho gaya", "payment kr diya", "payment kar diya", "pay kar diya", "pay ho gaya", "kr diya", "kar diya", "ho gaya payment", "screenshot", "paid"]
CALL_KEYWORDS = ["video call", "video", "call", "vc", "meet", "mila", "milna", "live", "aana", "aa jao", "price", "rate", "service", "demo", "buy", "phone kro", "phone kar", "call kro"]

def is_gibberish(text):
    t = text.strip().lower()
    if " " in t: return False
    if len(t) < 2 or len(t) > 10: return False
    vowels = sum(1 for c in t if c in "aeiou")
    if vowels == 0 and len(t) >= 3: return True
    if len(set(t)) <= 2 and len(t) >= 4: return True
    return False

async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user = update.effective_user
    save_user(user)

    text = update.message.text
    lower = text.lower()

    schedule_followup(context.application, user.id)

    if is_gibberish(text):
        await update.message.reply_text(
            "Baby ye kya likh diya? 😂 samajh nahi aaya, phir se bolo na 🥰"
        )
        return

    if any(k in lower for k in PHOTO_KEYWORDS):
        await send_riya_photos(update, context)
        return

    if any(k in lower for k in PAY_DONE_KEYWORDS):
        await update.message.reply_text(
            "Achha baby payment kar diya? 😍 Jaldi se *payment ka screenshot* bhejo na, main check karti hu 💋"
        )
        return

    if any(k in lower for k in QR_KEYWORDS):
        selected = context.user_data.get("selected_service")
        if not selected:
            await update.message.reply_text(
                "Pehle service select karo baby 😘 neeche button se plan choose karo 💕",
                reply_markup=services_keyboard()
            )
            return
        await update.message.reply_text("Ruko baby 😘 QR bhej rahi hu...")
        await send_qr_to_user(update.message, selected)
        return

    await context.bot.send_chat_action(update.effective_chat.id, "typing")

    if any(k in lower for k in CALL_KEYWORDS):
        if "demo" in lower:
            msg = "Baby demo free nahi hota 😏 Meri hot photos dekhne ke liye neeche service select karo 💋"
        else:
            msg = "Meri services dekh lo baby 😘 plan select karo aur payment kar do 💋"
        await update.message.reply_text(msg, reply_markup=services_keyboard())
        return

    try:
        chat_session = get_chat(user.id)
        if chat_session:
            response = chat_session.send_message(text)
            reply = response.text.strip()
            if not reply or len(reply) < 4:
                reply = random.choice(FALLBACK_REPLIES)
        else:
            reply = random.choice(FALLBACK_REPLIES)
        await update.message.reply_text(reply)
    except Exception as e:
        logger.error(f"AI ERROR: {e}\n{traceback.format_exc()}")
        await update.message.reply_text(random.choice(FALLBACK_REPLIES))

# ===== SCREENSHOT HANDLER =====
async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return

    user = update.effective_user
    service = context.user_data.get("selected_service")

    if not service:
        await update.message.reply_text(
            "Pehle service select karo baby 😘 neeche button dabao 💕",
            reply_markup=services_keyboard()
        )
        return

    await update.message.reply_text(
        "Screenshot mil gaya baby 😘 Main check kar rahi hu, 1 min ruko 💋"
    )

    if not ADMIN_CHANNEL_ID or ADMIN_CHANNEL_ID == 0:
        logger.error("❌ ADMIN_CHANNEL_ID set nahi hai!")
        await update.message.reply_text("Admin se baat kar rahi hu baby, thoda wait karo 😅")
        return

    caption = (
        f"Payment Screenshot\n\n"
        f"User: {user.first_name} (@{user.username or 'no_username'})\n"
        f"User ID: {user.id}\n"
        f"Service: {service['name']}\n"
        f"Duration: {service['duration']}\n"
        f"Price: Rs {service['price']}\n\n"
        f"Approve ya Reject karo neeche buttons se"
    )
    admin_kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Approve", callback_data=f"adm_approve_{user.id}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"adm_reject_{user.id}")
        ]
    ])

    try:
        file_id = update.message.photo[-1].file_id
        await context.bot.send_photo(
            chat_id=ADMIN_CHANNEL_ID,
            photo=file_id,
            caption=caption,
            reply_markup=admin_kb
        )
        logger.info(f"✅ Screenshot forwarded to {ADMIN_CHANNEL_ID}")
    except Exception as e:
        logger.error(f"❌ Admin forward failed: {e}")
        await update.message.reply_text(
            "Screenshot admin tak nahi pahuncha 😅 Thoda wait karo baby."
        )

# ===== ADMIN INLINE BUTTON HANDLER =====
async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    action = parts[1]
    user_id = int(parts[2])

    if action == "approve":
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"Payment mil gaya baby 😍💋\n\n"
                    f"Ab tum ready ho? Live call ke liye yahan aao 👇\n"
                    f"Link: {CALL_LINK}\n\n"
                    f"Main wait kar rahi hu 🥰"
                )
            )
            try:
                await query.edit_message_caption(
                    caption=query.message.caption + "\n\n✅ APPROVED"
                )
            except Exception:
                pass
            logger.info(f"✅ Approved user {user_id}")
        except Exception as e:
            logger.error(f"Approve error: {e}")

    elif action == "reject":
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="Baby payment abhi tak nahi aaya 😅 Ek baar check karo aur naya screenshot bhejo 💕"
            )
            try:
                await query.edit_message_caption(
                    caption=query.message.caption + "\n\n❌ REJECTED"
                )
            except Exception:
                pass
            logger.info(f"❌ Rejected user {user_id}")
        except Exception as e:
            logger.error(f"Reject error: {e}")

# ===== ADMIN MANUAL COMMANDS =====
async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /approve <user_id>")
        return
    user_id = int(context.args[0])
    await context.bot.send_message(
        chat_id=user_id,
        text=f"Payment mil gaya baby 😍💋\nLive call link: {CALL_LINK}"
    )
    await update.message.reply_text(f"✅ Approved user {user_id}")

async def reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /reject <user_id>")
        return
    user_id = int(context.args[0])
    await context.bot.send_message(
        chat_id=user_id,
        text="Baby payment abhi tak nahi aaya 😅 Naya screenshot bhejo 💕"
    )
    await update.message.reply_text(f"❌ Rejected user {user_id}")

# ===== ADMIN: USERS & BROADCAST =====
async def users_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_USER_ID != 0 and update.effective_user.id != ADMIN_USER_ID:
        return
    users = get_all_users()
    total = len(users)
    if total == 0:
        await update.message.reply_text("Abhi tak koi user ne start nahi kiya.")
        return
    text = f"👥 Total Users: {total}\n\n"
    for i, (uid, fname, uname) in enumerate(users[:50], 1):
        text += f"{i}. {fname} | @{uname} | `{uid}`\n"
    if total > 50:
        text += f"\n... aur {total - 50} users"
    await update.message.reply_text(text, parse_mode="Markdown")

async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if ADMIN_USER_ID != 0 and update.effective_user.id != ADMIN_USER_ID:
        return
    if context.args:
        msg_text = " ".join(context.args)
        users = get_all_users()
        await update.message.reply_text(f"📤 Broadcasting to {len(users)} users...")
        sent, failed = 0, 0
        for uid, _, _ in users:
            try:
                await context.bot.send_message(chat_id=uid, text=msg_text)
                sent += 1
                await asyncio.sleep(0.5)
            except Exception:
                failed += 1
        await update.message.reply_text(f"✅ Sent: {sent} | ❌ Failed: {failed}")
    else:
        await update.message.reply_text(
            "Usage: `/broadcast <message>`\nExample: `/broadcast Meri nayi service aayi hai!`",
            parse_mode="Markdown"
        )

# ===== FOLLOW-UP =====
FOLLOWUP_MESSAGES = [
    "Baby kahan gaye ho? 🥺 Main yahan akeli wait kar rahi hu... aa jao na 💋",
    "Heyy cutie 😘 tumhari Riya tumhe miss kar rahi hai... ek baar aa jao na 💕",
    "Baby so gaye kya? 😏 Main live hu yahan, aa ke baat karo na 🥰",
    "Jaan kahan ho? 🥺 Sirf tumhara wait kar rahi hu... aa jao website pe 💋",
    "Cutie 🥰 tumne message nahi kiya... main tumhe bohot miss kar rahi hu 💕",
]

async def send_followup(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    try:
        await context.bot.send_message(
            chat_id=job.data["chat_id"],
            text=random.choice(FOLLOWUP_MESSAGES),
            reply_markup=services_keyboard()
        )
    except Exception as e:
        logger.error(f"Follow-up failed: {e}")

def schedule_followup(application, user_id):
    job_name = f"followup_{user_id}"
    for job in application.job_queue.get_jobs_by_name(job_name):
        job.schedule_removal()
    application.job_queue.run_once(
        send_followup,
        when=FOLLOWUP_SECONDS,
        name=job_name,
        data={"chat_id": user_id}
    )

# ===== MAIN =====
def main():
    logger.info(f"ADMIN_CHANNEL_ID loaded: {ADMIN_CHANNEL_ID}")
    logger.info(f"ADMIN_USER_ID loaded: {ADMIN_USER_ID}")
    if ADMIN_CHANNEL_ID == 0:
        logger.error("🚨 ADMIN_CHANNEL_ID set nahi hai!")
    detect_working_model()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("reject", reject))
    app.add_handler(CommandHandler("users", users_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CallbackQueryHandler(service_callback, pattern="^buy_"))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^adm_"))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))

    logger.info("Bot started successfully!")
    app.run_polling(allowed_updates=Update.All_TYPES)

if__name__=="__main__":
main{}
