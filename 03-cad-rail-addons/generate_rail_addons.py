#!/usr/bin/env python3
"""03-cad-rail-addons/generate_rail_addons.py — Watertight manifold3d STL generator
for 25 modular lab-bench & Workspace Hero inspired rail/shelf/desk addons.

All 25 STLs enforce:
  - NoError, shells == 1, z_min == 0.0
  - Printed bounding box <= 215 x 215 x 210 mm
  - Front-rail clamp parts export `dowel_z_in_stl` so assembled Z = 108.0 - dowel_z_in_stl
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

from manifold3d import CrossSection, Manifold

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "stl"
MANIFEST_PATH = HERE / "manifest.json"
SPECS_PATH = HERE.parent / "01-sizing-math" / "bench_specs.json"

CIRC_SEGS = 48


def _write_binary_stl(mesh: Manifold, path: Path, header_label: str) -> int:
    raw = mesh.to_mesh()
    verts = raw.vert_properties
    tris = raw.tri_verts
    path.parent.mkdir(parents=True, exist_ok=True)
    header = header_label.encode("ascii", errors="ignore")[:80].ljust(80, b"\x00")
    buf = bytearray(header)
    buf += struct.pack("<I", len(tris))
    for tri in tris:
        p0 = verts[tri[0]][:3]
        p1 = verts[tri[1]][:3]
        p2 = verts[tri[2]][:3]
        ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        buf += struct.pack(
            "<12fH",
            nx / nlen, ny / nlen, nz / nlen,
            float(p0[0]), float(p0[1]), float(p0[2]),
            float(p1[0]), float(p1[1]), float(p1[2]),
            float(p2[0]), float(p2[1]), float(p2[2]),
            0,
        )
    path.write_bytes(bytes(buf))
    return len(tris)


def _place_z0_with_shift(mesh: Manifold) -> tuple[Manifold, float]:
    bb = mesh.bounding_box()
    z_shift = -float(bb[2])
    return mesh.translate([0.0, 0.0, z_shift]), round(z_shift, 4)


def _place_z0(mesh: Manifold) -> Manifold:
    out, _ = _place_z0_with_shift(mesh)
    return out


def _box_centered(wx: float, wy: float, wz: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0) -> Manifold:
    return Manifold.cube([wx, wy, wz], center=True).translate([cx, cy, cz])


def _cyl_x(diameter: float, length: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0, segs: int = CIRC_SEGS) -> Manifold:
    return Manifold.cylinder(length, diameter / 2.0, diameter / 2.0, circular_segments=segs, center=True).rotate([0.0, 90.0, 0.0]).translate([cx, cy, cz])


def _cyl_y(diameter: float, length: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0, segs: int = CIRC_SEGS) -> Manifold:
    return Manifold.cylinder(length, diameter / 2.0, diameter / 2.0, circular_segments=segs, center=True).rotate([90.0, 0.0, 0.0]).translate([cx, cy, cz])


def _cyl_z(diameter: float, length: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0, segs: int = CIRC_SEGS) -> Manifold:
    return Manifold.cylinder(length, diameter / 2.0, diameter / 2.0, circular_segments=segs, center=True).translate([cx, cy, cz])


def _rail_addon_from_parts(width: float, dw: dict, solids: list[Manifold], cuts: list[Manifold]) -> tuple[Manifold, float]:
    """Union solids onto a front-dowel C-collar at (0,0,0), then cut dowel bore & snap mouth cleanly."""
    body = _box_centered(width, 32.0, 30.0, 0.0, 0.0, 0.0)
    for s in solids:
        body = body + s
    body = body - _cyl_x(dw["clamp_saddle_mm"], width + 24.0, 0.0, 0.0, 0.0)
    body = body - _box_centered(width + 24.0, 18.0, 18.0, 0.0, 0.0, -11.0)
    for c in cuts:
        body = body - c
    return _place_z0_with_shift(body)


# ---------------------------------------------------------------------------
# Original 8 Lab-Bench Add-Ons
# ---------------------------------------------------------------------------

def _build_laptop_vertical_dock(specs: dict) -> Manifold:
    dw = specs["dowel"]
    slot_w = specs["addons_fit"]["laptop_slot_w_mm"]
    cheek_t = 12.0
    total_w = slot_w + 2 * cheek_t

    dock = _box_centered(total_w, 54.0, 42.0, 0.0, 5.0, 3.0)
    dock = dock + _box_centered(total_w, 120.0, 14.0, 0.0, -28.0, 21.0)
    for sx in (-1.0, 1.0):
        cx = sx * (slot_w / 2.0 + cheek_t / 2.0)
        dock = dock + _box_centered(cheek_t, 120.0, 110.0, cx, -28.0, 79.0)

    dock = dock - _cyl_x(dw["clamp_saddle_mm"], total_w + 6.0, 0.0, 0.0, 0.0)
    dock = dock - _box_centered(total_w + 6.0, 3.0, 20.0, 0.0, 0.0, -10.0)
    dock = dock - _cyl_y(dw["m5_clear_mm"], 46.0, 0.0, 4.0, -14.0, segs=24)

    for sx in (-1.0, 1.0):
        cx = sx * (slot_w / 2.0 + cheek_t / 2.0)
        for vy in (-58.0, -28.0, 2.0):
            dock = dock - _box_centered(cheek_t + 4.0, 16.0, 62.0, cx, vy, 82.0)

    return _place_z0(dock.rotate([-90.0, 0.0, 0.0]))


def _build_minipc_underslung_cradle(specs: dict) -> Manifold:
    sh = specs["shelf"]
    dw = specs["dowel"]
    bay_w, bay_d, _ = specs["addons_fit"]["minipc_bay_dims_mm"]
    y_rail = sh["rail_cc_mm"] / 2.0
    z_rail = sh["z_rail_center_mm"]
    z_bot = specs["addons_fit"]["minipc_cradle_bottom_z_mm"]

    wall_t = 8.0
    outer_w = bay_w + 2 * wall_t
    outer_d = bay_d + 10.0

    cradle = _box_centered(outer_w, outer_d, 6.0, 0.0, 0.0, z_bot + 3.0)
    for sx in (-1.0, 1.0):
        cx = sx * (bay_w / 2.0 + wall_t / 2.0)
        cradle = cradle + _box_centered(wall_t, outer_d, 59.0, cx, 0.0, 72.5)
        cradle = cradle + _box_centered(wall_t, 192.0, 26.0, cx, 0.0, 109.0)

    for sy in (-1.0, 1.0):
        cradle = cradle + _box_centered(outer_w, 6.0, 14.0, 0.0, sy * (outer_d / 2.0 - 3.0), z_bot + 9.0)

    for sy in (-1.0, 1.0):
        yc = sy * y_rail
        cradle = cradle - _cyl_x(dw["saddle_bore_mm"], outer_w + 6.0, 0.0, yc, z_rail)
        cradle = cradle - _box_centered(outer_w + 6.0, 19.0, 14.0, 0.0, yc, z_rail - 8.0)

    for gx in (-36.0, 0.0, 36.0):
        cradle = cradle - _box_centered(18.0, 92.0, 10.0, gx, 0.0, z_bot + 3.0)
    for sx in (-1.0, 1.0):
        cx = sx * (bay_w / 2.0 + wall_t / 2.0)
        for gy in (-32.0, 0.0, 32.0):
            cradle = cradle - _box_centered(wall_t + 4.0, 18.0, 34.0, cx, gy, 70.0)

    return _place_z0(cradle)


def _build_pcb_test_sled(_specs: dict) -> Manifold:
    w, d = 196.0, 168.0
    floor_t = 4.5
    rim_h = 16.0
    sled = _box_centered(w, d, floor_t, 0.0, 0.0, floor_t / 2.0)
    sled = sled + _box_centered(w, 5.0, rim_h, 0.0, -d / 2.0 + 2.5, rim_h / 2.0)
    sled = sled + _box_centered(w, 5.0, rim_h, 0.0, d / 2.0 - 2.5, rim_h / 2.0)
    sled = sled + _box_centered(5.0, d, rim_h, -w / 2.0 + 2.5, 0.0, rim_h / 2.0)
    sled = sled + _box_centered(5.0, d, rim_h, w / 2.0 - 2.5, 0.0, rim_h / 2.0)

    boss_pts = [
        (-29.0, -24.5), (29.0, -24.5), (-29.0, 24.5), (29.0, 24.5),
        (-74.0, -60.0), (74.0, -60.0), (-74.0, 60.0), (74.0, 60.0),
    ]
    for bx, by in boss_pts:
        sled = sled + _cyl_z(8.0, 11.0, bx, by, 5.5, segs=24)
    for bx, by in boss_pts:
        sled = sled - _cyl_z(2.8, 14.0, bx, by, 7.0, segs=16)
    sled = sled - _box_centered(32.0, 12.0, 10.0, -55.0, d / 2.0 - 2.5, rim_h - 3.0)
    sled = sled - _box_centered(32.0, 12.0, 10.0, 55.0, d / 2.0 - 2.5, rim_h - 3.0)
    sled = sled - _box_centered(42.0, 12.0, 10.0, 0.0, -d / 2.0 + 2.5, rim_h - 3.0)
    return _place_z0(sled)


def _build_usb_hub_power_clip(specs: dict) -> tuple[Manifold, float]:
    dw = specs["dowel"]
    w = 98.0
    clip = _box_centered(w, 32.0, 30.0, 0.0, 0.0, 0.0)
    clip = clip + _box_centered(w, 52.0, 6.0, 0.0, 36.0, -12.0)
    clip = clip + _box_centered(w, 6.0, 36.0, 0.0, 59.0, 3.0)
    for sx in (-1.0, 1.0):
        clip = clip + _box_centered(6.0, 48.0, 36.0, sx * (w / 2.0 - 3.0), 36.0, 3.0)

    clip = clip - _cyl_x(dw["clamp_saddle_mm"], w + 6.0, 0.0, 0.0, 0.0)
    clip = clip - _box_centered(w + 6.0, 18.0, 16.0, 0.0, 0.0, -10.0)
    for sx in (-24.0, 24.0):
        clip = clip - _box_centered(14.0, 12.0, 20.0, sx, 59.0, 8.0)
    return _place_z0_with_shift(clip)


def _build_headset_hanger(specs: dict) -> Manifold:
    dw = specs["dowel"]
    w = 44.0
    prof = CrossSection([[
        (-16.0, -16.0), (16.0, -16.0), (16.0, 16.0), (-18.0, 16.0),
        (-42.0, 10.0), (-82.0, 10.0), (-90.0, 24.0), (-98.0, 24.0),
        (-92.0, -2.0), (-36.0, -2.0), (-28.0, -32.0), (-44.0, -36.0),
        (-44.0, -44.0), (-20.0, -40.0),
    ]])
    hanger = prof.extrude(w).translate([0.0, 0.0, -w / 2.0]).rotate([90.0, 0.0, 0.0]).rotate([0.0, 0.0, 90.0])
    hanger = hanger - _cyl_x(dw["clamp_saddle_mm"], w + 6.0, 0.0, 0.0, 0.0)
    hanger = hanger - _box_centered(w + 6.0, 18.0, 14.0, 0.0, 0.0, -10.0)
    return _place_z0(hanger.rotate([0.0, -90.0, 0.0]))


def _build_under_drawer_tray(specs: dict) -> Manifold:
    sh = specs["shelf"]
    dw = specs["dowel"]
    y_rail = sh["rail_cc_mm"] / 2.0
    z_rail = sh["z_rail_center_mm"]
    w, d = 186.0, 150.0
    z_bot = 30.0
    tray_h = 56.0

    tray = _box_centered(w, d, 4.0, 0.0, 0.0, z_bot + 2.0)
    tray = tray + _box_centered(w, 5.0, tray_h, 0.0, -d / 2.0 + 2.5, z_bot + tray_h / 2.0)
    tray = tray + _box_centered(w, 5.0, tray_h, 0.0, d / 2.0 - 2.5, z_bot + tray_h / 2.0)
    for sx in (-1.0, 1.0):
        cx = sx * (w / 2.0 - 3.5)
        tray = tray + _box_centered(7.0, d, tray_h, cx, 0.0, z_bot + tray_h / 2.0)
        tray = tray + _box_centered(7.0, 192.0, 38.0, cx, 0.0, 101.0)
    for dx in (-30.0, 30.0):
        tray = tray + _box_centered(3.5, d - 10.0, 34.0, dx, 0.0, z_bot + 19.0)
    tray = tray - _box_centered(64.0, 12.0, 22.0, 0.0, -d / 2.0 + 2.5, z_bot + tray_h - 6.0)
    for sy in (-1.0, 1.0):
        yc = sy * y_rail
        tray = tray - _cyl_x(dw["saddle_bore_mm"], w + 6.0, 0.0, yc, z_rail)
        tray = tray - _box_centered(w + 6.0, 19.0, 14.0, 0.0, yc, z_rail - 8.0)
    return _place_z0(tray)


def _build_cable_comb_raceway(specs: dict) -> tuple[Manifold, float]:
    dw = specs["dowel"]
    w = 190.0
    comb = _box_centered(w, 30.0, 28.0, 0.0, 0.0, 0.0)
    comb = comb + _box_centered(w, 6.0, 36.0, 0.0, 14.0, -16.0)
    comb = comb + _box_centered(w, 42.0, 5.0, 0.0, 33.0, -31.5)
    comb = comb + _box_centered(w, 5.0, 34.0, 0.0, 51.5, -17.0)
    comb = comb - _cyl_x(dw["clamp_saddle_mm"], w + 6.0, 0.0, 0.0, 0.0)
    comb = comb - _box_centered(w + 6.0, 18.0, 16.0, 0.0, 0.0, -10.0)
    for i in range(8):
        sx = -73.5 + i * 21.0
        comb = comb - _box_centered(8.5, 10.0, 22.0, sx, 51.5, -8.0)
    return _place_z0_with_shift(comb)


def _build_tool_gridfinity_caddy(specs: dict) -> Manifold:
    af = specs["addons_fit"]
    w, d = af["gridfinity_2x4_bin_mm"]
    pitch = af["gridfinity_pitch_mm"]
    h = 65.0
    bin_h = h - 4.2
    caddy = _box_centered(w, d, bin_h, 0.0, 0.0, 4.2 + bin_h / 2.0)
    for gx in range(2):
        for gy in range(4):
            caddy = caddy + _box_centered(36.8, 36.8, 4.8, (gx - 0.5) * pitch, (gy - 1.5) * pitch, 2.4)
    caddy = caddy - _box_centered(w - 8.0, 40.0, 32.0, 0.0, -56.0, h - 14.0)
    caddy = caddy - _box_centered(w - 8.0, 38.0, 48.0, 0.0, -6.0, h - 22.0)
    for sx in (-20.0, 20.0):
        for sy in (28.0, 50.0):
            caddy = caddy - _cyl_z(13.0, 54.0, sx, sy, h - 25.0, segs=24)
    caddy = caddy - _box_centered(w - 10.0, 14.0, 50.0, 0.0, 69.0, h - 23.0)
    return _place_z0(caddy)


# ---------------------------------------------------------------------------
# 17 New Workspace Hero Inspired Add-Ons
# ---------------------------------------------------------------------------

def _build_magsafe_phone_mount(specs: dict) -> tuple[Manifold, float]:
    """1. Front-rail 25-deg MagSafe phone charging cradle (Ø56.4 mm puck bore)."""
    dw = specs["dowel"]
    puck_d = specs["addons_fit"]["magsafe_puck_bore_mm"]
    arm = _box_centered(34.0, 30.0, 24.0, 0.0, -24.0, 4.0)
    plate = _cyl_y(66.0, 12.0, 0.0, 0.0, 0.0).rotate([-25.0, 0.0, 0.0]).translate([0.0, -34.0, 38.0])
    neck = _box_centered(30.0, 20.0, 36.0, 0.0, -28.0, 22.0)
    puck_cut = _cyl_y(puck_d, 10.0, 0.0, -2.5, 0.0).rotate([-25.0, 0.0, 0.0]).translate([0.0, -34.0, 38.0])
    cable_slot = _box_centered(7.5, 16.0, 36.0, 0.0, -29.0, 22.0)
    return _rail_addon_from_parts(48.0, dw, [arm, neck, plate], [puck_cut, cable_slot])


def _build_watch_charger_dock(specs: dict) -> tuple[Manifold, float]:
    """2. Front-rail smartwatch puck arm (Ø28.4 mm bore + cable channel)."""
    dw = specs["dowel"]
    puck_d = specs["addons_fit"]["watch_puck_bore_mm"]
    arm = _box_centered(28.0, 44.0, 14.0, 0.0, -30.0, 8.0)
    head = _cyl_y(40.0, 14.0, 0.0, 0.0, 0.0).rotate([-20.0, 0.0, 0.0]).translate([0.0, -48.0, 28.0])
    post = _box_centered(28.0, 14.0, 24.0, 0.0, -45.0, 18.0)
    bore = _cyl_y(puck_d, 10.0, 0.0, -4.0, 0.0).rotate([-20.0, 0.0, 0.0]).translate([0.0, -48.0, 28.0])
    cord = _box_centered(6.0, 16.0, 22.0, 0.0, -44.0, 16.0)
    return _rail_addon_from_parts(44.0, dw, [arm, post, head], [bore, cord])


def _build_tablet_stand_rail(specs: dict) -> tuple[Manifold, float]:
    """3. Front-rail adjustable tablet holder (14.5 mm slot + 65-deg backrest)."""
    dw = specs["dowel"]
    slot = specs["addons_fit"]["tablet_slot_mm"]
    w = 120.0
    tray = _box_centered(w, 52.0, 14.0, 0.0, -34.0, -3.0)
    lip = _box_centered(w, 8.0, 22.0, 0.0, -56.0, 5.0)
    back = _box_centered(w, 12.0, 68.0, 0.0, 0.0, 0.0).rotate([-22.0, 0.0, 0.0]).translate([0.0, -22.0, 28.0])
    # Center USB-C charging notch in lip & front of tray (keeps bottom 4mm tray floor intact!)
    usb_cut = _box_centered(20.0, 28.0, 22.0, 0.0, -50.0, 8.0)
    slot_cut = _box_centered(w + 4.0, slot, 14.0, 0.0, -43.0, 9.0)
    return _rail_addon_from_parts(w, dw, [tray, lip, back], [usb_cut, slot_cut])


def _build_radial_charging_stand(specs: dict) -> Manifold:
    """4. Desktop Radial MagSafe Phone + Smartwatch charging stand."""
    puck_d = specs["addons_fit"]["magsafe_puck_bore_mm"]
    watch_d = specs["addons_fit"]["watch_puck_bore_mm"]
    base = _box_centered(110.0, 96.0, 14.0, 0.0, 0.0, 7.0)
    pillar = _box_centered(44.0, 24.0, 74.0, -14.0, 16.0, 46.0)
    phone_pad = _cyl_y(68.0, 12.0, 0.0, 0.0, 0.0).rotate([-30.0, 0.0, 0.0]).translate([-14.0, 4.0, 80.0])
    watch_wing = _box_centered(42.0, 16.0, 12.0, 22.0, 16.0, 62.0)
    watch_head = _cyl_z(38.0, 12.0, 34.0, 14.0, 64.0)

    stand = base + pillar + phone_pad + watch_wing + watch_head
    stand = stand - _cyl_y(puck_d, 10.0, 0.0, -2.5, 0.0).rotate([-30.0, 0.0, 0.0]).translate([-14.0, 4.0, 80.0])
    stand = stand - _cyl_z(watch_d, 10.0, 34.0, 14.0, 66.0)
    stand = stand - _box_centered(8.0, 32.0, 64.0, -14.0, 24.0, 42.0)
    return _place_z0(stand)


def _build_keyboard_vertical_stand(specs: dict) -> Manifold:
    """5. Twin-slot upright mechanical keyboard display stand (28 mm slots)."""
    slot = specs["addons_fit"]["keyboard_slot_mm"]
    w, d = 164.0, 124.0
    base = _box_centered(w, d, 12.0, 0.0, 0.0, 6.0)
    # 3 vertical ribs along Y forming two 28 mm slots
    for cy in (-42.0, 0.0, 42.0):
        base = base + _box_centered(w, 12.0, 68.0, 0.0, cy, 38.0)
    # Center saddle arch cutouts so it prints sleek
    for cy in (-42.0, 0.0, 42.0):
        base = base - _box_centered(80.0, 16.0, 32.0, 0.0, cy, 58.0)
    # Verify slot widths between ribs: (-42+6=-36 to -6) = 30mm (~28mm+fit), (+6 to +36) = 30mm
    _ = slot
    return _place_z0(base)


def _build_streamdeck_mount(specs: dict) -> tuple[Manifold, float]:
    """6. Front-rail 35-deg Elgato Stream Deck MK1/MK2 cradle (118.5 x 84.5 mm)."""
    dw = specs["dowel"]
    sd_w, sd_h = specs["addons_fit"]["streamdeck_cavity_mm"]
    outer_w = sd_w + 14.0  # 132.5
    outer_h = sd_h + 14.0  # 98.5

    neck = _box_centered(64.0, 36.0, 22.0, 0.0, -26.0, 2.0)
    cradle = _box_centered(outer_w, 24.0, outer_h, 0.0, 0.0, 0.0).rotate([-35.0, 0.0, 0.0]).translate([0.0, -48.0, 20.0])
    pocket = _box_centered(sd_w, 20.0, sd_h, 0.0, -6.0, 0.0).rotate([-35.0, 0.0, 0.0]).translate([0.0, -48.0, 20.0])
    usb_hole = _box_centered(26.0, 28.0, 22.0, 0.0, -2.0, -8.0).rotate([-35.0, 0.0, 0.0]).translate([0.0, -48.0, 20.0])
    return _rail_addon_from_parts(84.0, dw, [neck, cradle], [pocket, usb_hole])


def _build_controller_mount(specs: dict) -> tuple[Manifold, float]:
    """7. Front-rail twin-hook gamepad / controller mount."""
    dw = specs["dowel"]
    w = 88.0
    solids = [_box_centered(w, 42.0, 12.0, 0.0, -28.0, -4.0)]
    for sx in (-1.0, 1.0):
        cx = sx * 28.0
        solids.append(_box_centered(16.0, 48.0, 14.0, cx, -42.0, -14.0))
        solids.append(_box_centered(16.0, 12.0, 32.0, cx, -62.0, -4.0))
        solids.append(_box_centered(16.0, 16.0, 18.0, cx, -42.0, -8.0))
    return _rail_addon_from_parts(w, dw, solids, [])


def _build_laptop_angled_riser(_specs: dict) -> Manifold:
    """8. 15-deg ventilated angled laptop riser stand (195 x 175 x 58 mm)."""
    w, d = 195.0, 175.0
    # Two side-truss beams connected by front/rear crossbars
    riser = _box_centered(w, 16.0, 14.0, 0.0, -d / 2.0 + 8.0, 7.0)
    riser = riser + _box_centered(w, 16.0, 56.0, 0.0, d / 2.0 - 8.0, 28.0)
    for sx in (-1.0, 1.0):
        cx = sx * (w / 2.0 - 10.0)
        deck = _box_centered(20.0, d + 4.0, 10.0, 0.0, 0.0, 0.0).rotate([14.5, 0.0, 0.0]).translate([cx, 0.0, 31.0])
        riser = riser + deck
        riser = riser + _box_centered(20.0, d, 10.0, cx, 0.0, 5.0)
    # Front retention lip
    riser = riser + _box_centered(w, 8.0, 20.0, 0.0, -d / 2.0 + 4.0, 14.0)
    # Center deck bridge for structural rigidity
    riser = riser + _box_centered(w - 30.0, 24.0, 8.0, 0.0, 0.0, 28.0)
    return _place_z0(riser)


def _build_speaker_stand_drawer(specs: dict) -> Manifold:
    """9. 10-deg studio speaker stand with hidden front storage cubby."""
    cav_w, cav_d, cav_h = specs["addons_fit"]["speaker_drawer_cavity_mm"]
    w = cav_w + 16.0  # 146.0
    d = cav_d + 16.0  # 171.0
    h = cav_h + 36.0  # 80.0

    # Side profile with 8-deg upward tilt toward user (front higher, rear lower)
    stand = _box_centered(w, d, h - 10.0, 0.0, 0.0, (h - 10.0) / 2.0)
    top_wedge = _box_centered(w, d + 4.0, 18.0, 0.0, 0.0, 0.0).rotate([-8.0, 0.0, 0.0]).translate([0.0, 0.0, h - 12.0])
    stand = stand + top_wedge
    # Rear speaker stop lip so upward-tilted speaker never slides back
    stand = stand + _box_centered(w, 8.0, 16.0, 0.0, d / 2.0 - 4.0, h - 14.0)
    # Cut hidden front storage cubby
    stand = stand - _box_centered(cav_w, cav_d + 14.0, cav_h, 0.0, -8.0, 6.0 + cav_h / 2.0)
    return _place_z0(stand)


def _build_cup_mug_holder(specs: dict) -> tuple[Manifold, float]:
    """10. Front-rail reinforced coffee mug & cup holder (Ø88 mm bore + 26 mm handle slot)."""
    dw = specs["dowel"]
    bore_d = specs["addons_fit"]["mug_well_bore_mm"]
    outer_d = bore_d + 14.0  # 102.0
    cy = -(outer_d / 2.0 + 18.0)  # -69.0

    arm = _box_centered(52.0, 26.0, 24.0, 0.0, -22.0, 2.0)
    cup = _cyl_z(outer_d, 68.0, 0.0, cy, -16.0)
    well = _cyl_z(bore_d, 66.0, 0.0, cy, -11.0)
    handle_slot = _box_centered(26.0, 32.0, 56.0, 0.0, cy - outer_d / 2.0 + 6.0, -2.0)
    return _rail_addon_from_parts(56.0, dw, [arm, cup], [well, handle_slot])


def _build_coaster_dock(specs: dict) -> Manifold:
    """11. Minimalist 4-coaster holder dock (Ø97 mm well + dual finger scoops)."""
    bore_d = specs["addons_fit"]["coaster_well_bore_mm"]
    outer = bore_d + 11.0  # 108.0
    dock = _cyl_z(outer, 36.0, 0.0, 0.0, 18.0)
    dock = dock - _cyl_z(bore_d, 34.0, 0.0, 0.0, 21.0)
    dock = dock - _box_centered(outer + 6.0, 30.0, 26.0, 0.0, 0.0, 26.0)
    return _place_z0(dock)


def _build_pencil_cup_rail(specs: dict) -> tuple[Manifold, float]:
    """12. Front-rail 3-compartment pen, marker & caliper cup."""
    dw = specs["dowel"]
    w, d, h = 78.0, 58.0, 90.0
    cy = -44.0
    arm = _box_centered(w, 22.0, 26.0, 0.0, -20.0, 0.0)
    cup = _box_centered(w, d, h, 0.0, cy, -24.0)
    # 3 vertical compartments
    cuts = [
        _box_centered(20.0, d - 10.0, h - 6.0, -23.0, cy, -20.0),
        _box_centered(20.0, d - 10.0, h - 6.0, 0.0, cy, -20.0),
        _box_centered(20.0, d - 10.0, h - 6.0, 23.0, cy, -20.0),
    ]
    return _rail_addon_from_parts(w, dw, [arm, cup], cuts)


def _build_sticky_note_tray(specs: dict) -> Manifold:
    """13. Minimalist 3x3-inch Post-it sticky note dispenser tray."""
    nw, nd = specs["addons_fit"]["sticky_note_well_mm"]
    w, d, h = nw + 10.0, nd + 10.0, 30.0
    tray = _box_centered(w, d, h, 0.0, 0.0, h / 2.0)
    tray = tray - _box_centered(nw, nd, h - 4.0, 0.0, 0.0, h / 2.0 + 3.0)
    tray = tray - _box_centered(32.0, 22.0, h, 0.0, -d / 2.0 + 4.0, h / 2.0 + 4.0)
    return _place_z0(tray)


def _build_glasses_holder_rail(specs: dict) -> tuple[Manifold, float]:
    """14. Front-rail contoured eyeglasses & safety-goggles holder."""
    dw = specs["dowel"]
    w = 148.0
    arm = _box_centered(54.0, 28.0, 18.0, 0.0, -22.0, 0.0)
    tray = _box_centered(w, 46.0, 8.0, 0.0, -40.0, -4.0)
    lip = _box_centered(w, 6.0, 16.0, 0.0, -60.0, 2.0)
    bridge = _box_centered(18.0, 32.0, 18.0, 0.0, -42.0, 5.0)
    return _rail_addon_from_parts(54.0, dw, [arm, tray, lip, bridge], [])


def _build_taskcard_cradle(specs: dict) -> Manifold:
    """15. CardCradle-style 3x5 task card holder + pen trough."""
    card_w, slot_d = specs["addons_fit"]["taskcard_slot_mm"]
    w = card_w + 13.0  # 142.0
    d = 66.0
    cradle = _box_centered(w, d, 24.0, 0.0, 0.0, 12.0)
    cradle = cradle + _box_centered(w, 22.0, 36.0, 0.0, 16.0, 26.0)
    # Angled display slot & rear reserve stack slot & front pen groove
    cradle = cradle - _box_centered(card_w, 4.0, 26.0, 0.0, 4.0, 26.0)
    cradle = cradle - _box_centered(card_w, slot_d, 28.0, 0.0, 18.0, 34.0)
    cradle = cradle - _cyl_x(12.0, card_w, 0.0, -18.0, 24.0, segs=24)
    return _place_z0(cradle)


def _build_flip_calendar_stand(_specs: dict) -> Manifold:
    """16. Minimalist desktop flip-card calendar / bench status frame."""
    w, d, h = 132.0, 54.0, 92.0
    base = _box_centered(w, d, 12.0, 0.0, 0.0, 6.0)
    pillars = _box_centered(12.0, 18.0, h - 8.0, -w / 2.0 + 10.0, 6.0, h / 2.0)
    pillars = pillars + _box_centered(12.0, 18.0, h - 8.0, w / 2.0 - 10.0, 6.0, h / 2.0)
    top_bar = _box_centered(w - 8.0, 12.0, 10.0, 0.0, 6.0, h - 5.0)
    # Flip-ring loops & angled card tray anchored into solid base (z=12) and rings
    ring_l = _cyl_x(18.0, 8.0, -32.0, 5.0, h - 7.0, segs=24)
    ring_r = _cyl_x(18.0, 8.0, 32.0, 5.0, h - 7.0, segs=24)
    card_plate = _box_centered(w - 34.0, 5.0, 72.0, 0.0, 0.0, 0.0).rotate([-6.0, 0.0, 0.0]).translate([0.0, 1.0, 44.0])
    stand = base + pillars + top_bar + ring_l + ring_r + card_plate
    return _place_z0(stand)


def _build_deskrail_bar_200(_specs: dict) -> Manifold:
    """17. 200 mm DeskRail / KeyRail modular dovetail mounting bar (3x M4 countersunk)."""
    w = 200.0
    prof = CrossSection([[
        (-12.0, 0.0), (12.0, 0.0), (12.0, 8.0), (9.0, 8.0),
        (12.0, 18.0), (12.0, 24.0), (-12.0, 24.0), (-12.0, 18.0),
        (-9.0, 8.0), (-12.0, 8.0),
    ]])
    # Extrude along X by w
    bar = prof.extrude(w).translate([0.0, 0.0, -w / 2.0]).rotate([90.0, 0.0, 0.0]).rotate([0.0, 0.0, 90.0])
    for mx in (-60.0, 0.0, 60.0):
        bar = bar - _cyl_y(4.5, 32.0, mx, 0.0, 13.0, segs=20)
        bar = bar - _cyl_y(8.5, 8.0, mx, -10.0, 13.0, segs=20)
    return _place_z0(bar)


def main() -> None:
    specs = json.loads(SPECS_PATH.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Entries: (filename, mesh_or_(mesh, dowel_z_in_stl))
    builders = [
        ("addon_laptop_vertical_dock.stl", (_build_laptop_vertical_dock(specs), None)),
        ("addon_minipc_underslung_cradle.stl", (_build_minipc_underslung_cradle(specs), None)),
        ("addon_pcb_test_sled.stl", (_build_pcb_test_sled(specs), None)),
        ("addon_usb_hub_power_clip.stl", _build_usb_hub_power_clip(specs)),
        ("addon_headset_hanger.stl", (_build_headset_hanger(specs), None)),
        ("addon_under_drawer_tray.stl", (_build_under_drawer_tray(specs), None)),
        ("addon_cable_comb_raceway.stl", _build_cable_comb_raceway(specs)),
        ("addon_tool_gridfinity_caddy.stl", (_build_tool_gridfinity_caddy(specs), None)),
        # 17 Workspace Hero inspired additions:
        ("addon_magsafe_phone_mount.stl", _build_magsafe_phone_mount(specs)),
        ("addon_watch_charger_dock.stl", _build_watch_charger_dock(specs)),
        ("addon_tablet_stand_rail.stl", _build_tablet_stand_rail(specs)),
        ("addon_radial_charging_stand.stl", (_build_radial_charging_stand(specs), None)),
        ("addon_keyboard_vertical_stand.stl", (_build_keyboard_vertical_stand(specs), None)),
        ("addon_streamdeck_mount.stl", _build_streamdeck_mount(specs)),
        ("addon_controller_mount.stl", _build_controller_mount(specs)),
        ("addon_laptop_angled_riser.stl", (_build_laptop_angled_riser(specs), None)),
        ("addon_speaker_stand_drawer.stl", (_build_speaker_stand_drawer(specs), None)),
        ("addon_cup_mug_holder.stl", _build_cup_mug_holder(specs)),
        ("addon_coaster_dock.stl", (_build_coaster_dock(specs), None)),
        ("addon_pencil_cup_rail.stl", _build_pencil_cup_rail(specs)),
        ("addon_sticky_note_tray.stl", (_build_sticky_note_tray(specs), None)),
        ("addon_glasses_holder_rail.stl", _build_glasses_holder_rail(specs)),
        ("addon_taskcard_cradle.stl", (_build_taskcard_cradle(specs), None)),
        ("addon_flip_calendar_stand.stl", (_build_flip_calendar_stand(specs), None)),
        ("addon_deskrail_bar_200.stl", (_build_deskrail_bar_200(specs), None)),
    ]

    bed_xy, bed_z = specs["addons_fit"]["printer_bed_limit_mm"][:2], specs["addons_fit"]["printer_bed_limit_mm"][2]
    manifest_parts = {}
    for fname, built in builders:
        mesh, dowel_z = built
        assert mesh.status().name == "NoError", f"{fname}: status={mesh.status().name}"
        shells = len(mesh.decompose())
        assert shells == 1, f"{fname}: expected 1 shell, got {shells}"
        bb = [round(float(v), 4) for v in mesh.bounding_box()]
        assert abs(bb[2]) < 1e-4, f"{fname}: z_min={bb[2]} != 0"
        vol = round(float(mesh.volume()), 2)
        assert vol > 0.0, f"{fname}: zero volume"
        dx, dy, dz = bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]
        assert dx <= bed_xy[0] and dy <= bed_xy[1] and dz <= bed_z, (
            f"{fname}: exceeds bed ({dx:.1f}x{dy:.1f}x{dz:.1f})"
        )

        out_path = OUT_DIR / fname
        tris = _write_binary_stl(mesh, out_path, f"mywork-bench {fname}")
        manifest_parts[fname] = {
            "file": f"stl/{fname}",
            "printed": True,
            "bbox": bb,
            "volume_mm3": vol,
            "triangles": tris,
            "shells": shells,
            "dowel_z_in_stl": dowel_z,
        }
        print(f"  {fname:36s} vol={vol/1000:6.1f} cm3  tris={tris:5d}  bbox=[{dx:.1f} x {dy:.1f} x {dz:.1f}]")

    manifest = {
        "stage": "03-cad-rail-addons",
        "parts": manifest_parts,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {MANIFEST_PATH} ({len(manifest_parts)} STLs)")


if __name__ == "__main__":
    main()
