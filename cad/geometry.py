# SPDX-License-Identifier: MIT
"""Analytical CadQuery / OpenCASCADE B-Rep enclosure builders, mesh helpers, and full audit."""
from __future__ import annotations

from dataclasses import dataclass
import math
import cadquery as cq
from OCP.BRepCheck import BRepCheck_Analyzer

from .params import Params


def rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    """Convert normalized (0..1) RGB tuple into canonical lowercase #rrggbb string."""
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(c * 255))) for c in rgb))


@dataclass(frozen=True)
class PartSpec:
    name: str
    shape: cq.Shape
    color_rgb: tuple[float, float, float]
    material: str
    qty: int
    notes: str

    @property
    def color_hex(self) -> str:
        return rgb_to_hex(self.color_rgb)


# Single canonical exploded-view offsets (mm) shared by interactive viewer and Blender renders
EXPLODED_OFFSETS: dict[str, tuple[float, float, float]] = {
    "07a_Feet_x4_TPU": (0.0, 0.0, -35.0),
    "07b_HDDRails_x2_TPU": (0.0, 0.0, -10.0),
    "HW_SilverStone_FS304_12G": (0.0, -75.0, 0.0),
    "08_RearFanFilterOverlay": (0.0, 48.0, 0.0),
    "HW_HDPLEX_250W_GaN": (48.0, 0.0, 0.0),
    "06_PSUClamp": (48.0, 0.0, 30.0),
    "HW_IEC_C14_Inlet": (0.0, 48.0, 0.0),
    "02_MidPlane": (0.0, 0.0, 45.0),
    "HW_Gigabyte_B550I_Motherboard": (0.0, 0.0, 88.0),
    "HW_Noctua_NH_L9a_AM4": (0.0, 0.0, 120.0),
    "HW_GPU_LowProfile": (-38.0, 0.0, 98.0),
    "04a_UpperWallFrame": (0.0, 0.0, 130.0),
    "04b_LightGuide": (0.0, 0.0, 130.0),
    "HW_LCD_2004A_I2C": (0.0, -45.0, 130.0),
    "HW_RP2040_Zero": (0.0, -30.0, 130.0),
    "HW_Illuminated_Switches": (0.0, -45.0, 130.0),
    "03_RearComputePlate": (0.0, 72.0, 130.0),
    "09_WiFiHolePlug_TPU": (0.0, 36.0, 88.0),
    "05_TopLid": (0.0, 0.0, 200.0),
}


def bboxes_overlap(b1: cq.BoundBox, b2: cq.BoundBox, pad: float = 0.0) -> bool:
    """Return True iff two OpenCASCADE bounding boxes overlap (optionally padded by `pad` mm)."""
    return not (
        b1.xmax + pad <= b2.xmin or b2.xmax + pad <= b1.xmin
        or b1.ymax + pad <= b2.ymin or b2.ymax + pad <= b1.ymin
        or b1.zmax + pad <= b2.zmin or b2.zmax + pad <= b1.zmin
    )


def tessellate_welded(
    shape: cq.Shape, tol: float, ang_tol: float
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    """Tessellate a B-Rep solid and weld coincident vertices for watertight manifold seams."""
    raw_verts, raw_tris = shape.tessellate(tol, ang_tol)
    vmap: dict[tuple[int, int, int], int] = {}
    verts: list[tuple[float, float, float]] = []
    remap: list[int] = []
    for v in raw_verts:
        key = (round(v.x * 1e5), round(v.y * 1e5), round(v.z * 1e5))
        idx = vmap.get(key)
        if idx is None:
            idx = len(verts)
            vmap[key] = idx
            verts.append((v.x, v.y, v.z))
        remap.append(idx)

    tris: list[tuple[int, int, int]] = []
    for a, b, c in raw_tris:
        ra, rb, rc = remap[a], remap[b], remap[c]
        if ra != rb and rb != rc and rc != ra:
            tris.append((ra, rb, rc))
    return verts, tris


# --- B-Rep Solid Primitives ---
def box(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float) -> cq.Solid:
    return cq.Solid.makeBox(dx, dy, dz, cq.Vector(x0, y0, z0))


def rbox(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float, r: float = 4.0) -> cq.Shape:
    return (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .moveTo(x0 + dx / 2.0, y0 + dy / 2.0)
        .rect(dx, dy)
        .extrude(dz)
        .edges("|Z")
        .fillet(r)
        .val()
    )


def cyl_z(cx: float, cy: float, z0: float, d: float, h: float) -> cq.Solid:
    return cq.Solid.makeCylinder(d / 2.0, h, cq.Vector(cx, cy, z0), cq.Vector(0, 0, 1))


def cyl_y(cx: float, y0: float, cz: float, d: float, h: float) -> cq.Solid:
    return cq.Solid.makeCylinder(d / 2.0, h, cq.Vector(cx, y0, cz), cq.Vector(0, 1, 0))


def cyl_x(x0: float, cy: float, cz: float, d: float, h: float) -> cq.Solid:
    return cq.Solid.makeCylinder(d / 2.0, h, cq.Vector(x0, cy, cz), cq.Vector(1, 0, 0))


def cone_z(cx: float, cy: float, z0: float, d1: float, d2: float, h: float) -> cq.Solid:
    return cq.Solid.makeCone(d1 / 2.0, d2 / 2.0, h, cq.Vector(cx, cy, z0), cq.Vector(0, 0, 1))


def cone_y(cx: float, y0: float, cz: float, d1: float, d2: float, h: float) -> cq.Solid:
    return cq.Solid.makeCone(d1 / 2.0, d2 / 2.0, h, cq.Vector(cx, y0, cz), cq.Vector(0, 1, 0))


def vslot_y_solid(cx: float, y0: float, cz: float, w: float, h: float, depth: float) -> cq.Shape:
    """45-degree self-supporting pointed vertical slot extruded along +Y."""
    r = w / 2.0
    pts = [
        (cx, cz - h / 2.0),
        (cx + r, cz - h / 2.0 + r),
        (cx + r, cz + h / 2.0 - r),
        (cx, cz + h / 2.0),
        (cx - r, cz + h / 2.0 - r),
        (cx - r, cz - h / 2.0 + r),
    ]
    return cq.Workplane("XZ").workplane(offset=-y0).polyline(pts).close().extrude(-depth).val()


def vslot_x_solid(x0: float, cy: float, cz: float, w: float, h: float, depth: float) -> cq.Shape:
    """45-degree self-supporting pointed vertical slot extruded along +X."""
    r = w / 2.0
    pts = [
        (cy, cz - h / 2.0),
        (cy + r, cz - h / 2.0 + r),
        (cy + r, cz + h / 2.0 - r),
        (cy, cz + h / 2.0),
        (cy - r, cz + h / 2.0 - r),
        (cy - r, cz - h / 2.0 + r),
    ]
    return cq.Workplane("YZ").workplane(offset=x0).polyline(pts).close().extrude(depth).val()


def slot_z_solid(cx: float, cy: float, z0: float, w: float, length: float, depth: float) -> cq.Shape:
    """45-degree pointed slot extruded along +Z."""
    r = w / 2.0
    pts = [
        (cx, cy - length / 2.0),
        (cx + r, cy - length / 2.0 + r),
        (cx + r, cy + length / 2.0 - r),
        (cx, cy + length / 2.0),
        (cx - r, cy + length / 2.0 - r),
        (cx - r, cy - length / 2.0 + r),
    ]
    return cq.Workplane("XY").workplane(offset=z0).polyline(pts).close().extrude(depth).val()


def fuse_all(solids: list[cq.Shape]) -> cq.Shape:
    acc = solids[0]
    for s in solids[1:]:
        acc = acc.fuse(s)
    return acc


def cut_all(base: cq.Shape, cutters: list[cq.Shape]) -> cq.Shape:
    acc = base
    for c in cutters:
        acc = acc.cut(c)
    return acc


def sloped_block_x(
    x0: float, y0: float, z0: float, dx: float, dy: float, h_top: float, h_ramp: float, wall_on_left: bool = True
) -> cq.Shape:
    """Block with 45-degree self-supporting underside ramp toward left or right wall."""
    if wall_on_left:
        pts = [(x0, z0), (x0 + dx, z0 + h_ramp), (x0 + dx, z0 + h_ramp + h_top), (x0, z0 + h_ramp + h_top)]
    else:
        pts = [(x0 + dx, z0), (x0 + dx, z0 + h_ramp + h_top), (x0, z0 + h_ramp + h_top), (x0, z0 + h_ramp)]
    return cq.Workplane("XZ").workplane(offset=-y0).polyline(pts).close().extrude(-dy).val()


def sloped_block_y(
    x0: float, y0: float, z0: float, dx: float, dy: float, h_top: float, h_ramp: float, wall_on_front: bool = True
) -> cq.Shape:
    """Block with 45-degree self-supporting underside ramp toward front or rear wall."""
    if wall_on_front:
        pts = [(y0, z0), (y0 + dy, z0 + h_ramp), (y0 + dy, z0 + h_ramp + h_top), (y0, z0 + h_ramp + h_top)]
    else:
        pts = [(y0 + dy, z0), (y0 + dy, z0 + h_ramp + h_top), (y0, z0 + h_ramp + h_top), (y0, z0 + h_ramp)]
    return cq.Workplane("YZ").workplane(offset=x0).polyline(pts).close().extrude(dx).val()


def pocket_on_x_wall(
    wall_x: float,
    inward_dir: int,
    y_min: float,
    y_max: float,
    z_bot: float,
    z_top: float,
    rail_w: float,
    slot_d: float,
    lip_t: float,
) -> cq.Shape:
    """Top-loading vertical U-channel mesh filter pocket on Left (+1) or Right (-1) inner wall."""
    depth = slot_d + lip_t
    x0 = wall_x if inward_dir > 0 else (wall_x - depth)
    x_lip = (wall_x + slot_d) if inward_dir > 0 else (wall_x - depth)
    shelf_h = 2.0
    return fuse_all([
        sloped_block_x(x0, y_min, z_bot - depth, depth, y_max - y_min, shelf_h, depth, wall_on_left=inward_dir > 0),
        box(x0, y_min, z_bot + shelf_h, depth, rail_w, z_top - (z_bot + shelf_h)),
        box(x0, y_max - rail_w, z_bot + shelf_h, depth, rail_w, z_top - (z_bot + shelf_h)),
        box(x_lip, y_min + rail_w, z_bot + shelf_h, lip_t, rail_w, z_top - (z_bot + shelf_h)),
        box(x_lip, y_max - 2.0 * rail_w, z_bot + shelf_h, lip_t, rail_w, z_top - (z_bot + shelf_h)),
    ])


def pocket_on_y_wall_topload(
    wall_y: float,
    inward_dir: int,
    x_min: float,
    x_max: float,
    z_bot: float,
    z_top: float,
    rail_w: float,
    slot_d: float,
    lip_t: float,
) -> cq.Shape:
    """Top-loading vertical U-channel mesh filter pocket on Front (+1) or Rear (-1) inner wall."""
    depth = slot_d + lip_t
    y0 = wall_y if inward_dir > 0 else (wall_y - depth)
    y_lip = (wall_y + slot_d) if inward_dir > 0 else (wall_y - depth)
    shelf_h = 2.0
    return fuse_all([
        sloped_block_y(x_min, y0, z_bot - depth, x_max - x_min, depth, shelf_h, depth, wall_on_front=inward_dir > 0),
        box(x_min, y0, z_bot + shelf_h, rail_w, depth, z_top - (z_bot + shelf_h)),
        box(x_max - rail_w, y0, z_bot + shelf_h, rail_w, depth, z_top - (z_bot + shelf_h)),
        box(x_min + rail_w, y_lip, z_bot + shelf_h, rail_w, lip_t, z_top - (z_bot + shelf_h)),
        box(x_max - 2.0 * rail_w, y_lip, z_bot + shelf_h, rail_w, lip_t, z_top - (z_bot + shelf_h)),
    ])


# ============================================================
# ENCLOSURE B-REP PARTS
# ============================================================

def build_p1_lower_base(p: Params) -> cq.Shape:
    h = p.wall + p.lower_h
    body = rbox(0, 0, 0, p.outer_w, p.outer_d, h, r=p.corner_r)

    cav = box(p.ix0, p.iy0, p.iz0, p.in_w, p.in_d, p.lower_h + 1.0)
    keep_fl = box(p.ix0, 0.0, p.iz0, p.left_col_w - p.ix0, 16.0, p.lower_h + 1.0)
    cav = cav.cut(keep_fl)

    cutters = [
        cav,
        cyl_z(p.left_col_w / 2.0, 8.0, p.deck_z - 15.0, p.m3_pilot_d, 17.0),
        box(p.cage_x - 0.5, -1.0, p.cage_z - 0.5, p.cage_w + 1.0, p.wall + 2.0, p.lower_h + 2.0),
        box(p.fan_x - 0.5, p.outer_d - p.wall - 1.0, p.fan_z - 0.5, p.fan_w + 1.0, p.wall + 2.0, p.fan_h + 1.0),
        box(
            p.iec_cx - p.iec_cutout_w / 2.0,
            p.outer_d - p.wall - 1.0,
            p.iec_cz - p.iec_cutout_h / 2.0,
            p.iec_cutout_w,
            p.wall + 2.0,
            p.iec_cutout_h,
        ),
        cyl_y(p.iec_cx - p.iec_hole_pitch / 2.0, p.outer_d - p.wall - 1.0, p.iec_cz, p.m3_pilot_d, p.wall + 2.0),
        cyl_y(p.iec_cx + p.iec_hole_pitch / 2.0, p.outer_d - p.wall - 1.0, p.iec_cz, p.m3_pilot_d, p.wall + 2.0),
    ]
    for i in range(p.lower_front_slats):
        cx = p.iec_cx + (i - (p.lower_front_slats - 1) / 2.0) * p.slat_pitch
        cutters.append(vslot_y_solid(cx, -1.0, p.iz0 + p.lower_h / 2.0, p.slat_w, 92.0, p.wall + 2.0))
    for i in range(p.lower_left_slats):
        cutters.append(vslot_x_solid(-1.0, 21.0 + i * p.slat_pitch, p.iz0 + p.lower_h / 2.0, p.slat_w, 92.0, p.wall + 2.0))
    for i in range(p.lower_right_slats):
        cutters.append(vslot_x_solid(p.outer_w - p.wall - 1.0, 21.0 + i * p.slat_pitch, 81.5, p.slat_w, 64.0, p.wall + 2.0))
    for sy in p.floor_slots_y:
        cutters.append(box(p.psu_x + 6.0, sy, -1.0, p.psu_w - 12.0, p.floor_slot_dy, p.wall + 2.0))
    for fx in (p.foot_inset, p.outer_w - p.foot_inset):
        for fy in (p.foot_inset, p.outer_d - p.foot_inset):
            cutters.append(cyl_z(fx, fy, -1.0, p.m3_pilot_d, p.wall + 2.0))

    shell = cut_all(body, cutters)

    rear_cable_notch = box(
        p.div_x - 1.0,
        p.cage_body_end_y + 1.0,
        p.deck_z - p.cable_notch_h,
        p.divider_t + 2.0,
        (p.iy0 + p.in_d) - (p.cage_body_end_y + 1.0) + 0.5,
        p.cable_notch_h + 2.0,
    )
    hdd_bolt_hole = cyl_x(
        p.div_x - 1.0,
        p.cage_body_end_y - p.hdd_bolt_from_rear,
        (p.cage_z + p.cage_h) - p.hdd_bolt_from_top,
        p.m3_clear_d,
        p.divider_t + 2.0,
    )
    unified_rl_ear = sloped_block_x(
        p.ix0, p.cage_body_end_y, p.deck_z - 28.0, 13.0, (p.iy0 + p.in_d) - p.cage_body_end_y, 15.0, 13.0, wall_on_left=True
    ).cut(cyl_z(p.ix0 + 6.5, p.iy0 + p.in_d - 6.5, p.deck_z - 14.0, p.m5_pilot_d, 16.0))

    ll_y0, ll_y1, ll_z0 = p.fp_lower_left
    lf_x0, lf_x1, lf_z0 = p.fp_lower_front
    lr_y0, lr_y1, lr_z0 = p.fp_lower_right

    adds = [
        box(p.ix0, 16.0, p.iz0, p.left_col_w - p.ix0, p.cage_body_end_y - 16.0, 8.0),
        cut_all(
            box(p.div_x, p.iy0, p.iz0, p.divider_t, p.in_d, p.lower_h),
            [
                box(p.div_x - 1.0, 22.0, p.iz0 + 16.0, p.divider_t + 2.0, 56.0, 76.0),
                box(p.div_x - 1.0, 88.0, p.iz0 + 16.0, p.divider_t + 2.0, 56.0, 76.0),
                rear_cable_notch,
                hdd_bolt_hole,
            ],
        ),
        unified_rl_ear,
        box(p.ix0, p.cage_body_end_y, p.iz0, 13.0, (p.iy0 + p.in_d) - p.cage_body_end_y, 18.0),
        box(p.div_x - 6.0, p.cage_body_end_y, p.iz0, 6.2, 6.0, 18.0),
        sloped_block_x(p.div_x - 6.0, p.cage_body_end_y, (p.deck_z - p.cable_notch_h) - 22.0, 6.2, 6.0, 16.0, 6.2, wall_on_left=False),
        box(p.psu_x - 0.5, 8.7, p.iz0, p.psu_w + 1.0, 8.0, 4.0),
        box(p.psu_x - 0.5, 161.5, p.iz0, p.psu_w + 1.0, 9.0, 4.0),
        box(p.div_x + p.divider_t, 8.7, p.iz0, 2.2, 12.0, 7.0),
        box(p.div_x + p.divider_t, 158.5, p.iz0, 2.2, 12.0, 7.0),
        box(182.0, p.iy0, p.iz0, 16.0, 2.8, 7.0),
        box(174.0, p.psu_y + p.psu_d + 0.4, p.iz0, 12.0, 6.0, 7.0),
        box(p.div_x, 110.0, p.iz0, 6.0, 16.0, 29.0).cut(cyl_z(p.div_x + 3.0, 118.0, p.iz0 + 17.0, p.m3_pilot_d, 14.0)),
        box(p.outer_w - p.wall - 6.0, 110.0, p.iz0, 6.0, 16.0, 29.0).cut(
            cyl_z(p.outer_w - p.wall - 3.0, 118.0, p.iz0 + 17.0, p.m3_pilot_d, 14.0)
        ),
        pocket_on_x_wall(p.ix0, +1, ll_y0, ll_y1, ll_z0, p.deck_z - 1.0, p.fp_lower_side_rail, p.fp_slot_d, p.fp_lip_t),
        pocket_on_y_wall_topload(p.iy0, +1, lf_x0, lf_x1, lf_z0, p.deck_z - 1.0, p.fp_lower_front_rail, p.fp_slot_d, p.fp_lip_t),
        pocket_on_x_wall(p.outer_w - p.wall, -1, lr_y0, lr_y1, lr_z0, p.deck_z - 1.0, p.fp_lower_side_rail, p.fp_slot_d, p.fp_lip_t),
    ]
    for px, py, left_ramp in [
        (p.div_x, p.iy0, True),
        (p.ix0 + p.in_w - 13.0, p.iy0, False),
        (p.ix0 + p.in_w - 13.0, p.iy0 + p.in_d - 13.0, False),
    ]:
        pil = sloped_block_x(px, py, p.deck_z - 28.0, 13.0, 13.0, 15.0, 13.0, wall_on_left=left_ramp)
        pil = pil.cut(cyl_z(px + 6.5, py + 6.5, p.deck_z - 14.0, p.m5_pilot_d, 16.0))
        adds.append(pil)

    return fuse_all([shell] + adds)


def build_p2_midplane(p: Params) -> cq.Shape:
    deck = rbox(0, 0, p.deck_z, p.outer_w, p.outer_d, p.deck_t, r=p.corner_r)
    cutters = [
        rbox(p.mb_x + p.mb_w + 2.0, p.psu_y + 12.0, p.deck_z - 1.0, 24.0, 143.0, p.deck_t + 2.0, r=4.0),
        rbox(p.mb_x + 42.0, p.mb_y + 30.0, p.deck_z - 1.0, 114.0, 88.0, p.deck_t + 2.0, r=6.0),
        box(p.gpu_slot_x - 9.0, p.gpu_bracket_y_outer - 2.5, p.deck_z - 1.0, 5.5, 3.0, p.deck_t + 2.0),
        cyl_z(p.left_col_w / 2.0, 8.0, p.deck_z - 1.0, p.m3_clear_d, p.deck_t + 2.0),
        cyl_z(p.left_col_w / 2.0, 8.0, p.deck_z + p.deck_t - 3.2, 5.8, 4.0),
    ]
    for px, py in [
        (p.div_x + 6.5, p.iy0 + 6.5),
        (p.ix0 + p.in_w - 6.5, p.iy0 + 6.5),
        (p.ix0 + 6.5, p.iy0 + p.in_d - 6.5),
        (p.ix0 + p.in_w - 6.5, p.iy0 + p.in_d - 6.5),
    ]:
        cutters.append(cyl_z(px, py, p.deck_z - 1.0, p.m5_clear_d, p.deck_t + 2.0))
    for ux, uy in p.upper_tab_holes:
        cutters.append(cyl_z(ux, uy, p.deck_z + 1.0, p.m3_pilot_d, p.deck_t))

    deck = cut_all(deck, cutters)
    standoffs = []
    for hx, hy in p.itx_holes:
        st = cyl_z(p.mb_x + hx, p.mb_y + hy, p.upper_z0, p.mb_standoff_d, p.mb_standoff_h).cut(
            cyl_z(p.mb_x + hx, p.mb_y + hy, p.upper_z0 - 0.5, p.m3_pilot_d, p.mb_standoff_h + 1.0)
        )
        standoffs.append(st)
    deck = cut_all(deck, [cyl_z(p.mb_x + hx, p.mb_y + hy, p.upper_z0 - 0.5, p.m3_pilot_d, 1.0) for hx, hy in p.itx_holes])
    return fuse_all([deck] + standoffs)


def build_p3_rear_compute_plate(p: Params) -> cq.Shape:
    z_pcb_top = p.mb_z + p.mb_t
    z_gpu_tab_top = z_pcb_top + p.gpu_bracket_h
    z_boss_bot = z_gpu_tab_top + 0.5
    z_plate_top = p.upper_z0 + p.upper_h - 0.4
    skirt_t = p.rp_skirt_t

    fp_x0, fp_x1, fp_z0, fp_z1 = p.rp_filter_rect
    cav_x0, cav_x1 = fp_x0 + p.fp_rail_w, fp_x1 - p.fp_rail_w
    cav_z0, cav_z1 = fp_z0 + p.fp_rail_w, fp_z1 - p.fp_rail_w

    mr_x0, mr_x1, mr_z0, mr_z1 = p.rp_mobo_relief
    mw_x0, mw_x1, mw_z0, mw_z1 = p.rp_mobo_window
    gc_x0, gc_x1 = p.rp_gpu_cutout_x

    gpu_boss_top = box(p.rp_gpu_boss_x0, p.outer_d, z_boss_bot, p.rp_gpu_boss_w, p.rp_gpu_boss_dy, z_plate_top - z_boss_bot)
    solid = fuse_all([
        box(p.ix0 + 2.3, p.outer_d - p.wall, p.upper_z0 + 0.1, p.in_w - 4.6, p.wall, p.upper_h - 0.5),
        gpu_boss_top,
    ])

    cutters = [
        box(cav_x0, p.outer_d - p.wall - 0.5, cav_z0, cav_x1 - cav_x0, p.fp_depth + 0.5, cav_z1 - cav_z0),
        box(mr_x0, p.outer_d - p.wall - 0.5, mr_z0, mr_x1 - mr_x0, (p.wall - skirt_t) + 0.5, mr_z1 - mr_z0),
        box(gc_x0, p.outer_d - p.wall - 0.5, p.rp_gpu_relief_z0, gc_x1 - gc_x0, (p.wall - skirt_t) + 0.5, z_boss_bot - p.rp_gpu_relief_z0),
        box(
            p.rp_gpu_ear_slot_x0,
            p.outer_d - p.wall - 1.0,
            z_boss_bot - p.rp_gpu_ear_slot_h,
            gc_x0 - p.rp_gpu_ear_slot_x0 + 0.5,
            p.wall + 2.0,
            p.rp_gpu_ear_slot_h,
        ),
        box(mw_x0, p.outer_d - skirt_t - 0.05, mw_z0, mw_x1 - mw_x0, skirt_t + 1.0, mw_z1 - mw_z0),
        box(
            gc_x0,
            p.outer_d - skirt_t - 0.05,
            p.rp_gpu_relief_z0 + p.rp_gpu_skirt_h,
            gc_x1 - gc_x0,
            skirt_t + 1.0,
            z_boss_bot - (p.rp_gpu_relief_z0 + p.rp_gpu_skirt_h),
        ),
        cyl_z(p.rp_gpu_pilot_x, p.outer_d + p.rp_gpu_pilot_y_from_rear, z_boss_bot - 0.5, p.m3_pilot_d, 10.0),
        cyl_y(p.ix0 + 5.0, p.outer_d - p.wall - 1.0, p.upper_z0 + 21.0, p.m3_clear_d, p.wall + 2.0),
        cyl_y(p.ix0 + 5.0, p.outer_d - p.wall - 1.0, p.upper_z0 + 76.0, p.m3_clear_d, p.wall + 2.0),
        cyl_y(p.ix0 + p.in_w - 7.0, p.outer_d - p.wall - 1.0, p.upper_z0 + 21.0, p.m3_clear_d, p.wall + 2.0),
        cyl_y(p.ix0 + p.in_w - 7.0, p.outer_d - p.wall - 1.0, p.upper_z0 + 76.0, p.m3_clear_d, p.wall + 2.0),
    ]
    for i in range(p.rear_slats):
        sx = 42.0 + i * p.slat_pitch
        cutters.append(vslot_y_solid(sx, p.outer_d - p.wall + p.fp_depth + 0.5, z_pcb_top + 65.0, p.slat_w, 28.0, p.wall))
        cutters.append(box(sx - p.slat_w / 2.0, p.outer_d - p.wall + p.fp_depth - 0.1, cav_z0, p.slat_w, 0.65, cav_z1 - cav_z0))
    return cut_all(solid, cutters)


def build_p4_upper_wall_frame_mmu(p: Params) -> tuple[cq.Shape, cq.Shape]:
    p4b_lightguide = fuse_all([
        box(p.lg_x0, 0.0, p.lg_z_bot, p.lg_w, p.lg_main_d, p.lg_z_top - p.lg_z_bot),
        box(p.lg_x0, p.lg_interlock_y0, p.lg_z_top, p.lg_w, p.lg_interlock_dy, p.lg_interlock_dz),
        box(p.lg_x0, p.lg_main_d, p.lg_z_bot, p.lg_w, p.lg_lip_d, p.lg_z_lip_top - p.lg_z_bot),
    ])

    m5_cav_fc = cyl_z(p.div_x + 6.5, p.iy0 + 6.5, p.upper_z0 - 0.5, 12.6, 6.0)
    lg_underlay_pccf = box(
        p.lg_x0, p.iy0, p.upper_z0 + 0.1, p.lg_w, (p.lg_main_d + p.lg_lip_d) - p.iy0, p.lg_z_bot - (p.upper_z0 + 0.1)
    ).cut(m5_cav_fc)

    outer = rbox(0, 0, p.upper_z0 + 0.1, p.outer_w, p.outer_d, p.upper_h - 0.1, r=p.corner_r)
    cav = box(p.ix0, p.iy0, p.upper_z0 - 1.0, p.in_w, p.in_d, p.upper_h + 2.0)
    keeps = [
        box(p.ix0, 9.0, p.upper_z0 + 0.1, 14.0, 12.0, 4.0),
        box(197.0, p.iy0, p.upper_z0 + 0.1, 14.0, 13.0, 4.0),
        box(p.ix0, 166.5, p.upper_z0 + 0.1, 14.0, 12.0, 4.0),
        box(210.0, 166.5, p.upper_z0 + 0.1, 14.0, 12.0, 4.0),
    ]
    cav = cut_all(cav, keeps)

    cutters = [
        cav,
        box(p.ix0 + 2.0, p.outer_d - p.wall - 1.0, p.upper_z0 - 1.0, p.in_w - 4.0, p.wall + 2.0, p.upper_h + 2.0),
        box(
            p.lcd_cx - (p.lcd_bezel_w + 0.6) / 2.0,
            -1.0,
            p.lcd_cz - (p.lcd_bezel_h + 0.6) / 2.0,
            p.lcd_bezel_w + 0.6,
            p.wall + 2.0,
            p.lcd_bezel_h + 0.6,
        ),
        cyl_y(p.btn12_cx, -1.0, p.btn12_cz, p.btn12_hole_d, p.wall + 2.0),
        cyl_y(p.btn16_cx, -1.0, p.btn16_cz, p.btn16_hole_d, p.wall + 2.0),
        p4b_lightguide,
        m5_cav_fc,
    ]
    for i in range(p.upper_left_slats):
        cutters.append(vslot_x_solid(-1.0, 21.0 + i * p.slat_pitch, 187.0, p.slat_w, 68.0, p.wall + 2.0))
    for i in range(p.upper_right_slats):
        cutters.append(vslot_x_solid(p.outer_w - p.wall - 1.0, 21.0 + i * p.slat_pitch, 187.0, p.slat_w, 68.0, p.wall + 2.0))
    for bx, by in p.upper_tab_holes:
        cutters.append(cyl_z(bx, by, p.upper_z0 - 1.0, p.m3_clear_d, 6.0))

    frame = cut_all(outer, cutters)

    rl_col = sloped_block_x(p.ix0, 187.2, 143.0, 8.5, 7.8, (p.lid_z - 143.0) - 8.5, 8.5, wall_on_left=True)
    rl_col = cut_all(rl_col, [
        cyl_z(p.ix0 + 5.0, p.iy0 + p.in_d - 4.0, p.lid_z - 9.0, p.m3_pilot_d, 10.0),
        cyl_y(p.ix0 + 5.0, 188.0, p.upper_z0 + 21.0, p.m3_pilot_d, 8.0),
        cyl_y(p.ix0 + 5.0, 188.0, p.upper_z0 + 76.0, p.m3_pilot_d, 8.0),
    ])
    rr_col = sloped_block_x(p.ix0 + p.in_w - 10.0, 185.5, 143.0, 10.0, 9.5, (p.lid_z - 143.0) - 10.0, 10.0, wall_on_left=False)
    rr_col = cut_all(rr_col, [
        cyl_z(p.ix0 + p.in_w - 5.0, p.iy0 + p.in_d - 4.0, p.lid_z - 9.0, p.m3_pilot_d, 10.0),
        cyl_y(p.ix0 + p.in_w - 7.0, 186.5, p.upper_z0 + 21.0, p.m3_pilot_d, 9.5),
        cyl_y(p.ix0 + p.in_w - 7.0, 186.5, p.upper_z0 + 76.0, p.m3_pilot_d, 9.5),
    ])
    fl_boss = sloped_block_y(p.ix0, p.iy0, p.lid_z - 18.0, 10.0, 8.0, 10.0, 8.0, wall_on_front=True).cut(
        cyl_z(p.ix0 + 5.0, p.iy0 + 4.0, p.lid_z - 9.0, p.m3_pilot_d, 10.0)
    )
    fr_boss = sloped_block_y(p.ix0 + p.in_w - 10.0, p.iy0, p.lid_z - 18.0, 10.0, 8.0, 10.0, 8.0, wall_on_front=True).cut(
        cyl_z(p.ix0 + p.in_w - 5.0, p.iy0 + 4.0, p.lid_z - 9.0, p.m3_pilot_d, 10.0)
    )

    ul_y0, ul_y1 = p.fp_upper_left_y
    ur_y0, ur_y1 = p.fp_upper_right_y
    uz0, uz1 = p.fp_upper_z

    adds = [
        frame,
        lg_underlay_pccf,
        rl_col,
        rr_col,
        fl_boss,
        fr_boss,
        pocket_on_x_wall(p.ix0, +1, ul_y0, ul_y1, uz0, uz1, p.fp_upper_side_rail, p.fp_slot_d, p.fp_lip_t),
        pocket_on_x_wall(p.outer_w - p.wall, -1, ur_y0, ur_y1, uz0, uz1, p.fp_upper_side_rail, p.fp_slot_d, p.fp_lip_t),
    ]
    boss_len = p.lcd_pcb_y - p.wall - 0.1
    for dx in (-p.lcd_hole_dx, p.lcd_hole_dx):
        for dz in (-p.lcd_hole_dz, p.lcd_hole_dz):
            cx, cz = p.lcd_cx + dx, p.lcd_cz + dz
            gusset = sloped_block_y(cx - 2.5, p.iy0, cz - 3.5 - boss_len, 5.0, boss_len, 3.5, boss_len, wall_on_front=True)
            b = cyl_y(cx, p.iy0, cz, 7.0, boss_len).fuse(gusset).cut(cyl_y(cx, p.iy0 + 0.5, cz, p.m3_pilot_d, boss_len))
            adds.append(b)

    rp_slot = p.rp_t + 0.7
    rp_depth = rp_slot + 2.2
    rp_pocket = fuse_all([
        box(p.rp_x - 2.5, p.iy0, p.lg_z_top, p.rp_l + 5.0, rp_depth, p.rp_z - p.lg_z_top),
        box(p.rp_x - 2.5, p.iy0, p.rp_z - 0.2, 2.2, rp_depth, p.rp_h + 1.2),
        box(p.rp_x - 2.5, p.iy0 + rp_slot, p.rp_z - 0.2, p.rp_l + 5.0, 2.2, p.rp_h + 1.2),
        box(p.rp_x + p.rp_l + 0.3, p.iy0, p.rp_z - 0.2, 2.2, rp_depth, 3.7),
    ])
    adds.append(rp_pocket)
    return fuse_all(adds), p4b_lightguide


def build_p5_top_lid(p: Params) -> cq.Shape:
    fp_x0, fp_x1, fp_y0, fp_y1 = p.fp_top_rect
    fp_outer = box(fp_x0, fp_y0, p.lid_z + 0.1 - p.fp_depth, fp_x1 - fp_x0, fp_y1 - fp_y0, p.fp_depth)
    fp_inner = box(
        fp_x0 + p.fp_rail_w,
        fp_y0 + p.fp_rail_w,
        p.lid_z + 0.1 - p.fp_depth - 0.5,
        (fp_x1 - fp_x0) - 2.0 * p.fp_rail_w,
        (fp_y1 - fp_y0) - 2.0 * p.fp_rail_w,
        p.fp_depth + 1.0,
    )
    fp_surround = fp_outer.cut(fp_inner)

    lid = fuse_all([
        rbox(0, 0, p.lid_z + 0.1, p.outer_w, p.outer_d, p.wall, r=p.corner_r),
        box(p.ix0 + 12.0, p.iy0 + 0.4, p.lid_z - 2.4, p.in_w - 24.0, 3.0, 2.5),
        box(p.ix0 + 12.0, p.iy0 + p.in_d - 3.4, p.lid_z - 2.4, p.in_w - 24.0, 3.0, 2.5),
        box(p.ix0 + 0.4, p.iy0 + 12.0, p.lid_z - 2.4, 3.0, p.in_d - 24.0, 2.5),
        box(p.ix0 + p.in_w - 3.4, p.iy0 + 12.0, p.lid_z - 2.4, 3.0, p.in_d - 24.0, 2.5),
        fp_surround,
    ])
    cutters = []
    for i in range(p.top_slats):
        cutters.append(slot_z_solid(26.0 + i * p.slat_pitch, p.mb_y + 78.0, p.lid_z - 1.0, p.slat_w, 144.0, p.wall + 2.0))
    lid_z_top = p.lid_z + 0.1 + p.wall
    cb_d = p.shcs_m3_cb_d
    cb_depth = p.shcs_m3_cb_depth
    bridge_step = p.shcs_bridge_step
    for tx in (p.ix0 + 5.0, p.ix0 + p.in_w - 5.0):
        for ty in (p.iy0 + 4.0, p.iy0 + p.in_d - 4.0):
            cutters.append(cyl_z(tx, ty, p.lid_z - 1.0, p.m3_clear_d, p.wall + 2.0))
            cutters.append(cyl_z(tx, ty, lid_z_top - cb_depth, cb_d, cb_depth + 0.2))
            cutters.append(cone_z(tx, ty, lid_z_top - p.shcs_m3_chamfer, cb_d, cb_d + 2.0 * (p.shcs_m3_chamfer + 0.10), p.shcs_m3_chamfer + 0.10))
            cutters.append(
                cyl_z(tx, ty, lid_z_top - cb_depth - bridge_step, cb_d, bridge_step + 0.05).intersect(
                    box(tx - p.m3_clear_d / 2.0, ty - cb_d / 2.0 - 0.5, lid_z_top - cb_depth - bridge_step, p.m3_clear_d, cb_d + 1.0, bridge_step + 0.05)
                )
            )
            cutters.append(
                box(tx - p.m3_clear_d / 2.0, ty - p.m3_clear_d / 2.0, lid_z_top - cb_depth - 2.0 * bridge_step, p.m3_clear_d, p.m3_clear_d, bridge_step + 0.05)
            )
    return cut_all(lid, cutters)


def build_p6_psu_clamp(p: Params) -> cq.Shape:
    z_top = p.psu_z + p.psu_h + 0.1
    bar = box(p.div_x, 111.0, z_top, (p.outer_w - p.wall) - p.div_x, 14.0, 5.0)
    return cut_all(bar, [
        cyl_z(p.div_x + 3.0, 118.0, z_top - 1.0, p.m3_clear_d, 7.0),
        cyl_z(p.outer_w - p.wall - 3.0, 118.0, z_top - 1.0, p.m3_clear_d, 7.0),
    ])


def build_p7_tpu_parts(p: Params) -> tuple[cq.Compound, cq.Compound]:
    feet = []
    for fx in (p.foot_inset, p.outer_w - p.foot_inset):
        for fy in (p.foot_inset, p.outer_d - p.foot_inset):
            f = cone_z(fx, fy, -p.foot_h, p.foot_bot_d, p.foot_top_d, p.foot_h)
            f = cut_all(f, [
                cyl_z(fx, fy, -p.foot_h - 0.5, p.m3_clear_d, p.foot_h + 1.0),
                cyl_z(fx, fy, -p.foot_h - 0.5, p.foot_pocket_d, p.foot_pocket_h + 0.5),
            ])
            feet.append(f)
    rails = [
        box(p.cage_x + 18.5, 14.0, p.iz0 + 0.05, 16.0, p.cage_body_end_y - 26.0, 1.9),
        box(p.cage_x + p.cage_w - 34.5, 14.0, p.iz0 + 0.05, 16.0, p.cage_body_end_y - 26.0, 1.9),
    ]
    return cq.Compound.makeCompound(feet), cq.Compound.makeCompound(rails)


def build_p8_rear_fan_overlay(p: Params) -> cq.Shape:
    y0 = p.outer_d + 0.1
    total_t = p.rfo_mesh_d + p.rfo_outer_t
    y_outer = y0 + total_t
    fan_cx = p.fan_x + p.fan_w / 2.0
    fan_cz = p.rfo_fan_cz
    pitch = p.rfo_pitch

    ov_x0 = p.fan_x - 0.5 - p.rfo_seam_overlap
    ov_x1 = p.fan_x + p.fan_w + 0.5 + p.rfo_seam_overlap
    ov_z0 = p.fan_z - 0.5 - p.rfo_seam_overlap
    ov_z1 = p.fan_z + p.fan_h + 0.5 + p.rfo_seam_overlap

    body = (
        cq.Workplane("XZ")
        .workplane(offset=-y0)
        .moveTo((ov_x0 + ov_x1) / 2.0, (ov_z0 + ov_z1) / 2.0)
        .rect(ov_x1 - ov_x0, ov_z1 - ov_z0)
        .extrude(-total_t)
        .edges("|Y")
        .fillet(p.rfo_corner_r)
        .val()
    )

    hw = p.rfo_mesh_hw
    ch = p.rfo_mesh_ch
    oct_pts = [
        (fan_cx - hw + ch, fan_cz - hw),
        (fan_cx + hw - ch, fan_cz - hw),
        (fan_cx + hw, fan_cz - hw + ch),
        (fan_cx + hw, fan_cz + hw - ch),
        (fan_cx + hw - ch, fan_cz + hw),
        (fan_cx - hw + ch, fan_cz + hw),
        (fan_cx - hw, fan_cz + hw - ch),
        (fan_cx - hw, fan_cz - hw + ch),
    ]
    mesh_pocket = (
        cq.Workplane("XZ")
        .workplane(offset=-(y0 - 0.2))
        .polyline(oct_pts)
        .close()
        .extrude(-(p.rfo_mesh_d + 0.2))
        .val()
    )

    cutters = [
        cyl_y(fan_cx, y0 - 0.5, fan_cz, p.rfo_exhaust_d, total_t + 1.0),
        mesh_pocket,
    ]
    for sx in (fan_cx - pitch / 2.0, fan_cx + pitch / 2.0):
        for sz in (fan_cz - pitch / 2.0, fan_cz + pitch / 2.0):
            cutters.append(cyl_y(sx, y0 - 0.5, sz, p.m25_clear_d, total_t + 1.0))
            cutters.append(cone_y(sx, y_outer - 1.05, sz, p.m25_clear_d, p.m25_csk_d, 0.95))
            cutters.append(cyl_y(sx, y_outer - 0.10, sz, p.m25_csk_d, 0.30))

    return cut_all(body, cutters)


def build_p9_wifi_plug_tpu(p: Params) -> cq.Shape:
    cx, cz = p.wp_cx, p.wp_cz
    pitch = p.wp_pitch
    y_out = p.wp_y_shield_out

    def fig8(y0: float, dy: float, lobe_d: float, waist_w: float) -> cq.Shape:
        return fuse_all([
            cyl_y(cx, y0, cz + pitch / 2.0, lobe_d, dy),
            cyl_y(cx, y0, cz - pitch / 2.0, lobe_d, dy),
            box(cx - waist_w / 2.0, y0, cz - pitch / 2.0, waist_w, dy, pitch),
        ])

    y_neck0 = y_out - p.wp_neck_len
    y_ramp0 = y_neck0 - p.wp_barb_ramp_len
    y_land0 = y_ramp0 - p.wp_barb_land_len + 0.02
    y_nose0 = y_land0 - p.wp_nose_len

    cap = fig8(y_out, p.wp_cap_t, p.wp_cap_lobe_d, p.wp_cap_waist_w)
    neck = fig8(y_neck0, p.wp_neck_len + 0.05, p.wp_neck_lobe_d, p.wp_neck_waist_w)
    barb_ramp = fuse_all([
        cone_y(cx, y_ramp0, cz + pitch / 2.0, p.wp_barb_lobe_d, p.wp_neck_lobe_d, p.wp_barb_ramp_len),
        cone_y(cx, y_ramp0, cz - pitch / 2.0, p.wp_barb_lobe_d, p.wp_neck_lobe_d, p.wp_barb_ramp_len),
        box(cx - p.wp_neck_waist_w / 2.0, y_ramp0, cz - pitch / 2.0, p.wp_neck_waist_w, p.wp_barb_ramp_len, pitch),
    ])
    barb_land = fig8(y_land0, p.wp_barb_land_len, p.wp_barb_lobe_d, p.wp_neck_waist_w)
    nose = fuse_all([
        cone_y(cx, y_nose0, cz + pitch / 2.0, p.wp_nose_tip_d, p.wp_barb_lobe_d, p.wp_nose_len),
        cone_y(cx, y_nose0, cz - pitch / 2.0, p.wp_nose_tip_d, p.wp_barb_lobe_d, p.wp_nose_len),
        box(cx - p.wp_neck_waist_w / 2.0, y_nose0, cz - pitch / 2.0, p.wp_neck_waist_w, p.wp_nose_len, pitch),
    ])

    solid = fuse_all([cap, neck, barb_ramp, barb_land, nose])
    cores = [
        cyl_y(cx, y_out - 5.2, cz + pitch / 2.0, p.wp_core_d, 5.0),
        cyl_y(cx, y_out - 5.2, cz - pitch / 2.0, p.wp_core_d, 5.0),
    ]
    return cut_all(solid, cores)


def build_enclosure_parts(p: Params) -> list[PartSpec]:
    """Build all 11 printed enclosure B-Rep solids."""
    p1 = build_p1_lower_base(p)
    p2 = build_p2_midplane(p)
    p3 = build_p3_rear_compute_plate(p)
    p4a, p4b = build_p4_upper_wall_frame_mmu(p)
    p5 = build_p5_top_lid(p)
    p6 = build_p6_psu_clamp(p)
    p7a_feet, p7b_rails = build_p7_tpu_parts(p)
    p8 = build_p8_rear_fan_overlay(p)
    p9 = build_p9_wifi_plug_tpu(p)

    return [
        PartSpec("01_LowerBase", p1, (0.17, 0.19, 0.22), "PC-CF", 1,
                 "Lower chassis housing 4-bay drive cage, PSU bay, IEC C14 inlet, and 3 top-loading dust filter pockets"),
        PartSpec("02_MidPlane", p2, (0.21, 0.28, 0.36), "PC-CF", 1,
                 "6 mm structural deck with integrated 8 mm Mini-ITX standoffs and cable chase"),
        PartSpec("03_RearComputePlate", p3, (0.72, 0.33, 0.14), "PC-CF", 1,
                 "Removable rear compute plate with 0.8 mm trim fascia, inside dust-filter recess, and external GPU L-bracket boss"),
        PartSpec("04a_UpperWallFrame", p4a, (0.24, 0.27, 0.31), "PC-CF", 1,
                 "Upper enclosure shell with LCD cutout, 12/16 mm switch holes, RP2040 shelf, and 2 side filter pockets"),
        PartSpec("04b_LightGuide", p4b, (0.40, 0.80, 1.00), "Clear PETG", 1,
                 "Uniform 148 mm Clear PETG light guide routing motherboard front-edge LEDs to front bezel"),
        PartSpec("05_TopLid", p5, (0.31, 0.34, 0.39), "PC-CF", 1,
                 "Vented top lid with flush DIN 912 M3 socket-head counterbores and underside dust-filter recess"),
        PartSpec("06_PSUClamp", p6, (0.71, 0.51, 0.16), "PC-CF", 1,
                 "Bolted top retention bar securing HDPLEX 250W GaN PSU"),
        PartSpec("07a_Feet_x4_TPU", p7a_feet, (0.10, 0.10, 0.11), "TPU 95A", 4,
                 "9 mm vibration-damping feet with 5 mm deep counterbores for self-tapping DIN 912 M3 x 8 mm bolts from below"),
        PartSpec("07b_HDDRails_x2_TPU", p7b_rails, (0.12, 0.12, 0.14), "TPU 95A", 1,
                 "2 mm acoustic decoupling rails under SilverStone FS304-12G drive cage"),
        PartSpec("08_RearFanFilterOverlay", p8, (0.18, 0.58, 0.64), "PC-CF", 1,
                 "1.3 mm seam cover + octagonal 0.4 mm dust-mesh pocket bolted with existing 4x M2.5 fan screws"),
        PartSpec("09_WiFiHolePlug_TPU", p9, (0.15, 0.16, 0.18), "TPU 95A", 1,
                 "Hollow snap-in figure-8 plug closing unused Wi-Fi SMA cutout in motherboard I/O shield"),
    ]


def orient_for_print(name: str, shape: cq.Shape) -> cq.Shape:
    """Orient a printable part flat in its exact build orientation at Z >= 0."""
    s = shape
    if name == "03_RearComputePlate":
        s = s.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 90)
    elif name in ("08_RearFanFilterOverlay", "09_WiFiHolePlug_TPU"):
        s = s.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), -90)
    elif name in ("05_TopLid", "07a_Foot_TPU"):
        s = s.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180)
    bb = s.BoundingBox()
    return s.translate(cq.Vector(-bb.xmin, -bb.ymin, -bb.zmin))


def run_brep_audit(p: Params, enclosure: list[PartSpec], hw_components: list) -> dict:
    """Run OpenCASCADE B-Rep validity, interference, keep-out, and slide-in audits against all 53 hardware pieces."""
    by_name = {item.name: item.shape for item in enclosure}
    hw_pieces: list[tuple[str, str, cq.Shape]] = [
        (comp.name, piece_name, shape)
        for comp in hw_components
        for piece_name, shape, _ in comp.pieces
    ]
    collisions = 0

    for comp_name, piece_name, hshape in hw_pieces:
        if hshape.Volume() <= 0 or not BRepCheck_Analyzer(hshape.wrapped).IsValid():
            raise RuntimeError(f"Invalid hardware B-Rep solid: {comp_name}/{piece_name}")

    for item in enclosure:
        if item.shape.Volume() <= 0:
            raise RuntimeError(f"Zero volume solid: {item.name}")
        if not BRepCheck_Analyzer(item.shape.wrapped).IsValid():
            raise RuntimeError(f"Invalid OpenCASCADE B-Rep topology: {item.name}")
        eb = item.shape.BoundingBox()
        for comp_name, piece_name, hshape in hw_pieces:
            if not bboxes_overlap(eb, hshape.BoundingBox()):
                continue
            vol = item.shape.intersect(hshape).Volume()
            if vol > 0.5:
                print(f"  [COLLISION] {item.name} x {comp_name}/{piece_name}: vol={vol:.2f} mm^3")
                collisions += 1

    for i in range(len(enclosure)):
        b1 = enclosure[i].shape.BoundingBox()
        for j in range(i + 1, len(enclosure)):
            if not bboxes_overlap(b1, enclosure[j].shape.BoundingBox()):
                continue
            vol = enclosure[i].shape.intersect(enclosure[j].shape).Volume()
            if vol > 0.5:
                print(f"  [OVERLAP] {enclosure[i].name} x {enclosure[j].name}: vol={vol:.2f} mm^3")
                collisions += 1

    # LCD rear I2C backpack keep-out audit (params.toml lcd_backpack_d) vs motherboard
    lcd_ko = box(
        p.lcd_cx - p.lcd_pcb_w / 2.0 + 10.0,
        p.lcd_pcb_y + p.lcd_pcb_t,
        p.lcd_cz + p.lcd_pcb_h / 2.0 - 24.0,
        44.0,
        p.lcd_backpack_d,
        20.0,
    )
    for comp_name, piece_name, hshape in hw_pieces:
        if comp_name == "HW_Gigabyte_B550I_Motherboard" and bboxes_overlap(lcd_ko.BoundingBox(), hshape.BoundingBox()):
            if lcd_ko.intersect(hshape).Volume() > 0.1:
                print(f"  [LCD-BACKPACK-KEEPOUT] x {comp_name}/{piece_name}")
                collisions += 1

    # Foot vs PSU floor grille clearance
    foot_r = p.foot_top_d / 2.0
    slot_x0, slot_x1 = p.psu_x + 6.0, p.psu_x + p.psu_w - 6.0
    min_foot_slot_clr = 999.0
    for fx in (p.foot_inset, p.outer_w - p.foot_inset):
        for fy in (p.foot_inset, p.outer_d - p.foot_inset):
            for sy in p.floor_slots_y:
                cx = max(slot_x0, min(fx, slot_x1))
                cy = max(sy, min(fy, sy + p.floor_slot_dy))
                dist = math.hypot(fx - cx, fy - cy) - foot_r
                min_foot_slot_clr = min(min_foot_slot_clr, dist)
                if dist < 2.0:
                    print(f"  [FOOT-GRILLE] ({fx},{fy}) vs Y={sy}: clr={dist:.2f} mm")
                    collisions += 1

    # TPU foot DIN 912 M3 x 8 mm screw stackup audit (clamping web, head recess, floor bite, nominal protrusion)
    foot_web = p.foot_h - p.foot_pocket_h
    foot_head_recess = p.foot_pocket_h - 3.0
    foot_bite = 8.0 - foot_web
    foot_protrusion = foot_bite - p.wall
    if foot_web < 3.0 or foot_head_recess < 1.0 or foot_bite < 3.0 or foot_protrusion > 0.1:
        print(
            f"  [FOOT-STACK] web={foot_web:.2f}, recess={foot_head_recess:.2f}, "
            f"bite={foot_bite:.2f}, protrusion={foot_protrusion:.2f}"
        )
        collisions += 1

    # Internal Ø8 mm keep-out above TPU foot holes
    for fx in (p.foot_inset, p.outer_w - p.foot_inset):
        for fy in (p.foot_inset, p.outer_d - p.foot_inset):
            ko = cyl_z(fx, fy, p.iz0 + 0.05, 8.0, 8.0)
            for kname in ("01_LowerBase", "07b_HDDRails_x2_TPU"):
                if by_name[kname].intersect(ko).Volume() > 0.1:
                    print(f"  [FOOT-KEEP-OUT] ({fx},{fy}) x {kname}")
                    collisions += 1

    # Mid-Plane M5 bolt-head keep-out + opaque 0.80 mm PC-CF cover under light guide
    for mx, my, mh in [
        (p.div_x + 6.5, p.iy0 + 6.5, 5.4),
        (p.ix0 + p.in_w - 6.5, p.iy0 + 6.5, 6.0),
        (p.ix0 + 6.5, p.iy0 + p.in_d - 6.5, 6.0),
        (p.ix0 + p.in_w - 6.5, p.iy0 + p.in_d - 6.5, 6.0),
    ]:
        m5_head = cyl_z(mx, my, p.upper_z0 + 0.05, 10.5, mh)
        for kname in ("04a_UpperWallFrame", "04b_LightGuide"):
            if by_name[kname].intersect(m5_head).Volume() > 0.1:
                print(f"  [M5-BOLT-HEAD] ({mx},{my}) x {kname}")
                collisions += 1
    roof_probe = cyl_z(p.div_x + 6.5, p.iy0 + 6.5, p.upper_z0 + 5.55, 12.0, 0.70)
    expected_roof = math.pi * 6.0**2 * 0.70
    if by_name["04a_UpperWallFrame"].intersect(roof_probe).Volume() < expected_roof * 0.99:
        print("  [LIGHT-GUIDE-UNDERLAY] M5 bolt-head opaque PC-CF cover incomplete")
        collisions += 1

    # Upper Wall Frame 4x bottom M3 tab material & Mid-Plane thread engagement
    for ux, uy in p.upper_tab_holes:
        deck_ring = cyl_z(ux, uy, p.deck_z + 1.0, 7.0, 4.5).cut(cyl_z(ux, uy, p.deck_z + 0.5, 3.0, 5.5))
        expected_deck = math.pi * (3.5**2 - 1.5**2) * 4.5
        if by_name["02_MidPlane"].intersect(deck_ring).Volume() < expected_deck * 0.90:
            print(f"  [TAB-ENGAGEMENT] ({ux},{uy})")
            collisions += 1
        tab_ring = cyl_z(ux, uy, p.upper_z0 + 0.2, 7.4, 3.8).cut(cyl_z(ux, uy, p.upper_z0, 3.6, 4.2))
        expected_tab = math.pi * (3.7**2 - 1.8**2) * 3.8
        if by_name["04a_UpperWallFrame"].intersect(tab_ring).Volume() < expected_tab * 0.90:
            print(f"  [TAB-MATERIAL] ({ux},{uy})")
            collisions += 1

    # Motherboard 4x M3 screw-head clearance against modeled board components (above 0.18 mm gold pads)
    mobo_pieces = [(pn, sh) for cn, pn, sh in hw_pieces if cn == "HW_Gigabyte_B550I_Motherboard"]
    for hx, hy in p.itx_holes:
        m3_head = cyl_z(p.mb_x + hx, p.mb_y + hy, p.mb_z + p.mb_t + 0.20, 5.6, 3.2)
        hb = m3_head.BoundingBox()
        for pn, sh in mobo_pieces:
            if bboxes_overlap(hb, sh.BoundingBox()) and sh.intersect(m3_head).Volume() > 0.05:
                print(f"  [MOBO-M3-HEAD] ({hx},{hy}) x {pn}")
                collisions += 1

    # Upper Wall Frame + Light Guide installation sweep (Step 7: lowered 1.8 mm forward, then slid rearward)
    upper_asm = fuse_all([by_name["04a_UpperWallFrame"], by_name["04b_LightGuide"]])
    upper_sweep_targets = [
        (f"{cn}/{pn}", sh)
        for cn, pn, sh in hw_pieces
        if cn in ("HW_Gigabyte_B550I_Motherboard", "HW_Noctua_NH_L9a_AM4")
    ] + [
        (f"M5_head_{k}", cyl_z(mx, my, p.upper_z0 + 0.05, 8.6, 5.0))
        for k, (mx, my) in enumerate([
            (p.div_x + 6.5, p.iy0 + 6.5),
            (p.ix0 + p.in_w - 6.5, p.iy0 + 6.5),
            (p.ix0 + 6.5, p.iy0 + p.in_d - 6.5),
            (p.ix0 + p.in_w - 6.5, p.iy0 + p.in_d - 6.5),
        ])
    ]
    for dy, dz in [(-1.8, 40.0), (-1.8, 15.0), (-1.8, 4.0), (-1.8, 1.0), (-1.8, 0.0), (-0.9, 0.0)]:
        u_step = upper_asm.translate(cq.Vector(0, dy, dz))
        ub = u_step.BoundingBox()
        for tname, tshape in upper_sweep_targets:
            if bboxes_overlap(ub, tshape.BoundingBox()) and u_step.intersect(tshape).Volume() > 0.05:
                print(f"  [UPPER-SWEEP] dy={dy},dz=+{dz} x {tname}")
                collisions += 1

    # Low-profile GPU vertical drop-in sweep through open top AFTER Upper Wall Frame is installed (Step 8)
    gpu_pieces = [sh for cn, _, sh in hw_pieces if cn == "HW_GPU_LowProfile"]
    gpu_targets = [
        ("04a_UpperWallFrame", by_name["04a_UpperWallFrame"]),
        ("04b_LightGuide", by_name["04b_LightGuide"]),
        ("02_MidPlane", by_name["02_MidPlane"]),
    ] + [
        (f"{cn}/{pn}", sh)
        for cn, pn, sh in hw_pieces
        if cn in ("HW_Gigabyte_B550I_Motherboard", "HW_Noctua_NH_L9a_AM4")
    ]
    for dz in (100.0, 60.0, 30.0, 12.0, 4.0, 1.0):
        for gsh in gpu_pieces:
            g_step = gsh.translate(cq.Vector(0, 0, dz))
            gb = g_step.BoundingBox()
            for tname, tshape in gpu_targets:
                if bboxes_overlap(gb, tshape.BoundingBox()) and g_step.intersect(tshape).Volume() > 0.05:
                    print(f"  [GPU-DROP-SWEEP] dz=+{dz} x {tname}")
                    collisions += 1

    # HDD cage M3 x 8 mm retention screw clearance inside modeled cage recess (3.5 mm penetration)
    hdd_screw = cyl_x(
        p.div_x + p.divider_t - 8.0,
        p.cage_body_end_y - p.hdd_bolt_from_rear,
        (p.cage_z + p.cage_h) - p.hdd_bolt_from_top,
        3.0,
        8.0,
    )
    for cn, pn, sh in hw_pieces:
        if cn == "HW_SilverStone_FS304_12G" and bboxes_overlap(hdd_screw.BoundingBox(), sh.BoundingBox()):
            if sh.intersect(hdd_screw).Volume() > 0.05:
                print(f"  [HDD-SCREW] x {pn}")
                collisions += 1

    # PSU Clamp M3 bolt-head clearance
    for cx in (p.div_x + 3.0, p.outer_w - p.wall - 3.0):
        bolt_head = cyl_z(cx, 118.0, p.psu_z + p.psu_h + 5.15, 6.0, 4.0)
        if by_name["01_LowerBase"].intersect(bolt_head).Volume() > 0.1:
            print(f"  [PSU-CLAMP-BOLT] ({cx},118.0)")
            collisions += 1

    # Rear compute plate straight slide-in installation sweep over detailed GPU + motherboard + upper frame
    p3 = by_name["03_RearComputePlate"]
    sweep_targets = [("04a_UpperWallFrame", by_name["04a_UpperWallFrame"])] + [
        (f"{cn}/{pn}", sh)
        for cn, pn, sh in hw_pieces
        if cn in ("HW_GPU_LowProfile", "HW_Gigabyte_B550I_Motherboard")
    ]
    for dy in (25.0, 15.0, 10.0, 6.0, 3.0, 1.0, 0.0):
        p3_step = p3.translate(cq.Vector(0, dy, 0))
        sb = p3_step.BoundingBox()
        for tname, tshape in sweep_targets:
            if bboxes_overlap(sb, tshape.BoundingBox()) and p3_step.intersect(tshape).Volume() > 0.05:
                print(f"  [REAR-SWEEP] dy=+{dy} x {tname}")
                collisions += 1

    # Rear plate 4x M3 driver access
    driver_targets = [("03_RearComputePlate", p3)] + [
        (f"{cn}/{pn}", sh) for cn, pn, sh in hw_pieces if cn == "HW_GPU_LowProfile"
    ]
    for rx_h, rz_h in [
        (p.ix0 + 5.0, p.upper_z0 + 21.0),
        (p.ix0 + 5.0, p.upper_z0 + 76.0),
        (p.ix0 + p.in_w - 7.0, p.upper_z0 + 21.0),
        (p.ix0 + p.in_w - 7.0, p.upper_z0 + 76.0),
    ]:
        drv = cyl_y(rx_h, p.outer_d + 0.1, rz_h, 7.4, 25.0)
        db = drv.BoundingBox()
        for kname, kshape in driver_targets:
            if bboxes_overlap(db, kshape.BoundingBox()) and kshape.intersect(drv).Volume() > 0.05:
                print(f"  [REAR-DRIVER] ({rx_h},{rz_h}) x {kname}")
                collisions += 1

    # Top Lid DIN 912 M3 SHCS flush-fit & bearing-seat audit
    p5 = by_name["05_TopLid"]
    lid_z_top = p.lid_z + 0.1 + p.wall
    for tx in (p.ix0 + 5.0, p.ix0 + p.in_w - 5.0):
        for ty in (p.iy0 + 4.0, p.iy0 + p.in_d - 4.0):
            shcs_head = cyl_z(tx, ty, lid_z_top - 3.08, 5.6, 3.08)
            shcs_shank = cyl_z(tx, ty, p.lid_z - 0.5, 3.1, p.wall + 1.0)
            if p5.intersect(shcs_head).Volume() > 0.01 or p5.intersect(shcs_shank).Volume() > 0.01:
                print(f"  [TOPLID-SHCS] ({tx},{ty})")
                collisions += 1
            seat_probe = cyl_z(tx, ty, lid_z_top - 3.30, 5.5, 0.18).cut(cyl_z(tx, ty, lid_z_top - 3.35, 3.4, 0.30))
            if p5.intersect(seat_probe).Volume() < 1.0:
                print(f"  [TOPLID-SHCS-SEAT] ({tx},{ty})")
                collisions += 1

    if collisions > 0:
        raise RuntimeError(f"B-Rep verification failed with {collisions} collision/clearance errors.")

    return {
        "hardware_pieces_audited": len(hw_pieces),
        "min_foot_slot_clearance_mm": round(min_foot_slot_clr, 2),
    }
