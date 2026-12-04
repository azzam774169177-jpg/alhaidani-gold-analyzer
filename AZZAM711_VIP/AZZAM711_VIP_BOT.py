#!/usr/bin/env python3
"""AZZAM711_VIP Telegram-to-MT5 local queue bridge.
Safe by default: MT5 EA must independently validate account and live-trading switch.
"""
import os, json, time, sqlite3, threading, urllib.request, urllib.parse, re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def load_env():
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ[k.strip()] = v.strip().strip('"').strip("'")

load_env()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_ALLOWED_CHAT_ID", os.getenv("TELEGRAM_CHAT_ID", "")).strip()
HOST = "127.0.0.1"
PORT = int(os.getenv("BRIDGE_PORT", "8080"))
DB = ROOT / "vip_queue.sqlite3"
lock = threading.Lock()
offset = 0
paused = False

# Full operator reference. Features are only executable when the matching MT5 EA
# handler is installed and tested; the bot never reports an unconfirmed action.
COMMAND_GUIDE = """🏆 AZZAM711_VIP
♕ الدقة في التنفيذ | الاحتراف في الإدارة

【1】 فتح الصفقات
🟢 شراء الذهب XAUUSD: شراء [الدخول] [TP1] [TP2] [TP3] [SL]
🔴 بيع الذهب XAUUSD: بيع [الدخول] [TP1] [TP2] [TP3] [SL]

【2】 الدخول المباشر
🟢 شراء مباشر: /buy 0.01
🔴 بيع مباشر: /sell 0.01
الإعداد التلقائي المقصود: TP 10 Points وSL 10 Points (بانتظار مطابقة مواصفات رمز XAUUSD).

【3】 تأمين الدخول
تأمين الدخول [رقم الصفقة]

【4】 تعديل الاستوب
تعديل استوب الصفقة [رقم الصفقة] [السعر]
استوب جميع الصفقات [السعر]

【5】 تعديل الأهداف
تعديل هدف الصفقة [رقم الصفقة] [السعر]
هدف جميع الصفقات [السعر]

【6】 الإغلاق
إغلاق الصفقة [رقم الصفقة]
/closeall — إغلاق جميع صفقات AZZAM711_VIP
إغلاق جميع صفقات الشراء
إغلاق جميع صفقات البيع

【7】 الأوامر المعلقة
أمر شراء معلق [السعر] [اللوت] [SL] [TP]
أمر بيع معلق [السعر] [اللوت] [SL] [TP]
إلغاء الصفقة المعلقة [رقم الأمر]
إلغاء جميع الصفقات المعلقة

【8】 إدارة الأهداف
الهدف الأول [رقم الصفقة] [السعر]
الهدف الثاني [رقم الصفقة] [السعر]
الهدف الثالث [رقم الصفقة] [السعر]
نقل الاستوب إلى نقطة الدخول [رقم الصفقة]
نقل الاستوب إلى ربح محدد [رقم الصفقة] [السعر]

【9】 التحكم بالناسخ
/pause — إيقاف استقبال أوامر التداول
/resume — استئناف استقبال أوامر التداول

【10】 الاستعلام
/status — حالة الصفقات (تحتاج دعم EA)
 /report — تقرير الصفقات (تحتاج دعم EA)
رصيد الحساب (تحتاج دعم EA)

【11】 حجز الأرباح
حجز أرباح الصفقة [رقم الصفقة]
حجز أرباح جميع الصفقات
حجز أرباح الهدف الأول مع استمرار الصفقة

آلية الأهداف المعتمدة:
TP1: نقل الاستوب فقط، مع إبقاء كامل حجم الصفقة.
TP2: نقل الاستوب إلى مستوى الربح الثاني، مع إبقاء كامل حجم الصفقة.
TP3: إغلاق كامل الكمية المتبقية.

تنبيه: لا تُنفّذ الأوامر غير المدعومة في EA الحالي. لا يُرسل البوت رسالة نجاح إلا بعد تأكيد MT5.
"""

def db():
    c = sqlite3.connect(DB, timeout=20)
    c.execute("CREATE TABLE IF NOT EXISTS commands(id INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL,created REAL NOT NULL,claimed INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS updates(update_id INTEGER PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS acks(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,text TEXT,created REAL)")
    c.commit()
    return c

def tg(method, data=None):
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN غير مضبوط في .env")
    body = urllib.parse.urlencode(data or {}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}", data=body)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())

def reply(chat, text):
    if TOKEN:
        tg("sendMessage", {"chat_id": chat, "text": text})

def enqueue(chat, text):
    global paused
    t = text.strip()
    low = t.lower()

    if low in ("/start", "/help", "مساعدة", "الاوامر", "الأوامر"):
        reply(chat, COMMAND_GUIDE)
        return
    if low in ("/pause", "ايقاف", "إيقاف الناسخ", "إيقاف استقبال أوامر التداول"):
        paused = True
        reply(chat, "⏸ تم إيقاف استقبال أوامر التداول.")
        return
    if low in ("/resume", "تشغيل", "استئناف", "استئناف استقبال أوامر التداول"):
        paused = False
        reply(chat, "▶️ تم استئناف استقبال أوامر التداول بنجاح.")
        return
    if low in ("/status", "/report", "حالة", "تقرير الصفقات", "رصيد الحساب"):
        reply(chat, "📊 هذا الاستعلام يتطلب دعماً مباشراً من EA؛ لا تتوفر بيانات MT5 في نسخة البوت وحدها.")
        return
    if paused:
        reply(chat, "⏸ استقبال أوامر التداول متوقف حالياً.")
        return

    parts = t.replace("/", "").split()
    cmd = parts[0].lower() if parts else ""
    action = None
    volume = float(os.getenv("DEFAULT_LOT", "0.01"))

    if cmd in ("buy", "شراء", "دخول_شراء", "شراء_مباشر", "دخول"):
        action = "BUY"
    elif cmd in ("sell", "بيع", "دخول_بيع", "بيع_مباشر"):
        action = "SELL"
    elif low in ("/closeall", "closeall", "اغلاق_الكل", "إغلاق_الكل", "إغلاق جميع الصفقات"):
        action = "CLOSE_ALL"

    # Individual position management. Ticket numbers are MT5 position tickets.
    m = re.fullmatch(r"(?:تعديل\\s+استوب\\s+الصفقة|تعديل\\s+وقف\\s+الصفقة)\\s+(\\d+)\\s+([0-9]+(?:[.,][0-9]+)?)", t)
    if m:
        action, position_ticket, price = "MODIFY_SL", int(m.group(1)), float(m.group(2).replace(",", "."))
    else:
        m = re.fullmatch(r"تعديل\\s+هدف\\s+الصفقة\\s+(\\d+)\\s+([0-9]+(?:[.,][0-9]+)?)", t)
        if m:
            action, position_ticket, price = "MODIFY_TP", int(m.group(1)), float(m.group(2).replace(",", "."))
        else:
            m = re.fullmatch(r"إغلاق\\s+الصفقة\\s+(\\d+)", t)
            if m:
                action, position_ticket, price = "CLOSE_POSITION", int(m.group(1)), 0.0

    if action in ("BUY", "SELL") and len(parts) > 1:
        try:
            volume = float(parts[1].replace(",", "."))
        except ValueError:
            reply(chat, "❌ صيغة اللوت غير صحيحة. مثال: /buy 0.01")
            return
    if action is None:
        reply(chat, "⚠️ هذا الأمر مسجل ضمن دليل AZZAM711_VIP لكنه غير مفعّل للتنفيذ حتى يكتمل معالج MT5 ويُختبر. لم يتم إرسال أي أمر.")
        return
    if action in ("BUY", "SELL") and not (0.01 <= volume <= 5):
        reply(chat, "⚠️ اللوت خارج الحدود المسموحة (0.01 إلى 5).")
        return

    payload = {
        "action": action,
        "volume": volume if action in ("BUY", "SELL") else 0,
        "position_ticket": position_ticket if action in ("MODIFY_SL", "MODIFY_TP", "CLOSE_POSITION") else 0,
        "price": price if action in ("MODIFY_SL", "MODIFY_TP") else 0,
        "chat_id": str(chat),
        "requested": t
    }
    with db() as c:
        c.execute("INSERT INTO commands(payload, created) VALUES(?, ?)", (json.dumps(payload), time.time()))
    # لا نرسل نجاحاً قبل تأكيد التنفيذ الفعلي من MT5.

def telegram_loop():
    global offset
    while True:
        try:
            data = tg("getUpdates", {"timeout": 20, "offset": offset})
            for u in data.get("result", []):
                offset = max(offset, u["update_id"] + 1)
                m = u.get("message") or u.get("channel_post")
                if not m:
                    continue
                chat = str(m.get("chat", {}).get("id", ""))
                if CHAT_ID and chat != CHAT_ID:
                    continue
                msg = m.get("text", "")
                if msg:
                    enqueue(chat, msg)
        except Exception as e:
            print("Telegram polling:", e, flush=True)
            time.sleep(4)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def sendj(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/health":
            return self.sendj({"ok": True, "service": "AZZAM711_VIP local bridge"})
        if self.path == "/bridge/next":
            with db() as c:
                row = c.execute("SELECT id, payload FROM commands WHERE claimed=0 ORDER BY id LIMIT 1").fetchone()
                if not row:
                    return self.sendj({"ok": True, "command": None})
                c.execute("UPDATE commands SET claimed=1 WHERE id=?", (row[0],))
            payload = json.loads(row[1])
            return self.sendj({"ok": True, "id": row[0], **payload})
        return self.sendj({"ok": False, "error": "not_found"}, 404)

    def do_POST(self):
        if self.path != "/bridge/ack":
            return self.sendj({"ok": False}, 404)
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        except Exception:
            return self.sendj({"ok": False, "error": "bad_json"}, 400)
        chat = str(data.get("chat_id", ""))
        ok = bool(data.get("success"))
        msg = str(data.get("message", ""))
        with db() as c:
            c.execute("INSERT INTO acks(chat_id, text, created) VALUES(?, ?, ?)", (chat, msg, time.time()))
        if chat:
            try:
                if ok:
                    response = "✅ تم تفعيل الصفقة بنجاح\n🆔 رقم الصفقة: " + str(data.get("ticket", ""))
                else:
                    response = "❌ تعذر تنفيذ الأمر.\nالسبب: " + (msg or "لم يتم تأكيد التنفيذ من المنصة.")
                reply(chat, response)
            except Exception as e:
                print("ACK send error:", e, flush=True)
        return self.sendj({"ok": True})

def main():
    db().close()
    print(f"AZZAM711_VIP bridge listening on http://{HOST}:{PORT}", flush=True)
    threading.Thread(target=telegram_loop, daemon=True).start()
    HTTPServer((HOST, PORT), Handler).serve_forever()

if __name__ == "__main__":
    main()
