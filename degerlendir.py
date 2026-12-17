import os
import csv
import requests
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

KAYIT = "kayit.csv"
SONUC = "sonuc.csv"
PENCERE_SAAT = 24


def oku(dosya):
    if not os.path.exists(dosya):
        return []
    with open(dosya, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def mumlar(coin, bas_ms):
    r = requests.get(
        "https://www.okx.com/api/v5/market/history-candles",
        params={
            "instId": f"{coin}-USDT",
            "bar": "1H",
            "before": str(bas_ms - 1),
            "after": str(bas_ms + PENCERE_SAAT * 3600 * 1000),
            "limit": "100",
        },
        timeout=20,
    )
    j = r.json()
    if j.get("code") != "0":
        return None
    return sorted(j.get("data", []), key=lambda x: int(x[0]))


def degerlendir(satir):
    zaman = datetime.strptime(satir["tarih_utc"], "%Y-%m-%d %H:%M").replace(
        tzinfo=timezone.utc
    )
    saat = zaman.replace(minute=0, second=0, microsecond=0)
    bas_ms = int(saat.timestamp() * 1000)
    d = mumlar(satir["coin"], bas_ms)
    if d is None or len(d) < PENCERE_SAAT:
        return None

    giris = float(satir["giris"])
    stop = float(satir["zarar_durdur"])
    hedef = float(satir["kar_al"])

    for m in d[:PENCERE_SAAT]:
        yuksek = float(m[2])
        dusuk = float(m[3])
        if dusuk <= stop:  # aynı mumda ikisi de olduysa kötümser: STOP
            return "STOP", (stop - giris) / giris * 100
        if yuksek >= hedef:
            return "HEDEF", (hedef - giris) / giris * 100
    son = float(d[PENCERE_SAAT - 1][4])
    return "ACIK", (son - giris) / giris * 100


def telegram(metin):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    r = requests.post(url, data={"chat_id": chat_id, "text": metin}, timeout=20)
    print(r.status_code, r.text)


def haftalik_ozet(sonuclar, simdi):
    sinir = simdi - timedelta(days=7)
    secili = []
    for s in sonuclar:
        z = datetime.strptime(s["tarih_utc"], "%Y-%m-%d %H:%M").replace(
            tzinfo=timezone.utc
        )
        if z >= sinir:
            secili.append(s)

    if not secili:
        telegram("📒 Haftalık özet: bu hafta değerlendirilmiş öneri yok")
        return

    satirlar = [f"📒 Haftalık özet (son 7 gün) · {len(secili)} öneri değerlendirildi", ""]
    for karar in ["AL", "BEKLE", "GEÇ"]:
        grup = [s for s in secili if s["karar"] == karar]
        if not grup:
            continue
        hedef = sum(1 for s in grup if s["sonuc"] == "HEDEF")
        stop = sum(1 for s in grup if s["sonuc"] == "STOP")
        acik = sum(1 for s in grup if s["sonuc"] == "ACIK")
        ort = sum(float(s["getiri_yuzde"]) for s in grup) / len(grup)
        satirlar.append(
            f"{karar}: {len(grup)} öneri · hedef {hedef} · stop {stop} · açık {acik} · "
            f"ort. getiri {ort:+.2f}%"
        )
    satirlar.append("")
    satirlar.append("Kâğıt üstü sonuçtur, işlem ücretleri dahil değil.")
    telegram("\n".join(satirlar))


kayitlar = oku(KAYIT)
sonuclar = oku(SONUC)
bitenler = {(s["tarih_utc"], s["coin"]) for s in sonuclar}
simdi = datetime.now(timezone.utc)

yeni = []
for k in kayitlar:
    if (k["tarih_utc"], k["coin"]) in bitenler:
        continue
    zaman = datetime.strptime(k["tarih_utc"], "%Y-%m-%d %H:%M").replace(
        tzinfo=timezone.utc
    )
    if simdi - zaman < timedelta(hours=PENCERE_SAAT + 2):
        continue  # henüz 24 saat dolmadı
    try:
        sonuc = degerlendir(k)
    except Exception:
        sonuc = None
    if sonuc is None:
        continue
    yeni.append({
        "tarih_utc": k["tarih_utc"],
        "coin": k["coin"],
        "karar": k["suphe"],
        "sonuc": sonuc[0],
        "getiri_yuzde": f"{sonuc[1]:.2f}",
    })

if yeni:
    yeni_dosya = not os.path.exists(SONUC)
    with open(SONUC, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f, fieldnames=["tarih_utc", "coin", "karar", "sonuc", "getiri_yuzde"]
        )
        if yeni_dosya:
            w.writeheader()
        w.writerows(yeni)
    sonuclar = sonuclar + yeni

ist = simdi.astimezone(ZoneInfo("Europe/Istanbul"))
if ist.weekday() == 4 and ist.hour == 20:  # Cuma 20:00 (Türkiye)
    haftalik_ozet(sonuclar, simdi)

print(f"{len(yeni)} yeni sonuç yazıldı")
