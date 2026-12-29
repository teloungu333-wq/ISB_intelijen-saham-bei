import os
import json
import html
import urllib.parse
import requests
import yfinance as yf
import yfscreen as yfs
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types

# Mencegah error "database is locked" pada yfinance di GitHub Actions
yf.set_tz_cache_location("/tmp/yf_cache")

# ==========================================
# KONFIGURASI API, TELEGRAM & AMBANG BATAS
# ==========================================
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"].strip()
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()
FILE_RIWAYAT = "riwayat_harga.json"

MIN_NILAI_TRANSAKSI = 10_000_000_000      # Minimal transaksi Rp 10 Miliar
BATAS_TX_BLUECHIP = 150_000_000_000       # Transaksi >= Rp 150 Miliar dianggap kelas Big Cap / Blue Chip

AMBANG_BLUECHIP_PANTAU = 3.5              # Blue chip bergerak >= 3.5% masuk Info Pantau
AMBANG_BLUECHIP_KRITIS = 7.0              # Blue chip bergerak >= 7.0% masuk Sinyal Kritis

AMBANG_REGULER_PANTAU = 7.5               # Lapis dua / turnaround bergerak >= 7.5% masuk Info Pantau
AMBANG_REGULER_KRITIS = 12.0              # Lapis dua / turnaround bergerak >= 12.0% masuk Sinyal Kritis

# ==========================================
# FUNGSI RIWAYAT & TELEGRAM
# ==========================================
def muat_riwayat():
    wib = timezone(timedelta(hours=7))
    hari_ini = datetime.now(wib).strftime("%Y-%m-%d")
    if os.path.exists(FILE_RIWAYAT):
        try:
            with open(FILE_RIWAYAT, "r", encoding="utf-8") as f:
                data = json.load(f)
                if data.get("tanggal") == hari_ini:
                    return data
        except Exception:
            pass
    return {"tanggal": hari_ini, "terkirim": []}

def simpan_riwayat(data):
    with open(FILE_RIWAYAT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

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
    print("Status Pengiriman Telegram:", resp.status_code, resp.text)

# ==========================================
# FUNGSI PENYARING PASAR & AI GEMINI 3.5
# ==========================================
def hitung_batas_ara_arb(prev_close):
    if prev_close <= 200:
        return 35.0
    elif prev_close <= 5000:
        return 25.0
    else:
        return 20.0

def ambil_kandidat_pasar_bei():
    try:
        filters = [
            ["eq", ["region", "id"]],
            ["gt", ["dayvolume", 100000]]
        ]
        query = yfs.create_query(filters)
        payload = yfs.create_payload("equity", query, size=250)
        df = yfs.get_data(payload)
        if df is not None and not df.empty:
            return [t for t in df["symbol"].tolist() if str(t).endswith(".JK")]
    except Exception as e:
        print("Info yfscreen:", e)
    return []

def cek_fundamental_dan_dividen(info):
    market_cap = info.get("marketCap", 0) or 0
    roe = info.get("returnOnEquity", 0) or 0
    eps = info.get("trailingEps", 0) or 0
    per = info.get("trailingPE", 0) or 0
    sector = info.get("sector", "")
    der = info.get("debtToEquity", 0) or 0
        raw_div = info.get("dividendYield", 0) or 0
    div_yield = raw_div * 100 if raw_div < 1 else raw_div

    is_dividen_jumbo = div_yield >= 6.0

    is_sehat = True
    if market_cap < 3_000_000_000_000 or eps <= 0:
        is_sehat = False
    elif roe < 0.10 or (per <= 0 or per > 30):
        is_sehat = False
    elif sector != "Financial Services" and der > 150:
        is_sehat = False

    return is_sehat, is_dividen_jumbo, div_yield, market_cap

def analisis_ai_emiten(kode_saham, nama_pt, perubahan_persen, rasio_volume, is_sehat, div_yield, kelas_saham):
    query = urllib.parse.quote(
        f'saham {kode_saham} OR "{nama_pt}" (asing OR akumulasi OR dividen OR akuisisi OR danantara OR restrukturisasi OR kinerja)'
    )
    sub_news = "news." + "google.com"
    rss_base = f"https://{sub_news}/rss/search?q="
    rss_url = f"{rss_base}{query}+when:14d&hl=id&gl=ID&ceid=ID:id"

    daftar_berita = []
    link_utama = ""
    try:
        resp = requests.get(rss_url, timeout=10)
        soup = BeautifulSoup(resp.content, "xml")
        items = soup.find_all("item")[:8]
        for idx, item in enumerate(items):
            daftar_berita.append(f"- {item.title.text}")
            if idx == 0:
                link_utama = item.link.text
    except Exception:
        pass

    teks_berita = "\n".join(daftar_berita) if daftar_berita else "Tidak ada berita spesifik 14 hari terakhir."

    prompt = f"""
    Analisis emiten BEI berikut yang sedang bergerak {perubahan_persen:+.2f}% hari ini:
    - Kode & Nama: {kode_saham} ({nama_pt})
    - Kelas Emiten: {kelas_saham}
    - Lonjakan Volume Hari Ini vs Rata-rata 20 Hari: {rasio_volume:.1f}x
    - Status Fundamental Rasio: {"SEHAT/MAPAN" if is_sehat else "BELUM MAPAN / FASE RESTRUKTURISASI"}
    - Dividend Yield Tercatat: {div_yield:.2f}%
    - Berita 14 Hari Terakhir:
    {teks_berita}

    TUGAS PENYARINGAN KETAT:
    1. Jika ada indikasi BAHAYA (PKPU, pailit, gagal bayar, suspensi bursa, papan pemantauan khusus/FCA, korupsi, fraud, rugi membengkak, atau saham gorengan tanpa fundamental), balas status: "BAHAYA".
    2. Jika aman dari bahaya DAN memenuhi minimal SATU dari kriteria berikut:
       - Fundamental SEHAT/MAPAN (terutama Blue Chip / Big Cap yang sedang koreksi atau menguat)
       - Ada katalis DIVIDEN JUMBO (dividend yield >= 6% atau berita pembagian dividen besar)
       - Ada sinyal AKUMULASI ASING (net foreign buy) atau AKUMULASI INSTITUSI DALAM NEGERI (Danantara, dana pensiun, pengendali lokal, atau lonjakan volume >= 2.0x pada emiten bereputasi)
       - Ada katalis PEMULIHAN / TURNAROUND nyata (akuisisi, tender offer, pengendali baru bereputasi, restrukturisasi sehat, balik laba)
       maka balas status: "LOLOS".
    3. Jika tidak ada bahaya tetapi juga tidak memenuhi poin 2 (pergerakan spekulatif tanpa dasar), balas status: "ABAIKAN".

    Balas HANYA dalam format JSON valid tanpa markdown tambahan:
    {{
      "status": "BAHAYA",
      "tag_katalis": "Kategori relevan",
      "alasan_singkat": "Penjelasan 1-2 kalimat lugas tentang katalis, arus dana asing/domestik, dividen, atau penyebab harga bergerak"
    }}
    """

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2)
        )
        hasil_teks = response.text.strip().replace("```json", "").replace("```", "").strip()
        hasil_json = json.loads(hasil_teks)
        return (
            hasil_json.get("status", "ABAIKAN"),
            hasil_json.get("tag_katalis", "Saham Pilihan"),
            hasil_json.get("alasan_singkat", ""),
            link_utama
        )
    except Exception as e:
        print(f"Error AI pada {kode_saham}:", e)
        return "ABAIKAN", "", "", ""

# ==========================================
# EKSEKUSI UTAMA
# ==========================================
def jalankan_radar():
    riwayat = muat_riwayat()
    sudah_terkirim = set(riwayat["terkirim"])

    daftar_ticker = ambil_kandidat_pasar_bei()
    if not daftar_ticker:
        print("Tidak ada kandidat pasar yang ditarik.")
        return

    print(f"Memindai {len(daftar_ticker)} saham aktif BEI...")
    data_harga = yf.download(daftar_ticker, period="20d", group_by="ticker", progress=False, threads=False)
    sinyal_valid = []
    log_terpantau = []

    for ticker in daftar_ticker:
        kode = ticker.replace(".JK", "")

        try:
            df_t = data_harga[ticker].dropna()
            if len(df_t) < 5:
                continue

            prev_close = float(df_t["Close"].iloc[-2])
            current_price = float(df_t["Close"].iloc[-1])
            volume_hari_ini = float(df_t["Volume"].iloc[-1])
            rata_volume_20d = float(df_t["Volume"].iloc[:-1].mean())

            if prev_close <= 0 or current_price <= 0:
                continue

            nilai_transaksi = current_price * volume_hari_ini
            if nilai_transaksi < MIN_NILAI_TRANSAKSI:
                continue

            perubahan_persen = ((current_price - prev_close) / prev_close) * 100
            abs_persen = abs(perubahan_persen)
            batas_maks = hitung_batas_ara_arb(prev_close)

            # Tentukan kelas saham & ambang batas berdasarkan likuiditas transaksi harian
            if nilai_transaksi >= BATAS_TX_BLUECHIP:
                kelas_saham = "BLUE CHIP / BIG CAP"
                ambang_pantau = AMBANG_BLUECHIP_PANTAU
                ambang_kritis = AMBANG_BLUECHIP_KRITIS
            else:
                kelas_saham = "MID/SMALL CAP & TURNAROUND"
                ambang_pantau = AMBANG_REGULER_PANTAU
                ambang_kritis = AMBANG_REGULER_KRITIS

            ambang_atas = batas_maks * 0.94

            if abs_persen >= ambang_pantau:
                log_terpantau.append(f"{kode} ({perubahan_persen:+.2f}%, Tx Rp{nilai_transaksi/1e9:.1f}M)")

            # Tentukan level sinyal (INFO PANTAU atau SINYAL KRITIS)
            level_sinyal = None
            if ambang_kritis <= abs_persen <= ambang_atas:
                level_sinyal = "SINYAL KRITIS"
            elif ambang_pantau <= abs_persen < ambang_kritis:
                level_sinyal = "INFO PANTAU"

            if not level_sinyal:
                continue

            # Kunci unik riwayat: kode + level (agar jika naik dari PANTAU ke KRITIS tetap dikirim)
            kunci_riwayat = f"{kode}_{level_sinyal}"
            if kunci_riwayat in sudah_terkirim:
                continue

            arah = "MENDEKATI ARA" if perubahan_persen > 0 else "MENDEKATI ARB"
            rasio_volume = (volume_hari_ini / rata_volume_20d) if rata_volume_20d > 0 else 1.0

            info = yf.Ticker(ticker).info
            nama_pt = info.get("shortName", kode)
            is_sehat, is_dividen_jumbo, div_yield, market_cap = cek_fundamental_dan_dividen(info)

            # Koreksi kelas saham jika market cap > Rp 50 Triliun meski transaksi hari itu di bawah 150 M
            if market_cap >= 50_000_000_000_000:
                kelas_saham = "BLUE CHIP / BIG CAP"

            status, tag_katalis, alasan, link_berita = analisis_ai_emiten(
                kode, nama_pt, perubahan_persen, rasio_volume, is_sehat, div_yield, kelas_saham
            )
            print(f"Evaluasi AI -> {kode} [{level_sinyal}] ({perubahan_persen:+.2f}%): Status={status} | {alasan}")

            if status == "LOLOS":
                ikon_arah = "🟢" if perubahan_persen > 0 else "🔴"
                ikon_level = "🚨" if level_sinyal == "SINYAL KRITIS" else "👀"
                info_div = f" | Dividen: {div_yield:.1f}%" if div_yield > 0 else ""
                alasan_aman = html.escape(alasan)
                tag_aman = html.escape(tag_katalis)

                pesan = (
                    f"{ikon_level} <b>[{level_sinyal}] {ikon_arah} {arah}: {kode}</b> ({perubahan_persen:+.2f}% / Batas ±{batas_maks:.0f}%)\n"
                    f"🏢 Kelas: <b>{kelas_saham}</b>\n"
                    f"🏷️ Katalis: <b>{tag_aman}</b>\n"
                    f"💵 Harga: Rp{current_price:,.0f} | Transaksi: Rp{nilai_transaksi/1e9:,.1f} M (Vol {rasio_volume:.1f}x){info_div}\n"
                    f"🧠 Analisis AI: {alasan_aman}"
                )
                if link_berita:
                    pesan += f'\n🔗 <a href="{link_berita}">Baca Berita Terkait</a>'

                sinyal_valid.append(pesan)
                riwayat["terkirim"].append(kunci_riwayat)

        except Exception:
            continue

    if log_terpantau:
        print("Kandidat lolos ambang harga hari ini:", ", ".join(log_terpantau))

    if sinyal_valid:
        header = "📡 <b>RADAR DINI BEI (BLUE CHIP, DIVIDEN, AKUMULASI & TURNAROUND)</b> 📡\n\n"
        kirim_telegram(header + "\n\n━━━━━━━━━━━━━━\n\n".join(sinyal_valid))
        simpan_riwayat(riwayat)
        print(f"Selesai: {len(sinyal_valid)} sinyal terkirim ke Telegram.")
    else:
        print("Selesai: Belum ada emiten yang memenuhi seluruh kriteria pada sesi ini.")

if __name__ == "__main__":
    jalankan_radar()
