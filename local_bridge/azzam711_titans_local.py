#!/usr/bin/env python3
"""AZZAM711 TITANS local Telegram -> MT5 file bridge.
Run on the same Windows VPS as MT5. Configure environment variables first.
"""
import asyncio, os, re, sqlite3, time
from pathlib import Path
from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHANNEL_ID = int(os.environ["TELEGRAM_CHANNEL_ID"])
COMMON = Path(os.environ["MT5_COMMON_FILES"]) / "Alhaidani"
COMMON.mkdir(parents=True, exist_ok=True)
COMMAND = COMMON / "command.txt"
RESULT = COMMON / "result.txt"
DB = COMMON / "titans.sqlite3"
POLL_SECONDS = 0.5

con = sqlite3.connect(DB)
con.execute("CREATE TABLE IF NOT EXISTS seq (id INTEGER PRIMARY KEY AUTOINCREMENT, chat INTEGER, msg INTEGER, status TEXT)")
con.commit()

def parse(text):
    # Accept only explicit XAUUSD market BUY/SELL channel instructions.
    t = (text or "").upper().replace("شراء", "BUY").replace("بيع", "SELL")
    if "XAUUSD" not in t:
        return None
    side = "BUY" if re.search(r"\bBUY\b", t) else "SELL" if re.search(r"\bSELL\b", t) else None
    if not side:
        return None
    def number(labels):
        for label in labels:
            m = re.search(label + r"\s*[:=]?\s*(-?\d+(?:\.\d+)?)", t)
            if m: return float(m.group(1))
        return None
    sl = number([r"SL", r"STOP\s*LOSS", r"استوبك", r"الاستوب"])
    tp = number([r"TP", r"TAKE\s*PROFIT", r"الهدف"])
    # Explicit entry is optional for market execution; never infer SL/TP.
    if sl is None or tp is None or sl <= 0 or tp <= 0:
        return None
    return side, sl, tp

async def on_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.channel_post
    if not msg or msg.chat_id != CHANNEL_ID:
        return
    parsed = parse(msg.text or msg.caption or "")
    if not parsed:
        return
    side, sl, tp = parsed
    cur = con.execute("INSERT INTO seq(chat,msg,status) VALUES(?,?,?)",
                      (msg.chat_id, msg.message_id, "QUEUED"))
    trade_id = cur.lastrowid
    con.commit()
    # One-at-a-time queue: do not overwrite an unprocessed request.
    if COMMAND.exists():
        await context.bot.send_message(CHANNEL_ID, "⚠️ أمر سابق ما زال قيد المعالجة؛ لم يُرسل هذا الأمر إلى MT5.",
                                       reply_to_message_id=msg.message_id)
        con.execute("UPDATE seq SET status='BUSY' WHERE id=?", (trade_id,))
        con.commit()
        return
    tmp = COMMAND.with_suffix(".tmp")
    tmp.write_text(f"{trade_id}|XAUUSD|{side}|0.01|{sl}|{tp}\n", encoding="ascii")
    tmp.replace(COMMAND)
    con.execute("UPDATE seq SET status='SENT' WHERE id=?", (trade_id,))
    con.commit()

async def result_watcher(app):
    while True:
        try:
            if RESULT.exists():
                line = RESULT.read_text(encoding="ascii").strip()
                RESULT.unlink(missing_ok=True)
                p = line.split("|")
                if len(p) >= 3:
                    trade_id, status, detail = p[0], p[1], p[2]
                    row = con.execute("SELECT chat,msg FROM seq WHERE id=?", (int(trade_id),)).fetchone()
                    if row:
                        chat, msg = row
                        if status == "SUCCESS":
                            reply = f"تم تفعيل الصفقة بنجاح ✅\n🆔 رقم الصفقة: {trade_id}"
                        else:
                            reply = "❌ تعذّر تنفيذ الأمر على MT5."
                        await app.bot.send_message(chat, reply, reply_to_message_id=msg)
                        con.execute("UPDATE seq SET status=? WHERE id=?", (status, int(trade_id)))
                        con.commit()
        except Exception as e:
            print("result watcher:", repr(e))
        await asyncio.sleep(POLL_SECONDS)

async def post_init(app):
    app.create_task(result_watcher(app))

def main():
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    app.add_handler(MessageHandler(filters.UpdateType.CHANNEL_POST, on_channel))
    app.run_polling(allowed_updates=["channel_post"])
if __name__ == "__main__":
    main()
