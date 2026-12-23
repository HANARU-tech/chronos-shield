import os, json, time, urllib.request, urllib.parse
from datetime import datetime, timedelta

DB_FILE = "users_db.json"
TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
PAYMENT_LINK = os.environ.get("PAYMENT_LINK", "APNA_ASLI_LINK").strip() # Yahan apna payment link dalein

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
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=10)
    except Exception as e:
        print(f"Error sending to {chat_id}: {e}")

def check_user_access(user_id, chat_id=None):
    """
    Returns: (allowed: bool, message: str, is_new: bool)
    - New users get a 3-day free trial (starts now).
    - Paid users always allowed.
    - Expired trial users are blocked with the payment link.
    """
    db = load_db()
    uid = str(user_id)
    now = datetime.utcnow()
    is_new = False

    if uid not in db:
        db[uid] = {
            "chat_id": str(chat_id or uid),
            "joined_at": now.isoformat(),
            "paid": False,
            "last_reminder": ""
        }
        save_db(db)
        is_new = True
        return True, "Welcome! Aapka 3-day free trial shuru ho gaya hai. Aap 3 din tak Zhang AI use kar sakte hain.", is_new

    user = db[uid]
    # Keep chat_id updated (useful for reminders)
    if chat_id and str(user.get("chat_id")) != str(chat_id):
        user["chat_id"] = str(chat_id)
        save_db(db)

    if user.get("paid"):
        return True, "Active Paid Plan", False

    joined = datetime.fromisoformat(user["joined_at"])
    elapsed = now - joined
    if elapsed > timedelta(days=3):
        return False, (
            "Aapka 3-day free trial khatam ho gaya hai.\n"
            "Zhang AI ko continue karne ke liye payment karein:\n"
            f"👉 Pay Here: {PAYMENT_LINK}\n\n"
            "Payment ke baad admin aapko activate kar dega."
        ), False

    days_left = 3 - elapsed.days
    if days_left < 1:
        days_left = 1
    return True, f"Trial Active ({days_left} day(s) left)", False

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
