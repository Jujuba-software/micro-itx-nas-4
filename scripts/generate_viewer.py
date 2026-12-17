#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate a standalone, fully offline interactive 3D HTML viewer (hwkit runtime).

Bundles Three.js r128, OrbitControls, hwkit.js, hwkit.css, verbatim MIT notices,
and 16-bit quantized gzipped B-Rep meshes for all printed enclosure parts and
high-detail hardware components into a single self-contained HTML file that opens
directly from disk with zero network requests.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import html
import json
from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import cadquery as cq

from cad.geometry import (
    EXPLODED_OFFSETS,
    bboxes_overlap,
    build_enclosure_parts,
    rgb_to_hex,
    tessellate_welded,
)
from cad.hardware import build_hardware_components
from cad.params import DEFAULT_PARAMS_PATH, load_params

IDENTITY = [
    1.0, 0.0, 0.0, 0.0,
    0.0, 1.0, 0.0, 0.0,
    0.0, 0.0, 1.0, 0.0,
    0.0, 0.0, 0.0, 1.0,
]

PAGE_STYLE = """body { margin: 0; background: #f1f2ee; font: 400 16px/1.45 system-ui, "Segoe UI", Roboto, sans-serif; color: #1c211e; }
@media (prefers-color-scheme: dark) { body { background: #121614; color: #e2e7e3; } }
:root[data-theme="light"] body { background: #f1f2ee; color: #1c211e; }
main { max-width: 1240px; margin: 0 auto; padding: 16px max(12px, env(safe-area-inset-left, 0px)) 48px; }
.hw-title { margin: 0 0 6px; font-size: clamp(1.4rem, 4.5vw, 2rem); line-height: 1.15; }
.hw-sub { margin: 0 0 14px; font-size: 0.95rem; opacity: 0.78; }"""


def translate_matrix(dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> list[float]:
    return [
        1.0, 0.0, 0.0, float(dx),
        0.0, 1.0, 0.0, float(dy),
        0.0, 0.0, 1.0, float(dz),
        0.0, 0.0, 0.0, 1.0,
    ]


def pack_shape(shape: cq.Shape, tol: float, ang_tol: float) -> dict:
    """Tessellate, weld vertices, 16-bit quantize, gzip, and base64-encode a shape for hwkit.js."""
    verts, tris = tessellate_welded(shape, tol, ang_tol)
    v_arr = np.asarray(verts, dtype=np.float64)
    f_arr = np.asarray(tris, dtype=np.int64)
    lo = v_arr.min(axis=0)
    hi = v_arr.max(axis=0)
    step = np.where(hi > lo, (hi - lo) / 65535.0, 1.0)
    q = np.clip(np.round((v_arr - lo) / step), 0, 65535).astype("<u2")
    wide = len(v_arr) > 65535
    raw = q.tobytes()
    raw += b"\0" * (-len(raw) % 4)
    raw += f_arr.astype("<u4" if wide else "<u2").tobytes()
    return {
        "nv": int(len(v_arr)),
        "nt": int(len(f_arr)),
        "min": lo.round(6).tolist(),
        "step": step.tolist(),
        "wide": bool(wide),
        "data": base64.b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode("ascii"),
    }


def compute_meets(entries: list[dict], shapes_by_idx: dict[int, list[cq.Shape]], touch_mm: float = 0.8) -> int:
    """Populate `meets` contact lists using AABB pre-filtering + OpenCASCADE B-Rep distance."""
    bboxes: list[cq.BoundBox] = []
    for i in range(len(entries)):
        shs = shapes_by_idx[i]
        bb = shs[0].BoundingBox()
        for s in shs[1:]:
            bb = bb.add(s.BoundingBox())
        bboxes.append(bb)
        entries[i]["meets"] = [[]]

    pairs = 0
    n = len(entries)
    for i in range(n):
        for j in range(i + 1, n):
            if not bboxes_overlap(bboxes[i], bboxes[j], pad=touch_mm):
                continue
            close = False
            for sa in shapes_by_idx[i]:
                sb_a = sa.BoundingBox()
                for sb in shapes_by_idx[j]:
                    if not bboxes_overlap(sb_a, sb.BoundingBox(), pad=touch_mm):
                        continue
                    if sa.distance(sb) <= touch_mm:
                        close = True
                        break
                if close:
                    break
            if close:
                entries[i]["meets"][0].append([j, 0])
                entries[j]["meets"][0].append([i, 0])
                pairs += 1
    orphans = [e["name"] for e in entries if not e["meets"][0]]
    if orphans:
        raise RuntimeError(f"Contact graph left orphaned parts with 0 mates: {orphans}")
    return pairs


def build_viewer_html(p) -> str:
    print("Building enclosure and hardware B-Rep solids for viewer ...", flush=True)
    enclosure = build_enclosure_parts(p)
    hw_components = build_hardware_components(p)

    meshes: list[dict] = []
    parts_entries: list[dict] = []
    shapes_by_idx: dict[int, list[cq.Shape]] = {}

    def add_mesh(shape: cq.Shape) -> int:
        idx = len(meshes)
        meshes.append(pack_shape(shape, p.viewer_tol, p.viewer_ang_tol))
        return idx

    print(f"Tessellating {len(enclosure)} enclosure parts and {len(hw_components)} hardware components ...", flush=True)

    for item in enclosure:
        entry_idx = len(parts_entries)
        parts_entries.append({
            "name": item.name,
            "kind": "printed",
            "count": item.qty,
            "material": item.material,
            "notes": item.notes,
            "color": item.color_hex,
            "mesh": add_mesh(item.shape),
            "places": [IDENTITY],
        })
        shapes_by_idx[entry_idx] = [item.shape]

    for comp in hw_components:
        primary_shape = comp.pieces[0][1]
        primary_hex = rgb_to_hex(comp.pieces[0][2])
        primary_mesh = add_mesh(primary_shape)
        extra_pieces = []
        comp_shapes = [primary_shape]
        for _, pshape, prgb in comp.pieces[1:]:
            extra_pieces.append({"mesh": add_mesh(pshape), "color": rgb_to_hex(prgb)})
            comp_shapes.append(pshape)

        entry_idx = len(parts_entries)
        entry = {
            "name": comp.name,
            "kind": comp.kind,
            "count": 1,
            "material": comp.material,
            "notes": comp.notes,
            "color": primary_hex,
            "mesh": primary_mesh,
            "places": [IDENTITY],
        }
        if extra_pieces:
            entry["pieces"] = extra_pieces
        parts_entries.append(entry)
        shapes_by_idx[entry_idx] = comp_shapes

    print("Computing B-Rep part contact graph for viewer 'Mates' highlight ...", flush=True)
    mate_pairs = compute_meets(parts_entries, shapes_by_idx, touch_mm=0.8)
    print(f"Computed {mate_pairs} B-Rep touching mate pairs across {len(parts_entries)} parts.", flush=True)

    idx_of = {e["name"]: i for i, e in enumerate(parts_entries)}

    enclosure_indices = [idx_of[item.name] for item in enclosure]
    shell_access_indices = [
        idx_of["05_TopLid"],
        idx_of["03_RearComputePlate"],
        idx_of["08_RearFanFilterOverlay"],
    ]
    hardware_indices = [idx_of[comp.name] for comp in hw_components]

    service_open_places = {
        str(idx_of["05_TopLid"]): [translate_matrix(dz=65.0)],
        str(idx_of["03_RearComputePlate"]): [translate_matrix(dy=55.0)],
        str(idx_of["08_RearFanFilterOverlay"]): [translate_matrix(dy=35.0)],
        str(idx_of["09_WiFiHolePlug_TPU"]): [translate_matrix(dy=30.0)],
    }

    exploded_places = {
        str(idx_of[name]): [translate_matrix(*offset)]
        for name, offset in EXPLODED_OFFSETS.items()
    }

    controls = [
        {"type": "poses", "label": "View", "states": [
            {"name": "Assembled", "places": {}},
            {"name": "Service Open", "places": service_open_places},
            {"name": "Exploded", "places": exploded_places},
        ]},
        {"type": "toggle", "label": "Panels", "parts": shell_access_indices,
         "modes": ["solid", "see-through", "hidden"], "start": "solid"},
        {"type": "toggle", "label": "Enclosure", "parts": enclosure_indices,
         "modes": ["solid", "see-through", "hidden"], "start": "solid"},
        {"type": "toggle", "label": "Hardware", "parts": hardware_indices,
         "modes": ["solid", "see-through", "hidden"], "start": "solid"},
        {"type": "section", "label": "Section", "axes": ["x", "y", "z"]},
    ]

    steps_spec = [
        ("Attach TPU feet and HDD rails to Lower Base",
         ["01_LowerBase", "07a_Feet_x4_TPU", "07b_HDDRails_x2_TPU"],
         "Fasten the 4 TPU feet from below using self-tapping DIN 912 M3 x 8 mm bolts into the Ø2.7 mm floor pilots (bolt heads sit 2 mm recessed inside the 5 mm pockets with zero internal floor protrusion). Seat the 2 TPU rails inside the left drive bay and slide the 3 lower dust filter meshes into their top-loading pockets."),
        ("Install HDPLEX 250W GaN PSU and IEC C14 inlet",
         ["HW_HDPLEX_250W_GaN", "06_PSUClamp", "HW_IEC_C14_Inlet"],
         "Set the HDPLEX 250W GaN PSU flat on the right floor ribs with upward-facing DC connectors, bolt down the PSU clamp with 2x M3 screws, and mount the IEC C14 AC inlet on the rear wall with 2x M3 screws."),
        ("Slide in the 4-bay hot-swap HDD cage",
         ["HW_SilverStone_FS304_12G"],
         "Slide the SilverStone FS304-12G drive cage in from the front on top of the TPU rails until it seats against the rear stoppers (flush front and rear fan face). Secure with 1x M3 screw through the internal divider wall."),
        ("Attach rear 80 mm fan filter overlay",
         ["08_RearFanFilterOverlay"],
         "Remove the 4 M2.5 tapered Phillips fan screws on the rear of the FS304-12G, place the octagonal 81x81 mm filter mesh inside the overlay recess, and reinstall the 4 M2.5 screws flush into the countersinks."),
        ("Install Mid-Plane deck",
         ["02_MidPlane"],
         "Route PSU DC and slim SATA cables up through the rear open-top trough and right cable chase, then fasten the Mid-Plane to the Lower Base with 4x M5 bolts + 1x front-left M3 bolt."),
        ("Mount Mini-ITX motherboard, CPU cooler, and Wi-Fi plug",
         ["HW_Gigabyte_B550I_Motherboard", "HW_Noctua_NH_L9a_AM4", "09_WiFiHolePlug_TPU"],
         "Press the flexible TPU Wi-Fi plug into the unused figure-8 SMA cutout in the B550I I/O shield, install the Noctua NH-L9a-AM4 cooler, and fasten the motherboard onto the 8 mm integrated standoffs with 4x M3 screws."),
        ("Install Upper Wall Frame and front electronics",
         ["04a_UpperWallFrame", "04b_LightGuide", "HW_LCD_2004A_I2C", "HW_RP2040_Zero", "HW_Illuminated_Switches"],
         "Slide dust filters #3 and #4 into the left and right top-loading pockets. Before mounting the front switches or GPU, lower the Upper Wall Frame ~2 mm forward so the light-guide pickup lip clears the motherboard front edge, slide it rearward onto the Mid-Plane, and fasten all 4 bottom tabs with 4x M3 x 8 mm screws (keeping straight hex-driver access clear). Then thread the 12 mm and 16 mm switches with their rear lock nuts, mount the 20x4 LCD with 4x M3 x 8 mm + 5 mm spacers under the screw heads (or M3 x 4 mm + 0.5-1.0 mm washers for positive clamping margin), drop the RP2040-Zero into its U-channel shelf above the light guide, and connect F_PANEL, USB 2.0, and I2C (use a 3.3 V <-> 5 V level shifter if the LCD backpack runs at 5 V)."),
        ("Drop in low-profile PCIe card and connect cables",
         ["HW_GPU_LowProfile"],
         "Drop the low-profile GPU (or HBA/NIC) down through the open top of the Upper Wall Frame and seat it firmly into the PCIe x16 slot (the deck slot provides clearance for extra-long brackets; standard PCI-SIG LP tongues clear above the 8 mm standoffs and lock via the rear L-bracket in Step 9). Connect 24-pin ATX, 8-pin EPS, and the 4x slim SATA data cables."),
        ("Slide on the Rear Compute Plate",
         ["03_RearComputePlate"],
         "Secure the rear dust filter mesh inside the Rear Compute Plate recess with thin double-sided tape or adhesive, slide the plate straight forward over the GPU bracket and motherboard I/O shield, fasten 4x M3 rear screws, and drive 1x M3 screw upward through the GPU L-tab into the external boss."),
        ("Install Top Lid",
         ["05_TopLid"],
         "Secure the top dust filter mesh inside the underside recess of the Top Lid with thin double-sided tape or adhesive, seat the lid onto the Upper Wall Frame, and fasten flush with 4x DIN 912 M3 x 8 mm socket head cap screws."),
    ]
    steps = [
        {"title": title, "text": text, "parts": [idx_of[n] for n in names]}
        for title, names, text in steps_spec
    ]

    design_data = {
        "design": p.project_name,
        "rev": f"v{p.version}",
        "parts": parts_entries,
        "controls": controls,
        "steps": steps,
    }
    blob = json.dumps(
        {"meshes": meshes, "design": design_data, "compares": {}, "boards": {}},
        separators=(",", ":"),
    ).replace("</", "<\\/")

    three_lic = (REPO_ROOT / "third_party" / "three" / "LICENSE").read_text(encoding="utf-8").replace("*/", "* /")
    hwkit_lic = (REPO_ROOT / "third_party" / "hwkit" / "LICENSE-MIT").read_text(encoding="utf-8").replace("*/", "* /")
    three_js = (REPO_ROOT / "third_party" / "three" / "three.min.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    orbit_js = (REPO_ROOT / "third_party" / "three" / "OrbitControls.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    hwkit_js = (REPO_ROOT / "third_party" / "hwkit" / "hwkit.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    hwkit_css = (REPO_ROOT / "third_party" / "hwkit" / "hwkit.css").read_text(encoding="utf-8")

    title = f"{p.project_name} · {p.project_title}"
    return f"""<!DOCTYPE html>
<!--
  Embedded 3D geometry data: CC BY-SA 4.0 (micro-itx-nas-4)
  Bundled viewer runtimes: Three.js r128 (MIT) and hwkit viewer (MIT OR Apache-2.0)
-->
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{hwkit_css}
{PAGE_STYLE}</style></head>
<body><main class="hw-page">
<h1 class="hw-title">{html.escape(p.project_name)}</h1>
<p class="hw-sub">{html.escape(p.project_title)} — Offline Interactive 3D Assembly &amp; Step-by-Step Viewer (drag to orbit, right-click part to hide, use Controls for Exploded / Section / Step-by-Step)</p>
<div data-hw="design"></div>
</main>
<script>/*
Three.js r128 & OrbitControls
{three_lic}
*/
{three_js}
</script>
<script>
{orbit_js}
</script>
<script type="application/json" id="hw-data">{blob}</script>
<script>/*
hwkit viewer runtime (dual-licensed MIT OR Apache-2.0)
{hwkit_lic}
*/
{hwkit_js}
</script>
</body></html>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate offline interactive 3D HTML viewer for micro-itx-nas-4.")
    ap.add_argument("--params", type=Path, default=DEFAULT_PARAMS_PATH, help="Path to params.toml")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "output" / "viewer" / "index.html", help="Output HTML file")
    args = ap.parse_args()

    p = load_params(args.params)
    html_text = build_viewer_html(p)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_text, encoding="utf-8")
    print(f"Wrote offline interactive viewer: {args.out} ({args.out.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
