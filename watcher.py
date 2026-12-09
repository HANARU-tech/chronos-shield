import os, re, hashlib, requests

T = os.environ["TELEGRAM_TOKEN"].strip()
C = os.environ["CHAT_ID"].strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()

tg_url = "https://" + "api.telegram.org" + "/bot" + T + "/sendMessage"

def send_tg(msg):
    requests.post(tg_url, data={"chat_id": C, "text": msg[:4000]})

def ask_ai_brain(target, snippet):
    if not GROQ_KEY:
        return "⚠️ GROQ_API_KEY missing in Secrets!"
    headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
    prompt = (
        f"You are an elite Cybersecurity Bug Bounty Auditor AI. Analyze this HTML/JS snippet from {target}. "
        "Find any exposed API endpoints, JS files, secrets, dev/staging links, or potential XSS/IDOR clues. "
        "Reply in 4 short, high-value bullet points:\n\n" + snippet[:3500]
    )
    data = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2
    }
    try:
        res = requests.post("https://groq.com", headers=headers, json=data, timeout=25)
        return res.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"AI Error: {e}"

for u in open("targets.txt"):
    u = u.strip()
    if not u:
        continue
    try:
        r = requests.get(u, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        h = hashlib.sha256(r.text.encode()).hexdigest()[:12]
        js_files = re.findall(r'src=["\'](.*?\.js.*?)["\']', r.text)
        ai_report = ask_ai_brain(u, r.text)
        msg = (
            f"🧠 JARVIS AI AUDIT REPORT\n"
            f"🎯 Target: {u}\n"
            f"📡 Status: {r.status_code} | Hash: {h}\n"
            f"📜 JS Files Found: {len(js_files)}\n\n"
            f"🔍 AI Analysis:\n{ai_report}"
        )
    except Exception as e:
        msg = f"⚠️ Error on {u}: {e}"
    send_tg(msg)
