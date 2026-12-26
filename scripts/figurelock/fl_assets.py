"""Reusable SVG asset mapping, placeholder matching and proportion-preserving placement."""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .common import number, sha256_file
from .svg_ops import SVG, children, lname, parent_map, parse_svg_file, signals


def _nk(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _find_file(value, map_path, input_root):
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip().replace("\\", "/")
    p = Path(raw)
    candidates = []
    if p.is_absolute():
        candidates.append(p)
    else:
        candidates.extend([Path(map_path).parent / p, Path(input_root) / p])
    for base in (Path(map_path).parent, Path(input_root)):
        candidates.extend(base.rglob(p.name))
    for c in candidates:
        try:
            if c.is_file():
                return c.resolve()
        except OSError:
            pass
    return None


def _spec_parts(key, spec, term_aliases):
    aliases, stages, file_value, placements = [], [], None, {}
    if isinstance(spec, str):
        file_value = spec
    elif isinstance(spec, dict):
        for k in ("file", "path", "source", "svg", "asset_file", "assetFile", "src", "url"):
            if isinstance(spec.get(k), str) and spec[k].strip():
                file_value = spec[k]
                break
        if file_value is None:
            for k in ("asset", "asset_id", "assetId", "id", "ref"):
                if isinstance(spec.get(k), str) and spec[k].strip():
                    file_value = spec[k]
                    break
        for k in ("aliases", "alias", "synonyms", "stages", "stage", "object", "object_type", "label", "labels", "names"):
            v = spec.get(k)
            if isinstance(v, str):
                aliases.extend([v])
            elif isinstance(v, list):
                aliases.extend(str(x) for x in v)
            if "stage" in k.lower():
                stages.extend(aliases[-len(v):] if isinstance(v, list) else [str(v)])
        pl = spec.get("placements") or spec.get("placement")
        if isinstance(pl, dict):
            placements.update(pl)
    aliases.extend([key, str(key).replace("_", " "), str(key).replace("-", " ")])
    aliases.extend(stages)
    for k, vals in term_aliases.items():
        if _nk(k) == _nk(key):
            aliases.extend(vals)
    # de-duplicate, preserving order
    aliases = list(dict.fromkeys(a.strip() for a in aliases if str(a).strip()))
    return file_value, aliases, stages, placements


def parse_asset_map(path, input_root, term_aliases=None):
    from .common import load_json
    term_aliases = term_aliases or {}
    raw = load_json(path)
    warnings = []
    records = []
    placements = {}

    def add(key, spec):
        file_value, aliases, stages, pl = _spec_parts(key, spec, term_aliases)
        resolved = _find_file(file_value, path, input_root) if file_value else None
        if not resolved and file_value:
            # Sometimes the value is an asset id and a sibling SVG carries that stem.
            resolved = _find_file(str(file_value).rsplit(".", 1)[0] + ".svg", path, input_root)
        if not resolved:
            # A key itself often equals the asset file stem.
            resolved = _find_file(str(key) + ".svg", path, input_root)
        if not resolved:
            warnings.append(f"asset mapping '{key}' could not be resolved to an existing SVG file: {file_value!r}")
        else:
            aliases.extend([resolved.stem, resolved.name])
            aliases = list(dict.fromkeys(aliases))
        rec = {"key": str(key), "file": str(resolved) if resolved else None, "basename": resolved.name if resolved else None,
               "sha256": sha256_file(resolved) if resolved else None, "aliases": aliases, "stages": stages, "raw_ref": file_value}
        records.append(rec)
        for fig, mapping in pl.items():
            if isinstance(mapping, dict):
                for k, tr in mapping.items():
                    if _nk(k) == _nk(key):
                        placements[(_nk(Path(str(fig)).name), _nk(key))] = str(tr)
            elif isinstance(mapping, str):
                placements[(_nk(Path(str(fig)).name), _nk(key))] = str(pl[fig])
        # Alternative layout: {transform: {figure: {key: transform}}}.
        if isinstance(pl, dict):
            for fig, mapping in pl.items():
                if isinstance(mapping, dict):
                    for k, tr in mapping.items():
                        if _nk(k) == _nk(key):
                            placements[(_nk(Path(str(fig)).name), _nk(key))] = str(tr)

    if isinstance(raw, list):
        for row in raw:
            if not isinstance(row, dict):
                continue
            key = next((row.get(k) for k in ("asset_key", "assetKey", "key", "id", "object_id", "stage", "name") if row.get(k)), None)
            if key:
                add(str(key), row)
            elif row.get("asset_file") or row.get("file"):
                add(Path(str(row.get("asset_file") or row.get("file"))).stem, row)
    elif isinstance(raw, dict):
        for wrapper in ("mappings", "assets_map", "asset_map", "assetMap", "assets", "objects", "materials", "stage_to_asset", "stageToAsset", "registry", "entries"):
            if wrapper not in raw:
                continue
            block = raw[wrapper]
            if isinstance(block, dict):
                for k, v in block.items():
                    if not str(k).startswith("_") and k not in {"schema", "schema_version", "version", "notice", "description", "usage", "placements", "placement"}:
                        if isinstance(v, dict) and not any(z in v for z in ("file", "path", "source", "svg", "asset_file", "asset", "asset_id")):
                            # A figure -> stage -> asset nested table. Register each distinct asset reference.
                            for subk, subv in v.items():
                                add(str(subk), subv)
                        else:
                            add(str(k), v)
            elif isinstance(block, list):
                for row in block:
                    if isinstance(row, dict):
                        key = next((row.get(k) for k in ("asset_key", "assetKey", "key", "id", "stage", "name") if row.get(k)), None)
                        if key:
                            add(str(key), row)
            if isinstance(raw.get("placements"), dict) and wrapper in {"mappings", "assets", "objects"}:
                pass
        if not records:
            # Simple top-level key -> filename representation.
            for k, v in raw.items():
                if k in {"schema", "schema_version", "version", "notice", "description", "usage", "placements", "placement", "metadata"}:
                    continue
                if isinstance(v, str) and v.lower().endswith(".svg"):
                    add(str(k), v)
        placements.update(_placements_from_raw(raw))
    # Merge duplicate keys pointing to the same asset.
    merged = {}
    for rec in records:
        mk = (_nk(rec["key"]), rec["file"])
        if mk in merged:
            merged[mk]["aliases"] = list(dict.fromkeys(merged[mk]["aliases"] + rec["aliases"]))
            merged[mk]["stages"] = list(dict.fromkeys(merged[mk]["stages"] + rec["stages"]))
        else:
            merged[mk] = rec
    return list(merged.values()), placements, warnings


def _placements_from_raw(raw):
    out = {}
    block = raw.get("placements") if isinstance(raw, dict) else None
    if not isinstance(block, dict):
        return out
    # Either placements[figure][key] = transform or placements[key][figure] = transform.
    for outer, inner in block.items():
        if isinstance(inner, str):
            out[(_nk(Path(str(outer)).name), "*")] = inner
            continue
        if not isinstance(inner, dict):
            continue
        for k, v in inner.items():
            if isinstance(v, str):
                if v.strip().lower().startswith(("translate", "scale", "matrix", "rotate", "skew")):
                    out[(_nk(Path(str(outer)).name), _nk(k))] = v
                else:
                    out[(_nk(Path(str(k)).name), _nk(outer))] = v
    return out


def _direct_visible_text(el):
    return any(lname(d.tag) == "text" and "".join(d.itertext()).strip() for d in el.iter())


def _selector_match(el, selector):
    """Small deliberate selector subset: #id, tag, tag#id, .class, [attr=value], tag[attr=value]."""
    s = selector.strip()
    if not s:
        return False
    if s.startswith("#"):
        return el.get("id") == s[1:]
    if s.startswith("."):
        return s[1:] in el.get("class", "").split()
    m = re.fullmatch(r"([A-Za-z0-9:_-]+)?\[([A-Za-z0-9:_-]+)\s*=\s*['\"]?([^'\"]+)['\"]?\]", s)
    if m:
        tag, attr, val = m.groups()
        if tag and lname(el.tag) != tag.lower():
            return False
        for k, v in el.attrib.items():
            if lname(k) == attr.lower() and v == val:
                return True
        return False
    m = re.fullmatch(r"([A-Za-z0-9:_-]+)?#([A-Za-z0-9:_-]+)", s)
    if m:
        tag, ident = m.groups()
        return el.get("id") == ident and (not tag or lname(el.tag) == tag.lower())
    return lname(el.tag) == s.lower()


def _attribute_signal_pool(el):
    vals = []
    for k, v in el.attrib.items():
        lk = lname(k)
        if lk in {"id", "class", "data-role", "data-name", "data-kind", "data-asset", "data-object", "data-stage", "role", "name", "aria-label", "label", "href"}:
            vals.extend(str(v).replace("_", " ").replace("-", " ").replace("/", " ").split())
            vals.append(str(v))
    for c in list(el):
        if isinstance(c.tag, str) and lname(c.tag) in {"title", "desc"}:
            vals.append("".join(c.itertext()))
    return vals


def _matches_any(el, aliases):
    pool = [_nk(x) for x in _attribute_signal_pool(el) if _nk(x)]
    for alias in aliases:
        a = _nk(alias)
        if len(a) < 2:
            continue
        for value in pool:
            if a == value:
                return True
            if len(a) >= 4 and (a in value or (len(value) >= 4 and value in a)):
                # Avoid a bare stage word matching a large unrelated sentence from <desc>.
                if len(value) > max(80, len(a) * 8):
                    continue
                return True
    return False


def _bounds(el):
    tag = lname(el.tag)
    if tag == "rect":
        return tuple(number(el.get(k, "0")) or 0 for k in ("x", "y", "width", "height"))
    if tag == "image" or tag == "use":
        return (number(el.get("x", "0")) or 0, number(el.get("y", "0")) or 0, number(el.get("width", "0")) or 0, number(el.get("height", "0")) or 0)
    if tag == "circle":
        cx, cy, r = (number(el.get(k, "0")) or 0 for k in ("cx", "cy", "r"))
        return cx - r, cy - r, 2 * r, 2 * r
    if tag == "ellipse":
        cx, cy, rx, ry = (number(el.get(k, "0")) or 0 for k in ("cx", "cy", "rx", "ry"))
        return cx - rx, cy - ry, 2 * rx, 2 * ry
    # Container/group: inherit the geometry of its first substantive shape child.
    for d in el.iter():
        if d is el or not isinstance(d.tag, str):
            continue
        if lname(d.tag) in {"rect", "circle", "ellipse", "image", "use", "polygon", "path"}:
            if lname(d.tag) in {"polygon", "path"}:
                return None
            b = _bounds(d)
            if b and b[2] > 0 and b[3] > 0:
                return b
    return None


def _asset_viewbox(root):
    vb = root.get("viewBox")
    if vb:
        vals = [number(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
        if len(vals) == 4 and all(v is not None for v in vals) and vals[2] > 0 and vals[3] > 0:
            return tuple(vals)
    w, h = number(root.get("width")) or 100, number(root.get("height")) or 100
    return 0.0, 0.0, max(w, 1.0), max(h, 1.0)


def _fmt(v):
    x = float(v)
    if abs(x) < 1e-9:
        return "0"
    return ("%.6f" % x).rstrip("0").rstrip(".")


def _inside_defs(el, pm):
    cur = el
    while cur is not None:
        if lname(cur.tag) == "defs":
            return True
        cur = pm.get(cur)
    return False


def _depth(el, pm):
    n = 0
    cur = el
    while cur in pm:
        n += 1
        cur = pm[cur]
    return n


def _removed_stats(el):
    ds, counts = [], {}
    for node in el.iter():
        if not isinstance(node.tag, str):
            continue
        tag = lname(node.tag)
        counts[tag] = counts.get(tag, 0) + 1
        if tag == "path" and node.get("d") is not None:
            ds.append(node.get("d"))
    return ds, counts


def select_placeholders(root, entry, figure_name, overrides=None):
    pm = parent_map(root)
    overrides = overrides or {}
    selected = []
    # Explicit operator bindings win over heuristics.
    bindings = overrides.get("asset_bindings", {}) if isinstance(overrides, dict) else {}
    explicit = None
    if isinstance(bindings, dict):
        for fig, mapping in bindings.items():
            if _nk(Path(fig).name) == _nk(Path(figure_name).name) and isinstance(mapping, dict):
                for k, selectors in mapping.items():
                    if _nk(k) == _nk(entry["key"]):
                        explicit = selectors if isinstance(selectors, list) else [selectors]
    if explicit:
        for el in root.iter():
            if isinstance(el.tag, str) and any(_selector_match(el, str(s)) for s in explicit):
                selected.append(el)
        return selected
    candidates = []
    for el in root.iter():
        if not isinstance(el.tag, str) or el is root or _inside_defs(el, pm):
            continue
        tag = lname(el.tag)
        if tag in {"text", "tspan", "textpath", "style", "metadata", "title", "desc", "defs"}:
            continue
        if _matches_any(el, entry["aliases"]):
            candidates.append(el)
    candidates.sort(key=lambda e: (_depth(e, pm), list(pm).index(e) if e in list(pm) else 0))
    selected_set = set()
    for el in candidates:
        # Skip descendants of an already selected semantic group.
        cur = pm.get(el)
        covered = False
        while cur is not None:
            if cur in selected_set:
                covered = True
                break
            cur = pm.get(cur)
        if covered:
            continue
        if lname(el.tag) in {"g", "a", "switch"} and _direct_visible_text(el):
            # Preserve visible labels adjacent to a slot. Replace the substantive graphical slot inside the group.
            choices = [d for d in el.iter() if d is not el and isinstance(d.tag, str) and lname(d.tag) in {"rect", "circle", "ellipse", "image", "use", "polygon", "path"}]
            if not choices:
                continue
            def area(d):
                b = _bounds(d)
                return b[2] * b[3] if b else -1
            chosen = max(choices, key=area)
            el = chosen
        selected.append(el)
        selected_set.add(el)
    return selected


def substitute_assets(root, figure_name, entries, placements, overrides, asset_roots):
    """Replace mapped placeholders with copies of supplied SVG assets. Returns honest audit records."""
    occurrences, unmatched = [], []
    for entry in entries:
        key = entry["key"]
        if not entry.get("file") or entry["file"] not in asset_roots:
            unmatched.append({"asset": key, "reason": "asset_source_missing"})
            continue
        targets = select_placeholders(root, entry, figure_name, overrides)
        if not targets:
            unmatched.append({"asset": key, "reason": "no_matching_placeholder"})
            continue
        pm = parent_map(root)
        for idx, el in enumerate(targets, 1):
            parent = pm.get(el)
            if parent is None:
                continue
            idx_in_parent = list(parent).index(el)
            original_transform = el.get("transform")
            bbox = _bounds(el)
            avb = _asset_viewbox(asset_roots[entry["file"]])
            explicit = placements.get((_nk(Path(figure_name).name), _nk(key))) or placements.get((_nk(Path(figure_name).name), "*"))
            if explicit is None and isinstance(overrides, dict):
                operator_placements = overrides.get("placements", {})
                if isinstance(operator_placements, dict):
                    for fig, mapping in operator_placements.items():
                        if _nk(Path(str(fig)).name) == _nk(Path(figure_name).name) and isinstance(mapping, dict):
                            for asset_key, transform in mapping.items():
                                if _nk(asset_key) == _nk(key) and isinstance(transform, str):
                                    explicit = transform
                                    break
            inner_transform = explicit
            if inner_transform is None:
                if bbox and bbox[2] > 0 and bbox[3] > 0:
                    x, y, w, h = bbox
                    vx, vy, vw, vh = avb
                    sx, sy = w / vw, h / vh
                    s = min(sx, sy)
                    dx = x - vx * s + (w - vw * s) / 2
                    dy = y - vy * s + (h - vh * s) / 2
                    inner_transform = f"translate({_fmt(dx)} {_fmt(dy)}) scale({_fmt(s)})"
                elif lname(el.tag) == "g" and original_transform:
                    # Existing transform is authoritative for a transform-only slot.
                    inner_transform = ""
                else:
                    inner_transform = ""
            removed_d, removed_counts = _removed_stats(el)
            wrapper = ET.Element("{%s}g" % SVG, {"data-asset-key": key, "data-asset-source": f"assets/{entry['basename']}", "data-asset-occurrence": str(idx)})
            if original_transform:
                wrapper.set("transform", original_transform)
            container = ET.SubElement(wrapper, "{%s}g" % SVG)
            if inner_transform:
                container.set("transform", inner_transform)
            source_root = asset_roots[entry["file"]]
            for child in list(source_root):
                container.append(copy.deepcopy(child))
            parent.remove(el)
            # ElementTree has no insert-by-index after remove? It does: parent.insert(index, wrapper).
            parent.insert(idx_in_parent, wrapper)
            occurrences.append({
                "asset": key,
                "figure": Path(figure_name).name,
                "placeholder": {"tag": lname(el.tag), "id": el.get("id"), "class": el.get("class"), "original_transform": original_transform},
                "placement_transform": inner_transform or "",
                "status": "ok",
                "removed_descendant_paths": removed_d,
                "removed_descendant_counts": removed_counts,
            })
    return occurrences, unmatched


def build_asset_manifest(entries, occurrences, warnings):
    by_key = {}
    for entry in entries:
        key = entry["key"]
        rec = by_key.setdefault(key, {
            "asset_key": key,
            "source_file": f"assets/{entry['basename']}" if entry.get("basename") else None,
            "source_sha256": entry.get("sha256"),
            "stages": entry.get("stages") or [key],
            "aliases": entry.get("aliases", []),
            "occurrences": [],
        })
        if entry.get("sha256") and rec["source_sha256"] and rec["source_sha256"] != entry["sha256"]:
            rec.setdefault("conflicts", []).append({"sha256": entry["sha256"], "file": entry["basename"]})
        for occ in occurrences:
            if _nk(occ["asset"]) == _nk(key):
                item = copy.deepcopy(occ)
                item.pop("asset", None)
                rec["occurrences"].append(item)
    assets = list(by_key.values())
    return {
        "schema_version": "figurelock-asset-mapping/1",
        "notice": "Runtime mapping derived only from supplied assets and actual substitutions; unmatched entries are reported honestly.",
        "mappings": {a["asset_key"]: a["source_file"] for a in assets if a.get("source_file")},
        "stage_to_asset": {stage: a["source_file"] for a in assets if a.get("source_file") for stage in (a.get("stages") or [a["asset_key"]])},
        "assets": assets,
        "used_total": sum(len(a["occurrences"]) for a in assets),
        "unmatched": warnings,
    }
