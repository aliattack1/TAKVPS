#!/usr/bin/env python3
"""Render the TAKVPS home-screen widget layouts as images (RemoteViews emulation).

Parses native/android-widget/res (layouts, dimens, colors, strings, bg
drawables), runs a faithful subset of the Android view layout engine
(LinearLayout weights + gravity, GridLayout column weights, TextView
maxLines/ellipsize, ProgressBar tints, ImageView glyphs, padding/margins),
applies the same runtime overrides the Java providers do (Palette themes,
per-id text/colors/progress from the scenario table), and paints with PIL.

Output: one PNG per widget per scenario + labelled contact sheets under
build/widget_render/. Inspect with your eyes; the layout engine records
ellipsize/clip events for the audit.

Usage:
  python3 scripts/render_widget_ui.py            # all 19, ok+err+none, dark
  python3 scripts/render_widget_ui.py --theme light --scenario ok
"""
import argparse
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "native" / "android-widget" / "res"
OUT = ROOT / "build" / "widget_render"

DENSITY = 2.625          # 420dpi (Pixel-class), sp scale = 1.0
FONT_SANS = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
FONT_SANS_B = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
FONT_MONO_B = "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"

ANDROID_NS = "{http://schemas.android.com/apk/res/android}"


def a(tag):
    """android:foo → '{ns}foo'"""
    return ANDROID_NS + tag


# --------------------------------------------------------------------------
# resources
# --------------------------------------------------------------------------

def parse_resources():
    dimens = {}
    for d in (RES / "values" / "dimens.xml", RES / "values-v31" / "dimens.xml"):
        if d.exists():
            for el in ET.parse(d).getroot():
                if el.tag == "item" and not el.get("a:format", el.get(a("format"))):
                    pass
    # values-v31 widget_corner_radius references a system dimen; keep 16dp
    for el in ET.parse(RES / "values" / "dimens.xml").getroot():
        if el.tag in ("item", "dimen"):
            name = el.get("name")
            val = (el.text or "").strip()
            if val.endswith("dp"):
                dimens[name] = float(val[:-2])
    dimens["widget_corner_radius"] = 16.0

    def colors_of(p):
        out = {}
        if p.exists():
            for el in ET.parse(p).getroot():
                if el.tag == "color" or el.tag == "item" and el.get("name"):
                    out[el.get("name")] = el.text.strip()
        return out

    colors = {"day": colors_of(RES / "values" / "widget_colors.xml"),
              "night": colors_of(RES / "values-night" / "widget_colors.xml")}

    strings = {}
    for el in ET.parse(RES / "values" / "strings.xml").getroot():
        if el.tag == "string":
            strings[el.get("name")] = "".join(el.itertext())

    # bg drawables: name -> (solid, stroke_color, stroke_w_dp, radius_dp)
    def dp_val(v, fallback=0.0, _d=dimens):
        v = (v or "").strip()
        if v.startswith("@dimen/"):
            return _d.get(v.split("/", 1)[1], fallback)
        if v.endswith("dp"):
            return float(v[:-2])
        try:
            return float(v)
        except ValueError:
            return fallback

    bgs = {}
    for p in (RES / "drawable").glob("widget_bg*.xml"):
        root = ET.parse(p).getroot()
        solid = stroke_c = None
        stroke_w = radius = 0.0
        for el in root:
            if el.tag == "solid":
                solid = el.get(a("color"))
            elif el.tag == "corners":
                radius = dp_val(el.get(a("radius")))
            elif el.tag == "stroke":
                stroke_c = el.get(a("color"))
                stroke_w = dp_val(el.get(a("width")))
        bgs[p.stem] = (solid, stroke_c, stroke_w, radius)
    return dimens, colors, strings, bgs


DIMENS, COLORS, STRINGS, BGS = parse_resources()

TRACK_FALLBACK = {"day": "#E5E7EB", "night": "#374151"}


def resolve_dimen(v):
    if v is None:
        return None
    v = v.strip()
    if v.startswith("@dimen/"):
        return DIMENS.get(v.split("/", 1)[1])
    if v.endswith("dp"):
        return float(v[:-2])
    if v.endswith("sp"):
        return float(v[:-2])
    if v in ("match_parent", "wrap_content", "0dp"):
        return v
    try:
        return float(v)
    except ValueError:
        return None


def resolve_color(v, mode="day"):
    if v is None:
        return None
    v = v.strip()
    if v.startswith("@color/"):
        return COLORS[mode].get(v.split("/", 1)[1])
    if re.fullmatch(r"#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})", v):
        return ("#%06x" % (int(v[1:], 16) & 0xFFFFFF)) if len(v) == 7 else ("#%06x" % (int(v[1:], 16) >> 8 & 0xFFFFFF))
    return None


def resolve_string(v):
    if v is None:
        return None
    v = v.strip()
    if v.startswith("@string/"):
        return STRINGS.get(v.split("/", 1)[1], v)
    return v


# --------------------------------------------------------------------------
# Palette (runtime), mirrors Palette.java
# --------------------------------------------------------------------------

ACCENTS = [
    ["#6EF535", "#4ADE80", "#86EFAC", "#2E7D32"],
    ["#38BDF8", "#0EA5E9", "#7DD3FC", "#0369A1"],
    ["#A78BFA", "#8B5CF6", "#C4B5FD", "#6D28D9"],
    ["#F472B6", "#EC4899", "#F9A8D4", "#BE185D"],
    ["#FBBF24", "#F59E0B", "#FDE68A", "#B45309"],
    ["#F87171", "#EF4444", "#FCA5A5", "#B91C1C"],
]

PALETTES = {
    "dark":    dict(bg="widget_bg", text="#E5E7EB", muted="#9CA3AF", ok="#22C55E",
                    warn="#F59E0B", crit="#F87171", track="#374151"),
    "light":   dict(bg="widget_bg_light", text="#1F2937", muted="#6B7280", ok="#15803D",
                    warn="#B45309", crit="#B91C1C", track="#E5E7EB"),
    "amoled":  dict(bg="widget_bg_amoled", text="#E5E7EB", muted="#9CA3AF", ok="#22C55E",
                    warn="#F59E0B", crit="#F87171", track="#1F2937"),
    "midnight": dict(bg="widget_bg_midnight", text="#E5E7EB", muted="#9CA3AF", ok="#22C55E",
                     warn="#F59E0B", crit="#F87171", track="#374151"),
}


def accent_pair(theme, idx=0):
    a = ACCENTS[idx]
    return a[0], a[3]  # vivid (dark themes), deep (light theme)


# --------------------------------------------------------------------------
# layout parsing
# --------------------------------------------------------------------------

class Node:
    def __init__(self, tag, attrs, children):
        self.tag = tag                      # LinearLayout / TextView / ...
        self.a = attrs                      # dict without namespace
        self.children = children
        self.id = attrs.get("id", "")       # '@+id/foo' → 'foo' (set later)
        if "id" in attrs and attrs["id"].startswith("@+id/"):
            self.id = attrs["id"][len("@+id/"):]
        self.measured = None                # (w,h)
        self.box = (0, 0, 0, 0)              # x,y,w,h assigned by layout
        self.flags = []                     # audit notes (ellipsized, clipped)

    def g(self, k, default=None):
        return self.a.get(k, default)

    def d(self, k, default=None):
        v = self.a.get(k)
        return None if v is None else resolve_dimen(v)


def parse_layout(path):
    def conv(el):
        attrs = {k.split("}", 1)[-1]: v for k, v in el.attrib.items()}
        return Node(el.tag, attrs, [conv(c) for c in el])
    return conv(ET.parse(path).getroot())


# --------------------------------------------------------------------------
# fonts + text metrics
# --------------------------------------------------------------------------

_font_cache = {}


def font_for(node, px):
    fam = node.g("fontFamily")
    bold = "bold" in (node.g("textStyle") or "")
    if fam == "monospace":
        path = FONT_MONO_B if bold else FONT_MONO
    else:
        path = FONT_SANS_B if bold else FONT_SANS
    key = (path, px)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(path, int(px))
    return _font_cache[key]


def text_height(node, px):
    f = font_for(node, px)
    asc, desc = f.getmetrics()
    # includeFontPadding default true → add ~15% headroom like Roboto
    line = (asc + desc) * 1.08
    extra = node.g("lineSpacingExtra")
    if extra:
        v = resolve_dimen(extra)
        if v is not None:
            line += v * DENSITY
    return line


def text_width(node, s, px):
    f = font_for(node, px)
    w = f.getlength(s)
    ls = node.g("letterSpacing")
    if ls:
        try:
            w += float(ls) * px * len(s)
        except ValueError:
            pass
    return w


def ellipsize(s, node, px, max_w):
    if max_w is None or text_width(node, s, px) <= max_w:
        return s, False
    if s == "":
        return s, False
    lo, hi = 0, len(s)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        cand = s[:mid].rstrip() + "…"
        if text_width(node, cand, px) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return s[:lo].rstrip() + "…", True


# --------------------------------------------------------------------------
# measure + layout
# --------------------------------------------------------------------------

def runtime(node, ov):
    """ov: dict id -> override dict(text=, color=, progress=, tint=)"""
    if node.id and node.id in ov:
        return ov[node.id]
    return {}


GRAVITY_MAP = {
    "center": ("center", "center"),
    "center_vertical": (None, "center"), "center_horizontal": ("center", None),
    "fill_vertical": (None, "fill"), "fill_horizontal": ("fill", None),
    "start": ("start", None), "end": ("end", None),
    "top": (None, "top"), "bottom": (None, "bottom"),
    "center_vertical|center_horizontal": ("center", "center"),
    "fill": ("fill", "fill"),
}


def parse_gravity(g):
    hx = hy = None
    if not g:
        return hx, hy
    for part in g.split("|"):
        x, y = GRAVITY_MAP.get(part, (None, None))
        if x:
            hx = x
        if y:
            hy = y
    return hx, hy


def margins(node):
    s = node.g("layout_marginStart") or node.g("layout_marginLeft") or "0dp"
    e = node.g("layout_marginEnd") or node.g("layout_marginRight") or "0dp"
    t = node.g("layout_marginTop") or "0dp"
    b = node.g("layout_marginBottom") or "0dp"
    allm = node.g("layout_margin")
    if allm:
        v = resolve_dimen(allm) or 0
        s = e = t = b = v
    return tuple((resolve_dimen(x) or 0) * DENSITY for x in (s, e, t, b))


def padding_of(node):
    allp = node.g("padding")
    if allp:
        v = (resolve_dimen(allp) or 0) * DENSITY
        return (v, v, v, v)
    l = node.g("paddingStart") or node.g("paddingLeft") or "0dp"
    r = node.g("paddingEnd") or node.g("paddingRight") or "0dp"
    t = node.g("paddingTop") or "0dp"
    b = node.g("paddingBottom") or "0dp"
    return tuple((resolve_dimen(x) or 0) * DENSITY for x in (l, r, t, b))


def width_spec(node):
    v = node.g("layout_width")
    if v == "match_parent":
        return ("fill", 0)
    if v == "wrap_content":
        return ("wrap", 0)
    if v == "0dp":
        return ("weight", float(node.g("layout_weight") or 0))
    return ("fixed", (resolve_dimen(v) or 0) * DENSITY)


def height_spec(node):
    v = node.g("layout_height")
    if v == "match_parent":
        return ("fill", 0)
    if v == "wrap_content":
        return ("wrap", 0)
    if v == "0dp":
        return ("weight", float(node.g("layout_weight") or 0))
    return ("fixed", (resolve_dimen(v) or 0) * DENSITY)


def measure(node, avail_w, avail_h, ov, mode):
    """Returns (w,h) in px for the node given available space."""
    ws, wv = width_spec(node)
    hs, hv = height_spec(node)

    def child_sum():
        return [measure(c, avail_w, avail_h, ov, mode) for c in node.children]

    if node.tag in ("LinearLayout", "GridLayout", "FrameLayout"):
        if ws == "wrap" or hs == "wrap":
            sizes = child_sum()
            if node.tag != "FrameLayout":
                horiz = node.g("orientation") == "horizontal" and node.tag == "LinearLayout"
                if ws == "wrap":
                    if horiz:
                        wv = sum(s[0] + margins(c)[0] + margins(c)[1] for c, s in zip(node.children, sizes)) - (0)
                    else:
                        wv = max([s[0] + margins(c)[0] + margins(c)[1] for c, s in zip(node.children, sizes)] or [0])
                if hs == "wrap":
                    if horiz:
                        hv = max([s[1] + margins(c)[2] + margins(c)[3] for c, s in zip(node.children, sizes)] or [0])
                    else:
                        hv = sum(s[1] + margins(c)[2] + margins(c)[3] for c, s in zip(node.children, sizes))
                if node.tag == "GridLayout":
                    cols = int(node.g("columnCount") or 1)
                    if ws == "wrap":
                        wv = max((sizes[i][0] for i in range(len(sizes))), default=0) * cols
                    if hs == "wrap":
                        rows = []
                        for i, s in enumerate(sizes):
                            r, c = divmod(i, cols)
                            while len(rows) <= r:
                                rows.append(0)
                            rows[r] = max(rows[r], s[1] + margins(node.children[i])[2] + margins(node.children[i])[3])
                        hv = sum(rows)
            else:  # FrameLayout wrap = largest child
                if ws == "wrap":
                    wv = max([s[0] for s in sizes] or [0])
                if hs == "wrap":
                    hv = max([s[1] for s in sizes] or [0])
            pl, pr, pt, pb = padding_of(node)
            wv += pl + pr
            hv += pt + pb

    if node.tag in ("TextView", "Button", "Switch"):
        rt = runtime(node, ov)
        text = rt.get("text", resolve_string(node.g("text")) or "")
        px = (resolve_dimen(node.g("textSize")) or 12) * DENSITY
        maxlines = int(node.g("maxLines") or 10**6)
        lines = text.split("\n") if text else [""]
        inner_w = avail_w - padding_of(node)[0] - padding_of(node)[1] - margins(node)[0] - margins(node)[1]
        total_h = 0
        widest = 0
        for ln in lines:
            t, cut = ellipsize(ln, node, px, inner_w if inner_w > 0 else None)
            if cut:
                node.flags.append(f"ellipsized id={node.id or '(static)'} text={ln[:24]!r}")
            widest = max(widest, text_width(node, t, px))
            total_h += text_height(node, px)
        if len(lines) > maxlines:
            node.flags.append(f"clipped lines id={node.id}: {len(lines)}>{maxlines}")
            lines = lines[:maxlines]
        if ws == "wrap":
            wv = widest + padding_of(node)[0] + padding_of(node)[1]
        if hs == "wrap":
            hv = total_h + padding_of(node)[2] + padding_of(node)[3]

    if node.tag == "ImageView":
        w = (resolve_dimen(node.g("layout_width")) or 0) * DENSITY if node.g("layout_width") not in ("match_parent", "wrap_content", "0dp") else 0
        h = (resolve_dimen(node.g("layout_height")) or 0) * DENSITY if node.g("layout_height") not in ("match_parent", "wrap_content", "0dp") else 0
        if ws == "wrap":
            wv = w
        if hs == "wrap":
            hv = h

    if node.tag == "ProgressBar":
        if ws == "wrap":
            wv = 48 * DENSITY
        if hs == "wrap":
            hv = 4 * DENSITY

    if ws == "fill":
        wv = avail_w - margins(node)[0] - margins(node)[1]
    if hs == "fill":
        hv = avail_h - margins(node)[2] - margins(node)[3]
    node.measured = (max(0, wv), max(0, hv))
    return node.measured


def layout(node, x, y, w, h, ov, mode, depth=0):
    """Assign boxes to node + descendants. w/h given by parent."""
    node.box = (x, y, w, h)
    pl, pr, pt, pb = padding_of(node)
    inner_w, inner_h = w - pl - pr, h - pt - pb

    if node.tag == "LinearLayout":
        horiz = node.g("orientation") == "horizontal"
        sizes = [measure(c, inner_w, inner_h, ov, mode) for c in node.children]
        total_weight = sum(s[1] for c in node.children
                           if (s := (width_spec(c) if horiz else height_spec(c)))[0] == "weight")
        used = sum((sizes[i][0] if horiz else sizes[i][1]) +
                   sum(margins(node.children[i])[0:2] if horiz else margins(node.children[i])[2:4])
                   for i in range(len(node.children)))
        free = max(0, (inner_w if horiz else inner_h) - used)
        cursor = pl if horiz else pt
        for i, c in enumerate(node.children):
            m = margins(c)
            ws, wv = width_spec(c)
            hs, hv = height_spec(c)
            cw, ch = sizes[i]
            if horiz:
                if ws == "weight":
                    cw = free * (wv / total_weight) if total_weight else 0
                cx = cursor + m[0]
                cy = pt + m[2]
            else:
                if hs == "weight":
                    ch = free * (hv / total_weight) if total_weight else 0
                cx = pl + m[0]
                cy = cursor + m[2]
            avail_cw = inner_w - m[0] - m[1]
            avail_ch = inner_h - m[2] - m[3]
            # child gravity within leftover space
            gx, gy = parse_gravity(c.g("layout_gravity"))
            if not horiz and gx is None and cw > avail_cw:
                cw = avail_cw
            if horiz and gy is None and ch > avail_ch:
                ch = avail_ch
            if horiz:
                if gx == "center":
                    cx += max(0, (avail_cw - cw) / 2)
                elif gx == "end":
                    cx += max(0, avail_cw - cw)
                if gy == "center":
                    cy += max(0, (avail_ch - ch) / 2)
                elif gy == "bottom":
                    cy += max(0, avail_ch - ch)
                elif gy == "fill" or gy is None:
                    if hs == "fill":
                        ch = avail_ch
                cursor += m[0] + cw + m[1]
            else:
                if gy == "center":
                    cy += max(0, (avail_ch - ch) / 2)
                elif gy == "bottom":
                    cy += max(0, avail_ch - ch)
                if gx == "center":
                    cx += max(0, (avail_cw - cw) / 2)
                elif gx == "end":
                    cx += max(0, (avail_cw - cw)
                              )
                if gx == "fill" or gx is None:
                    if ws == "fill":
                        cw = avail_cw
                cursor += m[2] + ch + m[3]
            c_w = min(cw, avail_cw) if avail_cw > 0 else 0
            c_h = min(ch, avail_ch) if avail_ch > 0 else 0
            if (cw > avail_cw + 4 and avail_cw > 0) or (ch > avail_ch + 4 and avail_ch > 0):
                c.flags.append(f"overflow id={c.id or c.tag} need=({cw:.0f},{ch:.0f}) have=({avail_cw:.0f},{avail_ch:.0f})")
            layout(c, x + cx, y + cy, c_w, c_h, ov, mode, depth + 1)

    elif node.tag == "GridLayout":
        cols = int(node.g("columnCount") or 1)
        sizes = [measure(c, inner_w / cols, inner_h, ov, mode) for c in node.children]
        col_w = inner_w / cols
        rows_n = math.ceil(len(node.children) / cols)
        row_h = [0.0] * rows_n
        for i, c in enumerate(node.children):
            r, cc = divmod(i, cols)
            row_h[r] = max(row_h[r], sizes[i][1] + margins(c)[2] + margins(c)[3])
        cy = pt
        for r in range(rows_n):
            cx = pl
            for cc in range(cols):
                i = r * cols + cc
                if i >= len(node.children):
                    break
                c = node.children[i]
                m = margins(c)
                # weight/fill children take the whole column; wrap children
                # keep their measured width (left-aligned, like alignBounds)
                if width_spec(c)[0] in ("weight", "fill"):
                    cw = col_w - m[0] - m[1]
                else:
                    cw = sizes[i][0]
                layout(c, x + cx + m[0], y + cy + m[2], cw, row_h[r] - m[2] - m[3],
                       ov, mode, depth + 1)
                cx += col_w
            cy += row_h[r]

    elif node.tag == "FrameLayout":
        for c in node.children:
            m = margins(c)
            cw, ch = measure(c, inner_w, inner_h, ov, mode)
            gx, gy = parse_gravity(c.g("layout_gravity"))
            cx, cy = pl + m[0], pt + m[2]
            if gx == "center":
                cx = pl + max(0, (inner_w - cw) / 2)
            if gy == "center":
                cy = pt + max(0, (inner_h - ch) / 2)
            if gx == "end":
                cx = pl + inner_w - cw - m[1]
            if gy == "bottom":
                cy = pt + inner_h - ch - m[3]
            layout(c, x + cx, y + cy, min(cw, inner_w), min(ch, inner_h), ov, mode, depth + 1)


def collect_flags(node, out):
    out.extend(node.flags)
    for c in node.children:
        collect_flags(c, out)


# --------------------------------------------------------------------------
# painting
# --------------------------------------------------------------------------

def hex2rgb(h):
    h = (h or "#888888").lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline,
                           width=int(width) if outline else 0)


def paint(node, img, draw, ov, mode, theme, clip=None):
    x, y, w, h = node.box
    if w <= 0 or h <= 0:
        return

    if node.tag in ("LinearLayout", "GridLayout", "FrameLayout"):
        pass  # transparent containers

    elif node.tag in ("TextView", "Button", "Switch"):
        rt = runtime(node, ov)
        text = rt.get("text", resolve_string(node.g("text")) or "")
        color = rt.get("color") or resolve_color(node.g("textColor"), mode)
        px = (resolve_dimen(node.g("textSize")) or 12) * DENSITY
        f = font_for(node, px)
        pl, pr, pt, pb = padding_of(node)
        gx, gy = parse_gravity(node.g("gravity"))
        lines = text.split("\n") if text else [""]
        maxlines = int(node.g("maxLines") or 10**6)
        lines = lines[:maxlines]
        lh = text_height(node, px)
        total = lh * len(lines)
        ty = y + pt
        if gy == "center":
            ty = y + max(0, (h - total) / 2)
        elif gy == "bottom":
            ty = y + h - pb - total
        if node.tag == "Button":
            rounded(draw, (x + 1, y + 1, x + w - 2, y + h - 2), 8 * DENSITY / 2,
                    fill=(60, 70, 85, 60), outline=hex2rgb(theme.get("_outline") or "#4B5563"),
                    width=max(1, DENSITY))
        for ln in lines:
            t, cut = ellipsize(ln, node, px, w - pl - pr)
            tw = text_width(node, t, px)
            tx = x + pl
            if gx in ("center",):
                tx = x + max(0, (w - tw) / 2)
            elif gx == "end":
                tx = x + w - pr - tw
            draw.text((tx, ty), t, font=f, fill=hex2rgb(color))
            ty += lh

    elif node.tag == "ProgressBar":
        rt = runtime(node, ov)
        progress = rt.get("progress", node.g("progress"))
        try:
            progress = float(progress)
        except (TypeError, ValueError):
            progress = 0
        mx = float(node.g("max") or 100)
        track = resolve_color(node.g("progressBackgroundTint"), mode) or theme["track"]
        tint = rt.get("tint") or resolve_color(node.g("progressTint"), mode) or theme["ok"]
        r = h / 2
        rounded(draw, (x, y + h / 2 - 2 * DENSITY / 2, x + w, y + h / 2 + 2 * DENSITY / 2),
                2 * DENSITY, fill=hex2rgb(track))
        fw = max(0, min(1, progress / mx)) * w
        if fw > 0:
            rounded(draw, (x, y + h / 2 - 2 * DENSITY / 2, x + max(fw, r), y + h / 2 + 2 * DENSITY / 2),
                    2 * DENSITY, fill=hex2rgb(tint))

    elif node.tag == "ImageView":
        src = node.g("src") or ""
        alpha = float(node.g("alpha") or 1)
        rt = runtime(node, ov)
        tint = rt.get("tint") or theme.get("_accent")
        cx, cy = x + w / 2, y + h / 2
        col = tuple(int(c * alpha) for c in hex2rgb(tint or "#9CA3AF"))
        if "ic_menu_preferences" in src or "ic_menu_manage" in src:
            rr = min(w, h) * 0.30
            draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=col, width=max(2, int(DENSITY)))
            for k in range(8):
                ang = k * math.pi / 4
                x1 = cx + math.cos(ang) * rr * 1.0
                y1 = cy + math.sin(ang) * rr * 1.0
                x2 = cx + math.cos(ang) * rr * 1.45
                y2 = cy + math.sin(ang) * rr * 1.45
                draw.line((x1, y1, x2, y2), fill=col, width=max(2, int(DENSITY)))
        else:  # widget_dot
            rr = min(w, h) / 2
            draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=col)

    for c in node.children:
        paint(c, img, draw, ov, mode, theme, clip)


def paint_bg(img, bg_name):
    solid, stroke_c, stroke_w, radius = BGS[bg_name]
    d = ImageDraw.Draw(img)
    W, H = img.size
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=radius * DENSITY,
                        fill=hex2rgb(solid), outline=hex2rgb(stroke_c),
                        width=max(1, int(stroke_w * DENSITY)))


# --------------------------------------------------------------------------
# scenarios
# --------------------------------------------------------------------------

HOST = "web-01.takvps.internal"


def acc(theme, idx=0):
    vivid, deep = accent_pair(theme, idx)
    return vivid if theme != "light" else deep


def scen_ok(p):
    return {
        "metrics": {
            "metric_host": (HOST, p["text"]), "metric_cpu_value": ("23%", p["ok"]),
            "metric_ram_value": ("41%", p["ok"]), "metric_swap_value": ("12%", p["ok"]),
            "metric_disk_value": ("94%", p["crit"]),
            "metric_cpu_bar": dict(progress=23, tint=p["ok"]),
            "metric_ram_bar": dict(progress=41, tint=p["ok"]),
            "metric_swap_bar": dict(progress=12, tint=p["ok"]),
            "metric_disk_bar": dict(progress=94, tint=p["crit"]),
            "metric_sub": ("load 0.42 · up 9d", p["muted"]),
        },
        "metrics_bar": {
            "bar_host": (HOST, acc("dark")), "bar_values": ("CPU 23% · RAM 41% · DISK 94%", p["text"]),
        },
        "metrics_ring": {
            "ring_host": (HOST, p["text"]),
            "ring_cpu_value": ("23%", p["text"]), "ring_ram_value": ("41%", p["text"]),
            "ring_sub": ("load 0.42 · 21:04", p["muted"]),
            "ring_cpu": dict(tint=p["ok"]), "ring_ram": dict(tint=p["warn"]),
        },
        "metrics_wide": {
            "mw_host": (HOST, p["text"]),
            "mw_cpu_value": ("23%", p["ok"]), "mw_ram_value": ("41%", p["ok"]),
            "mw_disk_value": ("94% · 13d", p["warn"]),
            "mw_sub": ("load 0.42 · 21:04 · up 9d", p["muted"]),
        },
        "docker": {
            "docker_host": (HOST, p["text"]),
            "docker_summary": ("3/4", p["text"]),
            "docker_list": ("nginx ●\npostgres ●\nredis ○", p["text"]),
            "docker_stamp": ("just now", p["muted"]),
        },
        "docker_wide": {
            "dw_host": (HOST, p["text"]),
            "dw_summary": ("3/4", p["text"]),
            "dw_list": ("nginx ●  up 9d\npostgres ●  up 31d\nredis ○  exited 2h\ncaddy ●  up 4d", p["text"]),
            "dw_stamp": ("just now", p["muted"]),
        },
        "commands": {
            "cmd_host": (HOST, p["text"]),
            "cmd_result": ("service nginx restart\n[ok] restarted in 0.4s", p["text"]),
        },
        "games": {
            "games_host": (HOST, p["text"]),
            "games_summary": ("2 up · 1 down", p["warn"]),
            "games_list": ("minecraft ● 14/40\nterraria ○ offline", p["text"]),
            "games_stamp": ("just now", p["muted"]),
        },
        "firewall": {
            "fw_host": (HOST, p["text"]), "fw_state": ("ACTIVE", p["ok"]),
            "fw_detail": ("12 rules · 3 blocked today", p["muted"]),
            "fw_switch": ("ufw — tap to disable", p["text"]),
            "fw_stamp": ("just now", p["muted"]),
        },
        "status": {
            "status_host": (HOST, p["text"]), "status_state": ("UP", p["ok"]),
            "status_detail": ("9d · load 0.42 · 2m ago", p["muted"]),
        },
        "fleet": {
            "fleet_host": ("Fleet", p["text"]),
            "fleet_rows": ("web-01 ● 12%\ndb-02 ● 41%\ngw-03 ○ down", p["text"]),
            "fleet_summary": ("2/3 up", p["muted"]),
            "fleet_stamp": ("just now", p["muted"]),
        },
        "health": {
            "health_host": (HOST, p["text"]), "health_score": ("92", p["ok"]),
            "health_sub": ("of 100 — disk pressure", p["muted"]),
            "health_issue": ("disk 94% used", p["warn"]),
        },
        "updates": {
            "upd_host": (HOST, p["text"]), "upd_count": ("7", p["warn"]),
            "upd_detail": ("4 security · apt", p["muted"]),
        },
        "certs": {
            "cert_host": (HOST, p["text"]), "cert_hero": ("89d", p["warn"]),
            "cert_rows": ("takvps.ir — 89d\ncdn.example — 231d", p["text"]),
            "cert_stamp": ("just now", p["muted"]),
        },
        "processes": {
            "proc_host": (HOST, p["text"]),
            "proc_row0": ("node 18% 1.2G", p["text"]),
            "proc_row1": ("python 11% 804M", p["text"]),
            "proc_row2": ("postgres 9% 640M", p["text"]),
            "proc_row3": ("redis 4% 96M", p["text"]),
            "proc_notice": ("tap = two-tap kill", acc("dark")),
        },
        "net": {
            "net_host": (HOST, p["text"]),
            "net_listen": ("12", p["text"]), "net_est": ("58", p["text"]),
            "net_top": ("443 sshd · 80 nginx", p["muted"]),
            "net_sub": ("eth0 · rx 41MB tx 12MB", p["muted"]),
        },
        "services": {
            "svc_host": ("Services · " + HOST, p["text"]),
            "svc_state": ("healthy", p["ok"]),
            # switch mode (API 31+): the provider hides svc_row0-3 at runtime
            "svc_row0": dict(visibility="gone"), "svc_row1": dict(visibility="gone"),
            "svc_row2": dict(visibility="gone"), "svc_row3": dict(visibility="gone"),
            "svc_switch0": ("nginx.service  ●", p["text"]),
            "svc_switch1": ("docker.service  ●", p["text"]),
            "svc_switch2": ("ssh.service  ●", p["text"]),
            "svc_switch3": ("uwsgi.service  ✕ failed", p["crit"]),
            "svc_hint": ("Tap twice to restart", p["muted"]),
        },
        "logwatch": {
            "log_host": (HOST, p["text"]),
            "log_body": ("sshd: Accepted publickey\nkernel: [UFW BLOCK] SRC=45.148\nnginx: GET /health 200 15ms", p["text"]),
            "log_stamp": ("just now", p["muted"]),
        },
        "clock": {
            "clock_host": (HOST, p["text"]),
            "clock_time": ("14:23", p["text"]),
            "clock_date": ("Sat 27 Dec", p["muted"]),
            "clock_zone": ("Asia/Tehran · NTP ✓", p["muted"]),
        },
    }


def scen_err(p, key, main_id, extra=None):
    d = {main_id: (ERR_TEXT, p["crit"])}
    if extra:
        d.update(extra)
    return d


ERR_MAP = {
    "metrics": "metric_sub", "metrics_bar": "bar_values", "metrics_ring": "ring_sub",
    "metrics_wide": "mw_sub", "docker": "docker_list", "docker_wide": "dw_list",
    "commands": "cmd_result", "games": "games_list", "firewall": "fw_state",
    "status": "status_detail", "fleet": "fleet_rows", "health": "health_issue",
    "updates": "upd_detail", "certs": "cert_rows", "processes": "proc_row0",
    "net": "net_sub", "services": "svc_switch0", "logwatch": "log_body", "clock": "clock_zone",
}

ERR_TEXT = "SSH connect timeout"


INFO_NAMES = {
    "widget_logwatch": "widget_log_watch_info.xml",
    "widget_clock": "widget_server_clock_info.xml",
}


def load_info(layout_name):
    """widget_metrics → info xml attrs (minWidth dp etc.)"""
    p = RES / "xml" / INFO_NAMES.get(layout_name, layout_name + "_info.xml")
    root = ET.parse(p).getroot()
    def dp(v):
        return float(v[:-2]) if v and v.endswith("dp") else None
    return dict(
        min_w=dp(root.get(a("minWidth"))), min_h=dp(root.get(a("minHeight"))),
        min_rw=dp(root.get(a("minResizeWidth"))), min_rh=dp(root.get(a("minResizeHeight"))),
        cw=int(root.get(a("targetCellWidth")) or 0), ch=int(root.get(a("targetCellHeight")) or 0),
    )


LAYOUTS = {
    "metrics": "widget_metrics", "metrics_bar": "widget_metrics_bar",
    "metrics_ring": "widget_metrics_ring", "metrics_wide": "widget_metrics_wide",
    "docker": "widget_docker", "docker_wide": "widget_docker_wide",
    "commands": "widget_commands", "games": "widget_games",
    "firewall": "widget_firewall", "status": "widget_status", "fleet": "widget_fleet",
    "health": "widget_health", "updates": "widget_updates", "certs": "widget_certs",
    "processes": "widget_processes", "net": "widget_net", "services": "widget_services",
    "logwatch": "widget_logwatch", "clock": "widget_clock",
}


def prune_gone(node, ov):
    """Drop children whose scenario override says visibility=gone (the Java
    providers hide the non-active row set at runtime, e.g. ServicesWidget)."""
    node.children = [c for c in node.children
                     if runtime(c, ov).get("visibility") != "gone"]
    for c in node.children:
        prune_gone(c, ov)


def render_one(key, scenario="ok", theme="dark", size=None, scale=1.0):
    p = dict(PALETTES[theme])
    p["_accent"] = acc(theme)
    layout_name = LAYOUTS[key]
    info = load_info(layout_name)
    if size is None:
        # typical launcher allocation: cells ~73×66dp, 4dp gaps
        w_dp = 73 * info["cw"] - 4
        h_dp = 66 * info["ch"] - 4
    else:
        w_dp, h_dp = size
    W, H = int(w_dp * DENSITY), int(h_dp * DENSITY)
    ov = scen_ok(p)[key] if scenario == "ok" else (
        scen_err(p, key, ERR_MAP[key]) if scenario == "err" else
        {ERR_MAP[key]: (STRINGS.get("widget_pick_server", "Pick a server…"), p["muted"])})
    # normalize (text, color) tuples → override dicts
    ov = {k: (dict(text=v[0], color=v[1]) if isinstance(v, tuple) else v)
          for k, v in ov.items()}
    node = parse_layout(RES / "layout" / f"{layout_name}.xml")
    prune_gone(node, ov)
    measure(node, W, H, ov, "day")
    layout(node, 0, 0, W, H, ov, "day")
    img = Image.new("RGB", (W, H), "#000000")
    paint_bg(img, p["bg"])
    d = ImageDraw.Draw(img)
    paint(node, img, d, ov, "day", p)
    flags = []
    collect_flags(node, flags)
    if scale != 1.0:
        img = img.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
    return img, flags, info


# --------------------------------------------------------------------------
# contact sheets
# --------------------------------------------------------------------------

def sheet(items, path, cols=2, label_w=340, pad=28, scale=1.0):
    """items: list of (title, Image)."""
    imgs = [(t, i.resize((int(i.width * scale), int(i.height * scale)), Image.LANCZOS) if scale != 1.0 else i) for t, i in items]
    rows = math.ceil(len(imgs) / cols)
    cw = max(i.width for _, i in imgs) + pad
    ch = max(i.height for _, i in imgs) + 46 + pad
    W = int(cw * cols + label_w + pad * 2)
    H = int(ch * rows + pad * 2)
    img = Image.new("RGB", (W, H), "#2A2F3A")
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT_SANS, 30)
    fb = ImageFont.truetype(FONT_SANS_B, 34)
    for i, (title, im) in enumerate(imgs):
        r, c = divmod(i, cols)
        x = pad + c * cw
        y = pad + r * ch
        d.text((x, y), title, font=fb, fill="#FFFFFF")
        img.paste(im, (int(x), int(y + 46)))
    img.save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="ok", choices=["ok", "err", "none"])
    ap.add_argument("--theme", default="dark")
    ap.add_argument("--size", default=None, help="WxH in dp, e.g. 272x113")
    ap.add_argument("--scale", type=float, default=0.55)
    ap.add_argument("--only", default=None, help="comma list of widget keys")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    keys = args.only.split(",") if args.only else list(LAYOUTS)
    size = tuple(map(float, args.size.split("x"))) if args.size else None
    all_flags = {}
    for k in keys:
        img, flags, info = render_one(k, args.scenario, args.theme, size)
        img.save(OUT / f"{k}_{args.scenario}_{args.theme}.png")
        if flags:
            all_flags[k] = flags
        print(f"{k:<14} {img.width}x{img.height}px  flags={len(flags)}")
    if all_flags:
        print("\n=== layout engine flags (ellipsize/overflow) ===")
        for k, fl in all_flags.items():
            for line in fl:
                print(f"  {k}: {line}")


if __name__ == "__main__":
    main()
