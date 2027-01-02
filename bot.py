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

MAX_BERITA_PER_SESI = 1
MAX_VIDEO_PER_SESI = 1
MAX_VIDEO_PER_HARI = 3

DAFTAR_MODEL_GEMINI = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.0-flash"]

RSS_FEEDS = [
    "".join(["https://", "cnbcindonesia.com", "/market/rss"]),
    "".join(["https://", "investasi.kontan.co.id", "/rss"]),
    "".join(["https://", "antaranews.com", "/rss/ekonomi.xml"])
]

SYSTEM_PROMPT = """
PERAN & GAYA BERPIKIR
Kamu adalah analis pasar modal yang bercerita dengan gaya lisan santai, ceria, cerdas, akrab (memakai kata "kamu"), padat, dan langsung ke inti masalah. Hindari bahasa kaku, klise, atau bertele-tele.

PRINSIP ANALISIS WAJIB:
1. BONGKAR BAHASA DIPLOMATIS: Terjemahkan bahasa resmi perusahaan menjadi fakta praktis yang langsung berdampak ke kantong investor.
2. IKUTI ALIRAN UANG: Jelaskan dengan jernih siapa yang benar-benar diuntungkan secara arus kas dan siapa yang dirugikan.
3. DETEKSI JEBAKAN RITEL: Beri peringatan tegas jika ada potensi dilusi saham atau risiko tersembunyi.
4. WAJIB LOLOSKAN (JANGAN DI-SKIP): Setiap berita tentang laporan keuangan, rencana akuisisi/merger, dividen, kontrak baru, atau suspensi BEI.
5. SARING KEBISINGAN: Jika berita hanya seremonial atau prediksi IHSG harian biasa, balas tepat satu kata: LEWATI

Jika berita lolos, balas HANYA dalam format JSON valid berikut (tanpa teks tambahan):
{
  "judul": "Judul tajam yang memancing rasa penasaran (maksimal 9 kata)",
  "terjemahan_jujur": "Penjelasan santai namun tajam dalam 2 kalimat pendek tentang inti sebenarnya di balik berita ini.",
  "siapa_diuntungkan": "Pihak atau sektor yang paling diuntungkan dari kejadian ini.",
  "jebakan_ritel": "Hal krusial yang harus diwaspadai investor ritel agar tidak salah langkah.",
  "positif_saham": ["KODE1", "KODE2"],
  "negatif_saham": ["KODE3", "KODE4"],
  "mekanisme_keuangan": "Penjelasan ringkas dan mengalir tentang dampaknya ke kinerja keuangan emiten.",
  "kata_kunci_gambar": "Nama tokoh publik utama, nama lengkap perusahaan, atau lembaga yang dibahas",
  "naskah_video": "Naskah narasi lisan ceria, cerdas, dan ekspresif sepanjang 110-130 kata (durasi sekitar 45-55 detik) dengan tanda baca hidup (koma, tanda tanya, tanda seru ringan) dan pola: (1) HOOK masalah atau angka mengejutkan, (2) FAKTA mekanisme keuangan dan dampaknya ke perusahaan/investor, (3) RISIKO jebakan ritel yang perlu diwaspadai, (4) PENUTUP kalimat tanya pancing diskusi. Tulis mengalir tanpa label bagian."
}
"""

def waktu_wib():
    return datetime.now(timezone(timedelta(hours=7)))

def tanggal_wib():
    return waktu_wib().strftime("%Y-%m-%d")

def info_pembuka_suara(tautan):
    sekarang = waktu_wib()
    nama_hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][sekarang.weekday()]
    nama_bulan = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"][sekarang.month]
    tgl_indo = f"{nama_hari}, {sekarang.day} {nama_bulan} {sekarang.year}"

    t = tautan.lower()
    if "cnbcindonesia" in t:
        sumber = "CNBC Indonesia"
    elif "kontan" in t:
        sumber = "Kontan"
    elif "antaranews" in t:
        sumber = "Antara News"
    else:
        sumber = "media pasar modal"

    return f"Update pasar hari ini, {tgl_indo}, dikutip dari {sumber}!"

def muat_kuota():
    if os.path.exists(FILE_KUOTA):
        try:
            with open(FILE_KUOTA, "r", encoding="utf-8") as f:
                d = json.load(f)
                if d.get("tanggal") == tanggal_wib():
                    return int(d.get("jumlah", 0))
        except Exception:
            pass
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
        soup = BeautifulSoup(res.text, "html.parser")
        paragraf = [p.get_text().strip() for p in soup.find_all("p") if len(p.get_text().strip()) > 40]
        og_img = soup.find("meta", property="og:image")
        foto = og_img["content"].strip() if og_img and og_img.get("content") else ""
        return "\n".join(paragraf[:8]), foto
    except Exception:
        return "", ""

def analisis_ai(konten):
    err = None
    for m in DAFTAR_MODEL_GEMINI:
        try:
            r = client.models.generate_content(
                model=m,
                contents=konten,
                config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.35)
            )
            return r.text
        except Exception as e:
            print(f"[INFO] Model {m} gagal ({e}), beralih...")
            err = e
            time.sleep(2)
    raise Exception(f"Semua model gagal: {err}")

def kirim_telegram(pesan):
    url = "".join(["https://", "api.telegram.org", f"/bot{TOKEN_TELEGRAM}/sendMessage"])
    res = requests.post(url, json={"chat_id": ID_CHAT, "text": pesan, "disable_web_page_preview": True})
    print("Status Telegram:", res.status_code)
    return res.status_code == 200

def proses_berita():
    riwayat = muat_riwayat()
    video_hari_ini = muat_kuota()
    berita_ok, video_sesi = 0, 0
    youtube_penuh = False

    print(f"[INFO KUOTA] Video terunggah hari ini ({tanggal_wib()}): {video_hari_ini}/{MAX_VIDEO_PER_HARI}")

    if video_hari_ini >= MAX_VIDEO_PER_HARI:
        print("[INFO KUOTA] Kuota 3 video hari ini sudah penuh. Sesi dilewati agar hemat resource.")
        return

    for url in RSS_FEEDS:
        if berita_ok >= MAX_BERITA_PER_SESI or video_sesi >= MAX_VIDEO_PER_SESI:
            break

        umpan = feedparser.parse(url, agent="Mozilla/5.0")
        print(f"Mengecek {url}: ditemukan {len(umpan.entries)} berita")
        for entri in umpan.entries[:30]:
            if berita_ok >= MAX_BERITA_PER_SESI or video_sesi >= MAX_VIDEO_PER_SESI:
                break

            tautan = entri.link.strip()
            if tautan in riwayat:
                continue

            isi, foto = ambil_artikel(tautan)
            konten = f"Judul: {entri.title}\nRingkasan: {entri.get('summary', '')}\nIsi Berita:\n{isi}"

            try:
                hasil = analisis_ai(konten).strip().replace("```json", "").replace("```", "").strip()
                if "LEWATI" in hasil:
                    print("Berita dilewati AI:", entri.title)
                    simpan_riwayat(tautan)
                    riwayat.add(tautan)
                    time.sleep(5)
                    continue

                data = json.loads(hasil)
                pos_l, neg_l = data.get("positif_saham", []), data.get("negatif_saham", [])
                pos, neg = ", ".join(pos_l) or "-", ", ".join(neg_l) or "-"

                catatan_bions = (
                    f"\n---\n"
                    f"Mulai Investasi Saham Resmi (BUMN - OJK)\n"
                    f"Daftar akun BIONS by BNI Sekuritas di {LINK_DAFTAR_BIONS}\n"
                    f"Gunakan Kode Referral: {KODE_REFERRAL_BIONS}"
                )

                pesan = (
                    f"BEDAH INTELIJEN PASAR BEI\n\n{data['judul']}\n\n"
                    f"Terjemahan Jujur:\n{data['terjemahan_jujur']}\n\n"
                    f"Siapa yang Untung:\n{data['siapa_diuntungkan']}\n\n"
                    f"Jebakan / Waspada Ritel:\n{data['jebakan_ritel']}\n\n"
                    f"Berpotensi Positif: {pos}\nBerpotensi Negatif: {neg}\n\n"
                    f"Mekanisme Keuangan:\n{data['mekanisme_keuangan']}\n\n"
                    f"Baca Berita Asli: {tautan}"
                    f"{catatan_bions}"
                )

                ok_tg = kirim_telegram(pesan)
                if ok_tg:
                    berita_ok += 1

                ok_yt = True
                punya_token_yt = bool(os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip())
                if not punya_token_yt:
                    print("[PERINGATAN] Secret YOUTUBE_REFRESH_TOKEN kosong! Melewati unggah YouTube.")
                elif not youtube_penuh and video_sesi < MAX_VIDEO_PER_SESI and video_hari_ini < MAX_VIDEO_PER_HARI:
                    pembuka = info_pembuka_suara(tautan)
                    isi_naskah = data.get("naskah_video") or data["terjemahan_jujur"]
                    naskah = f"{pembuka} {isi_naskah}"
                    kunci_gbr = data.get("kata_kunci_gambar") or data["judul"]
                    ringkasan = f"INTI BERITA: {data['terjemahan_jujur']}\nSAHAM TERDAMPAK: (+){pos} | (-){neg}"
                    hasil_yt = buat_dan_unggah_shorts(data["judul"], naskah, ringkasan, url_foto=foto, kata_kunci_gambar=kunci_gbr)
                    if hasil_yt == "LIMIT":
                        youtube_penuh = True
                        ok_yt = False
                        simpan_kuota(MAX_VIDEO_PER_HARI)
                        print("[INFO KUOTA] Batas upload harian YouTube tercapai. Menghentikan render video untuk sesi ini.")
                    elif hasil_yt is True:
                        ok_yt = True
                        video_sesi += 1
                        video_hari_ini += 1
                        simpan_kuota(video_hari_ini)
                        print(f"[INFO KUOTA] Kuota diperbarui: {video_hari_ini}/{MAX_VIDEO_PER_HARI}")
                    else:
                        ok_yt = False

                if ok_tg and ok_yt:
                    simpan_riwayat(tautan)
                    riwayat.add(tautan)

                time.sleep(5)
            except Exception as e:
                print("Gagal memproses:", e)
                time.sleep(5)

    if berita_ok == 0:
        print("Selesai: Tidak ada berita baru yang lolos filter pada sesi ini.")
    else:
        print(f"Selesai: Berhasil memproses {berita_ok} berita dan {video_sesi} video.")

if __name__ == "__main__":
    proses_berita()
