"""VIP XAUUSD: Telegram channel receiver + authenticated local MT5 command queue.
Standard-library only. Run ONE instance per Telegram bot token.
"""
from __future__ import annotations
import hashlib, hmac, json, os, re, sqlite3, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

ROOT = os.path.dirname(os.path.abspath(__file__))
def load_env():
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line=line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            k,v=line.split("=",1)
            # Values in this service's .env are authoritative on every start.
            os.environ[k.strip()] = v.strip().strip('"').strip("'")
load_env()
TOKEN=os.getenv("TELEGRAM_BOT_TOKEN","").strip()
CHANNEL_ID=os.getenv("TELEGRAM_CHANNEL_ID","-1001616457895").strip()
SECRET=os.getenv("BRIDGE_SHARED_SECRET","").strip()
PORT=int(os.getenv("BRIDGE_PORT","8080"))
MAX_AGE=int(os.getenv("BRIDGE_MAX_SIGNAL_AGE","180"))
DB=os.path.join(ROOT,"vip_queue.sqlite3")
LOCK=threading.Lock()
BASE=f"https://api.telegram.org/bot{TOKEN}/"

def db():
    c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS commands(
      id TEXT PRIMARY KEY, created REAL NOT NULL, payload TEXT NOT NULL, acked REAL,
      result_status TEXT, result_message TEXT)""")
    cols={r["name"] for r in c.execute("PRAGMA table_info(commands)")}
    if "result_status" not in cols: c.execute("ALTER TABLE commands ADD COLUMN result_status TEXT")
    if "result_message" not in cols: c.execute("ALTER TABLE commands ADD COLUMN result_message TEXT")
    c.commit(); return c

def enqueue(command):
    key=f'{command["telegram_chat_id"]}:{command["telegram_message_id"]}'
    with LOCK:
        c=db()
        try:
            c.execute("INSERT OR IGNORE INTO commands(id,created,payload) VALUES(?,?,?)",
                      (key,time.time(),json.dumps(command,ensure_ascii=False)))
            c.commit()
        finally: c.close()

def number_after(text, labels):
    for label in labels:
        m=re.search(rf"(?:{label})(?:ك)?\s*[:：=@-]?\s*([0-9]+(?:[.,][0-9]+)?)",text,re.I)
        if m: return float(m.group(1).replace(",","."))
    return None

def parse_command(text):
    """Parse Arabic/English VIP channel commands into MT5 actions."""
    t=(text or "").replace("٫",".").replace("٬","").strip()
    low=t.lower()
    if not t: return None

    def has(*patterns):
        return any(re.search(p,t,re.I) for p in patterns)
    def ticket():
        m=re.search(r"(?:رقم\s*الصفقة|الصفقة|ticket|#)\s*[:：#-]?\s*(\d+)",t,re.I)
        return int(m.group(1)) if m else 0
    def price(labels):
        return number_after(t,labels)

    # Copier controls / account queries
    if has(r"إيقاف\s*(?:الناسخ|استقبال|التداول)",r"\bPAUSE\b"):
        return {"action":"PAUSE"}
    if has(r"استئناف\s*(?:الناسخ|استقبال|التداول)",r"\bRESUME\b"):
        return {"action":"RESUME"}
    if has(r"حالة\s*(?:الصفقات|التداول|الحساب)",r"الصفقات\s*المفتوحة",r"\bSTATUS\b"):
        return {"action":"STATUS"}
    if has(r"تقرير\s*(?:الصفقات|اليوم)",r"\bREPORT\b"):
        return {"action":"REPORT"}
    if has(r"رصيد\s*(?:الحساب)?",r"\bBALANCE\b"):
        return {"action":"BALANCE"}

    # Bulk and single close commands
    if has(r"إغلاق\s*(?:جميع|كل)\s*(?:الصفقات)?\s*(?:شراء|BUY)",r"\bCLOSE_ALL_BUY\b"):
        return {"action":"CLOSE_ALL_BUY"}
    if has(r"إغلاق\s*(?:جميع|كل)\s*(?:الصفقات)?\s*(?:بيع|SELL)",r"\bCLOSE_ALL_SELL\b"):
        return {"action":"CLOSE_ALL_SELL"}
    if has(r"إغلاق\s*(?:جميع|كل)\s*(?:الصفقات)?",r"\bCLOSE_ALL\b"):
        return {"action":"CLOSE_ALL"}
    if has(r"إغلاق\s*(?:الصفقة|صفقة)",r"\bCLOSE\b"):
        n=ticket()
        return {"action":"CLOSE","ticket":n} if n else None

    # Pending-order cancellation
    if has(r"إلغاء\s*(?:جميع|كل)\s*(?:الأوامر|الصفقات)?\s*(?:المعلقة|المعلق)",r"\bCANCEL_ALL_PENDING\b"):
        return {"action":"CANCEL_ALL_PENDING"}
    if has(r"إلغاء\s*(?:الأمر|الصفقة)\s*المعلق",r"\bCANCEL_PENDING\b"):
        n=ticket()
        return {"action":"CANCEL_PENDING","ticket":n} if n else None

    # Modify SL / TP and lock profit
    if has(r"تعديل\s*(?:وقف\s*الخسارة|الاستوب)",r"\bSET_SL\b"):
        p=price([r"وقف\s*الخسارة",r"الاستوب",r"\bSL\b"])
        if p is None: return None
        if has(r"جميع|كل\s*الصفقات"): return {"action":"SET_SL_ALL","stop_loss":p}
        n=ticket()
        return {"action":"SET_SL","ticket":n,"stop_loss":p} if n else None
    if has(r"تعديل\s*(?:الهدف|جني\s*الربح)",r"\bSET_TP\b"):
        p=price([r"الهدف",r"جني\s*الربح",r"\bTP\b"])
        if p is None: return None
        if has(r"جميع|كل\s*الصفقات"): return {"action":"SET_TP_ALL","target":p}
        n=ticket()
        return {"action":"SET_TP","ticket":n,"target":p} if n else None
    if has(r"تأمين\s*(?:الدخول|الصفقة)",r"نقل\s*الاستوب\s*(?:للدخول|إلى\s*الدخول)",r"\bMOVE_SL_TO_ENTRY\b"):
        n=ticket()
        return {"action":"LOCK_ENTRY_ALL"} if has(r"جميع|كل\s*الصفقات") else ({"action":"LOCK_ENTRY","ticket":n} if n else None)
    if has(r"حجز\s*(?:الأرباح|الربح)",r"تأمين\s*الأرباح",r"\bLOCK_PROFIT\b"):
        p=price([r"إلى",r"عند",r"ربح"])
        if has(r"جميع|كل\s*الصفقات"): return {"action":"LOCK_PROFIT_ALL","price":p or 0}
        n=ticket()
        return {"action":"LOCK_PROFIT","ticket":n,"price":p or 0} if n else None

    # New entries: direct market or pending/price-defined
    if not has(r"\bXAUUSD\b|ذهب|GOLD",r"شراء|بيع|\bBUY\b|\bSELL\b"): return None
    side="BUY" if has(r"\bBUY\b|شراء|\bLONG\b") else ("SELL" if has(r"\bSELL\b|بيع|\bSHORT\b") else "")
    if not side: return None
    if has(r"مباشر|فوري|سوق",r"\bMARKET\b|\bDIRECT\b"):
        return {"action":"OPEN_DIRECT","symbol":"XAUUSD","side":side,
                "direct_distance":10.0}
    entry=price([r"ENTRY",r"الدخول",r"دخول",r"منطقة الدخول"])
    sl=price([r"STOP\s*LOSS",r"\bSL\b",r"استوب",r"وقف الخسارة"])
    tp1=price([r"TP\s*1",r"TP1",r"الهدف\s*الأول",r"هدف\s*1"])
    tp2=price([r"TP\s*2",r"TP2",r"الهدف\s*الثاني",r"هدف\s*2"])
    tp3=price([r"TP\s*3",r"TP3",r"الهدف\s*الثالث",r"هدف\s*3"])
    if tp1 and tp2 and tp3 and entry and sl:
        valid=(sl<entry<tp1<tp2<tp3) if side=="BUY" else (tp3<tp2<tp1<entry<sl)
        if not valid: return None
        return {"action":"OPEN_MULTI","symbol":"XAUUSD","side":side,
                "entry":entry,"stop_loss":sl,"tp1":tp1,"tp2":tp2,"tp3":tp3}
    tp=price([r"TAKE\s*PROFIT",r"\bTP\b",r"الهدف",r"هدف"])
    if has(r"معلق",r"\bPENDING\b") and entry and sl and tp:
        valid=(sl<entry<tp) if side=="BUY" else (tp<entry<sl)
        if not valid: return None
        return {"action":"OPEN_PENDING","symbol":"XAUUSD","side":side,
                "entry":entry,"stop_loss":sl,"target":tp}
    if entry and sl and tp:
        valid=(sl<entry<tp) if side=="BUY" else (tp<entry<sl)
        if not valid: return None
        return {"action":"OPEN","symbol":"XAUUSD","side":side,
                "entry":entry,"stop_loss":sl,"target":tp}
    return None

def parse_signal(text):
    # Backward-compatible alias for older integrations.
    return parse_command(text)

def telegram_call(method, payload=None):
    data=json.dumps(payload or {}).encode()
    req=Request(BASE+method,data=data,headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=35) as r: return json.loads(r.read().decode())

def send_channel_message(message):
    if not TOKEN or not CHANNEL_ID: return
    telegram_call("sendMessage", {"chat_id": CHANNEL_ID, "text": message})

def handle_update(update):
    post=update.get("channel_post") or update.get("edited_channel_post")
    if not post: return
    chat=str(post.get("chat",{}).get("id",""))
    if chat!=CHANNEL_ID: return
    msg_id=str(post.get("message_id",""))
    parsed=parse_signal(post.get("text") or post.get("caption") or "")
    if not parsed:
        print(f"VIP: ignored unsupported/incomplete channel post {msg_id}",flush=True); return
    parsed.update(telegram_chat_id=chat,telegram_message_id=msg_id)
    enqueue(parsed)
    print(f"VIP: queued action={parsed.get('action')} message={msg_id}",flush=True)

def telegram_worker():
    if not TOKEN: raise RuntimeError("TELEGRAM_BOT_TOKEN is missing in .env")
    offset=0
    while True:
        try:
            result=telegram_call("getUpdates",{"offset":offset,"timeout":25,
                 "allowed_updates":["channel_post","edited_channel_post"]})
            if not result.get("ok"): raise RuntimeError("Telegram getUpdates failed")
            for u in result.get("result",[]):
                offset=max(offset,int(u["update_id"])+1)
                handle_update(u)
        except Exception as e:
            print("VIP Telegram receiver error:",type(e).__name__,str(e)[:250],flush=True)
            time.sleep(3)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): print("VIP bridge:",fmt%args,flush=True)
    def reply(self,status,obj):
        b=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(b))); self.send_header("Cache-Control","no-store")
        self.end_headers(); self.wfile.write(b)
    def authorized(self):
        got=self.headers.get("Authorization","")
        return bool(SECRET) and hmac.compare_digest(got,"Bearer "+SECRET)
    def do_GET(self):
        path=urlparse(self.path).path
        if path=="/health": return self.reply(200,{"ok":True,"service":"VIP XAUUSD"})
        if path!="/bridge/next": return self.reply(404,{"error":"not_found"})
        if not self.authorized(): return self.reply(401,{"error":"unauthorized"})
        with LOCK:
            c=db()
            try:
                now=time.time()
                c.execute("UPDATE commands SET acked=? WHERE acked IS NULL AND created<?",(now,now-MAX_AGE))
                row=c.execute("SELECT id,created,payload FROM commands WHERE acked IS NULL ORDER BY created LIMIT 1").fetchone()
            finally: c.close()
        if row is None: return self.reply(200,{"command":None})
        return self.reply(200,{"id":row["id"],"created_at":row["created"],"command":json.loads(row["payload"])})
    def do_POST(self):
        if urlparse(self.path).path!="/bridge/ack": return self.reply(404,{"error":"not_found"})
        if not self.authorized(): return self.reply(401,{"error":"unauthorized"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n<2 or n>4096: return self.reply(400,{"error":"invalid_body"})
            body=json.loads(self.rfile.read(n).decode())
            cid=str(body.get("id",""))
            if not cid or len(cid)>256: return self.reply(400,{"error":"invalid_id"})
            with LOCK:
                c=db()
                try:
                    status=str(body.get("status","")).upper()
                    message=str(body.get("message",""))[:800]
                    cur=c.execute("UPDATE commands SET acked=?,result_status=?,result_message=? WHERE id=? AND acked IS NULL",
                                  (time.time(),status,message,cid))
                    c.commit()
                finally: c.close()
            if cur.rowcount==1 and status in ("SUCCESS","FAILED") and message:
                try: send_channel_message(message)
                except Exception as e: print("VIP Telegram ACK notification failed:",type(e).__name__,str(e)[:200],flush=True)
            return self.reply(200,{"ok":True,"acknowledged":cur.rowcount==1})
        except Exception: return self.reply(400,{"error":"invalid_json"})

def main():
    if not SECRET or SECRET=="CHANGE_TO_A_LONG_RANDOM_SECRET":
        raise SystemExit("Set a private BRIDGE_SHARED_SECRET in VIP_XAUUSD/.env first.")
    server=ThreadingHTTPServer(("127.0.0.1",PORT),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    print(f"VIP XAUUSD bridge listening on 127.0.0.1:{PORT}",flush=True)
    telegram_worker()

if __name__=="__main__": main()
