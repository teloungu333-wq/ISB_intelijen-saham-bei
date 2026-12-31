import os
import asyncio
import textwrap
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip, AudioFileClip, concatenate_videoclips
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

async def buat_audio(teks, file_audio="narasi.mp3"):
    komunikasi = edge_tts.Communicate(teks, "id-ID-ArdiNeural", rate="+5%")
    await komunikasi.save(file_audio)

def buat_gambar_disclaimer(file_disclaimer="disclaimer.png"):
    lebar, tinggi = 1080, 1920
    img = Image.new("RGB", (lebar, tinggi), color=(12, 19, 33))
    draw = ImageDraw.Draw(img)

    # Garis aksen peringatan (kuning emas) atas dan bawah
    draw.rectangle([(0, 0), (lebar, 28)], fill=(245, 180, 0))
    draw.rectangle([(0, tinggi - 28), (lebar, tinggi)], fill=(245, 180, 0))

    try:
        font_header = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40)
        font_judul = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 62)
        font_isi = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 46)
    except Exception:
        font_header = font_judul = font_isi = ImageFont.load_default()

    # Header Channel
    draw.text((80, 140), "RADAR BURSA ID", font=font_header, fill=(0, 230, 170))

    # Judul Disclaimer
    draw.text((80, 560), "DISCLAIMER", font=font_judul, fill=(245, 180, 0))
    draw.rectangle([(80, 655), (lebar - 80, 661)], fill=(65, 85, 115))

    # Isi Disclaimer
    teks_disclaimer = (
        "Konten ini disusun untuk tujuan edukasi dan analisis informasi pasar modal.\n\n"
        "Bukan merupakan rekomendasi, saran, atau ajakan untuk membeli maupun menjual saham tertentu. "
        "Segala keputusan investasi sepenuhnya menjadi tanggung jawab masing-masing investor."
    )

    y_pos = 710
    for paragraf in teks_disclaimer.split("\n\n"):
        baris_teks = textwrap.wrap(paragraf, width=34)
        for baris in baris_teks:
            draw.text((80, y_pos), baris, font=font_isi, fill=(235, 240, 248))
            y_pos += 66
        y_pos += 30

    img.save(file_disclaimer)

def buat_gambar_latar(judul, isi_ringkas, file_gambar="latar.png"):
    lebar, tinggi = 1080, 1920
    img = Image.new("RGB", (lebar, tinggi), color=(12, 19, 33))
    draw = ImageDraw.Draw(img)

    # Garis aksen atas dan bawah
    draw.rectangle([(0, 0), (lebar, 28)], fill=(0, 200, 150))
    draw.rectangle([(0, tinggi - 28), (lebar, tinggi)], fill=(0, 200, 150))

    try:
        font_tag = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 38)
        font_judul = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 58)
        font_isi = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
    except Exception:
        font_tag = font_judul = font_isi = ImageFont.load_default()

    # Header Channel
    draw.text((80, 140), "RADAR BURSA ID  |  UPDATE HARIAN", font=font_tag, fill=(0, 230, 170))

    # Teks Judul
    baris_judul = textwrap.wrap(judul.upper(), width=26)[:4]
    y_pos = 240
    for baris in baris_judul:
        draw.text((80, y_pos), baris, font=font_judul, fill=(255, 255, 255))
        y_pos += 78

    # Garis pemisah tengah
    y_pos += 30
    draw.rectangle([(80, y_pos), (lebar - 80, y_pos + 6)], fill=(45, 65, 95))
    y_pos += 50

    # Teks Ringkasan Layar
    baris_isi = textwrap.wrap(isi_ringkas, width=36)[:12]
    for baris in baris_isi:
        draw.text((80, y_pos), baris, font=font_isi, fill=(215, 225, 240))
        y_pos += 62

    # Footer ajakan subscribe
    draw.text((80, tinggi - 150), "Subscribe untuk sinyal & intelijen saham harian", font=font_tag, fill=(140, 160, 185))
    img.save(file_gambar)

def buat_dan_unggah_shorts(judul, naskah_video, ringkasan_layar):
    file_audio = "narasi.mp3"
    file_disclaimer = "disclaimer.png"
    file_gambar = "latar.png"
    file_video = "shorts_bursa.mp4"

    try:
        # 1. Buat suara, gambar disclaimer, dan gambar latar berita
        asyncio.run(buat_audio(naskah_video, file_audio))
        buat_gambar_disclaimer(file_disclaimer)
        buat_gambar_latar(judul, ringkasan_layar, file_gambar)

        # 2. Susun klip intro disclaimer (2.5 detik) + klip konten utama
        durasi_disclaimer = 2.5
        klip_disclaimer = ImageClip(file_disclaimer).with_duration(durasi_disclaimer)

        audio = AudioFileClip(file_audio)
        durasi_konten = min(audio.duration + 0.5, 56.0)
        klip_konten = ImageClip(file_gambar).with_duration(durasi_konten).with_audio(audio)

        video_final = concatenate_videoclips([klip_disclaimer, klip_konten], method="compose")
        video_final.write_videofile(file_video, fps=24, codec="libx264", audio_codec="aac", logger=None)

        audio.close()
        klip_disclaimer.close()
        klip_konten.close()
        video_final.close()

        # 3. Autentikasi OAuth2 ke YouTube Data API v3
        token_uri = "https://googleapis.com"
        creds = Credentials(
            token=None,
            refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"].strip(),
            token_uri=token_uri,
            client_id=os.environ["YOUTUBE_CLIENT_ID"].strip(),
            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
        )

        youtube = build("youtube", "v3", credentials=creds)

        # 4. Metadata Video Shorts
        judul_yt = f"{judul[:85]} #Shorts"
        deskripsi_yt = (
            f"{judul}\n\n"
            f"{ringkasan_layar}\n\n"
            "Disclaimer: Informasi ini bersifat edukasi dan analisis berita pasar modal, bukan ajakan membeli atau menjual saham tertentu.\n\n"
            "#Shorts #Saham #BursaEfekIndonesia #IHSG #InvestasiSaham #BeritaSaham #BEI"
        )

        body = {
            "snippet": {
                "title": judul_yt,
                "description": deskripsi_yt,
                "tags": ["saham", "berita saham", "ihsg", "bei", "investasi", "shorts"],
                "categoryId": "25"
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False
            }
        }

        # 5. Proses Unggah ke YouTube
        media = MediaFileUpload(file_video, chunksize=-1, resumable=True, mimetype="video/mp4")
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = request.execute()
        print(f"[SUKSES YOUTUBE SHORTS] Video terunggah! ID: {response.get('id')}")

    except Exception as e:
        print(f"[GAGAL YOUTUBE SHORTS] Error: {e}")

    finally:
        # Bersihkan file sementara
        for f in [file_audio, file_disclaimer, file_gambar, file_video]:
            if os.path.exists(f):
                os.remove(f)

# Alias agar tetap kompatibel jika bot.py memanggil nama fungsi yang lama
buat_dan_upload_shorts = buat_dan_unggah_shorts
