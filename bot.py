import os
import time
import json
from datetime import datetime, timezone, timedelta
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
FILE_KUOTA = "kuota_harian.json"

MAKS_VIDEO_PER_SESI = 1
MAKS_VIDEO_PER_HARI = 5

DAFTAR_MODEL_GEMINI = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen"
]

RSS_FEEDS = [
    "".join(["https://", "cnbcindonesia.com", "/market/rss"]),
    "".join(["https://", "www.kontan.co.id", "/rss"]),
    "".join(["https://", "antaranews.com", "/rss/ekonomi.xml"])
]

SYSTEM_PROMPT = """
PERAN & GAYA BERPIKIR:
Kamu adalah analis pasar modal independen dan mentor investasi cerdas untuk Bursa Efek Indonesia (BEI). Gaya bicaramu elegan, santai, modern, tajam, dan mudah dipahami investor ritel—seperti kreator edukasi finansial papan atas (bukan gaya pembaca berita TV yang kaku atau bahasa humas korporasi).

PRINSIP ANALISIS WAJIB:
1. BONGKAR BAHASA DIPLOMATIS: Terjemahkan bahasa resmi perusahaan atau regulator menjadi fakta praktis yang relevan bagi investor.
2. IKUTI ALIRAN UANG: Jelaskan dengan jernih siapa yang benar-benar diuntungkan secara arus kas dan siapa yang menanggung risikonya.
3. DETEKSI JEBAKAN RITEL: Beri peringatan elegan jika ada potensi dilusi saham (Right Issue/Private Placement tanpa ekspansi jelas), valuasi kemahalan, atau euforia sesaat.
4. WAJIB LOLOSKAN (JANGAN DI-SKIP): Setiap berita tentang laporan keuangan rugi/laba anjlok, rencana akuisisi/merger, pembagian dividen besar, suspensi/sanksi BEI/OJK, atau perubahan kepemilikan pengendali.
5. SARING KEBISINGAN: Jika berita hanya seremonial, rekomendasi teknikal harian broker, atau pergerakan IHSG harian biasa tanpa katalis fundamental, balas HANYA dengan kata: LEWATI

Jika berita memiliki dampak nyata ke ekonomi atau saham BEI, balas HANYA dalam format JSON valid berikut (tanpa teks tambahan di luar JSON):
{
  "judul": "Judul tajam, elegan, dan memancing rasa ingin tahu (maksimal 9 kata)",
  "terjemahan_jujur": "Penjelasan santai namun tajam dalam 2 kalimat pendek tentang inti sebenarnya di balik berita ini",
  "siapa_diuntungkan": "Pihak atau sektor yang paling diuntungkan dari kejadian ini",
  "jebakan_ritel": "Hal krusial yang perlu diwaspadai investor ritel agar tidak salah langkah",
  "positif_saham": ["KODE1", "KODE2"],
  "negatif_saham": ["KODE3", "KODE4"],
  "mekanisme_keuangan": "Penjelasan ringkas dan mengalir tentang dampaknya ke kinerja keuangan emiten",
  "kata_kunci_gambar": "Nama tokoh publik utama, nama lengkap perusahaan, atau lembaga yang dibahas (contoh: 'Otoritas Jasa Keuangan' atau 'Bank Central Asia' atau 'Sri Mulyani')",
  "naskah_video": "Naskah narasi lisan 65-80 kata (durasi 35-45 detik) dengan gaya bertutur santai, elegan, berwibawa, dan mengalir alami seperti kreator edukasi saham profesional. Buka langsung dengan kalimat pancingan (hook) yang menarik, gunakan kalimat pendek yang enak didengar, tanpa emoji, tanpa singkatan aneh, dan tanpa bahasa kaku."
}
"""

def tanggal_hari_ini_wib():
    wib = timezone(timedelta(hours=7))
    return datetime.now(wib).strftime("%Y-%m-%d")

def muat_kuota_harian():
    hari_ini = tanggal_hari_ini_wib()
    if os.path.exists(FILE_KUOTA):
        try:
            with open(FILE_KUOTA, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("tanggal") == hari_ini:
                return int(data.get("jumlah", 0))
        except Exception:
            pass
    return 0

def simpan_kuota_harian(jumlah):
    hari_ini = tanggal_hari_ini_wib()
    with open(FILE_KUOTA, "w", encoding="utf-8") as f:
        json.dump({"tanggal": hari_ini, "jumlah": int(jumlah)}, f)

def muat_riwayat():
    if os.path.exists(FILE_RIWAYAT):
        with open(FILE_RIWAYAT, "r", encoding="utf-8") as f:
            return set(f.read().splitlines())
    return set()

def simpan_riwayat(tautan):
    with open(FILE_RIWAYAT, "a", encoding="utf-8") as f:
        f.write(tautan + "\n")

def ambil_isi_dan_foto_artikel(url):
    try:
        header = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(url, headers=header, timeout=10)
        sup = BeautifulSoup(res.text, "html.parser")
        paragraf = [p.get_text().strip() for p in sup.find_all("p") if len(p.get_text().strip()) > 40]
        og_img = sup.find("meta", property="og:image")
        url_foto = og_img["content"].strip() if og_img and og_img.get("content") else ""
        return "\n".join(paragraf[:8]), url_foto
    except Exception:
        return "", ""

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
    video_hari_ini = muat_kuota_harian()
    berita_terkirim = 0
    video_sesi_ini = 0

    print(f"[INFO KUOTA] Video terunggah hari ini ({tanggal_hari_ini_wib()}): {video_hari_ini}/{MAKS_VIDEO_PER_HARI}")

    for url in RSS_FEEDS:
        umpan = feedparser.parse(url)
        print(f"Mengecek {url}: ditemukan {len(umpan.entries)} berita")
        for entri in umpan.entries[:20]:
            tautan = entri.link.strip()
            if tautan in riwayat:
                continue

            isi_lengkap, url_foto = ambil_isi_dan_foto_artikel(tautan)
            konten = f"Judul: {entri.title}\nRingkasan: {entri.get('summary', '')}\nIsi Berita:\n{isi_lengkap}"

            try:
                teks_mentah = analisis_dengan_fallback(konten)
                hasil = teks_mentah.strip().replace("```json", "").replace("```", "").strip()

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

                sukses_yt = True
                if (
                    video_sesi_ini < MAKS_VIDEO_PER_SESI
                    and video_hari_ini < MAKS_VIDEO_PER_HARI
                    and os.environ.get("YOUTUBE_REFRESH_TOKEN")
                ):
                    naskah = data.get("naskah_video") or data["terjemahan_jujur"]
                    kata_kunci_gambar = data.get("kata_kunci_gambar") or data["judul"]
                    ringkasan_layar = (
                        f"INTI BERITA:\n{data['terjemahan_jujur']}\n\n"
                        f"SAHAM TERDAMPAK: (+){pos} | (-){neg}"
                    )
                    sukses_yt = buat_dan_unggah_shorts(
                        data["judul"],
                        naskah,
                        ringkasan_layar,
                        url_foto=url_foto,
                        kata_kunci_gambar=kata_kunci_gambar
                    )
                    if sukses_yt:
                        video_sesi_ini += 1
                        video_hari_ini += 1
                        simpan_kuota_harian(video_hari_ini)
                        print(f"[INFO KUOTA] Kuota harian diperbarui: {video_hari_ini}/{MAKS_VIDEO_PER_HARI}")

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
