import os
import csv
import requests
from datetime import datetime, timezone

from haberci import haber_cek, coin_haberleri

token = os.environ["TELEGRAM_TOKEN"]
chat_id = os.environ["TELEGRAM_CHAT_ID"]

COINS = ["BTC", "ETH", "BNB", "XRP", "SOL", "LINK", "ADA"]
ESIK = 1.5           # hacim ortalamanın kaç katını geçerse Tarayıcı işaretlesin
HAREKET_ESIK = 0.3   # alım planı için gereken minimum yükseliş (%)
KASA = 3.5           # dolar
RISK_YUZDE = 1       # tek işlemde kasanın en fazla yüzde kaçı riske girsin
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
    # Spot: sadece alım planı. Düşüşte plan yok.
    if s["degisim"] >= HAREKET_ESIK:
        fiyat = s["fiyat"]
        atr = s["atr"]
        return {
            "yon": "ALIM",
            "fiyat": fiyat,
            "stop": fiyat - 1.5 * atr,
            "hedef": fiyat + 3 * atr,
        }
    return None


def risk(plan):
    mesafe = (plan["fiyat"] - plan["stop"]) / plan["fiyat"]
    if mesafe <= 0:
        return {"onay": False, "ozet": "❌ RED (stop mesafesi hesaplanamadı)"}
    risk_usd = KASA * RISK_YUZDE / 100
    pozisyon = min(risk_usd / mesafe, KASA)  # kaldıraç yok, kasayı aşmaz
    kayip = pozisyon * mesafe
    return {
        "onay": True,
        "ozet": f"✅ pozisyon ≈ {pozisyon:.2f}$ · stop'ta kayıp ≈ {kayip:.3f}$",
    }


def suphe(s, plan, risk_onay):
    itirazlar = []
    if s["oran"] < 2.0:
        itirazlar.append("hacim 2 katın altında")
    if abs(s["degisim"]) < 0.5:
        itirazlar.append("hareket küçük")
    mesafe = (plan["fiyat"] - plan["stop"]) / plan["fiyat"] * 100
    if mesafe < 0.7:
        itirazlar.append("stop çok yakın")
    if s["trend24"] < -1:
        itirazlar.append("24s trend aşağı")

    if not risk_onay:
        return "GEÇ", "Risk RED verdi"
    if len(itirazlar) == 0:
        return "AL", "belirgin itiraz yok"
    if len(itirazlar) == 1:
        return "BEKLE", itirazlar[0]
    return "GEÇ", "; ".join(itirazlar[:2])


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


def haber_satirlari(coin, haberler):
    if haberler is None:
        return "  📰 Haber: alınamadı"
    liste = coin_haberleri(coin, haberler)
    if not liste:
        return "  📰 Haber: son 24 saatte eşleşen başlık yok"
    satirlar = ["  📰 Haberler (İngilizce başlıklar):"]
    for h in liste:
        baslik = h["baslik"]
        if len(baslik) > 90:
            baslik = baslik[:87] + "..."
        satirlar.append(f"  • {h['kaynak']}: {baslik}")
        satirlar.append(f"    {h['link']}")
    return "\n".join(satirlar)


def kart(coin, s, plan, r, gerekce, haberler):
    return (
        f"{coin} · ALIM\n"
        f"  Giriş {plan['fiyat']:.6g} · Stop {plan['stop']:.6g} · Hedef {plan['hedef']:.6g}\n"
        f"  Hacim {s['oran']:.1f}x · Fiyat {s['degisim']:+.2f}%\n"
        f"  Risk {r['ozet']}\n"
        f"  Şüpheci: {gerekce}\n"
        f"{haber_satirlari(coin, haberler)}"
    )


def telegram(metin):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    r = requests.post(
        url,
        data={
            "chat_id": chat_id,
            "text": metin,
            "disable_web_page_preview": "true",
        },
        timeout=20,
    )
    print(r.status_code, r.text)


bul = tarayici()

if not bul:
    print("olağandışı hacim yok")
else:
    planlar = []
    dusus, belirsiz = [], []
    kayit_sayisi = 0

    for c, s in bul:
        plan = giris_cikis(s)
        if plan is None:
            if s["degisim"] < 0:
                dusus.append(c)
            else:
                belirsiz.append(c)
            continue
        r = risk(plan)
        karar, gerekce = suphe(s, plan, r["onay"])
        gunlukcu_kaydet(c, s, plan, r["onay"], karar)
        kayit_sayisi += 1
        planlar.append((c, s, plan, r, karar, gerekce))

    haberler = None
    if any(p[4] in ("AL", "BEKLE") for p in planlar):
        try:
            haberler, _ = haber_cek()
            if not haberler:
                haberler = None
        except Exception:
            haberler = None

    al, bekle, gec = [], [], []
    for c, s, plan, r, karar, gerekce in planlar:
        if karar == "AL":
            al.append(kart(c, s, plan, r, gerekce, haberler))
        elif karar == "BEKLE":
            bekle.append(kart(c, s, plan, r, gerekce, haberler))
        else:
            gec.append(f"• {c} — {gerekce}")

    bolumler = [f"🔎 Kripto Masa · {len(bul)} coinde hacim hareketi"]
    if al:
        bolumler.append("✅ AL\n\n" + "\n\n".join(al))
    if bekle:
        bolumler.append("⏳ BEKLE\n\n" + "\n\n".join(bekle))
    if gec:
        bolumler.append("⛔ GEÇ\n" + "\n".join(gec))
    if dusus:
        bolumler.append("📉 Düşüşte (spot'ta işlem yok): " + ", ".join(dusus))
    if belirsiz:
        bolumler.append("➖ Hareket küçük: " + ", ".join(belirsiz))
    bolumler.append(f"📒 {kayit_sayisi} öneri kaydedildi")

    if kayit_sayisi > 0:
        telegram("\n\n".join(bolumler))
    else:
        print("plan yok, mesaj gönderilmedi")
