# AZZAM711 TITANS — Private Channel Commands

This is the canonical command and response contract for the private Telegram channel.
Instrument is XAUUSD only. Prices are absolute broker prices unless a command explicitly says Points.
No command is considered executed merely because Telegram accepted or queued it.

## Common response lifecycle
- Received: 📥 تم استلام الأمر وجارٍ التحقق منه.
- Queued: 🟡 تم قبول الأمر وإرساله إلى ناسخ MT5، بانتظار نتيجة التنفيذ.
- Success: 🟢 تم التنفيذ بنجاح، مع إظهار نوع العملية والتذكرة/عدد الصفقات والسعر الفعلي متى توفر.
- Partial: 🟠 تم تنفيذ جزء من الأمر فقط؛ يوضح المنفذ الناجح والمتعذر.
- Failure: ❌ تعذّر التنفيذ: [سبب MT5 الفعلي].
- Rejected: 🚫 لم يُنفّذ الأمر: [سبب نقص البيانات/صيغة غير صحيحة].
The bot must never announce success based only on queue insertion.

## 1. Signal entries
BUY:
صفقة شراء الذهب XAUUSD
🟢 الدخول:  [price]
🎯 الهدف:  [price]
🛑 استوبك: [price]

SELL:
صفقة بيع الذهب XAUUSD
🔴 الدخول:  [price]
🎯 الهدف:  [price]
🛑 استوبك: [price]

Reply on accepted order: 🟡 تم إرسال أمر [شراء/بيع] معلّق على XAUUSD. الدخول: [entry] | الهدف: [TP] | الاستوب: [SL]. بانتظار تأكيد MT5.
Reply on actual placement: 🟢 تم وضع الأمر المعلّق بنجاح. رقم الأمر: [ticket] | سعر الدخول: [price].

Multi-target signal format is specified below and supersedes the single-target format when all three target labels are present.

## 2. Direct market entries
🟢 دخول شراء مباشر
🔴 دخول بيع مباشر

Direct-entry-only defaults:
- market execution
- TP distance = 10 Points
- SL distance = 10 Points
- These defaults must not alter normal signal entries or pending orders.
Reply after actual execution: 🟢 تم فتح [شراء/بيع] مباشر على XAUUSD. الدخول الفعلي: [price] | TP: [price] (10 Points) | SL: [price] (10 Points) | التذكرة: [ticket].
If the broker rejects the order, report the actual retcode/reason; do not claim it opened.

## 3. Secure entry
🎯 تأمين الدخول: 🔒💰
🆔 رقم الصفقة: [number]
Action: move only the identified AZZAM711 position's stop loss to its actual entry price. Never choose the latest arbitrary position.
🎯 تأمين الدخول لجميع الصفقات: 🔒💰
Action: move every eligible open AZZAM711 XAUUSD position's stop loss to its own actual entry price; do not close positions.
Replies: 🔒 تم تأمين دخول الصفقة بنجاح ✅ 🆔 رقم الصفقة: [number]. / 🔒 تم تأمين الدخول لجميع الصفقات بنجاح ✅ عدد الصفقات: [count]. Report partial failures individually.

## 4. Stop-loss modification
🛑 تعديل استوب الصفقة: [price]
🛑 استوب جميع الصفقات: [price]
Reply: 🛑 تم تعديل الاستوب لـ [count] صفقة. السعر الجديد: [price]. Include per-position failures in partial result.

## 5. Take-profit modification
🎯 تعديل هدف الصفقة: [price]
🎯 هدف جميع الصفقات: [price]
Reply: 🎯 تم تعديل الهدف لـ [count] صفقة. الهدف الجديد: [price].

## 6. Close positions
❌ إغلاق الصفقة: [ticket]
❌ إغلاق جميع الصفقات
🟢 إغلاق جميع صفقات الشراء
🔴 إغلاق جميع صفقات البيع
Reply: 🏁 نتيجة الإغلاق: أُغلقت [closed] صفقة، تعذر إغلاق [failed]. Report tickets and broker reasons where available.

## 7. Pending orders
⏳ أمر شراء معلق:
النوع: [BUY_LIMIT or BUY_STOP]
الدخول: [price]
🎯 الهدف: [price]
🛑 الاستوب: [price]

⏳ أمر بيع معلق:
النوع: [SELL_LIMIT or SELL_STOP]
الدخول: [price]
🎯 الهدف: [price]
🛑 الاستوب: [price]

🚫 إلغاء الصفقة المعلقة: [ticket]
🚫 إلغاء جميع الصفقات المعلقة
Reply: ⏳ تم وضع الأمر المعلق [type] بنجاح، ticket [ticket]. / 🚫 تم إلغاء [count] أمر معلق.

## 8. Multi-target management
🎯 الهدف الأول: [price]
🎯 الهدف الثاني: [price]
🎯 الهدف الثالث: [price]
🔒 نقل الاستوب إلى نقطة الدخول
🔒 نقل الاستوب إلى ربح محدد: [price]

For multi-target signal:
🟢 صفقة شراء الذهب XAUUSD or 🔴 صفقة بيع الذهب XAUUSD
🟢 الدخول: [price]
🎯 الهدف الأول: [price]
🎯 الهدف الثاني: [price]
🎯 الهدف الثالث: [price]
🛑 الاستوب: [price]

Execution policy (user-approved trailing-stop profit protection; NO partial closes at TP1 or TP2):
1. Open the full position volume with its initial stop loss and three target levels stored against the MT5 position identifier.
2. At TP1, do not close any volume. Move the full position's stop loss to the TP1 price, then continue holding the full volume toward TP2.
3. At TP2, do not close any volume. Move the full position's stop loss to the TP2 price, then continue holding the full volume toward TP3.
4. At TP3, close the full remaining position and record the actual realized result.
5. For BUY, the protective stop advances upward; for SELL, it advances downward. Never loosen a stop that has already advanced. Check broker stop/freeze levels and only report a stage after MT5 confirms the modification.
6. If price reverses and hits the protected stop after TP1 or TP2, MT5 closes the position at that stop; record the actual exit and do not report TP3.

Replies:
🎯 تم تحقيق الهدف الأول بنجاح. 🔒 تم نقل الاستوب إلى الهدف الأول، والصفقة مستمرة نحو الهدف الثاني. 🆔 رقم الصفقة: [number].
🎯 تم تحقيق الهدف الثاني بنجاح. 🔒 تم نقل الاستوب إلى الهدف الثاني، والصفقة مستمرة نحو الهدف الثالث. 🆔 رقم الصفقة: [number].
🏆 تم تحقيق الهدف الثالث بنجاح. تم إغلاق الصفقة بالكامل. 🆔 رقم الصفقة: [number].
If the protected stop closes the position before TP3, report the actual protected-stop exit and the same trade number.

## 9. Copier controls
⏸ إيقاف استقبال أوامر التداول
▶️ استئناف استقبال أوامر التداول
Reply: ⏸ تم إيقاف استقبال أوامر التداول. / ▶️ تم استئناف استقبال الأوامر.
Control must be persistent and must not close or modify existing positions.

## 10. Queries
📊 حالة الصفقات المفتوحة
📊 تقرير الصفقات
📊 رصيد الحساب
Replies must be populated from live MT5/account data and include timestamp, account currency, and only data actually returned by MT5.

## 11. Profit locking
💰 حجز أرباح الصفقة: [price]
💰 حجز أرباح جميع الصفقات: [price]
🎯 حجز أرباح الهدف الأول مع استمرار الصفقة: 🔒💰

Reply: 💰 تم تأمين الربح عند [price] للصفقات [count]. / ❌ تعذر الحجز: [reason].
TP1 lock-and-run is the TP1 behavior in section 8; it must not be treated as a separate arbitrary price command.

## Safety and parsing rules
- Accept commands only from the configured private channel ID and authorized channel posts.
- Validate direction, price ordering, symbol, volume step, stop/freeze levels, spread, and available margin before execution.
- Deduplicate by Telegram chat ID + message ID.
- Never execute stale queued commands; expire them and report expiration.
- Pause/resume applies to new trade-entry commands; emergency close/cancel and protective management commands remain available.
- Queue acknowledgement is not execution acknowledgement. MT5 must return a structured result for every command before the bot posts a success reply.
- Direct entry TP/SL are calculated from the actual fill price using broker point size, not assumed decimal digits.
- No live trading activation is included in this specification.

## Telegram success notification gate (mandatory)
- A queued command is NOT an opened trade. The bot may send an acknowledgement such as "📥 تم استلام أمر دخول بيع مباشر 🔴" and "🟡 جارٍ إرسال الأمر إلى MT5".
- The only permitted activation reply is exactly:
  `تم تفعيل الصفقة بنجاح ✅\n🆔 رقم الصفقة: [number]`
- Send that activation reply as a Telegram reply to the original channel post only after the EA has confirmed a successful broker trade result AND a follow-up MT5 position query confirms the live position exists on the configured XAUUSD symbol and belongs to this bridge (magic/comment/correlation ID).
- An accepted order, successful HTTP response, queue insertion, or order-send request alone MUST NOT trigger activation.
- For pending orders, distinguish placement from activation: confirm placement as a pending order; issue the trade activation message and permanent trade number only when MT5 reports the pending order has actually become an open position.
- On definitive failure, reply `❌ تعذّر تنفيذ الأمر على MT5.`; on timeout/unknown state, reply `⚠️ لم يصل تأكيد التنفيذ من MT5؛ لم يتم تأكيد فتح الصفقة.` Do not allocate a trade number until confirmed open.
- Persist a monotonically increasing trade number and the MT5 position identifier/correlation ID atomically so retries/restarts cannot duplicate numbers or notifications. Deduplicate Telegram updates and bridge acknowledgements.
- ACK payloads must carry the originating Telegram chat ID and message ID, command/correlation ID, final execution status, MT5 retcode, symbol, side, order/deal/position identifiers, and confirmed open volume. Validate the ACK against the outstanding command before replying.
