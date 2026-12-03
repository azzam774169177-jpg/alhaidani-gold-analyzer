# VIP XAUUSD

New isolated system folder. Existing project files are not modified.

## Components
- `vip_service.py`: Telegram VIP channel receiver and authenticated SQLite command queue.
- `.env.example`: configuration template.
- `VIP_XAUUSD.mq5`: MT5 receiver EA (live trading disabled by default).

## Signal format accepted
A post must identify XAUUSD/Gold, BUY or SELL, and contain labelled Entry, SL, and TP prices. Examples:
- `XAUUSD BUY Entry: 2650.00 SL: 2645.00 TP: 2660.00`
- `بيع الذهب دخول: 2650.00 استوب: 2655.00 الهدف: 2640.00`

Incomplete, ambiguous, non-XAUUSD, or geometrically invalid signals are ignored.

## Setup
1. Copy `.env.example` to `.env` in this folder and set the Telegram bot token and a long random bridge secret privately.
2. Keep the bot as an administrator in the VIP channel `-1001616457895`.
3. Run only one Telegram getUpdates receiver for this bot token. Stop any old polling worker using the same token first.
4. Start `vip_service.py` on the Windows VPS. It binds the MT5 bridge to localhost only.
5. In MT5, allow WebRequest to `http://127.0.0.1:8080`, attach the EA to the broker's XAUUSD chart, and set the same BridgeSecret privately.

## Safety
The EA ships with live execution disabled. Do not enable it until the account number, exact broker server name, symbol suffix, volume, spread limit, SL/TP behaviour, and end-to-end queue acknowledgement have been verified on a demo/test setup. This software does not guarantee trading outcomes. Never commit `.env` or share bot tokens/secrets.
