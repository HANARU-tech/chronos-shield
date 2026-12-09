import os, hashlib, requests

T = os.environ["TELEGRAM_TOKEN"]
C = os.environ["CHAT_ID"]

for u in open("targets.txt"):
    u = u.strip()
    if not u:
        continue
    try:
        r = requests.get(u, timeout=15)
        h = hashlib.sha256(r.text.encode()).hexdigest()[:12]
        msg = "Jarvis Active!\nTarget: " + u + "\nStatus: " + str(r.status_code) + "\nHash: " + h
    except Exception as e:
        msg = "Error on " + u + ": " + str(e)
    requests.post("https://telegram.org/bot" + T + "/sendMessage", data={"chat_id": C, "text": msg})
