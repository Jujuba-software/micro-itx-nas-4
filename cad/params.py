# SPDX-License-Identifier: MIT
"""Load and validate master CAD parameters from params.toml."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import tomllib

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PARAMS_PATH = REPO_ROOT / "params.toml"


class Params(SimpleNamespace):
    """Typed parameter bag loaded from params.toml with derived coordinates."""


def load_params(path: Path | str = DEFAULT_PARAMS_PATH) -> Params:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Parameter file not found: {p}")
    raw = tomllib.loads(p.read_text(encoding="utf-8"))

    proj = raw["project"]
    enc = raw["enclosure"]
    fast = raw["fasteners"]
    vent = raw["ventilation"]
    fp = raw["filter_pockets"]
    hdd = raw["hdd_cage"]
    psu = raw["psu"]
    mb = raw["motherboard"]
    lg = raw["light_guide"]
    gpu = raw["gpu"]
    cool = raw["cooler"]
    front = raw["front_panel"]
    uf = raw["upper_frame"]
    rpl = raw["rear_plate"]
    rfo = raw["rear_fan_overlay"]
    wp = raw["wifi_plug"]
    tess = raw["tessellation"]

    wall = float(enc["wall"])
    in_w, in_d = float(enc["in_w"]), float(enc["in_d"])
    lower_h, deck_t, upper_h = float(enc["lower_h"]), float(enc["deck_t"]), float(enc["upper_h"])
    outer_w = in_w + 2.0 * wall
    outer_d = in_d + 2.0 * wall
    ix0 = iy0 = iz0 = wall
    deck_z = iz0 + lower_h
    upper_z0 = deck_z + deck_t
    lid_z = upper_z0 + upper_h

    cage_w, cage_h = float(hdd["width"]), float(hdd["height"])
    cage_bezel_d, cage_metal_d = float(hdd["bezel_d"]), float(hdd["metal_d"])
    cage_x = float(enc["left_col_w"]) + float(hdd["side_clearance_x"])
    cage_z = iz0 + float(hdd["rail_clearance_z"])
    cage_body_end_y = cage_bezel_d + cage_metal_d
    div_x = cage_x + cage_w + float(hdd["side_clearance_x"])
    fan_w, fan_h = float(hdd["fan_w"]), float(hdd["fan_h"])
    fan_x = cage_x + cage_w - float(hdd["fan_offset_from_right"]) - fan_w
    fan_z = cage_z + float(hdd["fan_offset_from_bottom"])

    psu_w, psu_h, psu_d = float(psu["width"]), float(psu["height"]), float(psu["depth"])
    psu_x = div_x + float(psu["x_from_divider"])
    psu_y = iy0 + float(psu["y_from_inner_front"])
    psu_z = iz0 + float(psu["z_from_inner_floor"])

    mb_w, mb_d, mb_t = float(mb["width"]), float(mb["depth"]), float(mb["pcb_t"])
    mb_x = float(mb["x_origin"])
    mb_y = iy0 + in_d - mb_d
    mb_z = upper_z0 + float(mb["standoff_h"])

    gpu_bracket_y_outer = outer_d - float(gpu["bracket_y_inset"])
    lcd_cz = upper_z0 + upper_h / 2.0 + float(front["lcd_cz_offset"])

    return Params(
        # Project
        project_name=str(proj["name"]),
        project_title=str(proj["title"]),
        version=str(proj["version"]),
        # Enclosure
        wall=wall,
        corner_r=float(enc["corner_radius"]),
        left_col_w=float(enc["left_col_w"]),
        in_w=in_w,
        in_d=in_d,
        lower_h=lower_h,
        deck_t=deck_t,
        upper_h=upper_h,
        outer_w=outer_w,
        outer_d=outer_d,
        ix0=ix0,
        iy0=iy0,
        iz0=iz0,
        deck_z=deck_z,
        upper_z0=upper_z0,
        lid_z=lid_z,
        foot_h=float(enc["foot_h"]),
        foot_bot_d=float(enc["foot_bot_d"]),
        foot_top_d=float(enc["foot_top_d"]),
        foot_inset=float(enc["foot_inset"]),
        foot_pocket_d=float(enc["foot_pocket_d"]),
        foot_pocket_h=float(enc["foot_pocket_h"]),
        # Fasteners
        m3_pilot_d=float(fast["m3_pilot_d"]),
        m3_clear_d=float(fast["m3_clear_d"]),
        m5_pilot_d=float(fast["m5_pilot_d"]),
        m5_clear_d=float(fast["m5_clear_d"]),
        m25_clear_d=float(fast["m25_clear_d"]),
        m25_csk_d=float(fast["m25_csk_d"]),
        shcs_m3_cb_d=float(fast["shcs_m3_cb_d"]),
        shcs_m3_cb_depth=float(fast["shcs_m3_cb_depth"]),
        shcs_m3_chamfer=float(fast["shcs_m3_chamfer"]),
        shcs_bridge_step=float(fast["shcs_bridge_step"]),
        # Ventilation
        slat_w=float(vent["slat_w"]),
        slat_pitch=float(vent["slat_pitch"]),
        lower_left_slats=int(vent["lower_left_slats"]),
        lower_right_slats=int(vent["lower_right_slats"]),
        lower_front_slats=int(vent["lower_front_slats"]),
        upper_left_slats=int(vent["upper_left_slats"]),
        upper_right_slats=int(vent["upper_right_slats"]),
        rear_slats=int(vent["rear_slats"]),
        top_slats=int(vent["top_slats"]),
        floor_slots_y=tuple(
            float(vent["floor_slot_y0"]) + i * float(vent["floor_slot_pitch"])
            for i in range(int(vent["floor_slot_count"]))
        ),
        floor_slot_dy=float(vent["floor_slot_dy"]),
        # Filter pockets
        fp_slot_d=float(fp["slot_d"]),
        fp_lip_t=float(fp["lip_t"]),
        fp_depth=float(fp["slot_d"]) + float(fp["lip_t"]),
        fp_rail_w=float(fp["rail_w"]),
        fp_lower_side_rail=float(fp["lower_side_rail"]),
        fp_lower_front_rail=float(fp["lower_front_rail"]),
        fp_upper_side_rail=float(fp["upper_side_rail"]),
        fp_top_rect=(float(fp["top_x0"]), float(fp["top_x1"]), float(fp["top_y0"]), float(fp["top_y1"])),
        fp_lower_left=(float(fp["lower_left_y0"]), float(fp["lower_left_y1"]), float(fp["lower_left_z0"])),
        fp_lower_front=(float(fp["lower_front_x0"]), float(fp["lower_front_x1"]), float(fp["lower_front_z0"])),
        fp_lower_right=(float(fp["lower_right_y0"]), float(fp["lower_right_y1"]), float(fp["lower_right_z0"])),
        fp_upper_left_y=(float(fp["upper_left_y0"]), float(fp["upper_left_y1"])),
        fp_upper_right_y=(float(fp["upper_right_y0"]), float(fp["upper_right_y1"])),
        fp_upper_z=(float(fp["upper_z0"]), float(fp["upper_z1"])),
        # HDD cage
        cage_w=cage_w,
        cage_h=cage_h,
        cage_bezel_d=cage_bezel_d,
        cage_metal_d=cage_metal_d,
        cage_fan_d=float(hdd["fan_d"]),
        cage_x=cage_x,
        cage_y=0.0,
        cage_z=cage_z,
        cage_body_end_y=cage_body_end_y,
        div_x=div_x,
        divider_t=float(hdd["divider_t"]),
        cable_notch_h=float(hdd["cable_notch_h"]),
        hdd_bolt_from_rear=float(hdd["bolt_from_rear_stop"]),
        hdd_bolt_from_top=float(hdd["bolt_from_top"]),
        fan_w=fan_w,
        fan_h=fan_h,
        fan_x=fan_x,
        fan_z=fan_z,
        # PSU & IEC C14
        psu_w=psu_w,
        psu_h=psu_h,
        psu_d=psu_d,
        psu_x=psu_x,
        psu_y=psu_y,
        psu_z=psu_z,
        iec_cx=psu_x + psu_w / 2.0,
        iec_cz=psu_z + psu_h + float(psu["iec_z_above_psu"]),
        iec_cutout_w=float(psu["iec_cutout_w"]),
        iec_cutout_h=float(psu["iec_cutout_h"]),
        iec_hole_pitch=float(psu["iec_hole_pitch"]),
        # Motherboard
        mb_w=mb_w,
        mb_d=mb_d,
        mb_t=mb_t,
        mb_bp_t=float(mb["backplate_t"]),
        mb_standoff_h=float(mb["standoff_h"]),
        mb_standoff_d=float(mb["standoff_d"]),
        mb_x=mb_x,
        mb_y=mb_y,
        mb_z=mb_z,
        itx_holes=tuple((float(x), float(y)) for x, y in mb["itx_holes"]),
        # Light guide
        lg_x0=float(lg["x0"]),
        lg_w=float(lg["width"]),
        lg_z_bot=float(lg["z_bot"]),
        lg_z_top=float(lg["z_top"]),
        lg_z_lip_top=float(lg["z_lip_top"]),
        lg_main_d=float(lg["main_depth"]),
        lg_lip_d=float(lg["lip_depth"]),
        lg_interlock_y0=float(lg["interlock_y0"]),
        lg_interlock_dy=float(lg["interlock_dy"]),
        lg_interlock_dz=float(lg["interlock_dz"]),
        # GPU
        gpu_slot_x=mb_x + float(gpu["slot_x_offset"]),
        gpu_pcb_t=float(gpu["pcb_t"]),
        gpu_hs_t=float(gpu["heatsink_t"]),
        gpu_bracket_h=float(gpu["bracket_h"]),
        gpu_fin_z0=mb_z + mb_t + float(gpu["fin_z_above_pcb"]),
        gpu_fin_h=float(gpu["fin_h"]),
        gpu_bracket_y_outer=gpu_bracket_y_outer,
        gpu_fin_y0=gpu_bracket_y_outer - float(gpu["fin_reach_from_bracket"]),
        gpu_fin_y1=gpu_bracket_y_outer - float(gpu["fin_rear_inset"]),
        # Cooler
        cooler_x=mb_x + float(cool["x_from_mb"]),
        cooler_y=mb_y + float(cool["y_from_mb"]),
        cooler_z=mb_z + mb_t + float(cool["z_above_pcb"]),
        cooler_w=float(cool["width"]),
        cooler_d=float(cool["depth"]),
        cooler_hs_h=float(cool["heatsink_h"]),
        cooler_fan_size=float(cool["fan_size"]),
        cooler_fan_h=float(cool["fan_h"]),
        # Front panel
        lcd_pcb_w=float(front["lcd_pcb_w"]),
        lcd_pcb_h=float(front["lcd_pcb_h"]),
        lcd_pcb_t=float(front["lcd_pcb_t"]),
        lcd_bezel_w=float(front["lcd_bezel_w"]),
        lcd_bezel_h=float(front["lcd_bezel_h"]),
        lcd_bezel_d=float(front["lcd_bezel_d"]),
        lcd_proud=float(front["lcd_proud"]),
        lcd_pcb_y=float(front["lcd_bezel_d"]) - float(front["lcd_proud"]),
        lcd_backpack_d=float(front["lcd_backpack_d"]),
        lcd_cx=ix0 + float(front["lcd_cx_from_inner_left"]),
        lcd_cz=lcd_cz,
        lcd_hole_dx=float(front["lcd_hole_dx"]),
        lcd_hole_dz=float(front["lcd_hole_dz"]),
        rp_l=float(front["rp2040_l"]),
        rp_h=float(front["rp2040_h"]),
        rp_t=float(front["rp2040_t"]),
        rp_x=float(front["rp2040_x"]),
        rp_z=float(front["rp2040_z"]),
        btn12_cx=float(front["btn12_cx"]),
        btn12_cz=lcd_cz,
        btn12_hole_d=float(front["btn12_hole_d"]),
        btn16_cx=float(front["btn16_cx"]),
        btn16_cz=lcd_cz,
        btn16_hole_d=float(front["btn16_hole_d"]),
        # Upper frame
        upper_tab_holes=tuple((float(x), float(y)) for x, y in uf["tab_holes"]),
        # Rear plate
        rp_skirt_t=float(rpl["skirt_t"]),
        rp_mobo_relief=(float(rpl["mobo_relief_x0"]), float(rpl["mobo_relief_x1"]), float(rpl["mobo_relief_z0"]), float(rpl["mobo_relief_z1"])),
        rp_mobo_window=(float(rpl["mobo_window_x0"]), float(rpl["mobo_window_x1"]), float(rpl["mobo_window_z0"]), float(rpl["mobo_window_z1"])),
        rp_gpu_cutout_x=(float(rpl["gpu_cutout_x0"]), float(rpl["gpu_cutout_x1"])),
        rp_gpu_relief_z0=float(rpl["gpu_relief_z0"]),
        rp_gpu_skirt_h=float(rpl["gpu_skirt_h"]),
        rp_gpu_boss_x0=float(rpl["gpu_boss_x0"]),
        rp_gpu_boss_w=float(rpl["gpu_boss_w"]),
        rp_gpu_boss_dy=float(rpl["gpu_boss_dy"]),
        rp_gpu_pilot_x=float(rpl["gpu_pilot_x"]),
        rp_gpu_pilot_y_from_rear=float(rpl["gpu_pilot_y_from_rear"]),
        rp_gpu_ear_slot_x0=float(rpl["gpu_ear_slot_x0"]),
        rp_gpu_ear_slot_h=float(rpl["gpu_ear_slot_h"]),
        rp_filter_rect=(float(rpl["filter_x0"]), float(rpl["filter_x1"]), float(rpl["filter_z0"]), float(rpl["filter_z1"])),
        # Rear fan overlay
        rfo_mesh_d=float(rfo["mesh_pocket_d"]),
        rfo_outer_t=float(rfo["outer_wall_t"]),
        rfo_seam_overlap=float(rfo["seam_overlap"]),
        rfo_corner_r=float(rfo["corner_radius"]),
        rfo_fan_cz=float(rfo["fan_cz"]),
        rfo_pitch=float(rfo["fan_screw_pitch"]),
        rfo_exhaust_d=float(rfo["exhaust_d"]),
        rfo_mesh_hw=float(rfo["mesh_half_w"]),
        rfo_mesh_ch=float(rfo["mesh_corner_cut"]),
        # Wi-Fi plug
        wp_cx=float(wp["cx"]),
        wp_cz=float(wp["cz"]),
        wp_pitch=float(wp["lobe_pitch"]),
        wp_y_shield_out=float(wp["shield_outer_y"]),
        wp_cap_t=float(wp["cap_t"]),
        wp_cap_lobe_d=float(wp["cap_lobe_d"]),
        wp_cap_waist_w=float(wp["cap_waist_w"]),
        wp_neck_len=float(wp["neck_len"]),
        wp_neck_lobe_d=float(wp["neck_lobe_d"]),
        wp_neck_waist_w=float(wp["neck_waist_w"]),
        wp_barb_lobe_d=float(wp["barb_lobe_d"]),
        wp_barb_ramp_len=float(wp["barb_ramp_len"]),
        wp_barb_land_len=float(wp["barb_land_len"]),
        wp_nose_tip_d=float(wp["nose_tip_d"]),
        wp_nose_len=float(wp["nose_len"]),
        wp_core_d=float(wp["core_d"]),
        # Tessellation
        mesh_tol=float(tess["mesh_tolerance"]),
        ang_tol=float(tess["angular_tolerance"]),
        viewer_tol=float(tess["viewer_tolerance"]),
        viewer_ang_tol=float(tess["viewer_angular_tolerance"]),
    )
