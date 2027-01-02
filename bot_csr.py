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
    "".join(["https://", "antaranews.com", "/rss/humaniora.xml"]),
    "".join(["https://", "antaranews.com", "/rss/ekonomi.xml"]),
    "".join(["https://", "antaranews.com", "/rss/ekonomi-bisnis.xml"]),
    "".join(["https://", "antaranews.com", "/rss/politik.xml"]),
    "".join(["https://", "nasional.kontan.co.id", "/rss"]),
    "".join(["https://", "industri.kontan.co.id", "/rss"]),
    "".join(["https://", "keuangan.kontan.co.id", "/rss"]),
    "".join(["https://", "cnbcindonesia.com", "/news/rss"]),
    "".join(["https://", "cnbcindonesia.com", "/syariah/rss"])
]

SYSTEM_PROMPT_CSR = """
PERAN & TUJUAN:
Kamu adalah konsultan strategi filantropi, regulasi CSR/TJSL, dan kemitraan pemerintah yang bertugas mendukung tim penghimpunan (fundraising) LAZNAS Dompet Yatim dan Dhuafa (Domyadhu - SK Kemenag RI No. 1211 Tahun 2024).

TUGAS UTAMA (DETEKSI 3 KATEGORI PENTING):
1. ATURAN_PEMERINTAH: Perubahan regulasi atau kebijakan resmi dari OJK, Kementerian BUMN, Kemenag, BPJPH, Ditjen Pajak/Kemenkeu, Bappeda, atau Pemda terkait TJSL, CSR, insentif pajak sumbangan (PP 93/2010), pelaporan keberlanjutan (ESG / POJK 51), atau tata kelola LAZNAS.
2. KEBIJAKAN_PERUSAHAAN: Pengumuman fokus program CSR/TJSL tahunan perusahaan, pembukaan hibah/grant, ekspansi pabrik/cabang baru (yang mewajibkan alokasi CSR wilayah sekitar), atau penetapan anggaran keberlanjutan emiten terbuka (Tbk) dan BUMN.
3. KEBIASAAN_PERUSAHAAN: Aksi nyata penyaluran bantuan perusahaan (hibah material bangunan/keramik/semen, pembangunan sumur bor/sanitasi, renovasi ruang kelas/masjid, beasiswa yatim-dhuafa, atau donasi perangkat IT) yang menunjukkan pola kebiasaan rutin dan wilayah prioritas perusahaan tersebut.

SARING KEBISINGAN & JAGA AKURASI:
- Jangan pernah mengarang nomor peraturan, nominal anggaran, atau nama pejabat jika tidak tertulis jelas dalam teks berita.
- Jika berita tidak masuk ke dalam 3 kategori di atas, balas tepat satu kata: LEWATI

Jika berita lolos, balas HANYA dalam format JSON valid berikut (tanpa teks tambahan):
{
  "kategori": "ATURAN_PEMERINTAH | KEBIJAKAN_PERUSAHAAN | KEBIASAAN_PERUSAHAAN",
  "entitas": "Nama lengkap perusahaan, kementerian, atau lembaga (sertakan kode saham jika Tbk)",
  "judul_ringkas": "Inti informasi dalam maksimal 10 kata",
  "bidang_dan_bentuk": "Fokus sektor & bentuk bantuan (misal: Hibah Material Bangunan, Air Bersih & Sanitasi, Pendidikan Yatim, Sertifikasi Halal UMKM, atau Regulasi Pajak/OJK)",
  "wilayah_dan_skala": "Wilayah sasaran (misal: Depok, Jabodetabek, Jawa Barat, Nasional) dan nominal/skala jika tertulis di berita",
  "kebiasaan_terdeteksi": "Pola kebiasaan atau kecenderungan institusi ini berdasarkan fakta di berita",
  "siapa_yang_cocok": "Kriteria penerima manfaat, cabang program Domyadhu, atau profil mitra yang paling layak dan diprioritaskan untuk program ini.",
  "siapa_tidak_cocok": "Kriteria pihak/program yang tidak memenuhi syarat, tidak pantas mengambil kuota, atau berisiko ditolak dalam program ini.",
  "cara_detail_kerjasama": "Langkah taktis berurutan (1, 2, 3) yang harus dilakukan Domyadhu agar sesuai aturan pemerintah (Permen BUMN/POJK 51/PP 93/2010) dan kebijakan perusahaan tersebut.",
  "keuntungan_domyadhu": "Keuntungan finansial, program, atau operasional yang didapat LAZNAS Domyadhu jika kerja sama tercapai.",
  "keuntungan_mitra": "Keuntungan kepatuhan regulasi, insentif pajak, laporan ESG, atau efisiensi lapangan yang didapat perusahaan/lembaga mitra.",
  "peluang_sukses_persen": "Angka estimasi peluang berhasil (misal: 75%) beserta 1 kalimat alasan singkat faktor penentu utamanya.",
  "target_pintu_masuk": "Divisi/jabatan tujuan surat atau pendaftaran resmi yang harus segera dituju"
}
"""

def waktu_wib():
    return datetime.now(timezone(timedelta(hours=7)))

def format_tanggal_indo(dt_obj):
    nama_hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][dt_obj.weekday()]
    nama_bulan = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"][dt_obj.month]
    return f"{nama_hari}, {dt_obj.day:02d} {nama_bulan} {dt_obj.year} pukul {dt_obj.strftime('%H:%M')} WIB"

def cek_waktu_terbit(entri):
    published = entri.get("published") or entri.get("updated")
    if not published:
        return True, format_tanggal_indo(waktu_wib())
    try:
        dt_tuple = email.utils.parsedate_tz(published)
        if dt_tuple:
            ts = email.utils.mktime_tz(dt_tuple)
            tgl_utc = datetime.fromtimestamp(ts, tz=timezone.utc)
            umur = (datetime.now(timezone.utc) - tgl_utc).days
            tgl_wib = tgl_utc.astimezone(timezone(timedelta(hours=7)))
            return (umur <= MAX_UMUR_BERITA_HARI), format_tanggal_indo(tgl_wib)
    except Exception:
        pass
    return True, str(published)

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

def muat_riwayat():
    if os.path.exists(FILE_RIWAYAT_CSR):
        with open(FILE_RIWAYAT_CSR, "r", encoding="utf-8") as f:
            return set(f.read().splitlines())
    return set()

def simpan_riwayat(tautan):
    with open(FILE_RIWAYAT_CSR, "a", encoding="utf-8") as f:
        f.write(tautan + "\n")

def perbarui_profil_kebiasaan(data, tautan, label_sumber, tgl_terbit_resmi):
    profil = {}
    if os.path.exists(FILE_PROFIL_CSR):
        try:
            with open(FILE_PROFIL_CSR, "r", encoding="utf-8") as f:
                profil = json.load(f)
        except Exception:
            profil = {}

    nama = data.get("entitas", "Umum").strip()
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
        "tanggal_terbit_resmi": tgl_terbit_resmi,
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
        valid_final, _ = cek_legalitas_sumber(url_final)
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
        "pojk", "permen bumn", "kemenag", "bpjph", "halal", "insentif pajak",
        "pajak sumbangan", "regulasi"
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

            masih_segar, tgl_terbit_resmi = cek_waktu_terbit(entri)
            if not masih_segar:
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

            konten = (
                f"Sumber Resmi: {label_sumber}\n"
                f"Tanggal Rilis Resmi: {tgl_terbit_resmi}\n"
                f"Judul: {entri.title}\n"
                f"Ringkasan: {entri.get('summary', '')}\n"
                f"Isi Berita:\n{isi}"
            )

            try:
                hasil = analisis_csr_ai(konten).strip().replace("```json", "").replace("```", "").strip()
                if "LEWATI" in hasil:
                    print("Dilewati AI:", entri.title)
                    simpan_riwayat(url_valid)
                    riwayat.add(url_valid)
                    time.sleep(3)
                    continue

                data = json.loads(hasil)
                jumlah_jejak = perbarui_profil_kebiasaan(data, url_valid, label_sumber, tgl_terbit_resmi)

                label_kat = data.get("kategori", "INFO CSR").replace("_", " ")
                pesan = (
                    f"INTELIJEN CSR & REGULASI DOMYADHU\n"
                    f"[{label_kat}]\n\n"
                    f"Institusi / Emiten: {data['entitas']} (Catatan ke-{jumlah_jejak})\n"
                    f"Topik Utama: {data['judul_ringkas']}\n"
                    f"Rilis Resmi Berita: {tgl_terbit_resmi}\n\n"
                    f"Bentuk & Bidang:\n{data['bidang_dan_bentuk']}\n\n"
                    f"Wilayah & Skala:\n{data['wilayah_dan_skala']}\n\n"
                    f"Pola Kebiasaan Terdeteksi:\n{data['kebiasaan_terdeteksi']}\n\n"
                    f"Cocok / Layak Untuk:\n{data['siapa_yang_cocok']}\n\n"
                    f"Tidak Cocok / Tidak Pantas Untuk:\n{data['siapa_tidak_cocok']}\n\n"
                    f"Cara Detail Mendapatkan Kerja Sama:\n{data['cara_detail_kerjasama']}\n\n"
                    f"Keuntungan untuk Domyadhu:\n{data['keuntungan_domyadhu']}\n\n"
                    f"Keuntungan untuk Perusahaan / Mitra:\n{data['keuntungan_mitra']}\n\n"
                    f"Estimasi Peluang Sukses: {data['peluang_sukses_persen']}\n\n"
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
