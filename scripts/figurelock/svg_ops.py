"""Loss-minimising SVG operations used by FigureLock.

The routines edit presentation only. Scientific geometry (`d`, coordinates, transforms),
visible text, node counts and document direction remain intact except for the two explicitly
authorised operations: mapped asset substitution and terminology normalisation.
"""

from __future__ import annotations

import copy
import csv
import io
import re
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict

from .common import canon_role, color_distance, norm_key, normalize_color, number, rgb_tuple

SVG = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
XML = "http://www.w3.org/XML/1998/namespace"
INK = "http://www.inkscape.org/namespaces/inkscape"

ET.register_namespace("", SVG)
ET.register_namespace("xlink", XLINK)
ET.register_namespace("inkscape", INK)

DRAWABLE = {"path", "line", "polyline", "polygon", "rect", "circle", "ellipse", "use"}
TEXT_TAGS = {"text", "tspan", "textpath"}
COLOR_PROPS = {"fill", "stroke", "stop-color", "flood-color", "lighting-color", "color", "solid-color"}
PRESENTATION = COLOR_PROPS | {"stroke-width", "stroke-dasharray", "stroke-linecap", "stroke-linejoin", "font-family", "font-size", "font-weight", "opacity", "fill-opacity", "stroke-opacity"}


def lname(tag):
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower()


def attr_name_norm(key):
    """Normalise camelCase/kebab/snake attribute names to a common kebab form."""
    if not isinstance(key, str):
        return ""
    local = key.rsplit("}", 1)[-1]
    local = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", local)
    return local.replace("_", "-").lower()


def ns_tag(tag):
    return "{%s}%s" % (SVG, tag)


def parse_xml_bytes(data):
    # Register every namespace declared by the source so prefixes survive serialisation.
    try:
        for _event, pair in ET.iterparse(io.BytesIO(data), events=("start-ns",)):
            prefix, uri = pair
            try:
                ET.register_namespace(prefix, uri)
            except Exception:
                pass
    except ET.ParseError:
        pass
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    root = ET.fromstring(data, parser=parser)
    if lname(root.tag) != "svg":
        raise ValueError("root element is not <svg>")
    return root


def parse_svg_file(path):
    return parse_xml_bytes(open(path, "rb").read())


def serialize_svg(root):
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n"


def children(element):
    return [c for c in list(element) if isinstance(c.tag, str)]


def walk(root, parents=False):
    if parents:
        parent = {}
        for p in root.iter():
            for c in list(p):
                parent[c] = p
        return parent
    return root.iter()


def _split_signal_text(value):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(value or ""))
    s = re.sub(r"[/_\-:.,;|()\[\]{}]+", " ", s)
    return [p.lower() for p in s.split() if p]

def signals(el):
    out = []

    def add(value):
        if value:
            for part in _split_signal_text(value):
                if part not in out:
                    out.append(part)

    signal_attrs = {
        "id", "class", "role", "name", "aria-label", "label",
        "data-role", "data-style-role", "data-semantic-role", "data-name", "data-kind",
        "data-type", "data-asset", "data-asset-slot", "data-series", "data-object",
        "data-object-type", "data-category", "data-element-role", "data-stage", "data-label",
    }
    for k, v in el.attrib.items():
        lk = attr_name_norm(k)
        if lk in signal_attrs:
            add(v)
        elif lk == "href":
            base = str(v).rsplit("/", 1)[-1].rsplit("#", 1)[-1]
            add(base.rsplit(".", 1)[0])
    for c in list(el):
        if lname(c.tag) in {"title", "desc"}:
            add("".join(c.itertext()).strip())
    return out


def _signal_tokens(raw_signals):
    out = []
    for value in raw_signals or []:
        for part in _split_signal_text(value):
            token = norm_key(part)
            if token and token not in out:
                out.append(token)
    return out


def _has_signal(raw_signals, words):
    tokens = _signal_tokens(raw_signals)
    for token in tokens:
        for word in words:
            if token == word:
                return True
            if len(word) >= 4 and (token.startswith(word) or token.endswith(word) or word in token):
                return True
            if len(word) <= 3 and re.fullmatch(re.escape(word) + r"\d+", token):
                return True
    return False


def role_of(el):
    tag = lname(el.tag)
    sig = signals(el)
    if tag in TEXT_TAGS:
        rules = [
            ("footnote", ("footnote", "footer", "caption", "source")),
            ("subtitle", ("subtitle", "subheading")),
            ("title", ("title", "heading", "headline")),
            ("legend", ("legend", "key")),
            ("tick", ("tick", "ticks")),
            ("annotation", ("annotation", "annot", "note", "callout")),
            ("axis", ("axis", "xlabel", "ylabel", "axistitle", "axistext")),
        ]
        for role, words in rules:
            if _has_signal(sig, words):
                return role
        return "label"
    if tag in DRAWABLE or tag in {"line", "polyline", "polygon"}:
        if _has_signal(sig, ("grid", "gridline")):
            return "grid"
        if _has_signal(sig, ("axis", "xaxis", "yaxis", "axisline")):
            return "axis"
        if _has_signal(sig, ("reference", "baseline", "guide", "threshold", "limitline")):
            return "reference"
        if _has_signal(sig, ("fit", "regression")):
            return "fit"
        if _has_signal(sig, ("bounds", "bound", "confidenceinterval", "ci")):
            return "bounds"
        if _has_signal(sig, ("frame", "border", "outline", "plotarea")):
            return "frame"
        if _has_signal(sig, ("data", "series", "curve", "bars", "bar", "point", "points", "marker", "scatter", "sample", "treated", "control")):
            return "data"
    return "default"


def parent_map(root):
    pm = {}
    for p in root.iter():
        if not isinstance(p.tag, str):
            continue
        for c in list(p):
            pm[c] = p
    return pm


def ancestor_signals(el, pm, depth=3):
    out = list(signals(el))
    cur = pm.get(el)
    n = 0
    while cur is not None and n < depth:
        out.extend(x for x in signals(cur) if x not in out)
        cur = pm.get(cur)
        n += 1
    return out


def parse_inline(value):
    decls = []
    for part in str(value or "").split(";"):
        if ":" not in part:
            continue
        prop, val = part.split(":", 1)
        prop = prop.strip().lower()
        val = val.strip()
        important = val.lower().endswith("!important")
        if important:
            val = re.sub(r"\s*!important\s*$", "", val, flags=re.I).strip()
        if prop:
            decls.append([prop, val, important])
    return decls


def format_inline(decls):
    return "; ".join(f"{p}: {v}{' !important' if imp else ''}" for p, v, imp in decls)


def get_decl(el, prop):
    prop = prop.lower()
    for p, v, _imp in parse_inline(el.get("style")):
        if p == prop:
            return v
    return None


def set_decl(el, prop, value, important=True):
    prop = prop.lower()
    decls = parse_inline(el.get("style"))
    for d in decls:
        if d[0] == prop:
            d[1], d[2] = str(value), bool(important)
            break
    else:
        decls.append([prop, str(value), bool(important)])
    el.set("style", format_inline(decls))


def get_prop(el, prop):
    got = get_decl(el, prop)
    if got is not None:
        return got
    for k, v in el.attrib.items():
        if lname(k) == prop.lower():
            return v
    return None


def set_prop(el, prop, value, force_inline=False, important=True):
    """Set an SVG presentation property and erase a conflicting stale attribute."""
    prop = prop.lower()
    value = str(value)
    had_decl = get_decl(el, prop) is not None
    attr_found = False
    for k in list(el.attrib):
        if lname(k) == prop:
            el.set(k, value)
            attr_found = True
    if had_decl or force_inline or el.get("class"):
        set_decl(el, prop, value, important=important)
    elif not attr_found:
        el.set(prop, value)


def _replace_colors_in_value(value, cmap):
    if not isinstance(value, str) or not value or value.lower() in {"none", "transparent", "inherit", "currentcolor"} or value.startswith("url("):
        return value

    def repl_hex(m):
        c = normalize_color(m.group(0))
        return cmap.get(c, m.group(0)) if c else m.group(0)

    changed = re.sub(r"#[0-9a-fA-F]{3,8}", repl_hex, value)
    changed = re.sub(r"rgba?\([^)]*\)", repl_hex, changed)
    # Named colours only when the entire value is a name or a CSS colour function fallback.
    if normalize_color(changed) and changed.strip().lower() in _NAMED_LOOKUP:
        c = normalize_color(changed)
        return cmap.get(c, changed)
    # Colour names in compound paint values (rare); avoid touching tokens such as url(#id).
    for name, c in _NAMED_LOOKUP.items():
        if re.search(r"(?<![-\w])" + re.escape(name) + r"(?![-\w])", changed, re.I) and c in cmap:
            changed = re.sub(r"(?<![-\w])" + re.escape(name) + r"(?![-\w])", cmap[c], changed, flags=re.I)
    return changed


def _rewrite_css(css, style, cmap):
    if not css:
        return css
    color_decl = re.compile(r"(?P<head>\b(?:fill|stroke|stop-color|flood-color|lighting-color|color|background(?:-color)?|outline-color|text-decoration-color)\s*:\s*)(?P<val>[^;}]+)", re.I)

    def repl_color(m):
        return m.group("head") + _replace_colors_in_value(m.group("val"), cmap)

    css = color_decl.sub(repl_color, css)
    if style.font_family:
        fam = style.font_family.replace("\\", "\\\\")
        css = re.sub(r"(font-family\s*:\s*)([^;}]+)", lambda m: m.group(1) + fam, css, flags=re.I)
    elif style.font_map:
        css = re.sub(r"(font-family\s*:\s*)([^;}]+)", lambda m: m.group(1) + style.map_font(m.group(2)), css, flags=re.I)
    if style.font_sizes.get("default") is not None:
        css = re.sub(r"(font-size\s*:\s*)[^;}]+", lambda m: m.group(1) + _fmt(style.font_sizes["default"]), css, flags=re.I)
    if style.strokes.get("default") is not None:
        css = re.sub(r"(stroke-width\s*:\s*)[^;}]+", lambda m: m.group(1) + _fmt(style.strokes["default"]), css, flags=re.I)
    return css


def _fmt(v):
    x = float(v)
    return str(int(x)) if x.is_integer() else ("%.4f" % x).rstrip("0").rstrip(".")


def _rect_color_prop(el, prop):
    return prop.lower() in COLOR_PROPS


def collect_colors(root):
    found = []

    def add(v):
        c = normalize_color(v)
        if c and c not in found:
            found.append(c)

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        if lname(el.tag) == "style" and el.text:
            # Scan only actual paint declarations; selectors such as `.red` or `#abc` are not colours.
            for m in re.finditer(r"(?:fill|stroke|stop-color|flood-color|lighting-color|color|background(?:-color)?|outline-color|text-decoration-color)\s*:\s*([^;}]+)", el.text, re.I):
                for token in re.findall(r"#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|[a-zA-Z]+", m.group(1)):
                    add(token)
        for k, v in el.attrib.items():
            if lname(k) in COLOR_PROPS or lname(k) == "style":
                if lname(k) == "style":
                    for p, val, _ in parse_inline(v):
                        if p in COLOR_PROPS:
                            for token in re.findall(r"#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|[a-zA-Z]+", val):
                                add(token)
                else:
                    add(v)
    return found


def _looks_like_paper_surface(color):
    rgb = rgb_tuple(color)
    if rgb is None:
        return False
    return min(rgb) >= 190 and sum(rgb) / 3.0 >= 205 and (max(rgb) - min(rgb)) <= 18

def build_color_map(roots, style):
    all_old = []
    for root in roots:
        for c in collect_colors(root):
            if c not in all_old:
                all_old.append(c)
    mapping = dict(style.remap)
    palette = style.palette_colors
    if palette:
        for old in all_old:
            if old in mapping or old in palette:
                continue
            # Near-neutral paper/surface colours (not only pure white) map to
            # the declared background instead of the nearest dark annotation gray.
            if style.background and _looks_like_paper_surface(old):
                mapping[old] = style.background
                continue
            nearest = style.nearest_color(old)
            if nearest:
                mapping[old] = nearest
    # Remap targets that themselves are old sources must not chain accidentally.
    return mapping


def _split_selector_groups(selector):
    parts, buf, depth, quote = [], [], 0, None
    for ch in str(selector or ""):
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
            buf.append(ch)
            continue
        if ch == "[":
            depth += 1
        elif ch == "]" and depth:
            depth -= 1
        if ch == "," and depth == 0:
            token = "".join(buf).strip()
            if token:
                parts.append(token)
            buf = []
        else:
            buf.append(ch)
    token = "".join(buf).strip()
    if token:
        parts.append(token)
    return parts


def _selector_tokens(selector):
    s = str(selector or "").strip()
    out, buf, depth, quote = [], [], 0, None
    i = 0
    while i < len(s):
        ch = s[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "'\"":
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "[":
            depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch == "]" and depth:
            depth -= 1
            buf.append(ch)
            i += 1
            continue
        if depth == 0 and ch in "+~>":
            token = "".join(buf).strip()
            if token:
                out.append(token)
            buf = []
            out.append(ch)
            i += 1
            continue
        if depth == 0 and ch.isspace():
            token = "".join(buf).strip()
            if token:
                out.append(token)
                out.append(" ")
            buf = []
            while i < len(s) and s[i].isspace():
                i += 1
            continue
        buf.append(ch)
        i += 1
    token = "".join(buf).strip()
    if token:
        out.append(token)
    cleaned = []
    for item in out:
        if item in {">", "+", "~"} and cleaned and cleaned[-1] == " ":
            cleaned.pop()
        if item == " " and (not cleaned or cleaned[-1] in {" ", ">", "+", "~"}):
            continue
        cleaned.append(item)
    while cleaned and cleaned[-1] in {" ", ">", "+", "~"}:
        cleaned.pop()
    while cleaned and cleaned[0] in {" ", ">", "+", "~"}:
        cleaned.pop(0)
    return cleaned


def _match_compound(el, compound):
    s = str(compound or "").strip()
    if not s or ":" in s:
        return False
    tag = lname(el.tag)
    classes = [c for c in str(el.get("class") or "").split() if c]
    pos = 0
    n = len(s)
    if s[0] == "*":
        pos = 1
    elif s[0] not in "#.[":
        m = re.match(r"[A-Za-z_][\w-]*", s)
        if not m or tag != m.group(0).lower():
            return False
        pos = m.end()
    while pos < n:
        ch = s[pos]
        if ch == "#":
            m = re.match(r"#([\w-]+)", s[pos:])
            if not m or el.get("id") != m.group(1):
                return False
            pos += m.end()
        elif ch == ".":
            m = re.match(r"\.(-?[A-Za-z_][\w-]*)", s[pos:])
            if not m or m.group(1) not in classes:
                return False
            pos += m.end()
        elif ch == "[":
            end = s.find("]", pos + 1)
            if end < 0:
                return False
            expr = s[pos + 1:end].strip()
            m = re.fullmatch(r"([\w:-]+)\s*(?:([~^$*]?=)\s*(['\"]?)(.*?)\3)?", expr)
            if not m:
                return False
            attr = m.group(1)
            got = None
            for k, v in el.attrib.items():
                if attr_name_norm(k) == attr.lower():
                    got = str(v)
                    break
            if got is None:
                return False
            op, want = m.group(2), m.group(4)
            if op == "=":
                if got != want:
                    return False
            elif op == "~=":
                if want not in got.split():
                    return False
            elif op == "^=":
                if not got.startswith(want):
                    return False
            elif op == "$=":
                if not got.endswith(want):
                    return False
            elif op == "*=":
                if want not in got:
                    return False
            pos = end + 1
        else:
            return False
    return True


def _match_tokens(el, tokens, end_idx, parents):
    if end_idx < 0:
        return True
    if tokens[end_idx] in {" ", ">", "+", "~"}:
        return _match_tokens(el, tokens, end_idx - 1, parents)
    if not _match_compound(el, tokens[end_idx]):
        return False
    if end_idx == 0:
        return True
    comb = tokens[end_idx - 1]
    prev_idx = end_idx - 2
    parent = parents.get(el)
    if comb in {"+", "~"}:
        return False
    if comb == ">":
        return parent is not None and _match_tokens(parent, tokens, prev_idx, parents)
    probe = parent
    while probe is not None:
        if _match_tokens(probe, tokens, prev_idx, parents):
            return True
        probe = parents.get(probe)
    return False


def _selector_match(el, selector, parents):
    for group in _split_selector_groups(selector):
        tokens = _selector_tokens(group)
        if tokens and _match_tokens(el, tokens, len(tokens) - 1, parents):
            return True
    return False


RULE_VISUAL_PROPS = PRESENTATION | {"class", "style", "marker-start", "marker-mid", "marker-end", "paint-order", "text-anchor", "dominant-baseline", "font-style", "letter-spacing", "text-decoration"}
RULE_META_KEYS = {"selector", "selectors", "match", "target", "attributes", "properties", "styles", "set", "declarations", "comment", "name", "description"}


def _rule_kebab(name):
    s = str(name or "").strip()
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", s)
    return s.replace("_", "-").lower()


def _apply_one_rule_prop(el, prop, value, style):
    prop = _rule_kebab(prop)
    if prop not in RULE_VISUAL_PROPS or value is None:
        return False
    if prop == "class":
        el.set("class", str(value))
        return True
    if prop == "style":
        if isinstance(value, dict):
            changed = False
            for k, v in value.items():
                changed = _apply_one_rule_prop(el, k, v, style) or changed
            return changed
        changed = False
        for p, v, _imp in parse_inline(value):
            changed = _apply_one_rule_prop(el, p, v, style) or changed
        return changed
    text_value = str(value).strip()
    if not text_value or text_value.lower() in {"inherit", "initial", "unset"}:
        return False
    if prop in COLOR_PROPS and text_value.lower() not in {"none", "transparent", "currentcolor"} and not text_value.lower().startswith("url("):
        resolved = style.resolve_color(text_value)
        if resolved:
            text_value = resolved
    if prop in {"stroke-width", "font-size"}:
        num = number(text_value)
        if num is not None:
            text_value = _fmt(num)
    set_prop(el, prop, text_value, force_inline=True, important=True)
    return True


def _apply_explicit_rules(el, style, parents, stats):
    if not style.rules or not isinstance(el.tag, str) or lname(el.tag) in {"svg", "style", "title", "desc", "metadata", "defs"}:
        return
    for rule in style.rules:
        if not isinstance(rule, dict):
            continue
        selector = rule.get("selector") or rule.get("selectors") or rule.get("target")
        match = rule.get("match")
        if isinstance(match, dict):
            bits = []
            tag_name = match.get("tag") or match.get("element")
            if tag_name:
                bits.append(str(tag_name))
            if match.get("id"):
                bits.append("#" + str(match["id"]))
            for cls in str(match.get("class") or "").split():
                if cls:
                    bits.append("." + cls)
            for k, v in (match.get("attrs") or match.get("attributes") or {}).items():
                bits.append("[%s=%s]" % (k, v))
            if bits:
                selector = ("" if bits[0][:1].isalpha() or bits[0].startswith("*") else "*") + "".join(bits)
        if isinstance(selector, (list, tuple)):
            matched = any(_selector_match(el, s, parents) for s in selector)
        elif isinstance(selector, str) and selector.strip():
            matched = _selector_match(el, selector, parents)
        else:
            matched = False
        if not matched:
            continue
        attrs = None
        for key in ("attributes", "properties", "styles", "set", "declarations"):
            if isinstance(rule.get(key), dict):
                attrs = rule[key]
                break
        if attrs is None:
            attrs = {k: v for k, v in rule.items() if k not in RULE_META_KEYS}
        changed = False
        for k, v in attrs.items():
            changed = _apply_one_rule_prop(el, k, v, style) or changed
        if changed:
            stats["rules_applied"] = stats.get("rules_applied", 0) + 1


def rewrite_svg_styles(root, style, cmap):
    stats = {"colors_changed": 0, "css_blocks": 0, "rules_applied": 0}
    pm = parent_map(root)

    def in_defs(el):
        cur = el
        while cur is not None:
            if lname(cur.tag) == "defs":
                return True
            cur = pm.get(cur)
        return False

    series_taken = {}  # per document handled in order; mapping element id -> colour
    series_index = 0
    for el in list(root.iter()):
        if not isinstance(el.tag, str):
            continue
        tag = lname(el.tag)
        if tag == "style" and el.text:
            new = _rewrite_css(el.text, style, cmap)
            if new != el.text:
                stats["colors_changed"] += 1
                el.text = new
                stats["css_blocks"] += 1
            continue
        if el is root:
            continue
        pmap = pm
        sig = ancestor_signals(el, pmap)
        inside_defs = in_defs(el)

        # Series palette assignment is explicit and restarts for every figure.
        assigned_series = None
        if style.assign_series and style.series and tag in DRAWABLE and not inside_defs:
            target = style.series_target
            roles = []
            class_needle = None
            if isinstance(target, dict):
                roles = [norm_key(x) for x in target.get("roles", [])]
                class_needle = target.get("class_contains") or target.get("class")
            elif isinstance(target, str):
                roles = [norm_key(target)]
            elif isinstance(target, list):
                roles = [norm_key(x) for x in target]
            else:
                roles = ["data"]
            nsign = [norm_key(s) for s in sig]
            hit = any(r and any(r == x or r in x for x in nsign) for r in roles)
            if class_needle:
                hit = hit or any(norm_key(class_needle) in norm_key(c) for c in el.get("class", "").split())
            if not hit and role_of(el) == "data":
                hit = any(any(k in x for k in ("data", "series", "curve", "bar", "point", "marker")) for x in nsign)
            if hit:
                assigned_series = style.series[series_index % len(style.series)]
                series_index += 1

        # Inline CSS declarations.
        decls = parse_inline(el.get("style"))
        if decls:
            changed = False
            for d in decls:
                prop, val = d[0], d[1]
                if prop in COLOR_PROPS:
                    nv = _replace_colors_in_value(val, cmap)
                    if nv != val:
                        d[1] = nv
                        changed = True
                        stats["colors_changed"] += 1
                elif prop == "font-family" and (style.font_family or style.font_map):
                    nv = style.font_family or style.map_font(val)
                    if val != nv:
                        d[1] = nv
                        changed = True
                elif prop == "stroke-width" and not inside_defs:
                    rw = style.role_stroke(sig, role_of(el))
                    if rw is not None and val != _fmt(rw):
                        d[1] = _fmt(rw)
                        changed = True
                elif prop == "font-size" and tag in TEXT_TAGS and not inside_defs:
                    rw = style.role_size(sig, role_of(el))
                    if rw is not None and val != _fmt(rw):
                        d[1] = _fmt(rw)
                        changed = True
                elif prop == "stroke-dasharray" and not inside_defs:
                    rd = style.role_dash(sig)
                    if rd is not None and val != rd:
                        d[1] = rd
                        changed = True
            if changed:
                el.set("style", format_inline(decls))

        # Presentation attributes.
        for k in list(el.attrib):
            prop = lname(k)
            if prop in COLOR_PROPS:
                old = el.get(k)
                new = _replace_colors_in_value(old, cmap)
                if new != old:
                    el.set(k, new)
                    stats["colors_changed"] += 1
            elif prop == "font-family" and (style.font_family or style.font_map):
                nv = style.font_family or style.map_font(el.get(k))
                if el.get(k) != nv:
                    el.set(k, nv)

        if inside_defs:
            _apply_explicit_rules(el, style, pmap, stats)
            continue

        # Typography: every editable text/tspan is explicitly normalised.
        if tag in TEXT_TAGS:
            if style.font_family:
                set_prop(el, "font-family", style.font_family)
            fs = style.role_size(sig, role_of(el))
            if fs is not None:
                set_prop(el, "font-size", _fmt(fs))
            fw = style.role_weight(sig, role_of(el))
            if fw is not None:
                set_prop(el, "font-weight", str(fw))

        # Role colours take precedence, then explicit/nearest colour map already written above.
        rcolor = assigned_series or style.role_color(sig)
        if rcolor:
            current_fill = get_prop(el, "fill")
            current_stroke = get_prop(el, "stroke")
            if tag in TEXT_TAGS:
                set_prop(el, "fill", rcolor, force_inline=True)
            elif assigned_series:
                if current_stroke and (not current_fill or current_fill.lower() == "none" or tag in {"line", "polyline"}):
                    set_prop(el, "stroke", rcolor, force_inline=True)
                elif current_fill is not None:
                    set_prop(el, "fill", rcolor, force_inline=True)
                elif tag in {"line", "polyline"}:
                    set_prop(el, "stroke", rcolor, force_inline=True)
                else:
                    set_prop(el, "fill", rcolor, force_inline=True)
            else:
                if current_fill is not None or tag in {"rect", "circle", "ellipse", "polygon", "path", "use"}:
                    if current_fill is None or current_fill.lower() != "none":
                        set_prop(el, "fill", rcolor, force_inline=True)
                if current_stroke is not None and current_stroke.lower() != "none":
                    set_prop(el, "stroke", rcolor, force_inline=True)
        elif tag in TEXT_TAGS and style.text_color:
            cur = get_prop(el, "fill")
            if cur is None or cur.lower() == "black":
                set_prop(el, "fill", style.text_color)

        # Stroke widths, caps and dashes for drawn elements that have a visible stroke.
        if tag in DRAWABLE or tag in {"line", "polyline", "polygon"}:
            sw = style.role_stroke(sig, role_of(el))
            stroke_now = get_prop(el, "stroke")
            visible = stroke_now is not None and stroke_now.lower() not in {"none", "transparent"}
            if sw is not None and (visible or role_of(el) != "default"):
                set_prop(el, "stroke-width", _fmt(sw))
            if style.linecap:
                set_prop(el, "stroke-linecap", style.linecap)
            if style.linejoin:
                set_prop(el, "stroke-linejoin", style.linejoin)
            rd = style.role_dash(sig)
            if rd is not None:
                set_prop(el, "stroke-dasharray", rd)

        # Explicit rules are applied last so they win over generic role heuristics.
        _apply_explicit_rules(el, style, pmap, stats)
    return stats


def _full_canvas_rect(el, root_w=None, root_h=None):
    if lname(el.tag) != "rect":
        return False
    x = number(el.get("x", "0")) or 0
    y = number(el.get("y", "0")) or 0
    if abs(x) > 1e-6 or abs(y) > 1e-6:
        return False
    w, h = el.get("width", ""), el.get("height", "")
    if str(w).strip().strip("%") == "100" and str(h).strip().strip("%") == "100":
        return True
    nw, nh = number(w), number(h)
    if root_w and root_h and nw is not None and nh is not None:
        return abs(nw - root_w) < 2 and abs(nh - root_h) < 2
    return False


def normalise_canvas(root, style):
    if not style.canvas and not style.background:
        return {"changed": False}
    rec = {"changed": False, "from": {"width": root.get("width"), "height": root.get("height"), "viewBox": root.get("viewBox")}}
    old_w, old_h = number(root.get("width")), number(root.get("height"))
    w = style.canvas.get("width")
    h = style.canvas.get("height")
    if w and h:
        # Lock the output page without changing the source coordinate system.
        # Keeping the source viewBox lets the renderer fit the complete figure
        # uniformly into the target page (SVG preserveAspectRatio meet). Rewriting
        # the viewBox to the target size would leave smaller drawings shrunk in
        # one corner and could clip wider drawings at the right edge.
        if not root.get("viewBox") and old_w and old_h and old_w > 0 and old_h > 0:
            root.set("viewBox", f"0 0 {_fmt(old_w)} {_fmt(old_h)}")
        root.set("width", _fmt(w))
        root.set("height", _fmt(h))
        if not root.get("preserveAspectRatio"):
            root.set("preserveAspectRatio", "xMidYMid meet")
        rec["changed"] = True
        rec["fit"] = "uniform-contain-preserve-source-viewBox"
    bg = style.canvas.get("background") or style.background
    if bg:
        target = None
        for child in list(root):
            # A numeric full-canvas rectangle may refer to either the source or
            # the normalised canvas. Percent-sized rectangles cover both.
            if _full_canvas_rect(child, w or old_w, h or old_h) or (old_w and old_h and _full_canvas_rect(child, old_w, old_h)):
                target = child
                break
        if target is not None:
            # Resize only an already full-canvas background; never invent or
            # repurpose a scientific shape. This preserves drawable node counts.
            for key, value in (("x", "0"), ("y", "0"), ("width", "100%"), ("height", "100%")):
                target.set(key, value)
            target.set("fill", bg)
            if get_decl(target, "fill"):
                set_decl(target, "fill", bg, important=True)
            if target.get("data-figurelock-background") is None:
                target.set("data-figurelock-background", "true")
            # With a preserved source viewBox on a differently shaped page, the
            # rect covers only the viewBox area. Paint the root page with the same
            # colour so uniform-fit letterbox bands match the figure background.
            set_decl(root, "background-color", bg, important=False)
            root.set("data-figurelock-background", bg)
            rec["background_mode"] = "existing_full_canvas_rect"
        else:
            # SVG has no reliable root colour fill in every rasterizer. Keep a
            # standards-based hint on the root and disclose it, rather than
            # adding a drawable node that would change the figure's node count.
            set_decl(root, "background-color", bg, important=False)
            root.set("data-figurelock-background", bg)
            rec["background_mode"] = "root_declaration_only"
        rec["changed"] = True
    rec["to"] = {"width": root.get("width"), "height": root.get("height"), "viewBox": root.get("viewBox")}
    return rec


def normalise_root(root, style):
    if style.font_family:
        root.set("font-family", style.font_family)
        set_decl(root, "font-family", style.font_family, important=False)
    elif style.font_map:
        for k in list(root.attrib):
            if lname(k) == "font-family":
                root.set(k, style.map_font(root.get(k)))
        root_decl = get_decl(root, "font-family")
        if root_decl:
            set_decl(root, "font-family", style.map_font(root_decl), important=False)
    if style.linecap:
        root.set("stroke-linecap", style.linecap)
    if style.linejoin:
        root.set("stroke-linejoin", style.linejoin)


_NAMED_LOOKUP = {}
try:
    from .common import _NAMED_COLORS
    _NAMED_LOOKUP = _NAMED_COLORS
except Exception:
    pass
