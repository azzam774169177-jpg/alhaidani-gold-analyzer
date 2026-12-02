# AZZAM711 TITANS — Local bridge v1

This branch is isolated from the existing files. It uses MT5 Common\Files\Alhaidani and does not use Railway or a cloud bridge.

## Safety status
- EA defaults to EnableLiveTrading=false.
- Only XAUUSD market BUY/SELL is implemented in this first core.
- Fixed volume 0.01; one open position per MagicNumber.
- The Telegram success reply is sent only after the EA confirms a matching MT5 position.
- Missing/invalid SL or TP is rejected. Commands that cannot be parsed are ignored.
- Do not enable live execution until demo/test verification and broker stop-level checks are complete.

## Files
- mt5/AZZAM711_SERVER_LOCAL.mq5 — compile in MetaEditor.
- local_bridge/azzam711_titans_local.py — run on the same VPS as MT5.
- Python dependency: python-telegram-bot==21.6

## Configure on the VPS
Set environment variables:
- TELEGRAM_BOT_TOKEN = token of the bot
- TELEGRAM_CHANNEL_ID = numeric private channel ID
- MT5_COMMON_FILES = exact MT5 Common\Files folder path

Install and run:
  py -m pip install python-telegram-bot==21.6
  py azzam711_titans_local.py

The bot must be an administrator of the private channel. The EA and Python process must use the same MT5 Common\Files folder.
