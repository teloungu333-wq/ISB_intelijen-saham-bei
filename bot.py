import os, time, json
from datetime import datetime, timezone, timedelta
import feedparser, requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from youtube_uploader import buat_dan_unggah_shorts

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TOKEN_TELEGRAM = os.environ["TELEGRAM_TOKEN"].strip()
ID_CHAT = os.environ["TELEGRAM_CHAT_ID"].strip()
FILE_RIWAYAT, FILE_KUOTA = "riwayat.txt", "kuota_harian.json"

# Kode Referral BIONS (Aman, hanya memakai Customer ID)
KODE_REFERRAL_BIONS = "23AA88059"
LINK_DAFTAR_BIONS = "".join(["https://", "register.bions.id"])

MAKS_VIDEO_PER_SESI = 1
MAKS_VIDEO_PER_HARI = 5

DAFTAR_MODEL_GEMINI = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen"]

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
  "naskah_video": "Naskah narasi lisan 65-80 kata (durasi 35-45 detik) dengan gaya bertutur santai, elegan, dan berwibawa. Buka langsung dengan kalimat pancingan (hook) yang menarik, gunakan kalimat pendek yang enak didengar, tanpa emoji, tanpa singkatan aneh, dan tanpa bahasa kaku."
}
"""

def tanggal_wib():
    return datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d")

def muat_kuota():
    if os.path.exists(FILE_KUOTA):
        try:
            with open(FILE_KUOTA, "r", encoding="utf-8") as f:
                d = json.load(f)
            if d.get("tanggal") == tanggal_wib(): return int(d.get("jumlah", 0))
        except Exception: pass
    return 0

def simpan_kuota(jumlah):
    with open(FILE_KUOTA, "w", encoding="utf-8") as f:
        json.dump({"tanggal": tanggal_wib(), "jumlah": int(jumlah)}, f)

def muat_riwayat():
    if os.path.exists(FILE_RIWAYAT):
        with open(FILE_RIWAYAT, "r", encoding="utf-8") as f:
            return set(f.read().splitlines())
    return set()

def simpan_riwayat(tautan):
    with open(FILE_RIWAYAT, "a", encoding="utf-8") as f:
        f.write(tautan + "\n")

def ambil_artikel(url):
    try:
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        sup = BeautifulSoup(res.text, "html.parser")
        paragraf = [p.get_text().strip() for p in sup.find_all("p") if len(p.get_text().strip()) > 40]
        og_img = sup.find("meta", property="og:image")
        foto = og_img["content"].strip() if og_img and og_img.get("content") else ""
        return "\n".join(paragraf[:8]), foto
    except Exception:
        return "", ""

def analisis_ai(konten):
    err = None
    for m in DAFTAR_MODEL_GEMINI:
        try:
            r = client.models.generate_content(model=m, contents=konten, config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT))
            return r.text
        except Exception as e:
            print(f"[INFO] Model {m} gagal ({e}), beralih...")
            err = e
            time.sleep(2)
    raise Exception(f"Semua model gagal: {err}")

def kirim_telegram(pesan):
    url = f"{''.join(['https://', 'api.telegram.org', '/bot'])}{TOKEN_TELEGRAM}/sendMessage"
    res = requests.post(url, json={"chat_id": ID_CHAT, "text": pesan, "disable_web_page_preview": True})
    print("Status Telegram:", res.status_code)
    return res.status_code == 200

def proses_berita():
    riwayat = muat_riwayat()
    video_hari_ini = muat_kuota()
    berita_ok, video_sesi = 0, 0

    print(f"[INFO KUOTA] Video terunggah hari ini ({tanggal_wib()}): {video_hari_ini}/{MAKS_VIDEO_PER_HARI}")

    for url in RSS_FEEDS:
        umpan = feedparser.parse(url)
        print(f"Mengecek {url}: ditemukan {len(umpan.entries)} berita")
        for entri in umpan.entries[:20]:
            tautan = entri.link.strip()
            if tautan in riwayat: continue

            isi, foto = ambil_artikel(tautan)
            konten = f"Judul: {entri.title}\nRingkasan: {entri.get('summary', '')}\nIsi Berita:\n{isi}"

            try:
                hasil = analisis_ai(konten).strip().replace("```json", "").replace("```", "").strip()
                if "LEWATI" in hasil:
                    print("Berita dilewati AI:", entri.title)
                    simpan_riwayat(tautan); riwayat.add(tautan); time.sleep(5)
                    continue

                data = json.loads(hasil)
                pos_l, neg_l = data.get("positif_saham", []), data.get("negatif_saham", [])
                pos, neg = ", ".join(pos_l) or "-", ", ".join(neg_l) or "-"

                catatan_bions = (
                    f"\n\n━━━━━━━━━━━━━━━━━━━━\n"
                    f"💼 Mulai Investasi Saham Resmi (BUMN - OJK):\n"
                    f"Daftar akun BIONS by BNI Sekuritas di {LINK_DAFTAR_BIONS}\n"
                    f"🎁 Gunakan Kode Referral: {KODE_REFERRAL_BIONS}"
                )

                pesan = (
                    f"📊 BEDAH INTELIJEN PASAR BEI\n\n📰 {data['judul']}\n\n"
                    f"🔍 Terjemahan Jujur:\n{data['terjemahan_jujur']}\n\n"
                    f"💰 Siapa yang Untung:\n{data['siapa_diuntungkan']}\n\n"
                    f"⚠️ Jebakan / Waspada Ritel:\n{data['jebakan_ritel']}\n\n"
                    f"📈 Berpotensi Positif: {pos}\n📉 Berpotensi Negatif: {neg}\n\n"
                    f"⚙️ Mekanisme Keuangan:\n{data['mekanisme_keuangan']}\n\n"
                    f"🔗 Baca Berita Asli: {tautan}"
                    f"{catatan_bions}"
                )

                ok_tg = kirim_telegram(pesan)
                if ok_tg: berita_ok += 1

                ok_yt = True
                if video_sesi < MAKS_VIDEO_PER_SESI and video_hari_ini < MAKS_VIDEO_PER_HARI and os.environ.get("YOUTUBE_REFRESH_TOKEN"):
                    naskah = data.get("naskah_video") or data["terjemahan_jujur"]
                    kunci_gbr = data.get("kata_kunci_gambar") or data["judul"]
                    ringkasan = f"INTI BERITA:\n{data['terjemahan_jujur']}\n\nSAHAM TERDAMPAK: (+){pos} | (-){neg}"
                    ok_yt = buat_dan_unggah_shorts(data["judul"], naskah, ringkasan, url_foto=foto, kata_kunci_gambar=kunci_gbr)
                    if ok_yt:
                        video_sesi += 1
                        video_hari_ini += 1
                        simpan_kuota(video_hari_ini)
                        print(f"[INFO KUOTA] Kuota diperbarui: {video_hari_ini}/{MAKS_VIDEO_PER_HARI}")

                if ok_tg and ok_yt:
                    simpan_riwayat(tautan); riwayat.add(tautan)
                else:
                    print(f"[INFO] Tautan ditahan untuk dicoba ulang nanti: {tautan}")
                time.sleep(5)
            except Exception as e:
                print(f"Kesalahan memproses '{entri.title}': {e}"); time.sleep(5)

    if berita_ok == 0:
        print("Selesai: Tidak ada berita baru yang lolos filter pada sesi ini.")

if __name__ == "__main__":
    proses_berita()
