#!/usr/bin/env python3
"""Local synthetic self-tests for FigureLock. These are NOT official hidden cases or grades."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from figurelock.common import load_json, save_json
from figurelock.pipeline import run_pipeline
from figurelock.svg_ops import DRAWABLE, lname, parse_svg_file
from figurelock.text_terms import snapshot


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


STYLE_0101 = {
    "name": "jou-01-synthetic-journal",
    "notice": "LOCAL SYNTHETIC style for self-testing only",
    "palette": {"primary": "#1B4965", "secondary": "#2A9D8F", "accent": "#E76F51", "neutral": "#52606D", "text": "#1F2933", "grid": "#D9E2EC", "background": "#F8FAFC"},
    "semantic_roles": {"treated": "accent"},
    "font": {"family": "Arial", "sizes": {"title": 20, "label": 12, "tick": 10}},
    "stroke": {"width": 1.8, "grid_width": 1.0},
    "canvas": {"width": 800, "height": 560, "background": "#F8FAFC"},
}

SVG_0101_A = '''<svg xmlns="http://www.w3.org/2000/svg" width="760" height="520" viewBox="0 0 760 520">
  <rect x="0" y="0" width="100%" height="100%" fill="#EEEEEE"/>
  <text id="title" x="380" y="40" text-anchor="middle" font-family="Times New Roman" font-size="26" fill="#000000">Cell viability at 24 h</text>
  <line class="grid" x1="90" y1="430" x2="700" y2="430" stroke="#999999" stroke-width="2.6"/>
  <line class="axis" x1="90" y1="100" x2="90" y2="430" stroke="#111111" stroke-width="2.4"/>
  <rect data-role="control" x="180" y="280" width="80" height="150" fill="#AA0000" stroke="#333333" stroke-width="2.6"/>
  <rect data-role="treated" x="340" y="190" width="80" height="240" fill="#AA0000" stroke="#333333" stroke-width="2.6"/>
  <text x="220" y="465" font-family="Times New Roman" font-size="16" fill="#000000">Control</text>
  <text x="380" y="465" font-family="Times New Roman" font-size="16" fill="#000000">Compound X</text>
</svg>'''

SVG_0101_B = '''<svg xmlns="http://www.w3.org/2000/svg" width="820" height="480" viewBox="0 0 820 480">
  <rect x="0" y="0" width="100%" height="100%" fill="#F5F5F5"/>
  <text id="title" x="410" y="42" text-anchor="middle" font-family="Courier New" font-size="24" fill="#000000">Time course with 25 uM compound</text>
  <line class="grid" x1="80" y1="390" x2="760" y2="390" stroke="#777777" stroke-width="2.2"/>
  <polyline id="data-curve" points="100,340 260,250 420,190 580,135 700,120" fill="none" stroke="#0000FF" stroke-width="3.1"/>
  <circle data-role="treated" cx="260" cy="250" r="7" fill="#0000FF"/>
  <text x="400" y="435" font-family="Courier New" font-size="15" fill="#000000">25 uM, n = 3</text>
</svg>'''

STYLE_0102 = {
    "palette": {"colors": {"chart_blue": "#0072B2", "vermillion": "#D55E00", "bluish_green": "#009E73", "neutral": "#8A94A0", "text": "#222222", "bg": "#FFFFFF"}},
    "fonts": {"family": "DejaVu Sans", "sizes": {"title": 18, "label": 11, "tick": 10}},
    "strokes": {"axis": 1.4, "data": 2.2, "grid": 0.8},
    "dash_patterns": {"reference": "5 3"},
    "semantic_roles": {"control": "chart_blue", "treated": "vermillion", "annotation": "bluish_green"},
}

def svg_0102(name, color, font, width):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="460" viewBox="0 0 {width} 460">
  <rect x="0" y="0" width="100%" height="100%" fill="#FAFAFA"/>
  <text id="title" x="24" y="34" font-family="{font}" font-size="23" fill="#111111">{name}</text>
  <line class="axis" x1="70" y1="80" x2="70" y2="390" stroke="#333333" stroke-width="3"/>
  <line class="grid" x1="70" y1="390" x2="{width-40}" y2="390" stroke="#999999" stroke-width="2"/>
  <line class="reference-line" x1="80" y1="160" x2="{width-60}" y2="160" stroke="#666666" stroke-dasharray="9,2"/>
  <rect data-role="control" x="140" y="230" width="70" height="130" fill="{color}" stroke="#444444"/>
  <path id="data-response" d="M 300 300 C 350 260, 400 210, 500 120" fill="none" stroke="{color}" stroke-width="3.4"/>
  <text x="160" y="420" font-family="{font}" fill="#111111">control</text>
</svg>'''


def case_0101(root, render, fallback):
    base = root / "case-0101"
    inp, out, work = base / "input", base / "output", base / "work"
    dump(inp / "inputs/series/style.json", STYLE_0101)
    write(inp / "inputs/series/series_a.svg", SVG_0101_A)
    write(inp / "inputs/series/series_b.svg", SVG_0101_B)
    case = {"case_id": "LOCAL-SYNTHETIC-0101", "notice": "Not an official case", "input_files": ["inputs/series/series_a.svg", "inputs/series/series_b.svg", "inputs/series/style.json"],
            "output_contract": {"case_id": {"type": "string", "required": True}, "status": {"type": "string", "required": True, "enum": ["complete", "partial"]},
                                "unified_figures": {"type": "array", "required": True}, "style_config": {"type": "string", "required": True},
                                "asset_mapping": {"type": "string", "required": True}, "report": {"type": "string", "required": True},
                                "required_outputs": ["figures/series_a.svg", "figures/series_a.png", "figures/series_b.svg", "figures/series_b.png", "style_config.json", "asset_mapping.json", "report.md"]}}
    dump(inp / "case.json", case)
    s = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    result = load_json(out / "result.json")
    sa, sb = snapshot(parse_svg_file(out / "figures/series_a.svg")), snapshot(parse_svg_file(out / "figures/series_b.svg"))
    allowed = {"#1B4965", "#2A9D8F", "#E76F51", "#52606D", "#1F2933", "#D9E2EC", "#F8FAFC"}
    def drawable_counts(path):
        return Counter(lname(e.tag) for e in parse_svg_file(path).iter() if isinstance(e.tag, str) and lname(e.tag) in DRAWABLE)
    node_counts_preserved = drawable_counts(inp / "inputs/series/series_a.svg") == drawable_counts(out / "figures/series_a.svg") and drawable_counts(inp / "inputs/series/series_b.svg") == drawable_counts(out / "figures/series_b.svg")
    return s, [
        ("status complete", s["status"] == "complete", s["status"]),
        ("contract valid", result["output_contract"]["status"] == "valid", result["output_contract"]),
        ("two SVG + PNG delivered", s["figures"] == 2 and all((out / x).is_file() for x in ["figures/series_a.svg", "figures/series_a.png", "figures/series_b.svg", "figures/series_b.png"]), s["png"]),
        ("canvas unified", sa["width"] == "800" and sb["width"] == "800" and sa["height"] == "560" and sb["height"] == "560", [sa["width"], sb["width"]]),
        ("font unified", sa["font_families"] == ["Arial"] and sb["font_families"] == ["Arial"], [sa["font_families"], sb["font_families"]]),
        ("palette closed", set(sa["colors"]) <= allowed and set(sb["colors"]) <= allowed, [sa["colors"], sb["colors"]]),
        ("semantic accent applied", "#E76F51" in sa["colors"] and "#E76F51" in sb["colors"], [sa["colors"], sb["colors"]]),
        ("source text retained", all(x in sa["texts"] for x in ["Cell viability at 24 h", "Control", "Compound X"]) and all(x in sb["texts"] for x in ["Time course with 25 uM compound", "25 uM, n = 3"]), [sa["texts"], sb["texts"]]),
        ("drawable node counts preserved with existing background", node_counts_preserved, "drawable tag multiset unchanged"),
    ]


def case_0102(root, render, fallback):
    base = root / "case-0102"
    inp, out, work = base / "input", base / "output", base / "work"
    dump(inp / "series/style.json", STYLE_0102)
    for i, (name, color, font, width) in enumerate([("Panel A: untreated response", "#CC79A7", "Georgia", 640), ("Panel B: treated response", "#E69F00", "Verdana", 700), ("Panel C: rescue response", "#56B4E9", "Times New Roman", 680)], 1):
        write(inp / f"series/series_{chr(96+i)}.svg", svg_0102(name, color, font, width))
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-0102", "notice": "Not an official case"})
    s = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    snaps = [snapshot(parse_svg_file(out / f"figures/series_{chr(96+i)}.svg")) for i in range(1, 4)]
    allowed = {"#0072B2", "#D55E00", "#009E73", "#8A94A0", "#222222", "#FFFFFF"}
    return s, [
        ("three figures generated", s["status"] == "complete" and s["figures"] == 3, s["status"]),
        ("nested palette.colors parsed", set(snaps[0]["colors"]) <= allowed, snaps[0]["colors"]),
        ("font stack unified across three", all(x["font_families"] == ["DejaVu Sans"] for x in snaps), [x["font_families"] for x in snaps]),
        ("stroke role metrics applied", all("0.8" in x["stroke_widths"] and "1.4" in x["stroke_widths"] for x in snaps), [x["stroke_widths"] for x in snaps]),
        ("dash pattern applied", all("stroke-dasharray=\"5 3\"" in (out / f"figures/series_{chr(96+i)}.svg").read_text(encoding="utf-8") for i in range(1, 4)), "checked delivered SVG"),
        ("data paths unchanged", all(len(x["path_d"]) == 1 and x["path_d"][0].startswith("M 300 300") for x in snaps), [x["path_d"] for x in snaps]),
    ]


STYLE_0103 = {"name": "LOCAL SYNTHETIC asset style", "palette": {"primary": "#264653", "secondary": "#2A9D8F", "accent": "#E9C46A", "neutral": "#5C677D", "background": "#FFFFFF"}, "font_family": "Arial", "stroke_width": 2.0, "stroke_linecap": "round", "stroke_linejoin": "round"}
ASSETS = {
    "sample_tube.svg": '''<svg xmlns="http://www.w3.org/2000/svg" width="100" height="110" viewBox="0 0 100 110"><path d="M30 10 H70 V75 Q70 100 50 100 Q30 100 30 75 Z" fill="#334155" stroke="#0F172A" stroke-width="4"/><line x1="38" y1="36" x2="62" y2="36" stroke="#FFFFFF" stroke-width="3"/></svg>''',
    "incubator.svg": '''<svg xmlns="http://www.w3.org/2000/svg" width="120" height="100" viewBox="0 0 120 100"><rect x="8" y="10" width="104" height="80" rx="8" fill="#475569" stroke="#0F172A" stroke-width="4"/><rect x="22" y="26" width="55" height="42" rx="4" fill="#BAE6FD"/><circle cx="96" cy="34" r="6" fill="#FFFFFF"/></svg>''',
    "plate_reader.svg": '''<svg xmlns="http://www.w3.org/2000/svg" width="130" height="90" viewBox="0 0 130 90"><rect x="5" y="24" width="120" height="58" rx="9" fill="#475569" stroke="#0F172A" stroke-width="4"/><rect x="18" y="34" width="46" height="14" rx="3" fill="#E2E8F0"/><circle cx="102" cy="43" r="8" fill="#F59E0B"/><path d="M35 24 L58 4 H90 L112 24" fill="#64748B" stroke="#0F172A" stroke-width="4"/></svg>''',
}
SVG_0103_A = '''<svg xmlns="http://www.w3.org/2000/svg" width="680" height="360" viewBox="0 0 680 360">
<style>.old-label { font-family: "Times New Roman"; fill: #222222; } .connector { stroke: #777777; stroke-width: 3; }</style>
<rect x="0" y="0" width="100%" height="100%" fill="#F2F2F2"/>
<text id="title" class="old-label" x="24" y="34" font-size="24">LOCAL SYNTHETIC workflow A</text>
<line class="connector" x1="190" y1="180" x2="290" y2="180" stroke="#777777" stroke-width="3"/>
<g id="slot-sample-tube"><rect class="slot" x="70" y="120" width="120" height="110" rx="8" fill="#E5E7EB" transform="rotate(8 130 175)"/><text x="70" y="255" font-family="Times New Roman">Sample tube</text></g>
<g id="stage-incubator"><rect class="slot" x="300" y="125" width="130" height="105" rx="10" fill="#E5E7EB"/><text x="315" y="255" font-family="Times New Roman">Incubator</text></g>
</svg>'''
SVG_0103_B = '''<svg xmlns="http://www.w3.org/2000/svg" width="680" height="360" viewBox="0 0 680 360">
<rect x="0" y="0" width="100%" height="100%" fill="#EFEFEF"/>
<text id="title" x="24" y="34" font-family="Courier New" font-size="23" fill="#111111">LOCAL SYNTHETIC workflow B</text>
<g id="slot-plate-reader"><rect class="slot" x="100" y="130" width="140" height="100" rx="6" fill="#DDDDDD"/><text x="100" y="260" font-family="Courier New">Plate reader</text></g>
<line x1="260" y1="180" x2="480" y2="180" stroke="#666666" stroke-width="2"/>
</svg>'''

STYLE_0104 = {"palette": {"ink": "#243746", "accent": "#E76F51", "background": "#FFFFFF"}, "font_family": "Arial", "strokes": {"default": 1.6}}
SVG_0104 = '''<svg xmlns="http://www.w3.org/2000/svg" width="720" height="400" viewBox="0 0 720 400">
<text id="t" x="24" y="38" font-family="Times New Roman" font-size="24" fill="#111111">Assay terminology BEFORE</text>
<text x="40" y="110" font-family="Times New Roman" font-size="18" fill="#000000">test tube</text>
<text x="40" y="150" font-family="Times New Roman" font-size="18" fill="#000000"><tspan>color</tspan><tspan> of analyte concentration at 37 C</tspan></text>
<text x="40" y="190" font-family="Times New Roman" font-size="18" fill="#000000">4. test tube wash for 5 min</text>
<text x="40" y="230" font-family="Times New Roman" font-size="18" fill="#000000">microtube and colorimetric are not standalone terms</text>
</svg>'''


def case_0103(root, render, fallback):
    base = root / "case-0103"
    inp, out, work = base / "input", base / "output", base / "work"
    dump(inp / "series/style.json", STYLE_0103)
    for n, text in ASSETS.items():
        write(inp / "series" / n, text)
    write(inp / "series/series_a.svg", SVG_0103_A)
    write(inp / "series/series_b.svg", SVG_0103_B)
    dump(inp / "series/assets_map.json", {"schema_version": "1", "mappings": {"sample_tube": "sample_tube.svg", "incubator": "incubator.svg", "plate_reader": "plate_reader.svg"}, "placements": {"series_a.svg": {"sample_tube": "translate(76 123) scale(0.95)"}}})
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-0103", "notice": "Not an official case"})
    s = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    amap = load_json(out / "asset_mapping.json")
    sa = (out / "figures/series_a.svg").read_text(encoding="utf-8")
    sb = (out / "figures/series_b.svg").read_text(encoding="utf-8")
    return s, [
        ("three supplied assets parsed", amap["declared_assets"] == 3 and len(amap["assets"]) == 3, amap["assets"]),
        ("three real substitutions", s["status"] == "complete" and s["asset_substitutions"] == 3 and amap["used_total"] == 3, s["asset_substitutions"]),
        ("each SVG asset used once", all(len(a["occurrences"]) == 1 for a in amap["assets"]), [(a["asset_key"], len(a["occurrences"])) for a in amap["assets"]]),
        ("sample tube placed in A", 'data-asset-key="sample_tube"' in sa and 'assets/sample_tube.svg' in sa, "series_a"),
        ("rotated slot envelope retained", 'data-asset-key="sample_tube"' in sa and 'transform="rotate(8 130 175)"' in sa, "rotate"),
        ("explicit placement applied", 'transform="translate(76 123) scale(0.95)"' in sa, "placement"),
        ("incubator and plate reader placed", 'data-asset-key="incubator"' in sa and 'data-asset-key="plate_reader"' in sb, "A/B"),
        ("visible labels retained next to slots", all(x in sa for x in ["Sample tube", "Incubator"]) and "Plate reader" in sb, "labels"),
        ("reusable assets copied", all((out / "assets" / x).is_file() for x in ASSETS) and all(amap["mappings"].get(k, "").startswith("assets/") for k in ("sample_tube", "incubator", "plate_reader")), amap["mappings"]),
    ]


def case_0104(root, render, fallback):
    base = root / "case-0104"
    inp, out, work = base / "input", base / "output", base / "work"
    dump(inp / "series/style.json", STYLE_0104)
    write(inp / "series/series_a.svg", SVG_0104)
    write(inp / "series/terms.csv", "source,preferred\ntest tube,sample tube\ncolor,colour\nanalyte concentration,analyte level\n")
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-0104", "notice": "Not an official case"})
    s = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    terms = load_json(out / "terminology.json")
    after = snapshot(parse_svg_file(out / "figures/series_a.svg"))
    delivered_root = parse_svg_file(out / "figures/series_a.svg")
    no_bg_rect_added = not any(isinstance(e.tag, str) and lname(e.tag) == "rect" for e in delivered_root.iter()) and delivered_root.get("data-figurelock-background") == "#FFFFFF"
    joined = "\n".join(after["texts"])
    return s, [
        ("directional term rules parsed", len(terms["directional_rules"]) == 3, terms["directional_rules"]),
        ("one exact whole-label change recorded", s["status"] == "complete" and s["term_changes"] == 1 and terms["changed_label_count"] == 1 and terms["actual_changes"][0]["after"] == "sample tube", terms["actual_changes"]),
        ("exact label normalized", after["texts"].count("sample tube") == 1 and "sample tube" in after["texts"] and "test tube" not in after["texts"], after["texts"]),
        ("sentence and tspan label untouched", "color of analyte concentration at 37 C" in joined and "colour" not in joined, joined),
        ("long phrase inside sentence untouched", "analyte level" not in joined and "analyte concentration" in joined, joined),
        ("numbers and units untouched", "37 C" in joined and "4. test tube wash for 5 min" in joined, joined),
        ("word boundaries protect substrings", "microtube and colorimetric are not standalone terms" in joined, joined),
        ("evidence artifacts consistent", (out / "verification.json").is_file() and (out / "changes.json").is_file() and (out / "previews/preview_status.json").is_file() and load_json(out / "verification.json")["issues"] == [], "verification/changes/preview_status"),
        ("missing background rect does not create a node", no_bg_rect_added, delivered_root.get("style")),
    ]




STYLE_0105 = {
    "name": "LOCAL SYNTHETIC advanced style",
    "palette": {"ink": "#1D3557", "accent": "#E63946", "reference": "#457B9D", "annotation": "#6A4C93", "background": "#FFFFFF"},
    "font_map": {"Source Serif 4": "Arial", "Source Sans 3": "Arial"},
    "stroke": {"default": 1.5},
    "canvas": {"width": 640, "height": 380, "background": "#FFFFFF"},
    "asset_map": {"tube_asset": {"file": "tube_asset.svg", "aliases": ["tube asset"]}},
}
ASSET_0105 = '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="90" viewBox="0 0 100 90"><rect x="8" y="5" width="84" height="80" rx="12" fill="#C9ADA7" stroke="#222222" stroke-width="2"/></svg>'
SVG_0105 = '''<svg xmlns="http://www.w3.org/2000/svg" width="600" height="340" viewBox="0 0 600 340">
<rect x="0" y="0" width="100%" height="100%" fill="#F7F7F7"/>
<text id="title" x="24" y="38" font-family="Source Serif 4" font-size="24" fill="#111111">Assay setup</text>
<rect id="specimen-tube" x="90" y="110" width="120" height="108" rx="8" fill="#BBBBBB"/>
<text x="250" y="180" font-family="Source Sans 3" font-size="18" fill="#111111">test tube</text>
<line class="reference-line" x1="40" y1="280" x2="560" y2="280" stroke="#666666" stroke-width="2"/>
</svg>'''


def case_0105(root, render, fallback):
    base = root / "case-0105"
    inp, out, work = base / "input", base / "output", base / "work"
    dump(inp / "series/style.json", STYLE_0105)
    write(inp / "series/tube_asset.svg", ASSET_0105)
    write(inp / "series/advanced.svg", SVG_0105)
    write(inp / "series/terms.csv", "term,canonical,alias,asset_key\ntest tube,sample tube,test tube|specimen tube,tube_asset\n")
    fields = {
        "case_id": {"type": "string"}, "status": {"type": "string", "enum": ["ok", "partial"]},
        "figures": {"type": "array"}, "style_config": {"type": "object"},
        "asset_mapping": {"type": "object"}, "verification": {"type": "object"},
        "changes": {"type": "object"}, "preview_status": {"type": "object"},
        "content_preservation": {"type": "array"}, "assets": {"type": "array"},
        "manifest": {"type": "string"}, "output_files": {"type": "array"},
    }
    contract = {"required_outputs": ["figures/advanced.svg", "figures/advanced.png", "style_config.json", "asset_mapping.json",
                                         "verification.json", "changes.json", "previews/preview_status.json", "manifest.json"],
                "schema": {"type": "object", "required": list(fields), "properties": fields}}
    dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-0105", "notice": "Not an official case", "output_contract": contract})
    s = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    result = load_json(out / "result.json")
    canonical = load_json(out / "style_config.json")
    verification = load_json(out / "verification.json")
    changes = load_json(out / "changes.json")
    previews = load_json(out / "previews/preview_status.json")
    terms = load_json(out / "terminology.json")
    amap = load_json(out / "asset_mapping.json")
    manifest = load_json(out / "manifest.json")
    after = snapshot(parse_svg_file(out / "figures/advanced.svg"))
    required_evidence = {"changes.json", "verification.json", "previews/preview_status.json", "qa_report.json"}
    return s, [
        ("JSON Schema wrapper and enum synonym resolved", s["status"] == "ok" and result["status"] == "ok" and result["output_contract"]["valid"] and not result["output_contract"]["missing"], result["output_contract"]),
        ("typed object fields carry real evidence", all(isinstance(result.get(k), dict) for k in ("style_config", "asset_mapping", "verification", "changes", "preview_status")) and isinstance(result.get("content_preservation"), list) and result["assets"] == amap["assets"], {k: type(result.get(k)).__name__ for k in fields}),
        ("verification clears after contract binding", verification["status"] == "ok" and verification["issues"] == [] and verification["contract_satisfied"] is True and verification["preview_png_all_rendered"] is True, verification),
        ("font_map unified legacy families", after["font_families"] == ["Arial"] and canonical["font_map"].get("source serif 4") == "Arial" and canonical["font_map"].get("source sans 3") == "Arial", {"fonts": after["font_families"], "map": canonical["font_map"]}),
        ("reference and annotation palette tokens exported", canonical["palette"].get("reference") == "#457B9D" and canonical["palette"].get("annotation") == "#6A4C93", canonical["palette"]),
        ("style-embedded asset map and term aliases used", s["asset_substitutions"] == 1 and amap["used_total"] == 1 and amap["assets"][0]["asset_key"] == "tube_asset" and "tube_asset.svg" in (out / "figures/advanced.svg").read_text(encoding="utf-8"), amap["assets"]),
        ("rich terminology table enriches aliases without rewriting labels", len(terms["directional_rules"]) >= 2 and "test tube" in terms["asset_aliases"]["tube_asset"] and "test tube" in after["texts"] and s["term_changes"] == 0, {"aliases": terms["asset_aliases"], "texts": after["texts"]}),
        ("change and preview ledgers record actual events", changes["figures"][0]["substitutions"][0]["asset"] == "tube_asset" and previews["all_rendered"] is True and previews["previews"][0]["converter"] not in (None, "stdlib-basic-rasterizer") and previews["previews"][0]["approximate"] is False, {"changes": changes["figures"][0]["substitutions"], "preview": previews["previews"][0]}),
        ("manifest covers final evidence and result", required_evidence <= set(manifest["files"]) and "result.json" in manifest["files"], sorted(manifest["files"])),
    ]


PLACEMENT_ASSET = '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80" viewBox="0 0 100 80"><rect x="0" y="0" width="100" height="80" fill="#C7D2FE"/></svg>'
SVG_PLACEMENT = '''<svg xmlns="http://www.w3.org/2000/svg" width="520" height="320" viewBox="0 0 520 320">
<rect x="0" y="0" width="100%" height="100%" fill="#FFFFFF"/>
<rect id="marker-banner" x="30" y="20" width="200" height="120" rx="5" fill="#CBD5E1"/>
<circle id="marker-dot" cx="250" cy="180" r="28" fill="#CBD5E1"/>
<text x="30" y="295" font-family="Arial" font-size="16" fill="#111111">Placement probe</text>
</svg>'''


def case_0106(root, render, fallback):
    summaries = []
    details = {}
    for label, placement in [("natural", {"mode": "natural-size", "preserve_aspect": True}),
                             ("stretch", {"mode": "fit-bbox", "preserve_aspect": False})]:
        base = root / ("case-0106-" + label)
        inp, out, work = base / "input", base / "output", base / "work"
        style = {"palette": {"ink": "#1D3557", "secondary": "#457B9D", "light": "#A8DADC", "background": "#FFFFFF"},
                 "font_family": "Arial", "canvas": {"width": 520, "height": 320, "background": "#FFFFFF"}, "placement": placement}
        dump(inp / "series/style.json", style)
        write(inp / "series/marker.svg", PLACEMENT_ASSET)
        write(inp / "series/placed.svg", SVG_PLACEMENT)
        dump(inp / "series/assets_map.json", {"mappings": {"marker": "marker.svg"}})
        dump(inp / "case.json", {"case_id": "LOCAL-SYNTHETIC-0106-" + label.upper(), "notice": "Not an official case"})
        s = run_pipeline(inp, out, work, render=False, allow_fallback=fallback)
        summaries.append(s)
        details[label] = (s, load_json(out / "asset_mapping.json"), (out / "figures/placed.svg").read_text(encoding="utf-8"))
    natural_s, natural_map, natural_svg = details["natural"]
    stretch_s, stretch_map, stretch_svg = details["stretch"]
    nat_tr = [o["placement_transform"] for o in natural_map["assets"][0]["occurrences"]]
    str_tr = [o["placement_transform"] for o in stretch_map["assets"][0]["occurrences"]]
    return summaries[-1], [
        ("natural-size keeps scale and translates slot origin", natural_s["status"] == "complete" and natural_map["used_total"] == 2 and "translate(30 20)" in nat_tr and "scale" not in nat_tr[0] and "scale" not in nat_tr[1], nat_tr),
        ("circle slot anchors asset viewBox centre", "translate(200 140)" in nat_tr, nat_tr),
        ("preserve_aspect false stretches rectangle", stretch_s["status"] == "complete" and "translate(30 20) scale(2 1.5)" in str_tr and "data-asset-source=\"assets/marker.svg\"" in stretch_svg, str_tr),
        ("all occurrences retained in wrapper output", stretch_map["used_total"] == 2 and stretch_svg.count("data-asset-key=\"marker\"") == 2, natural_svg.count("data-asset-key=\"marker\"")),
    ]


STYLE_0107 = {
    "name": "LOCAL SYNTHETIC inline formats",
    "palette": [{"name": "ink", "value": "#1D3557"}, {"name": "accent", "value": "#E4572E"}, {"name": "background", "value": "#FFFFFF"}],
    "font_family": ["Arial", "sans-serif"],
    "stroke": {"default": 1.5},
    "canvas": {"width": 520, "height": 320, "background": "#FFFFFF"},
}
SVG_0107 = '''<svg xmlns="http://www.w3.org/2000/svg" width="500" height="300" viewBox="0 0 500 300">
<rect x="0" y="0" width="100%" height="100%" fill="#F7F7F7"/>
<path id="dose-slot" d="M 50 40 H 150 V 120 H 50 Z" fill="#CBD5E1"/>
<text x="170" y="85" font-family="Times New Roman" font-size="18" fill="#111111">test tube</text>
<text x="40" y="260" font-family="Courier New" font-size="15" fill="#111111">test tube dose at 4 h</text>
</svg>'''


def case_0107(root, render, fallback):
    base = root / "case-0107"
    inp, out, work = base / "input", base / "output", base / "work"
    write(inp / "series/dose_icon.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80" viewBox="0 0 100 80"><rect x="0" y="0" width="100" height="80" fill="#C7D2FE"/></svg>')
    write(inp / "series/inline.svg", SVG_0107)
    case = {
        "case_id": "LOCAL-SYNTHETIC-0107", "notice": "Not an official case", "style": STYLE_0107,
        "terms": {"rules": [{"from": "test tube", "to": "sample tube"}]},
        "materials": [{"asset_key": "dose_icon", "file": "dose_icon.svg", "aliases": ["dose slot"]}],
        "output_contract": {"case_id": {"type": "string", "required": True}, "status": {"type": "string", "enum": ["complete", "partial"]},
                             "required_outputs": ["figures/inline.svg", "figures/inline.png", "style_config.json", "asset_mapping.json"]},
    }
    dump(inp / "case.json", case)
    s = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    canonical = load_json(out / "style_config.json")
    amap = load_json(out / "asset_mapping.json")
    after = snapshot(parse_svg_file(out / "figures/inline.svg"))
    terms = load_json(out / "terminology.json")
    occ = amap["assets"][0]["occurrences"][0] if amap.get("assets") and amap["assets"][0].get("occurrences") else {}
    return s, [
        ("palette object list parsed", canonical["palette"]["tokens"].get("ink") == "#1D3557" and canonical["palette"].get("background") == "#FFFFFF", canonical["palette"]),
        ("font stack list parsed", after["font_families"] == ["Arial, sans-serif"], after["font_families"]),
        ("inline materials list used", s["status"] == "complete" and s["asset_substitutions"] == 1 and amap["assets"][0]["asset_key"] == "dose_icon" and amap["assets"][0]["source_file"] == "assets/dose_icon.svg", amap["assets"]),
        ("path slot bounds fitted proportionally", occ.get("placement_transform") == "translate(50 40) scale(1)" and occ.get("placeholder", {}).get("tag") == "path", occ),
        ("inline JSON terms rewrite whole labels only", s["term_changes"] == 1 and "sample tube" in after["texts"] and "test tube dose at 4 h" in after["texts"] and len(terms["directional_rules"]) == 1, after["texts"]),
        ("inline-format palette stays closed", set(after["colors"]) <= {"#1D3557", "#E4572E", "#FFFFFF"}, after["colors"]),
    ]


STYLE_0108 = {
    "name": "LOCAL SYNTHETIC compatibility",

    "palette": {
        "colors": {"ink": "#111111", "accent": "#D1495B", "muted": "#334155", "background": "#FFFFFF"},
        "series": {"values": ["#0072B2", "#E69F00"]},
    },
    "typography": {"font_family": "Arial", "weights": {"title": 700, "subtitle": 600, "label": 400}, "sizes": {"title": 26, "subtitle": 18, "label": 14}},
    "canvas": "800x560",
    "strokes": {"default": 1.5},
    "rules": [
        {"selector": "rect.badge", "fill": "accent", "stroke": "muted", "stroke-width": 2},
        {"selector": "text[data-style-role=title]", "attributes": {"font-size": 30, "font-weight": 800}},
        {"selector": "g.frame > path", "styles": {"fill": "none", "stroke": "muted", "strokeWidth": 2.5}},
    ],
}
SVG_0108 = '''<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420" viewBox="0 0 640 420">
<style>.red { fill: #111111; } #abc { stroke: #0072B2; }</style>
<rect x="0" y="0" width="100%" height="100%" fill="#F7F7F7"/>
<g class="frame"><path d="M 60 80 L 300 80" fill="none" stroke="#111111" stroke-width="1"/></g>
<rect class="badge" x="60" y="120" width="120" height="60" fill="#111111" stroke="#111111" stroke-width="1"/>
<rect id="icon-a" x="220" y="120" width="100" height="80" fill="#CBD5E1"/>
<text x="60" y="48" dataStyleRole="title" font-family="Georgia" font-size="22" fill="#111111">Compat title</text>
<text x="60" y="230" dataStyleRole="subtitle" font-family="Georgia" font-size="16" fill="#111111">Subtitle text</text>
<text x="60" y="260" data-style-role="label" font-family="Georgia" font-size="12" fill="#111111">Label text</text>
</svg>'''


def case_0108(root, render, fallback):
    from figurelock.render import png_info
    from figurelock.svg_ops import get_prop
    base = root / "case-0108"
    inp, out, work = base / "input", base / "output", base / "work"
    write(inp / "materials/dose_icon.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80" viewBox="0 0 100 80"><rect x="0" y="0" width="100" height="80" fill="#0072B2"/></svg>')
    write(inp / "series/compat.svg", SVG_0108)
    dump(inp / "output_contract.json", {
        "case_id": {"expectedType": "string", "required": True},
        "status": {"expectedType": "string", "allowedValues": ["COMPLETE", "PARTIAL"]},
        "figures": {"expectedType": "array", "required": True},
        "sources": {"expectedType": "array", "required": True},
        "reproducibility": {"expectedType": "object", "required": True},
        "previews": {"expectedType": "array", "required": True},
        "asset_to_stage_mapping": {"expectedType": "object", "required": True},
        "reference_sheet": {"expectedType": "string", "expectedValue": "style_config.json", "required": True},
        "required_outputs": ["figures/compat.svg", "figures/compat.png", "style_config.json", "asset_mapping.json"],
    })
    dump(inp / "case.json", {
        "case_id": "LOCAL-SYNTHETIC-0108", "notice": "Not an official case", "style": STYLE_0108,
        "materials": [{"figure_id": "compat.svg", "node_id": "icon-a", "object_type": "dose_icon", "label": "dose slot", "asset_file": "materials/dose_icon.svg", "icon_id": "dose_icon"}],
    })
    s = run_pipeline(inp, out, work, render=render, allow_fallback=fallback)
    canonical = load_json(out / "style_config.json")
    after = snapshot(parse_svg_file(out / "figures/compat.svg"))
    result = load_json(out / "result.json")
    amap = load_json(out / "asset_mapping.json")
    delivered = parse_svg_file(out / "figures/compat.svg")
    texts = {"".join(e.itertext()).strip(): e for e in delivered.iter() if isinstance(e.tag, str) and lname(e.tag) == "text"}
    title, subtitle, label = texts.get("Compat title"), texts.get("Subtitle text"), texts.get("Label text")
    badge = next((e for e in delivered.iter() if isinstance(e.tag, str) and lname(e.tag) == "rect" and "badge" in (e.get("class") or "").split()), None)
    frame_path = next((e for e in delivered.iter() if isinstance(e.tag, str) and lname(e.tag) == "path" and (e.get("d") or "").startswith("M 60 80")), None)
    tokens = canonical.get("palette", {}).get("tokens", {})
    good_png = png_info(out / "figures/compat.png") if render else {}
    corrupt_info = {}
    if render and (out / "figures/compat.png").is_file():
        raw = bytearray((out / "figures/compat.png").read_bytes())
        idx = raw.find(b"IDAT")
        if idx >= 0:
            raw[idx + 4] ^= 0xFF
            corrupt_path = work / "corrupt.png"
            corrupt_path.parent.mkdir(parents=True, exist_ok=True)
            corrupt_path.write_bytes(bytes(raw))
            corrupt_info = png_info(corrupt_path)
    checks = [
        ("nested palette mapping and series wrapper parsed", tokens.get("ink") == "#111111" and tokens.get("accent") == "#D1495B" and tokens.get("muted") == "#334155" and canonical["palette"].get("series") == ["#0072B2", "#E69F00"] and canonical["palette"].get("background") == "#FFFFFF", canonical["palette"]),
        ("canvas string 800x560 parsed and applied", canonical.get("canvas", {}).get("width") == 800 and canonical.get("canvas", {}).get("height") == 560 and after.get("width") == "800" and after.get("height") == "560", {"canvas": canonical.get("canvas"), "after": [after.get("width"), after.get("height")]}),
        ("role font weights exported and applied", canonical["typography"].get("weights") == {"title": 700, "subtitle": 600, "label": 400} and get_prop(subtitle, "font-weight") == "600" and get_prop(label, "font-weight") == "400", {"weights": canonical["typography"].get("weights"), "subtitle": get_prop(subtitle, "font-weight"), "label": get_prop(label, "font-weight")}),
        ("explicit rules applied with final precedence", get_prop(badge, "fill") == "#D1495B" and get_prop(badge, "stroke-width") == "2" and get_prop(title, "font-size") == "30" and get_prop(title, "font-weight") == "800" and get_prop(frame_path, "fill") == "none" and get_prop(frame_path, "stroke") == "#334155" and get_prop(frame_path, "stroke-width") == "2.5", {"badge": [get_prop(badge, "fill"), get_prop(badge, "stroke-width")], "title": [get_prop(title, "font-size"), get_prop(title, "font-weight")], "path": [get_prop(frame_path, "fill"), get_prop(frame_path, "stroke"), get_prop(frame_path, "stroke-width")]}),
        ("CSS selector names are not counted as colours", "#AABBCC" not in after.get("colors", []) and "#AABBCC" not in [str(v).upper() for v in tokens.values()] and set(after.get("colors", [])) <= {"#111111", "#D1495B", "#334155", "#0072B2", "#E69F00", "#FFFFFF"}, {"colors": after.get("colors"), "tokens": tokens}),
        ("flat material row resolves key and aliases", s.get("asset_substitutions") == 1 and amap.get("assets") and amap["assets"][0].get("asset_key") == "dose_icon" and amap["assets"][0].get("source_file") == "assets/dose_icon.svg" and amap["assets"][0].get("occurrences") and amap["assets"][0]["occurrences"][0].get("placeholder", {}).get("id") == "icon-a", amap.get("assets")),
        ("external contract aliases resolved honestly", result.get("status") == "COMPLETE" and result.get("output_contract", {}).get("valid") is True and isinstance(result.get("sources"), list) and result["sources"] and result.get("reproducibility", {}).get("manifest") == "manifest.json" and isinstance(result.get("previews"), list) and result["previews"] and result.get("asset_to_stage_mapping", {}).get("dose_icon") == ["dose_icon"] and result.get("reference_sheet") == "style_config.json", {"status": result.get("status"), "contract": result.get("output_contract"), "sources": result.get("sources"), "reproducibility": result.get("reproducibility"), "previews": result.get("previews"), "stages": result.get("asset_to_stage_mapping")}),
    ]
    if render:
        checks.append(("PNG chunk CRC validates and detects corruption", good_png.get("png_valid") is True and good_png.get("png_crc_ok") is True and all(c in good_png.get("chunks", []) for c in ("IHDR", "IDAT", "IEND")) and corrupt_info.get("png_valid") is False and corrupt_info.get("png_crc_ok") is False, {"good": good_png, "corrupt": corrupt_info}))
    return s, checks

def main():
    ap = argparse.ArgumentParser(description="FigureLock synthetic self-test")
    ap.add_argument("--root", default=None, help="persist run artifacts here; default temporary")
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--no-fallback", action="store_true")
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    if args.root:
        root = Path(args.root).resolve()
        if args.clean and root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True, exist_ok=True)
        temp = None
    else:
        temp = tempfile.TemporaryDirectory(prefix="figurelock-selftest-")
        root = Path(temp.name)
    started = time.time()
    cases = {}
    total = passed = 0
    for name, fn in [("LOCAL-SYNTHETIC-0101", case_0101), ("LOCAL-SYNTHETIC-0102", case_0102), ("LOCAL-SYNTHETIC-0103", case_0103), ("LOCAL-SYNTHETIC-0104", case_0104), ("LOCAL-SYNTHETIC-0105", case_0105), ("LOCAL-SYNTHETIC-0106", case_0106), ("LOCAL-SYNTHETIC-0107", case_0107), ("LOCAL-SYNTHETIC-0108", case_0108)]:
        try:
            summary, assertions = fn(root, not args.no_render, not args.no_fallback)
            rows = [{"assertion": a, "passed": bool(ok), "detail": detail} for a, ok, detail in assertions]
            total += len(rows)
            passed += sum(r["passed"] for r in rows)
            cases[name] = {"pipeline_status": summary["status"], "pipeline_qa": f"{summary['qa_passed']}/{summary['qa_total']}", "assertions": rows}
        except Exception as exc:
            total += 1
            cases[name] = {"pipeline_status": "selftest_exception", "assertions": [{"assertion": "test ran", "passed": False, "detail": repr(exc)}]}
    report = {
        "schema_version": "figurelock-selftest/1", "official": False,
        "notice": "LOCAL SYNTHETIC ONLY. Not official hidden cases, not official platform scores.",
        "python": sys.version.split()[0], "elapsed_s": round(time.time() - started, 3),
        "assertions_passed": passed, "assertions_total": total, "ok": passed == total, "cases": cases,
    }
    if args.report:
        save_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if temp:
        temp.cleanup()
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
