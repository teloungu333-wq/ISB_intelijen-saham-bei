import os
import asyncio
import textwrap
import numpy as np
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from moviepy import VideoClip, AudioFileClip
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

async def buat_audio(teks, file_audio="narasi.mp3"):
    komunikasi = edge_tts.Communicate(teks, "id-ID-ArdiNeural", rate="+6%")
    await komunikasi.save(file_audio)

def muat_font(ukuran, tebal=False):
    path_font = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if tebal else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    )
    try:
        return ImageFont.truetype(path_font, ukuran)
    except Exception:
        return ImageFont.load_default()

def bagi_subtitel(naskah, durasi_total):
    kata_kata = naskah.split()
    if not kata_kata:
        return []
    potongan = []
    ukuran_grup = 6
    for i in range(0, len(kata_kata), ukuran_grup):
        potongan.append(" ".join(kata_kata[i:i + ukuran_grup]))
    durasi_per_potongan = durasi_total / len(potongan)
    jadwal = []
    for idx, teks in enumerate(potongan):
        mulai = idx * durasi_per_potongan
        selesai = (idx + 1) * durasi_per_potongan
        jadwal.append((mulai, selesai, teks))
    return jadwal

def buat_dan_unggah_shorts(judul, naskah_video, ringkasan_layar):
    file_audio = "narasi.mp3"
    file_video = "shorts_bursa.mp4"

    try:
        # 1. Buat suara narasi
        asyncio.run(buat_audio(naskah_video, file_audio))
        audio = AudioFileClip(file_audio)
        durasi = min(audio.duration + 0.5, 58.0)

        # 2. Siapkan aset teks & font untuk animasi frame-by-frame
        lebar, tinggi = 1080, 1920
        font_tag = muat_font(36, tebal=True)
        font_judul = muat_font(58, tebal=True)
        font_isi = muat_font(42, tebal=False)
        font_sub = muat_font(44, tebal=True)
        font_disc = muat_font(27, tebal=False)

        baris_judul = textwrap.wrap(judul.upper(), width=25)[:4]
        baris_isi = textwrap.wrap(ringkasan_layar, width=36)[:10]
        jadwal_subtitel = bagi_subtitel(naskah_video, durasi)

        # 3. Fungsi pembuat setiap frame animasi pada waktu t (detik)
        def render_frame(t):
            img = Image.new("RGB", (lebar, tinggi), color=(11, 18, 32))
            draw = ImageDraw.Draw(img)

            # Aksen latar lembut (kotak kartu halus)
            draw.rounded_rectangle([(55, 195), (lebar - 55, 580)], radius=24, fill=(18, 29, 50))
            draw.rounded_rectangle([(55, 610), (lebar - 55, 1290)], radius=24, fill=(16, 26, 45))

            # Progress bar hijau berjalan di paling atas layar
            lebar_progress = int((t / durasi) * lebar)
            draw.rectangle([(0, 0), (lebar, 18)], fill=(30, 45, 70))
            draw.rectangle([(0, 0), (lebar_progress, 18)], fill=(0, 230, 170))
            draw.rectangle([(0, tinggi - 20), (lebar, tinggi)], fill=(0, 200, 150))

            # Header Channel dengan indikator LIVE/UPDATE berkedip halus
            warna_dot = (0, 240, 175) if int(t * 2) % 2 == 0 else (0, 140, 105)
            draw.ellipse([(80, 118), (104, 142)], fill=warna_dot)
            draw.text((120, 110), "RADAR BURSA ID  |  INTELIJEN PASAR", font=font_tag, fill=(0, 230, 170))

            # Animasi 1: Judul Utama meluncur masuk (0.0 - 0.5 detik)
            progres_judul = min(t / 0.45, 1.0)
            geser_x_judul = int((1 - progres_judul) * -120)
            y_pos = 220
            for baris in baris_judul:
                draw.text((85 + geser_x_judul, y_pos), baris, font=font_judul, fill=(255, 255, 255))
                y_pos += 76

            # Animasi 2: Ringkasan Analisis muncul bertahap (mulai detik ke-0.6)
            if t >= 0.5:
                progres_isi = min((t - 0.5) / 0.6, 1.0)
                geser_y_isi = int((1 - progres_isi) * 40)
                y_isi = 640 + geser_y_isi
                for baris in baris_isi:
                    draw.text((85, y_isi), baris, font=font_isi, fill=(215, 228, 245))
                    y_isi += 60

            # Animasi 3: Subtitel Dinamis mengikuti narasi suara (posisi tengah-bawah)
            teks_aktif = ""
            for mulai, selesai, teks_s in jadwal_subtitel:
                if mulai <= t <= selesai:
                    teks_aktif = teks_s
                    break

            if teks_aktif:
                draw.rounded_rectangle([(70, 1330), (lebar - 70, 1525)], radius=20, fill=(0, 175, 130))
                baris_sub = textwrap.wrap(teks_aktif, width=30)[:2]
                y_sub = 1365 if len(baris_sub) == 2 else 1395
                for b_sub in baris_sub:
                    bbox = draw.textbbox((0, 0), b_sub, font=font_sub)
                    w_teks = bbox[2] - bbox[0]
                    x_tengah = (lebar - w_teks) // 2
                    draw.text((x_tengah, y_sub), b_sub, font=font_sub, fill=(10, 18, 30))
                    y_sub += 56

            # Kotak & Teks Disclaimer permanen di bagian bawah layar
            draw.rounded_rectangle([(70, 1620), (lebar - 70, 1750)], radius=16, fill=(24, 36, 58))
            teks_disc = "DISCLAIMER: Konten ini bersifat edukasi & analisis informasi pasar modal, bukan ajakan membeli atau menjual saham. Keputusan investasi tanggung jawab pribadi."
            y_disc = 1635
            for baris_d in textwrap.wrap(teks_disc, width=58)[:3]:
                draw.text((90, y_disc), baris_d, font=font_disc, fill=(245, 195, 65))
                y_disc += 34

            # Footer ajakan subscribe
            draw.text((80, 1785), "Subscribe Radar Bursa ID untuk sinyal saham harian", font=font_tag, fill=(145, 165, 190))

            return np.array(img)

        # 4. Render video beranimasi + audio
        video_final = VideoClip(render_frame, duration=durasi).with_audio(audio)
        video_final.write_videofile(file_video, fps=24, codec="libx264", audio_codec="aac", logger=None)

        audio.close()
        video_final.close()

        # 5. Autentikasi & Unggah ke YouTube Shorts
        bagian_uri = ["https://", "oauth2", ".", "googleapis", ".com/", "token"]
        token_uri = "".join(bagian_uri)

        creds = Credentials(
            token=None,
            refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"].strip(),
            token_uri=token_uri,
            client_id=os.environ["YOUTUBE_CLIENT_ID"].strip(),
            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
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
        print(f"[SUKSES YOUTUBE SHORTS] Video beranimasi terunggah! ID: {response.get('id')}")
        return True

    except Exception as e:
        print(f"[GAGAL YOUTUBE SHORTS] Error: {e}")
        return False

    finally:
        for f in [file_audio, file_video]:
            if os.path.exists(f):
                os.remove(f)

buat_dan_upload_shorts = buat_dan_unggah_shorts
