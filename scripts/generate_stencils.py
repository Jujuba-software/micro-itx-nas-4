#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate 1:1 US Letter dust-filter mesh cutting stencil PDF driven by params.toml.

Pure Python stdlib (no third-party dependencies). Prints at 100% scale
("Actual Size" / no fit-to-page) on US Letter paper (215.9 x 279.4 mm),
includes a 100.0 mm calibration ruler on every page, and asserts non-overlapping
stencil bounds and page margins before writing.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cad.params import DEFAULT_PARAMS_PATH, load_params

MM_TO_PT = 72.0 / 25.4
PAGE_W_MM = 215.9
PAGE_H_MM = 279.4
PAGE_W = PAGE_W_MM * MM_TO_PT
PAGE_H = PAGE_H_MM * MM_TO_PT
MIN_MARGIN_MM = 10.0


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class Page:
    def __init__(self, page_num: int) -> None:
        self.page_num = page_num
        self.ops: list[str] = []
        self.boxes: list[tuple[str, float, float, float, float]] = []

    def _register_box(self, label: str, x_mm: float, y_mm: float, w_mm: float, h_mm: float) -> None:
        x1, y1 = x_mm + w_mm, y_mm + h_mm
        if x_mm < MIN_MARGIN_MM or y_mm < MIN_MARGIN_MM or x1 > PAGE_W_MM - MIN_MARGIN_MM or y1 > PAGE_H_MM - MIN_MARGIN_MM:
            raise RuntimeError(
                f"Stencil '{label}' on page {self.page_num} violates {MIN_MARGIN_MM} mm page margin: "
                f"x=[{x_mm:.1f}, {x1:.1f}], y=[{y_mm:.1f}, {y1:.1f}]"
            )
        for other, ox0, oy0, ox1, oy1 in self.boxes:
            if not (x1 + 4.0 <= ox0 or ox1 + 4.0 <= x_mm or y1 + 4.0 <= oy0 or oy1 + 4.0 <= y_mm):
                raise RuntimeError(
                    f"Stencil overlap on page {self.page_num}: '{label}' collides with '{other}'"
                )
        self.boxes.append((label, x_mm, y_mm, x1, y1))

    def text(self, x_mm: float, y_mm: float, s: str, size: float = 9.0, bold: bool = False) -> None:
        font = "F2" if bold else "F1"
        self.ops.append(
            f"BT /{font} {size:.2f} Tf 0 0 0 rg {x_mm * MM_TO_PT:.3f} {y_mm * MM_TO_PT:.3f} Td ({pdf_escape(s)}) Tj ET"
        )

    def rect_stencil(
        self, x_mm: float, y_mm: float, w_mm: float, h_mm: float, title: str, subtitle: str, compact: bool = False
    ) -> None:
        self._register_box(title, x_mm, y_mm, w_mm, h_mm)
        x, y, w, h = x_mm * MM_TO_PT, y_mm * MM_TO_PT, w_mm * MM_TO_PT, h_mm * MM_TO_PT
        self.ops.append(f"0.95 0.96 0.98 rg {x:.3f} {y:.3f} {w:.3f} {h:.3f} re f")
        self.ops.append(f"0 0 0 RG 1.0 w [] 0 d {x:.3f} {y:.3f} {w:.3f} {h:.3f} re S")
        tick = 3.0 * MM_TO_PT
        self.ops.append("0.4 w")
        for cx, sx in ((x, -1), (x + w, 1)):
            for cy, sy in ((y, -1), (y + h, 1)):
                self.ops.append(f"{cx:.3f} {cy:.3f} m {cx + sx * tick:.3f} {cy:.3f} l S")
                self.ops.append(f"{cx:.3f} {cy:.3f} m {cx:.3f} {cy + sy * tick:.3f} l S")
        if compact:
            self.text(x_mm + 3.0, y_mm + h_mm / 2.0 + 7.0, title, size=8.5, bold=True)
            self.text(x_mm + 3.0, y_mm + h_mm / 2.0, f"{w_mm:.1f}x{h_mm:.1f}", size=7.5)
            self.text(x_mm + 3.0, y_mm + h_mm / 2.0 - 6.0, "mm", size=7.5)
            self.text(x_mm + 3.0, y_mm + h_mm / 2.0 - 13.0, subtitle, size=7.0)
        else:
            self.text(x_mm + 4.0, y_mm + h_mm / 2.0 + 3.0, title, size=9.5, bold=True)
            self.text(x_mm + 4.0, y_mm + h_mm / 2.0 - 4.0, f"{w_mm:.1f} x {h_mm:.1f} mm  -  {subtitle}", size=8.5)

    def octagon_stencil(self, x_mm: float, y_mm: float, size_mm: float, cut_mm: float, title: str, subtitle: str) -> None:
        self._register_box(title, x_mm, y_mm, size_mm, size_mm)
        pts_mm = [
            (x_mm + cut_mm, y_mm),
            (x_mm + size_mm - cut_mm, y_mm),
            (x_mm + size_mm, y_mm + cut_mm),
            (x_mm + size_mm, y_mm + size_mm - cut_mm),
            (x_mm + size_mm - cut_mm, y_mm + size_mm),
            (x_mm + cut_mm, y_mm + size_mm),
            (x_mm, y_mm + size_mm - cut_mm),
            (x_mm, y_mm + cut_mm),
        ]
        path = " ".join(
            f"{px * MM_TO_PT:.3f} {py * MM_TO_PT:.3f} {'m' if i == 0 else 'l'}"
            for i, (px, py) in enumerate(pts_mm)
        ) + " h"
        self.ops.append(f"0.95 0.96 0.98 rg {path} f")
        self.ops.append(f"0 0 0 RG 1.0 w [] 0 d {path} S")
        self.text(x_mm + 10.0, y_mm + size_mm / 2.0 + 4.0, title, size=9.0, bold=True)
        self.text(x_mm + 10.0, y_mm + size_mm / 2.0 - 3.0, f"{size_mm:.1f} x {size_mm:.1f} mm (cut {cut_mm:.0f} mm)", size=7.8)
        self.text(x_mm + 10.0, y_mm + size_mm / 2.0 - 9.0, subtitle, size=7.5)

    def calibration_bar(self, x_mm: float, y_mm: float) -> None:
        x0, y0 = x_mm * MM_TO_PT, y_mm * MM_TO_PT
        x1 = (x_mm + 100.0) * MM_TO_PT
        self.ops.append(f"0 0 0 RG 0.8 w {x0:.3f} {y0:.3f} m {x1:.3f} {y0:.3f} l S")
        for i in range(11):
            tx = (x_mm + i * 10.0) * MM_TO_PT
            th = (4.0 if i % 5 == 0 else 2.2) * MM_TO_PT
            self.ops.append(f"{tx:.3f} {y0:.3f} m {tx:.3f} {y0 + th:.3f} l S")
        self.text(x_mm, y_mm + 5.2, "100.0 mm SCALE CHECK - Print at 100% / Actual Size (no fit-to-page)", size=8.0, bold=True)

    def stream(self) -> bytes:
        return ("\n".join(self.ops) + "\n").encode("ascii")


def build_pdf(pages: list[Page]) -> bytes:
    objs: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    f1 = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    f2 = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    pages_id = add_obj(b"")

    page_ids: list[int] = []
    for pg in pages:
        data = pg.stream()
        content_id = add_obj(f"<< /Length {len(data)} >>\nstream\n".encode("ascii") + data + b"endstream")
        pid = add_obj(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W:.3f} {PAGE_H:.3f}] "
            f"/Resources << /Font << /F1 {f1} 0 R /F2 {f2} 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(pid)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs[pages_id - 1] = f"<< /Type /Pages /Count {len(page_ids)} /Kids [{kids}] >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"))

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objs, start=1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate 1:1 US Letter dust-filter cutting stencil PDF.")
    ap.add_argument("--params", type=Path, default=DEFAULT_PARAMS_PATH, help="Path to params.toml")
    ap.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "output" / "stencils" / "dust-filter-stencils-letter-1to1.pdf",
        help="Output PDF file",
    )
    args = ap.parse_args()
    p = load_params(args.params)

    # Derive exact filter cut dimensions directly from params.toml pocket cavities (-1.0 mm fit margin;
    # top-loading pockets deduct 2.0 mm bottom shelf height + 1.5 mm top drop-in clearance).
    tx0, tx1, ty0, ty1 = p.fp_top_rect
    top_w = (tx1 - tx0) - 2.0 * p.fp_rail_w - 1.0          # 183.5 mm
    top_h = (ty1 - ty0) - 2.0 * p.fp_rail_w - 1.0          # 147.0 mm

    rx0, rx1, rz0, rz1 = p.rp_filter_rect
    rear_w = (rx1 - rx0) - 2.0 * p.fp_rail_w - 1.0         # 141.5 mm
    rear_h = (rz1 - rz0) - 2.0 * p.fp_rail_w - 1.0         # 29.0 mm

    ul_y0, ul_y1 = p.fp_upper_left_y
    ur_y0, ur_y1 = p.fp_upper_right_y
    uz0, uz1 = p.fp_upper_z
    ul_w = (ul_y1 - ul_y0) - 2.0 * p.fp_upper_side_rail - 1.0  # 143.5 mm
    ur_w = (ur_y1 - ur_y0) - 2.0 * p.fp_upper_side_rail - 1.0  # 152.0 mm
    u_h = (uz1 - uz0) - 3.5                                    # 76.5 mm

    ll_y0, ll_y1, ll_z0 = p.fp_lower_left
    lf_x0, lf_x1, lf_z0 = p.fp_lower_front
    lr_y0, lr_y1, lr_z0 = p.fp_lower_right
    ll_w = (ll_y1 - ll_y0) - 2.0 * p.fp_lower_side_rail - 0.9  # 140.0 mm
    ll_h = (p.deck_z - 1.0 - ll_z0) - 3.5                      # 109.0 mm
    lf_w = (lf_x1 - lf_x0) - 2.0 * p.fp_lower_front_rail - 1.0 # 34.0 mm
    lf_h = (p.deck_z - 1.0 - lf_z0) - 3.5                      # 109.0 mm
    lr_w = (lr_y1 - lr_y0) - 2.0 * p.fp_lower_side_rail - 0.9  # 148.0 mm
    lr_h = (p.deck_z - 1.0 - lr_z0) - 3.5                      # 80.5 mm

    fan_sz = 2.0 * p.rfo_mesh_hw - 1.0                         # 81.0 mm
    fan_cut = p.rfo_mesh_ch                                    # 17.0 mm

    # Page 1: #1 Top Lid (183.5 x 147.0) + #8 Rear 80 mm Fan Octagon (81.0 x 81.0)
    p1 = Page(1)
    p1.text(14.0, 266.0, f"{p.project_name} - 1:1 Dust-Filter Stencils (Page 1 of 3: Top Lid & Rear Fan)", size=11.0, bold=True)
    p1.calibration_bar(14.0, 253.0)
    p1.rect_stencil(16.0, 100.0, top_w, top_h, "#1 Top Lid (05_TopLid)", "Seated in underside recess (tape/glue)")
    p1.octagon_stencil(16.0, 12.0, fan_sz, fan_cut, "#8 Rear 80 mm Fan", "08_RearFanFilterOverlay (0.4 mm)")

    # Page 2: #3 Upper Left (143.5 x 76.5) + #4 Upper Right (152.0 x 76.5) + #2 Rear Compute Plate (141.5 x 29.0)
    p2 = Page(2)
    p2.text(14.0, 266.0, f"{p.project_name} - 1:1 Dust-Filter Stencils (Page 2 of 3: Upper Walls & Rear Plate)", size=11.0, bold=True)
    p2.calibration_bar(14.0, 253.0)
    p2.rect_stencil(16.0, 168.0, ul_w, u_h, "#3 Upper Left GPU Wall (04a)", f"Top-loading slot ({p.upper_left_slats} slats)")
    p2.rect_stencil(16.0, 80.0, ur_w, u_h, "#4 Upper Right Wall (04a)", f"Top-loading slot ({p.upper_right_slats} slats)")
    p2.rect_stencil(16.0, 34.0, rear_w, rear_h, "#2 Rear Compute Plate (03)", "Seated in inside recess (tape/glue)")

    # Page 3: #5 Lower Left (140.0 x 109.0) + #6 Front-Right (34.0 x 109.0) + #7 Lower Right (148.0 x 80.5)
    p3 = Page(3)
    p3.text(14.0, 266.0, f"{p.project_name} - 1:1 Dust-Filter Stencils (Page 3 of 3: Lower Base)", size=11.0, bold=True)
    p3.calibration_bar(14.0, 253.0)
    p3.rect_stencil(16.0, 134.0, ll_w, ll_h, "#5 Lower Left HDD Wall (01)", f"Top-loading slot ({p.lower_left_slats} slats)")
    p3.rect_stencil(168.0, 134.0, lf_w, lf_h, "#6 Front-R", f"PSU ({p.lower_front_slats}x)", compact=True)
    p3.rect_stencil(16.0, 36.0, lr_w, lr_h, "#7 Lower Right PSU Wall (01)", f"Top-loading slot ({p.lower_right_slats} slats)")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(build_pdf([p1, p2, p3]))
    print(f"Wrote 1:1 dust-filter stencils PDF: {args.out} ({args.out.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
