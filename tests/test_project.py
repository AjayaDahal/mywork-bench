"""tests/test_project.py — Engineering gate suite for mywork-bench."""

import json
import os
import struct
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(path: str) -> dict:
    with open(os.path.join(ROOT, path), "r", encoding="utf-8") as f:
        return json.load(f)


def _read_bytes(path: str) -> bytes:
    with open(os.path.join(ROOT, path), "rb") as f:
        return f.read()


def _read_text(path: str) -> str:
    with open(os.path.join(ROOT, path), "r", encoding="utf-8") as f:
        return f.read()


def test_bench_sizing_math_and_gates():
    specs = _load("01-sizing-math/bench_specs.json")
    assert specs["desk"]["width_mm"] == 1828.8
    assert specs["desk"]["depth_mm"] == 762.0
    assert specs["dowel"]["leg_bore_mm"] - specs["dowel"]["tolerance_max_mm"] >= 0.20
    assert specs["shelf"]["dowel_cut_6bay_mm"] <= specs["shelf"]["stock_dowel_48in_mm"]
    assert specs["shelf"]["rear_clamp_clearance_mm"] >= 10.0
    assert specs["shelf"]["h_under_clear_mm"] >= 88.0
    assert specs["structural"]["delta_10kg_mm"] < 1.0
    assert specs["structural"]["delta_15kg_mm"] < 1.0
    assert specs["structural"]["sf_15kg"] >= 8.0
    assert all(specs["gates"].values()), f"Gate failed: {specs['gates']}"


def _verify_stl_entry(base_dir: str, info: dict, bed_limit: list[float]) -> None:
    assert info["shells"] == 1, f"{info['file']}: shells={info['shells']}"
    assert abs(info["bbox"][2]) < 1e-4, f"{info['file']}: z_min={info['bbox'][2]}"
    fpath = os.path.join(ROOT, base_dir, info["file"])
    assert os.path.isfile(fpath), f"Missing STL: {fpath}"
    data = _read_bytes(os.path.join(base_dir, info["file"]))
    assert len(data) > 84
    tri_count = struct.unpack("<I", data[80:84])[0]
    assert tri_count == info["triangles"] and tri_count > 50
    assert len(data) == 84 + 50 * tri_count
    if info.get("printed", True):
        dx = info["bbox"][3] - info["bbox"][0]
        dy = info["bbox"][4] - info["bbox"][1]
        dz = info["bbox"][5] - info["bbox"][2]
        assert dx <= bed_limit[0] and dy <= bed_limit[1] and dz <= bed_limit[2]


def test_core_and_addon_stls():
    specs = _load("01-sizing-math/bench_specs.json")
    bed = specs["addons_fit"]["printer_bed_limit_mm"]

    core = _load("02-cad-shelf-core/manifest.json")
    assert len(core["parts"]) == 7
    for info in core["parts"].values():
        _verify_stl_entry("02-cad-shelf-core", info, bed)

    addons = _load("03-cad-rail-addons/manifest.json")
    assert len(addons["parts"]) == 25
    for info in addons["parts"].values():
        _verify_stl_entry("03-cad-rail-addons", info, bed)


def test_digital_twin_layout_schema():
    layout = _load("04-digital-twin/bench_layout.json")
    assert layout["bench"]["width_mm"] == 1828.8
    assert layout["bench"]["depth_mm"] == 762.0
    assert len(layout["items"]) >= 12
    for it in layout["items"]:
        assert 1 <= it["col"] <= 18
        assert 1 <= it["row"] <= 7
        assert it["layer"] in ("desk", "under_shelf", "on_shelf", "front_rail", "rear_rail", "vesa")


def test_viewer_standard_bundle_and_links():
    html = _read_text("05-viewer/viewer/index.html")
    app_js = _read_text("05-viewer/viewer/app.js")
    planner_js = _read_text("05-viewer/viewer/planner.js")
    manifest = _load("05-viewer/viewer/manifest.json")
    agent_notes = _read_text("04-digital-twin/AGENT_NOTES.md")

    for token in ["kit/kit.css", "three/addons/", 'id="planner"', 'id="p-grid"', 'id="blueprint-overlay"', 'id="discuss"', 'id="callout-layer"']:
        assert token in html, f"Missing in index.html: {token}"
    for token in ["initKit", "initPlanner", "kit.ready", "rebuildDynamicTwin", "rebuildDynamicShelf"]:
        assert token in app_js, f"Missing in app.js: {token}"
    for token in ["swapItems", "moveItemTo", "/api/layout", "renderBOM", "openBlueprint", "renderDiscussTab"]:
        assert token in planner_js, f"Missing in planner.js: {token}"
    for token in ["Open Messages", "Custom 3D-Printed Part Requests", "Pinned Bench Notes", "Current Bench Inventory"]:
        assert token in agent_notes, f"Missing in AGENT_NOTES.md: {token}"

    assert len(manifest["parts"]) == 22
    assert len(manifest["catalog"]["addons"]) == 25
    assert len(manifest["callouts"]) >= 3
    for p in manifest["parts"]:
        stl_path = os.path.normpath(os.path.join(ROOT, "05-viewer/viewer", p["stl"]))
        assert os.path.isfile(stl_path), f"Missing viewer STL link: {p['stl']}"


def test_serve_viewer_writes_agent_notes_roundtrip():
    import importlib.util
    spec = importlib.util.spec_from_file_location("serve_viewer", os.path.join(ROOT, "05-viewer", "serve_viewer.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)

    notes_path = os.path.join(ROOT, "04-digital-twin", "AGENT_NOTES.md")
    layout = _load("04-digital-twin/bench_layout.json")
    orig_notes = _read_text("04-digital-twin/AGENT_NOTES.md") if os.path.isfile(notes_path) else ""
    try:
        test_data = json.loads(json.dumps(layout))
        test_data["messages"].append({
            "id": "msg_pytest",
            "author": "user",
            "tag": "question",
            "title": "Pytest Sync Check",
            "text": "Verify AGENT_NOTES.md updates dynamically.",
            "attachedCell": {"col": 3, "row": 5},
            "status": "open",
            "createdAt": "2026-12-07T18:25:00Z",
        })
        srv.write_agent_notes_md(test_data)
        updated = _read_text("04-digital-twin/AGENT_NOTES.md")
        assert "Pytest Sync Check" in updated
        assert "C3·R5" in updated
    finally:
        if orig_notes:
            with open(notes_path, "w", encoding="utf-8") as f:
                f.write(orig_notes)


def test_3d_boolean_fit_and_collisions():
    venv_py = "/home/ai-is-taking-over/Projects/3D Print/fpv-drone/.venv/bin/python"
    if not os.path.isfile(venv_py):
        venv_py = os.sys.executable
    res = subprocess.run(
        [venv_py, "-m", "pytest", "-q", os.path.join(ROOT, "tests", "test_fit_collisions.py")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res.returncode == 0, f"Collision suite failed:\n{res.stdout}\n{res.stderr}"
