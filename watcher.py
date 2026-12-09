import os, hashlib, requests

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")

def send_msg(text):
    url = "https://telegram.org" + 9154077973:AAHJY_EJ6cQGVMlgzoJ2rD-ss2ULfyI8Ou4 + "/sendMessage"
    requests.post(url, data={"chat_id": CHAT_ID, "text": text})

with open("targets.txt") as f:
    targets = [line.strip() for line in f if line.strip()]

for target in targets:
    try:
        r = requests.get(target, timeout=15)
        h = hashlib.sha256(r.text.encode()).hexdigest()[:12]
        send_msg("✅ Jarvis Scout Active!\nTarget: " + target + "\nStatus: " + str(r.status_code) + "\nHash: " + h)
    except Exception as e:
        send_msg("⚠️ Error on " + target + ": " + str(e))
