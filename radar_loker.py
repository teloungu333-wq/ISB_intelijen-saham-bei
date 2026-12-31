import os
import json
import time
from datetime import datetime
import requests
import feedparser
from google import genai
from google.genai import types

# Membaca GitHub Secrets asli repositori Anda
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
TELEGRAM_BOT_TOKEN = (os.environ.get("TELEGRAM_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
TELEGRAM_CHAT_ID = (os.environ.get("ID_CHAT_TELEGRAM") or os.environ.get("TELEGRAM_CHAT_ID") or "").strip()

FILE_RIWAYAT = "riwayat_loker.txt"

DAFTAR_MODEL_GEMINI = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite"
]

# 6 Sumber RSS Loker Resmi (Semua Jenjang: SD, SMP, SMA/SMK, D3/S1)
RSS_FEEDS_LOKER = [
    {
        "sumber": "Loker Lulusan SD, SMP & SMA/SMK Resmi",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=lowongan+kerja+lulusan+SD+OR+SMP+OR+SMA+OR+SMK+resmi+when:5d&hl=id&gl=ID&ceid=ID:id"
    },
    {
        "sumber": "Rekrutmen Resmi BUMN & Perusahaan Nasional",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=rekrutmen+resmi+BUMN+OR+perusahaan+nasional+lowongan+kerja+when:3d&hl=id&gl=ID&ceid=ID:id"
    },
    {
        "sumber": "Bursa Kerja, BLK & Kemnaker (Semua Jenjang)",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=lowongan+kerja+resmi+Kemnaker+OR+SIAPkerja+OR+Disnaker+OR+job+fair+when:3d&hl=id&gl=ID&ceid=ID:id"
    },
    {
        "sumber": "Info Loker Terverifikasi Media Nasional",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=lowongan+kerja+resmi+site:kompas.com+OR+site:detik.com+OR+site:cnbcindonesia.com+OR+site:antaranews.com+when:3d&hl=id&gl=ID&ceid=ID:id"
    },
    {
        "sumber": "Loker Luar Negeri Resmi (BP2MI / G-to-G)",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=lowongan+kerja+luar+negeri+resmi+BP2MI+OR+G+to+G+Jepang+OR+Korea+OR+Taiwan+when:5d&hl=id&gl=ID&ceid=ID:id"
    },
    {
        "sumber": "ANTARA Ekonomi & Ketenagakerjaan",
        "url": "https://" + "antaranews.com" + "/rss/ekonomi.xml"
    }
]

# 2 Sumber RSS Khusus Pembaruan Harian Upah Minimum Daerah (UMP/UMK) & Gaji PMI
RSS_FEEDS_UPAH = [
    {
        "sumber": "Update UMP & UMK Seluruh Daerah Indonesia",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=UMP+OR+UMK+upah+minimum+provinsi+kabupaten+kota+terbaru+when:7d&hl=id&gl=ID&ceid=ID:id"
    },
    {
        "sumber": "Update Standar Gaji Pekerja Migran (PMI) Luar Negeri",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=gaji+pekerja+migran+indonesia+Jepang+OR+Korea+OR+Taiwan+BP2MI+terbaru+when:14d&hl=id&gl=ID&ceid=ID:id"
    }
]

# 2 Sumber RSS Khusus Pemantauan Keamanan Wilayah, TPPO, Pungli & Modus Penipuan Loker
RSS_FEEDS_KEAMANAN = [
    {
        "sumber": "Peringatan Penipuan Loker & Pungli Kawasan Industri",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=penipuan+lowongan+kerja+OR+pungli+calo+tenaga+kerja+when:7d&hl=id&gl=ID&ceid=ID:id"
    },
    {
        "sumber": "Peringatan TPPO & Keamanan Pekerja Migran (BP2MI)",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=TPPO+pekerja+migran+OR+penculikan+penyekapan+pekerja+luar+negeri+when:14d&hl=id&gl=ID&ceid=ID:id"
    }
]

def muat_riwayat():
    if os.path.exists(FILE_RIWAYAT):
        with open(FILE_RIWAYAT, "r", encoding="utf-8") as f:
            return set(line.strip() for line in f if line.strip())
    return set()

def simpan_riwayat(daftar_link):
    with open(FILE_RIWAYAT, "a", encoding="utf-8") as f:
        for link in daftar_link:
            f.write(link + "\n")

def kumpulkan_data_rss(daftar_feed, riwayat_lama=None, maksimal_per_sumber=6):
    hasil = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/rss+xml, application/xml, text/xml, */*"
    }
    
    for feed_info in daftar_feed:
        try:
            resp = requests.get(feed_info["url"], headers=headers, timeout=20)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
            jumlah_masuk = 0
            
            for entry in feed.entries[:maksimal_per_sumber]:
                judul = entry.get("title", "").strip()
                ringkasan = entry.get("summary", entry.get("description", "")).strip()
                link = entry.get("link", "").strip()
                tanggal_terbit = entry.get("published", entry.get("updated", "Tidak tercantum")).strip()
                
                if riwayat_lama is not None and link in riwayat_lama:
                    continue
                    
                if judul and link:
                    hasil.append({
                        "sumber": feed_info["sumber"],
                        "tanggal_publikasi": tanggal_terbit,
                        "judul": judul,
                        "ringkasan": ringkasan[:500],
                        "link": link
                    })
                    jumlah_masuk += 1
                    
            print(f"[OK] {feed_info['sumber']}: {jumlah_masuk} data diambil.")
        except Exception as e:
            print(f"[GAGAL] {feed_info['sumber']}: {e}")
            
    return hasil

def saring_loker_legal(daftar_artikel, data_upah_terkini, data_keamanan_terkini):
    if not daftar_artikel:
        return []

    client = genai.Client(api_key=GEMINI_API_KEY)
    tanggal_hari_ini = datetime.now().strftime("%d %B %Y")
    
    prompt = f"""
    Anda adalah spesialis HRD senior, konsultan ketenagakerjaan & pengupahan Indonesia, analis geografi/keamanan wilayah, serta investigator anti-penipuan kerja (Anti-Job Scam & Anti-TPPO) untuk seluruh wilayah Indonesia dan penempatan luar negeri resmi (BP2MI / Kemnaker).
    
    TANGGAL PEMINDAIAN HARI INI: {tanggal_hari_ini}

    Tugas Anda: Periksa daftar berita/informasi lowongan berikut, lalu saring HANYA pengumuman lowongan pekerjaan atau program rekrutmen yang NYATA, LEGAL, MASIH BUKA (BELUM KEDALUWARSA), dan BERASAL DARI INSTITUSI/PERUSAHAAN RESMI (Skor Keaslian 85 hingga 100).

    REFERENSI UPDATE UPAH DAERAH & LUAR NEGERI HARI INI:
    {json.dumps(data_upah_terkini, ensure_ascii=False)}

    REFERENSI BERITA KEAMANAN, PUNGLI, TPPO & PENIPUAN TERKINI:
    {json.dumps(data_keamanan_terkini, ensure_ascii=False)}

    CAKUPAN PENDIDIKAN & WAKTU:
    - Terima semua jenjang pendidikan mulai dari lulusan SD, SMP, SMA/SMK, Paket A/B/C, hingga D3/S1.
    - TOLAK lowongan yang tanggal penutupannya sudah lewat sebelum {tanggal_hari_ini}.

    ATURAN KETAT ANTI-PENIPUAN (WAJIB TOLAK JIKA ADA):
    1. Tolak berita kriminal/laporan kasus penipuan loker atau kasus PMI ilegal (hanya loloskan pengumuman pembukaan lowongan/rekrutmen resmi).
    2. Untuk Loker Dalam Negeri (Seluruh Indonesia): Tolak jika ada pungutan biaya tes/seragam/akomodasi, skema paruh waktu online tidak jelas, MLM, atau email gratisan.
    3. Untuk Loker Luar Negeri: HANYA loloskan program resmi pemerintah (G-to-G Jepang, Korea EPS, Jerman, Taiwan, dll. melalui BP2MI / Kemnaker) atau P3MI resmi berizin Kemnaker. Tolak tawaran kerja luar negeri dengan visa turis/kunjungan atau lewat calo perorangan.

    Data Informasi Lowongan:
    {json.dumps(daftar_artikel, ensure_ascii=False)}

    Kembalikan output HANYA dalam format JSON array valid tanpa markdown. Setiap objek wajib memiliki key berikut:
    - "cakupan_wilayah": ("Dalam Negeri - Seluruh Indonesia" atau "Luar Negeri Resmi - BP2MI/G-to-G")
    - "jenjang_pendidikan": (Tuliskan dengan jelas, misal: "Terbuka mulai Lulusan SD/SMP", "Minimal SMA/SMK Sederajat", "Semua Jenjang Pendidikan", atau "D3/S1")
    - "perusahaan_atau_instansi": (Nama perusahaan resmi / BUMN / instansi pemerintah / negara tujuan resmi)
    - "posisi_dibuka": (Nama jabatan/posisi spesifik yang dibuka)
    - "lokasi_penempatan": (Kota/Kabupaten dan Provinsi di Indonesia, atau Negara tujuan luar negeri)
    - "periode_dan_penutupan_loker": (Sebutkan secara jelas tanggal pengumuman dibuka, tanggal penutupan/deadline pendaftaran resmi, serta catatan apakah sistemnya ditutup sewaktu-waktu jika kuota penuh)
    - "skor_legalitas": (Integer 1-100. Hanya masukkan yang >= 85)
    - "persyaratan_detail": (Rincian lengkap syarat usia, pendidikan, kondisi fisik/kesehatan, pengalaman, dan dokumen wajib seperti KTP, Ijazah, SKCK, Kartu Kuning AK1, atau Paspor)
    - "kisaran_pendapatan_dan_upah_daerah": (Estimasi gaji pokok + tunjangan/lembur untuk posisi ini, SERTA informasi standar UMP/UMK terbaru di daerah penempatan tersebut atau standar upah minimum negara tujuan berdasarkan data terkini)
    - "fasilitas_antar_jemput_dan_makan": (Jelaskan secara spesifik: apakah tersedia bus/kendaraan antar-jemput karyawan selama bekerja, apakah ada jatah makan/kantin, dan apakah tersedia mes/asrama atau harus sewa mandiri)
    - "detail_teknis_pekerjaan": (Penjelasan konkret tugas harian tenaga kerja, ritme shift/jam kerja, alat yang dipakai, dan beban kerja fisik/mentalnya)
    - "fakta_lapangan_dan_tempat_tinggal": (Penjelasan jujur kondisi geografis & lingkungan lokasi kerja/tempat tinggal: suhu panas terik, dingin ekstrem/musim salju, rawan banjir/rob, rawan kekeringan/sulit air bersih, kemacetan, serta biaya hidup harian di lokasi itu)
    - "keamanan_kriminalitas_pungli_penipuan": (Analisis jujur dan rinci mengenai risiko keamanan di wilayah/sektor ini: tingkat kerawanan pencurian/begal saat pulang shift malam, risiko penculikan/penyekapan/penahanan paspor jika ke luar negeri, potensi pungli calo/oknum setempat, serta modus penipuan loker yang sering terjadi di kota/negara tersebut beserta cara menghindarinya)
    - "gaya_hidup_dan_jaminan": (Gambaran ritme kehidupan pekerja serta jaminan hukum wajib seperti BPJS Ketenagakerjaan/Kesehatan, kontrak kerja resmi)
    - "siapa_yang_cocok": (Profil karakter, fisik, dan kesiapan mental orang yang sangat cocok di pekerjaan ini)
    - "siapa_yang_tidak_cocok": (Profil orang yang sebaiknya JANGAN melamar posisi ini karena berisiko tidak betah atau gagal adaptasi)
    - "jalur_lamaran_resmi": (Kanal pendaftaran resmi, misal: portal SIAPkerja Kemnaker, Disnaker/BLK setempat, website karir resmi perusahaan, atau situs resmi BP2MI)
    - "cek_keaslian_wajib": (Langkah verifikasi mandiri sebelum datang atau menyerahkan dokumen agar 100% aman dari calo/penipuan)
    - "link": (URL sumber berita asli)

    Jika tidak ada informasi lowongan resmi yang valid dan sedang buka (skor >= 85), kembalikan array kosong: []
    """

    for nama_model in DAFTAR_MODEL_GEMINI:
        try:
            print(f"Mencoba analisis mendalam loker, jadwal buka/tutup, upah & keamanan dengan: {nama_model}...")
            response = client.models.generate_content(
                model=nama_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.25
                )
            )
            hasil = json.loads(response.text)
            print(f"[SUKSES] Analisis selesai menggunakan {nama_model}.")
            return [item for item in hasil if item.get("skor_legalitas", 0) >= 85]
        except Exception as e:
            print(f"[FALLBACK] Model {nama_model} gagal ({e}), beralih ke cadangan...")
            
    return []

def kirim_telegram_aman(pesan):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Error: TELEGRAM_TOKEN atau ID_CHAT_TELEGRAM kosong.")
        return False

    url = "https://" + "api." + "telegram.org" + f"/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    potongan_pesan = [pesan[i:i+3800] for i in range(0, len(pesan), 3800)]
    berhasil_semua = True
    
    for teks in potongan_pesan:
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": teks,
            "parse_mode": "HTML",
            "disable_web_page_preview": True
        }
        try:
            r = requests.post(url, json=payload, timeout=15)
            if r.status_code != 200:
                print(f"Telegram API warning ({r.status_code}): {r.text}")
                berhasil_semua = False
            else:
                print("Info loker lengkap berhasil terkirim ke Telegram!")
            time.sleep(1)
        except Exception as e:
            print(f"Gagal mengirim ke Telegram: {e}")
            berhasil_semua = False
            
    return berhasil_semua

def main():
    print("Memindai lowongan kerja resmi, tanggal buka/tutup, upah & keamanan hari ini...")
    riwayat_lama = muat_riwayat()
    
    data_upah = kumpulkan_data_rss(RSS_FEEDS_UPAH, riwayat_lama=None, maksimal_per_sumber=5)
    data_keamanan = kumpulkan_data_rss(RSS_FEEDS_KEAMANAN, riwayat_lama=None, maksimal_per_sumber=5)
    artikel_loker = kumpulkan_data_rss(RSS_FEEDS_LOKER, riwayat_lama=riwayat_lama, maksimal_per_sumber=6)
    
    print(f"Total {len(artikel_loker)} info loker baru, {len(data_upah)} referensi upah, & {len(data_keamanan)} laporan keamanan terkumpul.")
    
    if not artikel_loker:
        print("Belum ada informasi loker baru saat ini.")
        return

    loker_valid = saring_loker_legal(artikel_loker, data_upah, data_keamanan)
    
    if not loker_valid:
        print("Belum ada lowongan resmi terverifikasi (skor >= 85) pada pemindaian ini.")
        return

    link_terkirim = []
    for item in loker_valid:
        ikon = "🌍" if "LUAR NEGERI" in item.get("cakupan_wilayah", "").upper() else "🇮🇩"
        pesan = (
            f"{ikon} <b>LOKER RESMI TERVERIFIKASI (SKOR: {item['skor_legalitas']}/100)</b>\n"
            f"📌 <b>Kategori:</b> {item['cakupan_wilayah']}\n"
            f"🎓 <b>Pendidikan:</b> {item.get('jenjang_pendidikan', 'Semua Jenjang')}\n"
            f"🏢 <b>Instansi/Perusahaan:</b> {item['perusahaan_atau_instansi']}\n"
            f"💼 <b>Posisi:</b> {item.get('posisi_dibuka', '-')}\n"
            f"📍 <b>Penempatan:</b> {item['lokasi_penempatan']}\n"
            f"📅 <b>Tanggal Buka & Penutupan Loker:</b> {item.get('periode_dan_penutupan_loker', 'Cek tautan resmi sumber')}\n\n"
            
            f"💰 <b>Kisaran Pendapatan & Update Upah Daerah:</b>\n"
            f"{item.get('kisaran_pendapatan_dan_upah_daerah', '-')}\n\n"

            f"🚌 <b>Fasilitas Antar-Jemput, Makan & Mes:</b>\n"
            f"{item.get('fasilitas_antar_jemput_dan_makan', '-')}\n\n"
            
            f"📋 <b>Persyaratan Detail & Dokumen Wajib:</b>\n"
            f"{item.get('persyaratan_detail', '-')}\n\n"
            
            f"⚙️ <b>Detail Teknis Pekerjaan Sehari-hari:</b>\n"
            f"{item.get('detail_teknis_pekerjaan', '-')}\n\n"
            
            f"🌦️ <b>Fakta Lapangan, Cuaca, Bencana & Tempat Tinggal:</b>\n"
            f"{item.get('fakta_lapangan_dan_tempat_tinggal', '-')}\n\n"

            f"🚨 <b>Peta Keamanan, Kriminalitas, Pungli & Modus Penipuan:</b>\n"
            f"{item.get('keamanan_kriminalitas_pungli_penipuan', '-')}\n\n"
            
            f"🏠 <b>Gaya Hidup & Jaminan Saat Bekerja:</b>\n"
            f"{item.get('gaya_hidup_dan_jaminan', '-')}\n\n"
            
            f"✅ <b>Siapa yang Cocok:</b>\n"
            f"{item.get('siapa_yang_cocok', '-')}\n\n"
            
            f"❌ <b>Siapa yang TIDAK Cocok:</b>\n"
            f"{item.get('siapa_yang_tidak_cocok', '-')}\n\n"
            
            f"📩 <b>Jalur Lamaran Resmi:</b>\n"
            f"{item['jalur_lamaran_resmi']}\n\n"
            
            f"🛡️ <b>Cek Keaslian Wajib (Anti-Calo & Anti-Penipuan):</b>\n"
            f"{item['cek_keaslian_wajib']}\n\n"
            
            f"🔗 <a href='{item['link']}'>Baca Pengumuman Sumber</a>"
        )
        if kirim_telegram_aman(pesan):
            link_terkirim.append(item['link'])
            
    if link_terkirim:
        simpan_riwayat(link_terkirim)
        
    print(f"Selesai. {len(link_terkirim)} lowongan resmi dikirim ke Telegram.")

if __name__ == "__main__":
    main()
