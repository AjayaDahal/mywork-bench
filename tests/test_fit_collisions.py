"""tests/test_fit_collisions.py — 3D boolean fit & collision proof via manifold3d.

Imports binary STLs from 02-cad-shelf-core/stl and 03-cad-rail-addons/stl,
places them in exact assembled world coordinates (matching make_viewer.py),
and verifies zero solid intersection across all mating parts and clearances.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np
from manifold3d import Manifold, Mesh

ROOT = Path(__file__).resolve().parents[1]


def _load_stl_manifold(path: Path) -> Manifold:
    data = path.read_bytes()
    tri_count = struct.unpack("<I", data[80:84])[0]
    verts_list = []
    tris_list = []
    vert_map: dict[tuple[float, float, float], int] = {}
    offset = 84
    for _ in range(tri_count):
        vals = struct.unpack("<12fH", data[offset : offset + 50])
        offset += 50
        tri_idx = []
        for k in range(3):
            pt = (round(vals[3 + k * 3], 5), round(vals[4 + k * 3], 5), round(vals[5 + k * 3], 5))
            idx = vert_map.get(pt)
            if idx is None:
                idx = len(verts_list)
                vert_map[pt] = idx
                verts_list.append(pt)
            tri_idx.append(idx)
        tris_list.append(tri_idx)
    mesh = Mesh(
        vert_properties=np.array(verts_list, dtype=np.float32),
        tri_verts=np.array(tris_list, dtype=np.uint32),
    )
    mesh.merge()
    m = Manifold(mesh)
    assert m.status().name == "NoError", f"{path.name}: {m.status().name}"
    return m


def _place(m: Manifold, pos: list[float], rot_xyz_deg: list[float]) -> Manifold:
    """Apply Three.js Euler XYZ rotation (Rz then Ry then Rx) followed by translation."""
    rx, ry, rz = rot_xyz_deg
    out = m
    if rz:
        out = out.rotate([0.0, 0.0, rz])
    if ry:
        out = out.rotate([0.0, ry, 0.0])
    if rx:
        out = out.rotate([rx, 0.0, 0.0])
    return out.translate(pos)


def _intersect_vol(a: Manifold, b: Manifold) -> float:
    inter = a ^ b
    return float(inter.volume())


def test_dowel_leg_tile_and_addon_zero_collisions():
    specs = json.loads((ROOT / "01-sizing-math" / "bench_specs.json").read_text(encoding="utf-8"))
    core_dir = ROOT / "02-cad-shelf-core" / "stl"
    addon_dir = ROOT / "03-cad-rail-addons" / "stl"

    sh = specs["shelf"]
    y_front = sh["y_rail_front_mm"]
    y_mid = (sh["y_rail_front_mm"] + sh["y_rail_rear_mm"]) / 2.0
    y_rear = sh["y_rail_rear_mm"]
    z_rail = sh["z_rail_center_mm"]
    dowel_r = specs["dowel"]["nominal_mm"] / 2.0

    dowel_stl = _load_stl_manifold(core_dir / "hardware_dowel_1188mm.stl")
    dowel_front = _place(dowel_stl, [0.0, y_front, z_rail - dowel_r], [0, 0, 0])
    dowel_rear = _place(dowel_stl, [0.0, y_rear, z_rail - dowel_r], [0, 0, 0])
    dowels = dowel_front + dowel_rear

    end_leg_stl = _load_stl_manifold(core_dir / "shelf_end_leg.stl")
    mid_leg_stl = _load_stl_manifold(core_dir / "shelf_mid_leg.stl")
    tile_flat_stl = _load_stl_manifold(core_dir / "shelf_tile_flat_200.stl")
    tile_gf_stl = _load_stl_manifold(core_dir / "shelf_tile_gridfinity_200.stl")

    end_l = _place(end_leg_stl, [-sh["x_end_leg_mm"] - 12.0, y_mid, sh["z_leg_top_mm"]], [0, 90, 0])
    end_r = _place(end_leg_stl, [sh["x_end_leg_mm"] + 12.0, y_mid, sh["z_leg_top_mm"]], [180, -90, 0])
    mid_l = _place(mid_leg_stl, [-sh["x_mid_leg_mm"] - 12.0, y_mid, sh["z_leg_top_mm"]], [0, 90, 0])
    mid_r = _place(mid_leg_stl, [sh["x_mid_leg_mm"] - 12.0, y_mid, sh["z_leg_top_mm"]], [0, 90, 0])

    tile_1 = _place(tile_flat_stl, [-500.0, y_mid, sh["z_shelf_top_mm"]], [180, 0, 0])
    tile_2 = _place(tile_gf_stl, [-300.0, y_mid, 100.0], [0, 0, 0])
    tile_3 = _place(tile_flat_stl, [-100.0, y_mid, sh["z_shelf_top_mm"]], [180, 0, 0])

    # 1. Dowels clear every leg bore and tile C-saddle
    for name, part in [
        ("end_leg_l", end_l),
        ("end_leg_r", end_r),
        ("mid_leg_l", mid_l),
        ("mid_leg_r", mid_r),
        ("tile_1_flat", tile_1),
        ("tile_2_gf", tile_2),
        ("tile_3_flat", tile_3),
    ]:
        vol = _intersect_vol(dowels, part)
        assert vol == 0.0, f"Dowel interferes with {name}: {vol:.3f} mm3"

    # 2. Adjacent tiles and legs have zero overlap (199.6 mm tiles on 200 mm pitch, 148 mm saddles clear 24 mm legs)
    assert _intersect_vol(tile_1, tile_2) == 0.0
    assert _intersect_vol(tile_2, tile_3) == 0.0
    assert _intersect_vol(end_l, tile_1) == 0.0
    assert _intersect_vol(mid_l, tile_2) == 0.0
    assert _intersect_vol(mid_l, tile_3) == 0.0

    # 3. Universal rail clamp & all rail-mounted addons clear the 7/8" dowels
    clamp_body = _place(_load_stl_manifold(core_dir / "rail_clamp_body.stl"), [320.0, y_front, z_rail - 9.0], [0, 0, 0])
    clamp_jaw = _place(_load_stl_manifold(core_dir / "rail_clamp_jaw.stl"), [320.0, y_front, z_rail - 17.0], [0, 0, 0])
    assert _intersect_vol(dowels, clamp_body) == 0.0
    assert _intersect_vol(dowels, clamp_jaw) == 0.0

    dock = _place(_load_stl_manifold(addon_dir / "addon_laptop_vertical_dock.stl"), [-550.0, y_front + 32.0, z_rail], [90, 0, 0])
    cradle = _place(_load_stl_manifold(addon_dir / "addon_minipc_underslung_cradle.stl"), [300.0, y_mid, 40.0], [0, 0, 0])
    drawer = _place(_load_stl_manifold(addon_dir / "addon_under_drawer_tray.stl"), [-300.0, y_mid, 30.0], [0, 0, 0])
    usb_clip = _place(_load_stl_manifold(addon_dir / "addon_usb_hub_power_clip.stl"), [150.0, y_rear, z_rail - 15.0], [0, 0, 0])
    headset = _place(_load_stl_manifold(addon_dir / "addon_headset_hanger.stl"), [528.0, y_front, z_rail], [0, 90, 0])
    comb = _place(_load_stl_manifold(addon_dir / "addon_cable_comb_raceway.stl"), [0.0, y_rear, z_rail - 34.0], [0, 0, 0])

    for name, part in [
        ("laptop_dock", dock),
        ("minipc_cradle", cradle),
        ("under_drawer", drawer),
        ("usb_clip", usb_clip),
        ("headset_hanger", headset),
        ("cable_comb", comb),
    ]:
        vol = _intersect_vol(dowels, part)
        assert vol == 0.0, f"Dowel interferes with {name}: {vol:.3f} mm3"

    # 4. All 8 new Workspace Hero front-rail snap-on add-ons clear the 7/8" front dowel
    addons_manifest = json.loads((ROOT / "03-cad-rail-addons" / "manifest.json").read_text(encoding="utf-8"))
    new_rail_addons = [
        ("addon_magsafe_phone_mount", -360.0),
        ("addon_watch_charger_dock", -260.0),
        ("addon_tablet_stand_rail", -120.0),
        ("addon_streamdeck_mount", 60.0),
        ("addon_controller_mount", 220.0),
        ("addon_cup_mug_holder", 360.0),
        ("addon_pencil_cup_rail", -460.0),
        ("addon_glasses_holder_rail", 480.0),
    ]
    for tpl, xpos in new_rail_addons:
        fname = f"{tpl}.stl"
        dowel_z = addons_manifest["parts"][fname]["dowel_z_in_stl"]
        assert isinstance(dowel_z, (int, float)), f"{fname} missing numeric dowel_z_in_stl"
        part = _place(_load_stl_manifold(addon_dir / fname), [xpos, y_front, z_rail - float(dowel_z)], [0, 0, 0])
        vol = _intersect_vol(dowel_front, part)
        assert vol == 0.0, f"Front dowel interferes with {tpl}: {vol:.3f} mm3"

    # 5. Gridfinity 2x4 tool caddy drops cleanly into Bay #2 4x4 Gridfinity tile pockets!
    caddy = _place(_load_stl_manifold(addon_dir / "addon_tool_gridfinity_caddy.stl"), [-300.0, y_mid, sh["z_shelf_top_mm"] - 3.4], [0, 0, 0])
    gf_overlap = _intersect_vol(tile_2, caddy)
    assert gf_overlap == 0.0, f"Gridfinity caddy collides with tile pockets: {gf_overlap:.3f} mm3"

    # 6. Under-shelf cradle & drawer clear desk surface Z=0 cleanly
    assert cradle.bounding_box()[2] >= 39.9
    assert drawer.bounding_box()[2] >= 29.9
