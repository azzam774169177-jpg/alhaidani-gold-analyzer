#!/usr/bin/env python3
"""AZZAM_711_VIP Telegram/MT5 local bridge. Existing .env and SQLite queue are preserved."""
import os, json, time, sqlite3, threading, urllib.request, urllib.parse, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def load_env():
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line=line.strip()
            if line and not line.startswith("#") and "=" in line:
                k,v=line.split("=",1); os.environ.setdefault(k.strip(),v.strip().strip('"').strip("'"))
load_env()
TOKEN=os.getenv("TELEGRAM_BOT_TOKEN","").strip()
CHAT_ID=os.getenv("TELEGRAM_ALLOWED_CHAT_ID",os.getenv("TELEGRAM_CHAT_ID","")).strip()
HOST=os.getenv("BRIDGE_HOST","0.0.0.0")
# Render injects PORT; BRIDGE_PORT remains the fallback for VPS/local installs.
PORT=int(os.getenv("PORT",os.getenv("BRIDGE_PORT","8080")))
API_KEY=os.getenv("BRIDGE_API_KEY","").strip()
# Render persistent disk is mounted at /var/data. Local/VPS installs keep the DB beside this file.
DATA_DIR=Path(os.getenv("DATA_DIR",str(ROOT)))
DATA_DIR.mkdir(parents=True,exist_ok=True)
DB=DATA_DIR/"azzam_711_vip.sqlite3"; offset=0

GUIDE="""🏆 AZZAM_711_VIP — PRIVATE CHANNEL COMMANDS

فتح السوق:
شراء مباشر [اللوت] | بيع مباشر [اللوت]
شراء [اللوت] [SL] [TP]
بيع [اللوت] [SL] [TP]
الدخول المباشر يستخدم TP=10 points وSL=10 points.

صفقة متعددة الأهداف:
شراء متعدد [اللوت] [SL] [TP1] [TP2] [TP3]
بيع متعدد [اللوت] [SL] [TP1] [TP2] [TP3]

إدارة:
تأمين الدخول [رقم الصفقة]
تعديل استوب الصفقة [رقم الصفقة] [السعر]
استوب جميع الصفقات [السعر]
تعديل هدف الصفقة [رقم الصفقة] [السعر]
هدف جميع الصفقات [السعر]
نقل الاستوب إلى الهدف [رقم الصفقة] [السعر]
نقل الاستوب إلى نقطة الدخول [رقم الصفقة]
نقل الاستوب إلى ربح محدد [رقم الصفقة] [السعر]
إغلاق الصفقة [رقم الصفقة]
إغلاق جميع الصفقات
إغلاق جميع صفقات الشراء
إغلاق جميع صفقات البيع

أوامر معلقة:
أمر شراء معلق [السعر] [اللوت] [SL] [TP]
أمر بيع معلق [السعر] [اللوت] [SL] [TP]
إلغاء الصفقة المعلقة [رقم الأمر]
إلغاء جميع الصفقات المعلقة

حماية الأهداف:
الهدف الأول [رقم الصفقة] [السعر]
الهدف الثاني [رقم الصفقة] [السعر]
الهدف الثالث [رقم الصفقة] [السعر]
الآلية المعتمدة: عند TP1 يُنقل الاستوب إلى TP1 وتستمر الصفقة بكامل اللوت. عند TP2 يُنقل الاستوب إلى TP2 وتستمر الصفقة بكامل اللوت. لا يوجد إغلاق جزئي عند TP1 أو TP2. عند TP3 تُغلق الكمية المتبقية بالكامل.

التحكم: /pause | /resume
استعلام: /status | /report | رصيد الحساب
حجز الأرباح: حجز أرباح الصفقة [رقم الصفقة] | حجز أرباح جميع الصفقات
♕ AZZAM_711_VIP — الدقة في التنفيذ | SMART PROFIT PROTECTION 🔒💰
"""

def db():
    c=sqlite3.connect(DB,timeout=20)
    c.execute("CREATE TABLE IF NOT EXISTS commands(id INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL,created REAL NOT NULL,claimed INTEGER DEFAULT 0,claim_until REAL DEFAULT 0,attempts INTEGER DEFAULT 0,acked INTEGER DEFAULT 0)")
    cols={r[1] for r in c.execute("PRAGMA table_info(commands)").fetchall()}
    for name,decl in (("claim_until","REAL DEFAULT 0"),("attempts","INTEGER DEFAULT 0"),("acked","INTEGER DEFAULT 0")):
        if name not in cols: c.execute(f"ALTER TABLE commands ADD COLUMN {name} {decl}")
    c.execute("CREATE TABLE IF NOT EXISTS updates(update_id INTEGER PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS acks(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,text TEXT,created REAL,command_id INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('paused','0')")
    c.commit(); return c

def is_paused():
    with db() as c:
        row=c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
    return bool(row and row[0]=='1')

def set_paused(value):
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES('paused',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",('1' if value else '0',))

def tg(method,data=None):
    if not TOKEN: raise RuntimeError("TELEGRAM_BOT_TOKEN غير مضبوط في .env")
    req=urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",data=urllib.parse.urlencode(data or {}).encode())
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read().decode())
def reply(chat,text):
    if TOKEN: tg("sendMessage",{"chat_id":chat,"text":text})

def nums(s):
    return [float(x.replace(",",".")) for x in re.findall(r"(?<![\w])\d+(?:[.,]\d+)?",s)]

def parse_command(t):
    s=t.strip()
    # Remove decorative emoji and punctuation so formatted Arabic command labels work.
    s=re.sub(r"[^\w\s./,-]", " ", s, flags=re.UNICODE)
    s=s.replace(":", " ")
    s=re.sub(r"\s+", " ", s).strip()
    low=s.lower(); n=nums(s)
    def pack(action,**kw): return {"action":action,**kw}
    if low in ("/buy","شراء مباشر","دخول شراء مباشر","شراء مباشر xauusd","دخول شراء مباشر xauusd"): return pack("BUY",volume=0.01,direct=True)
    if low in ("/sell","بيع مباشر","دخول بيع مباشر","بيع مباشر xauusd","دخول بيع مباشر xauusd"): return pack("SELL",volume=0.01,direct=True)
    if low.startswith("/buy ") or low.startswith("شراء مباشر "):
        return pack("BUY",volume=n[0] if n else 0.01,direct=True)
    if low.startswith("/sell ") or low.startswith("بيع مباشر "):
        return pack("SELL",volume=n[0] if n else 0.01,direct=True)
    if low in ("/closeall","closeall","إغلاق جميع الصفقات","اغلاق جميع الصفقات"): return pack("CLOSE_ALL")
    if low in ("إغلاق جميع صفقات الشراء","اغلاق جميع صفقات الشراء"): return pack("CLOSE_BUYS")
    if low in ("إغلاق جميع صفقات البيع","اغلاق جميع صفقات البيع"): return pack("CLOSE_SELLS")
    if low in ("/status","حالة الصفقات المفتوحة","حالة الصفقات"): return pack("STATUS")
    if low in ("/report","تقرير الصفقات"): return pack("REPORT")
    if low in ("رصيد الحساب","الرصيد"): return pack("ACCOUNT_INFO")
    if low.startswith("شراء متعدد ") or low.startswith("صفقة شراء الذهب"):
        if len(n)>=5: return pack("BUY",volume=n[0],sl=n[1],tp1=n[2],tp2=n[3],tp3=n[4],multi=True)
    if low.startswith("بيع متعدد ") or low.startswith("صفقة بيع الذهب"):
        if len(n)>=5: return pack("SELL",volume=n[0],sl=n[1],tp1=n[2],tp2=n[3],tp3=n[4],multi=True)
    if low.startswith("شراء ") and len(n)>=3: return pack("BUY",volume=n[0],sl=n[1],tp=n[2])
    if low.startswith("بيع ") and len(n)>=3: return pack("SELL",volume=n[0],sl=n[1],tp=n[2])
    patterns=[
      (r"(?:تعديل استوب الصفقة|تعديل وقف الخسارة للصفقة|نقل استوب الصفقة)\s+(\d+)\s+([\d.,]+)","MODIFY_SL"),
      (r"(?:تعديل هدف الصفقة|تعديل الهدف للصفقة)\s+(\d+)\s+([\d.,]+)","MODIFY_TP"),
      (r"(?:نقل الاستوب إلى الهدف|انقل الاستوب للهدف)\s+(\d+)\s+([\d.,]+)","MOVE_SL_PRICE"),
      (r"(?:نقل الاستوب إلى ربح محدد|نقل الاستوب لربح)\s+(\d+)\s+([\d.,]+)","MOVE_SL_PRICE"),
      (r"(?:نقل الاستوب إلى نقطة الدخول|تأمين الدخول)\s+(\d+)","MOVE_SL_ENTRY"),
      (r"إغلاق الصفقة\s+(\d+)","CLOSE_POSITION"),
      (r"(?:إلغاء الصفقة المعلقة|إلغاء الأمر المعلق)\s+(\d+)","CANCEL_PENDING"),
      (r"(?:الهدف الأول|tp1)\s+(\d+)\s+([\d.,]+)","SET_TP1"),
      (r"(?:الهدف الثاني|tp2)\s+(\d+)\s+([\d.,]+)","SET_TP2"),
      (r"(?:الهدف الثالث|tp3)\s+(\d+)\s+([\d.,]+)","SET_TP3"),
      (r"حجز أرباح الصفقة\s+(\d+)","PROTECT_POSITION"),
    ]
    for pat,act in patterns:
        m=re.fullmatch(pat,s,re.I)
        if m:
            vals=m.groups()
            if len(vals)==2: return pack(act,position_ticket=int(vals[0]),price=float(vals[1].replace(",",".")))
            return pack(act,position_ticket=int(vals[0]))
    m=re.fullmatch(r"(?:استوب جميع الصفقات|نقل استوب جميع الصفقات)\s+([\d.,]+)",s)
    if m:return pack("MODIFY_ALL_SL",price=float(m.group(1).replace(",",".")))
    m=re.fullmatch(r"هدف جميع الصفقات\s+([\d.,]+)",s)
    if m:return pack("MODIFY_ALL_TP",price=float(m.group(1).replace(",",".")))
    m=re.fullmatch(r"(?:أمر شراء معلق|شراء معلق)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)",s)
    if m:return pack("PENDING_BUY",entry=float(m[1].replace(",",".")),volume=float(m[2].replace(",",".")),sl=float(m[3].replace(",",".")),tp=float(m[4].replace(",",".")))
    m=re.fullmatch(r"(?:أمر بيع معلق|بيع معلق)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)",s)
    if m:return pack("PENDING_SELL",entry=float(m[1].replace(",",".")),volume=float(m[2].replace(",",".")),sl=float(m[3].replace(",",".")),tp=float(m[4].replace(",",".")))
    if low in ("إلغاء جميع الصفقات المعلقة","إلغاء جميع الأوامر المعلقة"):return pack("CANCEL_ALL_PENDING")
    if low in ("حجز أرباح جميع الصفقات","حجز أرباح جميع الصفقات المفتوحة"):return pack("PROTECT_ALL")
    return None

def enqueue(chat,text):
    low=text.strip().lower()
    if low in ("/start","/help","مساعدة","الأوامر","الاوامر"): reply(chat,GUIDE); return
    if low in ("/pause","إيقاف استقبال أوامر التداول","ايقاف الناسخ"): set_paused(True); reply(chat,"⏸ تم إيقاف استقبال أوامر التداول."); return
    if low in ("/resume","استئناف استقبال أوامر التداول","استئناف"): set_paused(False); reply(chat,"▶️ تم استئناف استقبال أوامر التداول."); return
    if is_paused() and low not in ("/status","/report","رصيد الحساب","الرصيد"): reply(chat,"⏸ استقبال أوامر التداول متوقف حالياً."); return
    p=parse_command(text)
    if not p: reply(chat,"❌ الأمر غير معروف أو صياغته غير صحيحة. أرسل /help لعرض الصيغ."); return
    if p.get("volume",0)>0 and not (0.01<=p["volume"]<=5): reply(chat,"❌ اللوت خارج الحدود المسموحة."); return
    p.update(chat_id=str(chat),requested=text)
    with db() as c:c.execute("INSERT INTO commands(payload,created) VALUES(?,?)",(json.dumps(p,ensure_ascii=False),time.time()))

def telegram_loop():
    global offset
    while True:
        try:
            data=tg("getUpdates",{"timeout":20,"offset":offset})
            for u in data.get("result",[]):
                offset=max(offset,u["update_id"]+1); m=u.get("message") or u.get("channel_post")
                if not m: continue
                chat=str(m.get("chat",{}).get("id",""))
                if CHAT_ID and chat!=CHAT_ID: continue
                if m.get("text"): enqueue(chat,m["text"])
        except Exception as e: print("Telegram polling:",e,flush=True); time.sleep(4)

class Handler(BaseHTTPRequestHandler):
    def authorized(self):
        return bool(API_KEY) and self.headers.get("X-API-Key","")==API_KEY
    def log_message(self,format,*args):
        print("HTTP:", format % args, flush=True)
    def sendj(self,obj,code=200):
        b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.startswith("/bridge/") and not self.authorized(): return self.sendj({"ok":False,"error":"unauthorized"},401)
        if self.path=="/health": return self.sendj({"ok":True,"service":"AZZAM_711_VIP local bridge","paused":is_paused()})
        if self.path=="/bridge/next":
            with db() as c:
                row=c.execute("SELECT id,payload FROM commands WHERE acked=0 AND (claimed=0 OR claim_until<?) ORDER BY id LIMIT 1",(time.time(),)).fetchone()
                if not row:return self.sendj({"ok":True,"command":None})
                c.execute("UPDATE commands SET claimed=1,claim_until=?,attempts=attempts+1 WHERE id=?",(time.time()+30,row[0]))
            payload=json.loads(row[1])
            # Keep nested command and mirror its fields at root for the MT5 EA.
            return self.sendj({"ok":True,"id":row[0],"command_id":row[0],"command":payload,**payload})
        return self.sendj({"ok":False,"error":"not_found"},404)
    def do_POST(self):
        if self.path.startswith("/bridge/") and not self.authorized(): return self.sendj({"ok":False,"error":"unauthorized"},401)
        if self.path!="/bridge/ack":return self.sendj({"ok":False},404)
        print("ACK: POST /bridge/ack received",flush=True)
        try:
            length=int(self.headers.get("Content-Length","0"))
            if length<=0 or length>65536:return self.sendj({"ok":False,"error":"invalid_length"},400)
            data=json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data,dict):raise ValueError("JSON body must be an object")
        except Exception as e:
            print("ACK: invalid request body:",str(e),flush=True)
            return self.sendj({"ok":False,"error":"bad_json"},400)
        chat=str(data.get("chat_id","")); ok=bool(data.get("success")); msg=str(data.get("message","")); command_id=int(data.get("command_id",0) or 0)
        with db() as c:
            c.execute("INSERT INTO acks(chat_id,text,created,command_id) VALUES(?,?,?,?)",(chat,msg,time.time(),command_id or None))
            if command_id>0:c.execute("UPDATE commands SET acked=1,claimed=1,claim_until=0 WHERE id=?",(command_id,))
        print("ACK: saved successfully; Telegram reply requested="+("yes" if bool(chat) else "no"),flush=True)
        if chat:
            try:reply(chat,msg if msg else ("✅ تم تنفيذ الأمر وتأكيده من MT5." if ok else "❌ لم يتم تأكيد تنفيذ الأمر من المنصة."))
            except Exception as e:print("ACK send error:",e,flush=True)
        return self.sendj({"ok":True,"ack_saved":True})
def main():
    if not TOKEN or not CHAT_ID or not API_KEY or len(API_KEY)<32:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_CHAT_ID and a random BRIDGE_API_KEY (32+ chars) in .env.")
    db().close()
    server=ThreadingHTTPServer((HOST,PORT),Handler)
    print(f"AZZAM711 VIP ONLINE bridge listening on {HOST}:{PORT}; public TLS must be provided by Caddy.",flush=True)
    threading.Thread(target=telegram_loop,daemon=True).start()
    server.serve_forever()
if __name__=="__main__":main()
