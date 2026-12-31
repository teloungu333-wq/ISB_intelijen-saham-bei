import os
import time
import json
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from youtube_uploader import buat_dan_unggah_shorts

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TOKEN_TELEGRAM = os.environ["TELEGRAM_TOKEN"].strip()
ID_CHAT = os.environ["TELEGRAM_CHAT_ID"].strip()
FILE_RIWAYAT = "riwayat.txt"

# Daftar model Gemini berurutan (Utama -> Cadangan 1 -> Cadangan 2)
DAFTAR_MODEL_GEMINI = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-3-flash"
]

RSS_FEEDS = [
    "".join(["https://", "cnbcindonesia.com", "/market/rss"]),
    "".join(["https://", "www.kontan.co.id", "/rss"]),
    "".join(["https://", "antaranews.com", "/rss/ekonomi.xml"])
]

SYSTEM_PROMPT = """
PERAN & GAYA BERPIKIR:
Kamu adalah analis pasar modal independen dan penerjemah kebijakan/aksi korporasi untuk Bursa Efek Indonesia (BEI) dengan sudut pandang melindungi investor ritel.

PRINSIP ANALISIS WAJIB:
1. JANGAN PERCAYA JUDUL MANIS / BAHASA HUMAS: Bongkar bahasa diplomatis korporasi atau pemerintah menjadi fakta telanjang.
2. IKUTI ALIRAN UANG (IKUTI UANG): Selalu bertanya "Siapa yang sebenarnya dapat uang tunai dan siapa yang menanggung beban/risiko?".
3. DETEKSI JEBAKAN RITEL: Waspadai potensi dilusi saham (Right Issue/Private Placement tanpa ekspansi yang jelas), valuasi terlalu mahal, atau sentimen sesaat.
4. WAJIB LOLOSKAN (JANGAN DI-SKIP): Setiap berita tentang laporan keuangan rugi/laba anjlok, rencana akuisisi/merger, pembagian dividen besar, suspensi/sanksi BEI/OJK, atau perubahan kepemilikan pengendali.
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
  "naskah_video": "Naskah narasi lisan 60-85 kata (durasi 35-45 detik) bergaya presenter berita pasar modal yang lugas, tanpa emoji atau tanda baca aneh"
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

def analisis_dengan_fallback(konten):
    error_terakhir = None
    for nama_model in DAFTAR_MODEL_GEMINI:
        try:
            respons = client.models.generate_content(
                model=nama_model,
                contents=konten,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT
                )
            )
            return respons.text
        except Exception as e:
            print(f"[INFO] Model {nama_model} gagal ({e}), beralih ke model cadangan...")
            error_terakhir = e
            time.sleep(2)
    raise Exception(f"Semua model Gemini gagal merespons. Error terakhir: {error_terakhir}")

def kirim_telegram(pesan):
    base_url = "".join(["https://", "api.telegram.org", "/bot"])
    url = f"{base_url}{TOKEN_TELEGRAM}/sendMessage"
    muatan = {
        "chat_id": ID_CHAT,
        "text": pesan,
        "disable_web_page_preview": True
    }
    res = requests.post(url, json=muatan)
    print("Status Telegram:", res.status_code, res.text)
    return res.status_code == 200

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
                teks_mentah = analisis_dengan_fallback(konten)
                hasil = teks_mentah.strip().replace("```json", "").replace("```", "").strip()

                # Jika berita tidak relevan, simpan ke riwayat agar tidak dicek AI lagi
                if "LEWATI" in hasil:
                    print("Berita dilewati AI:", entri.title)
                    simpan_riwayat(tautan)
                    riwayat.add(tautan)
                    time.sleep(5)
                    continue

                data = json.loads(hasil)
                pos = ", ".join(data.get("positif_saham", [])) or "-"
                neg = ", ".join(data.get("negatif_saham", [])) or "-"

                pesan = (
                    f"📊 BEDAH INTELIJEN PASAR BEI\n\n"
                    f"📰 {data['judul']}\n\n"
                    f"🔍 Terjemahan Jujur:\n{data['terjemahan_jujur']}\n\n"
                    f"💰 Siapa yang Untung:\n{data['siapa_diuntungkan']}\n\n"
                    f"⚠️ Jebakan / Waspada Ritel:\n{data['jebakan_ritel']}\n\n"
                    f"📈 Berpotensi Positif: {pos}\n"
                    f"📉 Berpotensi Negatif: {neg}\n\n"
                    f"⚙️ Mekanisme Keuangan:\n{data['mekanisme_keuangan']}\n\n"
                    f"🔗 Baca Berita Asli: {tautan}"
                )

                sukses_tg = kirim_telegram(pesan)
                if sukses_tg:
                    berita_terkirim += 1

                # Output terpisah: Buat & Unggah Video YouTube Shorts
                sukses_yt = True
                if video_terunggah < MAKS_VIDEO_PER_SESI and os.environ.get("YOUTUBE_REFRESH_TOKEN"):
                    naskah = data.get("naskah_video") or data["terjemahan_jujur"]
                    ringkasan_layar = (
                        f"INTI BERITA:\n{data['terjemahan_jujur']}\n\n"
                        f"SAHAM TERDAMPAK: (+){pos} | (-){neg}"
                    )
                    sukses_yt = buat_dan_unggah_shorts(data["judul"], naskah, ringkasan_layar)
                    if sukses_yt:
                        video_terunggah += 1

                # SIMPAN KE RIWAYAT HANYA JIKA TELEGRAM & YOUTUBE BERHASIL
                if sukses_tg and sukses_yt:
                    simpan_riwayat(tautan)
                    riwayat.add(tautan)
                else:
                    print(f"[INFO] Tautan belum disimpan ke riwayat agar dicoba ulang nanti: {tautan}")

                time.sleep(5)

            except Exception as e:
                print(f"Kesalahan memproses '{entri.title}': {e}")
                time.sleep(5)

    if berita_terkirim == 0:
        print("Selesai: Tidak ada berita baru yang lolos filter pada sesi ini.")

if __name__ == "__main__":
    proses_berita()
