#!/usr/bin/env python3
"""AZZAM711_VIP Telegram-to-MT5 local queue bridge.
Safe by default: MT5 EA must independently validate account and live-trading switch.
"""
import os, json, time, sqlite3, threading, urllib.request, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def load_env():
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line=line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            k,v=line.split("=",1); os.environ[k.strip()] = v.strip().strip('"').strip("'")
load_env()
TOKEN=os.getenv("TELEGRAM_BOT_TOKEN","").strip()
CHAT_ID=os.getenv("TELEGRAM_ALLOWED_CHAT_ID", os.getenv("TELEGRAM_CHAT_ID","")).strip()
HOST="127.0.0.1"; PORT=int(os.getenv("BRIDGE_PORT","8080"))
DB=ROOT/"vip_queue.sqlite3"; lock=threading.Lock(); offset=0
paused=False

def db():
    c=sqlite3.connect(DB,timeout=20)
    c.execute("CREATE TABLE IF NOT EXISTS commands(id INTEGER PRIMARY KEY AUTOINCREMENT,payload TEXT NOT NULL,created REAL NOT NULL,claimed INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS updates(update_id INTEGER PRIMARY KEY)")
    c.execute("CREATE TABLE IF NOT EXISTS acks(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,text TEXT,created REAL)")
    c.commit(); return c

def tg(method, data=None):
    if not TOKEN: raise RuntimeError("TELEGRAM_BOT_TOKEN غير مضبوط في .env")
    body=urllib.parse.urlencode(data or {}).encode()
    req=urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",data=body)
    with urllib.request.urlopen(req,timeout=25) as r: return json.loads(r.read().decode())

def reply(chat,text):
    if TOKEN: tg("sendMessage",{"chat_id":chat,"text":text})

def enqueue(chat,text):
    global paused
    t=text.strip(); low=t.lower()
    if low in ("/start","/help","مساعدة","الاوامر"):
        reply(chat,"AZZAM711_VIP\nالأوامر المدعومة حالياً:\n/ buy 0.01 (شراء سوق)\n/sell 0.01 (بيع سوق)\n/closeall\n/pause\n/resume\n/status\n\nإدارة الأهداف الثلاثة وتعديل الأوامر قيد الاستكمال. التداول الحقيقي متوقف افتراضياً.")
        return
    if low in ("/pause","ايقاف","إيقاف الناسخ"):
        paused=True; reply(chat,"⏸ تم إيقاف استقبال أوامر جديدة من البوت."); return
    if low in ("/resume","تشغيل","استئناف"):
        paused=False; reply(chat,"▶️ تم استئناف استقبال الأوامر."); return
    if low in ("/status","/report","حالة"):
        with db() as c: n=c.execute("SELECT COUNT(*) FROM commands WHERE claimed=0").fetchone()[0]
        reply(chat,f"AZZAM711_VIP\nالطابور: {n}\nحالة استقبال الأوامر: {'متوقف' if paused else 'نشط'}\nحالة MT5: اطلبها من لوحة MT5.")
        return
    if paused:
        reply(chat,"⏸ الناسخ متوقف. أرسل /resume للاستئناف."); return
    parts=t.replace("/","").split()
    cmd=parts[0].lower() if parts else ""
    action=None; volume=float(os.getenv("DEFAULT_LOT","0.01"))
    if cmd in ("buy","شراء","دخول_شراء"): action="BUY"
    elif cmd in ("sell","بيع","دخول_بيع"): action="SELL"
    elif low in ("/closeall","اغلاق_الكل","إغلاق_الكل"): action="CLOSE_ALL"
    if action in ("BUY","SELL") and len(parts)>1:
        try: volume=float(parts[1].replace(",","."))
        except ValueError: reply(chat,"صيغة اللوت غير صحيحة. مثال: /buy 0.01"); return
    if action is None:
        reply(chat,"⚠️ الأمر غير معروف أو غير مدعوم في هذه النسخة. أرسل /help للأوامر المتاحة."); return
    if action in ("BUY","SELL") and not (0.01 <= volume <= 5):
        reply(chat,"⚠️ اللوت خارج الحدود المسموحة (0.01 إلى 5)."); return
    payload={"action":action,"volume":volume if action in ("BUY","SELL") else 0,"chat_id":str(chat),"requested":t}
    with db() as c: c.execute("INSERT INTO commands(payload,created) VALUES(?,?)",(json.dumps(payload),time.time()))
    # لا نرسل نجاحاً قبل تأكيد التنفيذ الفعلي من MT5.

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
                if CHAT_ID and chat != CHAT_ID: continue
                text=m.get("text","")
                if text: enqueue(chat,text)
        except Exception as e:
            print("Telegram polling:",e,flush=True); time.sleep(4)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def sendj(self,obj,code=200):
        b=json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path=="/health": return self.sendj({"ok":True,"service":"AZZAM711_VIP local bridge"})
        if self.path=="/bridge/next":
            with db() as c:
                row=c.execute("SELECT id,payload FROM commands WHERE claimed=0 ORDER BY id LIMIT 1").fetchone()
                if not row: return self.sendj({"ok":True,"command":None})
                c.execute("UPDATE commands SET claimed=1 WHERE id=?",(row[0],))
            payload=json.loads(row[1])
            # Flatten fields because the current MQL5 receiver reads keys at the root.
            return self.sendj({"ok":True,"id":row[0],**payload})
        return self.sendj({"ok":False,"error":"not_found"},404)
    def do_POST(self):
        if self.path!="/bridge/ack": return self.sendj({"ok":False},404)
        try: data=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))))
        except Exception: return self.sendj({"ok":False,"error":"bad_json"},400)
        chat=str(data.get("chat_id","")); ok=bool(data.get("success")); msg=str(data.get("message",""))
        with db() as c: c.execute("INSERT INTO acks(chat_id,text,created) VALUES(?,?,?)",(chat,msg,time.time()))
        if chat:
            try: reply(chat,("✅ تم تفعيل الصفقة بنجاح\n🆔 رقم الصفقة: "+str(data.get("ticket",""))) if ok else ("❌ لم يتم تنفيذ الأمر في MT5\n"+msg))
            except Exception as e: print("ACK send error:",e,flush=True)
        return self.sendj({"ok":True})
    def do_POST_unused(self): pass

def main():
    db().close()
    print(f"AZZAM711_VIP bridge listening on http://{HOST}:{PORT}",flush=True)
    threading.Thread(target=telegram_loop,daemon=True).start()
    HTTPServer((HOST,PORT),Handler).serve_forever()
if __name__=="__main__": main()
