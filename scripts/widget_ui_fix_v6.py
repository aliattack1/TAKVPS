#!/usr/bin/env python3
"""v6 widget UI fix wave — budget-driven redesign + mechanical repairs.

Defect classes found by scripts/widget_ui_audit.py (run first):

  1. <Switch> in widget_services/widget_firewall — NOT RemoteViews-inflatable;
     the widget crashes with "Problem loading widget" the moment it's placed.
  2. 48dp gear ImageView inside wrap-height headers — inflates every widget's
     header row to 48dp, blowing the vertical budget of 2-row widgets
     (content overlaps/clips on-device). Fix: 48dp top|end FrameLayout overlay;
     header keeps a 48dp paddingEnd so text never runs under the glyph.
  3. widget_metrics_wide cells use layout_columnWeight (GridLayout attr) inside
     a LinearLayout → 0-width cells on-device.
  4. metrics (4x2), ring (2x2), bar (4x1), status (2x1) over-budget by design:
     hand-rewritten with a computed vertical budget (see comments in each file).
  5. firewall info-XML targeted 4x1 while its layout is 4x2 content → retarget.

Previews mirror the real layout for every rewritten/transformed widget.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYOUTS = ROOT / "native" / "android-widget" / "res" / "layout"
XML_DIR = ROOT / "native" / "android-widget" / "res" / "xml"

GEAR = '''    <ImageView
        android:id="@+id/widget_settings"
        android:layout_width="48dp"
        android:layout_height="48dp"
        android:layout_gravity="top|end"
        android:alpha="0.55"
        android:src="@android:drawable/ic_menu_preferences"
        android:contentDescription="@string/widget_settings_desc"
        android:scaleType="center" />
'''

HEADER_HOST = '''            <TextView
                android:id="@+id/{hid}"
                android:layout_width="0dp"
                android:layout_height="wrap_content"
                android:layout_weight="1"
                android:text="{host_text}"
                android:textSize="{host_size}"
                android:textColor="@color/widget_text_secondary"
                android:letterSpacing="0.02"
                android:maxLines="1"
                android:ellipsize="end" />'''


def cell(label_res, value_id, bar_id):
    return f'''        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_columnWeight="1"
            android:orientation="vertical">
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/{label_res}"
                android:textSize="11sp"
                android:textColor="@color/widget_text_secondary" />
            <TextView
                android:id="@+id/{value_id}"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="17sp"
                android:textStyle="bold"
                android:textColor="@color/widget_text_primary"
                android:maxLines="1"
                android:ellipsize="end" />
            <ProgressBar
                android:id="@+id/{bar_id}"
                style="?android:attr/progressBarStyleHorizontal"
                android:layout_width="match_parent"
                android:layout_height="4dp"
                android:layout_marginTop="1dp"
                android:progressTint="@color/widget_ok"
                android:progressBackgroundTint="@color/widget_surface_track"
                android:max="100"
                android:progress="0" />
        </LinearLayout>'''


def metrics_xml(preview):
    host = 'android:text="web-01"' if preview else 'android:text="@string/widget_title"'
    sub = 'android:text="0.42 · up 9d"' if preview else ""
    subline = f'''            <TextView
                android:id="@+id/metric_sub"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:layout_marginStart="8dp"
                {sub}
                android:textSize="11sp"
                android:textColor="@color/widget_text_secondary"
                android:maxLines="1"
                android:ellipsize="end" />'''
    cells = "\n".join([
        cell("widget_cpu", "metric_cpu_value", "metric_cpu_bar"),
        cell("widget_ram", "metric_ram_value", "metric_ram_bar"),
        cell("widget_swap", "metric_swap_value", "metric_swap_bar"),
        cell("widget_disk", "metric_disk_value", "metric_disk_bar"),
    ])
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- 4x2 metrics — 2x2 grid of value+bar cells.
     v6 budget: 24pd padding + 14.6 header + 4 + 2x(13.4+22+1+4)=80.8 = 123.4dp
     (128 available). Gear is a 48dp top|end overlay — a wrap-height header
     holding a 48dp ImageView used to eat 33dp. The sub/error line moved into
     the header so the grid keeps 18sp values. -->
<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent">

    <LinearLayout
        android:id="@+id/widget_root"
        android:layout_width="match_parent"
        android:layout_height="match_parent"
        android:orientation="vertical"
        android:background="@drawable/widget_bg"
        android:padding="@dimen/widget_padding_compact">

        <!-- header: hostname + meta/error on ONE line -->
        <LinearLayout
            android:layout_width="match_parent"
            android:layout_height="wrap_content"
            android:orientation="horizontal"
            android:gravity="center_vertical"
            android:paddingEnd="48dp">

            <TextView
                android:id="@+id/metric_host"
                android:layout_width="0dp"
                android:layout_height="wrap_content"
                android:layout_weight="1"
                {host}
                android:textSize="12sp"
                android:textColor="@color/widget_text_secondary"
                android:letterSpacing="0.02"
                android:maxLines="1"
                android:ellipsize="end" />
{subline}
        </LinearLayout>

        <GridLayout
            android:layout_width="match_parent"
            android:layout_height="0dp"
            android:layout_weight="1"
            android:layout_marginTop="4dp"
            android:columnCount="2"
            android:rowCount="2"
            android:useDefaultMargins="false"
            android:alignmentMode="alignBounds">
{cells}
        </GridLayout>
    </LinearLayout>

{GEAR}</FrameLayout>
'''


def ring_half(icon_id, value_id, label_res, preview):
    value = 'android:text="23%"' if preview else ""
    return f'''        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:gravity="center_horizontal">

            <TextView
                android:id="@+id/{value_id}"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                {value}
                android:textSize="17sp"
                android:textStyle="bold"
                android:textColor="@color/widget_text_primary"
                android:maxLines="1"
                android:ellipsize="end" />

            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/{label_res}"
                android:textSize="11sp"
                android:textColor="@color/widget_text_secondary" />

            <ImageView
                android:id="@+id/{icon_id}"
                android:layout_width="20dp"
                android:layout_height="20dp"
                android:layout_marginTop="2dp"
                android:scaleType="fitCenter"
                android:contentDescription="@string/{label_res}" />
        </LinearLayout>'''


def ring_xml(preview):
    host = 'android:text="web-01"' if preview else 'android:text="@string/widget_title"'
    sub = 'android:text="load 0.42"' if preview else ""
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- 2x2 metrics rings — value+label+donut stacked per half.
     v6 budget: 16 + 14.6 + 4 + 57.4 + 4 + 13.4 = 109.8dp — fits both the
     128dp typical cell and the 113dp minHeight floor.
     The old 44dp inline icons left the 22sp values ~6dp of width — text was
     crushed to "…". Icons are now 20dp under the text; halves are weighted. -->
<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent">

    <LinearLayout
        android:id="@+id/widget_root"
        android:layout_width="match_parent"
        android:layout_height="match_parent"
        android:orientation="vertical"
        android:background="@drawable/widget_bg"
        android:padding="@dimen/widget_padding_compact">

        <LinearLayout
            android:layout_width="match_parent"
            android:layout_height="wrap_content"
            android:orientation="horizontal"
            android:gravity="center_vertical"
            android:paddingEnd="48dp">

            <TextView
                android:id="@+id/ring_host"
                android:layout_width="0dp"
                android:layout_height="wrap_content"
                android:layout_weight="1"
                {host}
                android:textSize="12sp"
                android:textColor="@color/widget_text_secondary"
                android:letterSpacing="0.02"
                android:maxLines="1"
                android:ellipsize="end" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="match_parent"
            android:layout_height="0dp"
            android:layout_weight="1"
            android:layout_marginTop="4dp"
            android:orientation="horizontal"
            android:gravity="center">

{ring_half("ring_cpu", "ring_cpu_value", "widget_cpu", preview)}
{ring_half("ring_ram", "ring_ram_value", "widget_ram", preview)}
        </LinearLayout>

        <TextView
            android:id="@+id/ring_sub"
            android:layout_width="match_parent"
            android:layout_height="wrap_content"
            android:layout_marginTop="4dp"
            {sub}
            android:textSize="11sp"
            android:textColor="@color/widget_text_secondary"
            android:maxLines="1"
            android:ellipsize="end" />
    </LinearLayout>

{GEAR}</FrameLayout>
'''


def bar_xml(preview):
    host = 'android:text="web-01"' if preview else 'android:text="@string/widget_title"'
    values = 'android:text="CPU 23 · RAM 41 · DSK 94"' if preview else ""
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- 4x1 metrics bar — hostname left, three values right, ONE row.
     v6 budget (47dp min height): 16dp padding + 14.6dp line = 30.6dp.
     The old two-column header (host stacked over a 24dp gear) needed 40.6dp
     and the 4-metric string overflowed; values are now a compact single line
     (SWAP dropped — it is the least critical of the four). -->
<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent">

    <LinearLayout
        android:id="@+id/widget_root"
        android:layout_width="match_parent"
        android:layout_height="match_parent"
        android:orientation="horizontal"
        android:gravity="center_vertical"
        android:background="@drawable/widget_bg"
        android:padding="@dimen/widget_padding_compact"
        android:paddingEnd="44dp">

        <TextView
            android:id="@+id/bar_host"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            {host}
            android:textSize="12sp"
            android:textColor="@color/widget_text_secondary"
            android:letterSpacing="0.02"
            android:maxLines="1"
            android:ellipsize="end" />

        <TextView
            android:id="@+id/bar_values"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:layout_marginStart="@dimen/widget_gap"
            {values}
            android:gravity="end"
            android:textSize="12sp"
            android:textStyle="bold"
            android:textColor="@color/widget_text_primary"
            android:maxLines="1"
            android:ellipsize="end" />
    </LinearLayout>

{GEAR}</FrameLayout>
'''


def status_xml(preview):
    host = 'android:text="web-01"' if preview else 'android:text="@string/widget_title"'
    state = 'android:text="@string/widget_up"' if preview else ""
    detail = 'android:text="0.042 · up 9d"' if preview else ""
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- 2x1 status pill — dot + host/State on ONE line + detail under.
     v6 budget (62dp): 16dp padding + max(13.4 host, 24.4 state) + 2 + 13.4
     = 56.2dp. The old 3 stacked lines needed 53.6dp of content in a 38dp box. -->
<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent"
    android:layout_height="match_parent">

    <LinearLayout
        android:id="@+id/widget_root"
        android:layout_width="match_parent"
        android:layout_height="match_parent"
        android:orientation="horizontal"
        android:gravity="center_vertical"
        android:background="@drawable/widget_bg"
        android:padding="@dimen/widget_padding_compact"
        android:paddingEnd="40dp">

        <ImageView
            android:id="@+id/status_dot"
            android:layout_width="@dimen/widget_dot"
            android:layout_height="@dimen/widget_dot"
            android:layout_marginEnd="@dimen/widget_gap"
            android:src="@drawable/widget_dot"
            android:contentDescription="@string/widget_up" />

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical">

            <LinearLayout
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:orientation="horizontal"
                android:gravity="center_vertical">

                <TextView
                    android:id="@+id/status_host"
                    android:layout_width="0dp"
                    android:layout_height="wrap_content"
                    android:layout_weight="1"
                    {host}
                    android:textSize="11sp"
                    android:textColor="@color/widget_text_secondary"
                    android:maxLines="1"
                    android:ellipsize="end" />

                <TextView
                    android:id="@+id/status_state"
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:layout_marginStart="4dp"
                    {state}
                    android:textSize="20sp"
                    android:textStyle="bold"
                    android:textColor="@color/widget_ok"
                    android:maxLines="1" />
            </LinearLayout>

            <TextView
                android:id="@+id/status_detail"
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:layout_marginTop="2dp"
                {detail}
                android:textSize="11sp"
                android:textColor="@color/widget_text_secondary"
                android:maxLines="1"
                android:ellipsize="end" />
        </LinearLayout>
    </LinearLayout>

{GEAR}</FrameLayout>
'''


REWRITES = {
    "widget_metrics": (metrics_xml, "widget_metrics_preview"),
    "widget_metrics_ring": (ring_xml, "widget_metrics_ring_preview"),
    "widget_metrics_bar": (bar_xml, "widget_metrics_bar_preview"),
    "widget_status": (status_xml, "widget_status_preview"),
}

GEAR_RE = re.compile(r'<ImageView\s+android:id="@\+id/widget_settings".*?/>', re.S)
OPEN_TAG_RE = re.compile(r'<(LinearLayout|FrameLayout)\b[^>]*>')


def transform(path: Path, fw_state_fix=False):
    """Mechanical fixes: Switch→TextView, gear overlay, columnWeight→weight."""
    text = path.read_text()
    if "<FrameLayout" in text:          # already transformed (idempotency)
        return False
    orig = text

    # 1. Switch is not RemoteViews-inflatable — same layout role as TextView
    #    (the provider only ever sets text/colors/click on these ids).
    text = text.replace("<Switch", "<TextView")
    text = re.sub(r'\s*android:checked="[^"]*"', "", text)

    # 2. metrics_wide: columnWeight is a GridLayout attr — useless in its
    #    LinearLayout row, leaving 0dp cells with no weight.
    text = text.replace('android:layout_columnWeight="1"', 'android:layout_weight="1"')

    # 3. gear → overlay
    m = GEAR_RE.search(text)
    if m:
        # paddingEnd on the container that held the gear
        before = text[:m.start()]
        opens = list(OPEN_TAG_RE.finditer(before))
        if opens:
            o = opens[-1]
            tag = o.group(0)
            if "paddingEnd" not in tag:
                text = text[:o.start()] + tag[:-1] + ' android:paddingEnd="48dp">' + text[o.end():]
                m = GEAR_RE.search(text)
        text = text[:m.start()].rstrip() + "\n" + text[m.end():].lstrip("\n")
        # wrap root
        text = text.replace(
            '<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"',
            '<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    android:layout_width="match_parent"\n'
            '    android:layout_height="match_parent">\n\n'
            '    <LinearLayout', 1)
        close = text.rfind("</LinearLayout>")
        text = text[:close] + "</LinearLayout>\n\n" + GEAR + "</FrameLayout>" + text[close + len("</LinearLayout>"):]

    if fw_state_fix:
        # firewall hero 32sp → 28sp: fits the 4x2 budget after the switch fix
        text = text.replace('android:textSize="32sp"', 'android:textSize="28sp"')

    if text != orig:
        path.write_text(text)
        return True
    return False


def main():
    changed = []
    # hand-rewrites (+ previews)
    for name, (fn, prev) in REWRITES.items():
        (LAYOUTS / f"{name}.xml").write_text(fn(False))
        (LAYOUTS / f"{prev}.xml").write_text(fn(True))
        changed += [f"{name}.xml", f"{prev}.xml"]

    # mechanical transform for the rest (real + preview)
    preview_targets = {"widget_logwatch": "widget_log_watch_preview",
                       "widget_clock": "widget_server_clock_preview"}
    for p in sorted(LAYOUTS.glob("widget_*.xml")):
        if p.stem in REWRITES or p.stem.endswith("_preview"):
            continue
        prev_name = preview_targets.get(p.stem, p.stem + "_preview")
        pp = LAYOUTS / f"{prev_name}.xml"
        for target, fw in ((p, p.stem == "widget_firewall"), (pp, pp.stem == "widget_firewall_preview")):
            if target.exists() and transform(target, fw):
                changed.append(target.name)

    # firewall info: the layout is 4x2 content (state + detail + switch + stamp)
    info = XML_DIR / "widget_firewall_info.xml"
    t = info.read_text()
    t = t.replace('android:targetCellHeight="1"', 'android:targetCellHeight="2"')
    t = t.replace('android:minHeight="47dp"', 'android:minHeight="113dp"')
    t = t.replace('android:minResizeHeight="47dp"', 'android:minResizeHeight="113dp"')
    t = t.replace('android:maxResizeHeight="113dp"', 'android:maxResizeHeight="179dp"')
    t = t.replace("4×1", "4×2")
    info.write_text(t)
    changed.append("widget_firewall_info.xml")

    # resize floors: a launcher may legally shrink a resizable widget down to
    # minResize*, and every render below the content budget clipped text
    # (2x2 widgets could be squeezed to 53x47dp). Policy: no vertical shrink
    # below the default (content is fixed-height; growth still works), no
    # horizontal shrink below the default for 2-column widgets, and 1-row
    # widgets never go below one full cell (~62dp).
    for p in sorted(XML_DIR.glob("widget_*_info.xml")):
        t = p.read_text()
        o = t
        m = re.search(r'android:minHeight="(\d+)dp"', t)
        min_h = int(m.group(1)) if m else 113
        row1 = min_h <= 60
        floor_h = 62 if row1 else min_h
        m = re.search(r'android:minWidth="(\d+)dp"', t)
        min_w = int(m.group(1)) if m else 126
        floor_w = 199 if min_w > 200 else min_w
        t = re.sub(r'android:minResizeHeight="\d+dp"', f'android:minResizeHeight="{floor_h}dp"', t)
        t = re.sub(r'android:minResizeWidth="\d+dp"', f'android:minResizeWidth="{floor_w}dp"', t)
        if t != o:
            p.write_text(t)
            changed.append(p.name)

    # metrics_wide is a 3-column layout: at the 199dp generic floor its
    # columns are 61dp and the disk value ("94% · 13d") ellipsizes away.
    # No horizontal shrink for this one (vertical floors already applied).
    mw = XML_DIR / "widget_metrics_wide_info.xml"
    if mw.exists():
        t = mw.read_text()
        o = t
        t = re.sub(r'android:minResizeWidth="\d+dp"', 'android:minResizeWidth="272dp"', t)
        if t != o:
            mw.write_text(t)
            changed.append(mw.name)

    print(f"{len(changed)} files changed:")
    for c in changed:
        print("  " + c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
