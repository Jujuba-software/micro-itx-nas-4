#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Export temporary assembly STL meshes + manifest.json for Blender Cycles rendering."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import cadquery as cq

from cad.geometry import EXPLODED_OFFSETS, build_enclosure_parts
from cad.hardware import build_hardware_components
from cad.params import DEFAULT_PARAMS_PATH, load_params


def material_props(name: str, material: str) -> tuple[float, float, float]:
    """Return (roughness, metallic, transmission) for realistic Cycles rendering."""
    n = name.lower()
    m = material.lower()
    if "lightguide" in n or "clear petg" in m or "led" in n:
        return (0.14, 0.0, 0.55)
    if "tpu" in m:
        return (0.72, 0.0, 0.0)
    if "pc-cf" in m:
        return (0.44, 0.05, 0.0)
    if "copper" in n or "brass" in n or "gold" in n or "prong" in n or "heatpipe" in n:
        return (0.24, 0.90, 0.0)
    if "screen" in n or "lcd_glass" in n:
        return (0.12, 0.05, 0.0)
    if "pcb" in n:
        return (0.38, 0.12, 0.0)
    if "dc_header" in n or "ac_wire" in n or "strainrelief" in n:
        return (0.48, 0.04, 0.0)
    if "steel" in n or "bracket" in n or "usb" in n or "shield" in n or "ring" in n or "switch" in n or "fin" in n or "sink" in n or "aluminum" in m:
        return (0.28, 0.78, 0.0)
    if "pcb" in m:
        return (0.38, 0.12, 0.0)
    return (0.42, 0.10, 0.0)


def main() -> int:
    ap = argparse.ArgumentParser(description="Export temporary assembly STLs + manifest.json for Blender rendering.")
    ap.add_argument("--params", type=Path, default=DEFAULT_PARAMS_PATH)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    p = load_params(args.params)
    enclosure = build_enclosure_parts(p)
    hw_components = build_hardware_components(p)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    items = []

    for item in enclosure:
        fname = f"{item.name}.stl"
        cq.exporters.export(item.shape, str(args.out_dir / fname), "STL", tolerance=0.06, angularTolerance=0.15)
        rough, metal, trans = material_props(item.name, item.material)
        items.append({
            "group": item.name,
            "piece": item.name,
            "file": fname,
            "rgb": list(item.color_rgb),
            "rough": rough,
            "metal": metal,
            "trans": trans,
        })

    for comp in hw_components:
        for piece_name, shape, rgb in comp.pieces:
            safe_piece = f"{comp.name}__{piece_name}"
            fname = f"{safe_piece}.stl"
            cq.exporters.export(shape, str(args.out_dir / fname), "STL", tolerance=0.06, angularTolerance=0.15)
            rough, metal, trans = material_props(piece_name, comp.material)
            items.append({
                "group": comp.name,
                "piece": safe_piece,
                "file": fname,
                "rgb": list(rgb),
                "rough": rough,
                "metal": metal,
                "trans": trans,
            })

    manifest = {
        "floor_z": -p.foot_h,
        "exploded_offsets": {k: list(v) for k, v in EXPLODED_OFFSETS.items()},
        "items": items,
    }
    (args.out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Exported {len(items)} render meshes into {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
