import re
import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

FEEDS = [
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/"),
    ("Cointelegraph", "https://cointelegraph.com/rss"),
    ("Decrypt", "https://decrypt.co/feed"),
]

# Küçük harfle de eşleşecek isimler. Kısa kodlar (BTC, LINK...) sadece BÜYÜK harfle eşleşir.
ISIMLER = {
    "BTC": ["bitcoin"],
    "ETH": ["ethereum"],
    "BNB": ["bnb chain", "binance coin"],
    "XRP": ["ripple"],
    "SOL": ["solana"],
    "LINK": ["chainlink"],
    "ADA": ["cardano"],
}
SAAT = 24
EN_FAZLA = 3


def temizle(metin):
    return re.sub(r"<[^>]+>", " ", metin or "")


def haber_cek():
    haberler = []
    durum = []
    sinir = datetime.now(timezone.utc) - timedelta(hours=SAAT)
    for kaynak, url in FEEDS:
        try:
            r = requests.get(
                url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (kripto-masa)"}
            )
            if r.status_code != 200:
                durum.append(f"{kaynak}: HTTP {r.status_code}")
                continue
            kok = ET.fromstring(r.content)
            sayi = 0
            for item in kok.iter("item"):
                baslik = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                aciklama = temizle(item.findtext("description"))
                try:
                    tarih = parsedate_to_datetime(item.findtext("pubDate"))
                    if tarih.tzinfo is None:
                        tarih = tarih.replace(tzinfo=timezone.utc)
                except Exception:
                    continue
                if tarih < sinir:
                    continue
                haberler.append({
                    "kaynak": kaynak,
                    "baslik": baslik,
                    "link": link,
                    "metin": baslik + " " + aciklama,
                    "tarih": tarih,
                })
                sayi += 1
            durum.append(f"{kaynak}: {sayi} haber (son {SAAT} saat)")
        except Exception as e:
            durum.append(f"{kaynak}: hata ({type(e).__name__})")
    return haberler, durum


def eslesir(coin, metin):
    for isim in ISIMLER[coin]:
        if re.search(rf"\b{re.escape(isim)}\b", metin, re.IGNORECASE):
            return True
    return re.search(rf"\b{coin}\b", metin) is not None


def coin_haberleri(coin, haberler):
    bulunan = [h for h in haberler if eslesir(coin, h["metin"])]
    bulunan.sort(key=lambda h: h["tarih"], reverse=True)
    return bulunan[:EN_FAZLA]


if __name__ == "__main__":
    haberler, durum = haber_cek()
    for d in durum:
        print(d)
    print(f"toplam {len(haberler)} haber")
    for coin in ISIMLER:
        bul = coin_haberleri(coin, haberler)
        print(f"\n{coin}: {len(bul)} haber")
        for h in bul:
            print(f"  - {h['kaynak']}: {h['baslik']}")
