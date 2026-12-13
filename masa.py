import os
import requests

token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

COINS = ["SOL", "XRP", "NEAR", "HYPE", "TIA", "AVAX",
         "ZEC", "BNB", "DOGE", "SUI", "PEPE"]


def veri(coin):
    try:
        r = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": f"{coin}-USDT", "bar": "1H", "limit": "30"},
            timeout=20,
        )
        j = r.json()
        d = j.get("data", [])
        if j.get("code") != "0" or len(d) < 5:
            return None
        fiyat = float(d[1][4])
        hacim = float(d[1][5])
        gecmis = [float(x[5]) for x in d[2:]]
        ort = sum(gecmis) / len(gecmis)
        oran = hacim / ort if ort else 0
        return fiyat, oran
    except Exception:
        return None


satirlar = ["Tarayıcı testi (son tamamlanan 1 saatlik mum):"]
for c in COINS:
    s = veri(c)
    if s is None:
        satirlar.append(f"{c}: veri alınamadı")
    else:
        satirlar.append(f"{c}: fiyat {s[0]} | hacim {s[1]:.1f} kat")

url = f"https://api.telegram.org/bot{token}/sendMessage"
r = requests.post(url, data={"chat_id": chat_id, "text": "\n".join(satirlar)}, timeout=20)
print(r.status_code, r.text)
