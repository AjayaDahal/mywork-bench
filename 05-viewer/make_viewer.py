#!/usr/bin/env python3
"""05-viewer/make_viewer.py — Build Viewer Standard v1 manifest.json for MyWork-Bench."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from serve_viewer import write_agent_notes_md  # noqa: E402


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _stl_url(stage: str, fname: str) -> str:
    return f"../../{stage}/stl/{fname}"


def _bbox_dims(bbox: list[float]) -> list[float]:
    return [
        round(float(bbox[3] - bbox[0]), 2),
        round(float(bbox[4] - bbox[1]), 2),
        round(float(bbox[5] - bbox[2]), 2),
    ]


def _grid_to_xy(col: float, row: float, span_cols: float = 1, span_rows: float = 1) -> tuple[float, float]:
    cx = -900.0 + ((col - 1.0) + span_cols / 2.0) * 100.0
    cy = 31.0 + ((row - 1.0) + span_rows / 2.0) * 100.0
    return round(cx, 2), round(cy, 2)


def _part(
    name: str,
    label: str,
    assembly: str,
    material: str,
    group: str,
    stage: str,
    fname: str,
    pos: list[float],
    rot: list[float],
    explode: list[float],
    color: str,
    meta: dict[str, dict],
    note: str,
    kind: str = "printed",
) -> dict:
    m = meta.get(fname, {})
    vol_cm3 = float(m.get("volume_mm3", 5000.0)) / 1000.0
    tris = int(m.get("triangles", 200))
    bbox = m.get("bbox", [0, 0, 0, 20, 20, 10])
    dims = _bbox_dims(bbox) if len(bbox) == 6 else [20.0, 20.0, 10.0]
    density = 0.70 if "Hardwood" in material else 1.27
    mass = round(vol_cm3 * density, 1)
    return {
        "name": name,
        "label": label,
        "assembly": assembly,
        "kind": kind,
        "material": material,
        "group": group,
        "stl": _stl_url(stage, fname),
        "download": _stl_url(stage, fname),
        "pos": pos,
        "rot": rot,
        "explode": explode,
        "color": color,
        "mass_g": mass,
        "volume_cm3": round(vol_cm3, 2),
        "triangles": tris,
        "bbox_mm": dims,
        "note": note,
    }


def _addon_pose(
    template: str,
    col: float,
    row: float,
    span_cols: float,
    span_rows: float,
    specs: dict,
    layer: str = "desk",
    rot_deg: float = 0.0,
    z_offset: float = 0.0,
    dowel_z_in_stl: float | None = None,
) -> tuple[list[float], list[float]]:
    sh = specs["shelf"]
    y_front = sh["y_rail_front_mm"]   # 465
    y_mid = (sh["y_rail_front_mm"] + sh["y_rail_rear_mm"]) / 2.0  # 545
    y_rear = sh["y_rail_rear_mm"]     # 625
    z_rail = sh["z_rail_center_mm"]   # 108
    cx, cy = _grid_to_xy(col, row, span_cols, span_rows)

    if template == "addon_laptop_vertical_dock":
        return [cx, y_front + 32.0, z_rail], [90, 0, 0]
    if template == "addon_minipc_underslung_cradle":
        return [cx, y_mid, specs["addons_fit"]["minipc_cradle_bottom_z_mm"]], [0, 0, rot_deg]
    if template == "addon_under_drawer_tray":
        return [cx, y_mid, 30.0], [0, 0, rot_deg]
    if template == "addon_usb_hub_power_clip":
        return [cx, y_rear, z_rail - 15.0], [0, 0, rot_deg]
    if template == "addon_headset_hanger":
        return [cx - 22.0, y_front, z_rail], [0, 90, 0]
    if template == "addon_cable_comb_raceway":
        return [cx, y_rear, z_rail - 34.0], [0, 0, rot_deg]
    if template == "addon_tool_gridfinity_caddy":
        return [cx, y_mid, sh["z_shelf_top_mm"] - 3.4], [0, 0, rot_deg]
    if template == "addon_deskrail_bar_200" and layer in ("front_rail", "rear_rail"):
        return [cx, y_front - 24.0 if layer == "front_rail" else y_rear + 24.0, z_rail - 12.0], [0, 0, rot_deg]
    if dowel_z_in_stl is not None and layer in ("front_rail", "rear_rail"):
        is_rear = layer == "rear_rail"
        return [cx, y_rear if is_rear else y_front, round(z_rail - dowel_z_in_stl, 4)], [0, 0, (180.0 if is_rear else 0.0) + rot_deg]
    if layer == "on_shelf":
        return [cx, y_mid, sh["z_shelf_top_mm"] + z_offset], [0, 0, rot_deg]
    return [cx, cy, z_offset], [0, 0, rot_deg]


def _build_parts(specs: dict, cad_core: dict, cad_addons: dict, layout: dict) -> list[dict]:
    meta: dict[str, dict] = {}
    meta.update(cad_core.get("parts", {}))
    meta.update(cad_addons.get("parts", {}))

    sh = specs["shelf"]
    y_front = sh["y_rail_front_mm"]   # 465
    y_mid = (sh["y_rail_front_mm"] + sh["y_rail_rear_mm"]) / 2.0  # 545
    y_rear = sh["y_rail_rear_mm"]     # 625
    z_rail = sh["z_rail_center_mm"]   # 108
    dowel_r = specs["dowel"]["nominal_mm"] / 2.0

    P: list[dict] = []

    # ── Shelf Core (02-cad-shelf-core) ──────────────────────────────────────
    core_stage = "02-cad-shelf-core"
    core_group = "Shelf Core (PETG + 7/8\" Dowels)"
    P.append(_part(
        "core_end_leg_l", "Left End Leg (Blind Socket)", "core", "PETG", core_group, core_stage,
        "shelf_end_leg.stl", [-sh["x_end_leg_mm"] - 12.0, y_mid, sh["z_leg_top_mm"]], [0, 90, 0],
        [-60, 0, 0], "#334155", meta,
        "Left end leg at X=-588mm: 18mm blind Ø22.75mm bore + M4 pinch collars; 92mm clear arch",
    ))
    P.append(_part(
        "core_end_leg_r", "Right End Leg (Blind Socket)", "core", "PETG", core_group, core_stage,
        "shelf_end_leg.stl", [sh["x_end_leg_mm"] + 12.0, y_mid, sh["z_leg_top_mm"]], [180, -90, 0],
        [60, 0, 0], "#334155", meta,
        "Right end leg at X=+588mm: mirrored blind socket + M4 pinch collars",
    ))
    P.append(_part(
        "core_mid_leg_l", "Left Support Leg (Through)", "core", "PETG", core_group, core_stage,
        "shelf_mid_leg.stl", [-sh["x_mid_leg_mm"] - 12.0, y_mid, sh["z_leg_top_mm"]], [0, 90, 0],
        [-20, 0, -25], "#475569", meta,
        "Intermediate through-leg at X=-200mm splitting span to 400mm (0.52mm deflection @ 10kg)",
    ))
    P.append(_part(
        "core_mid_leg_r", "Right Support Leg (Through)", "core", "PETG", core_group, core_stage,
        "shelf_mid_leg.stl", [sh["x_mid_leg_mm"] - 12.0, y_mid, sh["z_leg_top_mm"]], [0, 90, 0],
        [20, 0, -25], "#475569", meta,
        "Intermediate through-leg at X=+200mm",
    ))

    # 6 Modular 200mm Shelf Tiles along X = -500, -300, -100, +100, +300, +500
    bay_tiles = layout.get("bay_tiles", ["flat", "gridfinity", "flat", "flat", "gridfinity", "flat"])
    for idx in range(6):
        tx = -500.0 + idx * 200.0
        kind_t = bay_tiles[idx] if idx < len(bay_tiles) else "flat"
        is_gf = kind_t == "gridfinity"
        fname = "shelf_tile_gridfinity_200.stl" if is_gf else "shelf_tile_flat_200.stl"
        pos = [tx, y_mid, 100.0] if is_gf else [tx, y_mid, sh["z_shelf_top_mm"]]
        rot = [0, 0, 0] if is_gf else [180, 0, 0]
        label = f"Bay #{idx+1} {'Gridfinity 4x4' if is_gf else 'Flat'} Tile"
        color = "#64748b" if is_gf else "#94a3b8"
        P.append(_part(
            f"core_tile_{idx+1}", label, "core", "PETG", core_group, core_stage,
            fname, pos, rot, [0, 0, 55 + (idx % 2) * 15], color, meta,
            f"200mm modular bay #{idx+1} at X={tx:.0f}mm (199.6x210mm, C-saddle Ø22.75mm)",
        ))

    # 2x 7/8" x 1188mm Hardwood Dowel Proxies
    P.append(_part(
        "core_dowel_front", "Front 7/8\" Hardwood Dowel (1188mm)", "core", "Hardwood 7/8\"", core_group, core_stage,
        "hardware_dowel_1188mm.stl", [0.0, y_front, round(z_rail - dowel_r, 3)], [0, 0, 0],
        [0, -45, 0], "#c49a6c", meta,
        "Front structural rail (Y=465mm, Z=108mm) cut from standard 48\" hardwood dowel",
        kind="hardware",
    ))
    P.append(_part(
        "core_dowel_rear", "Rear 7/8\" Hardwood Dowel (1188mm)", "core", "Hardwood 7/8\"", core_group, core_stage,
        "hardware_dowel_1188mm.stl", [0.0, y_rear, round(z_rail - dowel_r, 3)], [0, 0, 0],
        [0, 45, 0], "#b6895b", meta,
        "Rear structural rail (Y=625mm, Z=108mm), leaves 112mm rear monitor C-clamp clearance",
        kind="hardware",
    ))

    # Universal Rail Clamp Reference Pair (front right spare clamp at X=+320)
    P.append(_part(
        "core_rail_clamp_body", "Universal Rail Clamp Body (M5 + Dovetail)", "core", "PETG", core_group, core_stage,
        "rail_clamp_body.stl", [320.0, y_front, z_rail - 9.0], [0, 0, 0],
        [0, -30, 20], "#f04d10", meta,
        "Universal Ø22.6mm rail clamp with M5 nut trap and front 45-deg accessory dovetail",
    ))
    P.append(_part(
        "core_rail_clamp_jaw", "Universal Rail Clamp Lower Jaw", "core", "PETG", core_group, core_stage,
        "rail_clamp_jaw.stl", [320.0, y_front, z_rail - 17.0], [0, 0, 0],
        [0, -30, -25], "#fb923c", meta,
        "Lower M5 clamping jaw (3.5mm jaw travel fits 20.5-23.0mm dowels)",
    ))

    # ── Rail & Bench Addons from layout (03-cad-rail-addons) ────────────────
    addon_stage = "03-cad-rail-addons"
    addon_group = "Modular Rail & Bench Addons (PETG)"
    for item in layout.get("items", []):
        if item.get("category") != "addon" or not item.get("stl"):
            continue
        fname = item["stl"]
        tpl = item.get("template") or fname.replace(".stl", "")
        pos, rot = _addon_pose(
            tpl,
            float(item.get("col", 1)),
            float(item.get("row", 1)),
            float(item.get("spanCols", 1)),
            float(item.get("spanRows", 1)),
            specs,
            layer=str(item.get("layer", "desk")),
            rot_deg=float(item.get("rotDeg", 0.0)),
            z_offset=float(item.get("zOffsetMm", 0.0)),
            dowel_z_in_stl=meta.get(fname, {}).get("dowel_z_in_stl"),
        )
        exp = [0, -35, 25] if item.get("layer") == "front_rail" else (
            [0, 35, 25] if item.get("layer") == "rear_rail" else (
                [0, 0, -40] if item.get("layer") == "under_shelf" else [0, 0, 35]
            )
        )
        P.append(_part(
            item["id"], item["name"], "addons", "PETG", addon_group, addon_stage,
            fname, pos, rot, exp, item.get("color", "#f04d10"), meta,
            item.get("note", "Modular 3D-printed lab addon"),
        ))

    return P


def _build_checks(specs: dict, cad_core: dict, cad_addons: dict) -> list[dict]:
    sh = specs["shelf"]
    st = specs["structural"]
    dw = specs["dowel"]
    gates = specs["gates"]

    core_parts = list(cad_core.get("parts", {}).values())
    addon_parts = list(cad_addons.get("parts", {}).values())
    all_parts = core_parts + addon_parts
    all_single = all(p.get("shells") == 1 and abs(p.get("bbox", [0, 0, 1])[2]) < 1e-3 for p in all_parts)

    printed = [p for p in all_parts if p.get("printed", True)]
    bed_x, bed_y, bed_z = specs["addons_fit"]["printer_bed_limit_mm"]
    bed_ok = all(
        (p["bbox"][3] - p["bbox"][0]) <= bed_x
        and (p["bbox"][4] - p["bbox"][1]) <= bed_y
        and (p["bbox"][5] - p["bbox"][2]) <= bed_z
        for p in printed
    )

    return [
        {
            "id": "dowel_fit_clearance",
            "title": "7/8\" Dowel bore & pinch tolerance",
            "pass": gates["dowel_oversize_clearance_ok"],
            "detail": f"Ø{dw['leg_bore_mm']} mm bore clears Ø{dw['tolerance_max_mm']} mm oversize wood (+{dw['oversize_radial_clearance_mm']*2:.2f} mm); M4 pinch locks down to 21.55 mm",
        },
        {
            "id": "dowel_stock_cut",
            "title": "Standard 48\" dowel zero-splice cut",
            "pass": gates["dowel_48in_single_cut_ok"],
            "detail": f"2x {sh['dowel_cut_6bay_mm']:.0f} mm (46.77\") cuts cleanly from 48\" ({sh['stock_dowel_48in_mm']} mm) stock ({sh['dowel_trim_48in_mm']} mm trim)",
        },
        {
            "id": "euler_deflection",
            "title": "Euler-Bernoulli sag & safety factor (400 mm span)",
            "pass": gates["deflection_10kg_ok"] and gates["deflection_15kg_ok"] and gates["safety_factor_15kg_ok"],
            "detail": f"10 kg sag = {st['delta_10kg_mm']} mm (L/{st['span_ratio_10kg']:.0f}, SF {st['sf_10kg']}x) · 15 kg proof = {st['delta_15kg_mm']} mm (SF {st['sf_15kg']}x)",
        },
        {
            "id": "rear_cclamp_clearance",
            "title": "Rear triple-monitor C-clamp clearance",
            "pass": gates["rear_cclamp_clearance_ok"],
            "detail": f"Shelf rear at Y={sh['shelf_y_max_mm']} mm leaves {sh['rear_clamp_zone_mm']} mm behind shelf (+{sh['rear_clamp_clearance_mm']} mm over 100 mm clamp)",
        },
        {
            "id": "under_shelf_clearance",
            "title": "Under-shelf height & cradle clearance",
            "pass": gates["under_shelf_clearance_ok"],
            "detail": f"{sh['h_under_clear_mm']} mm clear opening (Mini-PC cradle sits 40 mm off desk; pull drawer sits 30 mm off desk)",
        },
        {
            "id": "cad_watertight_z0",
            "title": "Watertight single-shell STLs & Z=0",
            "pass": all_single and len(all_parts) == 32,
            "detail": f"{len(all_parts)}/32 STLs verified (7 core + 25 Workspace Hero addons: NoError, shells == 1, z_min == 0.0)",
        },
        {
            "id": "printer_bed_fit",
            "title": "220 x 220 mm print bed envelope",
            "pass": bed_ok and gates["tile_bed_fit_ok"],
            "detail": f"All {len(printed)} printed STLs fit within {bed_x:.0f} x {bed_y:.0f} x {bed_z:.0f} mm",
        },
    ]


def _build_checklist() -> list[dict]:
    return [
        {
            "phase": "1. Plan & Lock Digital Twin Layout",
            "items": [
                {"id": "plan_grid", "label": "Arrange monitors, laptops, mini PC & addons on the 18x7 bench grid"},
                {"id": "verify_calipers", "label": "Measure actual 7/8\" dowels (22.0-22.5mm) and ThinkPad thickness with calipers"},
            ],
        },
        {
            "phase": "2. Print Shelf Core (PETG, 4 Walls, 25% Gyroid)",
            "items": [
                {"id": "print_legs", "label": "Print 2x shelf_end_leg + 2x shelf_mid_leg (0.20mm layer height)"},
                {"id": "print_tiles", "label": "Print 4x shelf_tile_flat_200 + 2x shelf_tile_gridfinity_200 (200mm bays)"},
            ],
        },
        {
            "phase": "3. Hardware Cut & Core Assembly",
            "items": [
                {"id": "cut_dowels", "label": "Cut 2x 48\" 7/8\" hardwood dowels to exactly 1188.0 mm (46.77\")"},
                {"id": "lock_pinch", "label": "Assemble legs + dowels, snap tiles on top, tighten M4x20 pinch bolts"},
            ],
        },
        {
            "phase": "4. Print & Mount Modular Lab Addons",
            "items": [
                {"id": "print_rail_addons", "label": "Print Laptop Dock, Mini-PC Cradle, Under Drawer, Headset Hanger & USB Clip"},
                {"id": "print_bench_addons", "label": "Print PCB Test Sled, Cable Comb Raceway & 2x4 Gridfinity Tool Caddy"},
            ],
        },
    ]


def _build_catalog(cad_core: dict, cad_addons: dict, specs: dict) -> dict:
    addon_meta = cad_addons.get("parts", {})
    addons = []
    # (template, name, group, layer, spanCols, spanRows, color)
    defs = [
        # Original 8 Lab-Bench Addons
        ("addon_laptop_vertical_dock", "Vertical Laptop Dock", "creator", "front_rail", 1, 1, "#f04d10"),
        ("addon_minipc_underslung_cradle", "Mini-PC Cradle", "creator", "under_shelf", 2, 1, "#f59e0b"),
        ("addon_under_drawer_tray", "Under-Shelf Drawer", "organizers", "under_shelf", 2, 1, "#14b8a6"),
        ("addon_usb_hub_power_clip", "USB Hub Clip", "rails", "rear_rail", 1, 1, "#6366f1"),
        ("addon_headset_hanger", "Headset Hanger", "tech", "front_rail", 1, 1, "#ec4899"),
        ("addon_tool_gridfinity_caddy", "Gridfinity Tool Caddy", "organizers", "on_shelf", 1, 2, "#eab308"),
        ("addon_pcb_test_sled", "PCB Test Sled", "creator", "desk", 2, 2, "#10b981"),
        ("addon_cable_comb_raceway", "Cable Comb Raceway", "rails", "rear_rail", 2, 1, "#8b5cf6"),
        # 17 Workspace Hero STL Collection Addons
        ("addon_magsafe_phone_mount", "MagSafe Phone Mount", "tech", "front_rail", 1, 1, "#38bdf8"),
        ("addon_watch_charger_dock", "Smartwatch Puck Dock", "tech", "front_rail", 1, 1, "#0ea5e9"),
        ("addon_tablet_stand_rail", "Tablet Stand (Rail)", "tech", "front_rail", 1, 1, "#0284c7"),
        ("addon_radial_charging_stand", "Radial Charging Stand", "tech", "on_shelf", 1, 1, "#2563eb"),
        ("addon_glasses_holder_rail", "Glasses / Goggles Rail", "tech", "front_rail", 2, 1, "#06b6d4"),
        ("addon_streamdeck_mount", "Stream Deck Mount", "creator", "front_rail", 2, 1, "#f97316"),
        ("addon_controller_mount", "Gamepad Rail Mount", "creator", "front_rail", 1, 1, "#ef4444"),
        ("addon_keyboard_vertical_stand", "Keyboard Twin Stand", "creator", "on_shelf", 2, 1, "#64748b"),
        ("addon_laptop_angled_riser", "Laptop 15° Riser", "creator", "desk", 2, 2, "#475569"),
        ("addon_speaker_stand_drawer", "Speaker Stand + Drawer", "creator", "on_shelf", 2, 2, "#334155"),
        ("addon_cup_mug_holder", "Cup/Mug Holder", "organizers", "front_rail", 1, 1, "#d97706"),
        ("addon_coaster_dock", "Coaster Dock (4x)", "organizers", "desk", 1, 1, "#b45309"),
        ("addon_pencil_cup_rail", "Pencil Cup (Rail)", "organizers", "front_rail", 1, 1, "#eab308"),
        ("addon_sticky_note_tray", "Sticky Note Tray (3×3)", "organizers", "desk", 1, 1, "#facc15"),
        ("addon_taskcard_cradle", "CardCradle Task Stand", "organizers", "on_shelf", 2, 1, "#10b981"),
        ("addon_flip_calendar_stand", "Flip Calendar Stand", "organizers", "on_shelf", 1, 1, "#22c55e"),
        ("addon_deskrail_bar_200", "DeskRail Bar (200mm)", "rails", "front_rail", 2, 1, "#f04d10"),
    ]
    for tpl, label, group, layer, sc, sr, color in defs:
        fname = f"{tpl}.stl"
        m = addon_meta.get(fname, {})
        vol_cm3 = round(float(m.get("volume_mm3", 100000.0)) / 1000.0, 1)
        bb = m.get("bbox", [0, 0, 0, 100, 100, 50])
        dims = [round(bb[3] - bb[0], 1), round(bb[4] - bb[1], 1), round(bb[5] - bb[2], 1)]
        addons.append({
            "template": tpl,
            "name": label,
            "category": "addon",
            "group": group,
            "layer": layer,
            "spanCols": sc,
            "spanRows": sr,
            "dimsMm": dims,
            "color": color,
            "stl": fname,
            "stlUrl": _stl_url("03-cad-rail-addons", fname),
            "mass_g": round(vol_cm3 * 1.27, 1),
            "dowel_z_in_stl": m.get("dowel_z_in_stl"),
        })

    equipment = [
        {"template": "monitor_27", "name": "27\" Monitor", "category": "monitor", "group": "equipment", "layer": "vesa", "spanCols": 5, "spanRows": 1, "dimsMm": [615, 45, 365], "zOffsetMm": 225, "color": "#38bdf8"},
        {"template": "monitor_24", "name": "24\" Monitor", "category": "monitor", "group": "equipment", "layer": "vesa", "spanCols": 4, "spanRows": 1, "dimsMm": [540, 45, 325], "zOffsetMm": 235, "color": "#38bdf8"},
        {"template": "monitor_24_portrait", "name": "Portrait 24\" Monitor", "category": "monitor", "group": "equipment", "layer": "vesa", "spanCols": 3, "spanRows": 1, "dimsMm": [325, 45, 540], "zOffsetMm": 180, "color": "#0284c7"},
        {"template": "monitor_34", "name": "34\" Ultrawide", "category": "monitor", "group": "equipment", "layer": "vesa", "spanCols": 7, "spanRows": 1, "dimsMm": [810, 55, 365], "zOffsetMm": 225, "color": "#0ea5e9"},
        {"template": "laptop", "name": "Laptop", "category": "equipment", "group": "equipment", "layer": "desk", "spanCols": 3, "spanRows": 2, "dimsMm": [330, 230, 22], "zOffsetMm": 0, "color": "#334155"},
        {"template": "minipc", "name": "Mini PC", "category": "equipment", "group": "equipment", "layer": "under_shelf", "spanCols": 2, "spanRows": 1, "dimsMm": [125, 125, 48], "zOffsetMm": 46, "color": "#0ea5e9"},
        {"template": "pcb_rig", "name": "PCB Test Rig", "category": "equipment", "group": "equipment", "layer": "desk", "spanCols": 2, "spanRows": 2, "dimsMm": [180, 150, 26], "zOffsetMm": 12, "color": "#22c55e"},
        {"template": "bench_psu", "name": "PSU / Scope", "category": "equipment", "group": "equipment", "layer": "desk", "spanCols": 2, "spanRows": 2, "dimsMm": [140, 200, 160], "zOffsetMm": 0, "color": "#64748b"},
        {"template": "custom_box", "name": "Custom Box", "category": "custom", "group": "equipment", "layer": "desk", "spanCols": 2, "spanRows": 2, "dimsMm": [160, 140, 60], "zOffsetMm": 0, "color": "#94a3b8"},
        {"template": "custom_request", "name": "Request Custom STL", "category": "custom", "group": "equipment", "layer": "front_rail", "spanCols": 1, "spanRows": 1, "dimsMm": [110, 90, 75], "zOffsetMm": 0, "color": "#a855f7"},
    ]

    core_vols = {k: round(float(v.get("volume_mm3", 0)) / 1000.0 * 1.27, 1) for k, v in cad_core.get("parts", {}).items()}
    return {
        "addons": addons,
        "equipment": equipment,
        "core_masses_g": core_vols,
        "configs": specs.get("configs", {}),
    }


def main() -> None:
    specs = _load(ROOT / "01-sizing-math" / "bench_specs.json")
    cad_core = _load(ROOT / "02-cad-shelf-core" / "manifest.json")
    cad_addons = _load(ROOT / "03-cad-rail-addons" / "manifest.json")
    layout = _load(ROOT / "04-digital-twin" / "bench_layout.json")

    parts = _build_parts(specs, cad_core, cad_addons, layout)
    checks = _build_checks(specs, cad_core, cad_addons)
    sh = specs["shelf"]
    st = specs["structural"]

    manifest = {
        "project": "mywork-bench",
        "title": "MyWork-Bench 72×30",
        "eyebrow": "MYWORK-BENCH · 72×30 MODULAR DOWEL SHELF & DIGITAL TWIN",
        "summary": (
            f"72\"×30\" (1828.8×762 mm) · Dual 7/8\" Dowels ({sh['dowel_cut_6bay_mm']:.0f} mm) · "
            f"{st['delta_10kg_mm']} mm Sag @ 10 kg · Interactive 18×7 Grid Twin"
        ),
        "assemblies": [
            {"id": "all", "label": "All (Bench)"},
            {"id": "core", "label": "Shelf Core"},
            {"id": "addons", "label": "Rail Addons"},
        ],
        "parts": parts,
        "callouts": [
            {"part": "core_end_leg_l", "text": "Left End Leg (92mm Arch)"},
            {"part": "add_laptop_dock", "text": "Vertical Laptop Dock"},
            {"part": "add_tool_caddy", "text": "Gridfinity 2x4 Caddy"},
            {"part": "add_minipc_cradle", "text": "Mini-PC Cradle"},
            {"part": "add_pcb_sled", "text": "ESD PCB Test Sled"},
        ],
        "specs": specs,
        "catalog": _build_catalog(cad_core, cad_addons, specs),
        "default_layout": layout,
        "headline": [
            ["White Bench Size", "72\" × 30\" (1828.8 × 762 mm)"],
            ["Dowel Cut (48\" Stock)", f"2× {sh['dowel_cut_6bay_mm']:.0f} mm (Ø{specs['dowel']['leg_bore_mm']} mm bore)"],
            ["400 mm Span Deflection", f"{st['delta_10kg_mm']} mm @ 10 kg (SF {st['sf_15kg']}x @ 15 kg)"],
            ["Rear / Under Clearance", f"{sh['rear_clamp_clearance_mm']} mm clamp / {sh['h_under_clear_mm']} mm under"],
        ],
        "checks": checks,
        "checklist": _build_checklist(),
    }

    out_dir = HERE / "viewer"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "manifest.json"
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    notes_md = write_agent_notes_md(layout)
    print(f"Wrote {out_path} ({len(parts)} parts, {len(checks)} checks) and {notes_md.name}")


if __name__ == "__main__":
    main()
