#!/usr/bin/env python3
"""Compose labelled contact sheets from render_widget_ui renders.

Groups the 19 widgets into a few sheets (ok state, dark theme) at a readable
scale, plus a squeeze sheet at every widget's min-resize floor. Images are
for eyeballing; the renderer's flag list is the mechanical check.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_widget_ui import OUT, LAYOUTS, load_info, render_one, sheet  # noqa: E402

GROUPS = [
    ("sheet1_metrics", ["metrics", "metrics_bar", "metrics_ring", "metrics_wide"]),
    ("sheet2_docker", ["docker", "docker_wide", "commands", "games"]),
    ("sheet3_fleet", ["firewall", "status", "fleet", "health"]),
    ("sheet4_info", ["updates", "certs", "processes", "net"]),
    ("sheet5_more", ["services", "logwatch", "clock"]),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, keys in GROUPS:
        items = []
        for k in keys:
            info = load_info(LAYOUTS[k])
            img, flags, _ = render_one(k, "ok", "dark")
            tag = f"{k}  ({info['cw']}x{info['ch']} cells)"
            if flags:
                tag += f"  [{len(flags)} flags]"
            items.append((tag, img))
        p = sheet(items, OUT / f"{name}.png", cols=1, scale=0.78)
        print("wrote", p)

    # squeeze sheet: every widget at its own min-resize floor
    items = []
    for k in LAYOUTS:
        info = load_info(LAYOUTS[k])
        w = info["min_rw"] or info["min_w"]
        h = info["min_rh"] or info["min_h"]
        img, flags, _ = render_one(k, "ok", "dark", size=(w, h))
        items.append((f"{k}  squeeze {w:.0f}x{h:.0f}dp  [{len(flags)} flags]", img))
    p = sheet(items, OUT / "sheet6_squeeze.png", cols=1, scale=0.78)
    print("wrote", p)


if __name__ == "__main__":
    main()
