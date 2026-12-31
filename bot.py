import os
import time
import json
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from youtube_uploader import buat_dan_upload_shorts

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"].strip()
ID_CHAT = os.environ["TELEGRAM_CHAT_ID"].strip()
FILE_RIWAYAT = "riwayat.txt"

RSS_FEEDS = [
    "".join(["https://", "cnbcindonesia.com", "/market/rss"]),
    "".join(["https://", "www.kontan.co.id", "/rss"]),
    "".join(["https://", "antaranews.com", "/rss/ekonomi.xml"])
]

PROMPT_SISTEM = """
PERAN & GAYA BERPIKIR:
Kamu adalah analis pasar modal independen dan penerjemah kebijakan/aksi korporasi untuk Bursa Efek Indonesia (BEI) dengan gaya tajam, lugas, dan tanpa basa-basi.

PRINSIP ANALISIS WAJIB:
1. JANGAN PERCAYA JUDUL MANIS / BAHASA HUMAS: Bongkar bahasa diplomatis korporasi atau pemerintah menjadi fakta telanjang.
2. IKUTI ALIRAN UANG (IKUTI UANG): Selalu bertanya "Siapa yang sebenarnya dapat uang tunai dan siapa yang menanggung beban?"
3. DETEKSI JEBAKAN RITEL: Waspadai potensi dilusi saham (Right Issue/Private Placement tanpa ekspansi yang jelas), valuasi kemahalan, atau aksi jual pemegang saham pengendali.
4. WAJIB LOLOSKAN (JANGAN DI-SKIP): Setiap berita tentang laporan keuangan rugi/laba anjlok, rencana akuisisi/merger, pembagian dividen, suspensi BEI, atau perubahan regulasi strategis.
5. SARING KEBISINGAN: Jika berita hanya seremonial, rekomendasi teknikal harian broker, atau pergerakan IHSG harian biasa tanpa katalis fundamental, balas HANYA dengan kata: LEWATI

Jika berita memiliki dampak nyata ke ekonomi atau saham BEI, balas HANYA dalam format JSON valid berikut (tanpa teks tambahan di luar JSON):
{
  "judul": "Judul tajam & langsung ke inti masalah",
  "terjemahan_jujur": "Penjelasan blak-blakan 2-3 kalimat tentang maksud asli di balik berita/kebijakan/aksi korporasi",
  "siapa_diuntungkan": "Pihak/sektor yang benar-benar menerima arus kas atau insentif",
  "jebakan_ritel": "Risiko tersembunyi atau hal yang harus diwaspadai pemegang saham publik",
  "positif_saham": ["KODE1", "KODE2"],
  "negatif_saham": ["KODE3", "KODE4"],
  "mekanisme_keuangan": "Penjelasan singkat bagaimana kejadian ini mengubah pendapatan, biaya, utang, atau valuasi emiten",
  "naskah_video": "Naskah narasi lisan 60-85 kata (durasi 35-45 detik) bergaya presenter berita pasar modal yang lugas untuk dibacakan suara AI, tanpa simbol aneh atau hashtag"
}
"""

def muat_riwayat():
    if os.path.exists(FILE_RIWAYAT):
        with open(FILE_RIWAYAT, "r", encoding="utf-8") as f:
            return set(f.read().splitlines())
    return set()

def simpan_riwayat(tautan):
    with open(FILE_RIWAYAT, "a", encoding="utf-8") as f:
        f.write(tautan + "\n")

def ambil_isi_artikel(url):
    try:
        header = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(url, headers=header, timeout=10)
        sup = BeautifulSoup(res.text, "html.parser")
        paragraf = [p.get_text().strip() for p in sup.find_all("p") if len(p.get_text().strip()) > 40]
        return "\n".join(paragraf[:8])
    except Exception:
        return ""

def kirim_telegram(pesan):
    base_url = "".join(["https://", "api.telegram.org", "/bot"])
    url = f"{base_url}{TELEGRAM_TOKEN}/sendMessage"
    muatan = {
        "chat_id": ID_CHAT,
        "text": pesan,
        "disable_web_page_preview": True
    }
    res = requests.post(url, json=muatan)
    print("Status Telegram:", res.status_code, res.text)

def proses_berita():
    riwayat = muat_riwayat()
    berita_terkirim = 0
    video_terunggah = 0
    MAKS_VIDEO_PER_SESI = 2  # Batas aman kuota YouTube API (maks 6 video/hari)

    for url in RSS_FEEDS:
        umpan = feedparser.parse(url)
        print(f"Mengecek {url}: ditemukan {len(umpan.entries)} berita")
        for entri in umpan.entries[:20]:
            tautan = entri.link.strip()
            if tautan in riwayat:
                continue

            isi_lengkap = ambil_isi_artikel(tautan)
            konten = f"Judul: {entri.title}\nRingkasan: {entri.get('summary', '')}\nIsi Berita:\n{isi_lengkap}"

            try:
                respons = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=konten,
                    config=types.GenerateContentConfig(
                        system_instruction=PROMPT_SISTEM
                    )
                )
                hasil = respons.text.strip().replace("```json", "").replace("```", "").strip()

                simpan_riwayat(tautan)

                if "LEWATI" in hasil:
                    print("Berita dilewati AI:", entri.title)
                    time.sleep(5)
                    continue

                data = json.loads(hasil)
                pos = ", ".join(data.get("positif_saham", [])) or "-"
                neg = ", ".join(data.get("negatif_saham", [])) or "-"

                pesan = (
                    f"📊 BEDAH INTELIJEN PASAR BEI\n\n"
                    f"{data['judul']}\n\n"
                    f"🔍 Terjemahan Jujur:\n{data['terjemahan_jujur']}\n\n"
                    f"💰 Siapa yang Untung:\n{data['siapa_diuntungkan']}\n\n"
                    f"⚠️ Jebakan / Waspada Ritel:\n{data['jebakan_ritel']}\n\n"
                    f"📈 Berpotensi Positif: {pos}\n"
                    f"📉 Berpotensi Negatif: {neg}\n\n"
                    f"⚙️ Mekanisme Keuangan:\n{data['mekanisme_keuangan']}\n\n"
                    f"🔗 Baca Berita Asli: {tautan}"
                )
                kirim_telegram(pesan)
                berita_terkirim += 1

                # Output terpisah: Buat & Upload Video YouTube Shorts
                if video_terunggah < MAKS_VIDEO_PER_SESI and os.environ.get("YOUTUBE_REFRESH_TOKEN"):
                    naskah = data.get("naskah_video") or data["terjemahan_jujur"]
                    ringkasan_layar = (
                        f"INTI BERITA:\n{data['terjemahan_jujur']}\n\n"
                        f"SAHAM TERDAMPAK:\n(+) {pos}  |  (-) {neg}"
                    )
                    buat_dan_upload_shorts(data["judul"], naskah, ringkasan_layar)
                    video_terunggah += 1

                time.sleep(5)
            except Exception as e:
                print(f"Error memproses '{entri.title}': {e}")
                time.sleep(5)

    if berita_terkirim == 0:
        print("Selesai: Tidak ada berita baru yang lolos filter pada sesi ini.")

if __name__ == "__main__":
    proses_berita()
