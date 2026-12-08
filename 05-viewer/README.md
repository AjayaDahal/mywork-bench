# MyWork-Bench 72×30 Viewer

Interactive 3D engineering viewer and **18×7 Digital Twin Bench Planner** for **MyWork-Bench**, built on **Viewer Standard v1**.

## Open it

```bash
python3 05-viewer/serve_viewer.py          # then open http://127.0.0.1:28782/viewer/
python3 05-viewer/serve_viewer.py 8080     # custom port
```

Always serve via `05-viewer/serve_viewer.py` (never `file://`) so STL loading and `/api/layout` Digital Twin persistence work.

## Tabs

| Tab | What it shows |
| :--- | :--- |
| **Model** | Interactive 3D 72"×30" white bench, modular dowel shelf, rail addons, camera presets (`Front three-quarter`, `Top-Down Grid`, `Front`, `Side`, `Under-Shelf`), explode, section cuts, X-ray, and callouts. |
| **Parts** | Filterable list of all 22 core & addon part instances with mass, material, dimensions, and STL download links. |
| **Planner** | Interactive **18×7 (100 mm) Bench Grid** with drag-to-move, drop-to-swap, 3D dragging on the desk surface, item rotation/layer/size editor, add monitors/gear/addons, shelf bay configurator (`Flat` ↔ `Gridfinity`), pinned bench notes, live BOM, and `Save Twin` syncing directly to `04-digital-twin/bench_layout.json`. |
| **Checks** | Parametric tolerance & Euler-Bernoulli structural gates (`7/7 PASS`). |
| **Checklist** | Browser-persisted planning, printing, cutting, and assembly checklist. |

## Regenerating & Checking

```bash
python3 05-viewer/make_viewer.py                # rebuild viewer/manifest.json
python3 05-viewer/check_viewer.py --verify-only # verify kit/ matches Mach-X master byte-for-byte
python3 05-viewer/check_viewer.py               # full Playwright Viewer Standard v1 check
```
