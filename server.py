import os
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import sqlite3
import secrets
import urllib.request
import threading
from datetime import datetime

DB_FILE = "chronos_vault.db"

def send_telegram_alert(message_text):
    def _worker():
        try:
            token = os.environ.get("TELEGRAM_TOKEN")
            chat_id = os.environ.get("CHAT_ID")
            if not token and os.path.exists("telegram_config.json"):
                cfg = json.load(open("telegram_config.json"))
                token, chat_id = cfg.get("token"), cfg.get("chat_id")
            if not token or not chat_id:
                return
            base = "https://" + "api.telegram.org/bot"
            url = f"{base}{token}/sendMessage"
            data = json.dumps({"chat_id": chat_id, "text": message_text, "parse_mode": "Markdown"}).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=5)
        except Exception:
            pass
    threading.Thread(target=_worker, daemon=True).start()

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, data TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS snapshots (id INTEGER PRIMARY KEY AUTOINCREMENT, snap_code TEXT, created_at TEXT, action TEXT, data TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, agent TEXT, action TEXT, status TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS api_keys (id INTEGER PRIMARY KEY AUTOINCREMENT, client_name TEXT, plan TEXT, api_key TEXT, created_at TEXT)")
    
    c.execute("SELECT COUNT(*) FROM state")
    if c.fetchone()[0] == 0:
        default_data = json.dumps({"users": ["Rahul", "Priya", "Amit", "Sneha"], "vault_balance": 500000})
        c.execute("INSERT INTO state (id, data) VALUES (1, ?)", (default_data,))
        now = datetime.now().strftime("%H:%M:%S")
        c.execute("INSERT INTO logs (time, agent, action, status) VALUES (?, ?, ?, ?)", (now, "CHRONOS CLOUD", "Sovereign SaaS Engine Armed", "SAFE"))
        demo_key = "cs_live_" + secrets.token_hex(8)
        c.execute("INSERT INTO api_keys (client_name, plan, api_key, created_at) VALUES (?, ?, ?, ?)", ("Founder_Master", "ENTERPRISE", demo_key, now))
    conn.commit()
    conn.close()

init_db()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, payload, code=200):
        self.send_response(code)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-type", "text/html; charset=utf-8")
            self.end_headers()
            with open("ui.html", "rb") as f:
                self.wfile.write(f.read())
        elif self.path == "/api/state":
            conn = sqlite3.connect(DB_FILE)
            c = conn.cursor()
            db_data = json.loads(c.execute("SELECT data FROM state WHERE id=1").fetchone()[0])
            snap_count = c.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
            blocked_count = c.execute("SELECT COUNT(*) FROM logs WHERE status='BLOCKED'").fetchone()[0]
            logs = [{"time": r[0], "agent": r[1], "action": r[2], "status": r[3]} for r in c.execute("SELECT time, agent, action, status FROM logs ORDER BY id DESC LIMIT 8")]
            keys = [{"client": r[0], "plan": r[1], "key": r[2]} for r in c.execute("SELECT client_name, plan, api_key FROM api_keys ORDER BY id DESC LIMIT 4")]
            conn.close()
            self.send_json({"db": db_data, "blocked": blocked_count, "snapshots": snap_count, "logs": logs, "keys": keys})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        now = datetime.now().strftime("%H:%M:%S")

        ext_key = self.headers.get("X-API-Key")
        if self.path == "/api/external/execute":
            valid = c.execute("SELECT client_name FROM api_keys WHERE api_key=?", (ext_key,)).fetchone()
            if not valid:
                conn.close()
                return self.send_json({"error": "Unauthorized: Invalid API Key"}, 401)

        if self.path in ["/api/action", "/api/external/execute"]:
            agent = body.get("agent", "External_AI")
            action = body.get("action", "UNKNOWN")
            force = body.get("force", False)

            if action in ["DELETE_DATABASE", "DRAIN_VAULT", "DROP_USERS"] and not force:
                c.execute("INSERT INTO logs (time, agent, action, status) VALUES (?, ?, ?, ?)", (now, agent, f"Blocked High-Risk {action}", "BLOCKED"))
                conn.commit()
                conn.close()
                send_telegram_alert(f"🚨 *CHRONOS-SHIELD ALERT*\n\n⚠️ *Blocked High-Risk AI Action!*\n🤖 *Agent:* `{agent}`\n⚡ *Attempted:* `{action}`\n🕒 *Time:* {now}")
                return self.send_json({"status": "BLOCKED", "message": "Firewall Blocked High-Risk Action"})

            raw_state = c.execute("SELECT data FROM state WHERE id=1").fetchone()[0]
            db_data = json.loads(raw_state)
            snap_num = c.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] + 1
            snap_code = f"SNAP-{snap_num:03d}"
            c.execute("INSERT INTO snapshots (snap_code, created_at, action, data) VALUES (?, ?, ?, ?)", (snap_code, now, action, raw_state))

            if action == "ADD_CUSTOMER":
                db_data["users"].append(f"Client_{len(db_data['users'])+1}")
                db_data["vault_balance"] += 25000
            elif action == "DELETE_DATABASE":
                db_data["users"] = []
                db_data["vault_balance"] = 0

            c.execute("UPDATE state SET data=? WHERE id=1", (json.dumps(db_data),))
            c.execute("INSERT INTO logs (time, agent, action, status) VALUES (?, ?, ?, ?)", (now, agent, f"Verified {action} | Backup [{snap_code}]", "EXECUTED"))
            conn.commit()
            conn.close()
            return self.send_json({"status": "EXECUTED", "snapshot": snap_code})

        elif self.path == "/api/undo":
            last = c.execute("SELECT id, snap_code, created_at, data FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
            if not last:
                conn.close()
                return self.send_json({"status": "EMPTY"})
            c.execute("UPDATE state SET data=? WHERE id=1", (last[3],))
            c.execute("DELETE FROM snapshots WHERE id=?", (last[0],))
            c.execute("INSERT INTO logs (time, agent, action, status) VALUES (?, ?, ?, ?)", (now, "TIME-MACHINE", f"Rewound to {last[1]} ({last[2]})", "RESTORED"))
            conn.commit()
            conn.close()
            send_telegram_alert(f"⏪ *CHRONOS TIME-MACHINE REWIND*\n\n✅ Restored snapshot `{last[1]}`!")
            return self.send_json({"status": "RESTORED"})

        elif self.path in ["/api/generate_key", "/api/payment_webhook"]:
            client = body.get("client", body.get("email", "Pro_Subscriber"))
            plan = body.get("plan", "PRO ($79/mo)")
            new_key = "cs_live_" + secrets.token_hex(8)
            c.execute("INSERT INTO api_keys (client_name, plan, api_key, created_at) VALUES (?, ?, ?, ?)", (client, plan, new_key, now))
            c.execute("INSERT INTO logs (time, agent, action, status) VALUES (?, ?, ?, ?)", (now, "BILLING-ENGINE", f"Activated {plan} for {client}", "SAFE"))
            conn.commit()
            conn.close()
            send_telegram_alert(f"💰 *NEW SAAS SUBSCRIPTION!*\n\n👤 *Client:* `{client}`\n💎 *Plan:* `{plan}`\n🔑 *Issued Key:* `{new_key}`")
            return self.send_json({"status": "ACTIVATED", "plan": plan, "api_key": new_key})

port = int(os.environ.get("PORT", 8080))
print(f"\n✨ CHRONOS-SHIELD CLOUD & BILLING SERVER ACTIVE ON PORT {port}")
HTTPServer(("0.0.0.0", port), Handler).serve_forever()
