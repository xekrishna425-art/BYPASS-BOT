KRISHNAXE URL BYPASSER PRO PLUS — TERMUX

Features:
- Admin panel: /admin
- Stats: /stats
- Broadcast: /broadcast Your message
- Force subscribe gate
- SQLite user tracking
- 10+ common shortener hostnames recognized
- Normal HTTP redirect resolution

Install:
pkg update -y
pkg install python -y
cd /storage/emulated/0/Download/KRISHNAXE_URL_BYPASSER_PRO_PLUS
pip install -r requirements.txt
cp .env.example .env
nano .env
python app.py

Configure .env:
BOT_TOKEN = BotFather token
ADMIN_ID = your numeric Telegram user ID
FORCE_CHANNEL = @channelusername (bot must be admin in channel)
FORCE_CHANNEL_LINK = https://t.me/channelusername

Important:
- Keep .env private; never upload it publicly.
- Bot must be added as channel admin to check membership.
- Hostname list means recognition + ordinary redirect resolution, not guaranteed service-specific bypass.
- This does not bypass CAPTCHA, login, paywalls, or access/security restrictions.
