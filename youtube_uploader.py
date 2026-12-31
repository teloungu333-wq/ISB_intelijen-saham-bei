import os
import re
import math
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
    # Sistem retry 3x agar kebal terhadap gangguan koneksi sesaat (close code 1006)
    for percobaan in range(3):
        try:
            komunikasi = edge_tts.Communicate(teks, "id-ID-ArdiNeural", rate="+7%")
            await komunikasi.save(file_audio)
            return
        except Exception as e:
            if percobaan == 2:
                raise e
            await asyncio.sleep(2)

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

def ekstrak_saham(ringkasan_layar):
    pos_match = re.search(r"\(\+\)([^\|\n]+)", ringkasan_layar)
    neg_match = re.search(r"\(\-\)([^\|\n]+)", ringkasan_layar)
    pos = pos_match.group(1).strip() if pos_match else "-"
    neg = neg_match.group(1).strip() if neg_match else "-"
    inti = ringkasan_layar.split("SAHAM TERDAMPAK:")[0].replace("INTI BERITA:", "").strip()
    return inti, pos, neg

def bagi_subtitel_kata(naskah, durasi_total):
    kata_kata = naskah.split()
    if not kata_kata:
        return []
    potongan = []
    ukuran_grup = 5
    for i in range(0, len(kata_kata), ukuran_grup):
        potongan.append(kata_kata[i:i + ukuran_grup])
    durasi_per_grup = durasi_total / len(potongan)
    jadwal = []
    for idx, grup in enumerate(potongan):
        mulai = idx * durasi_per_grup
        selesai = (idx + 1) * durasi_per_grup
        jadwal.append((mulai, selesai, grup))
    return jadwal

def buat_dan_unggah_shorts(judul, naskah_video, ringkasan_layar):
    file_audio = "narasi.mp3"
    file_video = "shorts_bursa.mp4"

    try:
        asyncio.run(buat_audio(naskah_video, file_audio))
        audio = AudioFileClip(file_audio)
        durasi = min(audio.duration + 0.5, 58.0)

        # Ekstrak amplitudo audio untuk Equalizer / Audio Visualizer real-time
        fps_render = 24
        amplitudo_per_frame = []
        total_frame = int(durasi * fps_render) + 2
        for f_idx in range(total_frame):
            t_sec = min(f_idx / fps_render, audio.duration - 0.05)
            try:
                segmen = audio.subclipped(max(0, t_sec), min(audio.duration, t_sec + 0.04)).to_soundarray(fps=22050)
                rms = float(np.sqrt(np.mean(segmen ** 2))) if len(segmen) > 0 else 0.0
            except Exception:
                rms = 0.05
            amplitudo_per_frame.append(min(rms * 6.5, 1.0))

        lebar, tinggi = 1080, 1920
        font_tag = muat_font(32, tebal=True)
        font_judul = muat_font(52, tebal=True)
        font_isi = muat_font(36, tebal=False)
        font_sub = muat_font(44, tebal=True)
        font_badge = muat_font(32, tebal=True)
        font_disc = muat_font(24, tebal=False)

        inti_berita, saham_pos, saham_neg = ekstrak_saham(ringkasan_layar)
        baris_judul = textwrap.wrap(judul.upper(), width=26)[:4]
        baris_isi = textwrap.wrap(inti_berita, width=38)[:6]
        jadwal_sub = bagi_subtitel_kata(naskah_video, durasi)

        # Data simulasi grafik candlestick & garis tren latar belakang
        np.random.seed(42)
        jumlah_candle = 22
        harga_base = np.cumsum(np.random.randn(jumlah_candle) * 18) + 320

        def render_frame(t):
            img = Image.new("RGB", (lebar, tinggi), color=(9, 14, 26))
            draw = ImageDraw.Draw(img)

            # 1. Latar Belakang Terminal Bursa (Grid + Grafik Candlestick Bergerak)
            for gx in range(0, lebar, 90):
                draw.line([(gx, 0), (gx, tinggi)], fill=(16, 25, 44), width=1)
            for gy in range(0, tinggi, 90):
                draw.line([(0, gy), (lebar, gy)], fill=(16, 25, 44), width=1)

            geser_chart = int((t / durasi) * 180)
            titik_garis = []
            for i in range(jumlah_candle):
                cx = 60 + i * 52 - (geser_chart % 52)
                if 20 <= cx <= lebar - 20:
                    fluktuasi = math.sin(t * 2.5 + i) * 14
                    y_open = int(harga_base[i] + fluktuasi)
                    y_close = int(harga_base[i] - fluktuasi * 0.8 + (15 if i % 2 == 0 else -15))
                    naik = y_close < y_open
                    warna_c = (0, 110, 82) if naik else (130, 42, 52)
                    draw.line([(cx, min(y_open, y_close) - 22), (cx, max(y_open, y_close) + 22)], fill=warna_c, width=3)
                    draw.rectangle([(cx - 10, min(y_open, y_close)), (cx + 10, max(y_open, y_close) + 4)], fill=warna_c)
                    titik_garis.append((cx, (y_open + y_close) // 2))
            if len(titik_garis) > 1:
                draw.line(titik_garis, fill=(0, 195, 145), width=3)

            # Progress Bar Atas
            lebar_progress = int((t / durasi) * lebar)
            draw.rectangle([(0, 0), (lebar, 14)], fill=(25, 38, 62))
            draw.rectangle([(0, 0), (lebar_progress, 14)], fill=(0, 240, 180))

            # Header Channel dengan Indikator Berkedip
            warna_dot = (255, 65, 85) if int(t * 2.5) % 2 == 0 else (150, 35, 45)
            draw.ellipse([(65, 82), (89, 106)], fill=warna_dot)
            draw.text((105, 76), "BREAKING INTELIJEN  |  RADAR BURSA ID", font=font_tag, fill=(0, 235, 175))

            # 2. Kartu Judul Utama (Hook Detik ke-0)
            draw.rounded_rectangle([(50, 145), (lebar - 50, 475)], radius=22, fill=(16, 26, 46), outline=(38, 62, 98), width=2)
            progres_judul = min(t / 0.4, 1.0)
            geser_x = int((1 - progres_judul) * -90)
            y_pos = 170
            for baris in baris_judul:
                draw.text((78 + geser_x, y_pos), baris, font=font_judul, fill=(255, 255, 255))
                y_pos += 70

            # 3. Subtitel Interaktif Kata-per-Kata (Highlight Kata Aktif)
            grup_aktif = []
            progres_grup = 0.0
            for mulai, selesai, grup in jadwal_sub:
                if mulai <= t <= selesai:
                    grup_aktif = grup
                    progres_grup = (t - mulai) / max(selesai - mulai, 0.01)
                    break

            draw.rounded_rectangle([(50, 500), (lebar - 50, 665)], radius=20, fill=(13, 22, 38), outline=(0, 195, 145), width=3)
            if grup_aktif:
                idx_kata_aktif = min(int(progres_grup * len(grup_aktif)), len(grup_aktif) - 1)
                total_lebar_kata = sum(draw.textbbox((0, 0), k + " ", font=font_sub)[2] for k in grup_aktif)
                x_kursor = max(75, (lebar - total_lebar_kata) // 2)
                y_kata = 545
                for idx_k, kata in enumerate(grup_aktif):
                    bbox_k = draw.textbbox((0, 0), kata + " ", font=font_sub)
                    w_k = bbox_k[2] - bbox_k[0]
                    if idx_k == idx_kata_aktif:
                        draw.rounded_rectangle([(x_kursor - 8, y_kata - 8), (x_kursor + w_k - 4, y_kata + 54)], radius=10, fill=(0, 230, 170))
                        draw.text((x_kursor, y_kata), kata, font=font_sub, fill=(10, 18, 30))
                    else:
                        draw.text((x_kursor, y_kata), kata, font=font_sub, fill=(240, 245, 255))
                    x_kursor += w_k

            # 4. Audio Visualizer (Gelombang Suara AI Real-Time)
            idx_amp = min(int(t * fps_render), len(amplitudo_per_frame) - 1)
            level_suara = amplitudo_per_frame[idx_amp]
            jumlah_bar = 28
            for b in range(jumlah_bar):
                bx = 120 + b * 30
                pola = abs(math.sin(b * 0.45 + t * 10))
                tinggi_bar = int(8 + level_suara * pola * 44)
                draw.rounded_rectangle([(bx, 705 - tinggi_bar // 2), (bx + 16, 705 + tinggi_bar // 2)], radius=6, fill=(0, 230, 170))

            # 5. Kartu Analisis Inti Berita & Lencana Saham Terdampak (Zona Aman Kiri-Tengah)
            draw.rounded_rectangle([(50, 745), (lebar - 145, 1235)], radius=22, fill=(16, 26, 46), outline=(35, 55, 88), width=2)
            draw.text((75, 765), "ANALISIS DAMPAK & ALIRAN UANG:", font=font_tag, fill=(245, 195, 65))
            y_isi = 815
            for baris in baris_isi:
                draw.text((75, y_isi), baris, font=font_isi, fill=(220, 232, 248))
                y_isi += 50

            # Lencana Saham Positif & Negatif
            draw.rounded_rectangle([(75, 1145), (470, 1210)], radius=12, fill=(14, 75, 58))
            draw.text((92, 1160), f"POSITIF: {saham_pos[:14]}", font=font_badge, fill=(90, 255, 200))

            draw.rounded_rectangle([(490, 1145), (lebar - 165, 1210)], radius=12, fill=(95, 28, 38))
            draw.text((507, 1160), f"NEGATIF: {saham_neg[:14]}", font=font_badge, fill=(255, 140, 150))

            # 6. Kotak Disclaimer Aman di Atas Tombol YouTube Shorts (y 1255 - 1375)
            draw.rounded_rectangle([(50, 1255), (lebar - 145, 1375)], radius=16, fill=(22, 34, 56))
            teks_disc = "DISCLAIMER: Konten ini bersifat edukasi & analisis pasar modal, bukan ajakan jual/beli saham. Keputusan investasi tanggung jawab pribadi."
            y_disc = 1270
            for baris_d in textwrap.wrap(teks_disc, width=52)[:3]:
                draw.text((70, y_disc), baris_d, font=font_disc, fill=(245, 195, 65))
                y_disc += 32

            return np.array(img)

        video_final = VideoClip(render_frame, duration=durasi).with_audio(audio)
        video_final.write_videofile(file_video, fps=fps_render, codec="libx264", audio_codec="aac", logger=None)

        audio.close()
        video_final.close()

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
        print(f"[SUKSES YOUTUBE SHORTS] Video interaktif pro terunggah! ID: {response.get('id')}")
        return True

    except Exception as e:
        print(f"[GAGAL YOUTUBE SHORTS] Error: {e}")
        return False

    finally:
        for f in [file_audio, file_video]:
            if os.path.exists(f):
                os.remove(f)

buat_dan_upload_shorts = buat_dan_unggah_shorts
