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

def get_official_inscope_targets(limit=15):
    try:
        res = requests.get("https://raw.githubusercontent.com/arkadiyt/bounty-targets-data/main/data/domains.txt", timeout=15)
        if res.status_code == 200:
            all_domains = [d.strip() for d in res.text.splitlines() if d.strip() and not d.startswith("*")]
            return random.sample(all_domains, min(limit, len(all_domains)))
    except Exception as e:
        print("Feed error:", e)
    return []

def scan_target(domain):
    url = "https://" + domain
    findings = []
    try:
        r = requests.get(url, timeout=8, headers={"User-Agent": "WhiteHat-Research-Bot"})
        body = r.text.lower()
        if any(k in body for k in ["openai", "chatbot", "langchain", "assistant", "gpt-", "llm"]):
            findings.append("EDITH: AI/LLM Chatbot Detected")
    except Exception:
        return None

    for path in ["/swagger.json", "/openapi.json", "/v2/api-docs", "/.well-known/security.txt"]:
        try:
            pr = requests.get(url + path, timeout=5)
            if pr.status_code == 200 and len(pr.text) > 30 and "<html" not in pr.text[:120].lower():
                findings.append(f"ULTRON/EDITH: Exposed {path} (200 OK)")
        except Exception:
            pass
    return findings

def main():
    targets = get_official_inscope_targets(15)
    if not targets:
        return
    report = ["🤖 AUTO IN-SCOPE HUNT REPORT (ULTRON + EDITH):\n"]
    hits = 0
    for d in targets:
        res = scan_target(d)
        if res:
            hits += 1
            report.append(f"🎯 {d} (Verified In-Scope):\n  • " + "\n  • ".join(res) + "\n")
    if hits > 0:
        send_tg("\n".join(report))
    else:
        print(f"Scanned {len(targets)} verified in-scope domains.")

if __name__ == "__main__":
    main()
