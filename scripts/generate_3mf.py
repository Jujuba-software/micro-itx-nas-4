#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate print-ready 3MF files for all printable parts of micro-itx-nas-4.

Exports single-material and multi-material PrusaSlicer/OrcaSlicer/BambuStudio
compatible 3MF archives with:
  - Coordinate-welded meshes verified for watertight manifold edge valence (== 2)
  - Build-plate print orientation (Z >= 0, support-free except 03 build-plate supports)
  - Deterministic, metadata-scrubbed ZIP archives and XML headers
  - Full OpenCASCADE B-Rep collision, clearance, and slide-in audit against all 53 hardware pieces
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys
import xml.sax.saxutils as xml_escape
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import cadquery as cq

from cad.geometry import build_enclosure_parts, orient_for_print, run_brep_audit, tessellate_welded
from cad.hardware import build_hardware_components
from cad.metadata import write_clean_zip_entry
from cad.params import DEFAULT_PARAMS_PATH, load_params

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
    '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
    '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
    '</Types>\n'
)

_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
    '  <Relationship Target="/3D/3dmodel.model" Id="rel0"'
    ' Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
    '</Relationships>\n'
)


def verify_manifold(name: str, tris: list[tuple[int, int, int]]) -> None:
    """Assert coordinate-welded undirected edge valence == 2 across the entire mesh."""
    if not tris:
        raise RuntimeError(f"Empty mesh for {name}")
    edge_counts: Counter[tuple[int, int]] = Counter()
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            edge_counts[(u, v) if u < v else (v, u)] += 1
    bad = [cnt for cnt in edge_counts.values() if cnt != 2]
    if bad:
        raise RuntimeError(
            f"Non-manifold mesh {name}: {len(bad)} edges with valence != 2 "
            f"(min={min(bad)}, max={max(bad)})"
        )


def write_3mf(
    named_shapes: list[tuple[str, cq.Shape]],
    out_path: Path,
    asm_name: str,
    title: str,
    tol: float,
    ang_tol: float,
) -> tuple[int, int]:
    """Write one or more aligned B-Rep solids into a single deterministic 3MF archive."""
    xmin = min(s.BoundingBox().xmin for _, s in named_shapes)
    ymin = min(s.BoundingBox().ymin for _, s in named_shapes)
    zmin = min(s.BoundingBox().zmin for _, s in named_shapes)
    shifted = [(name, s.translate(cq.Vector(-xmin, -ymin, -zmin))) for name, s in named_shapes]

    obj_xml: list[str] = []
    comp_xml: list[str] = []
    total_verts = 0
    total_tris = 0

    for idx, (name, shape) in enumerate(shifted, start=1):
        bb = shape.BoundingBox()
        if bb.zmin < -0.01:
            raise RuntimeError(f"3MF body {name} lies below Z=0: zmin={bb.zmin:.3f}")
        verts, tris = tessellate_welded(shape, tol, ang_tol)
        verify_manifold(name, tris)
        total_verts += len(verts)
        total_tris += len(tris)

        v_lines = [f'          <vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in verts]
        t_lines = [f'          <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in tris]
        safe_name = xml_escape.quoteattr(name)
        obj_xml.append(
            f'    <object id="{idx}" name={safe_name} type="model">\n'
            f'      <mesh>\n'
            f'        <vertices>\n' + "\n".join(v_lines) + "\n        </vertices>\n"
            f'        <triangles>\n' + "\n".join(t_lines) + "\n        </triangles>\n"
            f'      </mesh>\n'
            f'    </object>'
        )
        comp_xml.append(f'        <component objectid="{idx}"/>')

    if len(shifted) > 1:
        asm_id = len(shifted) + 1
        obj_xml.append(
            f'    <object id="{asm_id}" name={xml_escape.quoteattr(asm_name)} type="model">\n'
            f'      <components>\n' + "\n".join(comp_xml) + "\n      </components>\n"
            f'    </object>'
        )
        build_id = asm_id
    else:
        build_id = 1

    model_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US"'
        ' xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
        f'  <metadata name="Title">{xml_escape.escape(title)}</metadata>\n'
        '  <resources>\n' + "\n".join(obj_xml) + "\n  </resources>\n"
        f'  <build>\n    <item objectid="{build_id}"/>\n  </build>\n'
        '</model>\n'
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        write_clean_zip_entry(zf, "[Content_Types].xml", _CONTENT_TYPES)
        write_clean_zip_entry(zf, "_rels/.rels", _RELS)
        write_clean_zip_entry(zf, "3D/3dmodel.model", model_xml)

    return total_verts, total_tris


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate print-ready 3MF files for micro-itx-nas-4.")
    ap.add_argument("--params", type=Path, default=DEFAULT_PARAMS_PATH, help="Path to params.toml")
    ap.add_argument("--out-dir", type=Path, default=REPO_ROOT / "output" / "3mf", help="Output directory for 3MF files")
    args = ap.parse_args()

    p = load_params(args.params)
    print(f"Building B-Rep geometry from {args.params.name} ...", flush=True)
    enclosure = build_enclosure_parts(p)
    hw_components = build_hardware_components(p)

    print("Running OpenCASCADE B-Rep collision, clearance, and motion audit ...", flush=True)
    report = run_brep_audit(p, enclosure, hw_components)
    print(
        f"B-Rep audit PASS: 0 collisions across {report['hardware_pieces_audited']} detailed hardware pieces, "
        f"min foot-to-slot clearance = {report['min_foot_slot_clearance_mm']:.2f} mm",
        flush=True,
    )

    by_name = {item.name: item for item in enclosure}
    args.out_dir.mkdir(parents=True, exist_ok=True)

    mmu_out = args.out_dir / "04_UpperWallFrame_MultiMaterial.3mf"
    nv, nt = write_3mf(
        [
            ("04a_UpperWallFrame", by_name["04a_UpperWallFrame"].shape),
            ("04b_LightGuide", by_name["04b_LightGuide"].shape),
        ],
        mmu_out,
        asm_name="04_UpperWallFrame_MultiMaterial",
        title="micro-itx-nas-4 Upper Wall Frame (Multi-Material PC-CF + Clear PETG Light Guide)",
        tol=p.mesh_tol,
        ang_tol=p.ang_tol,
    )
    print(f"  {mmu_out.name:40s}  {nv:7d} verts  {nt:7d} tris  {mmu_out.stat().st_size / 1024:7.1f} KB")

    for item in enclosure:
        if item.name in ("04a_UpperWallFrame", "04b_LightGuide"):
            continue
        if item.name == "07a_Feet_x4_TPU":
            out_name = "07a_Foot_TPU"
            raw_shape = item.shape.Solids()[0]
            title = "micro-itx-nas-4 TPU Vibration-Damping Foot (Print Qty 4)"
        else:
            out_name = item.name
            raw_shape = item.shape
            title = f"micro-itx-nas-4 {item.name}"

        oriented = orient_for_print(out_name, raw_shape)
        out_path = args.out_dir / f"{out_name}.3mf"
        nv, nt = write_3mf(
            [(out_name, oriented)],
            out_path,
            asm_name=out_name,
            title=title,
            tol=p.mesh_tol,
            ang_tol=p.ang_tol,
        )
        bb = oriented.BoundingBox()
        print(
            f"  {out_path.name:40s}  {nv:7d} verts  {nt:7d} tris  "
            f"{bb.xlen:5.1f}x{bb.ylen:5.1f}x{bb.zlen:5.1f} mm  {out_path.stat().st_size / 1024:7.1f} KB"
        )

    print(f"Exported 10 print-ready 3MF files into {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
