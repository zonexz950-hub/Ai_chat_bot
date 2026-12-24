import sqlite3
import asyncio
import logging
from telegram.ext import CommandHandler
from telegram import Update
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)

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
        logger.error(f"Save user error: {e}")

def get_all_users():
    cursor.execute("SELECT user_id, first_name, username FROM users")
    return cursor.fetchall()

def register_extra_handlers(app, admin_id):
    async def users_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if admin_id and update.effective_user.id != admin_id:
            return
        users = get_all_users()
        if not users:
            await update.message.reply_text("Koi user nahi hai abhi.")
            return
        text = f"👥 Total Users: {len(users)}\n\n"
        for i, (uid, fname, uname) in enumerate(users[:50], 1):
            text += f"{i}. {fname} | @{uname} | {uid}\n"
        if len(users) > 50:
            text += f"\n... aur {len(users) - 50} users"
        await update.message.reply_text(text)

    async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if admin_id and update.effective_user.id != admin_id:
            return
        if not context.args:
            await update.message.reply_text("Usage: /broadcast <message>")
            return
        msg = " ".join(context.args)
        users = get_all_users()
        await update.message.reply_text(f"📤 Broadcasting to {len(users)} users...")
        sent = 0
        failed = 0
        for uid, _, _ in users:
            try:
                await context.bot.send_message(chat_id=uid, text=msg)
                sent += 1
                await asyncio.sleep(0.5)
            except Exception:
                failed += 1
        await update.message.reply_text(f"✅ Sent: {sent} | ❌ Failed: {failed}")

    app.add_handler(CommandHandler("users", users_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
