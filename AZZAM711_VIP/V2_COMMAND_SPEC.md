# AZZAM711_VIP V2 command and execution contract

## Fixed account guard
- Login: 28913565
- Server: Weltrade-Real
- Symbol: XAUUSD
- Chart: M1
- Default volume: 0.01
- Poll interval: 2 seconds
- Magic number: 7112026
- Live trading remains disabled until demo validation is complete.

## Signal formats
BUY XAUUSD: entry, TP1, TP2, TP3, SL
SELL XAUUSD: entry, TP1, TP2, TP3, SL
Market BUY / SELL: use configured market-entry TP and SL only for direct-entry commands.

## Mandatory three-target lifecycle
- TP1 reached: DO NOT close any volume. Modify the position SL to the exact TP1 price. Keep the full original volume open.
- TP2 reached: DO NOT close any volume. Modify the position SL to the exact TP2 price. Keep the full original volume open.
- TP3 reached: close the entire remaining position and record the realized result.
- For BUY, target progression is upward; for SELL, downward.
- Never loosen an already-protected stop. A stop modification must be valid against current bid/ask and broker stop/freeze levels.
- Persist the highest completed target stage per position ticket so EA restarts do not repeat or reverse stages.

## Telegram command families
1. Open BUY/SELL XAUUSD signal with entry, TP1, TP2, TP3 and SL.
2. Direct market BUY/SELL with configured TP=10 and SL=10 in the agreed AZZAM711 point convention.
3. Secure entry / break-even.
4. Modify one position SL / all managed positions SL.
5. Modify one position TP / all managed positions TP.
6. Close one position / all / all BUY / all SELL.
7. Place pending BUY / SELL and cancel one / all pending orders.
8. Set or update TP1, TP2, TP3; move SL to entry; move SL to a specified profit price.
9. Pause/resume acceptance of new trade commands.
10. Query open positions, trade report and account balance.
11. Lock profit for one/all positions; TP1 lock-and-continue is the mandatory lifecycle above.

## Execution and acknowledgement contract
- Every queued command has a unique command ID and is processed idempotently.
- Bot must not announce a successful activation until MT5 confirms the server-side trade result and returns a real position/order ticket.
- Failures must return the broker retcode and a readable Arabic reason.
- Status replies must report actual EA heartbeat/account status, not static text.
- Validate account login, server, symbol, volume min/max/step, stops/freeze levels, terminal permissions and EA live switch before any trading action.
- The EA's live switch defaults to false. No live account trading during development; test on demo first.

## Point convention
Do not assume the broker's raw SYMBOL_POINT equals the user's business term "Point". Confirm XAUUSD digits, tick size and the user's intended $10 distance before enabling direct orders.
