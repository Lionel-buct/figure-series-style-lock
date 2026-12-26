"""Output-contract parsing, semantic binding and honest result.json assembly."""

from __future__ import annotations

import copy
import re
import shutil
from pathlib import Path

from .common import load_json, norm_key, save_json

META_KEYS = {
    "schema", "schemaversion", "version", "notice", "description", "title", "type",
    "requiredoutputs", "requiredfiles", "outputfiles", "deliverables", "properties",
    "required", "requiredfields", "mandatory", "fields", "filemap", "optionaloutputs",
    "optionalfields", "optionalfiles", "additionalproperties", "examples", "usage",
}
TYPE_WORDS = {
    "string", "text", "str", "path", "file", "filepath", "filename", "array", "list",
    "object", "dict", "map", "number", "float", "integer", "int", "boolean", "bool",
}
STATUS_SYNONYMS = {
    "complete": ("complete", "completed", "success", "succeeded", "ok", "passed", "pass", "done", "valid", "delivered"),
    "partial": ("partial", "incomplete", "degraded", "warning", "warnings", "needs_review", "needsreview"),
    "failed": ("failed", "failure", "error", "errored", "rejected"),
}
PLANNED_FINAL_FILES = {"manifest.json", "result.json"}


def _name_of(obj):
    if isinstance(obj, str):
        return obj.strip() or None
    if isinstance(obj, dict):
        for k in ("name", "field", "key", "id", "path"):
            if isinstance(obj.get(k), str) and obj[k].strip():
                return obj[k].strip()
    return None


def _path_of(obj):
    if isinstance(obj, str):
        return obj.strip() or None
    if isinstance(obj, dict):
        for k in ("path", "file", "output", "target", "name"):
            if isinstance(obj.get(k), str) and obj[k].strip():
                return obj[k].strip()
    return None


def _spec(value):
    if isinstance(value, dict):
        spec = copy.deepcopy(value)
        if not spec.get("type"):
            for alias in ("expectedType", "expected_type", "valueType", "value_type", "datatype", "data_type", "kind"):
                if isinstance(spec.get(alias), str) and spec[alias].strip():
                    spec["type"] = spec[alias].strip()
                    break
        if not spec.get("enum"):
            for alias in ("allowedValues", "allowed_values", "expected_values", "expectedValues", "choices"):
                if isinstance(spec.get(alias), list):
                    spec["enum"] = copy.deepcopy(spec[alias])
                    break
        if "const" not in spec and "expectedValue" in spec:
            spec["const"] = copy.deepcopy(spec["expectedValue"])
        return spec
    if isinstance(value, str) and norm_key(value) in TYPE_WORDS:
        return {"type": value.strip().lower()}
    return {}


def _looks_like_spec(value):
    if isinstance(value, str):
        return norm_key(value) in TYPE_WORDS
    if isinstance(value, dict):
        return any(norm_key(k) in {
            "expectedtype", "valuetype", "datatype", "allowedvalues", "expectedvalues", "expectedvalue",
            "type", "format", "enum", "required", "optional", "default", "const",
            "value", "items", "properties", "pattern", "minitems", "maxitems",
            "description", "title",
        } for k in value)
    return False


def parse_contract(case):
    """Parse common contract forms without inventing required field names."""
    oc = None
    if isinstance(case, dict):
        for key in ("output_contract", "outputContract", "outputs_contract", "output_fields", "result_schema"):
            if key in case and case[key] is not None:
                oc = case[key]
                break
    specs = []
    if oc is None and isinstance(case, dict):
        top = {k: case[k] for k in ("required_outputs", "requiredOutputs", "output_files", "required_files", "deliverables", "required_fields", "requiredFields", "mandatory") if k in case}
        if top:
            oc = top
    required_outputs = []

    def add(name, spec=None, default_required=True):
        if not isinstance(name, str) or not name.strip():
            return
        name = name.strip()
        sp = _spec(spec) if spec is not None else {}
        req = default_required
        if isinstance(sp, dict):
            if "required" in sp:
                req = bool(sp["required"])
            if "optional" in sp:
                req = not bool(sp["optional"])
            if "mandatory" in sp and "required" not in sp:
                req = bool(sp["mandatory"])
        existing = next((x for x in specs if x["name"] == name), None)
        if existing:
            # An explicit later specification or requirement is authoritative.
            if sp:
                existing["spec"].update(sp)
            existing["required"] = existing["required"] or bool(req)
        else:
            specs.append({"name": name, "spec": sp, "required": bool(req)})

    def add_required_outputs(value):
        if isinstance(value, str):
            value = [value]
        if isinstance(value, list):
            for item in value:
                p = _path_of(item)
                if p and (p not in required_outputs):
                    required_outputs.append(p)
        elif isinstance(value, dict):
            for k, v in value.items():
                p = _path_of(v) or (k if isinstance(k, str) else None)
                if p and p not in required_outputs:
                    required_outputs.append(p)

    def parse_named_list(values, default_required=True):
        if isinstance(values, dict):
            for k, v in values.items():
                if k in {"required_outputs", "output_files", "deliverables", "required_files"}:
                    add_required_outputs(v)
                else:
                    add(k, v if isinstance(v, dict) or isinstance(v, str) else {}, default_required)
            return
        if not isinstance(values, list):
            return
        for item in values:
            if isinstance(item, str):
                add(item, {}, default_required)
            elif isinstance(item, dict):
                name = _name_of(item)
                if name:
                    add(name, item, default_required)

    if isinstance(oc, list):
        parse_named_list(oc, True)
    elif isinstance(oc, str):
        # A free-form field list. Keep identifiers and discard ordinary prose words.
        stop = {
            "must", "should", "include", "includes", "contain", "contains", "with", "and",
            "all", "the", "a", "an", "of", "in", "for", "to", "result", "json", "required",
            "fields", "field", "output", "outputs", "following", "be", "is", "are", "or",
        }
        for name in re.findall(r"[A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff-]*", oc):
            if name.lower() not in stop and norm_key(name) not in META_KEYS:
                add(name, {}, True)
    elif isinstance(oc, dict):
        # A top-level wrapper may put required deliverable paths beside a nested schema.
        for ro_key in ("required_outputs", "requiredOutputs", "output_files", "required_files", "deliverables"):
            if ro_key in oc:
                add_required_outputs(oc.get(ro_key))
        file_map = oc.get("file_map") or oc.get("fileMap")
        if isinstance(file_map, dict):
            for v in file_map.values():
                p = _path_of(v)
                if p and p not in required_outputs:
                    required_outputs.append(p)

        schema = oc.get("schema") if isinstance(oc.get("schema"), dict) else None
        source = schema or oc
        props = source.get("properties") if isinstance(source.get("properties"), dict) else None
        if props:
            req_raw = source.get("required")
            req_names = set(req_raw) if isinstance(req_raw, list) else set()
            default_req = not req_names
            for k, v in props.items():
                add(k, v if isinstance(v, dict) else {}, k in req_names or default_req)
        elif isinstance(source.get("fields"), (dict, list)):
            parse_named_list(source["fields"], True)

        for rk in ("required", "required_fields", "requiredFields", "mandatory"):
            vals = source.get(rk)
            if isinstance(vals, list) and not (rk == "required" and props):
                parse_named_list(vals, True)
            elif isinstance(vals, dict):
                for k, v in vals.items():
                    add(k, v if isinstance(v, dict) else {}, True)

        # Explicit field-map form: {"case_id": {"type":"string"}, ...}.
        if not props and not isinstance(source.get("fields"), (dict, list)):
            for k, v in source.items():
                if norm_key(k) in META_KEYS:
                    continue
                if _looks_like_spec(v):
                    add(k, _spec(v), True)

    required_outputs = list(dict.fromkeys(required_outputs))
    return {"present": oc is not None, "fields": specs, "required_outputs": required_outputs}


def _primary_type(spec):
    if isinstance(spec, dict):
        typ = spec.get("type")
        if isinstance(typ, list) and typ:
            typ = typ[0]
        if not typ:
            fmt = str(spec.get("format") or "").lower()
            if fmt in {"path", "file", "filepath", "filename"}:
                typ = fmt
        return str(typ or "").strip().lower()
    return str(spec or "").strip().lower()


def _matches_type(value, spec):
    typ = _primary_type(spec)
    if value is None:
        return False
    if typ in {"", "any", "mixed"}:
        return True
    if typ in {"string", "text", "str"}:
        return isinstance(value, str)
    if typ in {"path", "file", "filepath", "filename"}:
        return isinstance(value, str)
    if typ in {"array", "list"}:
        return isinstance(value, list)
    if typ in {"object", "dict", "map"}:
        return isinstance(value, dict)
    if typ in {"integer", "int"}:
        return isinstance(value, int) and not isinstance(value, bool)
    if typ in {"number", "float", "numeric"}:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if typ in {"boolean", "bool"}:
        return isinstance(value, bool)
    return True


def _existing_or_planned(rel, output_dir):
    if not isinstance(rel, str) or not rel:
        return False
    norm = rel.replace("\\", "/").lstrip("/").lower()
    return norm in PLANNED_FINAL_FILES or (Path(output_dir) / rel).is_file()


def _coerce_status(internal, allowed):
    if not isinstance(allowed, list) or not allowed:
        return internal
    norm_allowed = {norm_key(x): x for x in allowed}
    if internal in allowed:
        return internal
    if norm_key(internal) in norm_allowed:
        return norm_allowed[norm_key(internal)]
    for candidate in STATUS_SYNONYMS.get(internal, (internal,)):
        if candidate in allowed:
            return candidate
        if norm_key(candidate) in norm_allowed:
            return norm_allowed[norm_key(candidate)]
    return None


def contract_status_value(contract, internal_status, contract_ok):
    """Return a contract-compatible status, downgrading failed contracts."""
    effective = internal_status
    if not contract_ok and internal_status in STATUS_SYNONYMS["complete"]:
        effective = "partial"
    for fld in contract.get("fields", []) if isinstance(contract, dict) else []:
        if norm_key(fld.get("name", "")) in {"status", "resultstatus", "completionstatus"}:
            allowed = fld.get("spec", {}).get("enum") if isinstance(fld.get("spec"), dict) else None
            mapped = _coerce_status(effective, allowed)
            return mapped if mapped is not None else effective
    return effective


def _read_output_json(out, rel):
    try:
        p = Path(out) / rel
        if p.is_file():
            obj = load_json(p)
            return obj if isinstance(obj, dict) else {}
    except Exception:
        pass
    return {}


def materialize_contract_files(output_dir, contract, figures, case_id):
    """Copy a requested deliverable only when it names an actual semantic source."""
    out = Path(output_dir)
    fig_by_base = {}
    for f in figures:
        fig_by_base[Path(f["svg"]).name.lower()] = f
        fig_by_base[Path(f["svg"]).stem.lower()] = f
    semantic = {
        "styleconfig.json": "style_config.json", "style.json": "style_config.json",
        "style_config.json": "style_config.json",
        "assetmapping.json": "asset_mapping.json", "assetmap.json": "asset_mapping.json",
        "assetsmap.json": "assets_map.json", "asset_mapping.json": "asset_mapping.json",
        "assets_map.json": "assets_map.json", "asset_map.json": "asset_map.json",
        "terminology.json": "terminology.json", "terms.json": "terminology.json",
        "report.md": "report.md", "readme.md": "report.md", "summary.md": "report.md",
        "qareport.json": "qa_report.json", "verification.json": "verification.json",
        "changes.json": "changes.json", "previewstatus.json": "previews/preview_status.json",
        "preview_status.json": "previews/preview_status.json",
        "contractcheck.json": "contract_check.json", "checks.json": "contract_check.json",
        "manifest.json": "manifest.json", "result.json": "result.json",
    }
    wanted = list(contract.get("required_outputs", []))
    for fld in contract.get("fields", []):
        spec = fld["spec"]
        if _primary_type(spec) in {"path", "file", "filepath", "filename"}:
            v = spec.get("value") or spec.get("default") or spec.get("const")
            if isinstance(v, str) and (v.lower().endswith((".svg", ".png", ".json", ".md", ".txt")) or "/" in v or "\\" in v):
                wanted.append(v)
    for raw_rel in wanted:
        rel = str(raw_rel).replace("\\", "/").lstrip("/")
        parts = Path(rel).parts
        if not rel or ".." in parts or ":" in rel:
            continue
        # Final files are written by the pipeline after result assembly.
        if rel.lower() in PLANNED_FINAL_FILES:
            continue
        target = out / rel
        if target.exists():
            continue
        base = Path(rel).name.lower()
        stem = Path(rel).stem.lower()
        src = None
        if base in fig_by_base:
            f = fig_by_base[base]
            src = out / (f["png"] if base.endswith(".png") and f.get("png") else f["svg"])
        elif stem in fig_by_base:
            f = fig_by_base[stem]
            if base.endswith(".png") and f.get("png"):
                src = out / f["png"]
            elif base.endswith(".svg"):
                src = out / f["svg"]
        if src is None and base in semantic:
            src = out / semantic[base]
        if src is not None and src.is_file() and src.resolve() != target.resolve():
            target.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix.lower() in {".png"}:
                shutil.copyfile(src, target)
            else:
                target.write_text(src.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")


def build_result(case, case_path, input_root, output_dir, figures, style_config, asset_manifest, terminology, qa, status, warnings, limitations, errors):
    contract = parse_contract(case)
    cid = case.get("case_id") or case.get("id") if isinstance(case, dict) else None
    if not cid:
        cid = Path(case_path).resolve().parent.name
    out = Path(output_dir)

    figure_items = []
    for f in figures:
        item = {
            "id": f["id"],
            "input": f.get("source"),
            "source": f.get("source"),
            "source_sha256": f.get("source_sha256"),
            "svg": f["svg"],
            "output_svg": f["svg"],
            "png": f.get("png"),
            "preview_png": f.get("preview") or f.get("png"),
            "preview": f.get("preview"),
            "editable": True,
            "text_preserved": f.get("text_preserved"),
            "paths_preserved": f.get("paths_preserved"),
            "orientation_preserved": f.get("orientation_preserved"),
            "renderer": f.get("renderer"),
            "render_approximate": bool(f.get("png_approximate")),
        }
        figure_items.append(item)
    svg_files = [f["svg"] for f in figures if f.get("svg")]
    png_files = [f["png"] for f in figures if f.get("png") and _existing_or_planned(f.get("png"), out)]
    asset_used = asset_manifest.get("used_total", 0) if isinstance(asset_manifest, dict) else 0
    asset_entries = asset_manifest.get("assets", []) if isinstance(asset_manifest, dict) else []
    term_total = sum(len(f.get("term_changes", [])) for f in figures)
    actual_outputs = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    output_files = sorted((actual_outputs - {"result.json"}) | {"manifest.json"})
    verification_obj = _read_output_json(out, "verification.json")
    changes_obj = _read_output_json(out, "changes.json")
    preview_obj = _read_output_json(out, "previews/preview_status.json")
    terminology_obj = terminology if isinstance(terminology, dict) else _read_output_json(out, "terminology.json")
    summary = (
        f"Processed {len(figures)} figures with FigureLock {qa.get('version', '')}; "
        f"{len(svg_files)} editable SVG and {len(png_files)} PNG previews delivered."
    )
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
        "deliverables": output_files,
        "style_config": "style_config.json" if _existing_or_planned("style_config.json", out) else None,
        "style": "style_config.json" if _existing_or_planned("style_config.json", out) else None,
        "asset_mapping": "asset_mapping.json" if _existing_or_planned("asset_mapping.json", out) else None,
        "asset_map": "asset_mapping.json" if _existing_or_planned("asset_mapping.json", out) else None,
        "assets_map": "assets_map.json" if _existing_or_planned("assets_map.json", out) else None,
        "terminology": "terminology.json" if _existing_or_planned("terminology.json", out) else None,
        "terms": "terminology.json" if _existing_or_planned("terminology.json", out) else None,
        "report": "report.md" if _existing_or_planned("report.md", out) else None,
        "verification": "verification.json" if _existing_or_planned("verification.json", out) else None,
        "changes": "changes.json" if _existing_or_planned("changes.json", out) else None,
        "preview_status": "previews/preview_status.json" if _existing_or_planned("previews/preview_status.json", out) else None,
        "checks": "contract_check.json" if _existing_or_planned("contract_check.json", out) else None,
        # Pipeline order guarantees this final digest manifest after result.json is written.
        "manifest": "manifest.json",
        "figure_count": len(figures),
        "svg_count": len(svg_files),
        "png_count": len(png_files),
        "asset_count": len([a for a in asset_entries if a.get("source_file")]),
        "asset_used_count": asset_used,
        "style_applied": bool(style_config),
        "warnings": list(warnings),
        "limitations": list(limitations),
        "exceptions": list(errors),
        "errors": list(errors),
        "output_contract": {"present": contract["present"], "status": "pending", "missing": []},
    }

    def artifact(rel, typ, obj=None, array_value=None):
        if typ in {"object", "dict", "map"}:
            return copy.deepcopy(obj if obj is not None else _read_output_json(out, rel))
        if typ in {"array", "list"}:
            if array_value is not None:
                return copy.deepcopy(array_value)
            return [rel] if _existing_or_planned(rel, out) else []
        return rel if _existing_or_planned(rel, out) or rel == "manifest.json" else None

    def resolve(name, spec):
        nk = norm_key(name)
        typ = _primary_type(spec)
        allowed = spec.get("enum") if isinstance(spec, dict) else None

        if nk in {"caseid", "id"}:
            return cid
        if nk in {"status", "resultstatus", "completionstatus"}:
            mapped = _coerce_status(status, allowed)
            return mapped if mapped is not None else status
        if nk in {"summary", "message", "description"}:
            return summary
        if nk in {"title", "task", "tasktitle"}:
            return case.get("title") or case.get("task") or case.get("task_instruction") or summary if isinstance(case, dict) else summary
        if nk in {"figures", "unifiedfigures", "figurelist"}:
            return figure_items
        if nk in {"outputfiles", "outputs", "deliverables", "artifacts", "files"}:
            if typ in {"object", "dict", "map"}:
                return {"files": output_files, "figures": figure_items}
            if typ in {"string", "path", "file", "filepath", "filename"}:
                return "figures" if nk in {"outputs", "deliverables"} and len(figures) else None
            return output_files
        if nk in {"figurefiles", "svgfiles", "svgs", "editablefigures"}:
            return svg_files
        if nk in {"pngfiles", "pngs", "previewfiles"}:
            return png_files
        if nk in {"styleconfig", "styleconfiguration", "style", "stylespec", "stylefile", "reusablestyle"}:
            return artifact("style_config.json", typ, style_config or _read_output_json(out, "style_config.json"))
        if nk == "assetsmap":
            return artifact("assets_map.json", typ, asset_manifest, asset_entries)
        if nk in {"assetmapping", "assetmap", "reusableassetmapping", "assetmappingfile"}:
            return artifact("asset_mapping.json", typ, asset_manifest, asset_entries)
        if nk in {"terminology", "terms", "glossary", "terminologyfile", "termnormalization"}:
            return artifact("terminology.json", typ, terminology_obj)
        if nk in {"report", "reportfile", "reportpath", "readme"}:
            if typ in {"object", "dict", "map"}:
                return {"path": "report.md" if _existing_or_planned("report.md", out) else None, "summary": summary}
            return "report.md" if _existing_or_planned("report.md", out) else None
        if nk in {"verification", "qa", "qareport", "validation", "audit", "checks", "verificationreport"}:
            return artifact("verification.json", typ, verification_obj)
        if nk in {"changes", "changelog", "stylechanges"}:
            return artifact("changes.json", typ, changes_obj)
        if nk in {"previewstatus", "previewsstatus", "previewreport", "previewmeta"}:
            return artifact("previews/preview_status.json", typ, preview_obj)
        if nk in {"contentpreservation", "contentpreserved", "preservation", "preservedcontent", "preserve", "preserved"}:
            val = verification_obj.get("content_preservation", [])
            if typ in {"object", "dict", "map"}:
                return {"figures": val}
            if typ in {"string", "path", "file"}:
                return "verification.json" if verification_obj else None
            return val
        if nk in {"styleconsistency", "stylechecks", "unifiedstyle"}:
            val = verification_obj.get("style_consistency")
            return val if typ not in {"path", "file"} else ("verification.json" if verification_obj else None)
        if nk in {"assetusage", "assetuse", "assetusagechecks", "assetsused"} and nk not in {"assetsusedcount"}:
            val = verification_obj.get("asset_usage")
            if isinstance(val, dict):
                return val if typ not in {"path", "file"} else ("verification.json" if verification_obj else None)
            return val
        if nk in {"previewpngallrendered", "allpreviewsrendered", "allpngrendered"}:
            return bool(verification_obj.get("preview_png_all_rendered", preview_obj.get("all_rendered", False)))
        if nk in {"contractrequiredfields", "requiredcontractfields"}:
            return list(verification_obj.get("contract_required_fields", [fld["name"] for fld in contract["fields"] if fld["required"]]))
        if nk in {"contractsatisfied", "contractvalid", "contractpassed"}:
            return bool(verification_obj.get("contract_satisfied", False))
        if nk in {"contractcheck", "contractstatus", "contractvalidation"}:
            return {
                "valid": not missing and not req_missing,
                "status": "valid" if not missing and not req_missing else "incomplete",
                "missing": list(missing),
                "required_outputs_missing": list(req_missing),
            } if typ in {"object", "dict", "map"} or not typ else (not missing and not req_missing)
        if nk in {"manifest", "filemanifest", "deliverymanifest", "outputmanifest"}:
            # An object would be stale because manifest hashes result.json; only the final path is honest here.
            return "manifest.json" if typ not in {"object", "dict", "map", "array", "list"} else None
        if nk in {"result", "resultfile", "resultjson"}:
            return "result.json"
        if nk in {"warnings", "limitations", "exceptions", "errors", "issues"}:
            vals = {"warnings": warnings, "limitations": limitations, "exceptions": errors, "errors": errors, "issues": errors}.get(nk, [])
            if typ in {"object", "dict", "map"}:
                return {"items": list(vals)}
            return list(vals)
        if nk in {"figurecount", "numberoffigures", "nfigures"}:
            return len(figures)
        if nk in {"pngcount", "previewcount"}:
            return len(png_files)
        if nk in {"svgcount", "editablefigurecount"}:
            return len(svg_files)
        if nk in {"assetcount", "assetscount", "numberofassets"}:
            return len([a for a in asset_entries if a.get("source_file")])
        if nk in {"assetsused", "assetused", "assetusecount", "substitutioncount"}:
            return asset_used
        if nk in {"substitutions", "assetsubstitutions", "assetusages"}:
            occ = [o for a in asset_entries for o in a.get("occurrences", [])]
            return occ if typ in {"array", "list"} else asset_used
        if nk in {"assets", "assetmappingdata", "usedassets"}:
            if typ in {"string", "path", "file"} and ("map" in nk or "config" in nk):
                return "asset_mapping.json" if asset_manifest else None
            return asset_entries if typ in {"array", "list"} or not typ else (asset_manifest if typ in {"object", "dict", "map"} else asset_used)
        if nk in {"termsnormalized", "termcount", "normalizationcount", "terminologycount", "changedlabelcount"}:
            return term_total
        if nk in {"labelupdates", "termupdates", "terminologydata", "termnormalizationdata"}:
            updates = [{"figure": f["id"], **r} for f in figures for r in f.get("term_changes", [])]
            if typ in {"array", "list"}:
                return updates
            if typ in {"string", "path", "file"}:
                return "terminology.json" if _existing_or_planned("terminology.json", out) else None
            return {"count": term_total, "updates": updates}
        if nk in {"unifiedfigurecount", "processedfigures"}:
            return len(figures)
        if nk in {"assetmappingdata", "assetsmappingdata"}:
            return asset_manifest if typ in {"object", "dict", "map"} or not typ else ("asset_mapping.json" if _existing_or_planned("asset_mapping.json", out) else None)

        # Conservative substring rules for descriptive custom names.
        if nk in {"sources", "inputfiles", "inputprovenance", "sourcefiles", "sourceprovenance", "inputfigures"}:
            provenance = [{"figure": f["id"], "input": f.get("source"), "sha256": f.get("source_sha256")} for f in figures]
            if typ in {"object", "dict", "map"}:
                return {"figures": provenance}
            if typ in {"string", "path", "file", "filepath", "filename"}:
                return figures[0].get("source") if len(figures) == 1 else None
            return provenance
        if nk in {"reproducibility", "reproducibilityinfo", "replication", "replicationinfo", "reproduce"}:
            info = {
                "entry": "scripts/figurelock.py run",
                "style_config": "style_config.json" if _existing_or_planned("style_config.json", out) else None,
                "manifest": "manifest.json",
                "result_schema": "figurelock-result/1",
                "style_source": (style_config or {}).get("source", {}).get("kind") if isinstance(style_config, dict) else None,
            }
            if typ in {"string", "path", "file", "filepath", "filename"}:
                return "manifest.json" if _existing_or_planned("manifest.json", out) else None
            return info
        if nk in {"selfchecks", "selfcheck", "qachecks", "verificationchecks", "qualitychecks"}:
            return artifact("verification.json", typ, verification_obj)
        if nk in {"assettostagemapping", "assettostagemap", "stagemapping", "stageassetmap", "assetstage"}:
            rows = [{"asset_key": a.get("asset_key"), "stages": list(a.get("stages") or []), "source_file": a.get("source_file")} for a in asset_entries]
            if typ in {"string", "path", "file", "filepath", "filename"}:
                return "asset_mapping.json" if _existing_or_planned("asset_mapping.json", out) else None
            if typ in {"object", "dict", "map"} or not typ:
                return {str(a.get("asset_key")): list(a.get("stages") or []) for a in asset_entries}
            return rows
        if nk in {"previews", "previewfiles", "previewpngs", "renderedpreviews"}:
            if typ in {"object", "dict", "map"}:
                return {"files": png_files, "all_rendered": bool(png_files)}
            if typ in {"string", "path", "file", "filepath", "filename"}:
                return png_files[0] if len(png_files) == 1 else None
            return png_files

        if any(tok in nk for tok in ("verification", "verificationreport")):
            return artifact("verification.json", typ, verification_obj)
        if any(tok in nk for tok in ("previewstatus", "pngstatus")):
            return artifact("previews/preview_status.json", typ, preview_obj)
        if "terminolog" in nk or "glossary" in nk:
            return artifact("terminology.json", typ, terminology_obj)
        if "style" in nk and ("config" in nk or "spec" in nk or "profile" in nk):
            return artifact("style_config.json", typ, style_config or _read_output_json(out, "style_config.json"))

        # Individual figure path/key.
        for f in figures:
            variants = {
                norm_key(f["id"]), norm_key(Path(f["svg"]).stem), norm_key(Path(f["svg"]).name),
                norm_key(Path(f["png"]).name) if f.get("png") else "",
            }
            if nk in variants or any(v and nk.endswith(v) for v in variants):
                if "png" in nk or "preview" in nk:
                    return f.get("png")
                if typ in {"object", "dict", "map"}:
                    return next((copy.deepcopy(x) for x in figure_items if x["id"] == f["id"]), None)
                return f["svg"]
        if nk in {"unifiedfigure", "figure", "figurepath", "outputfigure"}:
            return figure_items[0] if typ in {"object", "dict", "map"} else (svg_files[0] if len(svg_files) == 1 else svg_files)

        # Literal defaults/constants are real evidence only if provided by the contract.
        if isinstance(spec, dict):
            for k in ("const", "value", "default"):
                if k in spec and not (nk == "status" and isinstance(spec[k], str)):
                    return copy.deepcopy(spec[k])
        # Never fabricate placeholder values for an unknown scalar/array/object field.
        return None

    missing, req_missing = [], []
    for fld in contract["fields"]:
        val = resolve(fld["name"], fld["spec"])
        if val is None and fld["name"] in base:
            val = base[fld["name"]]
        if not fld["required"]:
            if val is not None and _matches_type(val, fld["spec"]) and fld["name"] not in base:
                base[fld["name"]] = val
            continue
        base[fld["name"]] = val
        if val is None:
            missing.append(fld["name"])
            continue
        if not _matches_type(val, fld["spec"]):
            missing.append(fld["name"] + ":type")
            continue
        if isinstance(val, list) and not val and norm_key(fld["name"]) not in {"warnings", "limitations", "errors", "exceptions", "issues"}:
            missing.append(fld["name"])
        typ = _primary_type(fld["spec"])
        if typ in {"path", "file", "filepath", "filename"} and isinstance(val, str) and not _existing_or_planned(val, out):
            missing.append(fld["name"] + ":missing_file")
        if isinstance(allowed := (fld["spec"].get("enum") if isinstance(fld["spec"], dict) else None), list) and allowed and val not in allowed:
            if val not in allowed and norm_key(val) not in {norm_key(a) for a in allowed}:
                missing.append(fld["name"] + ":enum")
    for rel in contract["required_outputs"]:
        if not _existing_or_planned(rel, out):
            req_missing.append(rel)
    contract_ok = not missing and not req_missing
    final_status = contract_status_value(contract, status, contract_ok)
    base["status"] = final_status
    base["output_contract"] = {
        "present": contract["present"],
        "valid": contract_ok,
        "status": "valid" if contract_ok else "incomplete",
        "required_fields": [f["name"] for f in contract["fields"] if f["required"]],
        "required_outputs": contract["required_outputs"],
        "missing": missing,
        "required_outputs_missing": req_missing,
        "satisfied": contract_ok,
    }
    if not contract_ok and status in STATUS_SYNONYMS["complete"]:
        if not any("contract" in str(x).lower() for x in base["warnings"]):
            base["warnings"].append("output_contract has unresolved required fields or files: " + ", ".join(missing + req_missing))
    return base, contract
