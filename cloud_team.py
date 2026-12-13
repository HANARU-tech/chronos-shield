import os, re, random, requests

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("CHAT_ID", "").strip()
BASE_URL = "https://api.telegram.org/bot" + TELEGRAM_TOKEN

def send_tg(msg):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("Missing secrets")
        return
    for i in range(0, len(msg), 4000):
        requests.post(BASE_URL + "/sendMessage", data={"chat_id": CHAT_ID, "text": msg[i:i+4000]})

def get_targets(limit=20):
    try:
        res = requests.get("https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/domains.txt", timeout=15)
        if res.status_code == 200:
            domains = [d.strip() for d in res.text.splitlines() if d.strip() and not d.startswith("*")]
            return random.sample(domains, min(limit, len(domains)))
    except Exception as e:
        print("Feed error:", e)
    return []

def scan_domain(domain):
    url = "https://" + domain
    bugs = []
    paths = [
        ("/.env", "Exposed .env File", "Critical"),
        ("/.git/config", "Exposed Git Config", "High"),
        ("/swagger.json", "Unauthenticated Swagger Docs", "Medium"),
        ("/openapi.json", "Unauthenticated OpenAPI Docs", "Medium")
    ]
    for p, title, sev in paths:
        try:
            r = requests.get(url + p, timeout=5)
            body = r.text.lower()
            if r.status_code == 200 and len(r.text) > 35 and "<html" not in body[:150]:
                if (p == "/.env" and "=" in r.text) or (p == "/.git/config" and "[core]" in body) or ("paths" in body):
                    bugs.append((title, url + p, sev))
        except Exception:
            pass
    return bugs

def main():
    targets = get_targets(20)
    print(f"Scanned {len(targets)} verified targets.")
    for d in targets:
        for title, proof, sev in scan_domain(d):
            msg = f"🚨 READY-TO-SUBMIT BOUNTY REPORT (KAREN & ULTRON)\n🎯 Target: {d}\n🔥 Bug: {title} ({sev})\n🔗 Proof: {proof}"
            send_tg(msg)

if __name__ == "__main__":
    main()
