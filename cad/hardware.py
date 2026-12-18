# SPDX-License-Identifier: MIT
"""Clean-room CadQuery B-Rep models for off-the-shelf hardware in micro-itx-nas-4.

Every hardware component is returned as a multi-piece `HardwareComponent` with
per-piece colors for STEP assemblies and interactive 3D viewers. All dimensions
are derived directly from `Params` so every solid clears the enclosure geometry
and assembly sweeps.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import cadquery as cq

from .geometry import (
    box,
    cone_y,
    cut_all,
    cyl_x,
    cyl_y,
    cyl_z,
    fuse_all,
    rbox,
)
from .params import Params


@dataclass(frozen=True)
class HardwareComponent:
    name: str
    kind: str
    material: str
    notes: str
    pieces: tuple[tuple[str, cq.Shape, tuple[float, float, float]], ...]


# --- Local B-Rep Helpers ---

def _compound(shapes: list[cq.Shape]) -> cq.Shape:
    if len(shapes) == 1:
        return shapes[0]
    return cq.Compound.makeCompound(shapes)


def _ring_y(cx: float, y0: float, cz: float, od: float, id_: float, dy: float) -> cq.Shape:
    return cyl_y(cx, y0, cz, od, dy).cut(cyl_y(cx, y0 - 0.2, cz, id_, dy + 0.4))


def _ring_z(cx: float, cy: float, z0: float, od: float, id_: float, dz: float) -> cq.Shape:
    return cyl_z(cx, cy, z0, od, dz).cut(cyl_z(cx, cy, z0 - 0.2, id_, dz + 0.4))


def _hex_prism_y(cx: float, y0: float, cz: float, across_flats: float, dy: float) -> cq.Shape:
    r = across_flats / math.sqrt(3.0)
    pts = [
        (cx + r * math.cos(math.radians(60.0 * k)), cz + r * math.sin(math.radians(60.0 * k)))
        for k in range(6)
    ]
    return cq.Workplane("XZ").workplane(offset=-y0).polyline(pts).close().extrude(-dy).val()


def _rbox_y(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float, r: float) -> cq.Shape:
    return (
        cq.Workplane("XZ")
        .workplane(offset=-y0)
        .moveTo(x0 + dx / 2.0, z0 + dz / 2.0)
        .rect(dx, dz)
        .extrude(-dy)
        .edges("|Y")
        .fillet(r)
        .val()
    )


def _rbox_x(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float, r: float) -> cq.Shape:
    return (
        cq.Workplane("YZ")
        .workplane(offset=x0)
        .moveTo(y0 + dy / 2.0, z0 + dz / 2.0)
        .rect(dy, dz)
        .extrude(dx)
        .edges("|X")
        .fillet(r)
        .val()
    )


def _fan_blades_y(
    cx: float,
    cy: float,
    cz: float,
    count: int,
    r_inner: float,
    r_outer: float,
    chord: float,
    thickness: float,
    pitch_deg: float,
) -> cq.Shape:
    """Array of pitched fan blades spinning around the Y axis."""
    span = r_outer - r_inner
    base_blade = box(cx + r_inner, cy - thickness / 2.0, cz - chord / 2.0, span, thickness, chord)
    pitched = base_blade.rotate(cq.Vector(cx, cy, cz), cq.Vector(cx + 1.0, cy, cz), pitch_deg)
    blades = [
        pitched.rotate(cq.Vector(cx, cy, cz), cq.Vector(cx, cy + 1.0, cz), k * 360.0 / count)
        for k in range(count)
    ]
    return _compound(blades)


def _fan_blades_z(
    cx: float,
    cy: float,
    cz: float,
    count: int,
    r_inner: float,
    r_outer: float,
    chord: float,
    thickness: float,
    pitch_deg: float,
) -> cq.Shape:
    """Array of pitched fan blades spinning around the Z axis."""
    span = r_outer - r_inner
    base_blade = box(cx + r_inner, cy - chord / 2.0, cz - thickness / 2.0, span, chord, thickness)
    pitched = base_blade.rotate(cq.Vector(cx, cy, cz), cq.Vector(cx + 1.0, cy, cz), pitch_deg)
    blades = [
        pitched.rotate(cq.Vector(cx, cy, cz), cq.Vector(cx, cy, cz + 1.0), k * 360.0 / count)
        for k in range(count)
    ]
    return _compound(blades)


def _sweep_pipe_xy(
    points_and_radii: list[tuple[float, float]],
    z_center: float,
    pipe_d: float,
    bend_r: float,
) -> cq.Shape:
    """Build a smooth C1-continuous tubular heatpipe lying in a horizontal XY plane."""
    # Build polyline wire with rounded corners via 2D fillet on a thin wire, or explicit tangent arcs.
    # For a clean U-bend (4 points: p0 -> p1 -> p2 -> p3), compute explicit tangent arcs.
    p0, p1, p2, p3 = points_and_radii
    r = bend_r
    # Segments: p0->p1 along +Y or -Y, p1->p2 along +X or -X, p2->p3 opposite Y.
    dy1 = 1.0 if p1[1] > p0[1] else -1.0
    dx2 = 1.0 if p2[0] > p1[0] else -1.0
    dy3 = 1.0 if p3[1] > p2[1] else -1.0

    a0 = (p0[0], p0[1])
    a1 = (p1[0], p1[1] - dy1 * r)
    a1_mid = (p1[0] + dx2 * r * (1.0 - math.sqrt(0.5)), p1[1] - dy1 * r * (1.0 - math.sqrt(0.5)))
    a2 = (p1[0] + dx2 * r, p1[1])
    b1 = (p2[0] - dx2 * r, p2[1])
    b1_mid = (p2[0] - dx2 * r * (1.0 - math.sqrt(0.5)), p2[1] + dy3 * r * (1.0 - math.sqrt(0.5)))
    b2 = (p2[0], p2[1] + dy3 * r)
    b3 = (p3[0], p3[1])

    path = (
        cq.Workplane("XY")
        .workplane(offset=z_center)
        .moveTo(*a0)
        .lineTo(*a1)
        .threePointArc(a1_mid, a2)
        .lineTo(*b1)
        .threePointArc(b1_mid, b2)
        .lineTo(*b3)
        .wire()
        .val()
    )
    # Circle normal to first segment (Y direction -> XZ plane at a0).
    profile = cq.Workplane("XZ").workplane(offset=-a0[1]).center(a0[0], z_center).circle(pipe_d / 2.0)
    return profile.sweep(path).val()


# ============================================================
# 1. SilverStone FS304-12G 4-Bay 3.5" Hot-Swap Drive Cage
# ============================================================

def build_hw_fs304_12g(p: Params) -> HardwareComponent:
    x0, y0, z0 = p.cage_x, p.cage_y, p.cage_z
    cw, ch = p.cage_w, p.cage_h
    body_d = p.cage_bezel_d + p.cage_metal_d  # 174.0 mm
    y_rear = p.cage_body_end_y  # 174.0 mm

    # Main brushed-black chassis with 4 front bay recesses + right retention hole
    chassis = box(x0, y0, z0, cw, body_d, ch)
    bay_cuts = [box(x0 + 5.0, y0 - 0.5, z0 + 5.0 + i * 29.0, cw - 10.0, 5.0, 25.0) for i in range(4)]
    bay_cuts.append(
        cyl_x(
            x0 + cw - 5.0,
            y_rear - p.hdd_bolt_from_rear,
            (z0 + ch) - p.hdd_bolt_from_top,
            3.2,
            6.0,
        )
    )
    chassis = cut_all(chassis, bay_cuts)

    # Rear 80 mm fan shroud housing (flush with rear face Y = 199.0)
    fan_cx = p.fan_x + p.fan_w / 2.0
    fan_cz = p.rfo_fan_cz
    fan_cuts = [cyl_y(fan_cx, y_rear - 1.0, fan_cz, p.rfo_exhaust_d, p.cage_fan_d + 2.0)]
    for sx in (fan_cx - p.rfo_pitch / 2.0, fan_cx + p.rfo_pitch / 2.0):
        for sz in (fan_cz - p.rfo_pitch / 2.0, fan_cz + p.rfo_pitch / 2.0):
            fan_cuts.append(cyl_y(sx, y_rear + p.cage_fan_d - 6.0, sz, 2.5, 7.0))
    fan_housing = cut_all(box(p.fan_x, y_rear, p.fan_z, p.fan_w, p.cage_fan_d, p.fan_h), fan_cuts)
    chassis_full = fuse_all([chassis, fan_housing])

    # 4x front recessed drive doors + brushed sculpted pull handles
    doors: list[cq.Shape] = []
    locks: list[cq.Shape] = []
    leds: list[cq.Shape] = []
    for i in range(4):
        bz = z0 + 5.8 + i * 29.0
        # Recessed trayless aluminum door panel
        door = box(x0 + 6.0, y0 + 0.4, bz, cw - 12.0, 3.6, 23.4)
        # Subtle ventilation groove array across door center
        vent_grooves = [
            box(x0 + 22.0 + k * 7.5, y0 + 0.1, bz + 3.0, 3.0, 1.2, 17.4)
            for k in range(11)
        ]
        door = cut_all(door, vent_grooves)
        doors.append(door)

        # Raised latch handle bar on left/center of door
        handle = fuse_all([
            box(x0 + 18.0, y0 - 2.0, bz + 4.2, 86.0, 2.4, 15.0).cut(
                box(x0 + 24.0, y0 - 2.2, bz + 6.5, 74.0, 1.4, 10.4)
            ),
            box(x0 + 106.0, y0 - 1.4, bz + 5.2, 14.0, 1.8, 13.0),
        ])
        doors.append(handle)

        # Triangular keylock + silver bezel on right side of each door
        lx = x0 + cw - 15.5
        lz = bz + 11.7
        esc = cyl_y(lx, y0 - 0.5, lz, 8.6, 1.0)
        tri = (
            cq.Workplane("XZ")
            .workplane(offset=-(y0 - 0.6))
            .moveTo(lx, lz)
            .polygon(3, 4.6)
            .extrude(-0.8)
            .val()
        )
        locks.append(esc.cut(tri))
        # Subtle silver accent strip on latch release tab
        locks.append(box(x0 + 108.0, y0 - 1.6, bz + 7.2, 10.0, 0.4, 9.0))

        # Power & activity blue LED lenses on left edge of bay
        leds.append(cyl_y(x0 + 11.5, y0 - 0.2, bz + 15.5, 2.8, 0.9))
        leds.append(cyl_y(x0 + 11.5, y0 - 0.2, bz + 8.0, 2.8, 0.9))

    # Rear 80 mm fan rotor (hub + 4 stator struts + 7 pitched blades, strictly Y <= 195.5)
    fan_cy = y_rear + 12.5
    hub = cyl_y(fan_cx, y_rear + 6.5, fan_cz, 26.0, 11.5)
    struts = []
    for ang in (45.0, 135.0, 225.0, 315.0):
        st = box(fan_cx + 12.0, y_rear + 1.5, fan_cz - 1.6, 25.5, 2.6, 3.2)
        struts.append(st.rotate(cq.Vector(fan_cx, fan_cy, fan_cz), cq.Vector(fan_cx, fan_cy + 1.0, fan_cz), ang))
    blades = _fan_blades_y(fan_cx, fan_cy, fan_cz, 7, 12.0, 36.2, 15.5, 1.5, 30.0)
    rotor = _compound([hub, blades] + struts)

    # Rear protective wire-ring grille (Y = 197.4..198.8, strictly <= 199.0 to clear overlay at 199.1)
    y_gr = y_rear + p.cage_fan_d - 1.6
    grille_parts: list[cq.Shape] = [
        _ring_y(fan_cx, y_gr, fan_cz, 26.0, 23.6, 1.3),
        _ring_y(fan_cx, y_gr, fan_cz, 48.0, 45.6, 1.3),
        _ring_y(fan_cx, y_gr, fan_cz, 70.0, 67.6, 1.3),
    ]
    for ang in (45.0, 135.0, 225.0, 315.0):
        spoke = box(fan_cx + 11.8, y_gr, fan_cz - 0.7, 34.0, 1.3, 1.4)
        grille_parts.append(
            spoke.rotate(cq.Vector(fan_cx, y_gr, fan_cz), cq.Vector(fan_cx, y_gr + 1.0, fan_cz), ang)
        )
    wire_grille = _compound(grille_parts)

    # Rear SATA/SAS backplane PCB (X = 17.5..55.5, clears rear-left ear at X <= 17.0 and fan at X >= 57.5)
    bp_x0, bp_z0 = x0 + 8.0, z0 + 17.0
    bp_pcb = box(bp_x0, y_rear, bp_z0, 38.0, 2.2, 88.0)

    # 4x vertical SATA data headers + 2x SATA 15-pin power headers + 2x fan/jumper headers
    bp_conns: list[cq.Shape] = []
    for i in range(4):
        sz = bp_z0 + 8.0 + i * 19.5
        sata_data = box(bp_x0 + 4.0, y_rear + 2.2, sz, 7.5, 8.5, 14.5).cut(
            box(bp_x0 + 5.4, y_rear + 5.0, sz + 1.5, 4.7, 6.2, 11.5)
        )
        bp_conns.append(sata_data)
    for j in range(2):
        pz = bp_z0 + 14.0 + j * 40.0
        sata_pwr = box(bp_x0 + 21.0, y_rear + 2.2, pz, 8.0, 9.0, 24.0).cut(
            box(bp_x0 + 22.5, y_rear + 5.0, pz + 1.8, 5.0, 6.8, 20.4)
        )
        bp_conns.append(sata_pwr)
    # Small 3-pin fan/LED header near top
    bp_conns.append(box(bp_x0 + 21.0, y_rear + 2.2, bp_z0 + 78.0, 11.0, 6.5, 6.0))

    return HardwareComponent(
        name="HW_SilverStone_FS304_12G",
        kind="bought",
        material="Aluminum / Steel / PCB",
        notes='SilverStone FS304-12G 4-bay 3.5" SAS/SATA hot-swap cage with 80 mm rear fan and backplane',
        pieces=(
            ("Chassis", chassis_full, (0.13, 0.14, 0.15)),
            ("DriveDoors_Handles", _compound(doors), (0.21, 0.23, 0.26)),
            ("Keylocks_Trim", _compound(locks), (0.74, 0.76, 0.79)),
            ("StatusLEDs", _compound(leds), (0.18, 0.56, 1.00)),
            ("RearFan_Rotor", rotor, (0.17, 0.19, 0.21)),
            ("RearFan_WireGrille", wire_grille, (0.79, 0.81, 0.84)),
            ("Backplane_PCB", bp_pcb, (0.11, 0.37, 0.21)),
            ("Backplane_Connectors", _compound(bp_conns), (0.11, 0.12, 0.13)),
        ),
    )


# ============================================================
# 2. HDPLEX 250W GaN Passive AIO ATX PSU
# ============================================================

# PCI-SIG CEM Rev 4.0 (Fig. 37) / Mini-ITX 1.1 PCIe x16 interface dimensions
_PCIE_HOLE_C_Y = 160.02            # Mini-ITX Hole C offset from front PCB edge
_PCIE_KEY_FROM_HOLE_C = 46.94      # Distance forward (-Y) from Hole C to polarizing key center
_PCIE_SLOT_H = 11.25               # Vertical x16 connector housing height above motherboard PCB
_PCIE_FINGER_Z_BOT = 2.85          # Card edge finger bottom above motherboard PCB (8.40 mm depth to shoulder)
_PCIE_KEY_W = 1.90                 # Card edge polarizing keyway notch width
_PCIE_KEY_BRIDGE_W = 1.60          # Slot polarizing key bridge thickness (0.15 mm clearance each side)
_PCIE_REAR_EDGE_FROM_KEY = 12.15   # Key center to rear end of 11-pin power edge (0.95 + 11.20 mm)
_PCIE_FRONT_EDGE_FROM_KEY = 72.15  # Key center to front end of 71-pin x16 data edge (0.95 + 71.20 mm)


def _minifit_header(
    x0: float,
    y0: float,
    z0: float,
    cols_x: int,
    rows_y: int,
    height: float,
    pitch: float = 4.2,
) -> tuple[cq.Shape, list[cq.Shape]]:
    """Build a Molex Mini-Fit Jr. vertical modular header with recessed cavity and brass contact pins."""
    w = cols_x * pitch + 0.8
    d = rows_y * pitch + 0.8
    wall_t = 0.85
    base_t = 2.2
    cav = box(x0 + wall_t, y0 + wall_t, z0 + base_t, w - 2.0 * wall_t, d - 2.0 * wall_t, height - base_t + 0.5)
    pins: list[cq.Shape] = []
    for ix in range(cols_x):
        cx = x0 + 0.4 + (ix + 0.5) * pitch
        for iy in range(rows_y):
            cy = y0 + 0.4 + (iy + 0.5) * pitch
            # Start flush on top of cavity floor (z0 + base_t) for zero intra-component solid overlap
            pins.append(box(cx - 0.55, cy - 0.55, z0 + base_t, 1.1, 1.1, height - base_t - 2.2))
    return box(x0, y0, z0, w, d, height).cut(cav), pins


def build_hw_hdplex_250w_gan(p: Params) -> HardwareComponent:
    px, py, pz = p.psu_x, p.psu_y, p.psu_z
    pw, pd, ph = p.psu_w, p.psu_d, p.psu_h
    z_top = pz + ph
    bay_d = 29.0  # Open recessed front DC connector bay (Y = py + 1.5 .. py + 29.0)
    ac_cx = px + pw / 2.0
    y_ac = py + pd
    # Rear end-plate AC exit U-notch: open at top beneath the 1.0 mm top cover (11.34 mm deep, 8.8 mm wide)
    notch_w = 8.8
    notch_r = notch_w / 2.0
    notch_z_bot = z_top - 1.0 - 11.34  # pz + 12.66 mm
    ac_cz = notch_z_bot + notch_r + 1.24  # pz + 18.30 mm (centered vertically in the 11.34 mm notch)

    # 1. Smooth sandblasted gunmetal CNC aluminum chassis (55 x 170 x 25 mm, no side fins)
    body = box(px, py, pz, pw, pd, ph)
    chassis_cuts: list[cq.Shape] = [
        # Recessed top connector bay at front end (connectors sit flush inside 25 mm height)
        box(px + 1.5, py + 1.5, pz + 9.0, pw - 3.0, bay_d - 1.5, ph - 8.5),
        # Open-top U-shaped center latch relief notch in the front 1.5 mm end wall (for 24-pin ATX clip)
        box(ac_cx - notch_r, py - 0.5, notch_z_bot + notch_r, notch_w, 2.5, z_top - (notch_z_bot + notch_r) + 0.5),
        cyl_y(ac_cx, py - 0.5, notch_z_bot + notch_r, notch_w, 2.5),
        # Open-top U-shaped rear AC strain-relief notch (11.34 mm deep below 1.0 mm top cover plate)
        box(ac_cx - notch_r, y_ac - 2.0, notch_z_bot + notch_r, notch_w, 2.5, (z_top - 1.0) - (notch_z_bot + notch_r)),
        cyl_y(ac_cx, y_ac - 2.0, notch_z_bot + notch_r, notch_w, 2.5),
    ]
    # Symmetrically centered CNC-engraved PCB-trace accent lines + pad dots on top aluminum lid
    for y_start, y_end, pad_y in (
        (py + bay_d, py + 55.0, py + 55.0),
        (py + 142.0, y_ac - 1.6, py + 142.0),
    ):
        trace_len = y_end - y_start
        for tx in (ac_cx - 10.0, ac_cx, ac_cx + 10.0):
            chassis_cuts.append(box(tx - 0.45, y_start, z_top - 0.45, 0.9, trace_len, 0.65))
            chassis_cuts.append(cyl_z(tx, pad_y, z_top - 0.45, 2.2, 0.65))
    # 6 top-cover screw dimples + 4 rear-endplate corner screw dimples
    top_screw_pts = [
        (sx, sy)
        for sx in (px + 3.2, px + pw - 3.2)
        for sy in (py + 35.0, py + 99.0, py + 162.0)
    ]
    rear_screw_pts = [
        (sx, sz)
        for sx in (px + 3.0, px + pw - 3.0)
        for sz in (pz + 3.0, pz + ph - 3.0)
    ]
    for sx, sy in top_screw_pts:
        chassis_cuts.append(cyl_z(sx, sy, z_top - 0.35, 2.8, 0.55))
    for sx, sz in rear_screw_pts:
        chassis_cuts.append(cyl_y(sx, y_ac - 0.35, sz, 2.6, 0.55))
    body = cut_all(body, chassis_cuts)

    # 2. Flush stainless steel fasteners (6 on top cover + 4 on rear end plate)
    fasteners = _compound(
        [cyl_z(sx, sy, z_top - 0.30, 2.5, 0.30) for sx, sy in top_screw_pts]
        + [cyl_y(sx, y_ac - 0.30, sz, 2.3, 0.30) for sx, sz in rear_screw_pts]
    )

    # 3. Recessed matte-black internal PCB deck + hollowed 4-pin PS-ON Sync jumper shroud
    z_pcb = pz + 10.8
    sync_shroud = box(px + 29.0, py + 24.6, z_pcb, 10.8, 2.8, 4.4).cut(
        box(px + 29.7, py + 25.2, z_pcb + 1.2, 9.4, 1.6, 3.6)
    )
    pcb = fuse_all([
        box(px + 1.6, py + 1.6, pz + 9.0, pw - 3.2, bay_d - 1.7, 1.8),
        sync_shroud,
    ])

    # 4. Recessed upward-facing modular DC headers (all flush inside Z <= pz + 24.6 < pz + 25.0)
    #    Row 1 (front): 24-pin ATX (2x12 black)
    #    Row 2 (rear):  4-pin SATA (2x2 black), 8-pin CPU EPS (2x4 black), 8-pin PCIe (2x4 red)
    hdr_h = 13.8
    atx24, pins_atx = _minifit_header(px + 1.9, py + 2.0, z_pcb, 12, 2, hdr_h)
    sata4, pins_sata = _minifit_header(px + 2.2, py + 13.4, z_pcb, 2, 2, hdr_h)
    eps8, pins_eps = _minifit_header(px + 13.8, py + 13.4, z_pcb, 4, 2, hdr_h)
    pcie8_red, pins_pcie = _minifit_header(px + 34.4, py + 13.4, z_pcb, 4, 2, hdr_h)
    headers_black = _compound([atx24, sata4, eps8])

    # Metallic brass contact pins inside all 44 Mini-Fit positions + 4 PS-ON Sync pins (zero overlap)
    sync_pins = [box(px + 30.2 + k * 2.54, py + 25.7, z_pcb + 1.2, 0.65, 0.65, 5.0) for k in range(4)]
    pins = _compound(pins_atx + pins_sata + pins_eps + pins_pcie + sync_pins)

    # 5. Rear Heyco strain-relief bushing seated flush in top-open U-notch + 3 AC lead stubs (Y <= 191.6 < 195.0)
    neck_r = notch_r - 0.05  # 4.35 mm -> 0.05 mm radial clearance inside the 8.8 mm U-notch
    neck_z_cyl = notch_z_bot + notch_r
    strain_relief = fuse_all([
        # Inner neck matching the semicircular bottom of the rear U-notch (zero overlap with chassis)
        cyl_y(ac_cx, y_ac - 1.5, neck_z_cyl, 2.0 * neck_r, 1.5),
        box(ac_cx - neck_r, y_ac - 1.5, neck_z_cyl, 2.0 * neck_r, 1.5, (z_top - 1.05) - neck_z_cyl),
        # Outer clamping collar seated flush on rear end-plate outer face (Y = y_ac)
        _rbox_y(ac_cx - 5.4, y_ac, ac_cz - 5.3, 10.8, 3.6, 10.6, r=1.4),
        # Stepped outer strain-relief nose
        _rbox_y(ac_cx - 4.3, y_ac + 3.6, ac_cz - 4.1, 8.6, 2.0, 8.2, r=1.0),
    ])
    # AC leads start flush on outer face of strain-relief nose (Y = y_ac + 5.6, zero overlap)
    wire_y0 = y_ac + 5.6
    wire_len = 8.8
    wire_red = cyl_y(ac_cx - 1.8, wire_y0, ac_cz + 1.4, 2.2, wire_len)
    wire_white = cyl_y(ac_cx, wire_y0, ac_cz - 1.5, 2.2, wire_len)
    wire_yellow = cyl_y(ac_cx + 1.8, wire_y0, ac_cz + 1.4, 2.2, wire_len)

    return HardwareComponent(
        name="HW_HDPLEX_250W_GaN",
        kind="bought",
        material="Anodized Aluminum / Polymer",
        notes="HDPLEX 250W GaN passive AIO ATX PSU (55x170x25 mm) with recessed top 24-pin/EPS/SATA/red PCIe headers and rear AC pigtail",
        pieces=(
            ("Chassis_Aluminum", body, (0.46, 0.49, 0.53)),
            ("Fasteners_Steel", fasteners, (0.82, 0.84, 0.86)),
            ("Internal_PCB", pcb, (0.09, 0.10, 0.11)),
            ("DC_Headers_Black", headers_black, (0.10, 0.11, 0.12)),
            ("DC_Header_PCIe_Red", pcie8_red, (0.80, 0.13, 0.13)),
            ("Connector_Pins_Brass", pins, (0.80, 0.68, 0.34)),
            ("AC_StrainRelief_Black", strain_relief, (0.11, 0.12, 0.13)),
            ("AC_Wire_Red", wire_red, (0.82, 0.14, 0.14)),
            ("AC_Wire_White", wire_white, (0.92, 0.92, 0.90)),
            ("AC_Wire_Yellow", wire_yellow, (0.92, 0.76, 0.12)),
        ),
    )


# ============================================================
# 3. Panel-Mount IEC 320 C14 AC Inlet
# ============================================================

def build_hw_iec_c14_inlet(p: Params) -> HardwareComponent:
    cx, cz = p.iec_cx, p.iec_cz
    y_rear = p.outer_d

    # Flanged panel-mount body (flange sits at Y = 199.05..202.25, clearing rear wall Y = 199.0)
    flange = _rbox_y(cx - 24.0, y_rear + 0.05, cz - 12.0, 48.0, 3.2, 24.0, r=3.0)
    inner_body = box(cx - 13.7, y_rear - 23.0, cz - 9.9, 27.4, 23.1, 19.8)
    iec_body = fuse_all([flange, inner_body])

    # Beveled-top IEC C14 plug pocket recessed from outer face inward
    pw, ph, bevel = 22.4, 15.2, 4.0
    pocket_pts = [
        (cx - pw / 2.0, cz - ph / 2.0),
        (cx + pw / 2.0, cz - ph / 2.0),
        (cx + pw / 2.0, cz + ph / 2.0 - bevel),
        (cx + pw / 2.0 - bevel, cz + ph / 2.0),
        (cx - pw / 2.0 + bevel, cz + ph / 2.0),
        (cx - pw / 2.0, cz + ph / 2.0 - bevel),
    ]
    pocket = (
        cq.Workplane("XZ")
        .workplane(offset=-(y_rear - 13.0))
        .polyline(pocket_pts)
        .close()
        .extrude(-(16.5))
        .val()
    )
    iec_body = cut_all(
        iec_body,
        [
            pocket,
            cyl_y(cx - p.iec_hole_pitch / 2.0, y_rear - 0.5, cz, 3.5, 4.5),
            cyl_y(cx + p.iec_hole_pitch / 2.0, y_rear - 0.5, cz, 3.5, 4.5),
        ],
    )

    # 3x brass prongs (Earth top-center, L/N lower left & right) + 3x rear Faston spade tabs
    brass_parts = [
        # Front mating blades inside pocket
        box(cx - 1.0, y_rear - 13.0, cz + 1.8, 2.0, 12.2, 4.2),        # Earth (top-center)
        box(cx - 8.0, y_rear - 13.0, cz - 4.8, 2.0, 11.4, 4.2),        # Line (left)
        box(cx + 6.0, y_rear - 13.0, cz - 4.8, 2.0, 11.4, 4.2),        # Neutral (right)
        # Rear 4.8 mm solder/spade tabs
        box(cx - 0.5, y_rear - 30.5, cz + 1.6, 1.0, 7.6, 4.8),
        box(cx - 7.5, y_rear - 30.5, cz - 4.8, 1.0, 7.6, 4.8),
        box(cx + 6.5, y_rear - 30.5, cz - 4.8, 1.0, 7.6, 4.8),
    ]

    return HardwareComponent(
        name="HW_IEC_C14_Inlet",
        kind="bought",
        material="Nylon / Brass",
        notes="Panel-mount IEC 320 C14 flanged AC power inlet with brass prongs and rear spade tabs",
        pieces=(
            ("Body_Flange", iec_body, (0.12, 0.13, 0.14)),
            ("Brass_Prongs_Tabs", _compound(brass_parts), (0.83, 0.69, 0.22)),
        ),
    )


# ============================================================
# 4. Gigabyte B550I AORUS PRO AX Mini-ITX Motherboard
# ============================================================

def build_hw_b550i_motherboard(p: Params) -> HardwareComponent:
    mx, my, mz = p.mb_x, p.mb_y, p.mb_z
    mw, md, mt = p.mb_w, p.mb_d, p.mb_t
    z_top = mz + mt

    # 1. Matte-black Mini-ITX PCB with 4x mounting holes
    pcb = cut_all(
        box(mx, my, mz, mw, md, mt),
        [cyl_z(mx + hx, my + hy, mz - 0.5, 3.5, mt + 1.0) for hx, hy in p.itx_holes],
    )

    # 2. Copper/silver annular mounting hole rings + front M.2 / CPU socket accents
    rings = [
        _ring_z(mx + hx, my + hy, z_top, 6.8, 3.6, 0.18)
        for hx, hy in p.itx_holes
    ]

    # 3. Rear brushed-gray metal backplate (with 4x standoff reliefs + rear M.2 NVMe cutout)
    bp_cuts = [cyl_z(mx + hx, my + hy, mz - p.mb_bp_t - 0.5, 14.0, p.mb_bp_t + 1.0) for hx, hy in p.itx_holes]
    bp_cuts.append(box(mx + 128.0, my + 28.0, mz - p.mb_bp_t - 0.5, 26.0, 86.0, p.mb_bp_t + 1.0))
    backplate = cut_all(
        box(mx + 4.0, my + 4.0, mz - p.mb_bp_t, mw - 8.0, md - 8.0, p.mb_bp_t - 0.05),
        bp_cuts,
    )

    # 4. Rear M.2 2280 NVMe SSD inside backplate cutout
    nvme_ssd = fuse_all([
        box(mx + 130.0, my + 30.0, mz - 1.6, 22.0, 80.0, 1.5),
        box(mx + 133.0, my + 42.0, mz - 3.3, 16.0, 16.0, 1.7),
        box(mx + 133.0, my + 64.0, mz - 3.1, 16.0, 20.0, 1.5),
        box(mx + 133.0, my + 88.0, mz - 3.1, 16.0, 18.0, 1.5),
    ])

    # 5. Rear I/O shroud, side VRM heatsink, and front M.2 AORUS heatsink
    # Shroud starts at Y = 177.2 (clears Noctua cooler Y <= 176.82) and has Wi-Fi plug relief cavity
    shroud = cut_all(
        box(mx + 14.5, my + md - 17.8, z_top, 154.0, 17.8, 42.2),
        [box(p.wp_cx - 7.5, p.outer_d - p.wall - 8.0, p.wp_cz - 12.0, 15.0, 10.0, 24.0)],
    )
    # Right-edge VRM heatsink with machined fins (X = 177.5..190.5 clears Noctua X <= 176.0 and hole F at Y = 137.16)
    vrm_hs = box(mx + 155.5, my + 40.0, z_top, 13.0, 90.0, 24.0)
    vrm_cuts = [box(mx + 155.0, my + 45.0 + k * 9.0, z_top + 10.0, 14.0, 3.5, 15.0) for k in range(9)]
    vrm_hs = cut_all(vrm_hs, vrm_cuts)

    # Front-left M.2 AORUS stepped heatsink (X = 38.0..82.0 clears GPU X <= 30.8 and Noctua X >= 84.0)
    m2_hs = box(mx + 16.0, my + 48.0, z_top, 44.0, 82.0, 21.0)
    m2_cuts = [box(mx + 15.5, my + 53.0 + k * 8.0, z_top + 13.0, 45.0, 3.0, 9.0) for k in range(9)]
    m2_hs = cut_all(m2_hs, m2_cuts)
    heatsinks = _compound([shroud, vrm_hs, m2_hs])

    # 6. Integrated rear I/O shield (Y = 195.0..197.8, exact figure-8 11AX WIFI opening + recessed ports)
    y_sh = p.outer_d - p.wall  # 195.0
    sh_t = 2.8                 # ends at Y = 197.8 (= p.wp_y_shield_out, clears 03 skirt at 198.2)
    shield_cuts = [
        # Exact figure-8 opening for 09_WiFiHolePlug_TPU
        cyl_y(p.wp_cx, y_sh - 0.5, p.wp_cz + p.wp_pitch / 2.0, 10.2, sh_t + 1.0),
        cyl_y(p.wp_cx, y_sh - 0.5, p.wp_cz - p.wp_pitch / 2.0, 10.2, sh_t + 1.0),
        box(p.wp_cx - 2.35, y_sh - 0.5, p.wp_cz - p.wp_pitch / 2.0, 4.7, sh_t + 1.0, p.wp_pitch),
        # 3x audio jack circular recesses (X = 44.0)
        cyl_y(44.0, y_sh + 0.6, 154.0, 6.2, sh_t),
        cyl_y(44.0, y_sh + 0.6, 165.0, 6.2, sh_t),
        cyl_y(44.0, y_sh + 0.6, 176.0, 6.2, sh_t),
        # RJ45 Ethernet + dual USB-A (X = 72..88)
        box(72.0, y_sh + 0.6, 166.0, 16.0, sh_t, 13.5),
        box(72.5, y_sh + 0.6, 155.0, 14.5, sh_t, 6.5),
        box(72.5, y_sh + 0.6, 147.0, 14.5, sh_t, 6.5),
        # Red USB-A + USB-C (X = 94..109)
        box(94.0, y_sh + 0.6, 168.0, 14.5, sh_t, 6.5),
        box(96.5, y_sh + 0.6, 156.0, 9.5, sh_t, 3.6),
        # Dual blue USB-A stack (X = 115..130)
        box(115.0, y_sh + 0.6, 168.0, 14.5, sh_t, 6.5),
        box(115.0, y_sh + 0.6, 157.0, 14.5, sh_t, 6.5),
        # DisplayPort + 2x HDMI (X = 138..178)
        box(138.0, y_sh + 0.6, 154.0, 16.5, sh_t, 5.2),
        box(160.0, y_sh + 0.6, 154.0, 15.0, sh_t, 5.0),
        box(160.0, y_sh + 0.6, 168.0, 15.0, sh_t, 5.0),
    ]
    io_shield = cut_all(box(36.5, y_sh, 140.7, 158.5, sh_t, 48.9), shield_cuts)

    # 7. Metallic port shells + AM4 CPU nickel IHS (all strictly Y <= 197.7)
    io_metal: list[cq.Shape] = [
        # RJ45 & USB metallic cages recessed inside shield openings
        box(72.4, y_sh + 0.8, 166.4, 15.2, 1.8, 12.7).cut(box(73.6, y_sh + 1.2, 167.6, 12.8, 1.8, 10.3)),
        box(72.9, y_sh + 0.8, 155.4, 13.7, 1.8, 5.7).cut(box(73.7, y_sh + 1.2, 156.2, 12.1, 1.8, 4.1)),
        box(72.9, y_sh + 0.8, 147.4, 13.7, 1.8, 5.7).cut(box(73.7, y_sh + 1.2, 148.2, 12.1, 1.8, 4.1)),
        box(94.4, y_sh + 0.8, 168.4, 13.7, 1.8, 5.7).cut(box(95.2, y_sh + 1.2, 169.2, 12.1, 1.8, 4.1)),
        box(96.9, y_sh + 0.8, 156.4, 8.7, 1.8, 2.8).cut(box(97.6, y_sh + 1.2, 157.0, 7.3, 1.8, 1.6)),
        box(115.4, y_sh + 0.8, 168.4, 13.7, 1.8, 5.7).cut(box(116.2, y_sh + 1.2, 169.2, 12.1, 1.8, 4.1)),
        box(115.4, y_sh + 0.8, 157.4, 13.7, 1.8, 5.7).cut(box(116.2, y_sh + 1.2, 158.2, 12.1, 1.8, 4.1)),
        box(138.4, y_sh + 0.8, 154.4, 15.7, 1.8, 4.4).cut(box(139.2, y_sh + 1.2, 155.1, 14.1, 1.8, 3.0)),
        box(160.4, y_sh + 0.8, 154.4, 14.2, 1.8, 4.2).cut(box(161.2, y_sh + 1.2, 155.1, 12.6, 1.8, 2.8)),
        box(160.4, y_sh + 0.8, 168.4, 14.2, 1.8, 4.2).cut(box(161.2, y_sh + 1.2, 169.1, 12.6, 1.8, 2.8)),
        # AM4 CPU nickel IHS under the Noctua cooler (ends at Z = cooler_z - 0.05 = 154.65)
        box(p.cooler_x + 26.0, p.cooler_y + 37.0, z_top + 3.5, 40.0, 40.0, p.cooler_z - z_top - 3.55),
    ]

    # 8. Colored port accents: blue USB 3.2 tongues + audio rings (blue/green) and red USB 3.2 Gen2 tongue
    usb_blue = _compound([
        box(74.2, y_sh + 1.1, 157.8, 11.1, 1.4, 1.4),
        box(74.2, y_sh + 1.1, 149.8, 11.1, 1.4, 1.4),
        box(116.7, y_sh + 1.1, 170.8, 11.1, 1.4, 1.4),
        box(116.7, y_sh + 1.1, 159.8, 11.1, 1.4, 1.4),
        _ring_y(44.0, y_sh + 1.0, 154.0, 5.8, 3.5, 1.5),
        _ring_y(44.0, y_sh + 1.0, 165.0, 5.8, 3.5, 1.5),
    ])
    usb_red = _compound([
        box(95.7, y_sh + 1.1, 170.8, 11.1, 1.4, 1.4),
        _ring_y(44.0, y_sh + 1.0, 176.0, 5.8, 3.5, 1.5),
    ])

    # 9. 2x DDR4 DIMMs with dark-gray aluminum heatspreaders + gold contact strips
    dimm_bodies: list[cq.Shape] = []
    for dy_off in (10.0, 20.0):
        dimm = box(mx + 25.0, my + dy_off + 0.5, z_top + 4.0, 131.0, 4.2, 28.0)
        # Subtle top heatsink bevels/notches
        dimm = cut_all(
            dimm,
            [
                box(mx + 56.0, my + dy_off, z_top + 30.5, 68.0, 5.2, 2.0),
            ],
        )
        dimm_bodies.append(dimm)
        rings.append(box(mx + 26.5, my + dy_off + 1.8, z_top + 2.2, 128.0, 1.4, 2.0))

    # 10. Black PCB slots & headers: PCIe x16 (PCI-SIG CEM Fig. 37: 89.0 x 8.0 x 11.25 mm + stainless armor & latch),
    #     2x DIMM sockets, AM4 socket, 24-pin ATX, 8-pin EPS, 4x SATA.
    #     PCIe x16 polarizing key center sits 46.94 mm forward of Mini-ITX Hole C (57.10 mm from rear PCB edge).
    y_pcie_key = (my + _PCIE_HOLE_C_Y) - _PCIE_KEY_FROM_HOLE_C  # 137.90 mm
    pcie_h = _PCIE_SLOT_H
    pcie_y0 = y_pcie_key - 74.40  # 63.50 mm (front housing face)
    pcie_y1 = y_pcie_key + 14.60  # 152.50 mm (rear housing face; total length 89.00 mm)
    rear_cav_y0 = y_pcie_key + _PCIE_KEY_BRIDGE_W / 2.0  # 138.70 mm
    rear_cav_y1 = y_pcie_key + _PCIE_REAR_EDGE_FROM_KEY + 0.40  # 150.45 mm (0.40 mm end clearance)
    front_cav_y1 = y_pcie_key - _PCIE_KEY_BRIDGE_W / 2.0  # 137.10 mm
    front_cav_y0 = y_pcie_key - _PCIE_FRONT_EDGE_FROM_KEY - 0.40  # 65.35 mm (0.40 mm end clearance)
    pcie_slot = cut_all(
        box(p.gpu_slot_x - 4.0, pcie_y0, z_top, 8.0, pcie_y1 - pcie_y0, pcie_h),
        [
            # Rear 11-pin power/control card-edge cavity (11.75 mm; leaves 1.60 mm polarizing key bridge)
            box(p.gpu_slot_x - 1.1, rear_cav_y0, z_top + _PCIE_FINGER_Z_BOT - 0.20, 2.2, rear_cav_y1 - rear_cav_y0, pcie_h - _PCIE_FINGER_Z_BOT + 0.50),
            # Front 71-pin x16 data card-edge cavity (71.75 mm)
            box(p.gpu_slot_x - 1.1, front_cav_y0, z_top + _PCIE_FINGER_Z_BOT - 0.20, 2.2, front_cav_y1 - front_cav_y0, pcie_h - _PCIE_FINGER_Z_BOT + 0.50),
        ],
    )
    # Gigabyte Ultra Durable brushed stainless-steel PCIe armor wrap (0.40 mm shell, zero overlap with pcie_slot)
    pcie_armor = box(
        p.gpu_slot_x - 4.4, pcie_y0 - 0.4, z_top, 8.8, (pcie_y1 - pcie_y0) + 0.8, pcie_h - 0.25
    ).cut(
        box(p.gpu_slot_x - 4.0, pcie_y0, z_top - 0.5, 8.0, pcie_y1 - pcie_y0, pcie_h + 1.0)
    )
    io_metal.append(pcie_armor)
    # Front plastic retention toggle latch (Y = 51.5 .. 63.1 mm, open 2.4 mm center channel for GPU J-hook)
    pcie_latch = fuse_all([
        box(p.gpu_slot_x - 4.4, pcie_y0 - 12.0, z_top, 8.8, 11.6, 10.6),
        box(p.gpu_slot_x - 6.2, pcie_y0 - 12.0, z_top + 1.5, 12.4, 4.0, 9.1),
    ]).cut(
        box(p.gpu_slot_x - 1.2, pcie_y0 - 12.5, z_top + _PCIE_FINGER_Z_BOT - 0.20, 2.4, 12.6, 8.7)
    )
    dimm_sock_a = box(mx + 21.0, my + 9.4, z_top, 139.0, 6.4, 5.0).cut(
        box(mx + 24.5, my + 10.8, z_top + 1.5, 132.0, 3.6, 4.0)
    )
    dimm_sock_b = box(mx + 21.0, my + 19.4, z_top, 139.0, 6.4, 5.0).cut(
        box(mx + 24.5, my + 20.8, z_top + 1.5, 132.0, 3.6, 4.0)
    )
    am4_socket = box(p.cooler_x + 22.0, p.cooler_y + 33.0, z_top, 48.0, 48.0, 3.5)
    atx24_hdr = box(mx + 105.0, my + 1.0, z_top, 52.0, 8.0, 13.0).cut(
        box(mx + 107.0, my + 2.4, z_top + 3.0, 48.0, 5.2, 10.5)
    )
    eps8_hdr = box(mx + 156.0, my + 154.0, z_top, 11.0, 16.0, 12.5).cut(
        box(mx + 157.6, my + 155.6, z_top + 3.0, 7.8, 12.8, 10.0)
    )
    sata_hdrs = [
        box(mx + 46.0 + k * 14.0, my + 1.0, z_top, 12.0, 7.0, 9.5).cut(
            box(mx + 47.5 + k * 14.0, my + 2.2, z_top + 2.5, 9.0, 4.6, 7.5)
        )
        for k in range(4)
    ]
    slots_headers = _compound([pcie_slot, pcie_latch, dimm_sock_a, dimm_sock_b, am4_socket, atx24_hdr, eps8_hdr] + sata_hdrs)

    # 11. 8x warm-amber underside SMD LEDs along front PCB edge directly above light guide lip
    # Light guide lip top is Z = 144.2, PCB underside is Z = 145.0 -> LEDs at Z = 144.35..145.0 (0.15 mm clear!)
    led_xs = [38.0 + k * (138.0 / 7.0) for k in range(8)]
    front_leds = _compound([box(lx - 1.5, my + 0.5, mz - 0.65, 3.0, 2.0, 0.65) for lx in led_xs])

    return HardwareComponent(
        name="HW_Gigabyte_B550I_Motherboard",
        kind="board",
        material="FR-4 PCB / Aluminum / Steel",
        notes="Gigabyte B550I AORUS PRO AX Mini-ITX board with backplate, heatsinks, DDR4, I/O shield, and front LEDs",
        pieces=(
            ("PCB", pcb, (0.10, 0.11, 0.13)),
            ("Copper_Gold_Pads", _compound(rings), (0.80, 0.64, 0.28)),
            ("Backplate_Metal", backplate, (0.30, 0.32, 0.36)),
            ("Rear_NVMe_SSD", nvme_ssd, (0.12, 0.25, 0.19)),
            ("Heatsinks_Shroud", heatsinks, (0.18, 0.20, 0.23)),
            ("IO_Shield", io_shield, (0.24, 0.26, 0.29)),
            ("IO_Ports_Metal", _compound(io_metal), (0.73, 0.75, 0.78)),
            ("IO_Ports_Blue", usb_blue, (0.14, 0.47, 0.85)),
            ("IO_Ports_Red", usb_red, (0.80, 0.18, 0.18)),
            ("DDR4_DIMMs", _compound(dimm_bodies), (0.22, 0.24, 0.28)),
            ("Slots_Headers", slots_headers, (0.12, 0.13, 0.15)),
            ("FrontEdge_LEDs", front_leds, (1.00, 0.70, 0.15)),
        ),
    )


# ============================================================
# 5. Noctua NH-L9a-AM4 Low-Profile CPU Cooler
# ============================================================

def build_hw_noctua_nh_l9a(p: Params) -> HardwareComponent:
    cx0, cy0, cz0 = p.cooler_x, p.cooler_y, p.cooler_z
    cw, cd, hs_h = p.cooler_w, p.cooler_d, p.cooler_hs_h
    fan_s, fan_h = p.cooler_fan_size, p.cooler_fan_h
    mid_x = cx0 + cw / 2.0
    mid_y = cy0 + cd / 2.0

    # 1. Nickel-plated aluminum fin stack (coldplate base + 20 vertical fins + side tie rails)
    base_h = 5.0
    coldplate = box(mid_x - 22.0, mid_y - 22.0, cz0, 44.0, 44.0, base_h)
    n_fins = 20
    fin_t = 1.2
    fin_pitch = (cd - fin_t) / (n_fins - 1)
    fin_z0 = cz0 + base_h
    fin_h = hs_h - base_h
    fin_parts: list[cq.Shape] = [coldplate]
    for i in range(n_fins):
        fy = cy0 + i * fin_pitch
        fin_parts.append(box(cx0, fy, fin_z0, cw, fin_t, fin_h))
    # Subtle left/right vertical stiffening rails locking the fin stack
    fin_parts.append(box(cx0, cy0, fin_z0 + 4.0, 1.2, cd, 6.0))
    fin_parts.append(box(cx0 + cw - 1.2, cy0, fin_z0 + 4.0, 1.2, cd, 6.0))

    # 2. 2x copper U-bend heatpipes emerging from coldplate and running to both fin overhangs
    hp_z = cz0 + 9.5
    hp_front = _sweep_pipe_xy(
        [
            (mid_x - 18.0, mid_y),
            (mid_x - 18.0, cy0 + 4.0),
            (mid_x + 18.0, cy0 + 4.0),
            (mid_x + 18.0, mid_y),
        ],
        z_center=hp_z,
        pipe_d=5.6,
        bend_r=8.5,
    )
    hp_rear = _sweep_pipe_xy(
        [
            (mid_x - 26.0, mid_y),
            (mid_x - 26.0, cy0 + cd - 4.0),
            (mid_x + 26.0, cy0 + cd - 4.0),
            (mid_x + 26.0, mid_y),
        ],
        z_center=hp_z,
        pipe_d=5.6,
        bend_r=9.0,
    )
    heatpipes = _compound([hp_front, hp_rear])

    # 3. Iconic Noctua beige square frame (NF-A9x14)
    fan_y0 = cy0 + (cd - fan_s) / 2.0
    fan_z0 = cz0 + hs_h
    frame_cuts = [cyl_z(mid_x, mid_y, fan_z0 - 1.0, 84.0, fan_h + 2.0)]
    screw_half = 82.5 / 2.0
    for sx in (mid_x - screw_half, mid_x + screw_half):
        for sy in (mid_y - screw_half, mid_y + screw_half):
            frame_cuts.append(cyl_z(sx, sy, fan_z0 - 1.0, 4.3, fan_h + 2.0))
    fan_frame = cut_all(rbox(cx0, fan_y0, fan_z0, fan_s, fan_s, fan_h, r=4.0), frame_cuts)

    # 4. Iconic Noctua maroon-brown fan hub + 4 motor struts + 9 pitched blades
    hub = cyl_z(mid_x, mid_y, fan_z0 + 1.8, 30.0, 10.6)
    struts = []
    for ang in (45.0, 135.0, 225.0, 315.0):
        st = box(mid_x + 14.0, mid_y - 1.8, fan_z0 + 0.4, 28.0, 3.6, 2.0)
        struts.append(st.rotate(cq.Vector(mid_x, mid_y, fan_z0), cq.Vector(mid_x, mid_y, fan_z0 + 1.0), ang))
    blades = _fan_blades_z(mid_x, mid_y, fan_z0 + 7.6, 9, 14.0, 40.4, 15.0, 1.4, 28.0)
    fan_rotor = _compound([hub, blades] + struts)

    return HardwareComponent(
        name="HW_Noctua_NH_L9a_AM4",
        kind="bought",
        material="Nickel Aluminum / Copper / PBT",
        notes="Noctua NH-L9a-AM4 low-profile CPU cooler with 20-fin nickel stack, copper heatpipes, and NF-A9x14 fan",
        pieces=(
            ("FinStack_Nickel", _compound(fin_parts), (0.76, 0.78, 0.81)),
            ("Heatpipes_Copper", heatpipes, (0.78, 0.46, 0.26)),
            ("FanFrame_Beige", fan_frame, (0.80, 0.71, 0.59)),
            ("FanRotor_Maroon", fan_rotor, (0.43, 0.17, 0.15)),
        ),
    )


# ============================================================
# 6. Low-Profile Passive PCIe GPU (Maxsun GT 710 LP class)
# ============================================================

def build_hw_gpu_low_profile(p: Params) -> HardwareComponent:
    z_pcb_top = p.mb_z + p.mb_t
    z_tab_bot = z_pcb_top + p.gpu_bracket_h - 1.2
    pcb_x0 = p.gpu_slot_x - p.gpu_pcb_t / 2.0
    pcb_y0 = p.gpu_fin_y0 - 2.0
    pcb_y1 = p.outer_d - 2.7  # meets inner face of steel bracket

    # 1. Dark PCB card body (PCI-SIG CEM Fig. 37 low-profile height 68.90 mm from finger bottom:
    #    main PCB shoulder sits flush atop 11.25 mm PCIe x16 housing; front J-hook engages latch channel)
    y_pcie_key = (p.mb_y + _PCIE_HOLE_C_Y) - _PCIE_KEY_FROM_HOLE_C  # 137.90 mm
    pcie_h = _PCIE_SLOT_H
    finger_h = pcie_h - _PCIE_FINGER_Z_BOT  # 8.40 mm (CEM Fig. 37 minimum keyway/finger depth)
    pcb = fuse_all([
        box(pcb_x0, pcb_y0, z_pcb_top + pcie_h, p.gpu_pcb_t, pcb_y1 - pcb_y0, 68.90 - finger_h),
        # Front J-shaped retention hook (vertical stem + forward-pointing return barb inside latch channel)
        box(pcb_x0, y_pcie_key - 78.40, z_pcb_top + 4.20, p.gpu_pcb_t, 3.0, pcie_h - 4.20),
        box(pcb_x0, y_pcie_key - 81.40, z_pcb_top + 4.20, p.gpu_pcb_t, 3.0, 3.0),
    ])

    # 2. PCI-SIG CEM Fig. 37 x16 gold edge finger (84.30 mm total: 11.20 mm rear 11-pin power section +
    #    1.90 mm polarizing keyway notch + 71.20 mm front 71-pin data section; 8.40 mm depth to shoulder)
    rear_finger_y0 = y_pcie_key + _PCIE_KEY_W / 2.0  # 138.85 mm
    rear_finger_len = _PCIE_REAR_EDGE_FROM_KEY - _PCIE_KEY_W / 2.0  # 11.20 mm
    front_finger_y0 = y_pcie_key - _PCIE_FRONT_EDGE_FROM_KEY  # 65.75 mm
    front_finger_len = _PCIE_FRONT_EDGE_FROM_KEY - _PCIE_KEY_W / 2.0  # 71.20 mm
    gold_finger = _compound([
        box(pcb_x0, rear_finger_y0, z_pcb_top + _PCIE_FINGER_Z_BOT, p.gpu_pcb_t, rear_finger_len, finger_h),
        box(pcb_x0, front_finger_y0, z_pcb_top + _PCIE_FINGER_Z_BOT, p.gpu_pcb_t, front_finger_len, finger_h),
    ])

    # 3. Anodized black aluminum passive heatsink matching exact params.toml fin envelope
    hs_x0 = pcb_x0 - p.gpu_hs_t
    fin_parts: list[cq.Shape] = [
        box(hs_x0 + p.gpu_hs_t - 4.0, p.gpu_fin_y0, p.gpu_fin_z0, 4.0, p.gpu_fin_y1 - p.gpu_fin_y0, p.gpu_fin_h)
    ]
    y = p.gpu_fin_y0
    fin_t = 2.0
    while y <= p.gpu_fin_y1 - fin_t + 0.05:
        fin_parts.append(box(hs_x0, y, p.gpu_fin_z0, p.gpu_hs_t - 4.0, fin_t, p.gpu_fin_h))
        y += 6.2

    # 4. Brushed stainless-steel low-profile PCI-SIG bracket with HDMI + DVI-D cutouts,
    #    bottom retention tongue, and outward 90-deg L-tab with exact U-shaped screw notch
    l_tab = fuse_all([
        box(13.8, p.outer_d - 2.2, z_tab_bot, 18.4, 12.5, 1.2),
        box(10.0, p.outer_d + 0.1, z_tab_bot, 22.0, 10.2, 1.2),
    ]).cut(
        fuse_all([
            cyl_z(p.rp_gpu_pilot_x, p.outer_d + p.rp_gpu_pilot_y_from_rear, z_tab_bot - 0.5, 4.2, 2.2),
            box(10.0, p.outer_d + 3.0, z_tab_bot - 0.5, 5.6, 4.2, 2.2),
        ])
    )
    faceplate = cut_all(
        box(13.8, p.outer_d - 2.7, 142.5, 18.4, 1.5, z_tab_bot + 1.2 - 142.5),
        [
            box(18.8, p.outer_d - 3.2, 198.0, 6.4, 2.5, 15.0),  # HDMI port window
            box(17.5, p.outer_d - 3.2, 164.0, 9.0, 2.5, 25.0),  # DVI-D port window
            box(16.5, p.outer_d - 3.2, 153.5, 12.0, 2.5, 4.5),  # Lower vent slot
        ],
    )
    # Standard PCI-SIG LP retention tongue terminates ~7.2 mm below PCB top (Z = 139.5, above 8 mm standoffs)
    tongue = box(21.5, p.outer_d - 3.5, 139.5, 4.5, 2.0, 8.0)
    bracket = fuse_all([faceplate, tongue, l_tab])

    # 5. HDMI & DVI-D port housings recessed flush with bracket (Y <= 197.6, zero slide-in collision)
    hdmi_shell = box(19.0, p.outer_d - 13.5, 198.2, 6.0, 11.8, 14.6).cut(
        box(20.0, p.outer_d - 8.0, 199.4, 4.0, 6.8, 12.2)
    )
    dvi_shell = box(17.8, p.outer_d - 14.5, 164.4, 8.4, 12.8, 24.2).cut(
        box(19.0, p.outer_d - 8.5, 166.2, 6.0, 7.2, 20.6)
    )
    dvi_posts = [
        _hex_prism_y(22.0, p.outer_d - 2.2, 161.2, 4.2, 1.0),
        _hex_prism_y(22.0, p.outer_d - 2.2, 191.8, 4.2, 1.0),
    ]
    ports_metal = _compound([hdmi_shell, dvi_shell] + dvi_posts)
    ports_insert = _compound([
        box(21.4, p.outer_d - 7.5, 200.2, 1.2, 5.5, 10.6),
        box(19.6, p.outer_d - 7.5, 167.2, 4.8, 5.0, 18.6),
    ])

    return HardwareComponent(
        name="HW_GPU_LowProfile",
        kind="bought",
        material="FR-4 PCB / Aluminum / Steel",
        notes="Low-profile fanless PCIe GPU with full vertical fin array, HDMI/DVI-D, and PCI-SIG L-bracket",
        pieces=(
            ("PCB", pcb, (0.11, 0.16, 0.14)),
            ("PCIe_GoldFinger", gold_finger, (0.83, 0.69, 0.22)),
            ("Heatsink_Fins", _compound(fin_parts), (0.15, 0.16, 0.18)),
            ("Bracket_Steel", bracket, (0.74, 0.76, 0.79)),
            ("VideoPorts_Shell", ports_metal, (0.64, 0.66, 0.70)),
            ("VideoPorts_Insert", ports_insert, (0.12, 0.13, 0.15)),
        ),
    )


# ============================================================
# 7. 2004A 20x4 Character LCD with PCF8574 I2C Backpack
# ============================================================

def build_hw_lcd_2004a_i2c(p: Params) -> HardwareComponent:
    cx, cz = p.lcd_cx, p.lcd_cz
    pcb_w, pcb_h, pcb_t = p.lcd_pcb_w, p.lcd_pcb_h, p.lcd_pcb_t
    y_pcb = p.lcd_pcb_y

    # 1. Green 2004A PCB with 4x M3 corner mounting holes
    hole_cuts = [
        cyl_y(cx + dx, y_pcb - 0.5, cz + dz, 3.2, pcb_t + 1.0)
        for dx in (-p.lcd_hole_dx, p.lcd_hole_dx)
        for dz in (-p.lcd_hole_dz, p.lcd_hole_dz)
    ]
    pcb = cut_all(box(cx - pcb_w / 2.0, y_pcb, cz - pcb_h / 2.0, pcb_w, pcb_t, pcb_h), hole_cuts)

    # 2. Matte-black display bezel (97 x 40 x 9 mm) with 76 x 25 mm recessed glass pocket
    bw, bh, bd = p.lcd_bezel_w, p.lcd_bezel_h, p.lcd_bezel_d
    vw, vh = 76.0, 25.0
    bezel = box(cx - bw / 2.0, -p.lcd_proud, cz - bh / 2.0, bw, bd, bh).cut(
        box(cx - vw / 2.0, -p.lcd_proud - 0.5, cz - vh / 2.0, vw, 2.2, vh)
    )

    # 3. Recessed deep-blue backlit LCD glass face (76 x 25 mm)
    lcd_glass = box(cx - vw / 2.0 + 0.1, -p.lcd_proud + 1.2, cz - vh / 2.0 + 0.1, vw - 0.2, 0.8, vh - 0.2)

    # 4. Top 16-pin solder header strip + rear 4-pin I2C header
    hdr_x0 = cx - pcb_w / 2.0 + 6.0
    hdr_z0 = cz + pcb_h / 2.0 - 5.0
    pins: list[cq.Shape] = [box(hdr_x0, y_pcb - 1.4, hdr_z0 + 0.8, 41.0, 1.4, 2.5)]
    for k in range(16):
        pins.append(box(hdr_x0 + 1.0 + k * 2.54, y_pcb + pcb_t, hdr_z0 + 1.7, 0.8, 4.2, 0.8))

    # 5. Rear black PCF8574 I2C backpack PCB + IC + 4-pin header
    bp_x0 = cx - pcb_w / 2.0 + 9.0
    bp_y0 = y_pcb + pcb_t + 3.5
    bp_z0 = cz + pcb_h / 2.0 - 23.0
    backpack = fuse_all([
        box(bp_x0, bp_y0, bp_z0, 42.0, 1.6, 19.0),
        box(bp_x0 + 19.0, bp_y0 + 1.6, bp_z0 + 5.0, 11.0, 1.8, 8.0),  # PCF8574 IC
        box(bp_x0 + 34.0, bp_y0 + 1.6, bp_z0 + 4.0, 4.5, 4.5, 10.5),  # 4-pin I2C header block
    ])
    for k in range(4):
        pins.append(box(bp_x0 + 38.5, bp_y0 + 3.4, bp_z0 + 5.2 + k * 2.54, 5.0, 0.8, 0.8))

    # 6. Blue rotary contrast potentiometer on backpack rear
    pot = box(bp_x0 + 4.0, bp_y0 + 1.6, bp_z0 + 4.5, 9.5, 5.2, 9.5).cut(
        cyl_y(bp_x0 + 8.75, bp_y0 + 5.0, bp_z0 + 9.25, 4.6, 2.2)
    )

    return HardwareComponent(
        name="HW_LCD_2004A_I2C",
        kind="bought",
        material="FR-4 PCB / Steel / Glass",
        notes="2004A 20x4 backlit character LCD with black bezel and rear PCF8574 I2C backpack",
        pieces=(
            ("PCB_Green", pcb, (0.11, 0.43, 0.24)),
            ("Bezel_Black", bezel, (0.11, 0.12, 0.13)),
            ("LCD_Screen_Blue", lcd_glass, (0.09, 0.36, 0.74)),
            ("Header_Pins", _compound(pins), (0.80, 0.68, 0.28)),
            ("I2C_Backpack_Black", backpack, (0.12, 0.13, 0.15)),
            ("Contrast_Pot_Blue", pot, (0.12, 0.48, 0.88)),
        ),
    )


# ============================================================
# 8. Waveshare RP2040-Zero USB-to-I2C MCU Board
# ============================================================

def build_hw_rp2040_zero(p: Params) -> HardwareComponent:
    rx, rz = p.rp_x, p.rp_z + 0.05  # 0.05 mm clear of shelf floor
    rl, rh = p.rp_l, p.rp_h
    y_pcb = p.iy0 + 1.0  # Y = 5.0..6.6 (clears front wall Y = 4.0 and back stop wall Y = 9.2)
    pcb_t = 1.6

    # 1. Deep-blue compact PCB (23.5 x 18 x 1.6 mm)
    pcb = box(rx, y_pcb, rz, rl, pcb_t, rh)

    # 2. Silver USB-C receptacle exiting +X (Z = 153.65..162.65 clears right shelf lip Z <= 152.6)
    usbc_z0 = rz + rh / 2.0 - 4.45
    usbc = _rbox_x(rx + rl - 5.2, y_pcb + pcb_t, usbc_z0, 7.2, 2.5, 8.9, r=1.1).cut(
        _rbox_x(rx + rl - 3.0, y_pcb + pcb_t + 0.4, usbc_z0 + 0.45, 5.5, 1.7, 8.0, r=0.7)
    )

    # 3. Black RP2040 QFN IC + flash IC on +Y component face
    ic_parts = [
        box(rx + 6.5, y_pcb + pcb_t, rz + 5.5, 7.0, 0.9, 7.0),     # RP2040 QFN-56
        box(rx + 2.0, y_pcb + pcb_t, rz + 6.5, 3.2, 0.9, 5.0),     # QSPI Flash
    ]

    # 4. Tiny silver BOOT & RESET tactile microswitches
    switches = _compound([
        box(rx + 14.5, y_pcb + pcb_t, rz + 2.2, 3.0, 1.3, 2.2),
        box(rx + 14.5, y_pcb + pcb_t, rz + rh - 4.4, 3.0, 1.3, 2.2),
    ])

    # 5. Gold castellated edge pads along top and bottom edges (9 per side, 2.54 mm pitch)
    pads: list[cq.Shape] = []
    for k in range(9):
        px = rx + 1.2 + k * 2.54
        pads.append(box(px, y_pcb - 0.05, rz - 0.05, 1.2, pcb_t + 0.1, 1.1))
        pads.append(box(px, y_pcb - 0.05, rz + rh - 1.05, 1.2, pcb_t + 0.1, 1.1))

    return HardwareComponent(
        name="HW_RP2040_Zero",
        kind="board",
        material="FR-4 PCB / Steel",
        notes="Waveshare RP2040-Zero USB-to-I2C bridge MCU with +X USB-C port and castellated pads",
        pieces=(
            ("PCB_Blue", pcb, (0.08, 0.28, 0.58)),
            ("USBC_Receptacle", usbc, (0.76, 0.78, 0.82)),
            ("RP2040_IC", _compound(ic_parts), (0.10, 0.11, 0.12)),
            ("Switches_Silver", switches, (0.83, 0.85, 0.88)),
            ("Castellated_Pads", _compound(pads), (0.83, 0.69, 0.22)),
        ),
    )


# ============================================================
# 9. Illuminated Panel-Mount Switches (12 mm Reset + 16 mm Power)
# ============================================================

def build_hw_illuminated_switches(p: Params) -> HardwareComponent:
    x12, z12 = p.btn12_cx, p.btn12_cz
    x16, z16 = p.btn16_cx, p.btn16_cz

    # 12 mm Reset switch (stainless bezel, barrel, actuator cap, rear hex nut)
    b12_bezel = fuse_all([
        cone_y(x12, -2.4, z12, 14.4, 15.5, 0.8),
        cyl_y(x12, -1.6, z12, 15.5, 1.55),
    ]).cut(cyl_y(x12, -2.6, z12, 10.8, 1.4))
    b12_cap = cyl_y(x12, -2.7, z12, 8.8, 1.6)
    b12_barrel = cyl_y(x12, -0.05, z12, 11.8, 16.5)
    b12_nut = _hex_prism_y(x12, p.wall + 0.1, z12, 14.6, 2.7).cut(cyl_y(x12, p.wall, z12, 11.8, 3.0))
    b12_led = _ring_y(x12, -2.45, z12, 10.6, 9.0, 1.1)
    b12_rear = cyl_y(x12, 16.45, z12, 10.4, 4.0)
    b12_pins = [
        box(x12 + dx - 0.4, 20.45, z12 + dz - 0.9, 0.8, 4.5, 1.8)
        for dx, dz in ((-3.0, 2.2), (3.0, 2.2), (-3.0, -2.2), (3.0, -2.2))
    ]

    # 16 mm Power switch (stainless bezel, barrel, actuator cap, rear hex nut, blue ring + power glyph)
    b16_bezel = fuse_all([
        cone_y(x16, -2.9, z16, 19.8, 21.1, 0.9),
        cyl_y(x16, -2.0, z16, 21.1, 1.95),
    ]).cut(cyl_y(x16, -3.1, z16, 14.8, 1.6))
    b16_cap = cyl_y(x16, -3.2, z16, 12.6, 1.8)
    b16_barrel = cyl_y(x16, -0.05, z16, 15.8, 24.0)
    b16_nut = _hex_prism_y(x16, p.wall + 0.1, z16, 19.0, 3.0).cut(cyl_y(x16, p.wall, z16, 15.8, 3.4))
    b16_ring = _ring_y(x16, -2.95, z16, 14.6, 12.8, 1.2)
    # Standby power glyph (broken circle + top vertical bar) on front actuator face
    glyph_arc = _ring_y(x16, -3.45, z16 - 0.2, 6.8, 5.2, 0.35).cut(
        box(x16 - 1.8, -3.6, z16 + 1.2, 3.6, 0.8, 3.0)
    )
    glyph_bar = box(x16 - 0.45, -3.45, z16 + 0.4, 0.9, 0.35, 3.6)
    b16_led = _compound([b16_ring, glyph_arc, glyph_bar])
    b16_rear = cyl_y(x16, 23.95, z16, 14.0, 4.5)
    b16_pins = [
        box(x16 + dx - 0.4, 28.45, z16 + dz - 1.1, 0.8, 4.8, 2.2)
        for dx, dz in ((-4.2, 3.0), (4.2, 3.0), (-4.2, -3.0), (4.2, -3.0), (0.0, 0.0))
    ]

    stainless = _compound([
        b12_bezel, b12_cap, b12_barrel, b12_nut,
        b16_bezel, b16_cap, b16_barrel, b16_nut,
    ])
    rear_bodies = _compound([b12_rear, b16_rear])
    terminals = _compound(b12_pins + b16_pins)

    return HardwareComponent(
        name="HW_Illuminated_Switches",
        kind="bought",
        material="Stainless Steel / Polycarbonate",
        notes="12 mm green LED Reset and 16 mm blue LED Power momentary stainless panel-mount switches",
        pieces=(
            ("Stainless_Bodies_Nuts", stainless, (0.78, 0.80, 0.83)),
            ("Reset_LED_Green", b12_led, (0.13, 0.83, 0.42)),
            ("Power_LED_Blue", b16_led, (0.12, 0.62, 1.00)),
            ("Rear_Housings", rear_bodies, (0.12, 0.13, 0.15)),
            ("Terminal_Pins", terminals, (0.83, 0.69, 0.22)),
        ),
    )


# ============================================================
# Master Builder
# ============================================================

def build_hardware_components(p: Params) -> list[HardwareComponent]:
    """Build all 9 multi-piece off-the-shelf hardware assemblies."""
    return [
        build_hw_fs304_12g(p),
        build_hw_hdplex_250w_gan(p),
        build_hw_iec_c14_inlet(p),
        build_hw_b550i_motherboard(p),
        build_hw_noctua_nh_l9a(p),
        build_hw_gpu_low_profile(p),
        build_hw_lcd_2004a_i2c(p),
        build_hw_rp2040_zero(p),
        build_hw_illuminated_switches(p),
    ]
