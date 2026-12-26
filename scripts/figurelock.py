#!/usr/bin/env python3
"""FigureLock command line: harmonise a scientific figure series and audit deliverables."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from figurelock import __version__
from figurelock.common import load_json, sha256_file
from figurelock.pipeline import run_pipeline


SUCCESS_STATUSES = {"complete", "completed", "success", "succeeded", "ok", "passed", "pass", "done", "valid", "delivered"}


def cmd_run(args):
    summary = run_pipeline(args.input, args.out, args.work, args.case, args.style_config, args.assets_map, args.terms,
                           render=not args.no_render, allow_fallback=not args.no_fallback, normalize_labels=args.normalize_labels)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"FigureLock {__version__}: {summary['status']} | figures={summary['figures']} | QA={summary['qa_passed']}/{summary['qa_total']} | assets={summary['asset_substitutions']} | term changes={summary['term_changes']}")
        for w in summary["warnings"]:
            print("WARN:", w)
        for e in summary["errors"]:
            print("ERROR:", e)
        print("Output:", summary["out"])
    return 0 if str(summary["status"]).lower() in SUCCESS_STATUSES else (3 if str(summary["status"]).lower() in {"partial", "incomplete", "degraded"} else 4)


def cmd_check(args):
    out = Path(args.output).resolve()
    report = {"ok": True, "errors": [], "checked": 0}
    try:
        result = load_json(out / "result.json")
    except Exception as exc:
        report["ok"] = False
        report["errors"].append("result.json unreadable: " + str(exc))
        result = {}
    if result.get("schema_version") != "figurelock-result/1":
        report["errors"].append("result.json has an unexpected schema_version")
    status_l = str(result.get("status", "")).lower()
    partial_statuses = {"partial", "incomplete", "degraded"}
    failed_statuses = {"failed", "failure", "error", "errored", "rejected"}
    if status_l not in SUCCESS_STATUSES | partial_statuses | failed_statuses:
        report["errors"].append("result.json status is invalid")
    for field in ("figures", "style_config", "asset_mapping", "output_contract"):
        if field not in result:
            report["errors"].append(f"result.json lacks {field}")
    evidence = {}
    for rel in ("verification.json", "changes.json", "previews/preview_status.json"):
        report["checked"] += 1
        try:
            evidence[rel] = load_json(out / rel)
        except Exception as exc:
            report["errors"].append(f"{rel} unreadable: {exc}")
    verification = evidence.get("verification.json", {})
    if verification.get("schema_version") != "figurelock-verification/1":
        report["errors"].append("verification.json has an unexpected schema_version")
    if verification.get("contract_satisfied") is False:
        report["errors"].append("verification reports an unsatisfied contract")
    if status_l in SUCCESS_STATUSES and verification.get("issues"):
        report["errors"].append("successful result has unresolved verification issues")
    changes = evidence.get("changes.json", {})
    if len(changes.get("figures", [])) != len(result.get("figures", [])):
        report["errors"].append("changes.json does not account for every delivered figure")
    preview_status = evidence.get("previews/preview_status.json", {})
    if status_l in SUCCESS_STATUSES and preview_status.get("render_requested") and not preview_status.get("all_rendered"):
        report["errors"].append("preview_status reports failed rendering on a successful run")
    for artifact in result.get("output_files", []):
        p = out / artifact
        report["checked"] += 1
        if not p.is_file():
            report["errors"].append("declared output is missing: " + artifact)
    try:
        manifest = load_json(out / "manifest.json")
        for required in ("result.json", "verification.json", "changes.json", "previews/preview_status.json"):
            if required not in manifest.get("files", {}):
                report["errors"].append("manifest omits required artifact: " + required)
        for rel, meta in manifest.get("files", {}).items():
            p = out / rel
            report["checked"] += 1
            if not p.is_file():
                report["errors"].append("manifest file missing: " + rel)
            elif sha256_file(p) != meta.get("sha256"):
                report["errors"].append("manifest hash mismatch: " + rel)
    except Exception as exc:
        report["errors"].append("manifest unreadable: " + str(exc))
    report["ok"] = not report["errors"]
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("FigureLock check:", "PASS" if report["ok"] else "FAIL", "| checked", report["checked"])
        for e in report["errors"]:
            print("ERROR:", e)
    return 0 if report["ok"] else 1


def main():
    ap = argparse.ArgumentParser(prog="figurelock", description="Lock scientific figure series to reusable assets and style rules")
    ap.add_argument("--version", action="version", version="figurelock " + __version__)
    sub = ap.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="harmonise figures and deliver SVG/PNG/config/result")
    run.add_argument("--input", default="/input", help="input directory or case.json")
    run.add_argument("--case", default=None, help="explicit case.json")
    run.add_argument("--out", default="/app/output", help="runtime output directory")
    run.add_argument("--work", default="/app/work", help="runtime working/evidence directory")
    run.add_argument("--style-config", default=None, help="explicit style or previous FigureLock style_config.json")
    run.add_argument("--assets-map", default=None, help="explicit assets map JSON")
    run.add_argument("--terms", default=None, help="explicit terminology CSV/TSV")
    run.add_argument("--normalize-labels", choices=["auto", "on", "off"], default="auto",
                      help="whole-label normalisation: auto=terms without assets, on=force, off=disable")
    run.add_argument("--no-render", action="store_true", help="skip PNG rendering")
    run.add_argument("--no-fallback", action="store_true", help="never use stdlib approximate preview fallback")
    run.add_argument("--json", action="store_true")
    run.set_defaults(func=cmd_run)
    check = sub.add_parser("check", help="verify result, artifacts and manifest hashes")
    check.add_argument("--output", default="/app/output")
    check.add_argument("--json", action="store_true")
    check.set_defaults(func=cmd_check)
    args = ap.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
