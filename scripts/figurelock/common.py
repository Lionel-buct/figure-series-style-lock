"""Shared I/O, colour and style-normalisation helpers for FigureLock."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
from pathlib import Path

STYLE_SCHEMA = "figurelock-style/1"
ASSET_SCHEMA = "figurelock-assets/1"


def norm_key(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def slug(value):
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value).strip()).strip("-._")
    return s or "item"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 128), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def save_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False, allow_nan=False)
    p.write_text(text + "\n", encoding="utf-8", newline="\n")


def deep_merge(base, extra):
    if not isinstance(base, dict) or not isinstance(extra, dict):
        return copy.deepcopy(extra)
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def rel_posix(path, start):
    try:
        return Path(path).resolve().relative_to(Path(start).resolve()).as_posix()
    except Exception:
        return Path(path).name


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    if isinstance(value, str):
        m = re.match(r"^\s*(-?(?:\d+(?:\.\d*)?|\.\d+))", value)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                return None
    return None


# CSS named colours most likely to occur in scientific figures.
_NAMED_COLORS = {
    "aliceblue": "#F0F8FF", "antiquewhite": "#FAEBD7", "aqua": "#00FFFF",
    "aquamarine": "#7FFFD4", "azure": "#F0FFFF", "beige": "#F5F5DC",
    "bisque": "#FFE4C4", "black": "#000000", "blanchedalmond": "#FFEBCD",
    "blue": "#0000FF", "blueviolet": "#8A2BE2", "brown": "#A52A2A",
    "burlywood": "#DEB887", "cadetblue": "#5F9EA0", "chartreuse": "#7FFF00",
    "chocolate": "#D2691E", "coral": "#FF7F50", "cornflowerblue": "#6495ED",
    "cornsilk": "#FFF8DC", "crimson": "#DC143C", "cyan": "#00FFFF",
    "darkblue": "#00008B", "darkcyan": "#008B8B", "darkgoldenrod": "#B8860B",
    "darkgray": "#A9A9A9", "darkgreen": "#006400", "darkgrey": "#A9A9A9",
    "darkkhaki": "#BDB76B", "darkmagenta": "#8B008B", "darkolivegreen": "#556B2F",
    "darkorange": "#FF8C00", "darkorchid": "#9932CC", "darkred": "#8B0000",
    "darksalmon": "#E9967A", "darkseagreen": "#8FBC8F", "darkslateblue": "#483D8B",
    "darkslategray": "#2F4F4F", "darkslategrey": "#2F4F4F", "darkturquoise": "#00CED1",
    "darkviolet": "#9400D3", "deeppink": "#FF1493", "deepskyblue": "#00BFFF",
    "dimgray": "#696969", "dimgrey": "#696969", "dodgerblue": "#1E90FF",
    "firebrick": "#B22222", "floralwhite": "#FFFAF0", "forestgreen": "#228B22",
    "fuchsia": "#FF00FF", "gainsboro": "#DCDCDC", "ghostwhite": "#F8F8FF",
    "gold": "#FFD700", "goldenrod": "#DAA520", "gray": "#808080",
    "green": "#008000", "greenyellow": "#ADFF2F", "grey": "#808080",
    "honeydew": "#F0FFF0", "hotpink": "#FF69B4", "indianred": "#CD5C5C",
    "indigo": "#4B0082", "ivory": "#FFFFF0", "khaki": "#F0E68C",
    "lavender": "#E6E6FA", "lavenderblush": "#FFF0F5", "lawngreen": "#7CFC00",
    "lemonchiffon": "#FFFACD", "lightblue": "#ADD8E6", "lightcoral": "#F08080",
    "lightcyan": "#E0FFFF", "lightgoldenrodyellow": "#FAFAD2", "lightgray": "#D3D3D3",
    "lightgreen": "#90EE90", "lightgrey": "#D3D3D3", "lightpink": "#FFB6C1",
    "lightsalmon": "#FFA07A", "lightseagreen": "#20B2AA", "lightskyblue": "#87CEFA",
    "lightslategray": "#778899", "lightslategrey": "#778899", "lightsteelblue": "#B0C4DE",
    "lightyellow": "#FFFFE0", "lime": "#00FF00", "limegreen": "#32CD32",
    "linen": "#FAF0E6", "magenta": "#FF00FF", "maroon": "#800000",
    "mediumaquamarine": "#66CDAA", "mediumblue": "#0000CD", "mediumorchid": "#BA55D3",
    "mediumpurple": "#9370DB", "mediumseagreen": "#3CB371", "mediumslateblue": "#7B68EE",
    "mediumspringgreen": "#00FA9A", "mediumturquoise": "#48D1CC", "mediumvioletred": "#C71585",
    "midnightblue": "#191970", "mintcream": "#F5FFFA", "mistyrose": "#FFE4E1",
    "moccasin": "#FFE4B5", "navajowhite": "#FFDEAD", "navy": "#000080",
    "oldlace": "#FDF5E6", "olive": "#808000", "olivedrab": "#6B8E23",
    "orange": "#FFA500", "orangered": "#FF4500", "orchid": "#DA70D6",
    "palegoldenrod": "#EEE8AA", "palegreen": "#98FB98", "paleturquoise": "#AFEEEE",
    "palevioletred": "#DB7093", "papayawhip": "#FFEFD5", "peachpuff": "#FFDAB9",
    "peru": "#CD853F", "pink": "#FFC0CB", "plum": "#DDA0DD",
    "powderblue": "#B0E0E6", "purple": "#800080", "rebeccapurple": "#663399",
    "red": "#FF0000", "rosybrown": "#BC8F8F", "royalblue": "#4169E1",
    "saddlebrown": "#8B4513", "salmon": "#FA8072", "sandybrown": "#F4A460",
    "seagreen": "#2E8B57", "seashell": "#FFF5EE", "sienna": "#A0522D",
    "silver": "#C0C0C0", "skyblue": "#87CEEB", "slateblue": "#6A5ACD",
    "slategray": "#708090", "slategrey": "#708090", "snow": "#FFFAFA",
    "springgreen": "#00FF7F", "steelblue": "#4682B4", "tan": "#D2B48C",
    "teal": "#008080", "thistle": "#D8BFD8", "tomato": "#FF6347",
    "turquoise": "#40E0D0", "violet": "#EE82EE", "wheat": "#F5DEB3",
    "white": "#FFFFFF", "whitesmoke": "#F5F5F5", "yellow": "#FFFF00",
    "yellowgreen": "#9ACD32",
}


def normalize_color(value):
    """Return canonical uppercase #RRGGBB(A), or None when not a colour."""
    if not isinstance(value, str):
        return None
    s = value.strip().lower()
    if not s or s.startswith("url(") or s in {"none", "transparent", "inherit", "currentcolor"}:
        return None
    if s in _NAMED_COLORS:
        return _NAMED_COLORS[s]
    m = re.fullmatch(r"#([0-9a-f]{3,8})", s)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(ch * 2 for ch in h)
        if len(h) == 6:
            return "#" + h.upper()
        if len(h) == 8:
            return "#" + h.upper()
        return None
    m = re.fullmatch(r"rgba?\(\s*([^)]+)\s*\)", s)
    if m:
        parts = [p.strip() for p in re.split(r"[,/\s]+", m.group(1)) if p.strip()]
        if len(parts) >= 3:
            rgb = []
            for p in parts[:3]:
                try:
                    v = round(float(p[:-1]) * 2.55) if p.endswith("%") else round(float(p))
                except ValueError:
                    return None
                rgb.append(max(0, min(255, v)))
            alpha = 255
            if len(parts) > 3:
                try:
                    a = float(parts[3][:-1]) / 100 if parts[3].endswith("%") else float(parts[3])
                    alpha = max(0, min(255, round(a * 255)))
                except ValueError:
                    alpha = 255
            return "#" + "".join(f"{x:02X}" for x in rgb) + (f"{alpha:02X}" if alpha < 255 else "")
    return None


def rgb_tuple(color):
    c = normalize_color(color)
    if not c:
        return None
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _lab(rgb):
    vals = []
    for x in rgb:
        x = x / 255.0
        vals.append(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4)
    r, g, b = vals
    x = (r * 0.4124564 + g * 0.3575761 + b * 0.1804375) / 0.95047
    y = (r * 0.2126729 + g * 0.7151522 + b * 0.0721750)
    z = (r * 0.0193339 + g * 0.1191920 + b * 0.9503041) / 1.08883
    d = 6 / 29

    def f(t):
        return t ** (1 / 3) if t > d ** 3 else t / (3 * d * d) + 4 / 29

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def color_distance(a, b):
    ta, tb = rgb_tuple(a), rgb_tuple(b)
    if ta is None or tb is None:
        return 1e9
    la, lb = _lab(ta), _lab(tb)
    return sum((x - y) ** 2 for x, y in zip(la, lb)) ** 0.5


def _find_cat(raw, names):
    if not isinstance(raw, dict):
        return None
    wanted = {norm_key(x) for x in names}
    for k, v in raw.items():
        if norm_key(k) in wanted:
            return v
    return None


def _palette_value(v, tokens):
    if isinstance(v, str):
        c = normalize_color(v)
        if c:
            return c
        key = norm_key(v)
        if key in tokens:
            return tokens[key]
        for name, color in tokens.items():
            if norm_key(name) == key:
                return color
        return None
    if isinstance(v, dict):
        for key in ("value", "hex", "color", "colour", "fill", "stroke", "primary"):
            if key in v:
                c = _palette_value(v[key], tokens)
                if c:
                    return c
    return None


def _font_key(value):
    return re.sub(r"\s+", " ", str(value or "").strip().strip("'\"")).casefold()

def _canonical_family(value):
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        parts = [str(v).strip() for v in value if str(v).strip()]
        return ", ".join(parts) if parts else None
    if isinstance(value, dict):
        for key in ("font_family", "fontFamily", "family", "families", "stack", "primary"):
            if key in value:
                got = _canonical_family(value[key])
                if got:
                    return got
    return None


_ROLE_SYNONYMS = {
    "title": "title", "heading": "title", "h1": "title",
    "subtitle": "subtitle", "subheading": "subtitle",
    "axis": "axis", "axis_title": "axis", "axistitle": "axis", "axislabel": "axis", "label": "label",
    "tick": "tick", "ticks": "tick", "ticklabel": "tick",
    "legend": "legend", "key": "legend",
    "annotation": "annotation", "note": "annotation", "callout": "annotation",
    "footnote": "footnote", "footer": "footnote", "caption": "footnote",
    "small": "small", "body": "label", "default": "default", "normal": "label",
    "grid": "grid", "gridline": "grid", "frame": "frame", "border": "frame", "outline": "frame",
    "data": "data", "series": "data", "curve": "data", "line": "data", "bar": "data",
    "reference": "reference", "ref": "reference", "baseline": "reference", "guide": "reference",
    "fit": "fit", "bounds": "bounds", "bound": "bounds",
    "axisline": "axis", "axislines": "axis", "annotationline": "annotation",
}


def canon_role(value):
    n = norm_key(value)
    return _ROLE_SYNONYMS.get(n, n)


class StyleModel:
    """Flexible normaliser from common style JSON vocabularies to a stable schema."""

    def __init__(self, raw=None, source=None, source_kind="file", warnings=None):
        raw = raw if isinstance(raw, dict) else {}
        self.raw = copy.deepcopy(raw)
        self.source = source
        self.source_kind = source_kind
        self.warnings = list(warnings or [])
        self.tokens = {}
        self.token_roles = {}
        self.series = []
        self.background = None
        self.text_color = None
        self.foreground = None
        self.roles = {}
        self.remap = {}
        self.font_map = {}
        self.font_family = None
        self.font_fallbacks = []
        self.font_sizes = {}
        self.font_weight = None
        self.font_weights = {}
        self.rules = []
        self.strokes = {}
        self.dashes = {}
        self.linecap = None
        self.linejoin = None
        self.canvas = {}
        self.placement = {"mode": "fit-bbox", "preserve_aspect": True}
        self.assign_series = False
        self.series_target = None
        self.name = raw.get("name") or raw.get("title")
        self._parse(raw)

    def _parse_palette_item(self, key, value):
        nk = norm_key(key)
        if isinstance(value, list):
            vals = []
            named = []
            for item in value:
                if isinstance(item, dict):
                    c = _palette_value(item, self.tokens)
                    name = item.get("name") or item.get("key") or item.get("token") or item.get("id")
                    if c and name:
                        named.append((str(name), c))
                    elif c:
                        vals.append(c)
                else:
                    c = normalize_color(item)
                    if c:
                        vals.append(c)
            if vals and any(w in nk for w in ("series", "categorical", "qualitative", "order", "sequence", "chart")):
                self.series.extend(x for x in vals if x not in self.series)
                for _name, c in named:
                    if c not in self.series:
                        self.series.append(c)
            elif vals and nk in {"palette", "colors", "colours", "theme"}:
                positional = ("primary", "secondary", "accent", "neutral", "text", "muted", "grid", "surface")
                for i, c in enumerate(vals):
                    self.tokens[f"color{i + 1}"] = c
                    if i < len(positional):
                        self.tokens.setdefault(positional[i], c)
                # Ordered palettes also provide a default categorical order for explicit series assignment.
                self.series.extend(x for x in vals if x not in self.series)
            for name, c in named:
                self.tokens[name] = c
                nkn = norm_key(name)
                if nkn in {"background", "bg", "paper", "surface"}:
                    self.background = c
                elif nkn in {"text", "foreground", "ink"}:
                    self.text_color = c
            return
        if not isinstance(value, dict):
            c = _palette_value(value, self.tokens)
            if not c:
                return
            if nk in {"background", "bg", "canvas", "paper", "page"}:
                self.background = c
            elif nk in {"text", "foreground", "fg", "font", "fontcolor", "ink"}:
                if nk in {"foreground", "fg"}:
                    self.foreground = c
                self.text_color = c
                self.tokens[key] = c
            elif any(w in nk for w in ("series", "categorical", "qualitative", "order")):
                if c not in self.series:
                    self.series.append(c)
            else:
                self.tokens[str(key)] = c
            return
        # Nested palette containers.
        for sub in ("colors", "colours", "tokens", "series", "categorical", "qualitative", "semantic"):
            if sub in value:
                if sub in ("series", "categorical", "qualitative") and isinstance(value[sub], list):
                    for x in value[sub]:
                        c = normalize_color(x)
                        if c and c not in self.series:
                            self.series.append(c)
                else:
                    self._parse_palette_item(sub if sub in ("colors", "colours", "tokens") else key, value[sub])
        c = _palette_value(value, self.tokens)
        if c:
            if nk in {"background", "bg"}:
                self.background = c
            elif nk in {"text", "foreground", "fg", "font", "fontcolor", "ink"}:
                self.text_color = c
                self.tokens[str(key)] = c
            else:
                self.tokens[str(key)] = c
        for prop in ("stroke", "outline"):
            if prop in value and normalize_color(value[prop]):
                self.strokes.setdefault("icon", normalize_color(value[prop]))
        if isinstance(value.get("stroke_width"), (int, float)):
            self.strokes.setdefault("icon", float(value["stroke_width"]))

    def _parse(self, raw):
        # Already canonical output of a previous FigureLock run.
        if str(raw.get("schema_version", "")).startswith("figurelock-style") and isinstance(raw.get("palette"), dict):
            pal = raw["palette"]
            if isinstance(pal.get("tokens"), dict):
                self.tokens = {str(k): normalize_color(v) for k, v in pal["tokens"].items() if normalize_color(v)}
            for direct_key in ("reference", "annotation"):
                direct_color = normalize_color(pal.get(direct_key))
                if direct_color and direct_key not in {norm_key(k) for k in self.tokens}:
                    self.tokens[direct_key] = direct_color
            if isinstance(pal.get("roles"), dict):
                self.roles = {norm_key(k): _palette_value(v, self.tokens) for k, v in pal["roles"].items()}
            self.series = [normalize_color(x) for x in pal.get("series", []) if normalize_color(x)]
            self.background = normalize_color(pal.get("background"))
            self.text_color = normalize_color(pal.get("text"))
            self.foreground = normalize_color(pal.get("foreground"))
            typo = raw.get("typography", {}) if isinstance(raw.get("typography"), dict) else {}
            self.font_family = _canonical_family(typo.get("font_family") or typo.get("font_stack"))
            if isinstance(typo.get("sizes"), dict):
                self.font_sizes = {canon_role(k): number(v) for k, v in typo["sizes"].items() if number(v) is not None}
            self.font_weight = typo.get("font_weight")
            if isinstance(typo.get("weights"), dict):
                self.font_weights = {canon_role(k): v for k, v in typo["weights"].items() if v not in (None, "")}
            strokes = raw.get("strokes", {})
            if isinstance(strokes, dict):
                self.strokes = {canon_role(k): number(v) for k, v in strokes.items() if number(v) is not None}
            elif number(strokes) is not None:
                self.strokes = {"default": number(strokes)}
            dashes = raw.get("dash_patterns") or raw.get("dashes") or {}
            if isinstance(dashes, dict):
                self.dashes = {canon_role(k): str(v) for k, v in dashes.items() if v not in (None, "", [], "none")}
            self.linecap = raw.get("linecap")
            self.linejoin = raw.get("linejoin")
            if isinstance(raw.get("canvas"), dict):
                self.canvas = copy.deepcopy(raw["canvas"])
            elif isinstance(raw.get("canvas"), str):
                m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[xX×*]\s*(\d+(?:\.\d+)?)\s*", raw["canvas"])
                if m:
                    self.canvas = {"width": float(m.group(1)), "height": float(m.group(2))}
            if isinstance(raw.get("rules"), list):
                self.rules = [copy.deepcopy(x) for x in raw["rules"] if isinstance(x, dict)]
            if isinstance(raw.get("placement"), dict):
                self.placement.update(raw["placement"])
            self.assign_series = bool(raw.get("assign_series"))
            self.series_target = raw.get("series_target")
            rm = raw.get("remap", {})
            if isinstance(rm, dict):
                for k, v in rm.items():
                    old = normalize_color(k)
                    new = self.resolve_color(v)
                    if old and new:
                        self.remap[old] = new
            fm = raw.get("font_map") or raw.get("fontMap") or {}
            if isinstance(fm, dict):
                for src, dst in fm.items():
                    d = _canonical_family(dst)
                    if str(src).strip() and d:
                        self.font_map[_font_key(src)] = d
            return

        # Palette and semantic colours.
        pal = _find_cat(raw, ["palette", "colors", "colours", "color_scheme", "colourscheme", "theme", "color_tokens", "colortokens"])
        if isinstance(pal, list):
            for item in pal:
                if isinstance(item, dict):
                    c = _palette_value(item, self.tokens)
                    name = item.get("name") or item.get("key") or item.get("token") or item.get("id")
                    if c and name:
                        self.tokens[str(name)] = c
                        nkn = norm_key(name)
                        if nkn in {"background", "bg", "paper", "surface"}:
                            self.background = c
                        elif nkn in {"text", "foreground", "ink"}:
                            self.text_color = c
                    elif c and c not in self.series:
                        self.series.append(c)
                else:
                    c = normalize_color(item)
                    if c and c not in self.series:
                        self.series.append(c)
        elif isinstance(pal, dict):
            for k, v in pal.items():
                self._parse_palette_item(k, v)
        # Some style files put named colours directly at top level.
        reserved = {"name", "title", "description", "version", "schema", "schema_version"}
        for k, v in raw.items():
            if norm_key(k) in reserved:
                continue
            c = normalize_color(v)
            if c and norm_key(k) not in {"background", "bg", "stroke", "fill"}:
                self.tokens.setdefault(str(k), c)
        bg = _find_cat(raw, ["background", "background_color", "bg", "bgcolor"])
        if normalize_color(bg):
            self.background = normalize_color(bg)
        for key in ("text_color", "textcolor", "foreground", "foreground_color"):
            if normalize_color(raw.get(key)):
                self.text_color = normalize_color(raw[key])
        if self.background and "background" not in {norm_key(k) for k in self.tokens}:
            self.tokens["background"] = self.background
        if self.text_color and "text" not in {norm_key(k) for k in self.tokens}:
            self.tokens["text"] = self.text_color

        roles = _find_cat(raw, ["semantic_roles", "semanticroles", "role_colors", "rolecolors", "color_roles", "colorroles",
                                 "semantic_role_colors", "semanticrolecolors", "semantic_color_roles", "object_type_colors",
                                 "objecttypecolors", "object_type_colours", "semantic_colors", "semanticcolors",
                                 "role_palette", "rolepalette", "token_roles", "tokenroles"])
        if isinstance(roles, dict):
            for k, v in roles.items():
                if isinstance(v, str) and v.lower() in self.tokens:
                    c = self.tokens[v.lower()]
                else:
                    c = _palette_value(v, self.tokens)
                if c:
                    self.roles[norm_key(k)] = c

        # Explicit colour remapping.
        rm = _find_cat(raw, ["remap", "color_remap", "colorremap", "colour_remap", "colourremap", "replace_colors",
                              "replacecolors", "color_replacements", "colorreplacements", "palette_remap", "paletteremap"])
        if isinstance(rm, list):
            for item in rm:
                if not isinstance(item, dict):
                    continue
                src = item.get("from") or item.get("old") or item.get("source") or item.get("original")
                dst = item.get("to") or item.get("new") or item.get("target") or item.get("replacement")
                old = normalize_color(src)
                new = self.resolve_color(dst)
                if old and new:
                    self.remap[old] = new
        elif isinstance(rm, dict):
            for src, dst in rm.items():
                old = normalize_color(src)
                new = self.resolve_color(dst)
                if old and new:
                    self.remap[old] = new

        # Optional explicit font-family map. A universal typography.font_family
        # still takes precedence during application.
        fm = _find_cat(raw, ["font_map", "fontmap", "font_replace", "fontreplace", "字体映射"])
        if isinstance(fm, dict):
            for src, dst in fm.items():
                d = _canonical_family(dst)
                if str(src).strip() and d:
                    self.font_map[_font_key(src)] = d

        # Typography.
        typo = _find_cat(raw, ["typography", "fonts", "font", "typeface", "text_style", "textstyle", "font_rules", "fontrules"])
        if isinstance(typo, str):
            self.font_family = _canonical_family(typo)
        elif isinstance(typo, dict):
            self.font_family = _canonical_family(typo)
            for key in ("fallbacks", "fallback", "font_fallbacks"):
                if isinstance(typo.get(key), list):
                    self.font_fallbacks = [str(x).strip() for x in typo[key] if str(x).strip()]
            sizes = None
            for key in ("sizes", "font_sizes", "fontsizes", "size_map", "sizemap", "font_size_map", "fontsizemap", "hierarchy", "levels"):
                if isinstance(typo.get(key), dict):
                    sizes = typo[key]
                    break
            if sizes is None:
                sizes = {}
                for k, v in typo.items():
                    if number(v) is not None and any(w in norm_key(k) for w in ("size", "title", "label", "tick", "axis", "legend", "annotation", "footnote", "subtitle", "small")):
                        kk = norm_key(k).replace("fontsize", "").replace("size", "")
                        if kk:
                            sizes[kk] = v
            for k, v in sizes.items():
                n = number(v)
                if n is not None:
                    self.font_sizes[canon_role(k)] = n
            self.font_weight = typo.get("weight") or typo.get("font_weight") or typo.get("fontWeight")
            for wk in ("weights", "font_weights", "fontweights", "weight_map", "weightmap"):
                if isinstance(typo.get(wk), dict):
                    self.font_weights.update({canon_role(k): v for k, v in typo[wk].items() if v not in (None, "")})
                    break
        for key in ("font_family", "fontfamily"):
            if raw.get(key):
                self.font_family = _canonical_family(raw[key])
        for key in ("font_size", "fontsize"):
            if number(raw.get(key)) is not None:
                self.font_sizes.setdefault("default", number(raw[key]))
        # Top-level size/weight tables often accompany a separate font-family declaration.
        top_sizes = _find_cat(raw, ["font_sizes", "fontsizes", "font_size_map", "fontsizemap", "type_scale", "typescale"])
        if isinstance(top_sizes, dict):
            for k, v in top_sizes.items():
                n = number(v)
                if n is not None:
                    self.font_sizes.setdefault(canon_role(k), n)
        top_weights = _find_cat(raw, ["font_weights", "fontweights", "type_weights", "typeweights"])
        if isinstance(top_weights, dict):
            for k, v in top_weights.items():
                if v not in (None, ""):
                    self.font_weights.setdefault(canon_role(k), v)

        # Stroke widths.
        stroke_cat = _find_cat(raw, ["strokes", "stroke_widths", "strokewidths", "line_widths", "linewidths", "widths"])
        if isinstance(stroke_cat, dict):
            for k, v in stroke_cat.items():
                n = number(v)
                if n is not None:
                    kk = canon_role(k)
                    if kk in {"width", "default", "stroke"}:
                        kk = "default"
                    elif kk == "gridwidth":
                        kk = "grid"
                    self.strokes[kk] = n
        elif number(stroke_cat) is not None:
            self.strokes["default"] = number(stroke_cat)
        stroke_obj = _find_cat(raw, ["stroke", "line", "lines"])
        if isinstance(stroke_obj, (int, float, str)) and number(stroke_obj) is not None:
            self.strokes.setdefault("default", number(stroke_obj))
        elif isinstance(stroke_obj, dict):
            for k, v in stroke_obj.items():
                nk = norm_key(k)
                n = number(v)
                if n is not None and (nk in {"width", "default", "strokewidth"} or "width" in nk or nk in {"frame", "axis", "data", "reference", "grid", "fit", "bounds", "icon"}):
                    kk = canon_role(nk.replace("width", ""))
                    if nk in {"width", "strokewidth"}:
                        kk = "default"
                    elif nk == "gridwidth":
                        kk = "grid"
                    self.strokes[kk] = n
                elif nk in {"linecap", "cap", "linejoin", "join"}:
                    if nk in {"linecap", "cap"}:
                        self.linecap = str(v)
                    else:
                        self.linejoin = str(v)
        for key in ("stroke_width", "strokewidth", "line_width", "linewidth"):
            if number(raw.get(key)) is not None:
                self.strokes.setdefault("default", number(raw[key]))
        for key in ("linecap", "stroke_linecap"):
            if raw.get(key):
                self.linecap = str(raw[key])
        for key in ("linejoin", "stroke_linejoin"):
            if raw.get(key):
                self.linejoin = str(raw[key])

        dash_cat = _find_cat(raw, ["dash_patterns", "dashpatterns", "dashes", "dash", "dasharrays", "line_styles", "linestyles"])
        if isinstance(dash_cat, str):
            self.dashes["reference"] = dash_cat
        elif isinstance(dash_cat, dict):
            for k, v in dash_cat.items():
                if isinstance(v, (str, list)) and v not in ("", "none", "solid"):
                    self.dashes[canon_role(k)] = ",".join(str(x) for x in v) if isinstance(v, list) else str(v)

        # Canvas and placement.
        canvas = _find_cat(raw, ["canvas", "page", "artboard", "figure_size", "figuresize"])
        if canvas is None and number(raw.get("width")) and number(raw.get("height")):
            self.canvas["width"], self.canvas["height"] = number(raw.get("width")), number(raw.get("height"))
        if isinstance(canvas, str):
            m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[xX×*]\s*(\d+(?:\.\d+)?)\s*", canvas)
            if m:
                self.canvas["width"], self.canvas["height"] = float(m.group(1)), float(m.group(2))
        if isinstance(canvas, dict):
            w = number(canvas.get("width") or canvas.get("w"))
            h = number(canvas.get("height") or canvas.get("h"))
            if w and h and w > 0 and h > 0:
                self.canvas["width"], self.canvas["height"] = w, h
            bgc = normalize_color(canvas.get("background") or canvas.get("background_color") or canvas.get("bg"))
            if bgc:
                self.canvas["background"] = bgc
                self.background = bgc
        elif isinstance(canvas, (list, tuple)) and len(canvas) == 2 and all(number(x) for x in canvas):
            self.canvas["width"], self.canvas["height"] = number(canvas[0]), number(canvas[1])
        if self.background:
            self.canvas.setdefault("background", self.background)

        placement = _find_cat(raw, ["placement", "asset_placement", "assetplacement", "fit", "fit_mode", "fitmode"])
        if isinstance(placement, str):
            self.placement["mode"] = placement
        elif isinstance(placement, dict):
            for k, v in placement.items():
                if norm_key(k) in {"mode", "fit", "fitmode"}:
                    self.placement["mode"] = str(v)
                elif norm_key(k) in {"preserveaspect", "preserveaspectratio", "keepaspect"}:
                    self.placement["preserve_aspect"] = bool(v)
        self.assign_series = bool(raw.get("assign_series") or raw.get("assign_colors") or raw.get("auto_palette"))
        self.series_target = _find_cat(raw, ["series_target", "seriestarget", "series_role", "seriesrole", "apply_to", "applyto"])
        raw_rules = _find_cat(raw, ["rules", "style_rules", "stylerules", "element_rules", "elementrules", "object_rules", "objectrules", "assignments"])
        if isinstance(raw_rules, list):
            self.rules = [copy.deepcopy(x) for x in raw_rules if isinstance(x, dict)]
        elif isinstance(raw_rules, dict):
            self.rules = [{"selector": k, "attributes": copy.deepcopy(v)} for k, v in raw_rules.items() if isinstance(v, dict)]
        if self.series_target:
            self.assign_series = True

        if not any([self.tokens, self.series, self.roles, self.font_family, self.font_sizes, self.strokes, self.canvas]):
            self.warnings.append("style object contained no recognisable colour, typography, stroke or canvas settings")

    def map_font(self, value):
        if not isinstance(value, str) or not self.font_map:
            return value
        whole = self.font_map.get(_font_key(value))
        if whole:
            return whole
        parts = [p.strip() for p in value.split(",")]
        mapped = [self.font_map.get(_font_key(part), part) for part in parts]
        return ", ".join(p for p in mapped if p)

    def resolve_color(self, value):
        c = normalize_color(value)
        if c:
            return c
        if isinstance(value, str):
            direct = self.tokens.get(value.strip())
            if direct:
                return direct
            nk = norm_key(value)
            if nk in self.tokens:
                return self.tokens.get(nk)
            for k, tok in self.tokens.items():
                if norm_key(k) == nk:
                    return tok
            return None
        if isinstance(value, dict):
            return _palette_value(value, self.tokens)
        return None

    @property
    def palette_colors(self):
        vals = []
        for c in [*self.tokens.values(), *self.series, self.roles.values(), self.background, self.text_color, self.foreground]:
            if c and c not in vals:
                vals.append(c)
        return vals

    def nearest_color(self, color, exclude_background=True):
        c = normalize_color(color)
        if not c:
            return None
        choices = []
        for name, val in self.tokens.items():
            if exclude_background and norm_key(name) in {"background", "bg", "paper", "page", "surface"}:
                continue
            if norm_key(name) in {"white"} and exclude_background:
                continue
            choices.append((name, val))
        for c2 in self.series:
            if c2 not in [x[1] for x in choices]:
                choices.append((f"series-{len(choices) + 1}", c2))
        if not choices:
            return None
        return min(choices, key=lambda item: color_distance(c, item[1]))[1]

    def role_color(self, signals):
        sig = [norm_key(s) for s in signals if s]
        for k in sorted(self.roles, key=len, reverse=True):
            if k and any(k == s or (len(k) >= 3 and k in s) for s in sig):
                return self.roles[k]
        for k in sorted(self.tokens, key=lambda x: len(norm_key(x)), reverse=True):
            nk = norm_key(k)
            if len(nk) >= 3 and nk not in {"primary", "secondary", "accent", "background", "foreground", "text", "neutral", "black", "white"}:
                if any(nk == s or nk in s for s in sig):
                    return self.tokens[k]
        return None

    def role_size(self, signals, tag_role=None):
        sig = [norm_key(s) for s in signals if s]
        if tag_role:
            sig.insert(0, norm_key(tag_role))
        for role in ("title", "subtitle", "annotation", "legend", "tick", "footnote", "axis", "label", "small", "default"):
            if role in sig and role in self.font_sizes:
                return self.font_sizes[role]
        for k in sorted(self.font_sizes, key=len, reverse=True):
            if len(k) >= 3 and any(k in s for s in sig):
                return self.font_sizes[k]
        return self.font_sizes.get("default")

    def role_weight(self, signals, tag_role=None):
        if not self.font_weights:
            return self.font_weight
        sig = [norm_key(s) for s in signals if s]
        if tag_role:
            sig.insert(0, norm_key(tag_role))
        for role in ("title", "subtitle", "annotation", "legend", "tick", "footnote", "axis", "label", "small", "default"):
            if role in sig and role in self.font_weights:
                return self.font_weights[role]
        for k in sorted(self.font_weights, key=len, reverse=True):
            if len(k) >= 3 and any(k in s for s in sig):
                return self.font_weights[k]
        return self.font_weight or self.font_weights.get("default")

    def role_stroke(self, signals, tag_role=None):
        sig = [norm_key(s) for s in signals if s]
        if tag_role:
            sig.insert(0, norm_key(tag_role))
        for role in ("grid", "frame", "axis", "reference", "fit", "bounds", "annotation", "data", "icon", "default"):
            if any(role in s for s in sig) and role in self.strokes:
                return self.strokes[role]
        for k in sorted(self.strokes, key=len, reverse=True):
            if len(k) >= 3 and any(k in s for s in sig):
                return self.strokes[k]
        return self.strokes.get("default")

    def role_dash(self, signals):
        sig = [norm_key(s) for s in signals if s]
        if any("grid" in s for s in sig) and "grid" in self.dashes:
            return self.dashes["grid"]
        for role in ("reference", "fit", "bounds", "annotation", "guide"):
            if any(role in s for s in sig) and role in self.dashes:
                return self.dashes[role]
        return None

    def to_config(self, input_root=None):
        family = self.font_family
        if family and self.font_fallbacks:
            known = [x.strip().strip("'\"").lower() for x in family.split(",")]
            extra = [x for x in self.font_fallbacks if x.lower() not in known]
            if extra:
                family = ", ".join([family, *extra])
        return {
            "schema_version": STYLE_SCHEMA,
            "name": self.name or "figurelock-canonical-style",
            "palette": {
                "tokens": copy.deepcopy(self.tokens),
                "series": list(self.series),
                "reference": self.tokens.get("reference"),
                "annotation": self.tokens.get("annotation"),
                "roles": {k: v for k, v in self.roles.items()},
                "text": self.text_color,
                "foreground": self.foreground,
                "background": self.background,
            },
            "typography": {"font_family": family, "font_weight": self.font_weight, "weights": copy.deepcopy(self.font_weights), "sizes": copy.deepcopy(self.font_sizes)},
            "strokes": copy.deepcopy(self.strokes),
            "rules": copy.deepcopy(self.rules),
            "dash_patterns": copy.deepcopy(self.dashes),
            "linecap": self.linecap,
            "linejoin": self.linejoin,
            "canvas": copy.deepcopy(self.canvas),
            "placement": copy.deepcopy(self.placement),
            "remap": copy.deepcopy(self.remap),
            "font_map": copy.deepcopy(self.font_map),
            "assign_series": self.assign_series,
            "series_target": self.series_target,
            "source": {"kind": self.source_kind, "path": rel_posix(self.source, input_root) if self.source and input_root else self.source, "sha256": sha256_file(self.source) if self.source and Path(self.source).is_file() else None},
            "reuse": {"entry": "scripts/figurelock.py run", "override": "pass this file via --style-config or place it as style.json in a new case", "unknown_dimensions": "null/absent means untouched"},
            "warnings": list(self.warnings),
        }


def merge_style_overrides(raw, override):
    """Merge a user override; a top-level canonical palette replaces by key."""
    if not isinstance(override, dict):
        return raw
    return deep_merge(raw if isinstance(raw, dict) else {}, override)


_figurelock_original_palette_item = StyleModel._parse_palette_item


def _parse_palette_item_with_wrappers(self, key, value):
    nk = norm_key(key)
    # Any nested mapping that is not itself a colour object is a named token table.
    # This covers palette.colors={primary:...}, palette.tokens={...}, and deeper groups.
    if isinstance(value, dict) and not _palette_value(value, self.tokens):
        if isinstance(value.get("values"), (list, dict)) and nk in {"series", "categorical", "qualitative"}:
            self._parse_palette_item(key, value["values"])
            return
        for subk, subv in value.items():
            self._parse_palette_item(subk, subv)
        return
    return _figurelock_original_palette_item(self, key, value)


StyleModel._parse_palette_item = _parse_palette_item_with_wrappers
