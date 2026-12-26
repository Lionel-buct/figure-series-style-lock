#!/usr/bin/env python3
"""Compatibility regression checks for newer FigureLock input forms (local synthetic only)."""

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

from figurelock.common import load_json, save_json
from figurelock.pipeline import run_pipeline
from figurelock.render import png_info


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


def _make_png(path):
    raw = b"\x00" + bytes([255, 0, 0, 0, 255, 0]) + b"\x00" + bytes([0, 0, 255, 255, 255, 0])
    data = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)) + _chunk(b"IDAT", zlib.compress(raw, 6)) + _chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def run_compat(root, render=False, fallback=True):
    assertions = []
    results = []

    # 1. Nested palette, role weights, string canvas and explicit rules.
    inp, out, work = root / "style/input", root / "style/output", root / "style/work"
    style = {
        "name": "compat-style",
        "palette": {
            "colors": {"paper": "#FFFFFF", "ink": "#1F2933", "accent": "#D1495B", "data_main": "#0072B2", "frame_stroke": "#334455", "rule_green": "#00AA00"},
            "series": {"values": ["#0072B2", "#E76F51"]},
        },
        "typography": {
            "fontFamily": "Source Sans 3",
            "weights": {"title": 700, "label": 400, "default": 500},
            "sizes": {"title": 26, "label": 12, "axis": 11, "default": 14},
        },
        "strokes": {"default": 1.4, "frame": 1.0},
        "canvas": "800x560",
        "rules": [
            {"selector": "rect.node", "fill": "accent", "strokeWidth": 2},
            {"selector": "g.frame > rect", "stroke": "frame_stroke"},
            {"selector": "text[data-style-role=title]", "fontWeight": 800, "fill": "ink"},
            {"selector": "#symbol", "fill": "rule_green"},
            {"selector": "text.label", "fontStyle": "italic"},
            {"selector": "rect", "display": "none", "d": "M 0 0"},
        ],
    }
    svg = '''<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480" viewBox="0 0 640 480">
  <defs><rect id="symbol" width="10" height="10" fill="#000000"/></defs>
  <g class="frame"><rect class="node" x="40" y="40" width="120" height="80" fill="#777777"/></g>
  <text id="chart-title" dataStyleRole="title" x="40" y="30" font-family="Times New Roman" font-size="10" fill="#444444">Compatibility panel</text>
  <text id="axis-label" class="label" dataSemanticRole="axis label" x="60" y="160" font-family="Georgia" font-size="9" fill="#555555">0 h</text>
  <use href="#symbol" x="300" y="100"/>
</svg>'''
    dump(inp / "style.json", style)
    write(inp / "panel.svg", svg)
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-COMPAT-STYLE", "notice": "Not an official case"})
    summary = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    results.append(summary)
    cfg = load_json(out / "style_config.json")
    produced = (out / "figures/panel.svg").read_text(encoding="utf-8")
    style_ok = (
        summary["status"] == "complete"
        and cfg["canvas"].get("width") == 800 and cfg["canvas"].get("height") == 560
        and cfg["palette"]["tokens"].get("accent") == "#D1495B"
        and cfg["palette"]["series"] == ["#0072B2", "#E76F51"]
        and cfg["typography"]["weights"].get("title") == 700
        and cfg["typography"]["weights"].get("label") == 400
        and 'width="800"' in produced and 'height="560"' in produced
    )
    assertions.append(("nested palette, string canvas and role weights parsed", style_ok, {"status": summary["status"], "canvas": cfg["canvas"], "tokens": cfg["palette"]["tokens"], "series": cfg["palette"]["series"], "weights": cfg["typography"]["weights"]}))
    # Parse the produced SVG with ElementTree for attribute-level rule assertions.
    import xml.etree.ElementTree as ET
    root_el = ET.fromstring(produced)
    by_id = {el.get("id"): el for el in root_el.iter() if el.get("id")}
    node = next(el for el in root_el.iter() if el.get("class") == "node")
    inline_node = node.get("style", "")
    sym = by_id["symbol"]
    sym_style = sym.get("style", "")
    title = by_id["chart-title"]
    title_style = title.get("style", "")
    label = by_id["axis-label"]
    label_style = label.get("style", "")
    rules_ok = (
        "#D1495B" in inline_node and "stroke-width: 2" in inline_node and "#334455" in inline_node
        and "display" not in inline_node and node.get("d") is None
        and "#00AA00" in (sym_style or sym.get("fill", ""))
        and "font-weight: 800" in title_style and "#1F2933" in title_style
        and "font-style: italic" in label_style and "font-size: 11" in label_style
    )
    assertions.append(("explicit rules selectors, defs scope, camelCase role and safety filter", rules_ok, {"node": inline_node, "symbol": sym_style, "title": title_style, "label": label_style}))

    # 2. Flat row-oriented materials table with semantic aliases.
    inp, out, work = root / "assets/input", root / "assets/output", root / "assets/work"
    icon_a = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="42" fill="#0072B2"/></svg>'
    icon_b = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect x="15" y="25" width="70" height="50" fill="#E76F51"/></svg>'
    write(inp / "assets/centrifuge.svg", icon_a)
    write(inp / "assets/plate_reader.svg", icon_b)
    dump(inp / "assets_map.json", {"materials": [
        {"figure_id": "series_a.svg", "node_id": "slot-centrifuge", "object_type": "centrifuge", "label": "Centrifuge stage", "asset_file": "assets/centrifuge.svg", "icon_id": "icon_cf"},
        {"figure_id": "series_a.svg", "node_id": "slot-reader", "object_type": "plate_reader", "label": "Plate reader", "asset_file": "assets/plate_reader.svg", "icon_id": "icon_pr"},
    ]})
    write(inp / "series_a.svg", '''<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300" viewBox="0 0 600 300">
  <rect id="slot-centrifuge" x="40" y="60" width="120" height="120" fill="#EEEEEE"/>
  <rect id="slot-reader" x="320" y="60" width="120" height="120" fill="#EEEEEE"/>
  <text x="40" y="40" font-family="Arial" font-size="16" fill="#222222">Workflow</text>
</svg>''')
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-COMPAT-ASSETS", "notice": "Not an official case"})
    summary = run_pipeline(inp, out, work, render=False, allow_fallback=fallback)
    results.append(summary)
    amap = load_json(out / "asset_mapping.json")
    keys = sorted(a["asset_key"] for a in amap.get("assets", []))
    assets_ok = summary["status"] == "complete" and amap.get("used_total") == 2 and keys == ["centrifuge", "plate_reader"] and not amap.get("unmatched")
    assertions.append(("row-oriented materials table maps both placeholders", assets_ok, {"status": summary["status"], "keys": keys, "used": amap.get("used_total"), "unmatched": amap.get("unmatched")}))

    # 3. External contract path, spec aliases and result field aliases.
    inp, out, work = root / "contract/input", root / "contract/output", root / "contract/work"
    write(inp / "assets/tube.svg", icon_a)
    write(inp / "panel.svg", '''<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420" viewBox="0 0 640 420">
  <rect id="tube" x="60" y="100" width="100" height="100" fill="#DDDDDD"/>
  <text x="60" y="50" font-family="Arial" font-size="20" fill="#222222">Contract panel</text>
</svg>''')
    dump(inp / "assets_map.json", {"mappings": {"tube": "assets/tube.svg"}})
    external_contract = {
        "required_outputs": ["figures/panel.svg", "style_config.json", "verification.json", "report.md"],
        "required_fields": {
            "case_id": {"expectedType": "string", "required": True},
            "status": {"expectedType": "string", "allowedValues": ["COMPLETE", "partial"], "required": True},
            "unified_figures": {"expectedType": "array", "required": True},
            "sources": {"expectedType": "array", "required": True},
            "reproducibility": {"expectedType": "object", "required": True},
            "self_checks": {"expectedType": "object", "required": True},
            "asset_to_stage_mapping": {"expectedType": "object", "required": True},
            "previews": {"expectedType": "array", "required": True},
        },
    }
    dump(inp / "contracts/result_contract.json", external_contract)
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-COMPAT-CONTRACT", "output_contract": "contracts/result_contract.json", "notice": "Not an official case"})
    summary = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    results.append(summary)
    result = load_json(out / "result.json")
    oc = result.get("output_contract", {})
    contract_ok = (
        summary["status"].lower() == "complete" and oc.get("valid") is True and oc.get("status") == "valid"
        and result.get("status") == "COMPLETE"
        and isinstance(result.get("sources"), list) and result["sources"]
        and isinstance(result.get("reproducibility"), dict) and result["reproducibility"].get("manifest") == "manifest.json"
        and isinstance(result.get("self_checks"), dict) and result["self_checks"].get("status") == "ok"
        and result.get("asset_to_stage_mapping") == {"tube": ["tube"]}
    )
    assertions.append(("external contract and field aliases resolve with real evidence", contract_ok, {"status": summary["status"], "contract": oc, "sources": result.get("sources"), "reproducibility": result.get("reproducibility"), "asset_to_stage_mapping": result.get("asset_to_stage_mapping")}))

    # 4. Auto-discovered contract.json and enum case normalisation.
    inp, out, work = root / "autocontract/input", root / "autocontract/output", root / "autocontract/work"
    write(inp / "panel.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300" viewBox="0 0 400 300"><text x="20" y="40" font-family="Arial" font-size="18" fill="#222222">Auto contract</text></svg>')
    dump(inp / "contract.json", {"required_fields": {"case_id": {"expectedType": "string"}, "status": {"allowed_values": ["Complete", "partial"], "required": True}}})
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-COMPAT-AUTOCONTRACT", "notice": "Not an official case"})
    summary = run_pipeline(inp, out, work, render=False, allow_fallback=fallback)
    results.append(summary)
    result = load_json(out / "result.json")
    auto_ok = summary["status"] == "Complete" and result.get("output_contract", {}).get("valid") is True
    assertions.append(("auto-discovered contract.json and case-normalised enum", auto_ok, {"status": summary["status"], "contract": result.get("output_contract")}))

    # 5. PNG chunk/CRC validation.
    png_dir = root / "png"
    good = png_dir / "good.png"
    data = _make_png(good)
    info_good = png_info(good)
    bad_crc = png_dir / "bad_crc.png"
    corrupt = bytearray(data)
    corrupt[41] ^= 0xFF
    bad_crc.write_bytes(bytes(corrupt))
    info_bad = png_info(bad_crc)
    truncated = png_dir / "truncated.png"
    truncated.write_bytes(data[:-6])
    info_trunc = png_info(truncated)
    png_ok = (
        info_good.get("png_valid") is True and info_good.get("png_crc_ok") is True
        and info_good.get("width") == 2 and info_good.get("height") == 2
        and {"IHDR", "IDAT", "IEND"}.issubset(set(info_good.get("chunks", [])))
        and info_bad.get("png_valid") is False and info_bad.get("png_crc_ok") is False
        and info_trunc.get("png_valid") is False
    )
    assertions.append(("PNG chunks and CRC integrity checked", png_ok, {"good": info_good, "bad_crc": info_bad, "truncated": info_trunc}))

    return results, assertions


def main():
    ap = argparse.ArgumentParser(description="FigureLock compatibility self-tests (local synthetic only)")
    ap.add_argument("--root", required=True)
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.clean and root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    started = time.time()
    results, assertions = run_compat(root, render=args.render, fallback=True)
    rows = [{"assertion": a, "passed": bool(ok), "detail": detail} for a, ok, detail in assertions]
    passed = sum(row["passed"] for row in rows)
    report = {
        "schema_version": "figurelock-compat-selftest/1", "official": False,
        "notice": "LOCAL SYNTHETIC ONLY. Not official hidden cases, not official platform scores.",
        "python": sys.version.split()[0], "elapsed_s": round(time.time() - started, 3),
        "assertions_passed": passed, "assertions_total": len(rows), "ok": passed == len(rows),
        "assertions": rows, "pipeline_statuses": [summary["status"] for summary in results],
    }
    if args.report:
        save_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
