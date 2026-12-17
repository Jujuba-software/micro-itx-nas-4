#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate native ISO 10303-21 AP214 STEP files (individual parts and assemblies).

Produces:
  - output/step/parts/<part>.step           (all 11 individual enclosure B-Rep solids)
  - output/step/micro-itx-nas-4-enclosure-only.step
  - output/step/micro-itx-nas-4-full-assembly.step  (enclosure + high-detail hardware models)

All STEP FILE_NAME headers are scrubbed to deterministic, path-free metadata.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import cadquery as cq

from cad.geometry import build_enclosure_parts, orient_for_print, run_brep_audit
from cad.hardware import build_hardware_components
from cad.metadata import scrub_step_file
from cad.params import DEFAULT_PARAMS_PATH, load_params


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate STEP parts and assemblies for micro-itx-nas-4.")
    ap.add_argument("--params", type=Path, default=DEFAULT_PARAMS_PATH, help="Path to params.toml")
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "output" / "step", help="Output directory for STEP files")
    args = ap.parse_args()

    p = load_params(args.params)
    print(f"Building B-Rep geometry from {args.params.name} ...", flush=True)
    enclosure = build_enclosure_parts(p)
    hw_detailed = build_hardware_components(p)

    print("Running OpenCASCADE B-Rep collision, clearance, and motion audit ...", flush=True)
    report = run_brep_audit(p, enclosure, hw_detailed)
    print(
        f"B-Rep audit PASS: 0 collisions across {report['hardware_pieces_audited']} detailed hardware pieces "
        f"(min foot-to-slot clearance = {report['min_foot_slot_clearance_mm']:.2f} mm)",
        flush=True,
    )

    parts_dir = args.out_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    for item in enclosure:
        if item.name == "07a_Feet_x4_TPU":
            out_name, export_shape = "07a_Foot_TPU", orient_for_print("07a_Foot_TPU", item.shape.Solids()[0])
        else:
            out_name, export_shape = item.name, item.shape
        out_p = parts_dir / f"{out_name}.step"
        cq.exporters.export(export_shape, str(out_p), "STEP")
        scrub_step_file(out_p)
        print(f"  parts/{out_p.name:36s}  {out_p.stat().st_size / 1024:7.1f} KB")

    asm_enc = cq.Assembly(name="micro_itx_nas_4_enclosure_only")
    for item in enclosure:
        asm_enc.add(item.shape, name=item.name, color=cq.Color(*item.color_rgb))
    enc_step = args.out_dir / "micro-itx-nas-4-enclosure-only.step"
    asm_enc.export(str(enc_step))
    scrub_step_file(enc_step)
    print(f"  {enc_step.name:42s}  {enc_step.stat().st_size / 1024:7.1f} KB")

    asm_full = cq.Assembly(name="micro_itx_nas_4_full_assembly")
    for item in enclosure:
        asm_full.add(item.shape, name=item.name, color=cq.Color(*item.color_rgb))
    for comp in hw_detailed:
        sub = cq.Assembly(name=comp.name)
        for piece_name, shape, rgb in comp.pieces:
            sub.add(shape, name=piece_name, color=cq.Color(*rgb))
        asm_full.add(sub, name=comp.name)
    full_step = args.out_dir / "micro-itx-nas-4-full-assembly.step"
    asm_full.export(str(full_step))
    scrub_step_file(full_step)
    print(f"  {full_step.name:42s}  {full_step.stat().st_size / 1024:7.1f} KB")

    print(f"Exported STEP parts and assemblies into {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
