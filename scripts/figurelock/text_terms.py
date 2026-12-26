"""Visible-text snapshots and audited whole-label terminology normalisation."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import io
import re
from collections import Counter

from .svg_ops import collect_colors, lname, parse_inline


def normal_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _term_key(value):
    return normal_text(value).casefold()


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


def _text_segments(text_el):
    """Return mutable text/tail slots inside one <text> in document order.

    A slot is (element, attribute) where attribute is ``text`` or ``tail``.
    The tail of the top-level <text> is deliberately excluded: it is not part
    of that label.
    """
    out = []

    def visit(node):
        if node.text is not None:
            out.append((node, "text"))
        for child in list(node):
            if not isinstance(child.tag, str):
                continue
            visit(child)
            if child.tail is not None:
                out.append((child, "tail"))

    visit(text_el)
    return out


def _set_segment(owner, attr, value):
    if attr == "text":
        owner.text = value
    else:
        owner.tail = value


def apply_terms(root, pairs):
    """Normalise only labels whose complete visible text matches a term.

    The table is a terminology rule, never a phrase-substitution request.
    Text in a longer sentence, a unit-bearing label, or the surrounding
    scientific annotation is therefore left byte-for-byte unchanged. Leading
    and trailing whitespace is retained when an exact whole label is updated.
    """
    rules = {}
    for pair in pairs or []:
        if isinstance(pair, dict):
            source = pair.get("from") or pair.get("source")
            target = pair.get("to") or pair.get("replacement") or pair.get("canonical")
        else:
            source, target = pair[0], pair[1]
        source_key, target_text = _term_key(source), normal_text(target)
        if source_key and target_text and source_key not in rules:
            rules[source_key] = target_text
    records = []
    if not rules:
        return records

    for text_el in root.iter():
        if not isinstance(text_el.tag, str) or lname(text_el.tag) != "text":
            continue
        before_label = normal_text("".join(text_el.itertext()))
        target = rules.get(_term_key(before_label))
        if not target or _term_key(target) == _term_key(before_label):
            continue
        segments = _text_segments(text_el)
        substantive = [(owner, attr, value) for owner, attr in segments
                       for value in [getattr(owner, attr) or ""] if value.strip()]
        if not substantive:
            continue
        first_owner, first_attr, first_value = substantive[0]
        lead = first_value[:len(first_value) - len(first_value.lstrip())]
        trail = first_value[len(first_value.rstrip()):]
        _set_segment(first_owner, first_attr, lead + target + trail)
        # A multi-tspan label is still one whole label. Keep the first slot as
        # the canonical text and remove only non-whitespace from the remaining
        # slots so the visible concatenation matches the canonical wording.
        for owner, attr, value in substantive[1:]:
            lead = value[:len(value) - len(value.lstrip())]
            trail = value[len(value.rstrip()):]
            _set_segment(owner, attr, lead + trail)
        after_label = normal_text("".join(text_el.itertext()))
        if after_label != before_label:
            records.append({
                "locator": text_el.get("id") or f"{text_el.get('x', '')},{text_el.get('y', '')}",
                "before": before_label,
                "after": after_label,
                "mode": "whole_label",
                "rules": [{"from": before_label, "to": target, "occurrences": 1, "mode": "whole_label"}],
            })
    return records


def _header_key(value):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(value or "").lower())


def _split_aliases(value):
    text = str(value or "").strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"[|;]", text) if part.strip()]


def _structured_terms(obj):
    """Normalise inline JSON terminology data to the same three-part result."""
    target_keys = {"preferred", "preferredterm", "canonical", "canonicalterm", "canonicallabel", "standard", "standardterm", "recommended", "use", "target", "replacement", "new", "newterm", "correct", "approved", "to"}
    source_keys = {"source", "from", "old", "oldterm", "deprecated", "avoid", "variant", "alias", "aliases", "synonym", "synonyms", "nonpreferred", "term", "label", "original"}
    asset_keys = {"assetkey", "asset", "assetid", "object", "objecttype", "stage", "key"}
    alias_keys = {"alias", "aliases", "synonym", "synonyms", "variant", "label", "labels", "term", "name"}
    pairs, audit, aliases, seen = [], [], {}, set()

    def add_pair(source, target):
        source, target = normal_text(source), normal_text(target)
        key = (_term_key(source), _term_key(target))
        if source and target and key[0] != key[1] and key not in seen:
            seen.add(key)
            pairs.append((source, target))
            audit.append({"from": source, "to": target, "mode": "whole_label"})

    def add_alias(key, value):
        key = normal_text(key)
        if not key:
            return
        vals = aliases.setdefault(key, [])
        entries = _split_aliases(value) if isinstance(value, str) else []
        if not entries and value not in (None, ""):
            entries = [normal_text(value)]
        for item in entries + [key, key.replace("_", " "), key.replace("-", " ")]:
            item = normal_text(item)
            if item and item.casefold() not in {x.casefold() for x in vals}:
                vals.append(item)

    def consume(item, fallback_source=None):
        if isinstance(item, str):
            if fallback_source and re.search(r"\s*(?:->|=>)\s*", item):
                add_pair(fallback_source, re.split(r"\s*(?:->|=>)\s*", item, maxsplit=1)[1])
            return
        if not isinstance(item, dict):
            return
        normed = {_header_key(k): v for k, v in item.items()}
        target = next((str(normed[k]).strip() for k in normed if k in target_keys and isinstance(normed[k], str) and str(normed[k]).strip()), "")
        sources = []
        for k, v in normed.items():
            if k in target_keys or k in asset_keys or k in {"required", "requiredfield", "description", "note", "notes", "policy"}:
                continue
            if k in source_keys:
                sources.extend(_split_aliases(v) if isinstance(v, str) else [str(x) for x in v] if isinstance(v, list) else [])
        if fallback_source and not sources and _term_key(fallback_source) != _term_key(target):
            sources.append(str(fallback_source))
        if target:
            for source in sources:
                add_pair(source, target)
        asset_key = next((str(normed[k]).strip() for k in normed if k in asset_keys and isinstance(normed[k], str) and str(normed[k]).strip()), "")
        if asset_key:
            add_alias(asset_key, target if target and _term_key(target) != _term_key(asset_key) else None)
            for k, v in normed.items():
                if k in alias_keys or k == "term":
                    if isinstance(v, str):
                        for part in _split_aliases(v):
                            add_alias(asset_key, part)
                if k in source_keys and isinstance(v, str):
                    for part in _split_aliases(v):
                        add_alias(asset_key, part)

    if isinstance(obj, list):
        for item in obj:
            consume(item)
    elif isinstance(obj, dict):
        wrapper = next((obj[k] for k in ("rules", "mappings", "terms", "entries", "glossary") if isinstance(obj.get(k), (list, dict))), None)
        if wrapper is not None:
            p, a, au = _structured_terms(wrapper)
            pairs.extend(p); aliases.update(a); audit.extend(au)
        else:
            for source, value in obj.items():
                if isinstance(value, str):
                    add_pair(source, value)
                elif isinstance(value, dict):
                    consume(value, fallback_source=source)
    return pairs, aliases, audit


def read_terms(path):
    """Parse a CSV/TSV terminology table.

    Returns ``(whole_label_pairs, asset_aliases, audit)``. The parser supports
    both directional ``source,preferred`` tables and rich tables such as
    ``term,canonical,alias,asset_key``. In the latter, the canonical column is
    the preferred wording and every alias/term spelling is a whole-label
    variant; ``asset_key`` enriches placeholder matching without changing
    which mapping is used for a label.
    """
    if not path:
        return [], {}, []
    p = Path(path)
    if p.suffix.lower() == ".json":
        try:
            return _structured_terms(json.loads(p.read_text(encoding="utf-8-sig")))
        except Exception:
            return [], {}, []
    text = p.read_text(encoding="utf-8-sig")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        return [], {}, []
    headers = {_header_key(h): h for h in reader.fieldnames if h}
    rows = list(reader)

    target_keys = [
        "preferred", "preferredterm", "canonical", "canonicalterm", "canonicallabel",
        "standard", "standardterm", "recommended", "use", "target", "replacement",
        "new", "newterm", "correct", "approved",
    ]
    source_keys = [
        "source", "from", "old", "oldterm", "deprecated", "avoid", "variant",
        "alias", "aliases", "synonym", "synonyms", "nonpreferred", "term", "label",
        "original", "en", "zh",
    ]
    asset_keys = ["assetkey", "asset", "assetid", "object", "objecttype", "stage", "key"]
    alias_keys = ["alias", "aliases", "synonym", "synonyms", "variant", "label", "term", "name", "en", "zh", "标签", "别名", "名称"]

    target_h = next((headers[k] for k in target_keys if k in headers), None)
    asset_h = next((headers[k] for k in asset_keys if k in headers), None)
    alias_headers = []
    for key in alias_keys:
        h = headers.get(key)
        if h and h not in alias_headers and h != target_h:
            alias_headers.append(h)
    # Collect every plausible source column. A source identical to the target
    # is skipped per row, so ``term,canonical,alias`` works without special
    # cases. Fall back to the first non-asset column pair for undocumented
    # headers.
    source_headers = []
    for key in source_keys:
        h = headers.get(key)
        if h and h not in source_headers and h != target_h and h != asset_h:
            source_headers.append(h)
    if target_h is None:
        non_asset = [h for h in reader.fieldnames if h and h != asset_h]
        if len(non_asset) >= 2:
            target_h = non_asset[1]
            if target_h not in source_headers:
                source_headers.append(non_asset[0])
        elif len(non_asset) == 1:
            target_h = non_asset[0]

    pairs, seen, aliases, audit = [], set(), {}, []
    for row in rows:
        target = str(row.get(target_h) or "").strip() if target_h else ""
        sources = []
        for h in source_headers:
            for part in _split_aliases(row.get(h)):
                sources.append(part)
        # A source column may be the same header as target; self-pairs vanish.
        if target:
            for source in sources:
                sk, tk = _term_key(source), _term_key(target)
                if not sk or sk == tk or (sk, tk) in seen:
                    continue
                seen.add((sk, tk))
                pairs.append((source, target))
                audit.append({"from": source, "to": target, "mode": "whole_label"})

        key = str(row.get(asset_h) or "").strip() if asset_h else ""
        if key:
            pool = [key, key.replace("_", " "), key.replace("-", " ")]
            if target:
                pool.append(target)
            for h in alias_headers:
                pool.extend(_split_aliases(row.get(h)))
            vals = aliases.setdefault(key, [])
            for item in pool:
                item = str(item).strip()
                if item and item.casefold() not in {x.casefold() for x in vals}:
                    vals.append(item)
    return pairs, aliases, audit
