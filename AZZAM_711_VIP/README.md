# AZZAM_711_VIP — Local Telegram / MT5 Receiver

## Fixed configuration
- MT5 login: 28913565
- Server: Weltrade-Real
- Symbol/chart: XAUUSD, M1
- Fixed lot: 0.01
- EA polling interval: 1 second
- Local bridge: http://127.0.0.1:8080
- Magic number: 7112026
- No Railway dependency.

## Files
- AZZAM_711_VIP_BOT.py — Telegram polling, local HTTP queue, SQLite and execution acknowledgements.
- AZZAM_711_VIP.mq5 — MT5 receiver and stop/target manager.
- .env.example — template only; never place the real token in GitHub.
- START_AZZAM_711_VIP.bat — Windows launcher.

## Install
1. Download this folder and extract it on the Windows VPS.
2. Copy .env.example to .env. Put the Telegram bot token and allowed chat ID in .env only.
3. Install Python 3 if needed.
4. Run START_AZZAM_711_VIP.bat.
5. Check http://127.0.0.1:8080/health. Expected: ok=true.
6. In MT5, open File > Open Data Folder > MQL5 > Experts and copy AZZAM_711_VIP.mq5 there.
7. Compile in MetaEditor.
8. In MT5 Options > Expert Advisors, allow WebRequest for http://127.0.0.1:8080.
9. Attach the EA to XAUUSD M1. Verify login 28913565 and server Weltrade-Real in the terminal before allowing algorithmic trading.

## Trading settings and safeguards
The EA inputs are configured for login 28913565, Weltrade-Real, XAUUSD, FixedLot 0.01, PollSeconds 1, and EnableLiveTrading true (live trading enabled by default). Actual orders still require the terminal's Algo Trading permission and the EA's account/server/symbol checks. The EA will not trade if those checks fail.

Direct market orders use 1000 broker points for SL and TP by default. Confirm the broker's XAUUSD digits/point scale on the chart before live use.

TP1 and TP2 move the stop loss to the reached target while leaving the full remaining volume open; TP3 closes the remaining position. This build does not guess partial-close percentages.

The bot starts unpaused. /pause and /resume control command acceptance. A single-instance Telegram polling guard remains only to prevent Telegram 409 polling conflicts; it is not an account/license lock.

## Important validation
This branch is a live-enabled source branch; MetaEditor compilation and broker execution still require confirmation on the target VPS. Compile it in MetaEditor and verify the Experts log and MT5 permissions before relying on it. Keep the terminal attached to the intended account only. Do not share the .env file or bot token.


## Repair notes
Original AZZAM711_3VIP folder is unchanged. This is a separate AZZAM_711_VIP copy. Live trading defaults ON in this live branch. The local queue retains commands until ACK with command_id and uses a 30-second lease for recovery. This is not a guarantee of exactly-once broker execution; compile and test with live trading OFF first.
