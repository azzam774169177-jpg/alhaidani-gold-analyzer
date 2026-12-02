#!/usr/bin/env python3
"""Always-on Telegram photo-analysis worker using long polling and Gemini vision."""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.parse
import urllib.request
import urllib.error

from bridge_api import enqueue_command, start_bridge_server

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED_CHAT = os.environ.get("TELEGRAM_ALLOWED_CHAT_ID", "-1003960644699").strip()
CHANNEL_ID = os.environ.get("TELEGRAM_CHANNEL_ID", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash-lite").strip()
ACCESS_PASSWORD = os.environ.get("BOT_ACCESS_PASSWORD", "AS7112026").strip()
AUTH_FILE = os.environ.get("BOT_AUTH_FILE", "authorized_users.json")


def load_authorized_users() -> set[int]:
    try:
        with open(AUTH_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {int(x) for x in data.get("authorized_user_ids", [])}
    except (FileNotFoundError, ValueError, TypeError, json.JSONDecodeError):
        return set()


def save_authorized_users(users: set[int]) -> None:
    temp = AUTH_FILE + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump({"authorized_user_ids": sorted(users)}, f)
    os.replace(temp, AUTH_FILE)


AUTHORIZED_USERS = load_authorized_users()
# Collect member chart uploads briefly, then publish one consensus analysis.
BATCH_WINDOW_SECONDS = int(os.environ.get("PHOTO_BATCH_WINDOW_SECONDS", "90"))
PENDING_PHOTOS: list[tuple[bytes, str, str]] = []
PENDING_CHAT_ID = None
PENDING_REPLY_ID = None
PENDING_LAST_AT = 0.0
TG_API = f"https://api.telegram.org/bot{TOKEN}/"


def post_form(url: str, params: dict, timeout: int = 45):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not payload.get("ok"):
        raise RuntimeError(payload.get("description", "API request failed"))
    return payload["result"]


def telegram(method: str, params: dict | None = None, timeout: int = 45):
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    return post_form(TG_API + method, params or {}, timeout)


def send(chat_id: int, reply_id: int, message: str):
    telegram("sendMessage", {
        "chat_id": str(chat_id),
        "reply_to_message_id": str(reply_id),
        "text": message[:4000],
        "disable_web_page_preview": "true",
    })

def send_plain(chat_id: int, message: str):
    telegram("sendMessage", {
        "chat_id": str(chat_id),
        "text": message[:4000],
        "disable_web_page_preview": "true",
    })


def download_photo(file_id: str) -> tuple[bytes, str]:
    info = telegram("getFile", {"file_id": file_id})
    path = info["file_path"]
    url = f"https://api.telegram.org/file/bot{TOKEN}/{path}"
    with urllib.request.urlopen(url, timeout=45) as response:
        raw = response.read()
    if len(raw) > 15 * 1024 * 1024:
        raise ValueError("Image exceeds 15 MB")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        mime = "image/jpeg"
    return raw, mime


def analyze_images(images: list[tuple[bytes, str, str]]) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured")
    prompt = (
        "أنت محلل فني متخصص في الذهب XAUUSD. حلّل جميع صور الشارت المرفقة كمجموعة واحدة، وقد تكون من أعضاء مختلفين أو أطر زمنية مختلفة. "
        "استخرج المعلومات المشتركة فقط، وقارن الاتجاه والمستويات وبنية السوق بين الصور، ولا تعتبر تكرار الصورة تأكيداً مستقلاً. "
        "لا تنتظر وصول السعر الحالي إلى منطقة الدخول حتى تصدر التوصية. حلّل الشارت وحدد أفضل فرصة مستقبلية قابلة للتنفيذ كأمر معلّق (Pending BUY أو Pending SELL)، بحيث يعرف العضو سعر الدخول مسبقاً وينتظر وصول الذهب إليه. يجوز أن يكون السعر الحالي بعيداً عن الدخول. لا تشترط أن تكون الصفقة مفعّلة الآن؛ يكفي أن تكون منطقة الدخول والاتجاه والوقف والأهداف واضحة فنياً. لا تفرض صفقة إذا كانت الصورة غير مقروءة أو لا تسمح بتحديد مستويات منطقية؛ عندها فقط اكتب لا توجد صفقة جاهزة. لا تكتب أي شرح أو تحليل أو أسباب أو مؤشرات أو مقدمة أو خاتمة. "
        "فعّل ستة محركات تحليل مترابطة، مع الفصل الصارم بين ما يظهر في الصور وما يحتاج إلى بيانات خارجية: "
        "(1) كاشف السيولة: علّم القمم والقيعان المتساوية، مناطق تجمع الوقف المحتملة، sweep، والعودة والإغلاق داخل النطاق؛ لا تسمِّ كل اختراق اصطياد سيولة. "
        "(2) محرك سلوك المؤسسات: حلل HH/HL وLH/LL وBOS وCHoCH وOrder Blocks والعرض والطلب، ولا تعتمد المنطقة إلا مع displacement أو إعادة اختبار/رفض واضح؛ هذه استدلالات سعرية وليست معرفة بأوامر المؤسسات المخفية. "
        "(3) محرك دفتر الأوامر وتدفق التنفيذ: حلل DOM وعمق السوق وFootprint وVolume Delta والامتصاص واختلال bid/ask فقط إذا كانت هذه البيانات ظاهرة فعلاً في المرفقات أو موصولة من مصدر بيانات موثوق؛ وإلا اكتب أن البيانات غير متاحة ولا تستنتجها من الشموع. "
        "(4) محرك الحجم والتذبذب: افحص الحجم النسبي، اتساع الشموع، سرعة الحركة، ATR إن ظهر، مناطق التوازن/الاختلال، واحتمال الإرهاق؛ لا تخترع قيماً للمؤشرات غير المعروضة. "
        "(5) محرك الأخبار والارتباطات: اربط الذهب بالدولار والعوائد والفائدة والأحداث الاقتصادية فقط إذا زُودت ببيانات أخبار حديثة موثوقة مع توقيتها؛ لا تدّعِ الاطلاع على أخبار مباشرة أو تقويم اقتصادي غير متصل. "
        "(6) محرك التعلم والاختبار: قارن الإشارة بسجل صفقات ونتائج تاريخية فقط إذا كان السجل أو بيانات الاختبار متاحاً؛ لا تدّعِ أن النموذج تعلّم أو أن الاستراتيجية اجتازت backtest دون سجل فعلي. "
        "استنتج آثار السلوك الخوارزمي المحتمل من أنماط السعر والسيولة، لكن لا تدّعِ كشف الشيفرات السرية أو أوامر السوق المخفية أو وجود تلاعب مؤكد. "
        "اجمع الأدلة في قرار واحد: الاتجاه والبنية، السيولة، مناطق المؤسسات المحتملة، الحجم/التدفق عند توفره، الأخبار عند توفرها، ثم جودة الإعداد. "
        "لصفقة الدخول المعلّق، يكفي توافق عاملين فنيين مستقلين يبرران اختيار منطقة الدخول؛ حدّد سعر التفعيل مسبقاً ولا تنتظر تحقق التفعيل قبل إرسال التوصية. "
        "إذا كانت الصورة لا تعرض سعراً أو فريماً مقروءاً، أو تعذّر استخراج مستويات دخول ووقف وأهداف منطقية، فلا تخترع صفقة. "
        "لا تدخل بعد حركة ممتدة أو شمعة اندفاعية متأخرة، ولا تقترح صفقة بعائد إلى مخاطرة أقل من 1:1.5 متى أمكن تقديره من الرسم. "
        "تعليقات الأعضاء المرفقة: " + " | ".join((caption[:300] if caption else "بدون تعليق") for _, _, caption in images)[:1500] + "\\n"
        "اقرأ الفريم الظاهر، واختر BUY LIMIT أو BUY STOP أو SELL LIMIT أو SELL STOP بحسب موقع السعر الحالي ومنطقة الدخول. أرسل الصفقة قبل وصول السعر إلى الدخول، واجعل العضو ينتظر تفعيلها عند بلوغ السعر المحدد. اذكر نوع الأمر المعلّق بجانب الدخول. "
        "استخرج الدخول و3 أهداف ووقف خسارة من مستويات الشارت فقط. لا تخترع أسعاراً ولا تدّعِ أنك متصل بأسعار MT5 الحية. قرّب الأسعار إلى أقرب عدد صحيح. "
        "أخرج النص النهائي فقط بهذا التنسيق دون أي كلام إضافي:\\n"
        "👑 أسطورة المجال | صفقة الذهب 🥇\\n"
        "🟢 شراء XAUUSD أو 🔴 بيع XAUUSD\\n"
        "💰 الدخول المعلّق: [نوع الأمر - السعر]\\n"
        "🎯 الهدف الأول: [السعر]\\n"
        "🎯 الهدف الثاني: [السعر]\\n"
        "🎯 الهدف الثالث: [السعر]\\n"
        "🛑 وقف الخسارة: [السعر]\\n"
        "إذا لم تتوفر فرصة مكتملة وواضحة، أخرج فقط: 🟡 لا توجد صفقة جاهزة حالياً. لا تشرح السبب ولا تذكر مستويات انتظار."
    )
    payload = {
        "contents": [{
            "role": "user",
            "parts": ([{"text": prompt}] + [
                {"inline_data": {
                    "mime_type": image_mime,
                    "data": base64.b64encode(image_raw).decode("ascii")
                }}
                for image_raw, image_mime, _caption in images
            ]),
        }],
        "generationConfig": {"maxOutputTokens": 550, "temperature": 0.2},
    }
    def call_model(model_name: str):
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + model_name + ":generateContent"
        )
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))

    def discover_vision_model():
        # Ask Google's Models API which models this exact API key can use.
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000"
        req = urllib.request.Request(url, headers={"x-goog-api-key": GEMINI_API_KEY})
        with urllib.request.urlopen(req, timeout=30) as response:
            listing = json.loads(response.read().decode("utf-8"))
        available = {
            item.get("name", "").removeprefix("models/"): item
            for item in listing.get("models", [])
            if "generateContent" in item.get("supportedGenerationMethods", [])
            and item.get("name", "").removeprefix("models/") != GEMINI_MODEL
        }
        # Prefer current, low-cost multimodal Flash models, but only if this key lists them.
        preferences = [
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash",
            "gemini-3.5-flash",
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-3.1-flash-lite",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
        ]
        for name in preferences:
            if name in available:
                return name
        # Last resort: a listed Flash model that supports generateContent.
        for name in available:
            low = name.lower()
            if "flash" in low and not any(x in low for x in ("audio", "tts", "image", "transcribe", "live")):
                return name
        raise RuntimeError(
            "No compatible Flash vision model is listed for this API key. "
            "Models returned: " + ", ".join(list(available)[:30])
        )

    selected_model = GEMINI_MODEL
    try:
        result = call_model(selected_model)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        if exc.code != 404:
            raise RuntimeError(f"Gemini API HTTP {exc.code}: {detail}") from exc
        # The configured model may not be enabled for this project. Discover one the key can use.
        try:
            selected_model = discover_vision_model()
            print(f"Configured Gemini model unavailable; retrying with listed model: {selected_model}", flush=True)
            result = call_model(selected_model)
        except urllib.error.HTTPError as retry_exc:
            retry_detail = retry_exc.read().decode("utf-8", errors="replace")[:1200]
            raise RuntimeError(f"Gemini fallback HTTP {retry_exc.code}: {retry_detail}") from retry_exc
        except Exception as discovery_exc:
            raise RuntimeError(f"Gemini model discovery failed: {type(discovery_exc).__name__}: {discovery_exc}") from discovery_exc
    chunks = []
    for candidate in result.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            if part.get("text"):
                chunks.append(part["text"])
    answer = "\n".join(chunks).strip()
    # Correct frequent Arabic trading-term spelling mistakes before sending.
    answer = answer.replace("شاعة", "شمعة").replace("شاعه", "شمعة")
    answer = answer.replace("اغلاق", "إغلاق").replace("اغلق", "أغلق")

    if not answer:
        block = result.get("promptFeedback", {}).get("blockReason", "unknown")
        raise RuntimeError(f"Gemini returned no text; block reason: {block}")
    # Display XAUUSD quote levels as whole numbers (no fractional cents).
    import re
    def whole_gold_price(match):
        value = float(match.group(0))
        return str(int(value + 0.5))
    answer = re.sub(r"(?<![\w])\d{3,5}\.\d+(?![\w])", whole_gold_price, answer)
    # Enforce nearest-to-farthest target order when all three target prices are numeric.
    target_labels = ["الهدف الأول", "الهدف الثاني", "الهدف الثالث"]
    target_pattern = re.compile(r"^(الهدف الأول|الهدف الثاني|الهدف الثالث):\s*([0-9]+(?:\.[0-9]+)?)\s*$", re.MULTILINE)
    target_matches = list(target_pattern.finditer(answer))
    if len(target_matches) == 3 and {m.group(1) for m in target_matches} == set(target_labels):
        direction = "BUY" if "BUY" in answer.upper() else ("SELL" if "SELL" in answer.upper() else "")
        if direction:
            prices = sorted((float(m.group(2)) for m in target_matches), reverse=(direction == "SELL"))
            for label, price in zip(target_labels, prices):
                answer = re.sub(
                    rf"^{re.escape(label)}:\s*[0-9]+(?:\.[0-9]+)?\s*$",
                    f"{label}: {int(price + 0.5)}",
                    answer,
                    count=1,
                    flags=re.MULTILINE,
                )
    return answer



def parse_titans_command(text_message: str):
    """Parse AZZAM711 private-channel commands into authenticated MT5 queue actions."""
    import re
    text = (text_message or "").strip()
    if not text:
        return None

    def price_after(label):
        pattern = r"(?im)^[ \t]*" + re.escape(label) + r"[ \t]*:[ \t]*([0-9]+(?:[.][0-9]+)?)[ \t]*$"
        match = re.search(pattern, text)
        return float(match.group(1)) if match else None

    compact = " ".join(text.rstrip(".").split())
    if compact == "🟢 دخول شراء مباشر":
        return {"action": "OPEN_DIRECT", "symbol": "XAUUSD", "side": "BUY"}
    if compact == "🔴 دخول بيع مباشر":
        return {"action": "OPEN_DIRECT", "symbol": "XAUUSD", "side": "SELL"}

    value = price_after("🛑 استوب جميع الصفقات")
    if value is not None:
        return {"action": "SET_SL_ALL", "symbol": "XAUUSD", "price": value}
    value = price_after("🎯 هدف جميع الصفقات")
    if value is not None:
        return {"action": "SET_TP_ALL", "symbol": "XAUUSD", "price": value}

    if text.startswith("🎯 تأمين الدخول"):
        return {"action": "MOVE_SL_TO_ENTRY", "symbol": "XAUUSD"}

    if text.startswith("🎯 تأمين أرباح الهدف مع استمرار الصفقة"):
        value = price_after("حجز أرباح") or price_after("حجز ارباح")
        if value is None:
            return {"action": "REJECT", "reason": "MISSING_ACHIEVED_TARGET_PRICE"}
        return {"action": "LOCK_PROFIT", "symbol": "XAUUSD", "price": value}

    if text.startswith("حرك استوبك:"):
        value = price_after("حرك استوبك")
        return {"action": "MOVE_SL", "symbol": "XAUUSD", "price": value} if value is not None else {"action": "REJECT", "reason": "MISSING_STOP_PRICE"}

    if text.startswith(("حجز أرباح:", "حجز ارباح:")):
        value = price_after("حجز أرباح")
        if value is None:
            value = price_after("حجز ارباح")
        return {"action": "LOCK_PROFIT", "symbol": "XAUUSD", "price": value} if value is not None else {"action": "REJECT", "reason": "MISSING_LOCK_PRICE"}

    if compact == "خروج مباشر":
        return {"action": "CLOSE_POSITION", "symbol": "XAUUSD"}
    if compact in ("🚫 إلغاء جميع الأوامر المعلقة:", "🚫 إلغاء جميع الأوامر المعلقة", "إلغاء جميع الأوامر المعلقة:", "إلغاء جميع الأوامر المعلقة"):
        return {"action": "CANCEL_PENDING", "symbol": "XAUUSD"}
    if compact in ("🎯 أغلاق جميع الصفقات✅", "🎯 إغلاق جميع الصفقات✅", "أغلاق جميع الصفقات", "إغلاق جميع الصفقات"):
        return {"action": "CLOSE_ALL", "symbol": "XAUUSD"}
    if compact in ("🚫 الغاء جميع الصفقات🤝🏻", "🚫 إلغاء جميع الصفقات🤝🏻", "الغاء جميع الصفقات", "إلغاء جميع الصفقات"):
        return {"action": "CANCEL_ALL", "symbol": "XAUUSD"}
    if compact in ("إلغاء الصفقة", "الغاء الصفقة"):
        return {"action": "CANCEL_PENDING", "symbol": "XAUUSD"}

    if "صفقة بيع الذهب XAUUSD" in text:
        entry, target, stop = price_after("🔴 الدخول"), price_after("🎯 هدفك"), price_after("🛑 استوبك")
        if all(v is not None for v in (entry, target, stop)):
            return {"action": "OPEN", "symbol": "XAUUSD", "side": "SELL", "entry": entry, "target": target, "stop_loss": stop}
        return {"action": "REJECT", "reason": "INCOMPLETE_SELL_SIGNAL"}

    if "صفقة شراء الذهب XAUUSD" in text:
        entry, target, stop = price_after("🟢 الدخول"), price_after("🎯 هدفك"), price_after("🛑 استوبك")
        if all(v is not None for v in (entry, target, stop)):
            return {"action": "OPEN", "symbol": "XAUUSD", "side": "BUY", "entry": entry, "target": target, "stop_loss": stop}
        return {"action": "REJECT", "reason": "INCOMPLETE_BUY_SIGNAL"}
    return None


def handle_message(message: dict):
    global AUTHORIZED_USERS, PENDING_LAST_AT
    chat = message.get("chat") or {}
    chat_type = chat.get("type")
    if chat_type == "channel":
        if not CHANNEL_ID or str(chat.get("id")) != CHANNEL_ID:
            return
        command_text = (message.get("text") or message.get("caption") or "").strip()
        command = parse_titans_command(command_text)
        if command:
            reply_chat = int(chat.get("id"))
            reply_message = int(message.get("message_id"))
            command["telegram_chat_id"] = str(chat.get("id"))
            command["telegram_message_id"] = message.get("message_id")
            command["telegram_reply_chat_id"] = str(chat.get("id"))
            command["telegram_reply_message_id"] = message.get("message_id")
            print("AZZAM711_TITANS_COMMAND_PARSED " + json.dumps(command, ensure_ascii=False), flush=True)
            try:
                enqueue_command(command)
                side_label = {"BUY": "شراء", "SELL": "بيع"}.get(command.get("side"), "")
                action_label = {
                    "OPEN_DIRECT": f"دخول {side_label} مباشر",
                    "OPEN": f"صفقة {side_label} الذهب",
                    "MOVE_SL_TO_ENTRY": "تأمين الدخول",
                    "SET_SL_ALL": "تعديل استوب جميع الصفقات",
                    "SET_TP_ALL": "تعديل هدف جميع الصفقات",
                }.get(command.get("action"), "الأمر")
                send(reply_chat, reply_message, f"📥 تم استلام أمر {action_label} وجارٍ إرساله إلى MT5.")
                print("AZZAM711_TITANS_COMMAND_QUEUED", flush=True)
            except Exception as bridge_exc:
                print(f"AZZAM711 bridge queue failed: {type(bridge_exc).__name__}: {bridge_exc}", flush=True)
                send(reply_chat, reply_message, "❌ تعذّر قبول الأمر وإرساله إلى ناسخ MT5.")
        return
    if chat_type not in ("private", "group", "supergroup"):
        return
    if chat_type in ("group", "supergroup") and ALLOWED_CHAT and str(chat.get("id")) != ALLOWED_CHAT:
        return

    chat_id = chat.get("id")
    message_id = message.get("message_id")
    sender_id = (message.get("from") or {}).get("id")
    text_message = (message.get("text") or "").strip()

    if chat_type == "private" and text_message:
        # Activation is required only once per Telegram user ID.
        # Keep AUTH_FILE on a persistent Railway volume to retain access after redeploys.
        if sender_id is not None and int(sender_id) in AUTHORIZED_USERS:
            send(chat_id, message_id, "✅ حسابك مفعل بالفعل. لن تحتاج إلى كلمة المرور مرة أخرى. أرسل صورة الشارت للحصول على تحليل خاص.")
            return
        if text_message == ACCESS_PASSWORD:
            if sender_id is not None:
                AUTHORIZED_USERS.add(int(sender_id))
                save_authorized_users(AUTHORIZED_USERS)
            send(chat_id, message_id, "✅ تم تفعيل عضويتك بنجاح. لن تحتاج إلى كلمة المرور مرة أخرى من هذا الحساب. أرسل صورة الشارت هنا لتحصل على تحليل خاص. ستُستخدم المؤشرات المستخلصة من صورتك أيضاً ضمن التحليل التجميعي للجروب، دون نشر صورتك أو اسمك.")
        else:
            send(chat_id, message_id, "🔒 البوت محمي بكلمة مرور لمرة واحدة فقط. للحصول على كلمة مرور التفعيل، تواصل مع الإدارة عبر تيليجرام: @M77A77A")
        return

    photos = message.get("photo") or []
    if not photos:
        return
    if sender_id is None or int(sender_id) not in AUTHORIZED_USERS:
        if chat_type == "private":
            send(chat_id, message_id, "🔒 البوت محمي بكلمة مرور. للحصول على كلمة المرور، تواصل مع الإدارة: @M77A77A ثم أرسلها هنا لتفعيل حسابك.")
        else:
            send(chat_id, message_id, "🔒 التحليل محمي بكلمة مرور. للحصول على كلمة المرور تواصل مع الإدارة: @M77A77A، ثم أرسلها للبوت في الخاص وأعد إرسال الصورة.")
        return

    try:
        raw, mime = download_photo(photos[-1]["file_id"])
        caption = message.get("caption", "")
        if len(PENDING_PHOTOS) < 8:
            PENDING_PHOTOS.append((raw, mime, caption))
            PENDING_LAST_AT = time.time()
            print(f"Queued member chart for group consensus; batch size={len(PENDING_PHOTOS)}", flush=True)
        if chat_type == "private":
            answer = analyze_images([(raw, mime, caption)])
            send(chat_id, message_id, answer)
        else:
            send(chat_id, message_id, "📥 تم استلام الصورة.")
    except Exception as exc:
        error = str(exc)
        print(f"Photo processing failed: {type(exc).__name__}: {error}", flush=True)
        try:
            send(chat_id, message_id, "🟠 تعذر استلام الصورة أو تحليلها مؤقتاً. حاول مجدداً بعد قليل.")
        except Exception as reply_exc:
            print(f"Telegram reply failed: {type(reply_exc).__name__}: {reply_exc}", flush=True)



def flush_pending_photos(force: bool = False):
    global PENDING_PHOTOS, PENDING_LAST_AT
    if not PENDING_PHOTOS or (not force and time.time() - PENDING_LAST_AT < BATCH_WINDOW_SECONDS):
        return
    batch = PENDING_PHOTOS
    PENDING_PHOTOS = []
    PENDING_LAST_AT = 0.0
    try:
        print(f"Analyzing group consensus from {len(batch)} member chart image(s)", flush=True)
        answer = analyze_images(batch)
        if ALLOWED_CHAT:
            send_plain(int(ALLOWED_CHAT), answer)
    except Exception as exc:
        print(f"Batch analysis failed: {type(exc).__name__}: {exc}", flush=True)
        if ALLOWED_CHAT:
            try:
                send_plain(int(ALLOWED_CHAT), "🟠 تعذر إكمال التحليل التجميعي لصور الأعضاء حالياً. حاولوا مجدداً بعد قليل.")
            except Exception as reply_exc:
                print(f"Telegram batch reply failed: {type(reply_exc).__name__}: {reply_exc}", flush=True)


def main():
    if not TOKEN:
        raise SystemExit("Missing TELEGRAM_BOT_TOKEN environment variable")
    if not GEMINI_API_KEY:
        raise SystemExit("Missing GEMINI_API_KEY environment variable")
    start_bridge_server()
    # Polling and webhook cannot run simultaneously for one Telegram bot token.
    telegram("deleteWebhook", {"drop_pending_updates": "false"})
    offset = None
    print("AZZAM711_TITANS_DIAGNOSTIC_20261127_02", flush=True)
    print(f"CHANNEL_ID configured: {bool(CHANNEL_ID)}; channel target: {CHANNEL_ID or 'NOT_SET'}", flush=True)
    print(f"Telegram XAUUSD worker started. GEMINI_API_KEY configured: {bool(GEMINI_API_KEY)}; configured model: {GEMINI_MODEL}", flush=True)
    while True:
        try:
            params = {"timeout": 30, "allowed_updates": json.dumps(["message", "channel_post"])}
            if offset is not None:
                params["offset"] = offset
            updates = telegram("getUpdates", params, timeout=40)
            for update in updates:
                offset = int(update["update_id"]) + 1
                message = update.get("message") or update.get("channel_post") or {}
                handle_message(message)
                flush_pending_photos()
            flush_pending_photos()
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace")
            except Exception:
                detail = "response body unavailable"
            print(f"Telegram HTTP polling error: status={exc.code}; detail={detail}", flush=True)
            time.sleep(5)
        except Exception as exc:
            print(f"Polling error: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
