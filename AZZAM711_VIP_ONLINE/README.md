# AZZAM711 VIP ONLINE — new external-HTTPS edition

This is a separate deployment folder/branch. The MT5 Expert Advisor no longer uses 127.0.0.1:8080 as its endpoint. It polls a public HTTPS hostname; Caddy terminates TLS and forwards traffic privately to the Python queue on the same VPS.

## Architecture
Telegram Bot (long polling) → Python + SQLite queue on VPS (127.0.0.1:8080) → Caddy HTTPS public endpoint → MT5 EA HTTPS requests.

The Python process binds to localhost only behind Caddy. The MT5 EA uses the public HTTPS hostname and an API key. The only localhost URL is the private reverse-proxy hop on the VPS; it is not used by Telegram or MT5 and is not exposed publicly.

## Before deployment
1. Point a domain DNS A record to the VPS public IPv4 address. Allow inbound TCP 80 and 443 in the VPS/provider firewall.
2. Install Python 3 and Caddy on Windows Server. Keep Caddy running as a Windows service.
3. Copy .env.example to .env. Set the bot token, allowed chat ID, and a newly generated random BRIDGE_API_KEY of at least 32 characters. Never put secrets in GitHub or send them in chat.
4. Copy Caddyfile to Caddy's config location and replace bridge.example.com with your real domain. Start/reload Caddy; it provisions HTTPS automatically when DNS and ports are correct.
5. Start AZZAM711_VIP_ONLINE_BOT.py with START_ONLINE.bat. Keep .env private.
6. In MT5, install AZZAM711_VIP_ONLINE.mq5 under MQL5/Experts and compile in MetaEditor.
7. In EA inputs, set BaseURL to https://YOUR-REAL-DOMAIN (no trailing slash) and BridgeApiKey to the exact BRIDGE_API_KEY from .env. Keep account/symbol/lot settings checked.
8. In MT5 Options → Expert Advisors, allow WebRequest for the exact HTTPS domain. Do not allow localhost.
9. Verify https://YOUR-REAL-DOMAIN/health returns ok=true. Then test transport using a non-trading STATUS command with live trading disabled. Do not test with BUY/SELL.

## Critical safety and validation
- This is a deployment-ready source scaffold, not a claim that your VPS has already been configured. DNS, firewall, Caddy, Python, MT5 WebRequest allow-list, and MetaEditor compilation must be completed and verified on your VPS.
- Set EnableLiveTrading=false for transport testing. Do not send real BUY/SELL commands as a connection test.
- Before any live use, compile in MetaEditor, inspect Experts/Journal logs, verify the account login/server/symbol, confirm broker point scale for XAUUSD, and test order management in a safe demo/test environment.
- The current source uses the existing MT5 receiver command parser and management logic; do not assume every documented Arabic phrase is implemented until individually tested.
- The bridge API requires X-API-Key on /bridge/next and /bridge/ack. /health is intentionally public and exposes health only.
- Never share .env or BridgeApiKey. Rotate the key if exposed.

## Files
- AZZAM711_VIP_ONLINE_BOT.py — Telegram polling + SQLite command queue + authenticated HTTP API.
- AZZAM711_VIP_ONLINE.mq5 — MT5 receiver using HTTPS URL + API key.
- Caddyfile — HTTPS reverse proxy template.
- .env.example — secret configuration template.
- START_ONLINE.bat — Windows launcher.
