#!/usr/bin/env python3
"""Cycle 3: add previewLayout (A12+) + previewImage (A11-) to all 19 providers.

Strategy per official docs:
- previewLayout: a static clone of the live layout with representative
  sample text — no code runs, so it must be data-free by construction.
- previewImage: one generated PNG per size family (2x2, 4x2, 4x1) — the
  A11- bitmap fallback path.
"""
import re
from pathlib import Path

RES = Path("/home/z/my-project/native/android-widget/res")
LAY = RES / "layout"

# per-widget sample content: header + id->sample text overrides
SAMPLES = {
    "metrics":       {"metric_cpu_value": "23%", "metric_ram_value": "41%",
                      "metric_swap_value": "4%", "metric_disk_value": "67%",
                      "metric_sub": "load 0.42 · 4 cores · 2.3 GB free"},
    "metrics_bar":   {"bar_cpu": "CPU 23%", "bar_ram": "RAM 41%",
                      "bar_swap": "swap 4%", "bar_disk": "disk 67%"},
    "metrics_ring":  {},
    "metrics_wide":  {"wide_cpu": "23%", "wide_ram": "41%"},
    "docker":        {"docker_summary": "7/9", "docker_stamp": "3 running · just now"},
    "docker_wide":   {},
    "status":        {"st_summary": "up 14 days", "st_detail": "load 0.42 · 4 cores"},
    "fleet":         {"fleet_summary": "up 3   warn 1   crit 0   down 0"},
    "health":        {},
    "net":           {"net_summary": "↓ 1.2 MB/s  ↑ 340 KB/s"},
    "processes":     {"proc_notice": "top processes by CPU"},
    "services":      {"svc_notice": "all units active"},
    "updates":       {"upd_summary": "9 packages · 0 security"},
    "firewall":      {"fw_summary": "12 rules · allow 80/443"},
    "certs":         {"cert_summary": "3 certificates · next 41 days"},
    "games":         {"games_summary": "2/3 running"},
    "log_watch":     {"log_tail": "systemd[1]: Started daily apt upgrade."},
    "commands":      {"cmd_notice": "tap a command to run it"},
    "server_clock":  {"clock_time": "14:32", "clock_zone": "UTC+03:30"},
}

# info-xml stem -> live layout filename stem (two files diverge)
LAYOUT_OF = {"log_watch": "logwatch", "server_clock": "clock"}

FAMILY = {"certs": "2x2", "health": "2x2", "updates": "2x2", "metrics_ring": "2x2",
          "server_clock": "2x2", "firewall": "4x1", "metrics_bar": "4x1", "status": "4x1"}


def make_preview(stem: str) -> str:
    src = (LAY / f"widget_{LAYOUT_OF.get(stem, stem)}.xml").read_text()
    ov = SAMPLES.get(stem, {})
    # previews show a server hostname instead of the generic title string
    src = src.replace('android:text="@string/widget_title"', 'android:text="web-01"')
    for id_, text in ov.items():
        # set android:text on the tag carrying this id (drop any existing text attr)
        pat = re.compile(r'(android:id="@\+id/' + id_ + r'")([^>]*?)(/>|>)', re.S)
        def rep(m):
            head, body, tail = m.group(1), m.group(2), m.group(3)
            body2 = re.sub(r'\s*android:text="[^"]*"', '', body)
            return f'{head}{body2} android:text="{text}" {tail}'.replace("  >", ">").replace("  />", " />")
        src, n = pat.subn(rep, src, count=1)
    return src


made = []
for stem in SAMPLES:
    out = LAY / f"widget_{stem}_preview.xml"
    out.write_text(make_preview(stem))
    made.append(stem)
print(f"generated {len(made)} preview layouts")

for stem in made:
    f = RES / "xml" / f"widget_{stem}_info.xml"
    if not f.exists():
        continue
    s = f.read_text()
    if "previewLayout" in s:
        continue
    fam = FAMILY.get(stem, "4x2")
    ins = (f'android:previewLayout="@layout/widget_{stem}_preview"\n'
           f'    android:previewImage="@drawable/widget_preview_{fam}"\n    ')
    s = s.replace('android:description=', ins + 'android:description=')
    f.write_text(s)
print("info xmls wired with previewLayout + previewImage")
