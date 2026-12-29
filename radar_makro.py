import os
import html
import urllib.parse
import requests
import yfinance as yf
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types

yf.set_tz_cache_location("/tmp/yf_cache")

# ==========================================
# KONFIGURASI API & TELEGRAM
# ==========================================
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"].strip()
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()

# Daftar Indikator Arus Uang Global & Lokal
INDIKATOR_MAKRO = {
    "S&P 500 (Saham AS)": "^GSPC",
    "Emerging Markets (Dana Asia/EM)": "EEM",
    "Obligasi AS 10Y (Yield %)": "^TNX",
    "Indeks Dolar AS (DXY)": "DX-Y.NYB",
    "IHSG (Pasar Saham Lokal)": "^JKSE",
    "Kurs USD/IDR (Rupiah)": "IDR=X",
    "Emas Dunia (USD/oz)": "GC=F",
    "Bitcoin (Kripto Utama)": "BTC-USD"
}

def kirim_telegram(pesan):
    sub_tele = "api." + "telegram.org"
    base_api = f"https://{sub_tele}/bot"
    url = f"{base_api}{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": pesan,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    resp = requests.post(url, json=payload, timeout=15)
    print("Status Pengiriman Telegram Makro:", resp.status_code, resp.text)

def tarik_data_makro():
    tickers = list(INDIKATOR_MAKRO.values())
    data = yf.download(tickers, period="5d", group_by="ticker", progress=False, threads=False)
    hasil = {}

    for nama, simbol in INDIKATOR_MAKRO.items():
        try:
            df = data[simbol].dropna()
            if len(df) >= 2:
                prev = float(df["Close"].iloc[-2])
                curr = float(df["Close"].iloc[-1])
                chg = ((curr - prev) / prev) * 100
                hasil[nama] = {"harga": curr, "perubahan": chg}
        except Exception:
            continue
    return hasil

def tarik_berita_makro():
    query = urllib.parse.quote("aliran modal asing IHSG OR The Fed suku bunga OR Bank Indonesia SBN emas")
    sub_news = "news." + "google.com"
    rss_base = f"https://{sub_news}/rss/search?q="
    rss_url = f"{rss_base}{query}+when:3d&hl=id&gl=ID&ceid=ID:id"
    
    berita = []
    try:
        resp = requests.get(rss_url, timeout=10)
        soup = BeautifulSoup(resp.content, "xml")
        for item in soup.find_all("item")[:6]:
            berita.append(f"- {item.title.text}")
    except Exception:
        pass
    return "\n".join(berita) if berita else "Tidak ada berita makro menonjol."

def buat_laporan_makro():
    wib = timezone(timedelta(hours=7))
    waktu_sekarang = datetime.now(wib).strftime("%d %b %Y, %H:%M WIB")
    
    data_makro = tarik_data_makro()
    if not data_makro:
        print("Gagal menarik data indikator makro.")
        return

    # Hitung estimasi harga emas dalam Rupiah per gram (1 troy oz = 31.1035 gram)
    kurs_idr = data_makro.get("Kurs USD/IDR (Rupiah)", {}).get("harga", 0)
    emas_usd = data_makro.get("Emas Dunia (USD/oz)", {}).get("harga", 0)
    emas_idr_gram = (emas_usd * kurs_idr) / 31.1035 if (kurs_idr and emas_usd) else 0

    ringkasan_angka = []
    for nama, val in data_makro.items():
        ringkasan_angka.append(f"• {nama}: <b>{val['harga']:,.2f}</b> ({val['perubahan']:+.2f}%)")
    if emas_idr_gram > 0:
        ringkasan_angka.append(f"• Estimasi Emas Dunia (IDR/gram): <b>Rp{emas_idr_gram:,.0f}</b>")

    teks_angka = "\n".join(ringkasan_angka)
    berita_terkini = tarik_berita_makro()

    prompt = f"""
    Anda adalah analis makroekonomi dan alokasi aset (Asset Allocation Strategist).
    Berdasarkan data pasar aktual per {waktu_sekarang} dan berita 3 hari terakhir:

    DATA INDIKATOR GLOBAL & LOKAL:
    {teks_angka}

    BERITA MAKRO TERKINI:
    {berita_terkini}

    Buatlah laporan singkat, tajam, dan praktis (maksimal 220 kata) dalam bahasa Indonesia dengan struktur:
    1. ARAH UANG GLOBAL (100%): Jelaskan kemana dana besar dunia bergerak hari ini (apakah sedang memburu obligasi/kas USD, rotasi ke Asia/Emerging Markets, atau masuk aset berisiko).
    2. PEMBAGIAN UANG LOKAL INDONESIA (100%): Jelaskan posisi dana domestik saat ini antara Perbankan/Deposito, SBN/Obligasi Negara, Saham BEI (Blue Chip/Dividen/Turnaround), dan Emas/Kripto.
    3. STRATEGI ALOKASI UANG DINGIN HARI INI: Berikan saran persentase taktis (total 100%) untuk penempatan uang dingin investor ritel Indonesia hari ini (misal: berapa % di Kas/RDPU siap tembak, % di SBN/Obligasi, % cicil Saham BEI diskon, % Emas/Kripto) beserta alasannya.

    Gunakan bahasa lugas tanpa format markdown bintang (**), cukup pakai huruf kapital untuk subjudul.
    """

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.3)
        )
        analisis_ai = html.escape(response.text.strip())

        pesan_final = (
            f"🌍 <b>PETA ALIRAN UANG GLOBAL & LOKAL (100%)</b>\n"
            f"🕒 <i>{waktu_sekarang}</i>\n\n"
            f"📊 <b>INDIKATOR UTAMA HARI INI:</b>\n{teks_angka}\n\n"
            f"━━━━━━━━━━━━━━\n\n"
            f"🧠 <b>ANALISIS & ALOKASI UANG DINGIN (AI):</b>\n{analisis_ai}"
        )
        kirim_telegram(pesan_final)
        print("Laporan makro berhasil dikirim ke Telegram.")
    except Exception as e:
        print("Error saat membuat laporan makro:", e)

if __name__ == "__main__":
    buat_laporan_makro()
