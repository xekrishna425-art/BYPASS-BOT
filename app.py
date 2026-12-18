import os
import re
import sqlite3
import logging
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "9161128680:AAG_t96HHTV18QqXKRLt5LDSx4xWs_ZWaKo").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "9233306228") or "9233306228")
FORCE_CHANNEL = os.getenv("FORCE_CHANNEL", "").strip()  # e.g. @yourchannel
FORCE_CHANNEL_LINK = os.getenv("FORCE_CHANNEL_LINK", "").strip()
DB_FILE = "users.db"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("KRISHNAXE")

URL_RE = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)
TIMEOUT = 15
MAX_URL_LENGTH = 2000

# 10+ common shortener domains recognized for normal redirect resolution.
# Recognition does not mean guaranteed service-specific bypass.
SUPPORTED_HOSTS = {
    "bit.ly", "tinyurl.com", "t.co", "is.gd", "v.gd", "cutt.ly",
    "shorturl.at", "rebrand.ly", "rb.gy", "lnk.to", "linkvertise.com",
    "lootlinks.co", "loot-link.com", " ouo.io".strip(), "shorte.st",
    "adf.ly", "bc.vc", " clk.sh".strip(), " s.id".strip()
}

def init_db():
    with sqlite3.connect(DB_FILE) as con:
        con.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        con.commit()

def add_user(user):
    if not user:
        return
    with sqlite3.connect(DB_FILE) as con:
        con.execute(
            "INSERT OR IGNORE INTO users(user_id, username, first_name) VALUES(?,?,?)",
            (user.id, user.username or "", user.first_name or "")
        )
        con.commit()

def user_count():
    with sqlite3.connect(DB_FILE) as con:
        return con.execute("SELECT COUNT(*) FROM users").fetchone()[0]

def is_admin(user_id):
    return ADMIN_ID and user_id == ADMIN_ID

def valid_url(url):
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and bool(p.netloc) and len(url) <= MAX_URL_LENGTH
    except Exception:
        return False

def host_of(url):
    return (urlparse(url).hostname or "").lower()

def recognized_host(host):
    return any(host == domain or host.endswith("." + domain) for domain in SUPPORTED_HOSTS)

def resolve_url(url):
    if not valid_url(url):
        raise ValueError("Valid http/https URL bhejo.")
    headers = {"User-Agent": "KRISHNAXE-URL-Helper/2.0"}
    with requests.Session() as s:
        r = s.get(url, headers=headers, allow_redirects=True, timeout=TIMEOUT, stream=True)
        final_url, status, hops = r.url, r.status_code, len(r.history)
        r.close()
    return final_url, status, hops

async def subscribed(user_id, context):
    if not FORCE_CHANNEL:
        return True
    try:
        member = await context.bot.get_chat_member(FORCE_CHANNEL, user_id)
        return member.status in ("member", "administrator", "creator")
    except Exception as e:
        logger.warning("Force-sub check failed: %s", e)
        return False

def join_keyboard():
    buttons = []
    if FORCE_CHANNEL_LINK:
        buttons.append([InlineKeyboardButton("📢 Join Channel", url=FORCE_CHANNEL_LINK)])
    buttons.append([InlineKeyboardButton("✅ Joined — Check Again", callback_data="check_join")])
    return InlineKeyboardMarkup(buttons)

async def gate(update, context):
    user = update.effective_user
    add_user(user)
    if await subscribed(user.id, context):
        return True
    await update.effective_message.reply_text(
        "🔒 Bot use karne se pehle hamara channel join karo, phir Check Again dabao.",
        reply_markup=join_keyboard()
    )
    return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await gate(update, context):
        return
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔗 Resolve URL", callback_data="howto"),
         InlineKeyboardButton("📖 Help", callback_data="help")],
        [InlineKeyboardButton("👑 Admin", callback_data="admin_info")]
    ])
    await update.message.reply_text(
        "👑 KRISHNAXE URL BYPASSER PRO PLUS\n\n"
        "Supported public redirects resolve karne ke liye URL bhejo.\n"
        "Command: /bypass https://example.com/link",
        reply_markup=kb
    )

async def help_cmd(update, context):
    if not await gate(update, context):
        return
    await update.message.reply_text(
        "/start - Start bot\n/help - Help\n/bypass URL - Redirect resolve\n"
        "/admin - Admin panel (admin only)\n/stats - Bot stats (admin only)\n/broadcast TEXT - Message all saved users (admin only)\n\n"
        "Shortener domain recognition is not a guaranteed bypass. Login, CAPTCHA, "
        "paywall or access/security protections are not bypassed."
    )

async def process_url(update, url):
    if not valid_url(url):
        await update.message.reply_text("❌ Valid http/https URL bhejo.")
        return
    msg = await update.message.reply_text("⏳ Redirect chain check ho rahi hai...")
    try:
        final_url, status, hops = resolve_url(url)
        host = host_of(url)
        service = "Recognized shortener domain" if recognized_host(host) else "Generic URL"
        await msg.edit_text(
            f"✅ Resolve attempt complete\n\nService: {service}\nHTTP Status: {status}\n"
            f"Redirects followed: {hops}\n\n🔗 Final URL:\n{final_url}",
            disable_web_page_preview=True
        )
    except requests.exceptions.Timeout:
        await msg.edit_text("⌛ Website timeout hui. Baad mein try karo.")
    except requests.exceptions.RequestException:
        await msg.edit_text("❌ Link fetch nahi hua. Site unavailable ya request blocked ho sakti hai.")
    except Exception:
        logger.exception("URL resolve error")
        await msg.edit_text("❌ Error aaya. Link dobara check karo.")

async def bypass_cmd(update, context):
    if not await gate(update, context):
        return
    if not context.args:
        await update.message.reply_text("Use: /bypass https://example.com/link")
        return
    await process_url(update, " ".join(context.args).strip())

async def text_handler(update, context):
    if not await gate(update, context):
        return
    match = URL_RE.search(update.message.text or "")
    if not match:
        await update.message.reply_text("URL bhejo ya /help use karo.")
        return
    await process_url(update, match.group(0).rstrip(".,!?)]}"))

async def admin_cmd(update, context):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Stats", callback_data="admin_stats")],
        [InlineKeyboardButton("📣 Broadcast Help", callback_data="broadcast_help")]
    ])
    await update.message.reply_text(
        f"👑 KRISHNAXE ADMIN PANEL\n\nUsers: {user_count()}\n"
        "Commands: /stats, /broadcast your message",
        reply_markup=kb
    )

async def stats_cmd(update, context):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    await update.message.reply_text(f"📊 BOT STATS\nTotal saved users: {user_count()}")

async def broadcast_cmd(update, context):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Use: /broadcast Your announcement text")
        return
    message = " ".join(context.args)
    with sqlite3.connect(DB_FILE) as con:
        ids = [row[0] for row in con.execute("SELECT user_id FROM users").fetchall()]
    sent, failed = 0, 0
    status = await update.message.reply_text(f"📣 Broadcast started to {len(ids)} users...")
    for uid in ids:
        try:
            await context.bot.send_message(chat_id=uid, text=message)
            sent += 1
        except Exception:
            failed += 1
    await status.edit_text(f"Broadcast finished.\nSent: {sent}\nFailed: {failed}")

async def button_handler(update, context):
    q = update.callback_query
    await q.answer()
    if q.data == "check_join":
        if await subscribed(q.from_user.id, context):
            await q.message.reply_text("✅ Join verified! Ab /start use karo.")
        else:
            await q.message.reply_text("❌ Abhi channel join detect nahi hua. Join karke phir check karo.")
    elif q.data == "help":
        await q.message.reply_text("URL bhejo ya /bypass URL use karo.")
    elif q.data == "howto":
        await q.message.reply_text("Example: /bypass https://bit.ly/example")
    elif q.data == "admin_info":
        await q.message.reply_text("Admin panel ke liye /admin use karo.")
    elif q.data == "admin_stats":
        if is_admin(q.from_user.id):
            await q.message.reply_text(f"Total saved users: {user_count()}")
        else:
            await q.message.reply_text("⛔ Admin only.")
    elif q.data == "broadcast_help":
        if is_admin(q.from_user.id):
            await q.message.reply_text("/broadcast Your announcement text")
        else:
            await q.message.reply_text("⛔ Admin only.")

def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN missing. .env file configure karo.")
    if not ADMIN_ID:
        logger.warning("ADMIN_ID not set; admin commands disabled.")
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("bypass", bypass_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    print("KRISHNAXE URL BYPASSER PRO PLUS started.")
    app.run_polling()

if __name__ == "__main__":
    main()
