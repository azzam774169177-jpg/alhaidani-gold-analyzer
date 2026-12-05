# AZZAM711_2VIP

Standalone local Telegram-to-MT5 bridge. No Railway dependency.

## Files
- AZZAM711_2VIP.mq5 — MT5 receiver and trade manager.
- AZZAM711_2VIP_BOT.py — Telegram polling, local HTTP bridge, SQLite queue and execution acknowledgements.
- START_AZZAM711_2VIP.bat — Windows launcher.
- .env.example — safe configuration template.

## Configuration
Bot: @AZZAM711_TITANS_VIP_BOT. Default MT5 login: 28913565 (verify before use). Server: Weltrade-Real. Symbol: XAUUSD, attach to M1. Default lot: 0.01. Poll interval: 2 seconds. Magic: 7112026. Bridge: http://127.0.0.1:8080.

## Install
1. Download this folder as ZIP and extract it on the Windows VPS.
2. Install Python 3.
3. Copy .env.example to .env and fill the Telegram token and allowed channel ID locally. Never commit .env or share the token.
4. Run START_AZZAM711_2VIP.bat.
5. Open http://127.0.0.1:8080/health; expect ok:true.
6. Copy AZZAM711_2VIP.mq5 to MT5 Data Folder/MQL5/Experts and compile in MetaEditor.
7. Allow WebRequest for http://127.0.0.1:8080 in MT5 options.
8. Attach to XAUUSD M1. Keep live trading disabled until compilation and demo testing succeed.

## Trading behavior
TP1 and TP2 move SL to the respective target while keeping the full position volume. TP3 closes the remaining position. Direct-entry SL/TP defaults are 1000 terminal points; verify the broker's XAUUSD digits and point scale before use. EnableLiveTrading is false by default.

## Commands
Direct buy/sell; market buy/sell with SL and TP; multi-target buy/sell; modify SL/TP; move SL to entry or specified price; protect one/all; close one/all/buys/sells; pending buy/sell and cancel; set TP1/TP2/TP3; /status, /report, account balance; /pause, /resume, /help.

## Validation notice
This is a source build based on the existing integration, not compile-verified or certified for live trading. Compile in MetaEditor and test on demo first. Pause is persistent and starts enabled on a fresh install. Telegram polling uses a local lock file; only remove a stale lock after confirming no bot process is running.
