#!/usr/bin/env python3
"""Boundary checks for FigureLock: failures stay honest and canonical style is reusable."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from figurelock.common import load_json, save_json
from figurelock.pipeline import run_pipeline
from figurelock.svg_ops import parse_svg_file
from figurelock.text_terms import snapshot
from selftest import STYLE_0104, SVG_0104, dump, write


def run_boundaries(root, prior_style, render=False, fallback=True):
    base = root / "boundaries"
    assertions = []
    results = []

    # 1. A declared but missing asset must never be reported as used.
    inp, out, work = base / "missing/input", base / "missing/output", base / "missing/work"
    dump(inp / "series/style.json", STYLE_0104)
    write(inp / "series/panel.svg", SVG_0104)
    dump(inp / "series/assets_map.json", {"mappings": {"sample_tube": "assets/not_supplied.svg"}})
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-BOUNDARY-MISSING", "notice": "Not an official case"})
    summary = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    results.append(summary)
    amap = load_json(out / "asset_mapping.json")
    ok = summary["status"] == "partial" and amap["used_total"] == 0 and amap["unmatched"] and amap["unmatched"][0]["reason"] == "asset_source_missing"
    assertions.append(("missing asset yields honest partial", ok, amap["unmatched"]))

    # 2. With no explicit style, presentation is left alone.
    inp, out, work = base / "nostyle/input", base / "nostyle/output", base / "nostyle/work"
    plain = SVG_0104.replace("LOCAL-SYNTHETIC", "Plain input")
    write(inp / "panel.svg", plain)
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-BOUNDARY-NOSTYLE", "notice": "Not an official case"})
    before = snapshot(parse_svg_file(inp / "panel.svg"))
    summary = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    results.append(summary)
    after = snapshot(parse_svg_file(out / "figures/panel.svg"))
    assertions.append(("no style specification is a no-op", summary["status"] == "complete" and before == after, {"status": summary["status"], "equal_snapshot": before == after}))

    # 3. Reuse the canonical config emitted by an earlier run on a newly added panel.
    inp, out, work = base / "reuse/input", base / "reuse/output", base / "reuse/work"
    added = '<svg xmlns="http://www.w3.org/2000/svg" width="680" height="420" viewBox="0 0 680 420"><rect x="30" y="120" width="100" height="200" fill="#123456"/><text id="title" x="30" y="40" font-family="Georgia" font-size="26" fill="#222222">New panel added later</text><text x="30" y="370" font-family="Georgia" font-size="15" fill="#222222">n = 5</text></svg>'
    write(inp / "new_panel.svg", added)
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-BOUNDARY-REUSE", "notice": "Not an official case"})
    summary = run_pipeline(inp, out, work, style_ref=str(prior_style), render=render, allow_fallback=fallback)
    results.append(summary)
    reused = snapshot(parse_svg_file(out / "figures/new_panel.svg"))
    canonical = load_json(out / "style_config.json")
    allowed = {"#1B4965", "#2A9D8F", "#E76F51", "#52606D", "#1F2933", "#D9E2EC", "#F8FAFC"}
    ok = summary["status"] == "complete" and canonical["source"]["kind"] == "cli" and reused["width"] == "800" and reused["height"] == "560" and reused["font_families"] == ["Arial"] and set(reused["colors"]) <= allowed
    assertions.append(("saved canonical style is reusable", ok, {"status": summary["status"], "source_kind": canonical["source"]["kind"], "colors": reused["colors"], "fonts": reused["font_families"]}))

    # 4. An unknown mandatory contract field must make the result partial.
    contract_case = {"case_id": "LOCAL-SYNTHETIC-BOUNDARY-CONTRACT", "notice": "Not an official case", "output_contract": {"case_id": {"type": "string", "required": True}, "status": {"type": "string", "required": True, "enum": ["complete", "partial"]}, "novel_metric": {"type": "string", "required": True}}}
    inp, out, work = base / "contract/input", base / "contract/output", base / "contract/work"
    write(inp / "panel.svg", plain)
    dump(inp / "case.json", contract_case)
    summary = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    results.append(summary)
    result = load_json(out / "result.json")
    ok = summary["status"] == "partial" and result["output_contract"]["status"] == "incomplete" and "novel_metric" in result["output_contract"]["missing"]
    assertions.append(("unknown mandatory contract field is partial", ok, result["output_contract"]))

    # 5. Only an explicit operator binding can supply evidence for a custom field.
    inp, out, work = base / "bound/input", base / "bound/output", base / "bound/work"
    write(inp / "panel.svg", plain)
    dump(inp / "case.json", contract_case)
    dump(work / "bindings.json", {"novel_metric": {"$literal": "operator-supplied-evidence"}})
    summary = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    results.append(summary)
    result = load_json(out / "result.json")
    ok = summary["status"] == "complete" and result["output_contract"]["status"] == "valid" and result.get("novel_metric") == "operator-supplied-evidence"
    assertions.append(("explicit evidence binding resolves contract", ok, {"status": summary["status"], "contract": result["output_contract"], "value": result.get("novel_metric")}))
    return results, assertions


def main():
    ap = argparse.ArgumentParser(description="FigureLock boundary self-tests (local synthetic only)")
    ap.add_argument("--root", required=True)
    ap.add_argument("--style-config", required=True, help="canonical style_config.json emitted by selftest.py")
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.clean and root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    started = time.time()
    prior_style = Path(args.style_config).resolve()
    results, assertions = run_boundaries(root, prior_style, render=args.render, fallback=True)
    rows = [{"assertion": a, "passed": bool(ok), "detail": detail} for a, ok, detail in assertions]
    passed = sum(row["passed"] for row in rows)
    report = {
        "schema_version": "figurelock-boundary-selftest/1", "official": False,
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
