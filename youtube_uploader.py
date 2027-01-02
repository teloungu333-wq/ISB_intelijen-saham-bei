import os, re, io, math, asyncio, textwrap, requests, subprocess
import numpy as np
import edge_tts
from pydub import AudioSegment
from pydub.silence import split_on_silence
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter
from moviepy import VideoClip, VideoFileClip, AudioFileClip
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

async def buat_audio(teks, file_audio="narasi.mp3"):
    file_mentah = "narasi_mentah.mp3"
    teks_ekspresif = teks.replace("...", ".").replace(";", ",")
    for i in range(3):
        try:
            await edge_tts.Communicate(
                teks_ekspresif,
                "id-ID-GadisNeural",
                rate="-5%",
                pitch="+4Hz"
            ).save(file_mentah)
            suara = AudioSegment.from_mp3(file_mentah)
            potongan = split_on_silence(
                suara,
                min_silence_len=450,
                silence_thresh=suara.dBFS - 18,
                keep_silence=220
            )
            if potongan:
                suara_padat = AudioSegment.empty()
                for seg in potongan:
                    suara_padat += seg
                suara_padat.export(file_audio, format="mp3", bitrate="192k")
            else:
                suara.export(file_audio, format="mp3", bitrate="192k")

            if os.path.exists(file_mentah):
                os.remove(file_mentah)
            return
        except Exception as e:
            if i == 2:
                if os.path.exists(file_mentah):
                    os.rename(file_mentah, file_audio)
                    return
                raise e
            await asyncio.sleep(2)

def muat_font(ukuran, tebal=False):
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if tebal else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        return ImageFont.truetype(p, ukuran)
    except Exception:
        return ImageFont.load_default()

def cari_gambar_wikimedia(kata_kunci):
    try:
        url = "".join(["https://", "commons.wikimedia.org", "/w/api.php"])
        params = {"action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {kata_kunci}", "gsrnamespace": 6, "gsrlimit": 5, "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 1200, "format": "json"}
        headers = {"User-Agent": "RadarBursa3DBot/1.0"}
        pages = requests.get(url, params=params, headers=headers, timeout=8).json().get("query", {}).get("pages", {})
        for pg in pages.values():
            t_url = pg.get("imageinfo", [{}])[0].get("thumburl") or pg.get("imageinfo", [{}])[0].get("url")
            if t_url and any(ext in t_url.lower() for ext in [".jpg", ".jpeg", ".png"]):
                r = requests.get(t_url, headers=headers, timeout=8)
                if r.status_code == 200:
                    return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception:
        pass
    return None

def unduh_gambar_url(url_foto):
    if not url_foto:
        return None
    try:
        r = requests.get(url_foto, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
        if r.status_code == 200:
            return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception:
        pass
    return None

def tempel_foto_proporsional(kanvas, foto, kotak, skala=1.0, fokus_atas=True):
    if foto is None:
        return
    x1, y1, x2, y2 = kotak
    wt, ht = x2 - x1, y2 - y1

    bg_blur = ImageOps.fit(foto, (wt, ht), method=Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(radius=16))
    bg_blur = Image.eval(bg_blur, lambda p: int(p * 0.50))

    wz, hz = int(wt * skala), int(ht * skala)
    titik_fokus = (0.5, 0.25) if fokus_atas else (0.5, 0.5)
    fr = ImageOps.fit(foto, (wz, hz), method=Image.Resampling.LANCZOS, centering=titik_fokus)
    ff = fr.crop(((wz - wt) // 2, (hz - ht) // 2, (wz + wt) // 2, (hz + ht) // 2))

    mask = Image.new("L", (wt, ht), 0)
    ImageDraw.Draw(mask).rounded_rectangle(((0, 0), (wt, ht)), radius=24, fill=255)
    kanvas.paste(bg_blur, (x1, y1), mask)
    kanvas.paste(ff, (x1, y1), mask)

def render_latar_3d(durasi, sentimen, file_bg_3d="bg_3d.mp4"):
    try:
        if os.path.exists(file_bg_3d):
            os.remove(file_bg_3d)
        bin_blender = "/snap/bin/blender" if os.path.exists("/snap/bin/blender") else "blender"
        cmd = ["xvfb-run", "-a", bin_blender, "--background", "--python", "render_3d.py", "--", str(durasi), sentimen, file_bg_3d]
        subprocess.run(cmd, check=True, timeout=300)
        if os.path.exists(file_bg_3d):
            print("[SUKSES BLENDER] Latar 3D berhasil dirender!")
            return VideoFileClip(file_bg_3d)
    except Exception as e:
        print(f"[INFO] Render 3D dilewati, beralih ke latar cadangan: {e}")
    return None

def buat_dan_unggah_shorts(judul, naskah_video, ringkasan_layar, url_foto="", kata_kunci_gambar=""):
    file_audio, file_video, file_bg_3d = "narasi.mp3", "shorts_bursa.mp4", "bg_3d.mp4"
    clip_3d = None
    try:
        asyncio.run(buat_audio(naskah_video, file_audio))
        audio = AudioFileClip(file_audio)
        durasi = min(audio.duration + 0.8, 59.0)

        ps = re.search(r"\(\+\)\s*([^\|\n]+)", ringkasan_layar)
        ng = re.search(r"\(\-\)\s*([^\|\n]+)", ringkasan_layar)
        s_pos = ps.group(1).strip() if ps else "-"
        s_neg = ng.group(1).strip() if ng else "-"
        sentimen_3d = "positif" if s_pos != "-" and s_neg == "-" else ("negatif" if s_neg != "-" and s_pos == "-" else "netral")

        clip_3d = render_latar_3d(durasi, sentimen_3d, file_bg_3d)

        img_berita = unduh_gambar_url(url_foto)
        img_wiki = cari_gambar_wikimedia(kata_kunci_gambar or judul)
        img_slide_1 = img_berita if img_berita is not None else img_wiki

        fps = 30
        amp = []
        for f in range(int(durasi * fps) + 2):
            ts = min(f / fps, audio.duration - 0.05)
            try:
                seg = audio.subclipped(max(0, ts), min(audio.duration, ts + 0.04)).to_soundarray(fps=22050)
                rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) > 0 else 0.0
            except Exception:
                rms = 0.05
            amp.append(min(rms * 6.5, 1.0))

        lebar, tinggi = 1080, 1920
        f_tag, f_babak = muat_font(26, True), muat_font(24, True)
        f_jdl, f_isi = muat_font(42, True), muat_font(36, False)
        f_shm, f_sub, f_disc = muat_font(34, True), muat_font(50, True), muat_font(23, True)

        inti = ringkasan_layar.split("SAHAM TERDAMPAK:")[0].replace("INTI BERITA:", "").strip()
        b_jdl = textwrap.wrap(judul.upper(), width=34)[:3]
        b_isi = textwrap.wrap(inti, width=34)[:8]

        kata_list = naskah_video.split()
        grup_sub = [kata_list[i:i+3] for i in range(0, len(kata_list), 3)]
        dur_grup = durasi / max(len(grup_sub), 1)

        t1, t2 = durasi * 0.40, durasi * 0.72

        def render_frame(t):
            if clip_3d is not None:
                ts_3d = min(t, max(0, clip_3d.duration - 0.05))
                frame_3d = clip_3d.get_frame(ts_3d)
                img = Image.fromarray(frame_3d).resize((lebar, tinggi), Image.Resampling.LANCZOS).convert("RGBA")
                overlay = Image.new("RGBA", (lebar, tinggi), (6, 10, 20, 45))
                img = Image.alpha_composite(img, overlay)
            else:
                img = Image.new("RGBA", (lebar, tinggi), (9, 14, 26, 255))

            d = ImageDraw.Draw(img)

            # Progress Bar paling atas
            d.rectangle([(0, 0), (lebar, 12)], fill=(20, 30, 52, 220))
            d.rectangle([(0, 0), (int((t / durasi) * lebar), 12)], fill=(0, 240, 160, 255))

            lk = 44
            rk = lebar - 44

            # 1. HEADER DI ATAS (y=68 s/d y=132)
            w_dot = (255, 85, 85, 255) if int(t * 2.5) % 2 == 0 else (150, 45, 45, 255)
            d.ellipse([(lk, 76), (lk + 20, 96)], fill=w_dot)
            d.text((lk + 32, 70), "RADAR BURSA 3D | INTELIJEN PASAR", font=f_tag, fill=(0, 235, 175, 255))

            slide = 1 if t < t1 else (2 if t < t2 else 3)
            for idx in (1, 2, 3):
                d.rounded_rectangle([(lk + (idx - 1) * 42, 116), (lk + 32 + (idx - 1) * 42, 125)], 4, fill=(0, 230, 170, 255) if idx == slide else (65, 85, 120, 220))

            # 2. KARTU UTAMA & BINGKAI GAMBAR BESAR (y=145 s/d y=1025)
            d.rounded_rectangle([(lk, 145), (rk, 1025)], 28, fill=(10, 18, 34, 215), outline=(45, 110, 185, 235), width=3)

            if slide == 1:
                if img_slide_1:
                    tempel_foto_proporsional(img, img_slide_1, (lk + 18, 165, rk - 18, 750), 1.0 + (t / max(t1, 0.1)) * 0.08, True)
                    lbl = (kata_kunci_gambar or "SOROTAN PASAR").upper()[:30]
                    lebar_lbl = min((rk - lk) - 80, 36 + len(lbl) * 15)
                    d.rounded_rectangle([(lk + 34, 690), (lk + 34 + lebar_lbl, 733)], 10, fill=(8, 15, 28, 240))
                    d.text((lk + 48, 697), lbl, font=f_babak, fill=(0, 235, 175, 255))
                    yp = 775
                else:
                    yp = 260
                for b in b_jdl:
                    d.text((lk + 26, yp), b, font=f_jdl, fill=(245, 250, 255, 255))
                    yp += 58
            elif slide == 2:
                d.rounded_rectangle([(lk + 26, 175), (lk + 400, 218)], 12, fill=(0, 210, 155, 255))
                d.text((lk + 44, 184), "FAKTA & ALIRAN UANG", font=f_babak, fill=(10, 16, 28, 255))
                yi = 260
                for b in b_isi:
                    d.text((lk + 26, yi), b, font=f_isi, fill=(235, 245, 255, 255))
                    yi += 56
            else:
                d.rounded_rectangle([(lk + 26, 175), (lk + 395, 218)], 12, fill=(90, 175, 255, 255))
                d.text((lk + 44, 184), "RADAR EMITEN TERKAIT", font=f_babak, fill=(10, 16, 28, 255))

                d.rounded_rectangle([(lk + 26, 265), (rk - 26, 605)], 22, fill=(14, 72, 58, 225), outline=(0, 210, 170, 240), width=3)
                d.text((lk + 50, 295), "BERPOTENSI POSITIF", font=f_babak, fill=(130, 255, 215, 255))
                d.text((lk + 50, 365), s_pos[:26], font=f_shm, fill=(255, 255, 255, 255))

                d.rounded_rectangle([(lk + 26, 640), (rk - 26, 985)], 22, fill=(92, 28, 38, 220), outline=(255, 110, 125, 240), width=3)
                d.text((lk + 50, 670), "WASPADA / TERTEKAN", font=f_babak, fill=(255, 175, 185, 255))
                d.text((lk + 50, 740), s_neg[:26], font=f_shm, fill=(255, 255, 255, 255))

            # 3. SUBTITLE DINAMIS DI TENGAH-BAWAH (y=1045 s/d y=1170)
            if grup_sub:
                gi = min(int(t / dur_grup), len(grup_sub) - 1)
                gs = grup_sub[gi]
                ka = min(int(((t - gi * dur_grup) / max(dur_grup, 0.01)) * len(gs)), len(gs) - 1)

                d.rounded_rectangle([(lk, 1045), (rk, 1170)], 24, fill=(8, 14, 26, 230), outline=(0, 220, 170, 200), width=2)

                tw = sum(d.textbbox((0, 0), k + " ", font=f_sub)[2] for k in gs)
                xk = max(lk + 16, lk + ((rk - lk) - tw) // 2)
                yk = 1080
                for ii, kt in enumerate(gs):
                    wk = d.textbbox((0, 0), kt + " ", font=f_sub)[2]
                    if ii == ka:
                        d.rounded_rectangle([(xk - 8, yk - 6), (xk + wk - 4, yk + 58)], 12, fill=(0, 235, 175, 255))
                        d.text((xk, yk), kt, font=f_sub, fill=(10, 18, 30, 255))
                    else:
                        d.text((xk, yk), kt, font=f_sub, fill=(245, 250, 255, 255))
                    xk += wk

            # 4. EQUALIZER AUDIO (y=1205)
            lv = amp[min(int(t * fps), len(amp) - 1)]
            total_bar = 22
            lebar_eq = total_bar * 38
            start_eq = (lebar - lebar_eq) // 2
            for b in range(total_bar):
                bx = start_eq + b * 38
                tb = int(8 + lv * abs(math.sin(b * 0.45 + t * 10)) * 34)
                d.rounded_rectangle([(bx, 1205 - tb // 2), (bx + 22, 1205 + tb // 2)], 4, fill=(0, 230, 175, 255))

            # 5. DISCLAIMER TEGAS DI BAWAH EQUALIZER (y=1242 s/d y=1322, aman di atas UI YouTube)
            d.rounded_rectangle([(lk, 1242), (rk - 120, 1322)], 16, fill=(8, 15, 28, 235), outline=(70, 110, 165, 180), width=2)
            yd = 1253
            for bd in textwrap.wrap("DISCLAIMER: Konten edukasi & analisis pasar, bukan ajakan jual/beli saham.", width=54):
                d.text((lk + 18, yd), bd, font=f_disc, fill=(220, 235, 255, 255))
                yd += 29

            return np.array(img.convert("RGB"))

        vf = VideoClip(render_frame, duration=durasi).with_audio(audio)
        vf.write_videofile(
            file_video,
            fps=fps,
            codec="libx264",
            audio_codec="aac",
            bitrate="8000k",
            audio_bitrate="192k",
            preset="medium",
            logger=None
        )
        audio.close()
        vf.close()
        if clip_3d is not None:
            clip_3d.close()

        creds = Credentials(
            token=None,
            refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"].strip(),
            token_uri="".join(["https://", "oauth2.", "googleapis.", "com", "/token"]),
            client_id=os.environ["YOUTUBE_CLIENT_ID"].strip(),
            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
        )
        youtube = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {"title": f"{judul[:85]} #Shorts", "description": f"{judul}\n\n{ringkasan_layar}\n\nDisclaimer: Konten edukasi analisis pasar modal.", "categoryId": "25"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
        }
        res = youtube.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(file_video, chunksize=-1, resumable=True)).execute()
        print(f"[SUKSES YOUTUBE SHORTS] Video 3D terunggah! ID: {res.get('id')}")
        return True
    except Exception as e:
        pesan_err = str(e)
        print(f"[GAGAL YOUTUBE SHORTS] Error: {pesan_err}")
        if "uploadLimitExceeded" in pesan_err or "quotaExceeded" in pesan_err:
            return "LIMIT"
        return False
    finally:
        for f in (file_audio, file_video, file_bg_3d):
            if os.path.exists(f):
                os.remove(f)

buat_dan_upload_shorts = buat_dan_unggah_shorts
