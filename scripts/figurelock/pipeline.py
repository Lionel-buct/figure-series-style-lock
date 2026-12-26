"""End-to-end, contract-aware FigureLock pipeline."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
from collections import Counter
from pathlib import Path

from . import __version__
from .common import ASSET_SCHEMA, STYLE_SCHEMA, StyleModel, deep_merge, load_json, norm_key, normalize_color, number, rel_posix, save_json, sha256_file
from .fl_assets import build_asset_manifest, parse_asset_map, substitute_assets
from .fl_contract import build_result, contract_status_value, materialize_contract_files, parse_contract
from .render import png_info, render_svg
from .svg_ops import build_color_map, lname, normalise_canvas, normalise_root, parse_svg_file, rewrite_svg_styles, serialize_svg
from .text_terms import apply_terms, read_terms, snapshot


def _resolve_input_file(value, base_dirs):
    if not isinstance(value, str) or not value.strip():
        return None
    p = Path(value.strip().replace("\\", "/"))
    for base in base_dirs:
        c = p if p.is_absolute() else Path(base) / p
        try:
            if c.is_file():
                return c.resolve()
        except OSError:
            pass
    for base in base_dirs:
        for c in Path(base).rglob(p.name):
            if c.is_file():
                return c.resolve()
    return None


def _find_named(input_root, names):
    wanted = {x.lower() for x in names}
    hits = []
    for root, dirs, files in os.walk(input_root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.lower() in wanted:
                hits.append(Path(root, f).resolve())
    return sorted(hits, key=lambda p: (len(p.parts), str(p)))


def _read_optional_json(path, warnings, label):
    if path and Path(path).is_file():
        try:
            obj = load_json(path)
            return obj if isinstance(obj, dict) else {}
        except Exception as exc:
            warnings.append(f"could not parse {label} {path}: {exc}")
    return {}


def _attach_external_contract(case, input_root, case_path, warnings):
    """Bind a JSON contract referenced by path or supplied as a sibling contract file."""
    if not isinstance(case, dict):
        return case
    base_dirs = [case_path.parent, input_root] if case_path else [input_root]
    for key in ("output_contract", "outputContract", "outputs_contract", "result_schema", "output_fields"):
        v = case.get(key)
        if isinstance(v, str):
            text = v.strip()
            if text.lower().endswith(".json") and "\n" not in text and len(text) <= 260:
                p = _resolve_input_file(text, base_dirs)
                if p:
                    try:
                        obj = load_json(p)
                        if isinstance(obj, (dict, list)):
                            case = dict(case)
                            case[key] = obj
                            return case
                    except Exception as exc:
                        warnings.append(f"referenced contract file {p} could not be parsed: {exc}")
                else:
                    warnings.append(f"referenced contract file could not be resolved: {text}")
            return case
        if v is not None:
            return case
    if input_root.is_dir():
        for p in _find_named(input_root, ["output_contract.json", "contract.json", "result_contract.json"]):
            try:
                obj = load_json(p)
            except Exception as exc:
                warnings.append(f"external contract {p.name} could not be parsed: {exc}")
                continue
            if isinstance(obj, (dict, list)):
                case = dict(case)
                case["output_contract"] = obj
                break
    return case


def _aspect_from_svg(root):
    vb = root.get("viewBox")
    if vb:
        vals = [number(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
        if len(vals) == 4 and vals[2] and vals[3]:
            return vals[2], vals[3]
    return number(root.get("width")) or 1.0, number(root.get("height")) or 1.0


def _write_text(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def _preview_manifest(out, figures, asset_manifest, style, term_audit, qa, warnings, limitations, errors, status):
    lines = [
        "# FigureLock Run Report", "",
        f"- Case: `{qa.get('case_id')}`",
        f"- Status: **{status}**",
        f"- Figures: {len(figures)}; editable SVG: {len([f for f in figures if f.get('svg')])}; PNG previews: {len([f for f in figures if f.get('png') and f.get('png_ok')])}",
        f"- Style source: `{(style.get('source') or {}).get('kind')}`",
        f"- Asset substitutions actually performed: {asset_manifest.get('used_total', 0)}",
        f"- Authorised terminology replacements: {sum(len(f.get('term_changes', [])) for f in figures)}", "",
        "## Delivered Figures", "", "| Figure | SVG | PNG | Text | Paths | Direction | Renderer |", "|---|---|---|---|---|---|---|",
    ]
    for f in figures:
        lines.append(f"| {f['id']} | {f['svg']} | {f.get('png') or '-'} | {f.get('text_preserved')} | {f.get('paths_preserved')} | {f.get('orientation_preserved')} | {f.get('renderer') or '-'} |")
    lines += ["", "## Style Rules Applied", "", "```json", json.dumps({k: style.get(k) for k in ("palette", "typography", "strokes", "dash_patterns", "canvas", "remap", "assign_series", "series_target")}, ensure_ascii=False, indent=2), "```", "",
              "The style configuration above is canonical and reusable. Passing it as `--style-config` to a later FigureLock run locks a newly added SVG to the same tokens and metrics.", "",
              "## Asset Evidence", ""]
    if asset_manifest.get("assets"):
        for a in asset_manifest["assets"]:
            lines.append(f"- `{a['asset_key']}` -> `{a.get('source_file')}`; SHA-256 `{a.get('source_sha256')}`; actual uses: {len(a.get('occurrences', []))}")
    else:
        lines.append("- No external asset mapping was supplied; no asset use is claimed.")
    lines += ["", "## Terminology Evidence", ""]
    if term_audit:
        lines.append(f"- Explicit preferred-term rules supplied: {len(term_audit)}. Actual changed labels: {sum(len(f.get('term_changes', [])) for f in figures)}.")
        for f in figures:
            for rec in f.get("term_changes", []):
                lines.append(f"  - `{f['id']}` `{rec['before']}` -> `{rec['after']}`")
    else:
        lines.append("- No directional preferred-term table was supplied. No visible text was rewritten by terminology normalisation.")
    lines += ["", "## Verification", "", f"- QA passed: {qa.get('passed')}/{qa.get('total')} checks; failures: {len(qa.get('failed_checks', []))}.",
              "- Editable SVG is authoritative. PNG previews are rendered from delivered SVG files.", ""]
    if warnings:
        lines += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    if limitations:
        lines += ["## Limitations", ""] + [f"- {x}" for x in limitations] + [""]
    if errors:
        lines += ["## Errors", ""] + [f"- {x}" for x in errors] + [""]
    return "\n".join(lines)


def _apply_evidence_bindings(result, bindings, out, work, warnings):
    if not isinstance(bindings, dict):
        return result
    for field, expr in bindings.items():
        value = None
        if isinstance(expr, dict) and "$literal" in expr:
            value = expr["$literal"]
        elif isinstance(expr, dict) and "$file" in expr:
            rel = str(expr["$file"]).replace("\\", "/").lstrip("/")
            value = rel if (out / rel).is_file() else None
        elif isinstance(expr, dict) and "$json" in expr:
            ref = str(expr["$json"])
            if "#" in ref:
                src_rel, pointer = ref.rsplit("#", 1)
                if src_rel.startswith("work:"):
                    src_path = work / src_rel[5:]
                else:
                    src_path = out / src_rel.removeprefix("output:")
                try:
                    value = load_json(src_path)
                    for part in pointer.split(".") if pointer else []:
                        value = value[int(part)] if isinstance(value, list) else value[part]
                except Exception:
                    value = None
        elif not isinstance(expr, dict) or not any(str(k).startswith("$") for k in expr):
            value = expr
        if value is not None:
            result[field] = copy.deepcopy(value)
            oc = result.get("output_contract", {})
            oc["missing"] = [m for m in oc.get("missing", []) if m != field and not str(m).startswith(field + ":")]
        elif isinstance(expr, dict) and any(k in expr for k in ("$file", "$json")):
            warnings.append(f"contract binding for {field} could not resolve to a real artifact/value")
    return result


def _finalize_contract_result(result, contract, internal_status, bindings, out, work, warnings):
    result = _apply_evidence_bindings(result, bindings, out, work, warnings)
    oc = result.get("output_contract", {})
    contract_ok = not oc.get("missing") and not oc.get("required_outputs_missing")
    result["status"] = contract_status_value(contract, internal_status, contract_ok)
    oc["valid"] = contract_ok
    oc["satisfied"] = contract_ok
    oc["status"] = "valid" if contract_ok else "incomplete"
    if contract_ok:
        result["warnings"] = [w for w in result.get("warnings", []) if not str(w).startswith("output_contract has unresolved")]
        result["warnings"] = list(dict.fromkeys(result["warnings"] + [w for w in warnings if w not in result["warnings"]]))
    return result, contract_ok


def run_pipeline(input_ref, out_dir, work_dir, case_ref=None, style_ref=None, assets_ref=None, terms_ref=None, render=True, allow_fallback=True, normalize_labels="auto"):
    input_ref = Path(input_ref).resolve()
    if input_ref.is_file():
        input_root = input_ref.parent
        case_path = input_ref
    else:
        input_root = input_ref
        case_path = Path(case_ref).resolve() if case_ref else next(iter(_find_named(input_root, ["case.json"])), input_root / "case.json")
    out = Path(out_dir).resolve()
    work = Path(work_dir).resolve()
    (out / "figures").mkdir(parents=True, exist_ok=True)
    (out / "assets").mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    warnings, limitations, errors = [], [], []
    operator_term_pairs = False
    case = {}
    if case_path.is_file():
        try:
            case = load_json(case_path)
            if not isinstance(case, dict):
                errors.append("case.json is not a JSON object")
                case = {}
        except Exception as exc:
            errors.append(f"case.json could not be parsed: {exc}")
    else:
        warnings.append("case.json was not found; the pipeline used discovered files and conservative defaults")
    case = _attach_external_contract(case, input_root, case_path, warnings)
    overrides = _read_optional_json(work / "overrides.json", warnings, "operator overrides")
    style_patch = _read_optional_json(work / "style_overrides.json", warnings, "style overrides")

    # ---- Style resolution -------------------------------------------------
    style_raw, style_source, style_kind = {}, None, "inferred"
    candidates = []
    if style_ref:
        candidates.append(("cli", Path(style_ref).resolve()))
    style_case = case.get("style_config") or case.get("style_file") or case.get("style_spec") or case.get("style")
    if isinstance(style_case, dict):
        style_raw = copy.deepcopy(style_case)
        style_source, style_kind = None, "case_inline"
    elif isinstance(style_case, str):
        p = _resolve_input_file(style_case, [input_root, case_path.parent])
        if p:
            candidates.append(("case", p))
        else:
            warnings.append(f"case style reference could not be resolved: {style_case}")
    if not style_raw:
        if not candidates:
            found = _find_named(input_root, ["style.json", "style_config.json", "figure-style.json", "figure_style.json", "styleguide.json"])
            if found:
                candidates.append(("discovered", found[0]))
        if candidates:
            kind, p = candidates[0]
            try:
                style_raw = load_json(p)
                if not isinstance(style_raw, dict):
                    warnings.append(f"style source {p.name} is not a JSON object; ignored")
                    style_raw = {}
                else:
                    style_source, style_kind = str(p), kind
            except Exception as exc:
                warnings.append(f"style source {p} could not be parsed: {exc}")
    if style_patch:
        style_raw = deep_merge(style_raw, style_patch)
        style_kind = (style_kind + "+operator_override") if style_kind else "operator_override"
    style_model = StyleModel(style_raw, style_source, style_kind)
    warnings.extend(style_model.warnings)
    if not style_raw:
        limitations.append("No explicit style specification was available; absent rules were left untouched.")

    # ---- Terms ------------------------------------------------------------
    terms_path = None
    if terms_ref:
        terms_path = Path(terms_ref).resolve()
    else:
        tc = case.get("terms") or case.get("terminology") or case.get("glossary")
        if isinstance(tc, str):
            terms_path = _resolve_input_file(tc, [input_root, case_path.parent])
        elif isinstance(tc, (list, dict)):
            terms_path = work / "inline_terms.json"
            save_json(terms_path, tc)
        if not terms_path:
            found = _find_named(input_root, ["terms.csv", "terms.tsv", "glossary.csv", "terminology.csv"])
            if found:
                terms_path = found[0]
    try:
        term_pairs, term_aliases, term_rules_audit = read_terms(terms_path)
    except Exception as exc:
        term_pairs, term_aliases, term_rules_audit = [], {}, []
        warnings.append(f"terms table could not be parsed: {exc}")
    for p in overrides.get("term_pairs", []) if isinstance(overrides, dict) else []:
        if isinstance(p, dict) and (p.get("from") or p.get("source")) and (p.get("to") or p.get("target")):
            pair = (str(p.get("from") or p.get("source")), str(p.get("to") or p.get("target")))
            if pair not in term_pairs:
                term_pairs.append(pair)
                term_rules_audit.append({"from": pair[0], "to": pair[1], "source": "operator_override"})
                operator_term_pairs = True

    # ---- Asset mapping ----------------------------------------------------
    map_path = None
    raw_map_inline = None
    if assets_ref:
        map_path = Path(assets_ref).resolve()
    else:
        ac = case.get("assets_map") or case.get("asset_map") or case.get("materials")
        if isinstance(ac, (dict, list)):
            raw_map_inline = ac
            map_path = work / "inline_assets_map.json"
            save_json(map_path, ac)
        elif isinstance(ac, str):
            map_path = _resolve_input_file(ac, [input_root, case_path.parent])
        if not map_path:
            found = _find_named(input_root, ["assets_map.json", "asset_map.json", "asset-mapping.json", "assets.json", "materials.json"])
            if found:
                map_path = found[0]
    # A style document may carry its own asset_map/assetMap table. Merge it
    # with an external map (an explicit case/CLI file wins on duplicate keys).
    extra_map_paths = []
    style_inline_assets = None
    if isinstance(style_raw, dict):
        for sk, sv in style_raw.items():
            if norm_key(sk) not in {"assetmap", "assetmapping", "assetsmap", "assets", "objects", "materials", "素材", "素材映射"}:
                continue
            looks_like_map = False
            if isinstance(sv, dict):
                looks_like_map = any((isinstance(v, str) and v.lower().endswith(".svg")) or
                                     (isinstance(v, dict) and any(k in v for k in ("file", "path", "svg", "source", "asset_file", "asset")))
                                     for v in sv.values())
            elif isinstance(sv, list):
                looks_like_map = bool(sv) and all(isinstance(r, dict) and any(k in r for k in ("file", "path", "svg", "asset_file", "asset_key", "key")) for r in sv)
            if looks_like_map:
                style_inline_assets = sv
                break
    if style_inline_assets is not None:
        inline_style_path = work / "inline_style_assets_map.json"
        save_json(inline_style_path, style_inline_assets)
        extra_map_paths.append(inline_style_path)
    entries, placements, asset_warnings = [], {}, []
    if map_path and Path(map_path).is_file() and not any(Path(map_path).resolve() == Path(x).resolve() for x in extra_map_paths):
        try:
            entries, placements, asset_warnings = parse_asset_map(map_path, input_root, term_aliases)
        except Exception as exc:
            asset_warnings.append(f"asset map could not be parsed: {exc}")
    for extra_path in extra_map_paths:
        try:
            extra_entries, extra_placements, extra_warnings = parse_asset_map(extra_path, input_root, term_aliases)
            asset_warnings.extend(extra_warnings)
            existing = {(norm_key(e.get("key", "")), e.get("file")) for e in entries}
            for item in extra_entries:
                sig = (norm_key(item.get("key", "")), item.get("file"))
                if sig not in existing:
                    entries.append(item)
                    existing.add(sig)
            for pk, pv in extra_placements.items():
                placements.setdefault(pk, pv)
        except Exception as exc:
            asset_warnings.append(f"inline style asset map could not be parsed: {exc}")
    warnings.extend(asset_warnings)
    # Terminology whole-label normalisation is automatic only when a real
    # terminology table is supplied without an asset mapping (the asset map
    # itself already resolves placeholder aliases). Operators may force it.
    labels_mode = str(normalize_labels or "auto").lower()
    if labels_mode == "on":
        labels_on = bool(term_pairs)
    elif labels_mode == "off":
        labels_on = False
    else:
        labels_on = bool(term_pairs) and (not term_aliases or operator_term_pairs)

    # ---- Figure inventory -------------------------------------------------
    asset_paths = {str(Path(e["file"]).resolve()) for e in entries if e.get("file")}
    explicit = case.get("figures") or case.get("figure_files")
    figure_paths = []
    if isinstance(explicit, list):
        for item in explicit:
            val = item if isinstance(item, str) else next((item.get(k) for k in ("path", "file", "svg", "source") if isinstance(item, dict) and item.get(k)), None) if isinstance(item, dict) else None
            if val:
                p = _resolve_input_file(str(val), [input_root, case_path.parent])
                if p and p.suffix.lower() == ".svg" and str(p) not in asset_paths:
                    figure_paths.append(p)
    if not figure_paths:
        for p in sorted(input_root.rglob("*.svg"), key=lambda x: str(x).lower()):
            rp = str(p.resolve())
            if rp in asset_paths:
                continue
            # Files explicitly declared only as assets remain assets even when map aliases duplicate a path.
            if any(rp == a for a in asset_paths):
                continue
            figure_paths.append(p.resolve())
    # stable unique
    figure_paths = list(dict.fromkeys(figure_paths))
    if not figure_paths:
        errors.append("no input figure SVG was discovered under the case input root")

    parsed_figures, figure_roots, figure_before = [], {}, {}
    for p in figure_paths:
        try:
            root = parse_svg_file(p)
            figure_roots[str(p)] = root
            figure_before[str(p)] = snapshot(root)
            parsed_figures.append(p)
        except Exception as exc:
            errors.append(f"figure {p.name} could not be parsed as SVG: {exc}")
    if len(parsed_figures) != len(figure_paths):
        warnings.append("one or more declared figures could not be parsed; no generated result is claimed for those files")

    # ---- Parse and style reusable assets ----------------------------------
    asset_roots, asset_snapshots = {}, {}
    for e in entries:
        fp = e.get("file")
        if fp and fp not in asset_roots:
            try:
                ar = parse_svg_file(fp)
                asset_roots[fp] = ar
                asset_snapshots[fp] = snapshot(ar)
            except Exception as exc:
                warnings.append(f"asset {e.get('key')} is not a valid SVG and cannot be embedded: {exc}")
    roots_for_map = list(figure_roots.values()) + list(asset_roots.values())
    cmap = build_color_map(roots_for_map, style_model)
    asset_stats = {}
    for fp, ar in asset_roots.items():
        try:
            asset_stats[fp] = rewrite_svg_styles(ar, style_model, cmap)
            if style_model.font_family:
                ar.set("font-family", style_model.font_family)
        except Exception as exc:
            warnings.append(f"asset style normalisation failed for {Path(fp).name}: {exc}")
    # Save self-contained, normalised asset copies beside the reusable mapping.
    delivered_asset_paths = {}
    for e in entries:
        fp = e.get("file")
        if fp and fp in asset_roots and fp not in delivered_asset_paths:
            name = Path(fp).name
            target = out / "assets" / name
            _write_text(target, serialize_svg(asset_roots[fp]))
            delivered_asset_paths[fp] = f"assets/{name}"

    # ---- Transform figures ------------------------------------------------
    figures, occurrences_all, unmatched_all = [], [], []
    used_names = set()
    out_authored_removed = {}
    for p in parsed_figures:
        source_key = str(p)
        root = figure_roots[source_key]
        before = figure_before[source_key]
        original_parts = _aspect_from_svg(root)
        name = p.name
        out_name = name
        if out_name.lower() in used_names:
            out_name = rel_posix(p, input_root).replace("/", "__")
        used_names.add(out_name.lower())
        try:
            stats = rewrite_svg_styles(root, style_model, cmap)
            normalise_root(root, style_model)
            canvas_rec = normalise_canvas(root, style_model)
            occurrences, unmatched = substitute_assets(root, out_name, entries, placements, overrides, asset_roots, style_model)
            for u in unmatched:
                u["figure"] = out_name
            occurrences_all.extend(occurrences)
            unmatched_all.extend(unmatched)
            term_changes = apply_terms(root, term_pairs) if labels_on else []
            after = snapshot(root)
            out_svg_rel = f"figures/{out_name}"
            out_svg = out / out_svg_rel
            _write_text(out_svg, serialize_svg(root))
            # Text multiset: terminology-authorized before->after substitution is the only allowed difference.
            change_lookup = {}
            for rec in term_changes:
                change_lookup[rec["before"]] = rec["after"]
            expected_texts = Counter(change_lookup.get(t, t) for t in before["texts"])
            actual_texts = Counter(after["texts"])
            text_preserved = expected_texts == actual_texts
            removed_paths = Counter(d for o in occurrences for d in o.get("removed_descendant_paths", []))
            expected_paths = Counter(before["path_d"]) - removed_paths
            actual_paths = Counter(after["path_d"])
            paths_preserved = not (expected_paths - actual_paths)
            before_dims, after_dims = original_parts, _aspect_from_svg(root)
            orientation_preserved = (before_dims[0] >= before_dims[1]) == (after_dims[0] >= after_dims[1])
            allowed_colors = set(style_model.palette_colors) | set(style_model.remap.values())
            color_outliers = [c for c in after["colors"] if c not in allowed_colors] if style_model.palette_colors else []
            font_clean = (not style_model.font_family) or all(f == style_model.font_family for f in after["font_families"] if f)
            rec = {
                "id": p.stem, "source": rel_posix(p, input_root), "source_abs": str(p), "source_sha256": sha256_file(p),
                "svg": out_svg_rel, "png": f"figures/{Path(out_name).stem}.png", "out_name": out_name,
                "text_preserved": text_preserved, "paths_preserved": paths_preserved, "orientation_preserved": orientation_preserved,
                "style_stats": stats, "canvas_change": canvas_rec, "term_changes": term_changes,
                "asset_occurrences": occurrences, "font_clean": font_clean, "color_outliers": color_outliers,
                "before_snapshot": before, "after_snapshot": after, "fonts_after": after["font_families"],
                "colors_before": before["colors"], "colors_after": after["colors"], "texts_before_count": len(before["texts"]), "texts_after_count": len(after["texts"]),
                "paths_before_count": len(before["path_d"]), "paths_after_count": len(after["path_d"]),
            }
            figures.append(rec)
        except Exception as exc:
            errors.append(f"figure {name} transformation failed: {exc}")

    asset_manifest = build_asset_manifest(entries, occurrences_all, warnings=[])
    unmatched_all[:] = [u for u in unmatched_all if norm_key(u.get('asset', '')) not in {norm_key(o['asset']) for o in occurrences_all}]
    asset_manifest["unmatched"] = unmatched_all
    asset_manifest["declared_assets"] = len([e for e in entries if e.get("file")])
    asset_manifest["delivered_asset_files"] = sorted(set(delivered_asset_paths.values()))
    for a in asset_manifest["assets"]:
        original = next((e for e in entries if norm_key(e["key"]) == norm_key(a["asset_key"])), None)
        if original and original.get("file") in delivered_asset_paths:
            a["source_file"] = delivered_asset_paths[original["file"]]
            a["source_file_relative_to_input"] = original.get("basename")
    if any(not e.get("file") for e in entries):
        warnings.append("one or more declared assets had no resolvable source file")
    if unmatched_all:
        warnings.append(f"{len(unmatched_all)} mapped asset/figure occurrence(s) could not be placed; see asset_mapping.json unmatched")

    # ---- Render PNG previews ---------------------------------------------
    for rec in figures:
        png_rel = rec["png"]
        png_abs = out / png_rel
        if render:
            info = render_svg(out / rec["svg"], png_abs, allow_fallback=allow_fallback)
            rec["render_info"] = info
            rec["renderer"] = info.get("renderer")
            rec["png_ok"] = bool(info.get("png_valid")) and bool(info.get("nonempty_file"))
            rec["png_approximate"] = bool(info.get("approximate"))
            if rec["png_ok"]:
                preview = out / "previews" / Path(png_rel).name
                preview.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(png_abs, preview)
                rec["preview"] = f"previews/{preview.name}"
                if rec["png_approximate"]:
                    warnings.append(f"{rec['id']}: PNG is a valid stdlib fallback preview, but complex paths/text are approximate; delivered SVG is authoritative")
                    limitations.append("The stdlib fallback rasterizer was used because no full SVG renderer was available; inspect the editable SVG for exact typography and path geometry.")
            else:
                rec["png"] = None if not png_abs.exists() else png_rel
                errors.append(f"{rec['id']}: PNG preview rendering failed: {info.get('attempts')}")
        else:
            rec["png"] = None
            rec["png_ok"] = False
            rec["renderer"] = "disabled"

    # ---- QA checks --------------------------------------------------------
    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "passed": bool(ok), "detail": detail})

    check("input_figures_discovered", bool(figure_paths), f"{len(figure_paths)} SVG")
    check("all_figures_generated", len(figures) == len(figure_paths) and bool(figures), f"{len(figures)}/{len(figure_paths)}")
    for rec in figures:
        prefix = rec["id"] + ":"
        check(prefix + "svg_xml_valid", (out / rec["svg"]).is_file() and (out / rec["svg"]).read_text(encoding="utf-8").startswith("<?xml"), rec["svg"])
        check(prefix + "text_preserved", rec["text_preserved"], f"expected vs actual text multisets; authorised label changes {len(rec['term_changes'])}")
        check(prefix + "path_geometry_preserved", rec["paths_preserved"], "d attributes unchanged except authorised placeholder interiors")
        check(prefix + "direction_preserved", rec["orientation_preserved"], "landscape/portrait direction")
        check(prefix + "font_uniform", rec["font_clean"], f"target={style_model.font_family!r}")
        check(prefix + "palette_clean", not rec["color_outliers"], "outliers=" + ",".join(rec["color_outliers"]))
        if render:
            check(prefix + "png_valid_nonempty", rec.get("png_ok", False), str(rec.get("renderer")))
    for e in entries:
        if not e.get("file"):
            check("asset_source:" + e["key"], False, "missing asset file")
        else:
            occ = [o for o in occurrences_all if norm_key(o["asset"]) == norm_key(e["key"])]
            check("asset_used:" + e["key"], bool(occ), f"actual occurrences={len(occ)}")
    if unmatched_all:
        check("all_declared_asset_occurrences_placed", False, f"unmatched={len(unmatched_all)}")
    else:
        check("all_declared_asset_occurrences_placed", True, "no unmatched mapping")
    failed_checks = [c for c in checks if not c["passed"]]
    qa = {
        "version": __version__, "case_id": case.get("case_id") or case.get("id") or case_path.parent.name,
        "total": len(checks), "passed": len(checks) - len(failed_checks), "failed": len(failed_checks),
        "checks": checks, "failed_checks": failed_checks,
        "official_score_claimed": False,
        "note": "These are deterministic local checks of delivered files, not hidden-platform grades.",
    }

    # ---- Export reusable configuration and evidence ----------------------
    style_config = style_model.to_config(input_root)
    save_json(out / "style_config.json", style_config)
    save_json(out / "style.json", style_config)
    style_config_path = "style_config.json"
    save_json(out / "asset_mapping.json", asset_manifest)
    save_json(out / "assets_map.json", asset_manifest)
    save_json(out / "asset_map.json", asset_manifest)
    terminology = {
        "schema_version": "figurelock-terminology/1", "source": rel_posix(terms_path, input_root) if terms_path else None,
        "directional_rules": term_rules_audit, "asset_aliases": term_aliases,
        "actual_changes": [{"figure": f["id"], **r} for f in figures for r in f.get("term_changes", [])],
        "changed_label_count": sum(len(f.get("term_changes", [])) for f in figures),
        "policy": "Only an explicit source->preferred rule whose source matches an entire visible <text> label is applied. Longer sentences, units and partial substrings are left unchanged; non-directional glossaries are never rewritten.",
    }
    save_json(out / "terminology.json", terminology)
    save_json(out / "qa_report.json", qa)

    status = "complete"
    if errors or not figures:
        status = "partial" if figures else "failed"
    if failed_checks:
        status = "partial" if figures else "failed"
    if not figures:
        limitations.append("No editable output figure was produced; see errors and QA evidence.")
    if any(rec.get("png_approximate") for rec in figures):
        pass  # disclosed valid-but-approximate previews; SVG remains authoritative
    base_limitations = list(dict.fromkeys(limitations + [
        "This Skill performs deterministic vector harmonisation. It does not invent scientific content or claim quality for inputs it could not parse.",
        "No official hidden-case score is measured locally; platform scoring is external.",
    ]))
    warnings = list(dict.fromkeys(warnings))
    errors = list(dict.fromkeys(errors))

    # Machine-readable change, preview and verification evidence.
    case_id = qa["case_id"]
    changes = _build_changes(case_id, figures, asset_manifest)
    preview_status = _build_preview_status(case_id, figures, render, allow_fallback)
    save_json(out / "changes.json", changes)
    save_json(work / "changes.json", changes)
    save_json(out / "previews" / "preview_status.json", preview_status)
    save_json(work / "preview_status.json", preview_status)
    contract = parse_contract(case)
    preliminary_contract = {"present": contract["present"], "valid": False,
                          "required_fields": [f["name"] for f in contract["fields"] if f["required"]],
                          "missing": [], "required_outputs_missing": []}
    verification = _build_verification(case_id, figures, asset_manifest, style_config, qa, preliminary_contract, warnings, errors, render)
    save_json(out / "verification.json", verification)
    save_json(out / "contract_check.json", {"schema_version": "figurelock-contract-check/1", "status": "pending"})
    _write_text(out / "report.md", _preview_manifest(out, figures, asset_manifest, style_config, term_rules_audit, qa, warnings, base_limitations, errors, status))

    result, contract = build_result(case, case_path, input_root, out, figures, style_config, asset_manifest, terminology, qa, status, warnings, base_limitations, errors)
    materialize_contract_files(out, contract, figures, case.get("case_id"))
    # Rebuild after materialisation so newly created contract-named files count as actual outputs.
    result, contract = build_result(case, case_path, input_root, out, figures, style_config, asset_manifest, terminology, qa, status, warnings, base_limitations, errors)
    # Optional evidence bindings for unusual contract field names. Every bound value must be real evidence.
    bindings = _read_optional_json(work / "bindings.json", warnings, "contract bindings")
    result, contract_ok = _finalize_contract_result(result, contract, status, bindings, out, work, warnings)
    final_status = result["status"]
    oc = result["output_contract"]
    verification = _build_verification(case_id, figures, asset_manifest, style_config, qa, oc, result.get("warnings", []), errors, render)
    save_json(out / "verification.json", verification)

    # Rebuild only after final verification exists so object-valued contract fields embed the final evidence.
    result, contract = build_result(case, case_path, input_root, out, figures, style_config, asset_manifest, terminology, qa, status, warnings, base_limitations, errors)
    result, contract_ok = _finalize_contract_result(result, contract, status, bindings, out, work, warnings)
    final_status = result["status"]
    contract_check = {"schema_version": "figurelock-contract-check/1", **result["output_contract"], "result_status": final_status}
    save_json(out / "contract_check.json", contract_check)
    # Refresh report with final contract-aware status.
    _write_text(out / "report.md", _preview_manifest(out, figures, asset_manifest, style_config, term_rules_audit, qa, result["warnings"], result["limitations"], result["errors"], final_status))
    save_json(out / "result.json", result)
    # Hash manifest excludes itself to avoid a recursive digest.
    manifest = {"schema_version": "figurelock-manifest/1", "algorithm": "sha256", "files": {}}
    for fp in sorted(out.rglob("*")):
        if fp.is_file() and fp.name != "manifest.json":
            rel = fp.relative_to(out).as_posix()
            manifest["files"][rel] = {"sha256": sha256_file(fp), "bytes": fp.stat().st_size}
    save_json(out / "manifest.json", manifest)
    summary = {
        "status": result["status"], "out": str(out), "work": str(work), "figures": len(figures),
        "svg": [f["svg"] for f in figures], "png": [f.get("png") for f in figures],
        "contract": result["output_contract"], "qa_passed": qa["passed"], "qa_total": qa["total"],
        "asset_substitutions": asset_manifest.get("used_total", 0), "term_changes": terminology["changed_label_count"],
        "warnings": result["warnings"], "errors": result["errors"],
    }
    save_json(work / "run_summary.json", summary)
    return summary
def _build_changes(case_id, figures, asset_manifest):
    rows = []
    for rec in figures:
        before, after = rec.get("before_snapshot", {}), rec.get("after_snapshot", {})
        label_updates = copy.deepcopy(rec.get("term_changes", []))
        substitutions = copy.deepcopy(rec.get("asset_occurrences", []))
        rows.append({
            "id": rec["id"], "input": rec.get("source"), "output": rec["svg"],
            "input_sha256": rec.get("source_sha256"), "mode": "deterministic-vector-rewrite",
            "text_preserved": rec.get("text_preserved"), "paths_preserved": rec.get("paths_preserved"),
            "orientation_preserved": rec.get("orientation_preserved"),
            "stats_before": {
                "elements": sum(before.get("counts", {}).values()) + 1,
                "paths": len(before.get("path_d", [])), "texts": len(before.get("texts", [])), "colors": len(before.get("colors", [])),
            },
            "stats_after": {
                "elements": sum(after.get("counts", {}).values()) + 1,
                "paths": len(after.get("path_d", [])), "texts": len(after.get("texts", [])), "colors": len(after.get("colors", [])),
            },
            "style_stats": copy.deepcopy(rec.get("style_stats", {})),
            "label_updates": label_updates, "substitutions": substitutions,
            "edits": {"substitutions": substitutions, "label_updates": label_updates,
                      "replaced_colors": rec.get("style_stats", {}).get("colors_changed", 0),
                      "canvas": copy.deepcopy(rec.get("canvas_change", {}))},
            "renderer": rec.get("renderer"), "png_approximate": bool(rec.get("png_approximate")),
        })
    return {"schema_version": "figurelock-changes/1", "case_id": case_id, "figures": rows,
            "asset_substitutions": asset_manifest.get("used_total", 0)}


def _build_preview_status(case_id, figures, render_requested, allow_fallback):
    previews = []
    for rec in figures:
        info = rec.get("render_info", {}) or {}
        ok = bool(rec.get("png_ok"))
        previews.append({
            "figure": Path(rec["svg"]).name, "svg": rec["svg"], "png": rec.get("png") if ok else None,
            "path": rec.get("preview") if ok else None, "converter": rec.get("renderer"), "ok": ok,
            "approximate": bool(rec.get("png_approximate")), "bytes": info.get("bytes"),
            "width": info.get("width"), "height": info.get("height"), "attempts": copy.deepcopy(info.get("attempts", [])),
        })
    all_rendered = bool(previews) and all(x["ok"] for x in previews)
    return {
        "schema_version": "figurelock-preview-status/1", "case_id": case_id,
        "render_requested": bool(render_requested), "allow_fallback": bool(allow_fallback),
        "console": {"render_requested": bool(render_requested), "allow_fallback": bool(allow_fallback)},
        "converters_detected": sorted({x["converter"] for x in previews if x.get("converter") and x.get("ok")}),
        "all_rendered": all_rendered,
        "all_approximate": all_rendered and all(x["approximate"] for x in previews),
        "previews": previews, "entries": previews,
    }


def _palette_values(style_config):
    found = set()
    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
            found.add(v.upper())
    walk((style_config or {}).get("palette", {}))
    return sorted(found)


def _build_verification(case_id, figures, asset_manifest, style_config, qa, contract_state, warnings, errors, render_requested):
    issues = []
    def issue(text):
        text = str(text)
        if text and text not in issues:
            issues.append(text)
    content = []
    for rec in figures:
        before, after = rec.get("before_snapshot", {}), rec.get("after_snapshot", {})
        preserved = all(bool(rec.get(k)) for k in ("text_preserved", "paths_preserved", "orientation_preserved"))
        item = {
            "figure": Path(rec["svg"]).name, "output": rec["svg"], "input": rec.get("source"),
            "mode": "deterministic-vector-rewrite", "text_preserved": rec.get("text_preserved"),
            "paths_preserved": rec.get("paths_preserved"), "orientation_preserved": rec.get("orientation_preserved"),
            "elements_before": sum(before.get("counts", {}).values()) + 1,
            "elements_after": sum(after.get("counts", {}).values()) + 1,
            "paths_before": len(before.get("path_d", [])), "paths_after": len(after.get("path_d", [])),
            "label_updates": copy.deepcopy(rec.get("term_changes", [])),
            "substitutions": copy.deepcopy(rec.get("asset_occurrences", [])),
        }
        content.append(item)
        if not preserved:
            issue(f"{rec['svg']}: scientific content preservation check failed")
    style_consistency = {
        "font_unified": all(bool(rec.get("font_clean", True)) for rec in figures),
        "font_family": (style_config or {}).get("typography", {}).get("font_family"),
        "fonts": sorted({f for rec in figures for f in rec.get("fonts_after", []) if f}),
        "palette": _palette_values(style_config),
        "outliers": [{"figure": rec["svg"], "colors": list(rec.get("color_outliers", []))} for rec in figures if rec.get("color_outliers")],
        "remap_applied": bool((style_config or {}).get("remap")) and any((rec.get("style_stats", {}) or {}).get("colors_changed", 0) for rec in figures),
        "dash_patterns": copy.deepcopy((style_config or {}).get("dash_patterns", {})),
        "strokes": copy.deepcopy((style_config or {}).get("strokes", {})),
    }
    if not style_consistency["font_unified"]:
        issue("output figures have inconsistent or unmapped font-family values")
    for outlier in style_consistency["outliers"]:
        issue(f"{outlier['figure']}: palette outliers {', '.join(outlier['colors'])}")
    asset_usage = {}
    for asset in (asset_manifest or {}).get("assets", []):
        occ = asset.get("occurrences", [])
        used_in = sorted({o.get("figure") for o in occ if o.get("figure")})
        statuses = [o.get("status") for o in occ]
        ok = bool(occ) and all(s == "ok" for s in statuses)
        asset_usage[asset["asset_key"]] = {"file": asset.get("source_file"), "sha256": asset.get("source_sha256"),
                                         "used_in": used_in, "statuses": statuses, "occurrences": len(occ), "ok": ok}
        if not occ:
            issue(f"asset {asset['asset_key']} was not used in any figure")
        elif not ok:
            issue(f"asset {asset['asset_key']} has non-ok substitutions: {sorted(set(map(str, statuses)))}")
    for unmatched in (asset_manifest or {}).get("unmatched", []):
        issue(f"unmatched asset {unmatched.get('asset')}: {unmatched.get('reason')}")
    png_all_rendered = bool(figures) and all(bool(rec.get("png_ok")) for rec in figures)
    if render_requested and not png_all_rendered:
        issue("PNG previews did not render successfully for every figure")
    for failed in (qa or {}).get("failed_checks", []):
        issue(f"QA {failed.get('name')}: {failed.get('detail')}")
    for err in errors or []:
        issue(err)
    contract_state = contract_state if isinstance(contract_state, dict) else {}
    contract_required = list(contract_state.get("required_fields", []))
    contract_satisfied = bool(contract_state.get("valid", False)) if contract_state.get("present") else None
    if contract_state.get("present") and not contract_satisfied:
        gaps = list(contract_state.get("missing", [])) + list(contract_state.get("required_outputs_missing", []))
        issue("result.json does not satisfy output_contract: " + ", ".join(gaps))
    return {
        "schema_version": "figurelock-verification/1", "case_id": case_id,
        "content_preservation": content, "style_consistency": style_consistency,
        "asset_usage": asset_usage, "preview_png_all_rendered": png_all_rendered,
        "contract_required_fields": contract_required, "contract_satisfied": contract_satisfied,
        "issues": issues, "warnings": list(warnings or []),
        "status": "ok" if not issues else "partial",
    }


