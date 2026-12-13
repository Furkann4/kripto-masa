import os
import requests

token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

mesaj = "Kripto Masa çalışıyor ✅"
url = f"https://api.telegram.org/bot{token}/sendMessage"

r = requests.post(url, data={"chat_id": chat_id, "text": mesaj}, timeout=20)
print(r.status_code, r.text)
