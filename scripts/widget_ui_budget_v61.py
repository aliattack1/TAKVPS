#!/usr/bin/env python3
"""v6.1 budget pass — reclaim vertical space in the list-widget family.

After the engine's dimens bug was fixed (padding/margins were silently 0 in
every render), the audit now shows the TRUE budgets, and the list widgets
(docker, games, certs, processes, services, firewall) are 10-35dp over their
4x2 boxes: text runs overlap the stamp / next row on a real device.

Reclaims per layout (real + preview, keeping ids and roles):
  - root padding -> compact 8dp            (-8dp)
  - hero 28sp/22sp -> 20sp                (-4..-9.8dp)
  - gap margins 8dp -> 4dp                (-4dp)
  - mono lists get lineSpacingExtra=-4sp  (-3..-12dp)
  - services/processes rows -2sp           (-8dp)
  - header paddingEnd 48 -> 40 (glyph only needs ~36dp clearance)
  - 2-wide + 1-row widgets: gear box 48 -> 36dp, paddingEnd -> 30
Also raises logwatch/metrics_bar horizontal floors (log lines and the
4-metric string need full width) and shortens two Java detail formats.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAY = ROOT / "native" / "android-widget" / "res" / "layout"
XML = ROOT / "native" / "android-widget" / "res" / "xml"

# widget key -> hero ids to shrink to 20sp
HEROES = {
    "widget_docker": ["docker_summary"],
    "widget_docker_wide": ["dw_summary"],
    "widget_games": ["games_summary"],
    "widget_firewall": ["fw_state"],
    "widget_certs": ["cert_hero"],
}

# layouts whose mono/list TextViews get tight leading
TIGHT_LISTS = {
    "widget_docker": ["docker_list"],
    "widget_docker_wide": ["dw_list"],
    "widget_games": ["games_list"],
    "widget_certs": ["cert_rows"],
    "widget_logwatch": ["log_body"],
}

# 2-column and 1-row widgets: smaller gear overlay
NARROW = {"widget_status", "widget_metrics_bar", "widget_metrics_ring",
          "widget_health", "widget_updates", "widget_certs",
          "widget_server_clock", "widget_clock", "widget_clock_preview",
          "widget_status_preview", "widget_metrics_bar_preview",
          "widget_metrics_ring_preview", "widget_health_preview",
          "widget_updates_preview", "widget_certs_preview",
          "widget_server_clock_preview"}


def patch(path, narrow):
    t = path.read_text()
    o = t
    # root/content padding -> compact (widget_root only)
    t = t.replace('android:padding="@dimen/widget_padding"',
                  'android:padding="@dimen/widget_padding_compact"')
    # gaps 8dp -> 4dp (keep gap_tight as is)
    t = t.replace('android:layout_marginTop="@dimen/widget_gap"',
                  'android:layout_marginTop="@dimen/widget_gap_tight"')
    # heroes -> 20sp (the [^/]*? form died on the '/' inside @dimen/ refs;
    # previews share the resize or the picker preview lies about text size)
    for hid in HEROES.get(path.stem.replace("_preview", ""), []):
        t = re.sub(rf'(android:id="@\+id/{hid}"[\s\S]*?android:textSize=")(?:22|28)sp"',
                   r'\g<1>20sp"', t)
    # repair any earlier unquoted hero rewrite (textSize="20sp without close)
    t = re.sub(r'android:textSize="20sp\n', 'android:textSize="20sp"\n', t)
    # tight leading on list bodies
    for lid in TIGHT_LISTS.get(path.stem, []):
        t = re.sub(rf'(android:id="@\+id/{lid}"((?!</TextView>).)*?android:maxLines="[0-9]+"[^/]*/>)',
                   r'\1', t, flags=re.S)  # no-op guard; insertion below
        if "lineSpacingExtra" not in t.split(f'@+id/{lid}', 1)[-1][:800]:
            t = t.replace(f'android:id="@+id/{lid}"',
                          f'android:id="@+id/{lid}"\n        android:lineSpacingExtra="-4sp"', 1)
    # services/processes rows: -3sp leading (rows were still ~1-2dp over)
    for lid in ("svc_switch0", "svc_switch1", "svc_switch2", "svc_switch3",
                "svc_row0", "svc_row1", "svc_row2", "svc_row3",
                "proc_row0", "proc_row1", "proc_row2", "proc_row3", "proc_notice"):
        if f'@+id/{lid}' in t:
            block = t.split(f'@+id/{lid}', 1)[-1][:600]
            if "lineSpacingExtra" not in block:
                t = t.replace(f'android:id="@+id/{lid}"',
                              f'android:id="@+id/{lid}"\n        android:lineSpacingExtra="-3sp"', 1)
            elif '-2sp' in block:
                t = t.replace(f'android:id="@+id/{lid}"\n        android:lineSpacingExtra="-2sp"',
                              f'android:id="@+id/{lid}"\n        android:lineSpacingExtra="-3sp"', 1)
    # docker + firewall + services: move the trailing meta line into the
    # header line (host left, meta right) — the dedicated footer line did
    # not fit the 113dp min. Java only sets text/color on these ids, so
    # placement is free.
    if path.stem.replace("_preview", "") in ("widget_docker", "widget_firewall", "widget_services"):
        base = path.stem.replace("_preview", "")
        host = {"widget_docker": "docker_host", "widget_firewall": "fw_host",
                "widget_services": "svc_host"}[base]
        stamp = {"widget_docker": "docker_stamp", "widget_firewall": "fw_stamp",
                 "widget_services": "svc_hint"}[base]
        m = re.search(rf'(android:id="@\+id/{host}"[\s\S]*?android:ellipsize="end" />)', t)
        if m:
            stamp_tv = (f'\n\n            <TextView\n'
                        f'                android:id="@+id/{stamp}"\n'
                        f'                android:layout_width="wrap_content"\n'
                        f'                android:layout_height="wrap_content"\n'
                        f'                android:layout_marginStart="4dp"\n'
                        f'                android:textSize="11sp"\n'
                        f'                android:textColor="@color/widget_text_secondary"\n'
                        f'                android:maxLines="1"\n'
                        f'                android:ellipsize="end" />')
            if stamp_tv not in t and t.count(f'@+id/{stamp}"') == 1:
                t = t.replace(m.group(1), m.group(1) + stamp_tv, 1)
            # drop the old footer stamp TextView (the LAST occurrence)
            m2 = list(re.finditer(rf'\n\s*<TextView\s+android:id="@\+id/{stamp}"[\s\S]*?/>', t))
            if len(m2) > 1:
                s, e = m2[-1].span()
                t = t[:s] + "\n" + t[e:]
    # gear clearance: 48dp box + paddingEnd 48 -> 40dp (wide) / 36dp + 30 (narrow)
    pe, gear = ("30dp", "36dp") if narrow else ("40dp", "48dp")
    t = t.replace('android:paddingEnd="48dp"', f'android:paddingEnd="{pe}"')
    t = re.sub(r'(android:id="@\+id/widget_settings"\s+android:layout_width=")48dp("\s+android:layout_height=")48dp',
               rf'\g<1>{gear}\g<2>{gear}', t)
    if t != o:
        path.write_text(t)
        return True
    return False


def main():
    changed = []
    for p in sorted(LAY.glob("widget_*.xml")):
        if patch(p, p.stem in NARROW):
            changed.append(p.name)
    # horizontal floors for text-dense widgets
    for name, w in (("widget_log_watch_info", 272), ("widget_metrics_bar_info", 272),
                    ("widget_firewall_info", 272)):
        p = XML / f"{name}.xml"
        if p.exists():
            t = p.read_text()
            o = t
            t = re.sub(r'android:minResizeWidth="\d+dp"', f'android:minResizeWidth="{w}dp"', t)
            if t != o:
                p.write_text(t)
                changed.append(p.name)
    print(f"{len(changed)} files patched:")
    for c in changed:
        print("  " + c)


if __name__ == "__main__":
    sys.exit(main())
