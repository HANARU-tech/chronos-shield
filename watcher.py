import os, requests

T = os.environ["TELEGRAM_TOKEN"].strip()
C = os.environ["CHAT_ID"].strip()

url = "https://telegram.org/api" + T + "/sendMessage"
res = requests.post(url, data={"chat_id": C, "text": "Test from Jarvis!"})
print("TELEGRAM REPLY:", res.status_code, res.text)
