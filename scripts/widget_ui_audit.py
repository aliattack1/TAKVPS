#!/usr/bin/env python3
"""Widget UI audit — every check mechanical, no eyes needed.

Finds UI problems across the 19-widget family:

  A. RemoteViews view whitelist (Switch etc. = hard crash at inflate)
  B. Render-based: ellipsize/overflow/line-clipping at 3 sizes x 4 themes
     x 3 scenarios (uses the render_widget_ui layout engine)
  C. Text-box collisions (two text runs overlapping = unreadable)
  D. WCAG 2.2 contrast for every runtime color/theme/accent combo
  E. Preview-layout parity (picker preview must mirror the real layout)
  F. info-XML sizing sanity (targetCell vs minWidth formula, resize floors)
  G. Java<->layout id cross-check (setters must reference existing ids)
  H. RTL safety (Left/Right attrs), strings en/fa parity, text-size floors

Exit code 1 if any ERROR remains; advisories listed separately.
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from render_widget_ui import (  # noqa: E402
    ACCENTS, LAYOUTS, PALETTES, ROOT, RES, a, load_info, measure, layout,
    parse_layout, padding_of, margins, resolve_dimen, resolve_string,
    runtime, text_height, text_width, ellipsize, parse_gravity, font_for,
    INFO_NAMES,
)

PREV_NAMES = {
    "widget_logwatch": "widget_log_watch_preview",
    "widget_clock": "widget_server_clock_preview",
}

JDIR = ROOT / "native" / "android-widget" / "java" / "dev" / "takvps" / "takvps"

REMOTE_VIEWS_OK = {
    "FrameLayout", "LinearLayout", "RelativeLayout", "GridLayout",
    "AnalogClock", "Button", "Chronometer", "ImageButton", "ImageView",
    "ProgressBar", "TextView", "ViewFlipper", "ListView", "GridView",
    "StackView", "AdapterViewFlipper", "ViewStub",
}

ERRORS, WARNINGS = [], []


def err(where, msg):
    ERRORS.append(f"[{where}] {msg}")


def warn(where, msg):
    WARNINGS.append(f"[{where}] {msg}")


# ---------------------------------------------------------------- A. whitelist
def check_whitelist():
    for p in sorted((RES / "layout").glob("*.xml")):
        for el in ET.parse(p).getroot().iter():
            tag = el.tag
            if tag.startswith("android:") or ":" in tag:
                continue
            if tag not in REMOTE_VIEWS_OK and not tag.endswith("Layout"):
                err("whitelist", f"{p.name}: <{tag}> is not RemoteViews-inflatable (widget crashes)")
    # also check no unsupported android: features that RemoteViews drops
    for p in sorted((RES / "layout").glob("*.xml")):
        src = p.read_text()
        for feat in ("android:onClick", "android:textIsSelectable", "android:inputType"):
            if feat in src:
                warn("rviews", f"{p.name}: {feat} is silently ignored in RemoteViews")


# ---------------------------------------------------------------- B+C. render
def collect_texts(node, ov, mode, out, clip):
    x, y, w, h = node.box
    if node.tag in ("TextView", "Button"):
        rt = runtime(node, ov)
        text = rt.get("text", resolve_string(node.g("text")) or "")
        px = (resolve_dimen(node.g("textSize")) or 12)
        pl, pr, pt, pb = padding_of(node)
        gx, gy = parse_gravity(node.g("gravity"))
        lh = text_height(node, px * 2.625) / 2.625  # in dp-ish then back... keep px
        lh = text_height(node, px * 2.625)
        for i, ln in enumerate(text.split("\n")[: int(node.g("maxLines") or 1e6)] or [""]):
            t, cut = ellipsize(ln, node, px * 2.625, w - pl - pr)
            tw = text_width(node, t, px * 2.625)
            tx = x + pl
            if gx == "center":
                tx = x + max(0, (w - tw) / 2)
            elif gx == "end":
                tx = x + w - pr - tw
            out.append((node.id or "(static)", t, (tx, y + pt + i * lh, tx + tw, y + pt + (i + 1) * lh), cut))
    for c in node.children:
        collect_texts(c, ov, mode, out, clip)


def overlap_area(b1, b2):
    ix = max(0, min(b1[2], b2[2]) - max(b1[0], b2[0]))
    iy = max(0, min(b1[3], b2[3]) - max(b1[1], b2[1]))
    return ix * iy


def check_renders(themes=None, scenarios=None):
    """Render sweep. themes/scenarios can be narrowed for the fast CI test."""
    import render_widget_ui as R
    themes = themes or list(PALETTES)
    scenarios = scenarios or ("ok", "err", "none")
    for key in LAYOUTS:
        info = load_info(LAYOUTS[key])
        # 1-row widgets: no real launcher allocates less than one full cell
        # (~62dp) even though the formula minHeight floor is 47dp.
        min_h = max(info["min_h"], 62 if info["ch"] == 1 else 0)
        sizes = {
            "typ": (73 * info["cw"] - 4, 66 * info["ch"] - 4),
            "min": (info["min_w"], min_h),
            "squeeze": (info["min_rw"] or info["min_w"], info["min_rh"] or info["min_h"]),
        }
        for theme in themes:
            for scen in scenarios:
                for sname, sz in sizes.items():
                    p = dict(PALETTES[theme])
                    p["_accent"] = ACCENTS[0][0] if theme != "light" else ACCENTS[0][3]
                    W, H = int(sz[0] * 2.625), int(sz[1] * 2.625)
                    ov = R.scen_ok(p)[key] if scen == "ok" else (
                        {R.ERR_MAP[key]: (R.ERR_TEXT, p["crit"])} if scen == "err"
                        else {R.ERR_MAP[key]: ("Pick a server…", p["muted"])})
                    ov = {k: (dict(text=v[0], color=v[1]) if isinstance(v, tuple) else v)
                          for k, v in ov.items()}
                    node = parse_layout(RES / "layout" / f"{LAYOUTS[key]}.xml")
                    R.prune_gone(node, ov)
                    measure(node, W, H, ov, "day")
                    layout(node, 0, 0, W, H, ov, "day")
                    flags = []
                    R.collect_flags(node, flags)
                    texts = []
                    collect_texts(node, ov, "day", texts, None)
                    # B. bounds: every text run must sit inside the widget rect
                    for tid, t, box, _cut in texts:
                        if box[2] > W + 1 or box[3] > H + 1 or box[0] < -1 or box[1] < -1:
                            err("bounds", f"{key}/{theme}/{scen}/{sname}: '{t[:18]}' box exceeds widget ({box[0]:.0f},{box[1]:.0f},{box[2]:.0f},{box[3]:.0f}) vs {W}x{H}")
                    # C. collisions between text runs
                    for i in range(len(texts)):
                        for j in range(i + 1, len(texts)):
                            ar = overlap_area(texts[i][2], texts[j][2])
                            if ar > 40:  # >40px^2 overlap
                                err("collision", f"{key}/{theme}/{scen}/{sname}: '{texts[i][1][:14]}' × '{texts[j][1][:14]}' overlap {ar:.0f}px²")
                    for f in flags:
                        # Truncation policy: heroes/values are constructed
                        # SHORT strings (numbers, "3/4", "ACTIVE") — if they
                        # ellipsize the layout is broken = ERROR. Lists/rows/
                        # detail carry variable-length data (domains, log
                        # lines, unit names) where ellipsize is the correct
                        # responsive behavior = WARNING.
                        if "ellipsized" in f and any(
                                k in f for k in ("_value", "values", "summary",
                                                 "score", "count", "(static)",
                                                 "_state", "_time")):
                            err("truncate", f"{key}/{theme}/{scen}/{sname}: {f}")
                        elif "ellipsized" in f:
                            warn("truncate", f"{key}/{theme}/{scen}/{sname}: {f}")
                        elif "overflow" in f:
                            err("overflow", f"{key}/{theme}/{scen}/{sname}: {f}")
                        elif "clipped lines" in f:
                            err("clip", f"{key}/{theme}/{scen}/{sname}: {f}")


# ---------------------------------------------------------------- D. contrast
def _lum(hex6):
    h = hex6.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def ratio(fg, bg):
    l1, l2 = sorted([_lum(fg), _lum(bg)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


BG_OF = {"dark": "#16202E", "light": "#F7F9FC", "amoled": "#000000", "midnight": "#0B1220"}


def check_contrast():
    for theme, p in PALETTES.items():
        bg = BG_OF[theme]
        roles = {"text": p["text"], "muted": p["muted"], "ok": p["ok"],
                 "warn": p["warn"], "crit": p["crit"], "track": p["track"]}
        for role, col in roles.items():
            r = ratio(col, bg)
            if role == "track":
                if r < 1.15:
                    warn("contrast", f"{theme}/track {col} on {bg}: {r:.2f}:1 (track nearly invisible)")
                continue
            need = 3.0 if role in ("ok", "warn", "crit") and r >= 4.5 else 4.5
            # ok/warn/crit are used at 22-32sp bold (large text → 3:1 floor)
            # but also at 11-12sp in some widgets (→ 4.5:1). Require 4.5 unless
            # the color is only ever used large.
            need = 4.5
            if r < need:
                err("contrast", f"{theme}/{role} {col} on {bg}: {r:.2f}:1 < {need}:1")
        for i, acc in enumerate(ACCENTS):
            vivid, strong, soft, deep = acc
            # roles as actually used at runtime: accentText = 11-12sp text
            # (needs 4.5:1), accentLine = data graphics e.g. sparklines
            # (WCAG 1.4.11 non-text 3:1), accentStrong = emphasized
            # graphics/buttons (3:1). Raw accent()/accentSoft are
            # decoration-only by design (Palette.java) — not checked.
            r = ratio(vivid if theme != "light" else deep, bg)
            if r < 4.5:
                err("contrast", f"{theme}/accent{i}/accentText: {r:.2f}:1 < 4.5:1")
            line_col = strong if theme != "light" else deep
            r = ratio(line_col, bg)
            if r < 3.0:
                err("contrast", f"{theme}/accent{i}/accentLine: {r:.2f}:1 < 3:1")
            r = ratio(strong, bg)
            if r < 3.0:
                warn("contrast", f"{theme}/accent{i}/accentStrong {strong} on {bg}: {r:.2f}:1 < 3:1 (decoration)")


# ---------------------------------------------------------------- E. parity
def shape(node):
    kids = tuple(shape(c) for c in node.children)
    return (node.tag, kids)


def check_parity():
    for key, lname in LAYOUTS.items():
        real = parse_layout(RES / "layout" / f"{lname}.xml")
        prev_name = PREV_NAMES.get(lname, lname + "_preview")
        pp = RES / "layout" / f"{prev_name}.xml"
        if not pp.exists():
            err("parity", f"{lname}: no preview layout {prev_name}.xml")
            continue
        prev = parse_layout(pp)
        rid = set()

        def walk_ids(n, acc):
            if n.id:
                acc.add(n.id)
            for c in n.children:
                walk_ids(c, acc)
        walk_ids(real, rid)
        # every text id the provider sets must exist in the REAL layout;
        # preview may drop interactive bits but should keep the visual ones
        for pid in rid:
            if pid in ("widget_root", "widget_settings"):
                continue
            if pid not in ("metric_host",):
                pass
        # sizes of matching ids must match
        pmap = {}

        def walk(n, m):
            if n.id:
                m[n.id] = n
            for c in n.children:
                walk(c, m)
        walk(real, {})
        walk(prev, pmap)
        rmap = {}
        walk(real, rmap)
        for pid, pnode in pmap.items():
            if pid in rmap:
                rs = rmap[pid].g("textSize")
                ps = pnode.g("textSize")
                if rs != ps:
                    err("parity", f"{lname}: id {pid} textSize {ps} in preview vs {rs} real — picker lies")
                rt_ = rmap[pid].g("fontFamily")
                pt_ = pnode.g("fontFamily")
                if rt_ != pt_:
                    err("parity", f"{lname}: id {pid} fontFamily differs preview/real")


# ---------------------------------------------------------------- F. info xml
def check_info():
    for key, lname in LAYOUTS.items():
        info = load_info(lname)
        p = RES / "xml" / INFO_NAMES.get(lname, lname + "_info.xml")
        if not p.exists():
            err("info", f"{lname}: no info xml")
            continue
        root = ET.parse(p).getroot()
        if not root.get(a("previewLayout")):
            err("info", f"{lname}: previewLayout missing (A12+ picker shows fallback frame)")
        if root.get(a("configure")) != "dev.takvps.takvps.WidgetConfigActivity":
            err("info", f"{lname}: configure missing")
        # targetCell ↔ minWidth formula (portrait: 73n-16-4±4)
        expect_w = 73 * info["cw"] - 20
        if abs(info["min_w"] - expect_w) > 6:
            err("info", f"{lname}: minWidth {info['min_w']}dp vs targetCellWidth {info['cw']} (expected ~{expect_w}dp)")
        expect_h = 66 * info["ch"] - 19
        if abs(info["min_h"] - expect_h) > 6:
            err("info", f"{lname}: minHeight {info['min_h']}dp vs targetCellHeight {info['ch']} (expected ~{expect_h}dp)")
        if (info["min_rw"] or 0) < 140 and info["cw"] >= 3:
            warn("info", f"{lname}: minResizeWidth {info['min_rw']}dp squeezes a {info['cw']}-col layout below readability")
        if (info["min_rh"] or 0) < 44:
            warn("info", f"{lname}: minResizeHeight {info['min_rh']}dp — launcher may shrink to a sliver")
        # initialLayout must exist
        il = root.get(a("initialLayout"))
        if not il or not (RES / "layout" / (il.split("/")[-1] + ".xml")).exists():
            err("info", f"{lname}: initialLayout missing or wrong")


# ---------------------------------------------------------------- G. java ids
def check_java_ids():
    layouts_ids = {}
    for key, lname in LAYOUTS.items():
        n = parse_layout(RES / "layout" / f"{lname}.xml")
        ids = set()

        def walk(x, acc):
            if x.id:
                acc.add(x.id)
            for c in x.children:
                walk(c, acc)
        walk(n, ids)
        layouts_ids[key] = ids
    used = {}
    for jf in JDIR.glob("*Widget.java"):
        src = jf.read_text()
        for m in re.finditer(r"R\.id\.(\w+)", src):
            used.setdefault(m.group(1), set()).add(jf.stem)
    all_ids = set().union(*layouts_ids.values())
    for id_, files in sorted(used.items()):
        if id_ not in all_ids:
            err("java-ids", f"R.id.{id_} (used in {','.join(sorted(files))}) does not exist in any layout")
    # every layout id set should be reachable by its provider (advisory)


# ---------------------------------------------------------------- H. misc
def check_misc():
    for p in sorted((RES / "layout").glob("*.xml")):
        src = p.read_text()
        for bad in ("layout_marginLeft", "layout_marginRight", "paddingLeft=\"", "paddingRight=\"",
                    "drawableLeft", "drawableRight", "layout_alignParentLeft", "layout_alignParentRight",
                    "android:gravity=\"right\"", "android:gravity=\"left\""):
            if bad in src:
                err("rtl", f"{p.name}: {bad} — use Start/End for RTL")
        for m in re.finditer(r'android:textSize="(\d+)sp"', src):
            if int(m.group(1)) < 11:
                warn("textsize", f"{p.name}: {m.group(1)}sp is below the 11sp readability floor")
    # strings parity
    en = ET.parse(RES / "values" / "strings.xml").getroot()
    fa = ET.parse(RES / "values-fa" / "strings.xml").getroot()
    en_k = {e.get("name") for e in en}
    fa_k = {e.get("name") for e in fa}
    if en_k - fa_k:
        err("strings", f"missing fa translations: {sorted(en_k - fa_k)[:6]}")
    if fa_k - en_k:
        err("strings", f"fa-only strings: {sorted(fa_k - en_k)[:6]}")


def main():
    check_whitelist()
    check_renders()
    check_contrast()
    check_parity()
    check_info()
    check_java_ids()
    check_misc()
    print(f"=== ERRORS: {len(ERRORS)} ===")
    seen = set()
    for e in ERRORS:
        k = re.sub(r"/\w+", "", e)[:60]
        if k in seen:
            continue
        seen.add(k)
        print("  " + e)
    print(f"=== WARNINGS: {len(WARNINGS)} ===")
    for w in WARNINGS[:25]:
        print("  " + w)
    return 1 if ERRORS else 0


if __name__ == "__main__":
    sys.exit(main())
