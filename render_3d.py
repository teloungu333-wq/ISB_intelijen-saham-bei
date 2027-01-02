import sys, os, math, shutil, subprocess
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
durasi_target = float(argv[0]) if len(argv) > 0 else 45.0
sentimen = argv[1].lower() if len(argv) > 1 else "netral"
output_mp4 = argv[2] if len(argv) > 2 else "bg_3d.mp4"

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Render Engine EEVEE Next dengan sample ringan (cepat di CPU, tetap halus)
scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
if hasattr(scene, "eevee"):
    scene.eevee.taa_render_samples = 4

# Render 1 siklus loop 4 detik @ 15fps = 60 frame (selesai ~35 detik di CPU)
fps = 15
durasi_loop = 4.0
total_frames = int(durasi_loop * fps)
scene.render.fps = fps
scene.frame_start = 1
scene.frame_end = total_frames
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 100

# Warna atmosfer berdasarkan sentimen pasar
if sentimen == "positif":
    warna_utama = (0.02, 0.55, 0.38, 1.0)
    warna_aksen = (0.05, 0.85, 0.55, 1.0)
    warna_latar = (0.015, 0.045, 0.055)
elif sentimen == "negatif":
    warna_utama = (0.58, 0.10, 0.16, 1.0)
    warna_aksen = (0.90, 0.22, 0.28, 1.0)
    warna_latar = (0.055, 0.018, 0.025)
else:
    warna_utama = (0.08, 0.35, 0.68, 1.0)
    warna_aksen = (0.15, 0.65, 0.95, 1.0)
    warna_latar = (0.018, 0.032, 0.065)

# Dunia / Background gelap elegan
world = bpy.data.worlds.new("BursaWorld")
scene.world = world
world.use_nodes = True
bg_node = world.node_tree.nodes.get("Background")
if bg_node:
    bg_node.inputs[0].default_value = (*warna_latar, 1.0)
    bg_node.inputs[1].default_value = 1.0

# Kamera tegak (Portrait 9:16) menghadap seluruh layar atas-bawah
cam_data = bpy.data.cameras.new("Cam3D")
cam_data.lens = 35
cam_obj = bpy.data.objects.new("Cam3D", cam_data)
scene.collection.objects.link(cam_obj)
cam_obj.location = (0.0, -14.0, 0.0)
cam_obj.rotation_euler = (math.radians(90), 0.0, 0.0)
scene.camera = cam_obj

# Pencahayaan Studio
def tambah_lampu(nama, energi, lokasi, warna=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(nama, type="AREA")
    ld.energy = energi
    ld.color = warna
    ld.size = 6.0
    lo = bpy.data.objects.new(nama, ld)
    scene.collection.objects.link(lo)
    lo.location = lokasi

tambah_lampu("KeyLight", 1800, (-6.0, -8.0, 7.0), (0.85, 0.95, 1.0))
tambah_lampu("RimLight", 2200, (6.0, -6.0, -6.0), warna_aksen[:3])

# Material Pilar Candlestick 3D Glossy & Emissive
def buat_material(nama, base_col, emit_col, emit_str=0.4):
    mat = bpy.data.materials.new(nama)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = base_col
        bsdf.inputs["Roughness"].default_value = 0.25
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = 0.65
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emit_col
            bsdf.inputs["Emission Strength"].default_value = emit_str
    return mat

mat_batang = buat_material("MatBatang", warna_utama, warna_aksen, 0.35)
mat_grid = buat_material("MatGrid", (0.1, 0.2, 0.35, 1.0), warna_aksen, 0.6)

# Membuat Barisan Pilar Grafik 3D (Looping mulus 1 siklus penuh dalam 60 frame)
jumlah_pilar = 14
for i in range(jumlah_pilar):
    x_pos = (i - (jumlah_pilar - 1) / 2.0) * 0.68
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x_pos, 0.0, -2.5))
    pilar = bpy.context.active_object
    pilar.scale = (0.42, 0.42, 2.5)
    pilar.data.materials.append(mat_batang)

    for f in range(1, total_frames + 2, 5):
        fase = ((f - 1) / total_frames) * math.pi * 2.0 + i * 0.55
        tinggi_baru = 3.2 + math.sin(fase) * 2.2
        pilar.scale.z = max(0.8, tinggi_baru)
        pilar.location.z = -3.8 + (pilar.scale.z * 0.35)
        pilar.keyframe_insert(data_path="scale", index=2, frame=f)
        pilar.keyframe_insert(data_path="location", index=2, frame=f)

# Cincin Energi 3D di Bagian Atas & Bawah (Looping 360 derajat penuh)
for idx, z_cincin in enumerate([3.8, -3.8]):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=3.4 - idx * 0.4,
        minor_radius=0.04,
        location=(0.0, 1.5, z_cincin),
        rotation=(math.radians(78), 0.0, 0.0)
    )
    cincin = bpy.context.active_object
    cincin.data.materials.append(mat_grid)
    cincin.rotation_euler.z = 0.0
    cincin.keyframe_insert(data_path="rotation_euler", index=2, frame=1)
    cincin.rotation_euler.z = math.radians(360 if idx == 0 else -360)
    cincin.keyframe_insert(data_path="rotation_euler", index=2, frame=total_frames + 1)

# Render 60 frame ke folder sementara
folder_frame = "/tmp/frames_3d"
if os.path.exists(folder_frame):
    shutil.rmtree(folder_frame)
os.makedirs(folder_frame, exist_ok=True)

scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 90
scene.render.filepath = os.path.join(folder_frame, "frame_")
bpy.ops.render.render(animation=True)

# Gabungkan jadi video loop sepanjang durasi_target (54+ detik) dengan FFmpeg
loop_mp4 = "/tmp/loop_3d.mp4"
subprocess.run([
    "ffmpeg", "-y",
    "-framerate", str(fps),
    "-i", os.path.join(folder_frame, "frame_%04d.jpg"),
    "-c:v", "libx264",
    "-pix_fmt", "yuv420p",
    "-crf", "18",
    "-preset", "fast",
    loop_mp4
], check=True)

subprocess.run([
    "ffmpeg", "-y",
    "-stream_loop", "-1",
    "-i", loop_mp4,
    "-t", str(durasi_target + 1.0),
    "-c", "copy",
    output_mp4
], check=True)

shutil.rmtree(folder_frame, ignore_errors=True)
if os.path.exists(loop_mp4):
    os.remove(loop_mp4)
print(f"[RENDER 3D SELESAI] {output_mp4} (720x1280 loop -> {durasi_target:.1f}s)")
