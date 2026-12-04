#!/usr/bin/env python3
"""AZZAM711_VIP Telegram/MT5 bridge. Trading remains disabled in the EA until verified."""
import os, json, time, sqlite3, threading, urllib.request, urllib.parse, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def load_env():
    p=ROOT/".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line=line.strip()
            if line and not line.startswith("#") and "=" in line:
                k,v=line.split("=",1); os.environ[k.strip()]=v.strip().strip('"').strip("'")
load_env()
TOKEN=os.getenv("TELEGRAM_BOT_TOKEN","").strip()
CHAT_ID=os.getenv("TELEGRAM_ALLOWED_CHAT_ID",os.getenv("TELEGRAM_CHAT_ID","")).strip()
HOST="127.0.0.1"; PORT=int(os.getenv("BRIDGE_PORT","8080"))
DB=ROOT/"vip_queue.sqlite3"; paused=False; offset=0
NUM=r"(-?\d+(?:[.,]\d+)?)"
def db():
    c=sqlite3.connect(DB,timeout=20)
    c.execute("CREATE TABLE IF NOT EXISTS commands(id INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL,created REAL NOT NULL,claimed INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS acks(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,text TEXT,created REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS seen(update_id INTEGER PRIMARY KEY)")
    c.commit(); return c
def tg(method,data=None):
    if not TOKEN: raise RuntimeError("رمز البوت غير مضبوط في ملف .env")
    req=urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",data=urllib.parse.urlencode(data or {}).encode())
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read().decode())
def reply(chat,msg):
    if TOKEN: tg("sendMessage",{"chat_id":chat,"text":msg})
def num(s):
    return float(s.replace(",",".")) if s else None
def parse(text,chat):
    t=text.strip(); low=t.lower()
    if low in ("/pause","إيقاف استقبال أوامر التداول","إيقاف الناسخ","ايقاف"): return {"action":"PAUSE"}
    if low in ("/resume","استئناف استقبال أوامر التداول","استئناف","تشغيل"): return {"action":"RESUME"}
    if low in ("/status","حالة الصفقات المفتوحة","/report","تقرير الصفقات","رصيد الحساب"): 
        a="ACCOUNT" if "رصيد" in t else ("REPORT" if "تقرير" in t or "/report" in low else "POSITIONS")
        return {"action":a}
    if low in ("/help","/start","مساعدة","الأوامر","الاوامر"): return {"action":"HELP"}
    if re.search(r"دخول\s+شراء\s+مباشر|شراء\s+مباشر|^/buy\b",low):
        return {"action":"BUY","volume":float(os.getenv("DEFAULT_LOT","0.01")),"direct":True}
    if re.search(r"دخول\s+بيع\s+مباشر|بيع\s+مباشر|^/sell\b",low):
        return {"action":"SELL","volume":float(os.getenv("DEFAULT_LOT","0.01")),"direct":True}
    if "صفقة شراء" in t or "صفقه شراء" in t: side="BUY"
    elif "صفقة بيع" in t or "صفقه بيع" in t: side="SELL"
    else: side=None
    def field(*labels):
        for label in labels:
            m=re.search(label+r"\s*[:：]?\s*"+NUM,t,re.I)
            if m: return num(m.group(1))
        return None
    if side:
        vals={"entry":field("الدخول"),"tp1":field("الهدف الأول","الهدف الاول"),"tp2":field("الهدف الثاني","الهدف الثاني"),"tp3":field("الهدف الثالث","الهدف الثالث","الهدف"),"sl":field("الاستوب","استوب","وقف الخسارة")}
        if any(v is None for v in vals.values()): raise ValueError("إشارة الصفقة تحتاج الدخول وTP1 وTP2 وTP3 والاستوب.")
        return {"action":side+"_SIGNAL","volume":float(os.getenv("DEFAULT_LOT","0.01")),**vals}
    patterns=[
      (r"تأمين الدخول|نقل الاستوب إلى نقطة الدخول|نقل الاستوب لنقطة الدخول","BREAK_EVEN"),
      (r"استوب جميع الصفقات","SL_ALL"),(r"تعديل استوب الصفقة","SL_ONE"),
      (r"هدف جميع الصفقات","TP_ALL"),(r"تعديل هدف الصفقة","TP_ONE"),
      (r"إغلاق جميع صفقات الشراء|اغلاق جميع صفقات الشراء","CLOSE_BUYS"),
      (r"إغلاق جميع صفقات البيع|اغلاق جميع صفقات البيع","CLOSE_SELLS"),
      (r"إغلاق جميع الصفقات|اغلاق الكل|/closeall","CLOSE_ALL"),
      (r"إغلاق الصفقة|اغلاق الصفقة","CLOSE_ONE"),
      (r"إلغاء جميع الصفقات المعلقة","CANCEL_PENDING_ALL"),
      (r"إلغاء الصفقة المعلقة","CANCEL_PENDING"),
      (r"أمر شراء معلق","PENDING_BUY"),(r"أمر بيع معلق","PENDING_SELL"),
      (r"نقل الاستوب إلى ربح محدد|حجز أرباح الصفقة","LOCK_PROFIT_ONE"),
      (r"حجز أرباح جميع الصفقات","LOCK_PROFIT_ALL"),
      (r"حالة الصفقات المفتوحة","POSITIONS"),(r"تقرير الصفقات","REPORT"),(r"رصيد الحساب","ACCOUNT")
    ]
    for pat,act in patterns:
        if re.search(pat,t,re.I):
            d={"action":act}
            # Numeric arguments are read in order: ticket, price/SL/TP, volume.
            nums=[num(x) for x in re.findall(NUM,t)]
            if act.endswith("_ONE") or act in ("CANCEL_PENDING",):
                if nums: d["ticket"]=int(nums[0])
                if len(nums)>1: d["price"]=nums[1]
            elif act in ("SL_ALL","TP_ALL","LOCK_PROFIT_ALL"):
                if nums: d["price"]=nums[0]
            elif act.startswith("PENDING_"):
                # Format: أمر شراء معلق: entry TP SL
                if len(nums)<3: raise ValueError("أرسل سعر الدخول ثم الهدف ثم الاستوب.")
                d.update(entry=nums[0],tp=nums[1],sl=nums[2],volume=float(os.getenv("DEFAULT_LOT","0.01")))
            return d
    raise ValueError("صيغة الأمر غير واضحة. استخدم /help أو قالب الأوامر المعتمد.")
def enqueue(chat,text):
    global paused
    if text.strip() in ("/help","/start","مساعدة","الأوامر","الاوامر"):
        reply(chat,"AZZAM711_VIP\nأرسل إشارة شراء/بيع مع الدخول وTP1 وTP2 وTP3 والاستوب، أو دخول شراء/بيع مباشر.\nإدارة: تأمين الدخول، تعديل استوب/هدف، إغلاق الصفقة/الكل، أوامر معلقة، حجز أرباح، حالة الصفقات، التقرير، الرصيد.\nTP1: نقل SL إلى TP1 دون إغلاق أي حجم. TP2: نقل SL إلى TP2 دون إغلاق. TP3: إغلاق كامل.")
        return
    try: cmd=parse(text,chat)
    except Exception as e: reply(chat,"⚠️ "+str(e)); return
    if cmd["action"]=="PAUSE":
        paused=True; reply(chat,"⏸ تم إيقاف استقبال أوامر التداول الجديدة."); return
    if cmd["action"]=="RESUME":
        paused=False; reply(chat,"▶️ تم استئناف استقبال الأوامر."); return
    if paused and cmd["action"] not in ("POSITIONS","REPORT","ACCOUNT"):
        reply(chat,"⏸ الناسخ متوقف. أرسل استئناف استقبال أوامر التداول."); return
    cmd.update(chat_id=str(chat),requested=text,created=int(time.time()))
    with db() as c: cur=c.execute("INSERT INTO commands(payload,created) VALUES(?,?)",(json.dumps(cmd,ensure_ascii=False),time.time()))
    print("Queued command",cur.lastrowid,cmd["action"],flush=True)
    reply(chat,"📥 تم استلام الأمر وإرساله إلى MT5. سيصل تأكيد التنفيذ بعد رد المنصة.")
def telegram_loop():
    global offset
    while True:
        try:
            data=tg("getUpdates",{"timeout":20,"offset":offset})
            for u in data.get("result",[]):
                offset=max(offset,u["update_id"]+1)
                m=u.get("message") or u.get("channel_post")
                if not m: continue
                chat=str(m.get("chat",{}).get("id",""))
                if CHAT_ID and chat!=CHAT_ID: continue
                if m.get("text"): enqueue(chat,m["text"])
        except Exception as e: print("Telegram polling:",e,flush=True); time.sleep(4)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def sendj(self,obj,code=200):
        b=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path=="/health": return self.sendj({"ok":True,"service":"AZZAM711_VIP","paused":paused})
        if self.path=="/bridge/next":
            with db() as c:
                row=c.execute("SELECT id,payload FROM commands WHERE claimed=0 ORDER BY id LIMIT 1").fetchone()
                if not row: return self.sendj({"ok":True,"command":None})
                c.execute("UPDATE commands SET claimed=1 WHERE id=?",(row[0],))
            return self.sendj({"ok":True,"id":row[0],"command":json.loads(row[1])})
        return self.sendj({"ok":False,"error":"not_found"},404)
    def do_POST(self):
        if self.path!="/bridge/ack": return self.sendj({"ok":False},404)
        try: d=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))))
        except Exception: return self.sendj({"ok":False,"error":"bad_json"},400)
        chat=str(d.get("chat_id","")); ok=bool(d.get("success")); msg=str(d.get("message",""))
        with db() as c: c.execute("INSERT INTO acks(chat_id,text,created) VALUES(?,?,?)",(chat,msg,time.time()))
        if chat:
            try:
                if d.get("query"): out=msg
                elif ok and d.get("ticket"): out="✅ تم تفعيل الصفقة بنجاح\n🆔 رقم الصفقة: "+str(d["ticket"])
                elif ok: out="✅ تم تنفيذ الأمر في MT5.\n"+msg
                else: out="❌ لم يتم تنفيذ الأمر في MT5.\n"+msg
                reply(chat,out)
            except Exception as e: print("ACK send error:",e,flush=True)
        return self.sendj({"ok":True})
def main():
    if not TOKEN: raise SystemExit("ضع TELEGRAM_BOT_TOKEN في .env دون مشاركته مع أحد.")
    db().close()
    print(f"AZZAM711_VIP bridge listening on http://{HOST}:{PORT}",flush=True)
    threading.Thread(target=telegram_loop,daemon=True).start()
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
if __name__=="__main__": main()
