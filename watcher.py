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
        msg = f"Jarvis Active!\nTarget: {u}\nStatus: {r.status_code}\nHash: {h}"
    except Exception as e:
        msg = f"Error on {u}: {e}"
    requests.post(f"https://telegram.org{9154077973:AAHJY_EJ6cQGVMlgzoJ2rD-ss2ULfyI8Ou4}/sendMessage", data={"chat_id": 8322896564, "text": msg})
