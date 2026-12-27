"""SVG preview rendering with honest converter reporting and a small stdlib fallback."""

from __future__ import annotations

import importlib.util
import glob
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

from .common import normalize_color, number
from .svg_ops import lname, parse_inline, parse_svg_file


def png_info(path):
    try:
        data = Path(path).read_bytes()
    except OSError:
        return {"exists": False}
    sig = data[:8] == b"\x89PNG\r\n\x1a\n"
    width = height = None
    chunks, crc_ok, ihdr, idat, iend = [], bool(sig), False, 0, False
    error = None if sig else "bad_signature"
    pos = 8
    while sig and pos + 12 <= len(data) and not iend:
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        end = pos + 12 + length
        if end > len(data):
            error = "truncated_chunk"
            crc_ok = False
            break
        payload = data[pos + 8:pos + 8 + length]
        stored = struct.unpack(">I", data[pos + 8 + length:end])[0]
        if (zlib.crc32(kind + payload) & 0xFFFFFFFF) != stored:
            crc_ok = False
        name = kind.decode("latin1", "replace")
        chunks.append(name)
        if kind == b"IHDR" and length >= 13:
            width, height = struct.unpack(">II", payload[:8])
            ihdr = True
        elif kind == b"IDAT":
            idat += 1
        elif kind == b"IEND":
            iend = True
        pos = end
    valid = bool(sig and crc_ok and ihdr and idat and iend and width and height and width > 0 and height > 0)
    if sig and not valid and error is None:
        if not ihdr:
            error = "missing_ihdr"
        elif not idat:
            error = "missing_idat"
        elif not iend:
            error = "missing_iend"
        elif not crc_ok:
            error = "crc_mismatch"
        else:
            error = "invalid_dimensions"
    return {"exists": True, "png_signature": sig, "png_valid": valid, "png_crc_ok": bool(sig and crc_ok), "chunks": chunks,
            "bytes": len(data), "width": width, "height": height, "nonempty_file": len(data) > 100, "error": error}


def _run(cmd, timeout=80, cwd=None):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, cwd=cwd)
        return p.returncode, (p.stderr or b"")[-600:].decode("utf-8", "replace")
    except Exception as exc:
        return 1, str(exc)


def _chrome(exe, svg_path, png_path, w, h):
    profile = tempfile.mkdtemp(prefix="figurelock-chrome-")
    cmd = [str(exe), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-sandbox", "--disable-extensions",
           "--force-device-scale-factor=1", f"--window-size={w},{h}", f"--user-data-dir={profile}", f"--screenshot={Path(png_path).resolve()}", Path(svg_path).resolve().as_uri()]
    code, err = _run(cmd, timeout=90)
    shutil.rmtree(profile, ignore_errors=True)
    return code == 0 and Path(png_path).is_file(), err


def _cairo(svg_path, png_path):
    try:
        import cairosvg  # type: ignore
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), background_color="white")
        return png_info(png_path).get("png_valid", False), ""
    except Exception as exc:
        return False, str(exc)


def _fallback_raster(svg_path, png_path, max_side=1200):
    """Render core scientific primitives with stdlib only; declared approximate in audit logs."""
    root = parse_svg_file(svg_path)
    vb = root.get("viewBox")
    vals = [number(x) for x in re.split(r"[\s,]+", vb.strip())] if vb else None
    if vals and len(vals) == 4 and all(v is not None for v in vals):
        vx, vy, vw, vh = vals
    else:
        vx, vy = 0.0, 0.0
        vw, vh = number(root.get("width")) or 640.0, number(root.get("height")) or 480.0
    # Honour the locked page size and fit the source viewBox uniformly, matching
    # SVG preserveAspectRatio="xMidYMid meet".
    page_w = number(root.get("width")) or vw
    page_h = number(root.get("height")) or vh
    down = min(1.0, max_side / max(page_w, page_h))
    W, H = max(1, int(round(page_w * down))), max(1, int(round(page_h * down)))
    scale = min(W / max(vw, 1.0), H / max(vh, 1.0))
    off_x = (W - vw * scale) / 2.0 - vx * scale
    off_y = (H - vh * scale) / 2.0 - vy * scale
    bg_value = root.get("data-figurelock-background")
    if not bg_value or bg_value == "true":
        for prop, val, _imp in parse_inline(root.get("style")):
            if prop in {"background-color", "background"}:
                bg_value = val
    bg_rgb = normalize_color(bg_value) if isinstance(bg_value, str) else None
    base = tuple(int(bg_rgb[i:i + 2], 16) for i in (1, 3, 5)) if bg_rgb else (255, 255, 255)
    buf = bytearray(list(base) * W * H)

    def tx(x):
        return int(round((x or 0) * scale + off_x))

    def ty(y):
        return int(round((y or 0) * scale + off_y))

    def rgb(v, default=None):
        c = normalize_color(v)
        if not c:
            return default
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))

    def pixel(x, y, color, alpha=1.0):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            for k in range(3):
                buf[i + k] = int(round(buf[i + k] * (1 - alpha) + color[k] * alpha))

    def rect_fill(x, y, w, h, color, alpha=1.0):
        x0, x1 = max(0, min(x, x + w)), min(W, max(x, x + w))
        y0, y1 = max(0, min(y, y + h)), min(H, max(y, y + h))
        for yy in range(y0, y1):
            i = (yy * W + x0) * 3
            for _ in range(x0, x1):
                for k in range(3):
                    buf[i + k] = int(round(buf[i + k] * (1 - alpha) + color[k] * alpha))
                i += 3

    def line(x0, y0, x1, y1, color, width=1.0, alpha=1.0):
        dx, dy = x1 - x0, y1 - y0
        steps = max(1, int(max(abs(dx), abs(dy))))
        radius = max(0, int(round(width * scale / 2)))
        for i in range(steps + 1):
            x = int(round(x0 + dx * i / steps))
            y = int(round(y0 + dy * i / steps))
            for yy in range(y - radius, y + radius + 1):
                for xx in range(x - radius, x + radius + 1):
                    pixel(xx, yy, color, alpha)

    def circle_fill(cx, cy, rx, ry, color, alpha=1.0):
        if rx <= 0 or ry <= 0:
            return
        for yy in range(max(0, int(cy - ry)), min(H, int(cy + ry) + 1)):
            for xx in range(max(0, int(cx - rx)), min(W, int(cx + rx) + 1)):
                if ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1:
                    pixel(xx, yy, color, alpha)

    # Flatten only basic inheritance needed for preview colour.
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        tag = lname(el.tag)
        if tag in {"svg", "g", "defs", "style", "title", "desc", "metadata", "clippath", "mask", "lineargradient", "radialgradient"}:
            continue
        fill = rgb(el.get("fill"), None)
        stroke = rgb(el.get("stroke"), None)
        alpha = number(el.get("fill-opacity")) if number(el.get("fill-opacity")) is not None else 1.0
        sw = number(el.get("stroke-width")) or 1.0
        if tag == "rect":
            x, y, w, h = (tx(number(el.get(k, "0")) or 0) for k in ("x", "y", "width", "height"))
            if w > 0 and h > 0:
                if fill is None and not stroke:
                    fill = (220, 226, 230)
                if fill:
                    rect_fill(x, y, w, h, fill, alpha)
                if stroke:
                    line(x, y, x + w, y, stroke, sw)
                    line(x + w, y, x + w, y + h, stroke, sw)
                    line(x + w, y + h, x, y + h, stroke, sw)
                    line(x, y + h, x, y, stroke, sw)
        elif tag == "line":
            x1, y1, x2, y2 = (tx(number(el.get(k, "0")) or 0) if k in {"x1", "x2"} else ty(number(el.get(k, "0")) or 0) for k in ("x1", "y1", "x2", "y2"))
            line(x1, y1, x2, y2, stroke or fill or (60, 60, 60), sw)
        elif tag in {"circle", "ellipse"}:
            cx, cy = tx(number(el.get("cx", "0")) or 0), ty(number(el.get("cy", "0")) or 0)
            if tag == "circle":
                rx = ry = (number(el.get("r", "0")) or 0) * scale
            else:
                rx, ry = (number(el.get("rx", "0")) or 0) * scale, (number(el.get("ry", "0")) or 0) * scale
            color = fill or stroke
            if color:
                circle_fill(cx, cy, rx, ry, color, alpha if fill else max(0.35, min(1, sw)))
        elif tag in {"polyline", "polygon"}:
            pts = [number(x) or 0 for x in re.split(r"[\s,]+", el.get("points", "").strip()) if x]
            pairs = [(tx(pts[i]), ty(pts[i + 1])) for i in range(0, len(pts) - 1, 2)]
            if tag == "polygon" and fill and len(pairs) >= 3:
                # Scanline polygon fill.
                ys = [p[1] for p in pairs]
                for yy in range(max(0, min(ys)), min(H, max(ys) + 1)):
                    xs = []
                    for (xa, ya), (xb, yb) in zip(pairs, pairs[1:] + pairs[:1]):
                        if (ya <= yy < yb) or (yb <= yy < ya):
                            xs.append(xa + (yy - ya) * (xb - xa) / (yb - ya))
                    xs.sort()
                    for a, b in zip(xs[0::2], xs[1::2]):
                        for xx in range(max(0, int(a)), min(W, int(b) + 1)):
                            pixel(xx, yy, fill, alpha)
            for a, b in zip(pairs, pairs[1:] + (pairs[:1] if tag == "polygon" else [])):
                line(a[0], a[1], b[0], b[1], stroke or fill or (60, 60, 60), sw)
            if tag == "polygon" and fill is None and stroke is None and pairs:
                pass
        elif tag == "path":
            d = el.get("d", "")
            # Straight segments are enough to make a meaningful non-blank emergency preview.
            tokens = re.findall(r"[MmLlHhVvZz]|-?(?:\d+(?:\.\d*)?|\.\d+)", d)
            pts, i, cmd, x, y = [], 0, None, 0.0, 0.0
            while i < len(tokens):
                if tokens[i].isalpha():
                    cmd = tokens[i]
                    i += 1
                    if cmd.upper() == "Z":
                        continue
                if cmd is None:
                    break
                up = cmd.upper()
                try:
                    if up in {"M", "L"}:
                        nx, ny = float(tokens[i]), float(tokens[i + 1]); i += 2
                        if cmd.islower():
                            x, y = x + nx, y + ny
                        else:
                            x, y = nx, ny
                        pts.append((tx(x), ty(y)))
                    elif up == "H":
                        nx = float(tokens[i]); i += 1
                        x = x + nx if cmd.islower() else nx
                        pts.append((tx(x), ty(y)))
                    elif up == "V":
                        ny = float(tokens[i]); i += 1
                        y = y + ny if cmd.islower() else ny
                        pts.append((tx(x), ty(y)))
                    else:
                        # Skip parameters of curves/arcs; endpoints still leave a visible polyline in previews only.
                        arity = {"C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}[up]
                        nums = [float(z) for z in tokens[i:i + arity]]; i += arity
                        if arity >= 2:
                            nx, ny = nums[-2], nums[-1]
                            x, y = (x + nx, y + ny) if cmd.islower() else (nx, ny)
                            pts.append((tx(x), ty(y)))
                except Exception:
                    break
            color = stroke or fill or (70, 80, 90)
            for a, b in zip(pts, pts[1:]):
                line(a[0], a[1], b[0], b[1], color, sw)
        elif tag == "image":
            x, y, w, h = (tx(number(el.get(k, "0")) or 0) for k in ("x", "y", "width", "height"))
            if w > 0 and h > 0:
                rect_fill(x, y, w, h, (190, 205, 215), 1.0)
        elif tag == "text":
            # A text anchor bar keeps the fallback non-blank even for text-only labels.
            x, y = tx(number(el.get("x", "0")) or 0), ty(number(el.get("y", "0")) or 0)
            n = max(1, min(20, len("".join(el.itertext()))))
            color = fill or (30, 40, 50)
            rect_fill(x, max(0, y - 2), int(n * 4 * max(0.5, scale)), max(1, int(5 * max(0.6, scale))), color, 0.8)

    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw.extend(buf[y * W * 3:(y + 1) * W * 3])

    def chunk(kind, payload):
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    Path(png_path).write_bytes(png)


def render_svg(svg_path, png_path, allow_fallback=True):
    root = parse_svg_file(svg_path)
    w = int(round(number(root.get("width")) or 800))
    h = int(round(number(root.get("height")) or 600))
    if not root.get("viewBox") and root.get("width") and root.get("height"):
        pass
    w, h = max(w, 64), max(h, 64)
    attempts = []
    Path(png_path).parent.mkdir(parents=True, exist_ok=True)
    if Path(png_path).exists():
        Path(png_path).unlink()
    if importlib.util.find_spec("cairosvg"):
        ok, err = _cairo(svg_path, png_path)
        attempts.append({"method": "cairosvg", "ok": ok, "error": err})
        if ok and png_info(png_path).get("png_valid"):
            return {**png_info(png_path), "renderer": "cairosvg", "approximate": False, "attempts": attempts}
    browsers = []
    if importlib.util.find_spec("svglib") and importlib.util.find_spec("reportlab"):
        try:
            from svglib.svglib import svg2rlg  # type: ignore
            from reportlab.graphics import renderPM  # type: ignore
            drawing = svg2rlg(str(svg_path))
            if drawing is not None:
                renderPM.drawToFile(drawing, str(png_path), fmt="PNG")
                info = png_info(png_path)
                attempts.append({"method": "svglib+reportlab", "ok": bool(info.get("png_valid")), "error": ""})
                if info.get("png_valid"):
                    return {**info, "renderer": "svglib+reportlab", "approximate": False, "attempts": attempts}
            else:
                attempts.append({"method": "svglib+reportlab", "ok": False, "error": "svg2rlg returned None"})
        except Exception as exc:
            attempts.append({"method": "svglib+reportlab", "ok": False, "error": str(exc)[:300]})

    chrome_candidates = [
        os.environ.get("CHROME_BIN"), os.environ.get("CHROMIUM_BIN"), os.environ.get("GOOGLE_CHROME_BIN"),
        shutil.which("google-chrome"), shutil.which("google-chrome-stable"), shutil.which("chromium"), shutil.which("chromium-browser"), shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
        "/usr/lib/chromium/chromium", "/usr/lib/chromium-browser/chromium-browser", "/opt/google/chrome/chrome", "/snap/bin/chromium",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for base in (Path.home() / ".cache" / "ms-playwright", Path("/root/.cache/ms-playwright"), Path("/ms-playwright"), Path("/home")):
        try:
            if base == Path("/home"):
                patterns = [str(p / ".cache" / "ms-playwright" / "chromium-*" / "chrome-linux*" / "chrome") for p in base.iterdir() if p.is_dir()]
            else:
                patterns = [str(base / "chromium-*" / "chrome-linux*" / "chrome")]
            for pattern in patterns:
                chrome_candidates.extend(sorted(glob.glob(pattern))[::-1])
        except OSError:
            pass
    edge_candidates = [
        os.environ.get("EDGE_BIN"), os.environ.get("BROWSER_BIN"), shutil.which("microsoft-edge"), shutil.which("microsoft-edge-stable"), shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/microsoft-edge", "/usr/bin/microsoft-edge-stable", "/opt/microsoft/msedge/msedge",
    ]
    for name, candidates in {
        "chrome": list(dict.fromkeys(x for x in chrome_candidates if x)),
        "edge": list(dict.fromkeys(x for x in edge_candidates if x)),
    }.items():
        for c in candidates:
            if c and Path(c).is_file():
                browsers.append((name, c))
                break
    for name, exe in browsers:
        ok, err = _chrome(exe, svg_path, png_path, w, h)
        attempts.append({"method": name, "ok": ok, "error": err[:300]})
        if ok and png_info(png_path).get("png_valid"):
            return {**png_info(png_path), "renderer": name + "-headless", "approximate": False, "attempts": attempts}
    for name, exe, args in [
        ("firefox", shutil.which("firefox"), ["--headless", "--window-size", f"{w},{h}", "--screenshot", str(Path(png_path).resolve()), str(svg_path)]),
        ("wkhtmltoimage", shutil.which("wkhtmltoimage"), ["--width", str(w), "--height", str(h), "--format", "png", str(svg_path), str(png_path)]),
        ("rsvg-convert", shutil.which("rsvg-convert"), ["-w", str(w), "-h", str(h), "-o", str(png_path), str(svg_path)]),
        ("inkscape", shutil.which("inkscape"), ["--export-type=png", f"--export-filename={png_path}", str(svg_path)]),
        ("resvg", shutil.which("resvg"), ["--width", str(w), str(svg_path), str(png_path)]),
        ("magick", shutil.which("magick"), [str(svg_path), str(png_path)]),
    ]:
        if not exe:
            continue
        code, err = _run([exe] + args)
        ok = code == 0 and png_info(png_path).get("png_valid", False)
        attempts.append({"method": name, "ok": ok, "error": err[:300]})
        if ok:
            return {**png_info(png_path), "renderer": name, "approximate": False, "attempts": attempts}
    if allow_fallback:
        try:
            _fallback_raster(svg_path, png_path)
            info = png_info(png_path)
            attempts.append({"method": "stdlib-basic-rasterizer", "ok": info.get("png_valid", False), "error": "approximate fallback; complex paths/filters/fonts are simplified"})
            return {**info, "renderer": "stdlib-basic-rasterizer", "approximate": True, "attempts": attempts}
        except Exception as exc:
            attempts.append({"method": "stdlib-basic-rasterizer", "ok": False, "error": str(exc)})
    return {"exists": False, "renderer": None, "approximate": False, "attempts": attempts}
