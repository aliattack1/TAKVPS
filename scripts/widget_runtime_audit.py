#!/usr/bin/env python3
"""Runtime-error audit for the widget family — things a clean compile and
the layout audit cannot see.

  A. Per-provider id cross-check: every R.id.X a provider references must
     exist in the layouts THAT provider inflates. A RemoteViews action on a
     missing id is a silent no-op (or a crash for reflection actions) —
     e.g. after a layout rewrite moves or drops a view.
  B. PendingIntent mutability: every PendingIntent.get*() call must include
     FLAG_IMMUTABLE/FLAG_MUTABLE — bare calls throw on Android 12+.
  C. RemoteViews reflection calls (setInt/setBoolean/...) — the target id
     must exist AND the method must exist on the view type it resolves to
     in that layout (e.g. setInt(id,"setChecked") on a TextView crashes at
     apply time).
  D. Exact alarms: every setExactAndAllowWhileIdle call must have a
     SecurityException fallback nearby (Android 12+/14 deny-by-default).
  E. Manifest: 19 receivers each declaring APPWIDGET_UPDATE and
     BOOT_COMPLETED (BaseWidget re-arms alarms on boot).

Exit 1 on any finding.
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JDIR = ROOT / "native" / "android-widget" / "java" / "dev" / "takvps" / "takvps"
LAY = ROOT / "native" / "android-widget" / "res" / "layout"
sys.path.insert(0, str(ROOT / "scripts"))

FINDINGS = []


def err(where, msg):
    FINDINGS.append(f"[{where}] {msg}")


# ---------------------------------------------------------------- helpers
def layout_ids(path):
    ids = set()
    for el in ET.parse(path).getroot().iter():
        for k, v in el.attrib.items():
            if k.endswith("}id") and v.startswith("@+id/"):
                ids.add(v[len("@+id/"):])
    # also ids referenced (not declared) — @id/foo usages
    txt = path.read_text()
    ids |= set(re.findall(r'"@id/(\w+)"', txt))
    return ids


ALL_LAYOUTS = {p.stem: layout_ids(p) for p in LAY.glob("widget_*.xml")
               if not p.stem.endswith("_preview")}


def provider_layouts(src):
    """Layout file stems this source inflates (R.layout.widget_x)."""
    return re.findall(r"R\.layout\.(\w+)", src)


# ---------------------------------------------------------------- A + C
def check_provider_ids():
    for jf in sorted(JDIR.glob("*.java")):
        src = jf.read_text()
        if "R.id." not in src:
            continue
        stems = provider_layouts(src)
        if stems:
            valid = set()
            per_tag = {}      # id -> set(view tags it can be in this file)
            for s in stems:
                p = LAY / f"{s}.xml"
                if not p.exists():
                    err("layout-missing", f"{jf.name}: inflates R.layout.{s} — no such layout")
                    continue
                valid |= layout_ids(p)
                for el in ET.parse(p).getroot().iter():
                    for k, v in el.attrib.items():
                        if k.endswith("}id") and v.startswith("@+id/"):
                            per_tag.setdefault(v[len("@+id/"):], set()).add(el.tag)
        else:
            # Shared helpers (BaseWidget/WidgetActions): ids passed between
            # providers — validate against the union of all layouts.
            valid = set().union(*ALL_LAYOUTS.values()) if ALL_LAYOUTS else set()
            per_tag = {}
            for s, ids in ALL_LAYOUTS.items():
                for el in ET.parse(LAY / f"{s}.xml").getroot().iter():
                    for k, v in el.attrib.items():
                        if k.endswith("}id") and v.startswith("@+id/"):
                            per_tag.setdefault(v[len("@+id/"):], set()).add(el.tag)
        for ref in set(re.findall(r"R\.id\.(\w+)", src)):
            if ref not in valid:
                err("id", f"{jf.name}: R.id.{ref} not in its layout(s) "
                          f"({', '.join(stems) or 'union'}) — RemoteViews action is a no-op/crash")

        # C. reflection calls: method must exist on the view type
        #    (TextView lineage here; conservative method whitelist by tag)
        OK_METHODS = {
            "ImageView": {"setColorFilter", "setImageResource", "setImageBitmap", "setAlpha", "setScaleType"},
            "TextView": {"setTextColor", "setTextSize", "setText", "setAlpha"},
            "Button": {"setTextColor", "setTextSize", "setText", "setAlpha"},
            "ProgressBar": {"setProgress", "setMax"},
        }
        for m in re.finditer(r'set(?:Int|Boolean|Long|Float)\(\s*R\.id\.(\w+)\s*,\s*"(\w+)"', src):
            vid, method = m.group(1), m.group(2)
            if vid not in valid:
                continue  # already flagged by the id check
            tags = per_tag.get(vid, set())
            bad = [t for t in tags if t in OK_METHODS and method not in OK_METHODS[t]]
            if bad and tags <= set(OK_METHODS):
                err("reflection", f"{jf.name}: setInt(R.id.{vid}, \"{method}\") — "
                                   f"{vid} is {sorted(tags)}; no such method there "
                                   f"(crashes at RemoteViews apply)")


# ---------------------------------------------------------------- B
def check_pending_intents():
    for jf in sorted(JDIR.glob("*.java")):
        src = jf.read_text()
        for m in re.finditer(r"PendingIntent\.get\w+\(", src):
            # capture the full call: to the next ");" (call sites are short)
            start = m.start()
            end = src.find(");", start)
            call = src[start:end] if end > 0 else src[start:start + 400]
            if "FLAG_IMMUTABLE" in call or "FLAG_MUTABLE" in call:
                continue
            # flags passed as a variable (e.g. `..., flags)`): resolve its
            # assignment within the enclosing method (search backwards)
            var = re.search(r",\s*(\w+)\s*$", call.strip())
            if var:
                name = var.group(1)
                head = src[max(0, start - 1200):start]
                assign = re.findall(rf"\b{name}\s*\|?=", head)
                last = head.rfind(name)
                chunk = head[max(0, last - 700):]
                if re.search(rf"\b{name}\b[^=]*=", chunk) and \
                        ("FLAG_IMMUTABLE" in chunk or "FLAG_MUTABLE" in chunk):
                    continue
                err("pendingintent", f"{jf.name}: variable '{name}' in "
                                     f"PendingIntent call has no FLAG_IMMUTABLE/MUTABLE "
                                     f"assignment nearby: ...{call[:60]}...")
                continue
            line = src[:start].count("\n") + 1
            err("pendingintent", f"{jf.name}:{line}: bare PendingIntent call — "
                                 f"throws IllegalArgumentException on Android 12+: ...{call[:90]}...")


# ---------------------------------------------------------------- D
def check_exact_alarms():
    for jf in sorted(JDIR.glob("*.java")):
        src = jf.read_text()
        for m in re.finditer(r"\.setExactAndAllowWhileIdle\(", src):
            window = src[m.start():m.start() + 700]
            if "catch (SecurityException" not in window:
                line = src[:m.start()].count("\n") + 1
                err("alarm", f"{jf.name}:{line}: setExactAndAllowWhileIdle without a "
                             f"SecurityException fallback (Android 12+/14 deny-by-default)")


# ---------------------------------------------------------------- E
def check_manifest_boot():
    import patch_android_widget as paw
    n = paw.MANIFEST_BLOCK.count("android.intent.action.BOOT_COMPLETED")
    if n != len(paw.WIDGETS):
        err("manifest", f"BOOT_COMPLETED in {n}/{len(paw.WIDGETS)} widget receiver filters")
    u = paw.MANIFEST_BLOCK.count("APPWIDGET_UPDATE")
    if u != len(paw.WIDGETS):
        err("manifest", f"APPWIDGET_UPDATE in {u}/{len(paw.WIDGETS)} receiver filters")


def main():
    check_provider_ids()
    check_pending_intents()
    check_exact_alarms()
    check_manifest_boot()
    print(f"=== runtime-audit findings: {len(FINDINGS)} ===")
    for f in FINDINGS:
        print("  " + f)
    return 1 if FINDINGS else 0


if __name__ == "__main__":
    sys.exit(main())
