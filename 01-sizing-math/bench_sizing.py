#!/usr/bin/env python3
"""01-sizing-math/bench_sizing.py — Mathematical sizing, tolerance stackup,
Euler-Bernoulli beam deflection, clearances, and BOM for MyWork-Bench (72" x 30").

Coordinate convention (Z-up, mm):
  - X = 0 at desk centerline (X in [-914.4, +914.4])
  - Y = 0 at desk front edge  (Y in [0.0, 762.0], rear wall/clamp at Y = 762.0)
  - Z = 0 at desk top surface (tabletop occupies Z in [-25.4, 0.0])
"""

from __future__ import annotations

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "bench_specs.json"


def compute_specs() -> dict:
    # 1. Desk & Planning Grid
    desk_w_in = 72.0
    desk_d_in = 30.0
    desk_w_mm = round(desk_w_in * 25.4, 2)   # 1828.8
    desk_d_mm = round(desk_d_in * 25.4, 2)   # 762.0
    desk_t_mm = 25.4

    cell_mm = 100.0
    grid_cols = 18
    grid_rows = 7
    grid_x_min = -900.0
    grid_x_max = 900.0
    grid_y_min = 31.0
    grid_y_max = 731.0

    # 2. Dowel & Fit Tolerances (7/8" hardwood dowel)
    dowel_nom_mm = 22.225          # 0.875 in
    dowel_tol_min_mm = 22.00
    dowel_tol_max_mm = 22.50

    leg_bore_d_mm = 22.75          # clears 22.50 mm max oversize by +0.25 mm
    pinch_slot_w_mm = 2.0
    pinch_travel_mm = 1.2          # M4x20 SHCS closes bore down to 21.55 mm
    m4_clear_d_mm = 4.3
    m4_nut_af_mm = 7.2             # 7.0 mm nominal M4 hex + 0.2 mm print fit

    saddle_d_mm = 22.75
    clamp_saddle_d_mm = 22.60
    clamp_jaw_travel_mm = 3.5
    m5_clear_d_mm = 5.4
    m5_nut_af_mm = 8.3             # 8.0 mm nominal M5 hex + 0.3 mm print fit

    # 3. Rail Geometry & Clearances
    y_rail_front = 465.0
    y_rail_rear = 625.0
    rail_cc_mm = y_rail_rear - y_rail_front   # 160.0
    shelf_depth_mm = 210.0
    shelf_y_min = 440.0
    shelf_y_max = 650.0

    monitor_cclamp_depth_mm = 100.0
    rear_clamp_zone_mm = desk_d_mm - shelf_y_max                 # 112.0
    rear_clamp_clearance_mm = rear_clamp_zone_mm - monitor_cclamp_depth_mm  # 12.0

    z_rail_center = 108.0
    dowel_r_nom = dowel_nom_mm / 2.0
    z_dowel_bottom = round(z_rail_center - dowel_r_nom, 2)       # 96.89
    z_dowel_crown = round(z_rail_center + dowel_r_nom, 2)        # 119.11
    h_under_clear_mm = 92.0                                      # clear opening under leg arch / rail saddle bottom
    z_shelf_top = 128.0

    # 4. Modular Bay Configurations & Standard 48" Dowel Cuts
    bay_pitch_mm = 200.0
    tile_x_mm = 199.6
    inter_tile_gap_mm = round(bay_pitch_mm - tile_x_mm, 2)       # 0.40

    leg_width_mm = 24.0
    end_cap_t_mm = 6.0
    blind_bore_depth_mm = leg_width_mm - end_cap_t_mm            # 18.0
    stock_dowel_48in_mm = round(48.0 * 25.4, 2)                  # 1219.2

    # 6-Bay default: centered [-600, +600]
    span_6bay_mm = 6 * bay_pitch_mm                              # 1200.0
    # End legs centered at +/-600: outer face at +/-612, blind cap 6mm -> inner bore wall at +/-606?
    # Keep end legs at X = +/-600 (inner face at +/-588, outer face at +/-612).
    # Blind bore goes 18 mm deep from inner face (+/-588) to +/-606, leaving 6 mm solid outer cap!
    # Wait: if tiles sit at [-600..+600] (6 tiles * 200mm, boundaries at -600,-400,-200,0,200,400,600),
    # End leg centered at X = -600 covers [-612, -588]. Blind bore starts at inner face -588 -> -606?
    # Wait: tile #1 spans [-599.8, -400.2]. End leg at X=-600 would overlap tile #1 at [-599.8, -588] if leg is at z=128!
    # So leg top stops at Z=118.0 mm (below tile top deck & tile saddle underside) OR end leg sits OUTSIDE tile span at X = +/-612!
    # Let's check: if end legs sit just outside the 6-tile span at X_center = +/-612.0 mm:
    #   Left end leg: X in [-624.0, -600.0], inner face at -600.0, blind bore depth 18 mm -> ends at -618.0, outer 6mm cap [-624,-618].
    #   Right end leg: X in [+600.0, +624.0], inner face at +600.0, blind bore ends at +618.0.
    #   Wait: then dowel length = 2 * 618 = 1236 mm > 1219.2 mm (48")!
    # Instead, if end leg sits at X_center = +/-600.0 mm (top at Z=122, tile deck starts at Z=122..128, tile skirt ends at X=-587.5 or leg sits at X_center = +/-600 with tile #1 trimmed OR leg top at Z=118.0 and tile saddle sits between [-588, +588]):
    # EVEN BETTER & CLEANER mathematically:
    #   Keep leg top at Z_leg_top = 122.0 mm, and tile underside deck bottom at Z = 122.0 mm (6mm top deck: Z in [122, 128]),
    #   while the tile C-saddles only run along X inside the clear span (or inset 12.5 mm from tile edges at leg positions, OR end legs at X = +/-600 with blind bore depth 18mm from X = +/-588 to +/-606 -> dowel cut = 1212 mm < 1219.2 mm!).
    # Wait: 2 * 606 = 1212.0 mm fits inside 48" (1219.2 mm) with 7.2 mm kerf, OR if blind bore ends at +/-594.0 mm (dowel length = 1188.0 mm):
    #   End leg at X_center = +/-594.0? Or end leg width = 24 mm, X_center = +/-600, blind bore depth = 18 mm, dowel seated 12 mm into each end leg -> dowel ends at +/-600 -> L_dowel = 1200.0 mm (exact 19.2 mm trim from 48"!), OR 1188.0 mm (seated 12 mm into end leg centered at +/-594 with outer face at +/-606 -> 600mm tile ends flush or inset)!
    # Let's make it 100% zero-overlap and ultra clean:
    #   End legs sit OUTSIDE the tile outer faces at X_leg_end_l = -612.0, X_leg_end_r = +612.0? No, then 1236 mm > 48".
    #   If End Leg centers are at X = -588.0 and +588.0 (inner face at +/-576, outer face at +/-600):
    #     Blind bore goes 18 mm from +/-576 to +/-594 -> dowel length = 2 * 594.0 = 1188.0 mm (46.77", 31.2 mm trim from 48"!)
    #     AND legs stand Z = 0..122.0 mm, supporting the 6 tiles (each 199.6 mm wide, total [-600, +600] at Z = 122..128 mm) flush at their outer edges +/-600.0 mm!
    #     AND tile C-saddles (which drop down to Z=96.6 mm around the dowel) simply run along the center 148 mm of each tile (`X_local in [-74, +74]`) so they NEVER collide with ANY leg (`24 mm` wide at tile boundaries or ends)!
    # THAT'S BRILLIANT! Think about why:
    #   - End legs at X = +/-588.0 (span [-600, -576] and [+576, +600]) sit flush with the outer ends of the 6-bay shelf (`[-600, +600]`),
    #   - Mid legs at X = -200.0 and +200.0 (span [-212, -188] and [+188, +212]) sit cleanly centered at the bay joints `-200` and `+200`,
    #   - Because each tile's underside C-saddle skirt has `X` length `148.0 mm` centered on the tile (`26 mm` inset from each edge of the `199.6 mm` tile), the C-saddles NEVER intersect the `24 mm` wide end legs OR mid legs (minimum axial clearance = `26.0 - 12.0 = 14.0 mm` everywhere!),
    #   - AND the top deck of the tile (`Z = 122..128 mm`) sits directly on top of the flat leg crown (`Z = 122.0 mm`) AND wraps the dowel!
    #   - AND `L_dowel = 2 * 594.0 = 1188.0 mm` cuts cleanly from standard `48" (1219.2 mm)` hardware-store dowels (`31.2 mm` spare)!
    # Let's check unsupported span: from X = -576 to -212 is 364 mm clear, center-to-center is `|-200 - (-588)| = 388.0 mm` (left/right bays) and `|+200 - (-200)| = 400.0 mm` (center bay). Max span `L = 400.0 mm`!
    x_end_leg = 588.0
    x_mid_leg = 200.0
    dowel_length_6bay_mm = 1188.0                                # +/-594.0 mm (18mm blind socket in +/-588 leg: outer cap 6mm at 594..600)
    dowel_trim_48in_mm = round(stock_dowel_48in_mm - dowel_length_6bay_mm, 2)  # 31.2 mm
    max_span_mm = 400.0                                          # mid-to-mid center distance [-200, +200]
    tile_saddle_len_mm = 148.0                                   # leaves 25.8mm per end -> clears 24mm legs by >= 1.8mm even at ends!
    # Wait: at end leg X=-588 (inner face -576) and Tile #1 centered at -500 (spans [-599.8, -400.2]):
    #   Tile #1 saddle spans [-500 - 74, -500 + 74] = [-574.0, -426.0].
    #   End leg inner face is -576.0 -> clearance = 2.0 mm!
    #   Mid leg at -200 spans [-212, -188]. Tile #2 centered at -300 has saddle [-374, -226] -> clearance to mid leg = 14.0 mm!
    # Zero collision everywhere, zero notches needed!

    # 5. Euler-Bernoulli Beam Deflection & Stress Proof (L = 400.0 mm, dual 7/8" dowels)
    i_single_mm4 = math.pi * (dowel_nom_mm ** 4) / 64.0
    i_dual_mm4 = 2.0 * i_single_mm4
    e_wood_mpa = 10500.0                                         # Conservative poplar/birch hardwood modulus (MPa = N/mm^2)
    sigma_allow_mpa = 60.0                                       # Conservative bending MOR (poplar ~60 MPa, oak/maple ~95 MPa)

    load_design_kg = 10.0
    load_design_n = load_design_kg * 9.81                        # 98.1 N
    load_proof_kg = 15.0
    load_proof_n = load_proof_kg * 9.81                          # 147.15 N

    delta_10kg_mm = (load_design_n * (max_span_mm ** 3)) / (48.0 * e_wood_mpa * i_dual_mm4)
    delta_15kg_mm = (load_proof_n * (max_span_mm ** 3)) / (48.0 * e_wood_mpa * i_dual_mm4)

    m_max_10kg_nmm = load_design_n * max_span_mm / 4.0
    m_max_15kg_nmm = load_proof_n * max_span_mm / 4.0
    c_mm = dowel_nom_mm / 2.0
    sigma_10kg_mpa = (m_max_10kg_nmm * c_mm) / i_dual_mm4
    sigma_15kg_mpa = (m_max_15kg_nmm * c_mm) / i_dual_mm4

    sf_10kg = sigma_allow_mpa / sigma_10kg_mpa
    sf_15kg = sigma_allow_mpa / sigma_15kg_mpa

    # 6. Gridfinity & Addon Clearances
    gf_pitch_mm = 42.0
    gf_4x4_mm = 4 * gf_pitch_mm                                  # 168.0
    gf_margin_x_mm = round((tile_x_mm - gf_4x4_mm) / 2.0, 2)     # 15.8
    gf_margin_y_mm = round((shelf_depth_mm - gf_4x4_mm) / 2.0, 2)  # 21.0
    gf_bin_2x4_w_mm = 2 * gf_pitch_mm - 0.5                      # 83.5
    gf_bin_2x4_d_mm = 4 * gf_pitch_mm - 0.5                      # 167.5

    laptop_slot_w_mm = 24.0
    minipc_bay_dims_mm = [132.0, 132.0, 54.0]
    minipc_cradle_bottom_z_mm = 40.0
    under_drawer_drop_mm = 64.0
    under_drawer_desk_clear_mm = round(z_rail_center - 14.0 - under_drawer_drop_mm, 1)  # 30.0 mm

    bed_limit_xy_mm = 215.0
    bed_limit_z_mm = 210.0

    # 7. Configurations summary (6-bay, 8-bay, split-wings)
    configs = {
        "6-bay": {
            "label": "6-Bay Full Center (1200 mm)",
            "bays": 6,
            "span_mm": 1200.0,
            "dowel_count": 2,
            "dowel_cut_mm": dowel_length_6bay_mm,
            "end_legs": 2,
            "mid_legs": 2,
            "stock_needed": "2x 48\" (1219.2 mm) 7/8\" hardwood dowels",
        },
        "8-bay": {
            "label": "8-Bay Wide Bench (1600 mm)",
            "bays": 8,
            "span_mm": 1600.0,
            "dowel_count": 4,
            "dowel_cut_mm": 794.0,
            "end_legs": 2,
            "mid_legs": 3,
            "stock_needed": "2x 48\" + 1x 36\" (spliced inside center mid-leg at X=0)",
        },
        "split-wings": {
            "label": "Split Wings (2x 3-Bay, 600 mm each)",
            "bays": 6,
            "span_mm": 600.0,
            "dowel_count": 4,
            "dowel_cut_mm": 588.0,
            "end_legs": 4,
            "mid_legs": 0,
            "stock_needed": "2x 48\" (1219.2 mm) cut into 4x 588 mm segments",
        },
    }

    # 8. Design Gates
    gates = {
        "desk_dims_valid": desk_w_mm == 1828.8 and desk_d_mm == 762.0,
        "dowel_oversize_clearance_ok": (leg_bore_d_mm - dowel_tol_max_mm) >= 0.20,
        "dowel_48in_single_cut_ok": dowel_length_6bay_mm <= stock_dowel_48in_mm,
        "rear_cclamp_clearance_ok": rear_clamp_clearance_mm >= 10.0,
        "under_shelf_clearance_ok": h_under_clear_mm >= 88.0,
        "deflection_10kg_ok": delta_10kg_mm < 1.0,
        "deflection_15kg_ok": delta_15kg_mm < 1.0,
        "safety_factor_15kg_ok": sf_15kg >= 8.0,
        "tile_bed_fit_ok": tile_x_mm <= bed_limit_xy_mm and shelf_depth_mm <= bed_limit_xy_mm,
    }

    specs = {
        "project": "mywork-bench",
        "desk": {
            "width_in": desk_w_in,
            "depth_in": desk_d_in,
            "width_mm": desk_w_mm,
            "depth_mm": desk_d_mm,
            "thickness_mm": desk_t_mm,
            "grid": {
                "cols": grid_cols,
                "rows": grid_rows,
                "cell_mm": cell_mm,
                "x_min_mm": grid_x_min,
                "x_max_mm": grid_x_max,
                "y_min_mm": grid_y_min,
                "y_max_mm": grid_y_max,
            },
        },
        "dowel": {
            "nominal_in": "7/8",
            "nominal_mm": dowel_nom_mm,
            "tolerance_min_mm": dowel_tol_min_mm,
            "tolerance_max_mm": dowel_tol_max_mm,
            "leg_bore_mm": leg_bore_d_mm,
            "oversize_radial_clearance_mm": round((leg_bore_d_mm - dowel_tol_max_mm) / 2.0, 4),
            "nominal_diametral_clearance_mm": round(leg_bore_d_mm - dowel_nom_mm, 4),
            "pinch_slot_mm": pinch_slot_w_mm,
            "pinch_travel_mm": pinch_travel_mm,
            "m4_clear_mm": m4_clear_d_mm,
            "m4_nut_af_mm": m4_nut_af_mm,
            "saddle_bore_mm": saddle_d_mm,
            "clamp_saddle_mm": clamp_saddle_d_mm,
            "clamp_jaw_travel_mm": clamp_jaw_travel_mm,
            "m5_clear_mm": m5_clear_d_mm,
            "m5_nut_af_mm": m5_nut_af_mm,
        },
        "shelf": {
            "y_rail_front_mm": y_rail_front,
            "y_rail_rear_mm": y_rail_rear,
            "rail_cc_mm": rail_cc_mm,
            "shelf_depth_mm": shelf_depth_mm,
            "shelf_y_min_mm": shelf_y_min,
            "shelf_y_max_mm": shelf_y_max,
            "front_work_depth_mm": shelf_y_min,
            "rear_clamp_zone_mm": rear_clamp_zone_mm,
            "monitor_cclamp_depth_mm": monitor_cclamp_depth_mm,
            "rear_clamp_clearance_mm": rear_clamp_clearance_mm,
            "z_rail_center_mm": z_rail_center,
            "z_dowel_bottom_mm": z_dowel_bottom,
            "z_dowel_crown_mm": z_dowel_crown,
            "z_leg_top_mm": 122.0,
            "z_shelf_top_mm": z_shelf_top,
            "h_under_clear_mm": h_under_clear_mm,
            "bay_pitch_mm": bay_pitch_mm,
            "tile_x_mm": tile_x_mm,
            "inter_tile_gap_mm": inter_tile_gap_mm,
            "tile_saddle_len_mm": tile_saddle_len_mm,
            "leg_width_mm": leg_width_mm,
            "end_cap_t_mm": end_cap_t_mm,
            "blind_bore_depth_mm": blind_bore_depth_mm,
            "x_end_leg_mm": x_end_leg,
            "x_mid_leg_mm": x_mid_leg,
            "dowel_cut_6bay_mm": dowel_length_6bay_mm,
            "stock_dowel_48in_mm": stock_dowel_48in_mm,
            "dowel_trim_48in_mm": dowel_trim_48in_mm,
            "max_span_mm": max_span_mm,
        },
        "structural": {
            "i_single_mm4": round(i_single_mm4, 2),
            "i_dual_mm4": round(i_dual_mm4, 2),
            "e_wood_mpa": e_wood_mpa,
            "sigma_allow_mpa": sigma_allow_mpa,
            "load_design_kg": load_design_kg,
            "delta_10kg_mm": round(delta_10kg_mm, 3),
            "span_ratio_10kg": round(max_span_mm / delta_10kg_mm, 1),
            "sigma_10kg_mpa": round(sigma_10kg_mpa, 2),
            "sf_10kg": round(sf_10kg, 2),
            "load_proof_kg": load_proof_kg,
            "delta_15kg_mm": round(delta_15kg_mm, 3),
            "span_ratio_15kg": round(max_span_mm / delta_15kg_mm, 1),
            "sigma_15kg_mpa": round(sigma_15kg_mpa, 2),
            "sf_15kg": round(sf_15kg, 2),
        },
        "addons_fit": {
            "gridfinity_pitch_mm": gf_pitch_mm,
            "gridfinity_4x4_mm": gf_4x4_mm,
            "gridfinity_margin_x_mm": gf_margin_x_mm,
            "gridfinity_margin_y_mm": gf_margin_y_mm,
            "gridfinity_2x4_bin_mm": [gf_bin_2x4_w_mm, gf_bin_2x4_d_mm],
            "laptop_slot_w_mm": laptop_slot_w_mm,
            "minipc_bay_dims_mm": minipc_bay_dims_mm,
            "minipc_cradle_bottom_z_mm": minipc_cradle_bottom_z_mm,
            "under_drawer_drop_mm": under_drawer_drop_mm,
            "under_drawer_desk_clear_mm": under_drawer_desk_clear_mm,
            "magsafe_puck_bore_mm": 56.4,
            "watch_puck_bore_mm": 28.4,
            "tablet_slot_mm": 14.5,
            "streamdeck_cavity_mm": [118.5, 84.5],
            "keyboard_slot_mm": 28.0,
            "mug_well_bore_mm": 88.0,
            "coaster_well_bore_mm": 97.0,
            "sticky_note_well_mm": [78.5, 78.5],
            "taskcard_slot_mm": [129.0, 12.0],
            "speaker_drawer_cavity_mm": [130.0, 155.0, 44.0],
            "printer_bed_limit_mm": [bed_limit_xy_mm, bed_limit_xy_mm, bed_limit_z_mm],
        },
        "configs": configs,
        "gates": gates,
    }
    return specs


def main() -> None:
    specs = compute_specs()
    OUT_JSON.write_text(json.dumps(specs, indent=2) + "\n", encoding="utf-8")
    sh = specs["shelf"]
    st = specs["structural"]
    print(f"Wrote {OUT_JSON}")
    print(f"  Desk: {specs['desk']['width_mm']} x {specs['desk']['depth_mm']} mm (18x7 @ 100mm grid)")
    print(f"  Dowel: 7/8\" ({specs['dowel']['nominal_mm']}mm), leg bore {specs['dowel']['leg_bore_mm']}mm, cut {sh['dowel_cut_6bay_mm']}mm (fits 48\" stock with {sh['dowel_trim_48in_mm']}mm trim)")
    print(f"  Deflection @ {st['load_design_kg']}kg: {st['delta_10kg_mm']}mm (L/{st['span_ratio_10kg']:.0f}), SF={st['sf_10kg']}x | @ {st['load_proof_kg']}kg: {st['delta_15kg_mm']}mm, SF={st['sf_15kg']}x")
    print(f"  Clearances: Rear C-clamp {sh['rear_clamp_clearance_mm']}mm, Under-shelf {sh['h_under_clear_mm']}mm")
    assert all(specs["gates"].values()), f"Gate failure: {specs['gates']}"
    print("  All math gates: PASS")


if __name__ == "__main__":
    main()
