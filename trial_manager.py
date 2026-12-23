import os, json, time, urllib.request, urllib.parse
from datetime import datetime, timedelta

DB_FILE = "users_db.json"
TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
PAYMENT_LINK = "https://rzp.io" # Yahan apna payment link dalein

def load_db():
    if not os.path.exists(DB_FILE):
        return {}
    with open(DB_FILE, "r") as f:
        return json.load(f)

def save_db(db):
    with open(DB_FILE, "w") as f:
        json.dump(db, f, indent=2)

def send_telegram(chat_id, text):
    if not TOKEN or not chat_id:
        return
    url = f"https://telegram.org{TOKEN}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=10)
    except Exception as e:
        print(f"Error sending to {chat_id}: {e}")

def check_user_access(user_id, chat_id=None):
    db = load_db()
    uid = str(user_id)
    now = datetime.utcnow()

    if uid not in db:
        db[uid] = {
            "chat_id": chat_id or uid,
            "joined_at": now.isoformat(),
            "paid": False,
            "last_reminder": ""
        }
        save_db(db)
        return True, "Welcome! Aapka 3-day free trial shuru ho gaya hai."

    user = db[uid]
    if user.get("paid"):
        return True, "Active Paid Plan"

    joined = datetime.fromisoformat(user["joined_at"])
    if now - joined > timedelta(days=3):
        return False, f"Aapka 3-day free trial khatam ho gaya hai. Continue karne ke liye payment karein: {PAYMENT_LINK}"

    return True, "Trial Active"

def run_auto_reminders():
    db = load_db()
    now = datetime.utcnow()
    today_str = now.strftime("%Y-%m-%d")
    updated = False

    for uid, user in db.items():
        if user.get("paid"):
            continue
        joined = datetime.fromisoformat(user["joined_at"])
        if now - joined > timedelta(days=3):
            if user.get("last_reminder") != today_str:
                msg = (
                    "⚠️ Aapka 3-Day Free Trial khatam ho chuka hai!\n\n"
                    "Zhang AI Security & Automation ko bina ruke use karne ke liye abhi apna plan activate karein:\n"
                    f"👉 Pay Here: {PAYMENT_LINK}"
                )
                send_telegram(user.get("chat_id"), msg)
                user["last_reminder"] = today_str
                updated = True

    if updated:
        save_db(db)

if __name__ == "__main__":
    run_auto_reminders()
    print("✅ Cloud Trial Check & Auto-Reminders Completed!")
