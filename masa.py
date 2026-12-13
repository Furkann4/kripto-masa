import os
import requests

token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

COINS = ["SOL", "XRP", "NEAR", "HYPE", "TIA", "AVAX",
         "ZEC", "BNB", "DOGE", "SUI", "PEPE"]
ESIK = 2.0  # hacim ortalamanın kaç katını geçerse işaretlensin


def mum_verisi(coin):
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
        acilis = float(d[1][1])
        kapanis = float(d[1][4])
        hacim = float(d[1][5])
        gecmis = [float(x[5]) for x in d[2:]]
        ort = sum(gecmis) / len(gecmis)
        return {
            "fiyat": kapanis,
            "degisim": (kapanis - acilis) / acilis * 100,
            "oran": hacim / ort if ort else 0,
        }
    except Exception:
        return None


def tarayici():
    bulunanlar = []
    for c in COINS:
        s = mum_verisi(c)
        if s and s["oran"] >= ESIK:
            bulunanlar.append((c, s))
    return bulunanlar


def telegram(metin):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    r = requests.post(url, data={"chat_id": chat_id, "text": metin}, timeout=20)
    print(r.status_code, r.text)


bul = tarayici()
if bul:
    satirlar = ["🔎 Tarayıcı: hacmi yükselenler (son 1 saatlik mum)"]
    for c, s in bul:
        satirlar.append(
            f"{c}: hacim {s['oran']:.1f} kat | fiyat {s['degisim']:+.2f}% | {s['fiyat']}"
        )
else:
    satirlar = ["🔎 Tarayıcı: şu an olağandışı hacim yok"]

telegram("\n".join(satirlar))
