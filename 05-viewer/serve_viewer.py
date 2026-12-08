#!/usr/bin/env python3
"""Serve the MyWork-Bench viewer & Digital Twin API from this checkout on localhost.

    python3 05-viewer/serve_viewer.py [port]     # default 28782, then open http://127.0.0.1:28782/viewer/

Provides:
  - GET  /api/health  -> {"ok": true, "mode": "repo-sync"}
  - GET  /api/layout  -> 04-digital-twin/bench_layout.json
  - POST /api/layout  -> atomically saves 04-digital-twin/bench_layout.json AND 04-digital-twin/AGENT_NOTES.md

Only this project's folder is served, only on 127.0.0.1; hidden files and virtual environments are not.
"""
import argparse
import datetime
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
TWIN_DIR = ROOT / "04-digital-twin"
LAYOUT_PATH = TWIN_DIR / "bench_layout.json"
NOTES_MD_PATH = TWIN_DIR / "AGENT_NOTES.md"
PORT = 28782
MAX_LAYOUT_BYTES = 1024 * 1024


def write_agent_notes_md(data: dict) -> Path:
    """Render bench_layout.json into human- and AI-readable 04-digital-twin/AGENT_NOTES.md."""
    updated = data.get("updated_at") or datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    shelf_cfg = data.get("shelf_config", "6-bay")
    bay_tiles = data.get("bay_tiles", [])
    items = data.get("items", [])
    notes = data.get("notes", [])
    messages = data.get("messages", [])
    custom_reqs = data.get("custom_requests", [])
    changelog = data.get("changelog", [])

    lines: list[str] = [
        "# MyWork-Bench Digital Twin — Notes & Sync Log for Antigravity",
        "",
        f"- **Last Updated:** `{updated}`",
        f"- **Shelf Configuration:** `{shelf_cfg}`",
        f"- **Bay Tiles:** {', '.join(f'B{i+1}:{t}' for i, t in enumerate(bay_tiles)) or 'none'}",
        f"- **Total Placed Items:** `{len(items)}` · **Open Messages:** `{sum(1 for m in messages if m.get('status') == 'open')}` · **Custom Part Requests:** `{len(custom_reqs)}`",
        "",
        "---",
        "",
        "## 1. Open Messages & Discussion for Antigravity",
        "",
    ]

    open_msgs = [m for m in messages if m.get("status", "open") == "open"]
    resolved_msgs = [m for m in messages if m.get("status") != "open"]
    if not open_msgs:
        lines.append("_No open messages right now._")
    else:
        for m in open_msgs:
            tag = m.get("tag", "question")
            author = m.get("author", "user").upper()
            cell = m.get("attachedCell")
            cell_str = f"C{cell['col']}·R{cell['row']}" if isinstance(cell, dict) and "col" in cell else "Bench"
            item_ref = f" · Item `{m['attachedItemId']}`" if m.get("attachedItemId") else ""
            lines.append(f"- **[{author} · {tag}] {m.get('title', 'Untitled')}** (`{cell_str}`{item_ref} · `{m.get('createdAt', '')}`)")
            if m.get("text"):
                lines.append(f"  > {m['text']}")

    if resolved_msgs:
        lines.extend(["", "### Resolved Messages", ""])
        for m in resolved_msgs:
            lines.append(f"- ~~[{m.get('tag', 'note')}] {m.get('title', '')}~~ ({m.get('createdAt', '')})")

    lines.extend([
        "",
        "---",
        "",
        "## 2. Custom 3D-Printed Part Requests",
        "",
    ])
    if not custom_reqs:
        lines.append("_No custom STL requests queued yet._")
    else:
        lines.append("| Name | Cell | Layer | Size (W×D×H mm) | Mount Type | Status | Design Notes |")
        lines.append("|---|---|---|---|---|---|---|")
        for r in custom_reqs:
            dims = r.get("dimsMm", [0, 0, 0])
            lines.append(
                f"| {r.get('name', '')} | C{r.get('col', '?')}·R{r.get('row', '?')} | `{r.get('layer', 'desk')}` | "
                f"{dims[0]}×{dims[1]}×{dims[2]} | {r.get('mountType', '')} | `{r.get('status', 'requested')}` | {r.get('notes', '')} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 3. Pinned Bench Notes",
        "",
    ])
    if not notes:
        lines.append("_No pinned notes._")
    else:
        for n in notes:
            lines.append(f"- **[C{n.get('col', '?')}·R{n.get('row', '?')} · {n.get('color', 'info')}] {n.get('title', '')}**: {n.get('text', '')}")

    lines.extend([
        "",
        "---",
        "",
        "## 4. Recent Layout Changes",
        "",
    ])
    if not changelog:
        lines.append("_No layout changes recorded yet._")
    else:
        for ch in reversed(changelog[-20:]):
            lines.append(f"- `{ch.get('ts', '')}` — {ch.get('summary', '')}")

    lines.extend([
        "",
        "---",
        "",
        "## 5. Current Bench Inventory & Print Status",
        "",
        "| ID | Name | Category | Grid (Col,Row · Span) | Layer | Size (mm) | Print Status | Note |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for it in items:
        dims = it.get("dimsMm", [0, 0, 0])
        lines.append(
            f"| `{it.get('id', '')}` | {it.get('name', '')} | {it.get('category', '')} | "
            f"C{it.get('col', 1)}·R{it.get('row', 1)} ({it.get('spanCols', 1)}×{it.get('spanRows', 1)}) | "
            f"`{it.get('layer', 'desk')}` | {dims[0]}×{dims[1]}×{dims[2]} | "
            f"`{it.get('printStatus', 'planned')}` | {it.get('note', '')} |"
        )
    lines.append("")

    TWIN_DIR.mkdir(parents=True, exist_ok=True)
    tmp = NOTES_MD_PATH.with_suffix(".md.tmp")
    tmp.write_text("\n".join(lines), encoding="utf-8")
    tmp.replace(NOTES_MD_PATH)
    return NOTES_MD_PATH


class Handler(SimpleHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict | str, already_encoded: bool = False) -> None:
        raw = payload.encode("utf-8") if already_encoded else json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path_only = urlsplit(self.path).path
        if path_only in ("/viewer", "/viewer/"):
            self.send_response(302)
            self.send_header("Location", self.path.replace("/viewer", "/05-viewer/viewer", 1))
            self.end_headers()
            return
        if path_only == "/api/health":
            self._send_json(200, {"ok": True, "mode": "repo-sync", "notes_file": "04-digital-twin/AGENT_NOTES.md"})
            return
        if path_only == "/api/layout":
            if not LAYOUT_PATH.is_file():
                self._send_json(404, {"error": "bench_layout.json not found"})
                return
            self._send_json(200, LAYOUT_PATH.read_text(encoding="utf-8"), already_encoded=True)
            return
        super().do_GET()

    def do_POST(self):
        path_only = urlsplit(self.path).path
        if path_only != "/api/layout":
            self._send_json(404, {"error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return
        if length <= 0 or length > MAX_LAYOUT_BYTES:
            self._send_json(400, {"error": "Payload empty or exceeds 1 MB"})
            return
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            self._send_json(400, {"error": "Layout JSON must be an object containing an 'items' list"})
            return

        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        data["updated_at"] = now_iso
        TWIN_DIR.mkdir(parents=True, exist_ok=True)
        tmp_path = LAYOUT_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(LAYOUT_PATH)
        write_agent_notes_md(data)

        self._send_json(200, {
            "ok": True,
            "updated_at": now_iso,
            "items": len(data["items"]),
            "notes": len(data.get("notes", [])),
            "messages": len(data.get("messages", [])),
            "saved_files": ["04-digital-twin/bench_layout.json", "04-digital-twin/AGENT_NOTES.md"],
        })

    def translate_path(self, path):
        resolved = Path(super().translate_path(path)).resolve()
        if not resolved.is_relative_to(ROOT) or any(
            part.startswith(".") or part == "work"
            for part in resolved.relative_to(ROOT).parts
        ):
            return str(ROOT / ".unavailable")
        return str(resolved)

    def list_directory(self, path):
        self.send_error(404)
        return None

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("port", type=int, nargs="?", default=PORT)
    port = parser.parse_args().port
    with ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=ROOT)) as server:
        print(f"http://127.0.0.1:{server.server_port}/viewer/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
