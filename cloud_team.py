import os, re, random, requests

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
BASE_URL = "https://api.telegram.org/bot" + TELEGRAM_TOKEN

def send_tg(msg):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print(msg)
        return
    for i in range(0, len(msg), 4000):
        requests.post(BASE_URL + "/sendMessage", data={"chat_id": CHAT_ID, "text": msg[i:i+4000]})

def get_official_inscope_targets(limit=25):
    try:
        res = requests.get("https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/domains.txt", timeout=15)
        if res.status_code == 200:
            all_domains = [d.strip() for d in res.text.splitlines() if d.strip() and not d.startswith("*")]
            return random.sample(all_domains, min(limit, len(all_domains)))
    except Exception as e:
        print("Feed error:", e)
    return []

def deep_hunt(domain):
    url = "https://" + domain
    bugs = []
    try:
        r = requests.get(url, timeout=8, headers={"User-Agent": "WhiteHat-Research-Bot"})
        html = r.text
        js_files = re.findall(r"src=['"](.*?\.js.*?)['"]", html)[:4]
        for js in js_files:
            js_url = js if js.startswith("http") else (url.rstrip("/") + "/" + js.lstrip("/"))
            try:
                jr = requests.get(js_url, timeout=5).text
                if re.search(r"(AIzaSy[0-9A-Za-z_-]{35}|sk-live-[0-9a-zA-Z]{24}|AKIA[0-9A-Z]{16}|ghp_[0-9a-zA-Z]{36})", jr):
                    bugs.append(("Hardcoded Secret/API Key in JS", js_url, "High"))
            except Exception:
                pass
    except Exception:
        return []

    sensitive_paths = [
        ("/.env", "Exposed Environment (.env) File", "Critical"),
        ("/.git/config", "Exposed Git Repository Config", "High"),
        ("/swagger.json", "Unauthenticated Swagger API Docs", "Medium"),
        ("/openapi.json", "Unauthenticated OpenAPI Specification", "Medium"),
    ]
    for path, title, sev in sensitive_paths:
        try:
            pr = requests.get(url + path, timeout=5)
            body = pr.text.lower()
            if pr.status_code == 200 and len(pr.text) > 35 and "<html" not in body[:150]:
                if (path == "/.env" and "=" in pr.text) or (path == "/.git/config" and "[core]" in body) or ("swagger" in body or "openapi" in body or "paths" in body):
                    bugs.append((title, url + path, sev))
        except Exception:
            pass
    return bugs

def format_karen_report(domain, title, proof_url, severity):
    return f"""🚨 READY-TO-SUBMIT BOUNTY REPORT (By KAREN & ULTRON)
━━━━━━━━━━━━━━━━━━━━━━
🎯 Target: {domain} (Verified In-Scope)
🔥 Vulnerability: {title}
⚠️ Severity: {severity}
🔗 Proof URL: {proof_url}

📋 Steps to Reproduce:
1. Open browser and navigate to: {proof_url}
2. Observe that sensitive configuration or API specification is publicly accessible without authentication.

💡 Impact:
Unauthorized users can access internal API endpoints or sensitive keys.
━━━━━━━━━━━━━━━━━━━━━━
👉 Boss, bas ise copy karke HackerOne/Bugcrowd par Submit kar dein!"""

def main():
    targets = get_official_inscope_targets(25)
    print(f"Scanning {len(targets)} verified in-scope targets...")
    for d in targets:
        found = deep_hunt(d)
        for title, proof_url, sev in found:
            send_tg(format_karen_report(d, title, proof_url, sev))

if __name__ == "__main__":
    main()
