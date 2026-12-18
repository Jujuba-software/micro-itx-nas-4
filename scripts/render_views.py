#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Studio Cycles renderer for micro-itx-nas-4 (Blender 4.x/5.x).

Usage:
  blender --background --python scripts/render_views.py -- <mesh_dir> <out_dir>

Reads temporary assembly STL files and manifest.json exported by
scripts/export_render_meshes.py, renders 6 studio PNG views, and strips all
PNG text/EXIF/time metadata chunks.
"""
from __future__ import annotations

import json
from pathlib import Path
import struct
import sys

import bpy
from mathutils import Vector

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PNG_STRIP_CHUNKS = {b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME"}


def strip_png_metadata(path: Path) -> None:
    raw = path.read_bytes()
    if not raw.startswith(_PNG_SIG):
        raise ValueError(f"Invalid PNG: {path}")
    out = bytearray(_PNG_SIG)
    pos = len(_PNG_SIG)
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        ctype = raw[pos + 4:pos + 8]
        chunk_end = pos + 12 + length
        if ctype not in _PNG_STRIP_CHUNKS:
            out.extend(raw[pos:chunk_end])
        pos = chunk_end
    path.write_bytes(bytes(out))


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_render(samples: int = 64, res: tuple[int, int] = (1600, 1200)) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons.get("cycles")
    used_gpu = False
    if prefs is not None:
        cprefs = prefs.preferences
        for dev_type in ("OPTIX", "CUDA", "HIP", "METAL"):
            try:
                cprefs.compute_device_type = dev_type
                cprefs.get_devices()
                devs = [d for d in cprefs.devices if d.type == dev_type]
                if devs:
                    for d in cprefs.devices:
                        d.use = (d.type == dev_type)
                    scene.cycles.device = "GPU"
                    used_gpu = True
                    break
            except Exception:
                continue
    if not used_gpu:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.1

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.86, 0.88, 0.91, 1.0)
        bg.inputs[1].default_value = 0.55


def make_mat(name: str, rgba: tuple[float, float, float, float], rough: float = 0.42, metal: float = 0.0, trans: float = 0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if trans > 0 and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = trans
    return m


def add_studio_lights(center: tuple[float, float, float], scale: float = 1.0) -> None:
    cx, cy, cz = center
    lights = [
        ("Key", (cx - 380 * scale, cy - 420 * scale, cz + 420 * scale), 1100000 * scale * scale, 360 * scale),
        ("Fill", (cx + 420 * scale, cy - 260 * scale, cz + 260 * scale), 650000 * scale * scale, 420 * scale),
        ("Rim", (cx + 120 * scale, cy + 480 * scale, cz + 380 * scale), 850000 * scale * scale, 360 * scale),
        ("RearKey", (cx - 340 * scale, cy + 460 * scale, cz + 320 * scale), 700000 * scale * scale, 360 * scale),
    ]
    for name, loc, energy, size in lights:
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        bpy.context.scene.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector(center) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def add_floor_plane(z: float) -> None:
    bpy.ops.mesh.primitive_plane_add(size=4000.0, location=(114.0, 100.0, z))
    plane = bpy.context.active_object
    plane.name = "StudioFloor"
    mat = make_mat("StudioFloorMat", (0.86, 0.88, 0.90, 1.0), rough=0.88, metal=0.0)
    plane.data.materials.append(mat)


def point_cam(loc: tuple[float, float, float], target: tuple[float, float, float], lens: float = 55.0) -> None:
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = lens
    cam_data.clip_start = 1.0
    cam_data.clip_end = 10000.0
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam


def load_manifest(
    mesh_dir: Path,
    manifest: dict,
    skip: set[str] | None = None,
    only: set[str] | None = None,
) -> dict[str, list]:
    groups: dict[str, list] = {}
    skip = skip or set()
    for item in manifest["items"]:
        gname = item["group"]
        if gname in skip:
            continue
        if only is not None and gname not in only:
            continue
        bpy.ops.wm.stl_import(filepath=str(mesh_dir / item["file"]))
        obj = bpy.context.selected_objects[0]
        obj.name = item["piece"]
        r, g, b = item["rgb"]
        mat = make_mat(
            f"Mat_{item['piece']}",
            (r, g, b, 1.0),
            rough=float(item.get("rough", 0.42)),
            metal=float(item.get("metal", 0.05)),
            trans=float(item.get("trans", 0.0)),
        )
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        groups.setdefault(gname, []).append(obj)
    return groups


def render_to(out_path: Path) -> None:
    bpy.context.scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    strip_png_metadata(out_path)
    print(f"Rendered clean PNG: {out_path.name} ({out_path.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 2:
        raise SystemExit("Usage: blender --background --python render_views.py -- <mesh_dir> <out_dir>")
    mesh_dir = Path(argv[0])
    out_dir = Path(argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((mesh_dir / "manifest.json").read_text(encoding="utf-8"))
    floor_z = float(manifest["floor_z"])

    # 1. Front 3/4 Hero
    clear_scene()
    setup_render(samples=64, res=(1600, 1200))
    add_floor_plane(floor_z)
    load_manifest(mesh_dir, manifest)
    add_studio_lights(center=(114, 100, 118), scale=1.0)
    point_cam(loc=(-315, -420, 315), target=(114, 96, 114), lens=50.0)
    render_to(out_dir / "01_front_hero.png")

    # 2. Rear 3/4 Hero
    clear_scene()
    setup_render(samples=64, res=(1600, 1200))
    add_floor_plane(floor_z)
    load_manifest(mesh_dir, manifest)
    add_studio_lights(center=(114, 100, 118), scale=1.0)
    point_cam(loc=(-285, 650, 290), target=(112, 105, 114), lens=50.0)
    render_to(out_dir / "02_rear_hero.png")

    # 3. Internal Hardware Composition
    clear_scene()
    setup_render(samples=64, res=(1600, 1200))
    add_floor_plane(floor_z)
    load_manifest(mesh_dir, manifest, skip={"05_TopLid", "03_RearComputePlate"})
    add_studio_lights(center=(114, 100, 145), scale=1.0)
    point_cam(loc=(-250, 560, 460), target=(112, 102, 132), lens=50.0)
    render_to(out_dir / "03_internal_cutaway.png")

    # 4. Exploded Assembly Overview
    clear_scene()
    setup_render(samples=64, res=(1600, 1200))
    groups = load_manifest(mesh_dir, manifest)
    for gname, (dx, dy, dz) in manifest["exploded_offsets"].items():
        for obj in groups.get(gname, []):
            obj.location.x += dx
            obj.location.y += dy
            obj.location.z += dz
    add_studio_lights(center=(114, 100, 195), scale=1.6)
    point_cam(loc=(-640, -720, 620), target=(114, 100, 185), lens=45.0)
    render_to(out_dir / "04_exploded_assembly.png")

    # 5. HDPLEX 250W GaN PSU Detail (recessed DC bay + rear open-top U-notch & AC leads)
    clear_scene()
    setup_render(samples=64, res=(1600, 1200))
    add_floor_plane(8.0)
    load_manifest(mesh_dir, manifest, only={"HW_HDPLEX_250W_GaN"})
    add_studio_lights(center=(189, 104, 22), scale=0.55)
    point_cam(loc=(375, 285, 150), target=(189, 104, 20), lens=48.0)
    render_to(out_dir / "05_psu_detail.png")

    # 6. Motherboard & GPU PCIe x16 Interface Detail (GPU lifted +14 mm to show keyway, pins, armor & latch)
    clear_scene()
    setup_render(samples=64, res=(1600, 1200))
    add_floor_plane(140.5)
    groups = load_manifest(mesh_dir, manifest, only={"HW_Gigabyte_B550I_Motherboard", "HW_GPU_LowProfile"})
    for obj in groups.get("HW_GPU_LowProfile", []):
        obj.location.z += 14.0
    add_studio_lights(center=(70, 118, 185), scale=0.75)
    point_cam(loc=(-175, -35, 222), target=(52, 116, 178), lens=48.0)
    render_to(out_dir / "06_gpu_mobo_pcie.png")


if __name__ == "__main__":
    main()
