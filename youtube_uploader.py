import os
import asyncio
import textwrap
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip, AudioFileClip
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

async def buat_audio(teks, file_audio="narasi.mp3"):
    komunikasi = edge_tts.Communicate(teks, "id-ID-ArdiNeural", rate="+5%")
    await komunikasi.save(file_audio)

def buat_gambar_latar(judul, isi_ringkas, file_gambar="latar.png"):
    lebar, tinggi = 1080, 1920
    img = Image.new("RGB", (lebar, tinggi), color=(13, 19, 33))
    draw = ImageDraw.Draw(img)

    draw.rectangle([(0, 0), (lebar, 28)], fill=(0, 200, 150))
    draw.rectangle([(0, tinggi - 28), (lebar, tinggi)], fill=(0, 200, 150))

    try:
        font_tag = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
        font_judul = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 58)
        font_isi = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
    except Exception:
        font_tag = font_judul = font_isi = ImageFont.load_default()

    draw.text((80, 140), "RADAR BURSA BEI  |  UPDATE HARIAN", font=font_tag, fill=(0, 230, 170))

    baris_judul = textwrap.wrap(judul.upper(), width=26)[:4]
    y_pos = 240
    for baris in baris_judul:
        draw.text((80, y_pos), baris, font=font_judul, fill=(255, 255, 255))
        y_pos += 78

    y_pos += 30
    draw.rectangle([(80, y_pos), (lebar - 80, y_pos + 6)], fill=(45, 65, 95))
    y_pos += 50

    baris_isi = textwrap.wrap(isi_ringkas, width=36)[:12]
    for baris in baris_isi:
        draw.text((80, y_pos), baris, font=font_isi, fill=(215, 225, 240))
        y_pos += 62

    draw.text((80, tinggi - 150), "Subscribe untuk sinyal & intelijen saham harian", font=font_tag, fill=(140, 160, 185))
    img.save(file_gambar)

def buat_dan_upload_shorts(judul, naskah_video, ringkasan_layar):
    file_audio = "narasi.mp3"
    file_gambar = "latar.png"
    file_video = "shorts_bursa.mp4"

    try:
        asyncio.run(buat_audio(naskah_video, file_audio))
        buat_gambar_latar(judul, ringkasan_layar, file_gambar)

        audio = AudioFileClip(file_audio)
        durasi = min(audio.duration + 0.5, 58.0)
        video = ImageClip(file_gambar).with_duration(durasi).with_audio(audio)
        video.write_videofile(file_video, fps=24, codec="libx264", audio_codec="aac", logger=None)

        audio.close()
        video.close()

        uri_token = "https://" + "oauth2." + "googleapis.com"
        creds = Credentials(
            token=None,
            refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
            token_uri=uri_token,
            client_id=os.environ["YOUTUBE_CLIENT_ID"],
            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        )
        youtube = build("youtube", "v3", credentials=creds)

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

        media = MediaFileUpload(file_video, chunksize=-1, resumable=True, mimetype="video/mp4")
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = request.execute()
        print(f"[SUKSES YOUTUBE SHORTS] Video terunggah! ID: {response.get('id')}")

    except Exception as e:
        print(f"[GAGAL YOUTUBE SHORTS] Error: {e}")

    finally:
        for f in [file_audio, file_gambar, file_video]:
            if os.path.exists(f):
                os.remove(f)
