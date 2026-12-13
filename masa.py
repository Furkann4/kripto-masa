import os
import requests

token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

COINS = ["SOL", "XRP", "NEAR", "HYPE", "TIA", "AVAX",
         "ZEC", "BNB", "DOGE", "SUI", "PEPE"]
ESIK = 2.0           # hacim ortalamanın kaç katını geçerse işaretlensin
HAREKET_ESIK = 0.5   # yön belirlemek için gereken minimum fiyat hareketi (%)
KASA = 3.5           # dolar
RISK_YUZDE = 1       # tek işlemde kasanın en fazla yüzde kaçı riske girsin
MAX_KALDIRAC = 5     # bundan fazla kaldıraç gerekiyorsa RED


def mum_verisi(coin):
    try:
        r = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": f"{coin}-USDT", "bar": "1H", "limit": "30"},
            timeout=20,
        )
        j = r.json()
        d = j.get("data", [])
        if j.get("code") != "0" or len(d) < 16:
            return None
        acilis = float(d[1][1])
        kapanis = float(d[1][4])
        hacim = float(d[1][5])
        gecmis = [float(x[5]) for x in d[2:]]
        ort = sum(gecmis) / len(gecmis)

        trs = []
        for i in range(1, 15):
            h = float(d[i][2])
            l = float(d[i][3])
            pc = float(d[i + 1][4])
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        atr = sum(trs) / len(trs)

        return {
            "fiyat": kapanis,
            "degisim": (kapanis - acilis) / acilis * 100,
            "oran": hacim / ort if ort else 0,
            "atr": atr,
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


def giris_cikis(s):
    fiyat = s["fiyat"]
    atr = s["atr"]
    if s["degisim"] >= HAREKET_ESIK:
        yon = "LONG"
        stop = fiyat - 1.5 * atr
        hedef = fiyat + 3 * atr
    elif s["degisim"] <= -HAREKET_ESIK:
        yon = "SHORT"
        stop = fiyat + 1.5 * atr
        hedef = fiyat - 3 * atr
    else:
        return "Giriş-Çıkış: işlem yok (yön belirsiz, fiyat hareketi küçük)", None
    metin = (
        f"Giriş-Çıkış ({yon}, öneri emir değil):\n"
        f"  giriş {fiyat:.6g} | zarar durdur {stop:.6g} | kâr al {hedef:.6g}"
    )
    return metin, {"fiyat": fiyat, "stop": stop}


def risk(plan):
    mesafe = abs(plan["fiyat"] - plan["stop"]) / plan["fiyat"]
    if mesafe == 0:
        return "Risk: RED (zarar durdur mesafesi hesaplanamadı)"
    risk_usd = KASA * RISK_YUZDE / 100
    pozisyon = risk_usd / mesafe
    kaldirac = pozisyon / KASA
    if kaldirac > MAX_KALDIRAC:
        return (
            f"Risk: RED (zarar durdur çok yakın, %{RISK_YUZDE} riske uymak için "
            f"{kaldirac:.1f}x kaldıraç gerekir, sınır {MAX_KALDIRAC}x)"
        )
    return (
        f"Risk: ONAY | zarar durdurda kayıp ≈ {risk_usd:.3f}$ (kasanın %{RISK_YUZDE}) | "
        f"pozisyon ≈ {pozisyon:.2f}$ | gereken kaldıraç ≈ {kaldirac:.1f}x"
    )


def telegram(metin):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    r = requests.post(url, data={"chat_id": chat_id, "text": metin}, timeout=20)
    print(r.status_code, r.text)


bul = tarayici()
if bul:
    satirlar = ["🔎 Tarayıcı: hacmi yükselenler (son 1 saatlik mum)"]
    for c, s in bul:
        satirlar.append("")
        satirlar.append(
            f"{c}: hacim {s['oran']:.1f} kat | fiyat {s['degisim']:+.2f}% | {s['fiyat']:.6g}"
        )
        metin, plan = giris_cikis(s)
        satirlar.append(metin)
        if plan:
            satirlar.append(risk(plan))
else:
    satirlar = ["🔎 Tarayıcı: şu an olağandışı hacim yok"]

telegram("\n".join(satirlar))
