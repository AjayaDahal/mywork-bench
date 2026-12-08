# MyWork-Bench (72" × 30" Modular Lab Bench & Digital Twin)

A mathematically verified, 3D-printable **dual-dowel modular desk shelf & rail ecosystem** (inspired by *The Workspace Hero* & *Printables #1692990*) tailored for a **72" × 30" (`1828.8 × 762.0 mm`)** white electronics/software lab bench — paired with an interactive **18×7 Digital Twin Bench Planner** so you can drag, swap, add monitors/gear/addons, pin notes, and finalize your layout before printing a single part.

---

## Engineering & Fit Math (`01-sizing-math/bench_sizing.py`)

| Parameter | Value / Proof | Gate |
|---|---|---|
| **White Desk Envelope** | `72" × 30"` = `1828.8 × 762.0 mm` (`18×7` @ `100 mm` grid) | PASS |
| **Structural Rails** | `2× 7/8"` hardwood dowels (`Ø22.225 mm`, tol `22.0–22.5 mm`) | PASS |
| **Dowel Bore & Pinch Lock** | `Ø22.75 mm` leg bore (`+0.25 mm` over `22.5 mm` max) + `M4×20` pinch collar locks down to `21.55 mm` | PASS |
| **Zero-Splice 48" Dowel Cut** | `2× 1188.0 mm` (`46.77"`) cuts cleanly from `2× 48"` (`1219.2 mm`) stock (`31.2 mm` trim) | PASS |
| **Euler-Bernoulli Sag (`400 mm` span)** | **`0.52 mm`** (`L/769`, SF `13.2×`) @ `10 kg` · **`0.78 mm`** (`L/513`, SF `8.79×`) @ `15 kg` | PASS |
| **Rear Monitor C-Clamp Zone** | Shelf rear at `Y = 650 mm` → **`112.0 mm`** zone clears `100 mm` clamp by `+12.0 mm` | PASS |
| **Under-Shelf Clear Opening** | **`92.0 mm`** arch height (Mini-PC cradle sits `40 mm` off desk; Pull Drawer `30 mm` off desk) | PASS |
| **Print Bed Fit** | All 14 printed STLs fit within **`215 × 215 × 210 mm`** (`220 × 220` printer bed) | PASS |

---

## Directory Map

```text
mywork-bench/
├── 01-sizing-math/       # Parametric sizing, tolerances, deflection math & bench_specs.json
├── 02-cad-shelf-core/    # 7 single-shell manifold3d STLs (legs, flat & 4x4 Gridfinity tiles, rail clamp, 1188mm dowel proxy)
├── 03-cad-rail-addons/   # 8 single-shell lab addons (laptop dock, mini-PC cradle, PCB sled, USB clip, headset hook, drawer, cable comb, 2x4 caddy)
├── 04-digital-twin/      # Persisted bench_layout.json matching your real 72"x30" setup
├── 05-viewer/            # Viewer Standard v1 + Interactive 18x7 Digital Twin Planner & /api/layout server
├── index.html            # Redirects cleanly to 05-viewer/viewer/
└── tests/                # Pytest math, STL integrity, and manifold3d 3D boolean collision suite
```

## Quick Start

```bash
python3 01-sizing-math/bench_sizing.py
../fpv-drone/.venv/bin/python 02-cad-shelf-core/generate_shelf_core.py
../fpv-drone/.venv/bin/python 03-cad-rail-addons/generate_rail_addons.py
python3 05-viewer/make_viewer.py
python3 -m pytest -v tests/test_project.py
python3 05-viewer/serve_viewer.py        # Open http://127.0.0.1:28782/viewer/
```
