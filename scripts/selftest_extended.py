#!/usr/bin/env python3
"""Extended regression checks for style tokens, canvas containment and fallback previews.

LOCAL SYNTHETIC ONLY. These checks do not use or claim any official hidden case or score.
"""

from __future__ import annotations

import argparse
import json
import shutil
import struct
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from figurelock.common import StyleModel, save_json
from figurelock.pipeline import run_pipeline
from figurelock.render import _fallback_raster, png_info


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")



def _pixel_at(png_path, width, height, x, y):
    data = png_path.read_bytes()
    pos = 8
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        if kind == b"IDAT":
            idat.extend(data[pos + 8:pos + 8 + length])
        pos += 12 + length
    raw = zlib.decompress(bytes(idat))
    stride = 1 + width * 3
    offset = y * stride + 1 + x * 3
    return tuple(raw[offset:offset + 3])


def run_extended(root):
    assertions = []
    root.mkdir(parents=True, exist_ok=True)

    # 1. Underscore token names, semantic aliases, positional palettes and top-level type tables.
    style = StyleModel({
        "palette": {"data_main": "#112233", "control_ref": "#445566", "colors": ["#AA0000", "#00AA00", "#0000AA"]},
        "semantic_role_colors": {"treated": "data_main", "control": "control_ref", "accented": "secondary"},
        "font_sizes": {"Subtitle": 18, "axis_label": 11},
        "type_weights": {"subtitle": 600},
    })
    token_ok = (
        style.roles.get("treated") == "#112233"
        and style.roles.get("control") == "#445566"
        and style.roles.get("accented") == "#00AA00"
        and style.tokens.get("primary") == "#AA0000"
        and style.tokens.get("secondary") == "#00AA00"
        and style.series == ["#AA0000", "#00AA00", "#0000AA"]
        and style.font_sizes.get("subtitle") == 18
        and style.font_sizes.get("axis") == 11
        and style.font_weights.get("subtitle") == 600
    )
    assertions.append(("underscore palette tokens, semantic aliases, positional colours and top-level type tables", token_ok, {"tokens": style.tokens, "roles": style.roles, "series": style.series, "sizes": style.font_sizes, "weights": style.font_weights}))

    # 2. Page locking keeps the source coordinate system and fits it uniformly.
    inp, out, work = root / "canvas/input", root / "canvas/output", root / "canvas/work"
    write(inp / "panel.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480" viewBox="0 0 640 480"><rect x="0" y="0" width="640" height="480" fill="#FFFFFF"/><rect x="40" y="40" width="120" height="80" fill="#123456"/></svg>')
    dump(inp / "style.json", {"name": "canvas-only", "palette": {"shape": "#123456"}, "canvas": {"width": 800, "height": 560, "background": "#F8FAFC"}})
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-EXTENDED-CANVAS", "notice": "Not an official case"})
    summary = run_pipeline(inp, out, work, render=False, allow_fallback=False)
    import xml.etree.ElementTree as ET
    produced = ET.fromstring((out / "figures/panel.svg").read_text(encoding="utf-8"))
    canvas_ok = (
        summary["status"] == "complete"
        and produced.get("width") == "800" and produced.get("height") == "560"
        and produced.get("viewBox") == "0 0 640 480"
        and produced.get("preserveAspectRatio") == "xMidYMid meet"
        and produced.get("data-figurelock-background") == "#F8FAFC"
        and "background-color: #F8FAFC" in (produced.get("style") or "")
    )
    assertions.append(("canvas lock keeps source viewBox, root background and uniform fit", canvas_ok, {"status": summary["status"], "width": produced.get("width"), "height": produced.get("height"), "viewBox": produced.get("viewBox"), "preserveAspectRatio": produced.get("preserveAspectRatio"), "style": produced.get("style")}))

    # 3. Stdlib fallback preview honours the locked page, letterboxes, and paints the declared background.
    png = root / "fallback" / "preview.png"
    svg = root / "fallback" / "page.svg"
    write(svg, '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="560" viewBox="0 0 640 480" preserveAspectRatio="xMidYMid meet" style="background-color:#F0F4F8" data-figurelock-background="#F0F4F8"><rect x="0" y="0" width="320" height="480" fill="#112233"/></svg>')
    _fallback_raster(svg, png)
    info = png_info(png)
    bg = _pixel_at(png, 800, 560, 10, 280)
    shape = _pixel_at(png, 800, 560, 60, 60)
    right = _pixel_at(png, 800, 560, 790, 280)
    fallback_ok = (
        info.get("png_valid") is True and info.get("width") == 800 and info.get("height") == 560
        and bg == (240, 244, 248) and right == (240, 244, 248) and shape == (17, 34, 51)
    )
    assertions.append(("fallback preview uses page size, background and uniform contain", fallback_ok, {"png": {"valid": info.get("png_valid"), "width": info.get("width"), "height": info.get("height")}, "left_letterbox": bg, "shape": shape, "right_letterbox": right}))

    return assertions


def main():
    ap = argparse.ArgumentParser(description="FigureLock extended regression self-tests (local synthetic only)")
    ap.add_argument("--root", required=True)
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.clean and root.exists():
        shutil.rmtree(root)
    started = time.time()
    rows = [{"assertion": name, "passed": bool(ok), "detail": detail} for name, ok, detail in run_extended(root)]
    passed = sum(row["passed"] for row in rows)
    report = {
        "schema_version": "figurelock-extended-selftest/1", "official": False,
        "notice": "LOCAL SYNTHETIC ONLY. Not official hidden cases, not official platform scores.",
        "python": sys.version.split()[0], "elapsed_s": round(time.time() - started, 3),
        "assertions_passed": passed, "assertions_total": len(rows), "ok": passed == len(rows),
        "assertions": rows,
    }
    if args.report:
        save_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
