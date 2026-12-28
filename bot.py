import os
import json
import feedparser
import requests
from bs4 import BeautifulSoup
import google.generativeai as genai

genai.configure(api_key=os.environ["GEMINI_API_KEY"])
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
FILE_RIWAYAT = "riwayat.txt"

RSS_FEEDS = [
    "https://" + "cnbcindonesia.com" + "/market/rss",
    "https://" + "rss.kontan.co.id" + "/news/investasi",
    "https://" + "rss.kontan.co.id" + "/news/keuangan",
    "https://" + "antaranews.com" + "/rss/ekonomi.xml"
]

SYSTEM_PROMPT = """
PERAN & GAYA BERPIKIR:
Kamu adalah analis pasar modal independen dan penerjemah kebijakan/aksi korporasi untuk Bursa Efek Indonesia (BEI) dengan pola pikir tajam, skeptis, blak-blakan, dan berpihak pada perlindungan investor ritel (mirip gaya analisis fundamental praktis Bennix).

PRINSIP ANALISIS WAJIB:
1. JANGAN PERCAYA JUDUL MANIS / BAHASA HUMAS: Bongkar bahasa diplomatis korporasi atau pemerintah menjadi fakta telanjang.
2. IKUTI ALIRAN UANG (FOLLOW THE MONEY): Selalu tanya "Siapa yang sebenarnya dapat uang tunai dan siapa yang menanggung beban/risikonya?"
3. DETEKSI JEBAKAN RITEL: Waspadai potensi dilusi saham (Right Issue/Private Placement tanpa ekspansi jelas), utang valas saat Rupiah melemah, laba semu (hanya dari selisih kurs/revaluasi aset), atau kebijakan pajak/cukai/DMO yang memotong margin emiten.
4. WAJIB LOLOSKAN (JANGAN DI-SKIP): Setiap berita tentang laporan keuangan rugi/laba anjlok, rencana akuisisi/merger, tender offer, suspensi saham, PKPU/gagal bayar utang, dan pergantian pemegang saham pengendali.
5. SARING KEBISINGAN: Jika berita hanya seremonial, rekomendasi teknikal harian broker, atau pergerakan IHSG harian biasa, balas HANYA dengan kata: SKIP.

Jika berita memiliki dampak nyata ke ekonomi atau saham BEI, balas HANYA dalam format JSON valid berikut (tanpa teks tambahan di luar JSON):
{
  "judul": "Judul tajam & langsung ke inti masalah",
  "terjemahan_jujur": "Penjelasan blak-blakan 2-3 kalimat tentang maksud asli di balik berita/kebijakan/aksi korporasi ini",
  "siapa_diuntungkan": "Pihak/sektor yang benar-benar menerima arus kas atau insentif",
  "jebakan_ritel": "Risiko tersembunyi atau hal yang harus diwaspadai pemegang saham publik",
  "positif_saham": ["KODE1", "KODE2"],
  "negatif_saham": ["KODE3", "KODE4"],
  "mekanisme_keuangan": "Penjelasan singkat bagaimana kejadian ini mengubah pendapatan, biaya, utang, atau valuasi emiten"
}
"""

def muat_riwayat():
    if os.path.exists(FILE_RIWAYAT):
        with open(FILE_RIWAYAT, "r", encoding="utf-8") as f:
            return set(f.read().splitlines())
    return set()

def simpan_riwayat(link):
    with open(FILE_RIWAYAT, "a", encoding="utf-8") as f:
        f.write(link + "\n")

def ambil_isi_artikel(url):
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        res = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(res.text, "html.parser")
        paragraf = [p.get_text().strip() for p in soup.find_all("p") if len(p.get_text().strip()) > 40]
        return "\n".join(paragraf[:8])
    except Exception:
        return ""

def kirim_telegram(pesan):
    base_tg = "https://" + "api.telegram.org" + "/bot"
    url = f"{base_tg}{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": pesan,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True
    }
    requests.post(url, json=payload)

def proses_berita():
    riwayat = muat_riwayat()
    model = genai.GenerativeModel(
        model_name="gemini-3.5-flash-lite",
        system_instruction=SYSTEM_PROMPT
    )
    
    for url in RSS_FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:6]:
            link = entry.link.strip()
            if link in riwayat:
                continue
            
            isi_lengkap = ambil_isi_artikel(link)
            konten = f"Judul: {entry.title}\nRingkasan: {entry.get('summary', '')}\nIsi Berita:\n{isi_lengkap}"
            
            try:
                response = model.generate_content(konten)
                hasil = response.text.strip().replace("```json", "").replace("```", "").strip()
                
                simpan_riwayat(link)
                
                if "SKIP" in hasil:
                    continue
                
                data = json.loads(hasil)
                pos = ", ".join(data.get("positif_saham", [])) or "-"
                neg = ", ".join(data.get("negatif_saham", [])) or "-"
                
                pesan = (
                    f"🧠 *BEDAH INTELIJEN PASAR BEI*\n\n"
                    f"📰 *{data['judul']}*\n\n"
                    f"🕵️‍♂️ *Terjemahan Jujur:*\n{data['terjemahan_jujur']}\n\n"
                    f"💰 *Siapa yang Untung:*\n{data['siapa_diuntungkan']}\n\n"
                    f"⚠️ *Jebakan / Waspada Ritel:*\n{data['jebakan_ritel']}\n\n"
                    f"📈 *Berpotensi Positif:* {pos}\n"
                    f"📉 *Berpotensi Negatif:* {neg}\n\n"
                    f"⚙️ *Mekanisme Keuangan:* {data['mekanisme_keuangan']}\n"
                    f"🔗 [Baca Berita Asli]({link})"
                )
                kirim_telegram(pesan)
            except Exception as e:
                print(f"Melewati berita karena error: {e}")

if __name__ == "__main__":
    proses_berita()
