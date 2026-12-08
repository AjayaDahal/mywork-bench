#!/usr/bin/env python3
"""Check this viewer against Viewer Standard v1, the standard every project viewer under "3D Print" follows.

    python3 05-viewer/check_viewer.py                 # kit copy identical to the master, then the browser test
    python3 05-viewer/check_viewer.py --verify-only   # compare the kit copy with the master, no browser
"""
import argparse
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
PROJECTS = HERE.parent.parent
TOOL = PROJECTS / "Mach-X" / "08-viewer" / "viewer_standard.py"
NAME = "mywork-bench"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--shots", type=pathlib.Path, help="folder for screenshots")
    ap.add_argument("--timeout", type=float, default=180.0, help="seconds to wait for the viewer to load")
    ap.add_argument("--verify-only", action="store_true", help="compare the kit copy with the master, no browser")
    a = ap.parse_args()
    if not TOOL.is_file():
        print(f"{TOOL} is not on this machine: the standard's tool lives in the Mach-X project")
        return 2
    spec = importlib.util.spec_from_file_location("viewer_standard", TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    tool.VIEWERS[NAME] = str((HERE / "viewer").relative_to(PROJECTS))
    if hasattr(tool, "SERVERS"):
        tool.SERVERS[NAME] = (HERE.parent.name, str((HERE / "serve_viewer.py").relative_to(HERE.parent)), "/viewer/")
    if a.verify_only:
        return tool.cmd_verify([NAME])
    return tool.cmd_test([NAME], a.shots, a.timeout)


if __name__ == "__main__":
    sys.exit(main())
