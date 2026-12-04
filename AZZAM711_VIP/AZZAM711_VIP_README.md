# AZZAM711_VIP

Standalone local Telegram-to-MT5 bridge. No Railway dependency.

## Current included files
- \`AZZAM711_VIP_BOT.py\`: Telegram polling, allowlisted chat, SQLite command queue, local HTTP bridge and MT5 execution acknowledgement.
- \`AZZAM711_VIP.mq5\`: MT5 receiver EA.
- \`.env.example\`: environment template.
- \`START_AZZAM711_VIP.bat\`: Windows launcher.

## Fixed target configuration
- Bot: @AZZAM711_TITANS_VIP_BOT
- MT5 login: 28913565
- Server: Weltrade-Real
- Symbol/timeframe: XAUUSD / M1
- Default lot: 0.01
- Poll interval: 2 seconds
- Magic: 7112026

## Safety
Trading is OFF by default in the EA (\`EnableLiveTrading=false\`). Do not enable it until code review and demo testing are complete. The EA checks account login, server, symbol, terminal permission and EA permission before a market order. Keep the real Telegram token in a local \`.env\` file only; never upload it to GitHub or send it in chat.

## Install
1. Install Python 3.
2. Copy \`.env.example\` to \`.env\`, then fill the bot token and allowed chat ID privately.
3. Run \`START_AZZAM711_VIP.bat\`.
4. In MT5, copy \`AZZAM711_VIP.mq5\` into MQL5/Experts, compile in MetaEditor and attach it to XAUUSD M1.
5. In MT5 Tools > Options > Expert Advisors, allow WebRequest for \`http://127.0.0.1:8080\`.

## Telegram commands in this starter
- \`/buy 0.01\`
- \`/sell 0.01\`
- \`/closeall\`
- \`/pause\`
- \`/resume\`
- \`/status\`
- \`/help\`

## Important incomplete features
This is an initial integration scaffold, NOT the complete production copier. It does not yet implement the requested pending-order controls, individual SL/TP edits, break-even/profit locking, three-target partial close and stepwise SL protection, daily limits, full reporting, or every Arabic command/response. Do not use for live trading. The direct order SL/TP point scaling must be confirmed against Weltrade's XAUUSD symbol specification before enabling trading. Validate all execution and acknowledgement paths on a demo account first.

## Development branch update (2026-12-04)
- Target account corrected to 28913565.
- Telegram parser expanded to recognize the requested Arabic command families and queue structured commands.
- Added per-position TP1/TP2 stop-protection manager source logic: it retains full volume and moves SL to TP1 then TP2; TP3 is intended as the full-close target.
- IMPORTANT: this branch is still a development build, NOT a verified live-trading release. The current EA command dispatcher has not yet been completed for every queued action, and the TP manager requires signal-level metadata to be passed and persisted by the final execution path. Do not replace the running installation or enable live trading from this branch yet.
- Required next work: finish the EA dispatcher for every action, persist TP1/TP2/TP3 metadata on actual position tickets, implement broker-valid pending orders and modifications, add idempotent ACK/recovery, then compile and run demo tests covering every command and TP stage.
