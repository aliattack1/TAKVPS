#!/usr/bin/env python3
"""Write the 12 new res/xml/appwidget-provider info files."""
from pathlib import Path

X = Path("/home/z/my-project/native/android-widget/res/xml")

# class-stem → (minWidth dp, minHeight dp, cells WxH, desc string res)
SPECS = {
    "metrics_ring":  (140, 140, "2x2", "widget_desc_widget_metrics_ring"),
    "metrics_wide":  (250, 200, "4x3", "widget_desc_widget_metrics_wide"),
    "docker_wide":   (250, 200, "4x3", "widget_desc_widget_docker_wide"),
    "fleet":         (250, 200, "4x3", "widget_desc_widget_fleet"),
    "health":        (140, 140, "2x2", "widget_desc_widget_health"),
    "updates":       (140, 140, "2x2", "widget_desc_widget_updates"),
    "certs":         (140, 140, "2x2", "widget_desc_widget_certs"),
    "processes":     (250, 140, "4x2", "widget_desc_widget_processes"),
    "net":           (250, 140, "4x2", "widget_desc_widget_net"),
    "services":      (250, 140, "4x2", "widget_desc_widget_services"),
    "logwatch":      (250, 140, "4x2", "widget_desc_widget_logwatch"),
    "clock":         (140, 140, "2x2", "widget_desc_widget_clock"),
}

TPL = '''<?xml version="1.0" encoding="utf-8"?>
<appwidget-provider xmlns:android="http://schemas.android.com/apk/res/android"
    android:minWidth="{minw}dp"
    android:minHeight="{minh}dp"
    android:targetCellWidth="{cw}"
    android:targetCellHeight="{ch}"
    android:updatePeriodMillis="1800000"
    android:initialLayout="@layout/widget_{stem}"
    android:configure="dev.takvps.takvps.WidgetConfigActivity"
    android:resizeMode="horizontal|vertical"
    android:widgetCategory="home_screen"
    android:description="@string/{desc}" />
'''

for stem, (minw, minh, cells, desc) in SPECS.items():
    cw, ch = cells.split("x")
    (X / f"widget_{stem}_info.xml").write_text(
        TPL.format(minw=minw, minh=minh, cw=cw, ch=ch, stem=stem, desc=desc),
        encoding="utf-8")
    print("wrote", stem)
print(f"{len(SPECS)} info files")
