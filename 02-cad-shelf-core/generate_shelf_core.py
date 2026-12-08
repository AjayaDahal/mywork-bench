#!/usr/bin/env python3
"""02-cad-shelf-core/generate_shelf_core.py — Watertight manifold3d STL generator
for the modular dual-dowel desk shelf core components.

Generates 7 single-shell STLs in 02-cad-shelf-core/stl/:
  1. shelf_end_leg.stl            (blind 18mm dowel sockets + M4 pinch collars)
  2. shelf_mid_leg.stl            (through 24mm dowel sockets + M4 pinch collars)
  3. shelf_tile_flat_200.stl      (199.6 x 210 mm flat desk shelf deck + C-saddles)
  4. shelf_tile_gridfinity_200.stl (199.6 x 210 mm 4x4 Gridfinity pocket deck + C-saddles)
  5. rail_clamp_body.stl          (universal dowel clamp upper body + M5 nut trap + dovetail)
  6. rail_clamp_jaw.stl           (matching lower clamping jaw)
  7. hardware_dowel_1188mm.stl    (7/8" x 1188 mm hardwood dowel hardware proxy)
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

CIRC_SEGS = 64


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


def _place_z0(mesh: Manifold) -> Manifold:
    bb = mesh.bounding_box()
    return mesh.translate([0.0, 0.0, -float(bb[2])])


def _box_centered(wx: float, wy: float, wz: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0) -> Manifold:
    return Manifold.cube([wx, wy, wz], center=True).translate([cx, cy, cz])


def _cyl_x(diameter: float, length: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0, segs: int = CIRC_SEGS) -> Manifold:
    return Manifold.cylinder(length, diameter / 2.0, diameter / 2.0, circular_segments=segs, center=True).rotate([0.0, 90.0, 0.0]).translate([cx, cy, cz])


def _cyl_y(diameter: float, length: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0, segs: int = CIRC_SEGS) -> Manifold:
    return Manifold.cylinder(length, diameter / 2.0, diameter / 2.0, circular_segments=segs, center=True).rotate([90.0, 0.0, 0.0]).translate([cx, cy, cz])


def _cyl_z(diameter: float, length: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0, segs: int = CIRC_SEGS) -> Manifold:
    return Manifold.cylinder(length, diameter / 2.0, diameter / 2.0, circular_segments=segs, center=True).translate([cx, cy, cz])


def _hex_y(across_flats: float, length: float, cx: float = 0.0, cy: float = 0.0, cz: float = 0.0) -> Manifold:
    # Circumradius for a flat-to-flat hexagon
    r_circ = across_flats / math.sqrt(3.0)
    return Manifold.cylinder(length, r_circ, r_circ, circular_segments=6, center=True).rotate([90.0, 0.0, 0.0]).translate([cx, cy, cz])


def _build_leg(specs: dict, blind: bool) -> Manifold:
    """Build end leg (blind=True) or intermediate support leg (blind=False).

    Built in assembled local frame:
      X in [-12, +12] (24 mm wide; for blind end leg, -12..-6 is solid outer cap)
      Y in [-105, +105] (210 mm deep, dowels at Y = +/-80)
      Z in [0, 122] (122 mm tall, dowel center at Z = 108)
    Then rotated flat onto print bed so X_asm=-12 lies at Z_print=0.
    """
    sh = specs["shelf"]
    dw = specs["dowel"]

    leg_w = sh["leg_width_mm"]          # 24.0
    depth = sh["shelf_depth_mm"]        # 210.0
    z_top = sh["z_leg_top_mm"]          # 122.0
    z_rail = sh["z_rail_center_mm"]     # 108.0
    y_rail = sh["rail_cc_mm"] / 2.0     # 80.0
    h_arch = sh["h_under_clear_mm"]     # 92.0
    bore_d = dw["leg_bore_mm"]          # 22.75
    cap_t = sh["end_cap_t_mm"]          # 6.0

    # Side profile in (Y, Z) extruded along X by leg_w
    # Outer contour with tapered lower feet and top deck ledge
    profile = CrossSection([[
        (-102.0, 0.0),
        (-54.0, 0.0),
        (-54.0, 82.0),
        (-42.0, h_arch),
        (42.0, h_arch),
        (54.0, 82.0),
        (54.0, 0.0),
        (102.0, 0.0),
        (105.0, 12.0),
        (105.0, z_top),
        (-105.0, z_top),
        (-105.0, 12.0),
    ]])
    leg = profile.extrude(leg_w).translate([0.0, 0.0, -leg_w / 2.0])
    # Extrude is along Z in CrossSection; rotate so profile (Y, Z) -> world (Y, Z) and extrusion -> X
    # Actually CrossSection is (X, Y) extruded along Z. Map (X_cs, Y_cs, Z_cs) -> (Z_cs, X_cs, Y_cs):
    # rotate([90, 0, 90]) maps (x, y, z) -> (z, x, y). Let's verify:
    # R_z(90): (x, y, z) -> (-y, x, z); then R_x(90): (-y, x, z) -> (-y, -z, x)? Wait:
    # Easier: rotate([90, 0, 0]) maps (x, y, z) -> (x, -z, y); then rotate([0, 0, 90]) maps (x, -z, y) -> (z, x, y)!
    leg = profile.extrude(leg_w).translate([0.0, 0.0, -leg_w / 2.0]).rotate([90.0, 0.0, 0.0]).rotate([0.0, 0.0, 90.0])

    # Add stiffening collar bosses around each dowel on +/-X faces (slight 2 mm proud ring? Keep flush X in [-12, +12] so tiles/bays mate cleanly!)
    # Cut dowel bores + inward pinch relief slits + M4 pinch bolt & hex nut traps
    cuts = []
    for sy in (-1.0, 1.0):
        yc = sy * y_rail
        if blind:
            # Blind bore opens at +X (+12), stops 6 mm short of -X (-12) -> ends at X = -6.0
            bore_len = leg_w - cap_t + 2.0
            bore_cx = -leg_w / 2.0 + cap_t + bore_len / 2.0
            cuts.append(_cyl_x(bore_d, bore_len, cx=bore_cx, cy=yc, cz=z_rail))
        else:
            cuts.append(_cyl_x(bore_d, leg_w + 4.0, cx=0.0, cy=yc, cz=z_rail))

        # Horizontal pinch relief slit on inner pillar side (from bore toward Y=0)
        slit_y = sy * (y_rail - 18.0)
        slit_x = 3.0 if blind else 0.0
        slit_wx = (leg_w - cap_t + 2.0) if blind else (leg_w + 4.0)
        cuts.append(_box_centered(slit_wx, 24.0, dw["pinch_slot_mm"], cx=slit_x, cy=slit_y, cz=z_rail - 14.0))

        # Vertical M4 pinch screw hole & hex nut trap clamping across the slit
        bolt_y = sy * (y_rail - 22.0)
        cuts.append(_cyl_z(dw["m4_clear_mm"], 28.0, cx=0.0, cy=bolt_y, cz=z_rail - 14.0, segs=24))
        cuts.append(_cyl_z(dw["m4_nut_af_mm"] / math.sqrt(3.0) * 2.0, 6.0, cx=0.0, cy=bolt_y, cz=z_rail - 26.0, segs=6))

        # Silicone anti-slip foot recess under each pillar
        cuts.append(_cyl_z(16.0, 1.6, cx=0.0, cy=sy * 78.0, cz=0.8, segs=32))

    for c in cuts:
        leg = leg - c

    # Lay flat for 3D printing: X_asm=-12 -> Z_print=0, Z_asm in [0, 122] -> X_print in [0, 122]
    leg_print = leg.rotate([0.0, -90.0, 0.0]).translate([z_top, 0.0, leg_w / 2.0])
    return _place_z0(leg_print)


def _build_tile(specs: dict, gridfinity: bool) -> Manifold:
    """Build 200mm bay shelf tile (flat or 4x4 Gridfinity).

    Assembled local frame:
      X in [-99.8, +99.8] (199.6 mm)
      Y in [-105.0, +105.0] (210.0 mm, dowels at Y = +/-80, Z = 108)
      Top deck at Z = 128.0 (deck bottom Z = 122.0, saddles down to Z = 100.0)
    Note: C-saddles span X in [-74, +74] (148 mm) so they NEVER hit the 24mm legs!
    """
    sh = specs["shelf"]
    af = specs["addons_fit"]
    dw = specs["dowel"]

    tx = sh["tile_x_mm"]                # 199.6
    ty = sh["shelf_depth_mm"]           # 210.0
    saddle_len = sh["tile_saddle_len_mm"]  # 148.0
    y_rail = sh["rail_cc_mm"] / 2.0     # 80.0
    z_rail = sh["z_rail_center_mm"]     # 108.0
    z_deck_bot = sh["z_leg_top_mm"]     # 122.0
    z_deck_top = sh["z_shelf_top_mm"]   # 128.0
    deck_t = z_deck_top - z_deck_bot    # 6.0
    saddle_d = dw["saddle_bore_mm"]     # 22.75

    # Main solid deck (Z = 122..128)
    tile = _box_centered(tx, ty, deck_t, 0.0, 0.0, z_deck_bot + deck_t / 2.0)

    # C-saddle blocks hugging front & rear dowels (Z = 100..123 so >=1 mm overlap into deck)
    for sy in (-1.0, 1.0):
        yc = sy * y_rail
        saddle_blk = _box_centered(saddle_len, 33.0, 23.0, 0.0, yc, 111.5)
        tile = tile + saddle_blk

    # Underside cross stiffening ribs bridging front and rear saddles
    for rx in (-56.0, 0.0, 56.0):
        tile = tile + _box_centered(8.0, 134.0, 10.0, rx, 0.0, 118.0)

    # Subtract dowel saddle bores & underside entry flare (so tile snaps cleanly onto dowels)
    for sy in (-1.0, 1.0):
        yc = sy * y_rail
        tile = tile - _cyl_x(saddle_d, saddle_len + 4.0, 0.0, yc, z_rail)
        tile = tile - _box_centered(saddle_len + 4.0, 20.6, 12.0, 0.0, yc, z_rail - 6.0)

    # Subtle rear cable notch at center back edge (keeps structural rigidity)
    tile = tile - _box_centered(36.0, 16.0, 12.0, 0.0, ty / 2.0 - 4.0, z_deck_top - 2.0)

    if gridfinity:
        # 4x4 Gridfinity recessed socket grid on top surface (42 mm pitch, 4.4 mm deep)
        pitch = af["gridfinity_pitch_mm"]  # 42.0
        pocket_w = pitch - 1.2             # 40.8 mm pocket for 41.5 -> wait: 42 - 0.5 = 41.5mm bin!
        # Standard Gridfinity base lip sits in 42.0mm cell with 41.5mm bin base -> pocket opening 41.9mm, rim wall between cells?
        # Wait: Gridfinity tiles have 42mm pitch raised grid frames around 39mm recessed center wells OR 42mm recessed pad!
        # Let's make crisp 41.9 mm recessed stepped pockets (4.4 mm deep? Wait: if bin is 41.5 x 41.5 and pitch is 42.0, rim wall would be 0.1 mm!).
        # Real Gridfinity baseplates have a 2.8mm wide sloped rim per cell (42.0 - 2*2.15 = 37.7mm inner well) so bin bottom step (36.8mm) seats cleanly inside a 37.6mm well!
        # Let's match that: bin base lower step = 36.8mm per cell (for 2x4 bin: outer upper 83.5x167.5, lower Gridfinity locking foot per cell = 36.8x36.8x4.2mm),
        # and Gridfinity tile pocket = 37.6x37.6x4.4mm per 42mm cell (leaving sturdy 4.4mm grid walls between cells!).
        # Wait: let's make sure the deck under the 4.4mm pocket still has >=2.5mm solid thickness: raise top to Z=129.0? No, keep Z=128.0 and pocket depth 3.4 mm -> 2.6 mm solid floor!
        well_w = 37.6
        well_d = 3.4
        for gx in range(4):
            for gy in range(4):
                cx = (gx - 1.5) * pitch
                cy = (gy - 1.5) * pitch
                tile = tile - _box_centered(well_w, well_w, well_d + 1.0, cx, cy, z_deck_top - well_d / 2.0 + 0.5)
        # Print right-side-up: Z_asm=100 -> Z_print=0
        return _place_z0(tile)

    # Flat tile prints upside-down (top deck flat on bed Z_print=0)
    tile_print = tile.rotate([180.0, 0.0, 0.0]).translate([0.0, 0.0, z_deck_top])
    return _place_z0(tile_print)


def _build_rail_clamp_body(specs: dict) -> Manifold:
    """Universal dowel clamp upper body with M5 pinch lug & front 45-deg dovetail."""
    dw = specs["dowel"]
    cd = dw["clamp_saddle_mm"]  # 22.60

    # Body spans X:44, Y:48 (centered on dowel Y=0, front dovetail at Y=-24), Z:36
    body = _box_centered(44.0, 34.0, 26.0, 0.0, 0.0, 13.0)
    # Pinch lug extending toward +Y
    body = body + _box_centered(44.0, 18.0, 16.0, 0.0, 20.0, 10.0)
    # Front dovetail mounting block at Y=-19
    body = body + _box_centered(34.0, 12.0, 24.0, 0.0, -18.0, 13.0)

    # Subtract dowel saddle along X (centered at Y=0, Z=10)
    body = body - _cyl_x(cd, 48.0, 0.0, 0.0, 9.0)
    # Open bottom of saddle so clamp jaw closes upward
    body = body - _box_centered(48.0, cd + 1.0, 14.0, 0.0, 0.0, 2.0)

    # Vertical M5 bolt bore & top hex nut trap on +Y lug
    body = body - _cyl_z(dw["m5_clear_mm"], 24.0, 0.0, 22.0, 10.0, segs=24)
    body = body - _cyl_z(dw["m5_nut_af_mm"] / math.sqrt(3.0) * 2.0, 6.0, 0.0, 22.0, 17.0, segs=6)

    # Dovetail slot cut on front face
    dt = CrossSection([[(-9.0, 0.0), (9.0, 0.0), (12.0, 6.0), (-12.0, 6.0)]]).extrude(26.0).translate([0.0, 0.0, 1.0])
    dt = dt.rotate([90.0, 0.0, 0.0]).translate([0.0, -18.0, 1.0])
    body = body - dt

    return _place_z0(body)


def _build_rail_clamp_jaw(specs: dict) -> Manifold:
    """Matching lower clamping jaw for rail_clamp_body."""
    dw = specs["dowel"]
    cd = dw["clamp_saddle_mm"]

    jaw = _box_centered(44.0, 38.0, 16.0, 0.0, 8.0, 8.0)
    # Subtract top concave dowel saddle
    jaw = jaw - _cyl_x(cd, 48.0, 0.0, 0.0, 17.0)
    # M5 bolt clearance + counterbore at Y=22
    jaw = jaw - _cyl_z(dw["m5_clear_mm"], 20.0, 0.0, 22.0, 8.0, segs=24)
    jaw = jaw - _cyl_z(10.0, 5.0, 0.0, 22.0, 2.5, segs=24)

    return _place_z0(jaw)


def _build_dowel_proxy(specs: dict) -> Manifold:
    """7/8 inch x 1188 mm hardwood dowel proxy."""
    d = specs["dowel"]["nominal_mm"]
    length = specs["shelf"]["dowel_cut_6bay_mm"]
    dowel = _cyl_x(d, length, 0.0, 0.0, d / 2.0, segs=48)
    return _place_z0(dowel)


def main() -> None:
    specs = json.loads(SPECS_PATH.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    parts_builders = [
        ("shelf_end_leg.stl", _build_leg(specs, blind=True), True),
        ("shelf_mid_leg.stl", _build_leg(specs, blind=False), True),
        ("shelf_tile_flat_200.stl", _build_tile(specs, gridfinity=False), True),
        ("shelf_tile_gridfinity_200.stl", _build_tile(specs, gridfinity=True), True),
        ("rail_clamp_body.stl", _build_rail_clamp_body(specs), True),
        ("rail_clamp_jaw.stl", _build_rail_clamp_jaw(specs), True),
        ("hardware_dowel_1188mm.stl", _build_dowel_proxy(specs), False),
    ]

    bed_xy, bed_z = specs["addons_fit"]["printer_bed_limit_mm"][:2], specs["addons_fit"]["printer_bed_limit_mm"][2]
    manifest_parts = {}
    for fname, mesh, is_printed in parts_builders:
        assert mesh.status().name == "NoError", f"{fname}: status={mesh.status().name}"
        shells = len(mesh.decompose())
        assert shells == 1, f"{fname}: expected 1 shell, got {shells}"
        bb = [round(float(v), 4) for v in mesh.bounding_box()]
        assert abs(bb[2]) < 1e-4, f"{fname}: z_min={bb[2]} != 0"
        vol = round(float(mesh.volume()), 2)
        assert vol > 0.0, f"{fname}: zero volume"
        if is_printed:
            dx = bb[3] - bb[0]
            dy = bb[4] - bb[1]
            dz = bb[5] - bb[2]
            assert dx <= bed_xy[0] and dy <= bed_xy[1] and dz <= bed_z, (
                f"{fname}: exceeds print bed ({dx:.1f}x{dy:.1f}x{dz:.1f})"
            )

        out_path = OUT_DIR / fname
        tris = _write_binary_stl(mesh, out_path, f"mywork-bench {fname}")
        manifest_parts[fname] = {
            "file": f"stl/{fname}",
            "printed": is_printed,
            "bbox": bb,
            "volume_mm3": vol,
            "triangles": tris,
            "shells": shells,
        }
        print(f"  {fname:32s} vol={vol/1000:6.1f} cm3  tris={tris:5d}  bbox=[{bb[3]-bb[0]:.1f} x {bb[4]-bb[1]:.1f} x {bb[5]-bb[2]:.1f}]")

    manifest = {
        "stage": "02-cad-shelf-core",
        "parts": manifest_parts,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {MANIFEST_PATH} ({len(manifest_parts)} STLs)")


if __name__ == "__main__":
    main()
