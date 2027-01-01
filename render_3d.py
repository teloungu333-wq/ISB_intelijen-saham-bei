import bpy
import sys
import math
import random

# Ambil argumen dari baris perintah: durasi, sentimen ("positif" / "negatif" / "netral"), output_path
argv = sys.argv
argv = argv[argv.index("--") + 1:]
durasi = float(argv[0]) if len(argv) > 0 else 35.0
sentimen = argv[1] if len(argv) > 1 else "netral"
output_path = argv[2] if len(argv) > 2 else "bg_3d.mp4"

# Bersihkan scene bawaan
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Pengaturan Render Cepat (EEVEE) & Resolusi Vertikal Shorts (720x1280 agar render cepat di CPU)
scene.render.engine = 'BLENDER_EEVEE'
if hasattr(scene, 'eevee'):
    scene.eevee.taa_render_samples = 8

fps = 24
total_frames = int(durasi * fps)
scene.frame_start = 1
scene.frame_end = total_frames
scene.render.fps = fps
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'FFMPEG'
scene.render.ffmpeg.format = 'MPEG4'
scene.render.ffmpeg.codec = 'H264'
scene.render.ffmpeg.constant_rate_factor = 'MEDIUM'
scene.render.filepath = output_path

# Latar Belakang Gelap Futuristik
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs[0].default_value = (0.015, 0.025, 0.05, 1.0)
    bg_node.inputs[1].default_value = 1.0

# Fungsi Pembuat Material Bercahaya
def buat_material(nama, warna, emisi=1.5, metalik=0.7):
    mat = bpy.data.materials.new(name=nama)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*warna, 1.0)
        bsdf.inputs["Metallic"].default_value = metalik
        bsdf.inputs["Roughness"].default_value = 0.25
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*warna, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emisi
    return mat

mat_hijau = buat_material("Hijau", (0.05, 0.85, 0.45), emisi=1.2)
mat_merah = buat_material("Merah", (0.95, 0.2, 0.25), emisi=1.2)
mat_emas = buat_material("Emas", (1.0, 0.75, 0.1), emisi=0.8, metalik=0.9)
mat_lantai = buat_material("Lantai", (0.03, 0.05, 0.1), emisi=0.0, metalik=0.8)

# Lantai Grid 3D
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -2))
lantai = bpy.context.active_object
lantai.data.materials.append(mat_lantai)

# Buat 16 Pilar Candlestick 3D yang Tumbuh Bertahap
random.seed(42)
jumlah_bar = 16
for i in range(jumlah_bar):
    x = (i - jumlah_bar / 2) * 1.4
    y = random.uniform(-2.5, 2.5)
    
    # Tentukan arah tren berdasarkan sentimen berita
    if sentimen == "positif":
        is_naik = random.random() > 0.25
        tinggi_akhir = 1.5 + (i * 0.35) + random.uniform(0.2, 1.2)
    elif sentimen == "negatif":
        is_naik = random.random() > 0.75
        tinggi_akhir = max(0.8, 6.5 - (i * 0.3) + random.uniform(-0.5, 0.8))
    else:
        is_naik = random.choice([True, False])
        tinggi_akhir = random.uniform(1.5, 5.0)

    bpy.ops.mesh.primitive_cube_add(size=0.8, location=(x, y, -1.5))
    bar = bpy.context.active_object
    bar.data.materials.append(mat_hijau if is_naik else mat_merah)

    # Animasi skala tumbuh satu per satu
    frame_mulai = max(1, int((i / jumlah_bar) * (total_frames * 0.4)))
    frame_selesai = min(total_frames, frame_mulai + 25)

    bar.scale = (0.8, 0.8, 0.05)
    bar.keyframe_insert(data_path="scale", frame=1)
    bar.keyframe_insert(data_path="scale", frame=frame_mulai)

    bar.scale = (0.8, 0.8, tinggi_akhir)
    bar.location = (x, y, -2 + (tinggi_akhir * 0.4))
    bar.keyframe_insert(data_path="scale", frame=frame_selesai)
    bar.keyframe_insert(data_path="location", frame=frame_selesai)

# Tambahkan Koin/Cincin Emas Melayang & Berputar
for k in range(5):
    angle = (k / 5) * math.pi * 2
    kx = math.cos(angle) * 5.5
    ky = math.sin(angle) * 5.5
    kz = random.uniform(1.5, 4.5)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.6, depth=0.15, location=(kx, ky, kz))
    koin = bpy.context.active_object
    koin.rotation_euler = (math.radians(90), 0, angle)
    koin.data.materials.append(mat_emas)

    koin.keyframe_insert(data_path="rotation_euler", frame=1)
    koin.rotation_euler = (math.radians(90), 0, angle + math.pi * 4)
    koin.keyframe_insert(data_path="rotation_euler", frame=total_frames)

# Pencahayaan Dramatis
bpy.ops.object.light_add(type='POINT', location=(0, -8, 10))
lampu = bpy.context.active_object
lampu.data.energy = 1500
lampu.data.color = (0.4, 0.7, 1.0)

# Kamera Bergerak Sinematik Mengelilingi Objek 3D
bpy.ops.object.camera_add(location=(0, -14, 6))
kamera = bpy.context.active_object
scene.camera = kamera

# Buat target fokus kamera di tengah
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 1.5))
target = bpy.context.active_object
constraint = kamera.constraints.new(type='TRACK_TO')
constraint.target = target
constraint.track_axis = 'TRACK_NEGATIVE_Z'
constraint.up_axis = 'UP_Y'

# Animasi pergerakan kamera (panning & zooming halus sepanjang video)
kamera.location = (-7, -14, 5)
kamera.keyframe_insert(data_path="location", frame=1)

kamera.location = (0, -11, 7)
kamera.keyframe_insert(data_path="location", frame=int(total_frames * 0.5))

kamera.location = (7, -13, 4.5)
kamera.keyframe_insert(data_path="location", frame=total_frames)

# Render Animasi ke MP4
bpy.ops.render.render(animation=True)
