import os, re, io, math, asyncio, textwrap, requests
import numpy as np
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter
from moviepy import VideoClip, AudioFileClip
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

async def buat_audio(teks, file_audio="narasi.mp3"):
    for i in range(3):
        try:
            await edge_tts.Communicate(teks, "id-ID-ArdiNeural", rate="+4%").save(file_audio)
            return
        except Exception as e:
            if i == 2: raise e
            await asyncio.sleep(2)

def muat_font(ukuran, tebal=False):
    p = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if tebal else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try: return ImageFont.truetype(p, ukuran)
    except Exception: return ImageFont.load_default()

def cari_gambar_wikimedia(kata_kunci):
    try:
        url = "".join(["https://", "commons.wikimedia.org", "/w/api.php"])
        params = {"action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {kata_kunci}", "gsrnamespace": 6, "gsrlimit": 5, "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 900, "format": "json"}
        headers = {"User-Agent": "RadarBursaIDBot/1.0"}
        pages = requests.get(url, params=params, headers=headers, timeout=8).json().get("query", {}).get("pages", {})
        for pg in pages.values():
            t_url = pg.get("imageinfo", [{}])[0].get("thumburl") or pg.get("imageinfo", [{}])[0].get("url")
            if t_url and any(ext in t_url.lower() for ext in [".jpg", ".jpeg", ".png"]):
                r = requests.get(t_url, headers=headers, timeout=8)
                if r.status_code == 200: return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception: pass
    return None

def unduh_gambar_url(url_foto):
    if not url_foto: return None
    try:
        r = requests.get(url_foto, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
        if r.status_code == 200: return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception: pass
    return None

def tempel_foto_proporsional(kanvas, foto, kotak, skala=1.0, fokus_atas=True):
    if foto is None: return
    x1, y1, x2, y2 = kotak
    wt, ht = x2 - x1, y2 - y1

    # 1. Buat latar belakang blur lembut dari foto asli agar bingkai selalu penuh tanpa distorsi
    bg_blur = ImageOps.fit(foto, (wt, ht), method=Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(radius=14))
    bg_blur = Image.eval(bg_blur, lambda p: int(p * 0.55))

    # 2. Jika foto tokoh/berita, potong dengan fokus bagian atas (0.20) agar kepala tidak terpotong
    wz, hz = int(wt * skala), int(ht * skala)
    titik_fokus = (0.5, 0.20) if fokus_atas else (0.5, 0.5)
    fr = ImageOps.fit(foto, (wz, hz), method=Image.Resampling.LANCZOS, centering=titik_fokus)
    ff = fr.crop(((wz - wt) // 2, (hz - ht) // 2, (wz - wt) // 2 + wt, (hz - ht) // 2 + ht))

    # Gabungkan dengan masker sudut melengkung
    mask = Image.new("L", (wt, ht), 0)
    ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (wt, ht)], radius=20, fill=255)
    kanvas.paste(ff, (x1, y1), mask)

def buat_dan_unggah_shorts(judul, naskah_video, ringkasan_layar, url_foto="", kata_kunci_gambar=""):
    file_audio, file_video = "narasi.mp3", "shorts_bursa.mp4"
    try:
        asyncio.run(buat_audio(naskah_video, file_audio))
        audio = AudioFileClip(file_audio)
        durasi = min(audio.duration + 0.5, 58.0)

        # Prioritaskan foto berita asli untuk Slide 1 (lebih relevan dengan konteks) & Wikimedia sebagai cadangan/Slide 3
        img_berita = unduh_gambar_url(url_foto)
        img_wiki = cari_gambar_wikimedia(kata_kunci_gambar or judul)
        img_slide_1 = img_berita if img_berita is not None else img_wiki
        img_slide_3 = img_wiki if img_wiki is not None else img_berita

        fps = 24
        amp = []
        for f in range(int(durasi * fps) + 2):
            ts = min(f / fps, audio.duration - 0.05)
            try:
                seg = audio.subclipped(max(0, ts), min(audio.duration, ts + 0.04)).to_soundarray(fps=22050)
                rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) > 0 else 0.0
            except Exception: rms = 0.05
            amp.append(min(rms * 6.5, 1.0))

        lebar, tinggi = 1080, 1920
        f_tag, f_babak = muat_font(30, True), muat_font(25, True)
        f_jdl, f_isi = muat_font(44, True), muat_font(38, False)
        f_shm, f_sub, f_disc = muat_font(42, True), muat_font(40, True), muat_font(23, False)

        pm = re.search(r"\(\+\)([^\|\n]+)", ringkasan_layar)
        nm = re.search(r"\(\-\)([^\|\n]+)", ringkasan_layar)
        s_pos = pm.group(1).strip() if pm else "-"
        s_neg = nm.group(1).strip() if nm else "-"
        inti = ringkasan_layar.split("SAHAM TERDAMPAK:")[0].replace("INTI BERITA:", "").strip()

        b_jdl = textwrap.wrap(judul.upper(), width=28)[:3]
        b_isi = textwrap.wrap(inti, width=32)[:7]
        kata_list = naskah_video.split()
        grup_sub = [kata_list[i:i+6] for i in range(0, len(kata_list), 6)]
        dur_grup = durasi / max(len(grup_sub), 1)

        np.random.seed(42)
        hbase = np.cumsum(np.random.randn(24) * 20) + 420
        t1, t2 = durasi * 0.36, durasi * 0.72

        def render_frame(t):
            img = Image.new("RGB", (lebar, tinggi), (9, 14, 26))
            d = ImageDraw.Draw(img)
            for gx in range(0, lebar, 90): d.line([(gx, 0), (gx, tinggi)], (15, 24, 42), 1)
            for gy in range(0, tinggi, 90): d.line([(0, gy), (lebar, gy)], (15, 24, 42), 1)

            geser = int((t / durasi) * 240)
            pts = []
            for i in range(24):
                cx = 50 + i * 50 - (geser % 50)
                if 20 <= cx <= lebar - 20:
                    fl = math.sin(t * 2.5 + i) * 16
                    yo, yc = int(hbase[i] + fl), int(hbase[i] - fl * 0.8 + (18 if i % 2 == 0 else -18))
                    wc = (0, 105, 78) if yc < yo else (125, 40, 50)
                    d.line([(cx, min(yo, yc) - 24), (cx, max(yo, yc) + 24)], wc, 3)
                    d.rectangle([(cx - 10, min(yo, yc)), (cx + 10, max(yo, yc) + 4)], fill=wc)
                    pts.append((cx, (yo + yc) // 2))
            if len(pts) > 1: d.line(pts, (0, 185, 138), 3)

            d.rectangle([(0, 0), (lebar, 14)], fill=(25, 38, 62))
            d.rectangle([(0, 0), (int((t / durasi) * lebar), 14)], fill=(0, 240, 180))
            w_dot = (255, 65, 85) if int(t * 2.5) % 2 == 0 else (150, 35, 45)
            d.ellipse([(55, 78), (77, 100)], fill=w_dot)
            d.text((92, 72), "RADAR BURSA ID  |  INTELIJEN PASAR", font=f_tag, fill=(0, 235, 175))

            slide = 1 if t < t1 else (2 if t < t2 else 3)
            for idx in [1, 2, 3]:
                d.rounded_rectangle([(55 + (idx - 1) * 95, 122), (135 + (idx - 1) * 95, 132)], 5, fill=(0, 235, 175) if idx == slide else (35, 52, 82))

            rk = lebar - 175
            d.rounded_rectangle([(50, 155), (rk, 735)], 26, fill=(15, 25, 45), outline=(42, 68, 108), width=3)

            if slide == 1:
                if img_slide_1:
                    # Bingkai foto tinggi & proporsional (340px) dengan fokus kepala di atas
                    tempel_foto_proporsional(img, img_slide_1, (70, 172, rk - 20, 512), 1.0 + (t / max(t1, 0.1)) * 0.08, fokus_atas=True)
                    lbl = (kata_kunci_gambar or "SOROTAN PASAR").upper()[:26]
                    d.rounded_rectangle([(84, 462), (114 + len(lbl) * 15, 500)], 10, fill=(10, 18, 30))
                    d.text((98, 469), lbl, font=f_babak, fill=(0, 235, 175))
                    yp = 530
                else: yp = 220
                for b in b_jdl:
                    d.text((72, yp), b, font=f_jdl, fill=(255, 255, 255))
                    yp += 60
            elif slide == 2:
                d.rounded_rectangle([(75, 182), (430, 230)], 12, fill=(0, 210, 155))
                d.text((92, 191), "FAKTA & ALIRAN UANG", font=f_babak, fill=(12, 18, 30))
                yi = 258
                for b in b_isi:
                    d.text((75, yi), b, font=f_isi, fill=(235, 242, 255))
                    yi += 56
            else:
                # Slide 3 fokus penuh pada kartu saham besar agar bersih dan tajam tanpa foto gepeng
                d.rounded_rectangle([(75, 182), (430, 230)], 12, fill=(90, 175, 255))
                d.text((92, 191), "RADAR EMITEN TERKAIT", font=f_babak, fill=(12, 18, 30))

                d.rounded_rectangle([(75, 260), (rk - 25, 465)], 20, fill=(14, 72, 56), outline=(0, 230, 170), width=2)
                d.text((100, 285), "BERPOTENSI POSITIF:", font=f_babak, fill=(130, 255, 215))
                d.text((100, 345), s_pos[:22], font=f_shm, fill=(255, 255, 255))

                d.rounded_rectangle([(75, 490), (rk - 25, 695)], 20, fill=(92, 28, 38), outline=(255, 110, 125), width=2)
                d.text((100, 515), "WASPADA / TERTEKAN:", font=f_babak, fill=(255, 175, 185))
                d.text((100, 575), s_neg[:22], font=f_shm, fill=(255, 255, 255))

            d.rounded_rectangle([(50, 760), (rk, 975)], 22, fill=(12, 20, 36), outline=(0, 195, 145), width=3)
            if grup_sub:
                gi = min(int(t / dur_grup), len(grup_sub) - 1)
                ga = grup_sub[gi]
                ka = min(int(((t - gi * dur_grup) / max(dur_grup, 0.01)) * len(ga)), len(ga) - 1)
                brs = [(ga[:3], 0), (ga[3:], 3)] if len(ga) > 3 else [(ga, 0)]
                ys = 805 if len(brs) == 2 else 842
                for dk, off in brs:
                    tw = sum(d.textbbox((0, 0), k + " ", font=f_sub)[2] for k in dk)
                    xk = max(72, (50 + rk - tw) // 2)
                    for il, kt in enumerate(dk):
                        wk = d.textbbox((0, 0), kt + " ", font=f_sub)[2]
                        if off + il == ka:
                            d.rounded_rectangle([(xk - 8, ys - 6), (xk + wk - 4, ys + 50)], 10, fill=(0, 235, 175))
                            d.text((xk, ys), kt, font=f_sub, fill=(10, 18, 30))
                        else: d.text((xk, ys), kt, font=f_sub, fill=(240, 245, 255))
                        xk += wk
                    ys += 68

            lv = amp[min(int(t * fps), len(amp) - 1)]
            for b in range(22):
                bx = 95 + b * 34
                tb = int(8 + lv * abs(math.sin(b * 0.45 + t * 10)) * 44)
                d.rounded_rectangle([(bx, 1030 - tb // 2), (bx + 18, 1030 + tb // 2)], 7, fill=(0, 230, 170))

            d.rounded_rectangle([(50, 1110), (rk, 1235)], 16, fill=(22, 34, 56))
            yd = 1126
            for bd in textwrap.wrap("DISCLAIMER: Konten ini bersifat edukasi & analisis pasar modal, bukan ajakan jual/beli saham. Keputusan investasi tanggung jawab pribadi.", width=52)[:3]:
                d.text((70, yd), bd, font=f_disc, fill=(245, 195, 65))
                yd += 32
            return np.array(img)

        vf = VideoClip(render_frame, duration=durasi).with_audio(audio)
        vf.write_videofile(file_video, fps=fps, codec="libx264", audio_codec="aac", logger=None)
        audio.close(); vf.close()

        creds = Credentials(
            token=None,
            refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"].strip(),
            token_uri="".join(["https://", "oauth2", ".", "googleapis", ".com/", "token"]),
            client_id=os.environ["YOUTUBE_CLIENT_ID"].strip(),
            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"].strip(),
        )
        youtube = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {"title": f"{judul[:85]} #Shorts", "description": f"{judul}\n\n{ringkasan_layar}\n\nDisclaimer: Edukasi & analisis pasar modal, bukan ajakan jual/beli saham.\n\n#Shorts #Saham #IHSG #BEI", "tags": ["saham", "ihsg", "bei", "shorts"], "categoryId": "25"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
        }
        res = youtube.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(file_video, chunksize=-1, resumable=True, mimetype="video/mp4")).execute()
        print(f"[SUKSES YOUTUBE SHORTS] Video Visual Proporsional terunggah! ID: {res.get('id')}")
        return True
    except Exception as e:
        print(f"[GAGAL YOUTUBE SHORTS] Error: {e}")
        return False
    finally:
        for f in [file_audio, file_video]:
            if os.path.exists(f): os.remove(f)

buat_dan_upload_shorts = buat_dan_unggah_shorts
