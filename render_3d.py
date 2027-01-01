import bpy
import sys
import os
import math
import random
import shutil
import subprocess

argv = sys.argv
argv = argv[argv.index("--") + 1:]
durasi = float(argv[0]) if len(argv) > 0 else 35.0
sentimen = argv[1] if len(argv) > 1 else "netral"
output_path = argv[2] if len(argv) > 2 else "bg_3d.mp4"

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Kompatibilitas Engine Render Blender 5.0+
try:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
except Exception:
    scene.render.engine = 'BLENDER_EEVEE'

if hasattr(scene, 'eevee'):
    if hasattr(scene.eevee, 'taa_render_samples'):
        scene.eevee.taa_render_samples = 2
    if hasattr(scene.eevee, 'use_gtao'):
        scene.eevee.use_gtao = False
    if hasattr(scene.eevee, 'use_ssr'):
        scene.eevee.use_ssr = False

# Siapkan folder sementara untuk urutan gambar JPEG (Kompatibel Blender 5.0.1)
temp_dir = "/tmp/frames_3d"
if os.path.exists(temp_dir):
    shutil.rmtree(temp_dir)
os.makedirs(temp_dir, exist_ok=True)

fps = 12
total_frames = max(12, int(durasi * fps))
scene.frame_start = 1
scene.frame_end = total_frames
scene.render.fps = fps
scene.render.resolution_x = 450
scene.render.resolution_y = 800
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'JPEG'
scene.render.image_settings.quality = 85
scene.render.filepath = os.path.join(temp_dir, "frame_")

world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs[0].default_value = (0.02, 0.04, 0.08, 1.0)
    bg_node.inputs[1].default_value = 1.2

def buat_material(nama, warna, emisi=2.2, metalik=0.5):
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

mat_hijau = buat_material("Hijau", (0.05, 0.95, 0.5), emisi=2.0)
mat_merah = buat_material("Merah", (1.0, 0.22, 0.28), emisi=2.0)
mat_emas = buat_material("Emas", (1.0, 0.8, 0.15), emisi=1.4, metalik=0.8)
mat_lantai = buat_material("Lantai", (0.04, 0.07, 0.14), emisi=0.1, metalik=0.6)

bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, -2))
lantai = bpy.context.active_object
lantai.data.materials.append(mat_lantai)

random.seed(42)
jumlah_bar = 14
for i in range(jumlah_bar):
    x = (i - jumlah_bar / 2) * 1.3
    y = random.uniform(-2.0, 2.0)

    if sentimen == "positif":
        is_naik = random.random() > 0.25
        tinggi_akhir = 1.6 + (i * 0.32) + random.uniform(0.2, 1.0)
    elif sentimen == "negatif":
        is_naik = random.random() > 0.75
        tinggi_akhir = max(0.9, 6.0 - (i * 0.28) + random.uniform(-0.4, 0.7))
    else:
        is_naik = random.choice([True, False])
        tinggi_akhir = random.uniform(1.8, 4.8)

    bpy.ops.mesh.primitive_cube_add(size=0.85, location=(x, y, -1.5))
    bar = bpy.context.active_object
    bar.data.materials.append(mat_hijau if is_naik else mat_merah)

    frame_mulai = max(1, int((i / jumlah_bar) * (total_frames * 0.35)))
    frame_selesai = min(total_frames, frame_mulai + 12)

    bar.scale = (0.85, 0.85, 0.05)
    bar.keyframe_insert(data_path="scale", frame=1)
    bar.keyframe_insert(data_path="scale", frame=frame_mulai)

    bar.scale = (0.85, 0.85, tinggi_akhir)
    bar.location = (x, y, -2 + (tinggi_akhir * 0.42))
    bar.keyframe_insert(data_path="scale", frame=frame_selesai)
    bar.keyframe_insert(data_path="location", frame=frame_selesai)

for k in range(6):
    angle = (k / 6) * math.pi * 2
    kx = math.cos(angle) * 4.8
    ky = math.sin(angle) * 4.8
    kz = random.uniform(1.8, 4.2)
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.65, depth=0.18, location=(kx, ky, kz))
    koin = bpy.context.active_object
    koin.rotation_euler = (math.radians(90), 0, angle)
    koin.data.materials.append(mat_emas)

    koin.keyframe_insert(data_path="rotation_euler", frame=1)
    koin.rotation_euler = (math.radians(90), 0, angle + math.pi * 3)
    koin.keyframe_insert(data_path="rotation_euler", frame=total_frames)

bpy.ops.object.light_add(type='POINT', location=(0, -8, 10))
lampu = bpy.context.active_object
lampu.data.energy = 2200
lampu.data.color = (0.5, 0.8, 1.0)

bpy.ops.object.camera_add(location=(0, -13, 5.5))
kamera = bpy.context.active_object
scene.camera = kamera

# Fokus kamera agar objek 3D tampil jelas di separuh layar bagian bawah
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 4.2))
target = bpy.context.active_object
constraint = kamera.constraints.new(type='TRACK_TO')
constraint.target = target
constraint.track_axis = 'TRACK_NEGATIVE_Z'
constraint.up_axis = 'UP_Y'

kamera.location = (-6.5, -13, 4.8)
kamera.keyframe_insert(data_path="location", frame=1)

kamera.location = (0, -10.5, 6.2)
kamera.keyframe_insert(data_path="location", frame=int(total_frames * 0.5))

kamera.location = (6.5, -12.5, 4.5)
kamera.keyframe_insert(data_path="location", frame=total_frames)

# 1. Render semua frame menjadi gambar JPEG
bpy.ops.render.render(animation=True)

# 2. Gabungkan urutan gambar JPEG menjadi MP4 menggunakan FFmpeg
ffmpeg_cmd = [
    "ffmpeg", "-y", "-framerate", str(fps),
    "-i", os.path.join(temp_dir, "frame_%04d.jpg"),
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
    output_path
]
subprocess.run(ffmpeg_cmd, check=True)

# 3. Bersihkan folder sementara
shutil.rmtree(temp_dir, ignore_errors=True)
