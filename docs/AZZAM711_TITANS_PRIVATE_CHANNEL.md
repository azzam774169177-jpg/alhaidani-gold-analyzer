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
Action: move the selected/latest eligible position's stop loss to its actual entry price.
Reply: 🔒 تم نقل الاستوب إلى نقطة الدخول للصفقة [ticket] عند [price]. / ❌ لم يتم التأمين: [reason].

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

Execution policy:
1. At TP1, close the configured first fraction, then move the remaining position's SL to the configured locked-profit level.
2. At TP2, close the configured second fraction and protect the remaining position.
3. At TP3, close the remaining volume.
4. Record actual filled volumes and realized P/L. If partial close/SL modification fails, report the failure and never claim the full stage completed.
The fractions and locked-profit offset must be explicit EA settings; do not guess them silently.

Replies:
🎯 تم تحقيق الهدف الأول. تم إغلاق [volume] وحجز [profit]. تم تأمين المتبقي عند [SL].
🎯 تم تحقيق الهدف الثاني. تم إغلاق [volume] إضافية وحجز [profit].
🏆 تم تحقيق الهدف الثالث. أُغلقت الكمية المتبقية. إجمالي المحقق: [profit].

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