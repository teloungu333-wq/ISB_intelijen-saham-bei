import os, time, json
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse, urlunparse
import email.utils
import feedparser, requests
from bs4 import BeautifulSoup
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
TOKEN_TELEGRAM = os.environ["TELEGRAM_TOKEN"].strip()
ID_CHAT = os.environ["TELEGRAM_CHAT_ID"].strip()

FILE_RIWAYAT_CSR = "riwayat_csr.txt"
FILE_PROFIL_CSR = "profil_csr_perusahaan.json"

MAX_CSR_PER_SESI = 5
MAX_UMUR_BERITA_HARI = 14
DAFTAR_MODEL_GEMINI = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.0-flash"]

# Daftar putih domain resmi (Kantor Berita Negara, Media Terverifikasi Dewan Pers, & Regulator)
DOMAIN_LEGAL_RESMI = {
    "antaranews.com": "LKBN Antara (Kantor Berita Negara)",
    "kontan.co.id": "Harian Kontan (Kompas Gramedia)",
    "cnbcindonesia.com": "CNBC Indonesia (Trans Media)",
    "ojk.go.id": "Otoritas Jasa Keuangan (OJK)",
    "kemenag.go.id": "Kementerian Agama RI",
    "bumn.go.id": "Kementerian BUMN RI",
    "pajak.go.id": "Direktorat Jenderal Pajak (Kemenkeu)",
    "kemenkeu.go.id": "Kementerian Keuangan RI",
    "idx.co.id": "Bursa Efek Indonesia (BEI)"
}

# Kanal RSS Resmi Terverifikasi
RSS_CSR_FEEDS = [
    "".join(["https://", "www.antaranews.com", "/rss/humaniora.xml"]),
    "".join(["https://", "www.antaranews.com", "/rss/ekonomi.xml"]),
    "".join(["https://", "www.antaranews.com", "/rss/ekonomi-bisnis.xml"]),
    "".join(["https://", "www.antaranews.com", "/rss/politik.xml"]),
    "".join(["https://", "nasional.kontan.co.id", "/rss"]),
    "".join(["https://", "industri.kontan.co.id", "/rss"]),
    "".join(["https://", "keuangan.kontan.co.id", "/rss"]),
    "".join(["https://", "www.cnbcindonesia.com", "/news/rss"]),
    "".join(["https://", "www.cnbcindonesia.com", "/syariah/rss"])
]

SYSTEM_PROMPT_CSR = """
PERAN & TUJUAN:
Kamu adalah analis regulasi filantropi dan intelijen Corporate Social Responsibility (CSR / TJSL) yang bertugas mendukung tim kemitraan strategis LAZNAS Dompet Yatim dan Dhuafa (Domyadhu - SK Kemenag RI No. 1211 Tahun 2024).

TUGAS UTAMA (DETEKSI 3 KATEGORI PENTING):
1. ATURAN_PEMERINTAH: Perubahan regulasi atau kebijakan resmi dari OJK, Kementerian BUMN, Kemenag, Ditjen Pajak/Kemenkeu, Bappeda, atau Pemda terkait TJSL, CSR, insentif pajak sumbangan (PP 93/2010), pelaporan keberlanjutan (ESG / POJK 51), atau tata kelola LAZNAS.
2. KEBIJAKAN_PERUSAHAAN: Pengumuman fokus program CSR/TJSL tahunan perusahaan, pembukaan hibah/grant, ekspansi pabrik/cabang baru (yang mewajibkan alokasi CSR wilayah sekitar), atau penetapan anggaran keberlanjutan emiten terbuka (Tbk) dan BUMN.
3. KEBIASAAN_PERUSAHAAN: Aksi nyata penyaluran bantuan perusahaan (hibah material bangunan/keramik/semen, pembangunan sumur bor/sanitasi, renovasi ruang kelas/masjid, beasiswa yatim-dhuafa, atau donasi perangkat IT) yang menunjukkan pola kebiasaan rutin dan wilayah prioritas perusahaan tersebut.

SARING KEBISINGAN & JAGA AKURASI:
- Jangan pernah mengarang nama nomor peraturan, nominal anggaran, atau nama pejabat jika tidak tertulis jelas dalam teks berita.
- Jika berita tidak masuk ke dalam 3 kategori di atas, balas tepat satu kata: LEWATI

Jika berita lolos, balas HANYA dalam format JSON valid berikut (tanpa teks tambahan):
{
  "kategori": "ATURAN_PEMERINTAH | KEBIJAKAN_PERUSAHAAN | KEBIASAAN_PERUSAHAAN",
  "entitas": "Nama lengkap perusahaan, kementerian, atau lembaga (sertakan kode saham jika Tbk)",
  "judul_ringkas": "Inti informasi dalam maksimal 10 kata",
  "bidang_dan_bentuk": "Fokus sektor & bentuk bantuan (misal: Hibah Material Bangunan, Air Bersih & Sanitasi, Pendidikan Yatim, Perangkat IT, atau Regulasi Pajak/OJK)",
  "wilayah_dan_skala": "Wilayah sasaran (misal: Depok, Jabodetabek, Jawa Barat, Nasional) dan nominal/skala jika tertulis di berita",
  "kebiasaan_terdeteksi": "Pola kebiasaan atau kecenderungan institusi ini berdasarkan fakta di berita",
  "langkah_strategis_domyadhu": "Saran tindakan konkret 2 kalimat agar Domyadhu mendapatkan posisi paling menguntungkan (win-win) dari informasi ini.",
  "target_pintu_masuk": "Divisi/jabatan tujuan surat atau tindakan administratif yang tepat (misal: Corporate Secretary / Divisi TJSL / Yayasan Filantropi Perusahaan)"
}
"""

def waktu_wib():
    return datetime.now(timezone(timedelta(hours=7)))

def bersihkan_url(url):
    try:
        p = urlparse(url.strip())
        return urlunparse((p.scheme or "https", p.netloc, p.path, "", "", ""))
    except Exception:
        return url.strip()

def cek_legalitas_sumber(url):
    try:
        host = urlparse(url).netloc.lower()
        for domain, label_resmi in DOMAIN_LEGAL_RESMI.items():
            if host == domain or host.endswith("." + domain):
                return True, label_resmi
    except Exception:
        pass
    return False, ""

def berita_masih_segar(entri):
    published = entri.get("published") or entri.get("updated")
    if not published:
        return True
    try:
        dt_tuple = email.utils.parsedate_tz(published)
        if dt_tuple:
            ts = email.utils.mktime_tz(dt_tuple)
            tgl_berita = datetime.fromtimestamp(ts, tz=timezone.utc)
            umur = (datetime.now(timezone.utc) - tgl_berita).days
            return umur <= MAX_UMUR_BERITA_HARI
    except Exception:
        pass
    return True

def muat_riwayat():
    if os.path.exists(FILE_RIWAYAT_CSR):
        with open(FILE_RIWAYAT_CSR, "r", encoding="utf-8") as f:
            return set(f.read().splitlines())
    return set()

def simpan_riwayat(tautan):
    with open(FILE_RIWAYAT_CSR, "a", encoding="utf-8") as f:
        f.write(tautan + "\n")

def perbarui_profil_kebiasaan(data, tautan, label_sumber):
    profil = {}
    if os.path.exists(FILE_PROFIL_CSR):
        try:
            with open(FILE_PROFIL_CSR, "r", encoding="utf-8") as f:
                profil = json.load(f)
        except Exception:
            profil = {}

    nama = data.get("entitas", "Umum").strip()
    tgl_skrg = waktu_wib().strftime("%Y-%m-%d")
    bulan_skrg = waktu_wib().strftime("%B %Y")

    if nama not in profil:
        profil[nama] = {
            "total_rekam_jejak": 0,
            "pola_kebiasaan": [],
            "wilayah_sasaran": [],
            "riwayat_aksi": []
        }

    profil[nama]["total_rekam_jejak"] += 1
    kebiasaan = data.get("kebiasaan_terdeteksi", "")
    if kebiasaan and kebiasaan not in profil[nama]["pola_kebiasaan"]:
        profil[nama]["pola_kebiasaan"].append(kebiasaan)

    wilayah = data.get("wilayah_dan_skala", "")
    if wilayah and wilayah not in profil[nama]["wilayah_sasaran"]:
        profil[nama]["wilayah_sasaran"].append(wilayah)

    profil[nama]["riwayat_aksi"].append({
        "tanggal": tgl_skrg,
        "periode": bulan_skrg,
        "kategori": data.get("kategori", ""),
        "ringkasan": data.get("judul_ringkas", ""),
        "sumber_resmi": label_sumber,
        "tautan": tautan
    })
    profil[nama]["riwayat_aksi"] = profil[nama]["riwayat_aksi"][-15:]

    with open(FILE_PROFIL_CSR, "w", encoding="utf-8") as f:
        json.dump(profil, f, indent=2, ensure_ascii=False)

    return profil[nama]["total_rekam_jejak"]

def ambil_dan_validasi_artikel(url):
    try:
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        if res.status_code != 200:
            return "", ""
        url_final = bersihkan_url(res.url)
        valid_final, label_final = cek_legalitas_sumber(url_final)
        if not valid_final:
            return "", ""
        soup = BeautifulSoup(res.text, "html.parser")
        paragraf = [p.get_text().strip() for p in soup.find_all("p") if len(p.get_text().strip()) > 40]
        return "\n".join(paragraf[:10]), url_final
    except Exception:
        return "", ""

def analisis_csr_ai(konten):
    err = None
    for m in DAFTAR_MODEL_GEMINI:
        try:
            r = client.models.generate_content(
                model=m,
                contents=konten,
                config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT_CSR, temperature=0.25)
            )
            return r.text
        except Exception as e:
            print(f"[INFO] Model {m} gagal ({e}), beralih...")
            err = e
            time.sleep(2)
    raise Exception(f"Semua model gagal: {err}")

def kirim_telegram(pesan):
    url = "".join(["https://", "api.telegram.org", f"/bot{TOKEN_TELEGRAM}/sendMessage"])
    res = requests.post(url, json={"chat_id": ID_CHAT, "text": pesan, "disable_web_page_preview": False})
    print("Status Telegram CSR:", res.status_code)
    return res.status_code == 200

def proses_radar_csr():
    riwayat = muat_riwayat()
    csr_ok = 0

    kata_kunci_saring = [
        "csr", "tjsl", "filantropi", "hibah", "wakaf", "yatim", "dhuafa",
        "sanitasi", "air bersih", "sumur bor", "renovasi", "ruang kelas",
        "beasiswa", "donasi", "zakat", "baznas", "laz", "bantuan sosial",
        "keberlanjutan", "sustainability", "esg", "pabrik baru", "ekspansi",
        "pojk", "permen bumn", "kemenag", "insentif pajak", "pajak sumbangan", "regulasi"
    ]

    for url in RSS_CSR_FEEDS:
        if csr_ok >= MAX_CSR_PER_SESI:
            break

        umpan = feedparser.parse(url, agent="Mozilla/5.0")
        print(f"Mengecek RSS CSR & Regulasi {url}: ditemukan {len(umpan.entries)} berita")
        for entri in umpan.entries[:30]:
            if csr_ok >= MAX_CSR_PER_SESI:
                break

            tautan_asli = entri.link.strip()
            tautan = bersihkan_url(tautan_asli)
            if tautan in riwayat or tautan_asli in riwayat:
                continue

            valid_awal, label_sumber = cek_legalitas_sumber(tautan)
            if not valid_awal:
                simpan_riwayat(tautan)
                riwayat.add(tautan)
                continue

            if not berita_masih_segar(entri):
                simpan_riwayat(tautan)
                riwayat.add(tautan)
                continue

            teks_awal = f"{entri.title} {entri.get('summary', '')}".lower()
            if not any(k in teks_awal for k in kata_kunci_saring):
                simpan_riwayat(tautan)
                riwayat.add(tautan)
                continue

            isi, url_valid = ambil_dan_validasi_artikel(tautan)
            if not isi or not url_valid:
                continue

            konten = f"Sumber Resmi: {label_sumber}\nJudul: {entri.title}\nRingkasan: {entri.get('summary', '')}\nIsi Berita:\n{isi}"

            try:
                hasil = analisis_csr_ai(konten).strip().replace("```json", "").replace("```", "").strip()
                if "LEWATI" in hasil:
                    print("Dilewati AI:", entri.title)
                    simpan_riwayat(url_valid)
                    riwayat.add(url_valid)
                    time.sleep(3)
                    continue

                data = json.loads(hasil)
                jumlah_jejak = perbarui_profil_kebiasaan(data, url_valid, label_sumber)

                label_kat = data.get("kategori", "INFO CSR").replace("_", " ")
                pesan = (
                    f"INTELIJEN CSR & REGULASI DOMYADHU\n"
                    f"[{label_kat}]\n\n"
                    f"Institusi / Emiten: {data['entitas']} (Catatan ke-{jumlah_jejak})\n"
                    f"Topik Utama: {data['judul_ringkas']}\n\n"
                    f"Bentuk & Bidang:\n{data['bidang_dan_bentuk']}\n\n"
                    f"Wilayah & Skala:\n{data['wilayah_dan_skala']}\n\n"
                    f"Pola Kebiasaan Terdeteksi:\n{data['kebiasaan_terdeteksi']}\n\n"
                    f"Langkah Strategis Domyadhu (Win-Win):\n{data['langkah_strategis_domyadhu']}\n\n"
                    f"Pintu Masuk / Target Surat:\n{data['target_pintu_masuk']}\n\n"
                    f"Sumber Terverifikasi ({label_sumber}):\n{url_valid}"
                )

                if kirim_telegram(pesan):
                    csr_ok += 1
                    simpan_riwayat(url_valid)
                    riwayat.add(url_valid)

                time.sleep(4)
            except Exception as e:
                print("Gagal memproses CSR:", e)
                time.sleep(4)

    print(f"Selesai Radar CSR: {csr_ok} intelijen terverifikasi dikirim & database kebiasaan diperbarui.")

if __name__ == "__main__":
    proses_radar_csr()
