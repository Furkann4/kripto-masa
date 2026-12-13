import os
import csv
import requests
from datetime import datetime, timezone

token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

COINS = ["SOL", "XRP", "NEAR", "HYPE", "TIA", "AVAX",
         "ZEC", "BNB", "DOGE", "SUI", "PEPE"]
ESIK = 0.1           # hacim ortalamanın kaç katını geçerse işaretlensin
HAREKET_ESIK = 0.1   # yön belirlemek için gereken minimum fiyat hareketi (%)
KASA = 3.5           # dolar
RISK_YUZDE = 1       # tek işlemde kasanın en fazla yüzde kaçı riske girsin
MAX_KALDIRAC = 5     # bundan fazla kaldıraç gerekiyorsa RED
KAYIT_DOSYASI = "kayit.csv"


def mum_verisi(coin):
    try:
        r = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": f"{coin}-USDT", "bar": "1H", "limit": "30"},
            timeout=20,
        )
        j = r.json()
        d = j.get("data", [])
        if j.get("code") != "0" or len(d) < 26:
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

        eski = float(d[25][4])
        trend24 = (kapanis - eski) / eski * 100

        return {
            "fiyat": kapanis,
            "degisim": (kapanis - acilis) / acilis * 100,
            "oran": hacim / ort if ort else 0,
            "atr": atr,
            "trend24": trend24,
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
    return metin, {"yon": yon, "fiyat": fiyat, "stop": stop, "hedef": hedef}


def risk(plan):
    mesafe = abs(plan["fiyat"] - plan["stop"]) / plan["fiyat"]
    if mesafe == 0:
        return "Risk: RED (zarar durdur mesafesi hesaplanamadı)", False
    risk_usd = KASA * RISK_YUZDE / 100
    pozisyon = risk_usd / mesafe
    kaldirac = pozisyon / KASA
    if kaldirac > MAX_KALDIRAC:
        return (
            f"Risk: RED (zarar durdur çok yakın, %{RISK_YUZDE} riske uymak için "
            f"{kaldirac:.1f}x kaldıraç gerekir, sınır {MAX_KALDIRAC}x)"
        ), False
    return (
        f"Risk: ONAY | zarar durdurda kayıp ≈ {risk_usd:.3f}$ (kasanın %{RISK_YUZDE}) | "
        f"pozisyon ≈ {pozisyon:.2f}$ | gereken kaldıraç ≈ {kaldirac:.1f}x"
    ), True


def suphe(s, plan, risk_onay):
    itirazlar = []
    if s["oran"] < 1.5:
        itirazlar.append("hacim güçlü değil")
    if abs(s["degisim"]) < 0.5:
        itirazlar.append("son saatteki hareket küçük, gürültü olabilir")
    mesafe = abs(plan["fiyat"] - plan["stop"]) / plan["fiyat"] * 100
    if mesafe < 0.7:
        itirazlar.append("zarar durdur çok yakın, normal dalgalanmada tetiklenebilir")
    if plan["yon"] == "LONG" and s["trend24"] < -1:
        itirazlar.append("24 saatlik trend aşağı, plan trende ters")
    if plan["yon"] == "SHORT" and s["trend24"] > 1:
        itirazlar.append("24 saatlik trend yukarı, plan trende ters")

    if not risk_onay:
        karar = "GEÇ"
        gerekce = "Risk botu RED verdi."
    else:
        if len(itirazlar) == 0:
            karar = "AL"
        elif len(itirazlar) == 1:
            karar = "BEKLE"
        else:
            karar = "GEÇ"
        gerekce = "; ".join(itirazlar[:2]) if itirazlar else "belirgin bir itiraz bulamadım"
    metin = (
        f"Şüpheci: {karar}\n"
        f"  gerekçe: {gerekce}\n"
        f"  not: haberler henüz kontrol edilmiyor"
    )
    return metin, karar


def gunlukcu_kaydet(coin, s, plan, risk_onay, karar):
    yeni = not os.path.exists(KAYIT_DOSYASI)
    with open(KAYIT_DOSYASI, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if yeni:
            w.writerow(["tarih_utc", "coin", "yon", "giris", "zarar_durdur",
                        "kar_al", "hacim_kat", "degisim_yuzde", "risk", "suphe"])
        w.writerow([
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            coin,
            plan["yon"],
            f"{plan['fiyat']:.8g}",
            f"{plan['stop']:.8g}",
            f"{plan['hedef']:.8g}",
            f"{s['oran']:.2f}",
            f"{s['degisim']:.2f}",
            "ONAY" if risk_onay else "RED",
            karar,
        ])


def telegram(metin):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    r = requests.post(url, data={"chat_id": chat_id, "text": metin}, timeout=20)
    print(r.status_code, r.text)


bul = tarayici()
kayit_sayisi = 0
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
            risk_metin, onay = risk(plan)
            satirlar.append(risk_metin)
            suphe_metin, karar = suphe(s, plan, onay)
            satirlar.append(suphe_metin)
            gunlukcu_kaydet(c, s, plan, onay, karar)
            kayit_sayisi += 1
    satirlar.append("")
    satirlar.append(f"📒 Günlükçü: {kayit_sayisi} öneri kaydedildi")
else:
    satirlar = ["🔎 Tarayıcı: şu an olağandışı hacim yok"]

telegram("\n".join(satirlar))
