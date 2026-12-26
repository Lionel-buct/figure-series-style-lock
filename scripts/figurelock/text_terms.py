"""Text preservation snapshots, terminology normalisation and reusable term parsing."""

from __future__ import annotations

import csv
import io
import re
from collections import Counter

from .svg_ops import children, collect_colors, lname, parse_inline


def normal_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def text_rows(root):
    """Return visible text rows with stable document-order locators."""
    rows = []
    for el in root.iter():
        if isinstance(el.tag, str) and lname(el.tag) == "text":
            value = normal_text("".join(el.itertext()))
            if value:
                rows.append({"locator": el.get("id") or f"{el.get('x', '')},{el.get('y', '')}", "text": value})
    return rows


def snapshot(root):
    counts = Counter()
    for el in root.iter():
        if isinstance(el.tag, str) and el is not root:
            counts[lname(el.tag)] += 1
    fonts = set()
    widths = set()
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for k, v in el.attrib.items():
            if lname(k) == "font-family":
                fonts.add(v)
            elif lname(k) == "stroke-width":
                widths.add(str(v))
        for p, v, _imp in parse_inline(el.get("style")):
            if p == "font-family":
                fonts.add(v)
            elif p == "stroke-width":
                widths.add(str(v))
    return {
        "texts": [r["text"] for r in text_rows(root)],
        "path_d": [el.get("d") for el in root.iter() if isinstance(el.tag, str) and lname(el.tag) == "path" and el.get("d") is not None],
        "counts": dict(sorted(counts.items())),
        "viewBox": root.get("viewBox"),
        "width": root.get("width"),
        "height": root.get("height"),
        "colors": collect_colors(root),
        "font_families": sorted(fonts),
        "stroke_widths": sorted(widths),
    }


def _replace_text_node(old, pairs):
    """Apply longest-first whole-term replacements while preserving whitespace."""
    if not old:
        return old, []
    new = old
    changes = []
    for source, target in sorted(pairs, key=lambda x: len(x[0]), reverse=True):
        if not source or source == target or source not in new:
            continue
        if all(ord(ch) < 128 for ch in source):
            pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(source) + r"(?![A-Za-z0-9])", re.I)
        else:
            pattern = re.compile(re.escape(source))
        count = len(pattern.findall(new))
        if count:
            new = pattern.sub(lambda _m: target, new)
            changes.append({"from": source, "to": target, "occurrences": count})
    return new, changes


def apply_terms(root, pairs):
    records = []
    if not pairs:
        return records
    for text_el in root.iter():
        if not isinstance(text_el.tag, str) or lname(text_el.tag) != "text":
            continue
        before_label = normal_text("".join(text_el.itertext()))
        node_changes = []
        for el in text_el.iter():
            if not isinstance(el.tag, str):
                continue
            if el.text:
                nv, ch = _replace_text_node(el.text, pairs)
                if ch:
                    el.text = nv
                    node_changes.extend(ch)
            if el is not text_el and el.tail:
                nv, ch = _replace_text_node(el.tail, pairs)
                if ch:
                    el.tail = nv
                    node_changes.extend(ch)
        after_label = normal_text("".join(text_el.itertext()))
        if node_changes and before_label != after_label:
            records.append({
                "locator": text_el.get("id") or f"{text_el.get('x', '')},{text_el.get('y', '')}",
                "before": before_label,
                "after": after_label,
                "rules": node_changes,
            })
    return records


def read_terms(path):
    """Parse explicit preferred-term tables. Returns (pairs, asset aliases, audit)."""
    if not path:
        return [], {}, []
    text = open(path, "r", encoding="utf-8-sig", newline="").read()
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        return [], {}, []
    headers = {re.sub(r"[^a-z0-9]+", "", h.lower()): h for h in reader.fieldnames if h}
    target_keys = {"preferred", "canonical", "canonicalterm", "canonicallabel", "standard", "standardterm", "recommended", "use", "target", "replacement", "new", "newterm", "correct", "approved"}
    source_keys = {"source", "from", "old", "oldterm", "deprecated", "avoid", "variant", "alias", "aliases", "synonym", "synonyms", "nonpreferred", "term", "label", "original"}
    target_h = next((headers[k] for k in target_keys if k in headers), None)
    source_h = next((headers[k] for k in source_keys if k in headers), None)
    asset_h = next((headers[k] for k in {"assetkey", "asset", "assetid", "object", "objecttype", "stage", "key"} if k in headers), None)
    alias_h = next((headers[k] for k in {"alias", "aliases", "synonym", "synonyms", "variant", "label", "zh", "en"} if k in headers), None)
    pairs, seen, aliases = [], set(), {}
    if target_h and source_h and target_h != source_h:
        for row in reader:
            target = str(row.get(target_h) or "").strip()
            raw_sources = str(row.get(source_h) or "").strip()
            if not target or not raw_sources or re.sub(r"[^a-z0-9]+", "", target.lower()) == re.sub(r"[^a-z0-9]+", "", raw_sources.lower()):
                continue
            sources = [raw_sources]
            if "alias" in re.sub(r"[^a-z0-9]+", "", source_h.lower()) or "synonym" in re.sub(r"[^a-z0-9]+", "", source_h.lower()):
                sources = re.split(r"[|;]", raw_sources)
            for source in sources:
                source = source.strip()
                key = (source.lower(), target)
                if source and key not in seen and source.lower() != target.lower():
                    seen.add(key)
                    pairs.append((source, target))
    # A separate alias->asset-key table is consumed by placeholder matching, not text rewriting.
    if asset_h and alias_h:
        for row in csv.DictReader(io.StringIO(text), dialect=dialect):
            key = str(row.get(asset_h) or "").strip()
            raw = str(row.get(alias_h) or "").strip()
            if key and raw:
                aliases.setdefault(key, [])
                for a in re.split(r"[|;]", raw):
                    if a.strip() and a.strip() not in aliases[key]:
                        aliases[key].append(a.strip())
    audit = [{"from": s, "to": t} for s, t in pairs]
    return pairs, aliases, audit
