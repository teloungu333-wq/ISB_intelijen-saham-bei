import os
import json
import feedparser
import requests
import google.generativeai as genai

genai.configure(api_key=os.environ["GEMINI_API_KEY"])
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
FILE_RIWAYAT = "riwayat.txt"

RSS_FEEDS = [
    "https://cnbcindonesia.com" + "/market/rss",
    "https://kontan.co.id" + "/news/investasi",
    "https://antaranews.com" + "/rss/ekonomi.xml"
]

SYSTEM_PROMPT = """
Kamu adalah analis pasar modal independen dan penerjemah aksi korporasi/kebijakan untuk Bursa Efek Indonesia (BEI) dengan gaya lugas, tajam, kritis, dan melindungi investor ritel.
Baca judul dan ringkasan berita berikut. Jika berita tidak berdampak signifikan pada ekonomi makro, kebijakan pemerintah, atau saham di BEI, balas HANYA dengan kata: SKIP.

Jika berdampak penting, bongkar maksud aslinya dan balas HANYA dalam format JSON valid berikut (tanpa teks lain di luar JSON):
{
  "judul": "Judul singkat & padat",
  "dampak": "TINGGI",
  "terjemahan_jujur": "Arti sebenarnya di balik berita/kebijakan/aksi perusahaan ini bagi dompet investor ritel (2-3 kalimat lugas)",
  "positif_saham": ["KODE1", "KODE2"],
  "negatif_saham": ["KODE3", "KODE4"],
  "alasan": "Penjelasan mekanisme dampaknya ke laba/rugi emiten"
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

def kirim_telegram(pesan):
    base_tg = "https://telegram.org" + "/bot"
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
        model_name="gemini-2.5-flash",
        system_instruction=SYSTEM_PROMPT
    )
    
    for url in RSS_FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:3]:
            link = entry.link.strip()
            if link in riwayat:
                continue
                
            konten = f"Judul: {entry.title}\nRingkasan: {entry.get('summary', '')}"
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
                    f"🚨 *INTELIJEN PASAR BEI*\n\n"
                    f"📰 *{data['judul']}*\n\n"
                    f"🕵️‍♂️ *Terjemahan Jujur:*\n{data['terjemahan_jujur']}\n\n"
                    f"📈 *Berpotensi Positif:* {pos}\n"
                    f"📉 *Berpotensi Negatif/Waspada:* {neg}\n\n"
                    f"💡 *Mekanisme:* {data['alasan']}\n"
                    f"🔗 [Baca Sumber Berita]({link})"
                )
                kirim_telegram(pesan)
            except Exception as e:
                print(f"Melewati berita karena error: {e}")

if __name__ == "__main__":
    proses_berita()
