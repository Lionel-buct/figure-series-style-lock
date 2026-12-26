"""Output-contract parsing, semantic binding and reproducible result.json assembly."""

from __future__ import annotations

import copy
import re
import shutil
from pathlib import Path

from .common import load_json, norm_key, save_json

META_KEYS = {"schema", "schemaversion", "version", "notice", "requiredoutputs", "description", "title", "type"}


def _name_of(obj):
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        for k in ("name", "field", "key", "id", "path"):
            if isinstance(obj.get(k), str) and obj[k].strip():
                return obj[k].strip()
    return None


def parse_contract(case):
    oc = case.get("output_contract") if isinstance(case, dict) else None
    if oc is None and isinstance(case, dict):
        oc = case.get("outputContract") or case.get("outputs_contract")
    specs = []
    required_outputs = []

    def add(name, spec=None, default_required=True):
        if not name:
            return
        spec = spec if isinstance(spec, dict) else ({"type": str(spec)} if isinstance(spec, str) else {})
        if not any(x["name"] == name for x in specs):
            req = spec.get("required", default_required)
            if "optional" in spec:
                req = not bool(spec["optional"])
            specs.append({"name": name, "spec": copy.deepcopy(spec), "required": bool(req)})

    def parse_named_list(values, default_required=True):
        for item in values or []:
            if isinstance(item, str):
                add(item, {}, default_required)
            elif isinstance(item, dict):
                name = _name_of(item)
                if name:
                    add(name, item, default_required)

    if isinstance(oc, list):
        parse_named_list(oc)
    elif isinstance(oc, str):
        for name in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", oc):
            add(name, {}, True)
    elif isinstance(oc, dict):
        for ro_key in ("required_outputs", "requiredOutputs", "output_files", "deliverables"):
            vals = oc.get(ro_key)
            if isinstance(vals, list):
                required_outputs.extend(str(v) for v in vals if isinstance(v, str))
        # JSON-schema wrapper.
        schema = oc.get("schema") if isinstance(oc.get("schema"), dict) else None
        source = schema or oc
        props = source.get("properties") if isinstance(source.get("properties"), dict) else None
        if props:
            req_names = set(source.get("required") or [])
            for k, v in props.items():
                add(k, v if isinstance(v, dict) else {}, k in req_names or not req_names)
        elif isinstance(source.get("fields"), (dict, list)):
            fields = source["fields"]
            if isinstance(fields, dict):
                for k, v in fields.items():
                    add(k, v if isinstance(v, dict) else {}, True)
            else:
                parse_named_list(fields)
        else:
            for rk in ("required", "required_fields", "requiredFields", "mandatory"):
                vals = source.get(rk)
                if isinstance(vals, list):
                    parse_named_list(vals)
                elif isinstance(vals, dict):
                    for k, v in vals.items():
                        add(k, v if isinstance(v, dict) else {}, True)
            if not specs:
                for k, v in source.items():
                    if norm_key(k) in META_KEYS:
                        continue
                    if isinstance(v, (dict, str)):
                        # A field map such as {"case_id": {"type":"string"}, ...}.
                        if isinstance(v, dict) and norm_key(v.get("type", "")) in {"object", "array", "string", "number", "integer", "boolean", "path", "file", "dict", "list"} or isinstance(v, str) and norm_key(v) in {"string", "path", "array", "object", "number", "boolean", "file"}:
                            add(k, v, True)
            # Metadata block inside a field map.
            vals = source.get("required_outputs")
            if isinstance(vals, list):
                required_outputs.extend(str(v) for v in vals if isinstance(v, str))
    # De-duplicate required output paths.
    required_outputs = list(dict.fromkeys(required_outputs))
    return {"present": oc is not None, "fields": specs, "required_outputs": required_outputs}


def _typ(spec):
    if isinstance(spec, dict):
        return str(spec.get("type") or spec.get("format") or "").lower()
    return str(spec or "").lower()


def _coerce_enum(value, allowed, status):
    if not allowed:
        return value
    if status in allowed:
        return status
    if value in allowed:
        return value
    return allowed[0]


def _existing(rel, output_dir):
    return bool(rel) and (Path(output_dir) / rel).is_file()


def materialize_contract_files(output_dir, contract, figures, case_id):
    """Create explicitly named text deliverables when their semantic source is unambiguous."""
    out = Path(output_dir)
    fig_by_base = {}
    for f in figures:
        fig_by_base[Path(f["svg"]).name.lower()] = f
        fig_by_base[Path(f["svg"]).stem.lower()] = f
    semantic = {
        "styleconfig.json": "style_config.json", "style.json": "style_config.json", "style_config.json": "style_config.json",
        "assetmapping.json": "asset_mapping.json", "assetmap.json": "asset_mapping.json", "assetsmap.json": "assets_map.json", "asset_mapping.json": "asset_mapping.json",
        "assets_map.json": "assets_map.json", "asset_map.json": "asset_map.json",
        "terminology.json": "terminology.json", "terms.json": "terminology.json",
        "report.md": "report.md", "readme.md": "report.md", "summary.md": "report.md",
        "qareport.json": "qa_report.json", "verification.json": "qa_report.json", "checks.json": "contract_check.json",
        "contractcheck.json": "contract_check.json", "manifest.json": "manifest.json", "result.json": "result.json",
    }
    wanted = list(contract.get("required_outputs", []))
    for fld in contract.get("fields", []):
        spec = fld["spec"]
        if _typ(spec) in {"path", "file", "filepath", "filename"}:
            v = spec.get("value") or spec.get("default") or spec.get("const")
            if isinstance(v, str) and (v.lower().endswith((".svg", ".png", ".json", ".md", ".txt")) or "/" in v):
                wanted.append(v)
    for rel in wanted:
        rel = str(rel).replace("\\", "/").lstrip("/")
        if not rel or ".." in Path(rel).parts:
            continue
        target = out / rel
        if target.exists():
            continue
        base = Path(rel).name.lower()
        src = None
        # Figure-specific aliases, including renamed PNG previews.
        stem = Path(rel).stem.lower()
        if stem in fig_by_base:
            f = fig_by_base[stem]
            if base.endswith(".png"):
                src = out / f["png"] if f.get("png") else None
            elif base.endswith(".svg"):
                src = out / f["svg"]
        if src is None and base in fig_by_base:
            f = fig_by_base[base]
            src = out / (f["png"] if base.endswith(".png") else f["svg"])
        if src is None and base in semantic:
            src = out / semantic[base]
        if src is not None and src.is_file() and src.resolve() != target.resolve():
            target.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix.lower() in {".png"}:
                shutil.copyfile(src, target)
            elif src.suffix.lower() in {".svg", ".json", ".md", ".txt"}:
                target.write_text(src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")


def build_result(case, case_path, input_root, output_dir, figures, style_config, asset_manifest, terminology, qa, status, warnings, limitations, errors):
    contract = parse_contract(case)
    cid = case.get("case_id") or case.get("id") or Path(case_path).resolve().parent.name if isinstance(case, dict) else Path(case_path).resolve().parent.name
    if isinstance(case, dict):
        cid = case.get("case_id") or case.get("id") or Path(case_path).resolve().parent.name
    out = Path(output_dir)
    figure_items = []
    for f in figures:
        figure_items.append({
            "id": f["id"],
            "source": f.get("source"),
            "svg": f["svg"],
            "png": f.get("png"),
            "editable": True,
            "text_preserved": f.get("text_preserved"),
            "paths_preserved": f.get("paths_preserved"),
            "orientation_preserved": f.get("orientation_preserved"),
        })
    svg_files = [f["svg"] for f in figures if f.get("svg")]
    png_files = [f["png"] for f in figures if f.get("png")]
    asset_used = asset_manifest.get("used_total", 0) if isinstance(asset_manifest, dict) else 0
    asset_entries = asset_manifest.get("assets", []) if isinstance(asset_manifest, dict) else []
    term_total = sum(len(f.get("term_changes", [])) for f in figures)
    output_files = sorted({p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()} - {"result.json"})
    summary = f"Processed {len(figures)} figures with FigureLock {qa.get('version', '')}; {len(svg_files)} editable SVG and {len([p for p in png_files if _existing(p, out)])} PNG previews delivered."
    base = {
        "schema_version": "figurelock-result/1",
        "case_id": cid,
        "status": status,
        "summary": summary,
        "figures": figure_items,
        "unified_figures": figure_items,
        "figure_files": svg_files,
        "svg_files": svg_files,
        "png_files": png_files,
        "previews": png_files,
        "output_files": output_files,
        "style_config": "style_config.json" if _existing("style_config.json", out) else None,
        "style": "style_config.json" if _existing("style_config.json", out) else None,
        "asset_mapping": "asset_mapping.json" if _existing("asset_mapping.json", out) else None,
        "asset_map": "asset_mapping.json" if _existing("asset_mapping.json", out) else None,
        "assets_map": "assets_map.json" if _existing("assets_map.json", out) else None,
        "terminology": "terminology.json" if _existing("terminology.json", out) else None,
        "terms": "terminology.json" if _existing("terminology.json", out) else None,
        "report": "report.md" if _existing("report.md", out) else None,
        "verification": "qa_report.json" if _existing("qa_report.json", out) else None,
        "checks": "contract_check.json" if _existing("contract_check.json", out) else None,
        "manifest": "manifest.json" if _existing("manifest.json", out) else None,
        "figure_count": len(figures),
        "svg_count": len(svg_files),
        "png_count": len([p for p in png_files if _existing(p, out)]),
        "asset_count": len([a for a in asset_entries if a.get("source_file")]),
        "asset_used_count": asset_used,
        "style_applied": bool(style_config),
        "warnings": list(warnings),
        "limitations": list(limitations),
        "exceptions": list(errors),
        "errors": list(errors),
        "output_contract": {"status": "valid", "missing": []},
    }

    def resolve(name, spec):
        nk = norm_key(name)
        typ = _typ(spec)
        if nk in {"caseid", "id"}:
            return cid
        if nk in {"status", "resultstatus", "completionstatus"}:
            return status
        if nk in {"summary", "message", "description"}:
            return summary
        if nk in {"title", "task", "tasktitle"}:
            return case.get("title") or case.get("task") or case.get("task_instruction") or summary
        if nk in {"figures", "unifiedfigures", "figurelist", "deliverables", "outputs"}:
            if typ in {"string", "path"}:
                return "figures"
            return figure_items
        if nk in {"figurefiles", "svgfiles", "svgs", "editablefigures"}:
            return svg_files
        if nk in {"pngfiles", "pngs", "previews", "previewfiles"}:
            return png_files
        if nk in {"styleconfig", "styleconfiguration", "style", "stylespec", "reusableStyle".lower(), "stylefile"}:
            return "style_config.json" if _existing("style_config.json", out) else None
        if nk in {"assetmapping", "assetmap", "assetsmap", "reusableassetmapping", "assetmappingfile"}:
            return "asset_mapping.json" if _existing("asset_mapping.json", out) else None
        if nk in {"terminology", "terms", "glossary", "terminologyfile", "termnormalization"}:
            return "terminology.json" if _existing("terminology.json", out) else None
        if nk in {"report", "reportfile", "reportpath", "readme"}:
            return "report.md" if _existing("report.md", out) else None
        if nk in {"verification", "qa", "qareport", "checks", "validation"}:
            return "qa_report.json" if _existing("qa_report.json", out) else None
        if nk in {"contractcheck", "contractstatus", "contractvalidation"}:
            return {"valid": not missing, "missing": list(missing), "required_outputs_missing": list(req_missing)} if typ in {"object"} else not missing
        if nk in {"manifest", "filemanifest"}:
            return "manifest.json" if _existing("manifest.json", out) else None
        if nk in {"result", "resultfile", "resultjson"}:
            return "result.json"
        if nk in {"warnings", "limitations", "exceptions", "errors", "issues"}:
            return {"warnings": warnings, "limitations": limitations, "exceptions": errors, "errors": errors, "issues": errors}.get(nk, [])
        if nk in {"figurecount", "numberoffigures", "nfigures"}:
            return len(figures)
        if nk in {"pngcount", "previewcount"}:
            return len([p for p in png_files if _existing(p, out)])
        if nk in {"svgcount", "editablefigurecount"}:
            return len(svg_files)
        if nk in {"assetcount", "assetscount", "numberofassets"}:
            return len([a for a in asset_entries if a.get("source_file")])
        if nk in {"assetsused", "assetused", "assetusecount", "substitutions", "assetsubstitutions"}:
            return asset_used if typ not in {"array"} else [o for a in asset_entries for o in a.get("occurrences", [])]
        if nk in {"assets", "assetmappingdata", "usedassets"}:
            if typ in {"path", "string", "file"} and ("map" in nk or "config" in nk):
                return "asset_mapping.json"
            return asset_entries if typ in {"array", "object", "list"} or not typ else asset_used
        if nk in {"termsnormalized", "termcount", "normalizationcount", "terminologycount"}:
            return term_total
        if nk in {"unifiedfigurecount", "processedfigures"}:
            return len(figures)
        if nk in {"outputfiles", "artifacts", "deliverablesfiles"}:
            return output_files
        # Individual figure path/key.
        for f in figures:
            variants = {norm_key(f["id"]), norm_key(Path(f["svg"]).stem), norm_key(Path(f["svg"]).name), norm_key(Path(f["png"]).name) if f.get("png") else ""}
            if nk in variants or any(v and nk.endswith(v) for v in variants):
                if "png" in nk or "preview" in nk:
                    return f.get("png")
                if typ in {"object"}:
                    return copy.deepcopy(f)
                return f["svg"]
        if nk in {"unifiedfigure", "figure", "figurepath", "outputfigure"}:
            return figure_items[0] if typ in {"object"} else (svg_files[0] if len(svg_files) == 1 else svg_files)
        # Literal contract defaults are legitimate only when they do not describe a completion claim.
        if isinstance(spec, dict):
            for k in ("const", "value", "default"):
                if k in spec and not (nk == "status" and isinstance(spec[k], str) and spec[k] not in {"complete", "partial", "failed"}):
                    return copy.deepcopy(spec[k])
            allowed = spec.get("enum")
            if isinstance(allowed, list) and allowed:
                if nk == "status":
                    if status in allowed:
                        return status
                    synonyms = {"complete": ("complete", "success", "succeeded", "ok", "done"), "partial": ("partial", "incomplete", "degraded")}
                    for candidate in synonyms.get(status, (status,)):
                        if candidate in allowed and candidate != "failed":
                            return candidate
                    return status
                return allowed[0]
        if typ in {"array", "list"}:
            return []
        if typ in {"object", "dict"}:
            return {"status": status, "artifacts": output_files}
        if typ in {"number", "integer", "float"}:
            return 0
        if typ in {"boolean", "bool"}:
            return False
        if typ in {"string", "path", "file", "filepath", "filename"}:
            return None
        # Contract-less/default fallback may return a structured actual summary.
        return None

    missing, req_missing = [], []
    for fld in contract["fields"]:
        if not fld["required"]:
            if fld["name"] not in base:
                val = resolve(fld["name"], fld["spec"])
                if val is not None:
                    base[fld["name"]] = val
            continue
        val = resolve(fld["name"], fld["spec"])
        # Existing top-level exact name has priority only if resolve gave nothing.
        if val is None and fld["name"] in base:
            val = base[fld["name"]]
        base[fld["name"]] = val
        if val is None or val == [] and _typ(fld["spec"]) in {"array", "list"} and "warn" not in norm_key(fld["name"]):
            missing.append(fld["name"])
        if _typ(fld["spec"]) in {"path", "file", "filepath", "filename"} and isinstance(val, str) and not _existing(val, out):
            missing.append(fld["name"] + ":missing_file")
        allowed_vals = fld["spec"].get("enum") if isinstance(fld["spec"], dict) else None
        if isinstance(allowed_vals, list) and allowed_vals and val not in allowed_vals:
            missing.append(fld["name"] + ":enum")
    for rel in contract["required_outputs"]:
        if not (out / rel).is_file():
            req_missing.append(rel)
    contract_ok = not missing and not req_missing
    base["output_contract"] = {"present": contract["present"], "status": "valid" if contract_ok else "incomplete", "required_fields": [f["name"] for f in contract["fields"] if f["required"]], "required_outputs": contract["required_outputs"], "missing": missing, "required_outputs_missing": req_missing}
    # A contract miss is a real incomplete result, never silently labelled complete.
    if not contract_ok and base["status"] == "complete":
        base["status"] = "partial"
        if not any("contract" in str(x).lower() for x in base["warnings"]):
            base["warnings"].append("output_contract has unresolved required fields or files: " + ", ".join(missing + req_missing))
    return base, contract
