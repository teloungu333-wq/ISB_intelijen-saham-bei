import os
import json
import time
import requests
import feedparser
from google import genai
from google.genai import types

# Membaca GitHub Secrets sesuai nama asli di repositori Anda
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
TELEGRAM_BOT_TOKEN = (os.environ.get("TELEGRAM_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
TELEGRAM_CHAT_ID = (os.environ.get("ID_CHAT_TELEGRAM") or os.environ.get("TELEGRAM_CHAT_ID") or "").strip()

FILE_RIWAYAT = "riwayat_bisnis.txt"

# Daftar model Gemini berurutan (Prioritas Utama -> Cadangan)
DAFTAR_MODEL_GEMINI = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite"
]

# URL dirakit terpisah agar tidak terpotong saat disalin dari HP
RSS_FEEDS = [
    {
        "sumber": "ANTARA Ekonomi",
        "url": "https://" + "antaranews.com" + "/rss/ekonomi.xml"
    },
    {
        "sumber": "ANTARA Bisnis",
        "url": "https://" + "antaranews.com" + "/rss/ekonomi-bisnis.xml"
    },
    {
        "sumber": "ANTARA Hukum & Regulasi",
        "url": "https://" + "antaranews.com" + "/rss/hukum.xml"
    },
    {
        "sumber": "CNBC Indonesia News",
        "url": "https://" + "cnbcindonesia.com" + "/news/rss"
    },
    {
        "sumber": "Google News Peluang Usaha",
        "url": "https://" + "news." + "google.com" + "/rss/search?q=peluang+bisnis+OR+jasa+OR+UMKM+kebijakan+pemerintah&hl=id&gl=ID&ceid=ID:id"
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

def kumpulkan_berita_bisnis(riwayat_lama, maksimal_per_sumber=6):
    daftar_artikel = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/rss+xml, application/xml, text/xml, */*"
    }
    
    for feed_info in RSS_FEEDS:
        try:
            resp = requests.get(feed_info["url"], headers=headers, timeout=20)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
            jumlah_masuk = 0
            
            for entry in feed.entries[:maksimal_per_sumber]:
                judul = entry.get("title", "").strip()
                ringkasan = entry.get("summary", entry.get("description", "")).strip()
                link = entry.get("link", "").strip()
                
                if judul and link and link not in riwayat_lama:
                    daftar_artikel.append({
                        "sumber": feed_info["sumber"],
                        "judul": judul,
                        "ringkasan": ringkasan[:450],
                        "link": link
                    })
                    jumlah_masuk += 1
                    
            print(f"[OK] {feed_info['sumber']}: {jumlah_masuk} artikel baru diambil.")
        except Exception as e:
            print(f"[GAGAL] {feed_info['sumber']}: {e}")
            
    return daftar_artikel

def saring_peluang_bisnis_jasa(daftar_artikel):
    if not daftar_artikel:
        return []

    client = genai.Client(api_key=GEMINI_API_KEY)
    
    prompt = f"""
    Anda adalah konsultan strategi bisnis, Chief Marketing Officer (CMO), CFO, Risk Manager, dan Konsultan Hukum Bisnis di Indonesia.
    Tugas Anda: Analisis berita ekonomi, industri, dan kebijakan pemerintah berikut, lalu saring HANYA peluang di sektor BISNIS RIIL dan JASA (B2B maupun B2C, bukan saham/kripto) yang:
    1. Memiliki prospek pertumbuhan kuat sekarang hingga 2-5 tahun ke depan (Skor Kelayakan 80 hingga 100).
    2. BISA DIEKSEKUSI DENGAN MODAL AWAL SEKITAR RP 10.000.000 (atau kurang).
    3. Fokus utama pada model BISNIS JASA (jasa teknis, perawatan, konsultasi/pengurusan izin, agensi/perantara, layanan digital/AI untuk UMKM, jasa operasional B2B) atau bisnis perdagangan ramping berbasis Pre-Order/kontrak suplai tanpa menumpuk stok mahal.
    4. Memperhitungkan update pasar terkini, kebijakan pemerintah (insentif, pajak, wajib sertifikasi), serta kepatuhan hukum di Indonesia.

    Data Berita:
    {json.dumps(daftar_artikel, ensure_ascii=False)}

    Kembalikan output HANYA dalam format JSON array valid tanpa markdown. Setiap objek wajib memiliki key berikut:
    - "nama_peluang": (Nama konsep bisnis atau jasa yang jelas dan spesifik)
    - "kategori": ("Bisnis Jasa B2B", "Bisnis Jasa B2C", atau "Bisnis Perdagangan Ramping")
    - "skor_kelayakan": (Integer 1-100. Hanya masukkan yang >= 80)
    - "alasan_prospek_5_tahun": (Mengapa permintaan bisnis/jasa ini bertahan dan tumbuh 2-5 tahun ke depan)
    - "langkah_eksekusi": (Array berisi 5 string urutan langkah konkret dari nol sampai operasional berjalan dan menerima pembayaran)
    - "strategi_pasar": (Object JSON berisi:
        "keunggulan_unik": "Cara menang melawan penyedia jasa/kompetitor lama",
        "strategi_harga": "Model penetapan tarif/paket layanan agar cepat closing",
        "kunci_retensi": "Cara mengubah pembeli sekali jalan menjadi klien kontrak rutin/langganan"
      )
    - "pemasaran_tajam": (Object JSON berisi:
        "target_pembeli_spesifik": "Profil klien/pembeli paling membutuhkan jasa/produk ini sekarang",
        "skrip_penawaran": "Contoh kalimat hook / pesan WhatsApp singkat yang tajam untuk menawarkan layanan/produk ini",
        "kanal_akuisisi_utama": "1-2 jalur pemasaran paling akurat dan hemat biaya untuk closing cepat",
        "rencana_30_hari": "Target pemasaran minggu 1-2 (validasi & portofolio) dan minggu 3-4 (konversi & kontrak)"
      )
    - "manajemen_keuangan": (Object JSON berisi:
        "portofolio_modal_10jt": "Rincian pembagian Rp10 juta ke pos Peralatan Kerja/Setup, Marketing, Operasional, dan Dana Darurat Usaha",
        "target_margin_dan_bep": "Estimasi margin bersih (%) dan target waktu balik modal (BEP)",
        "aturan_alokasi_laba": "Persentase pembagian laba bersih bulanan (Reinvestasi Kapasitas vs Cadangan Kas vs Gaji/Dividen Owner)"
      )
    - "kebijakan_dan_hukum": (Object JSON berisi:
        "pemicu_kebijakan_dan_pasar": "Update kebijakan pemerintah, insentif, atau pergeseran regulasi yang memicu peluang ini",
        "legalitas_dan_izin_wajib": "Daftar izin resmi & dokumen hukum wajib (NIB OSS RBA KBLI Jasa/Perdagangan, Surat Perjanjian Kerja/MoU, sertifikasi kompetensi/halal)",
        "risiko_hukum_dan_sanksi": "Dampak hukum atau sanksi jika mengabaikan regulasi/kontrak",
        "strategi_adaptasi_berkala": "Cara memantau update pasar & regulasi agar layanan/bisnis selalu relevan"
      )
    - "analisis_risiko_dan_kegagalan": (Object JSON berisi:
        "kesalahan_fatal": "Kesalahan strategi yang paling sering terjadi jika salah jalan pada bisnis/jasa ini",
        "dampak_negatif_dan_akibat": "Akibat buruk secara finansial, operasional, atau reputasi jika kesalahan tersebut dilakukan",
        "sinyal_peringatan_dini": "Tanda-tanda awal bahwa strategi sedang gagal sebelum modal Rp10 juta habis",
        "langkah_koreksi_cepat": "Solusi darurat untuk menyelamatkan modal dan memutar arah bisnis"
      )
    - "link": (URL sumber berita asli)

    Jika tidak ada berita yang memenuhi syarat modal <= 10 juta DAN skor >= 80, kembalikan array kosong: []
    """

    for nama_model in DAFTAR_MODEL_GEMINI:
        try:
            print(f"Mencoba analisis menggunakan model: {nama_model}...")
            response = client.models.generate_content(
                model=nama_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.3
                )
            )
            hasil = json.loads(response.text)
            print(f"[SUKSES] Analisis selesai menggunakan {nama_model}.")
            return [item for item in hasil if item.get("skor_kelayakan", 0) >= 80]
        except Exception as e:
            print(f"[FALLBACK] Model {nama_model} gagal ({e}), beralih ke model cadangan...")
            
    return []

def kirim_telegram_aman(pesan):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Error: TELEGRAM_TOKEN atau ID_CHAT_TELEGRAM masih kosong.")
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
                print("Pesan berhasil terkirim ke Telegram!")
            time.sleep(1)
        except Exception as e:
            print(f"Gagal mengirim ke Telegram: {e}")
            berhasil_semua = False
            
    return berhasil_semua

def main():
    print("Memindai berita untuk peluang Bisnis & Jasa modal <= Rp10 juta...")
    riwayat_lama = muat_riwayat()
    artikel = kumpulkan_berita_bisnis(riwayat_lama)
    print(f"Total {len(artikel)} artikel baru terkumpul. Menyusun blueprint lengkap...")
    
    if not artikel:
        print("Tidak ada artikel baru yang ditemukan.")
        return

    peluang_valid = saring_peluang_bisnis_jasa(artikel)
    
    if not peluang_valid:
        print("Dari artikel yang dianalisis, belum ada yang memenuhi syarat modal <= Rp10 juta dengan skor >= 80.")
        return

    link_terkirim = []
    for item in peluang_valid:
        langkah_str = "\n".join([f"   {idx+1}. {step}" for idx, step in enumerate(item.get("langkah_eksekusi", []))])
        pasar = item.get("strategi_pasar", {})
        marketing = item.get("pemasaran_tajam", {})
        keuangan = item.get("manajemen_keuangan", {})
        hukum = item.get("kebijakan_dan_hukum", {})
        risiko = item.get("analisis_risiko_dan_kegagalan", {})
        
        pesan = (
            f"🚀 <b>BLUEPRINT BISNIS & JASA (SKOR: {item['skor_kelayakan']}/100)</b>\n"
            f"📌 <b>Peluang:</b> {item['nama_peluang']} [{item['kategori']}]\n\n"
            
            f"📈 <b>Prospek 2–5 Tahun Ke Depan:</b>\n"
            f"{item['alasan_prospek_5_tahun']}\n\n"
            
            f"🛠️ <b>Metode Eksekusi (Dari Awal Sampai Akhir):</b>\n"
            f"{langkah_str}\n\n"
            
            f"🎯 <b>Strategi Dominasi Pasar:</b>\n"
            f"• <b>Nilai Unik:</b> {pasar.get('keunggulan_unik', '-')}\n"
            f"• <b>Strategi Harga/Tarif:</b> {pasar.get('strategi_harga', '-')}\n"
            f"• <b>Kunci Langganan/Repeat:</b> {pasar.get('kunci_retensi', '-')}\n\n"

            f"📣 <b>Strategi Pemasaran Tajam & Akurat:</b>\n"
            f"• <b>Target Klien/Pembeli:</b> {marketing.get('target_pembeli_spesifik', '-')}\n"
            f"• <b>Kanal Akuisisi:</b> {marketing.get('kanal_akuisisi_utama', '-')}\n"
            f"• <b>Skrip Penawaran:</b> <i>\"{marketing.get('skrip_penawaran', '-')}\"</i>\n"
            f"• <b>Aksi 30 Hari:</b> {marketing.get('rencana_30_hari', '-')}\n\n"
            
            f"💼 <b>Portofolio Manajemen Keuangan (Modal Rp10 Jt):</b>\n"
            f"• <b>Alokasi Modal:</b> {keuangan.get('portofolio_modal_10jt', '-')}\n"
            f"• <b>Margin & BEP:</b> {keuangan.get('target_margin_dan_bep', '-')}\n"
            f"• <b>Distribusi Laba:</b> {keuangan.get('aturan_alokasi_laba', '-')}\n\n"

            f"⚖️ <b>Update Kebijakan Pemerintah, Pasar & Hukum:</b>\n"
            f"• <b>Pemicu Regulasi/Pasar:</b> {hukum.get('pemicu_kebijakan_dan_pasar', '-')}\n"
            f"• <b>Izin & Legalitas Wajib:</b> {hukum.get('legalitas_dan_izin_wajib', '-')}\n"
            f"• <b>Risiko Hukum & Sanksi:</b> {hukum.get('risiko_hukum_dan_sanksi', '-')}\n"
            f"• <b>Adaptasi Berkala:</b> {hukum.get('strategi_adaptasi_berkala', '-')}\n\n"

            f"⚠️ <b>Dampak Negatif Jika Salah Jalan & Mitigasi:</b>\n"
            f"• <b>Kesalahan Fatal:</b> {risiko.get('kesalahan_fatal', '-')}\n"
            f"• <b>Akibat & Dampak Buruk:</b> {risiko.get('dampak_negatif_dan_akibat', '-')}\n"
            f"• <b>Sinyal Bahaya (Red Flag):</b> {risiko.get('sinyal_peringatan_dini', '-')}\n"
            f"• <b>Langkah Koreksi Cepat:</b> {risiko.get('langkah_koreksi_cepat', '-')}\n\n"
            
            f"🔗 <a href='{item['link']}'>Sumber Berita Pemicu</a>"
        )
        if kirim_telegram_aman(pesan):
            link_terkirim.append(item['link'])
            
    if link_terkirim:
        simpan_riwayat(link_terkirim)
        
    print(f"Selesai. {len(link_terkirim)} blueprint bisnis & jasa dikirim ke Telegram.")

if __name__ == "__main__":
    main()
