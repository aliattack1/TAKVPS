#!/usr/bin/env python3
"""Write the 12 new widget layouts (native/android-widget/res/layout/).
One script so the shared header pattern (root + host + gear) stays uniform."""
from pathlib import Path

L = Path("/home/z/my-project/native/android-widget/res/layout")

HEADER = '''<?xml version="1.0" encoding="utf-8"?>
<!-- {desc} -->
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/widget_root"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical"
    android:background="@drawable/widget_bg"
    android:padding="10dp">

    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:orientation="horizontal"
        android:gravity="center_vertical">

        <TextView
            android:id="@+id/{host_id}"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:text="@string/{host_str}"
            android:textSize="13sp"
            android:textStyle="bold"
            android:textColor="#e5e7eb"
            android:maxLines="1"
            android:ellipsize="end" />

        <ImageView
            android:id="@+id/widget_settings"
            android:layout_width="20dp"
            android:layout_height="20dp"
            android:src="@android:drawable/ic_menu_preferences"
            android:contentDescription="@string/widget_settings_desc" />
    </LinearLayout>
'''

FILES = {
    # 2x2 rings: two gauges side by side
    "widget_metrics_ring": HEADER.format(
        desc="2×2 metrics rings: CPU + RAM donuts.",
        host_id="ring_host", host_str="widget_title") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:orientation="horizontal"
        android:gravity="center">

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:gravity="center">

            <ImageView
                android:id="@+id/ring_cpu"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:contentDescription="@string/widget_cpu" />

            <TextView
                android:id="@+id/ring_cpu_label"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_cpu"
                android:textSize="10sp"
                android:textColor="#9ca3af" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:gravity="center">

            <ImageView
                android:id="@+id/ring_ram"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:contentDescription="@string/widget_ram" />

            <TextView
                android:id="@+id/ring_ram_label"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_ram"
                android:textSize="10sp"
                android:textColor="#9ca3af" />
        </LinearLayout>
    </LinearLayout>

    <TextView
        android:id="@+id/ring_sub"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="10sp"
        android:textColor="#9ca3af"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 4x3 wide metrics: bars + sparkline
    "widget_metrics_wide": HEADER.format(
        desc="4×3 metrics: four bars + CPU/RAM sparkline history.",
        host_id="mw_host", host_str="widget_title") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:orientation="horizontal">

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical">
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_cpu"
                android:textSize="10sp"
                android:textColor="#9ca3af" />
            <TextView
                android:id="@+id/mw_cpu_value"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="15sp"
                android:textStyle="bold"
                android:textColor="#22c55e" />
            <ProgressBar
                android:id="@+id/mw_cpu_bar"
                style="?android:attr/progressBarStyleHorizontal"
                android:layout_width="match_parent"
                android:layout_height="6dp"
                android:progressTint="#22c55e"
                android:progressBackgroundTint="#374151"
                android:max="100"
                android:progress="0" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:layout_marginStart="8dp">
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_ram"
                android:textSize="10sp"
                android:textColor="#9ca3af" />
            <TextView
                android:id="@+id/mw_ram_value"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="15sp"
                android:textStyle="bold"
                android:textColor="#22c55e" />
            <ProgressBar
                android:id="@+id/mw_ram_bar"
                style="?android:attr/progressBarStyleHorizontal"
                android:layout_width="match_parent"
                android:layout_height="6dp"
                android:progressTint="#22c55e"
                android:progressBackgroundTint="#374151"
                android:max="100"
                android:progress="0" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:layout_marginStart="8dp">
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_swap"
                android:textSize="10sp"
                android:textColor="#9ca3af" />
            <TextView
                android:id="@+id/mw_swap_value"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="15sp"
                android:textStyle="bold"
                android:textColor="#22c55e" />
            <ProgressBar
                android:id="@+id/mw_swap_bar"
                style="?android:attr/progressBarStyleHorizontal"
                android:layout_width="match_parent"
                android:layout_height="6dp"
                android:progressTint="#22c55e"
                android:progressBackgroundTint="#374151"
                android:max="100"
                android:progress="0" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:layout_marginStart="8dp">
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_disk"
                android:textSize="10sp"
                android:textColor="#9ca3af" />
            <TextView
                android:id="@+id/mw_disk_value"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="15sp"
                android:textStyle="bold"
                android:textColor="#22c55e" />
            <ProgressBar
                android:id="@+id/mw_disk_bar"
                style="?android:attr/progressBarStyleHorizontal"
                android:layout_width="match_parent"
                android:layout_height="6dp"
                android:progressTint="#22c55e"
                android:progressBackgroundTint="#374151"
                android:max="100"
                android:progress="0" />
        </LinearLayout>
    </LinearLayout>

    <ImageView
        android:id="@+id/mw_spark"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:scaleType="fitXY"
        android:contentDescription="@string/widget_cpu" />

    <TextView
        android:id="@+id/mw_sub"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="10sp"
        android:textColor="#9ca3af"
        android:maxLines="1"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 4x3 docker wide
    "widget_docker_wide": HEADER.format(
        desc="4×3 docker: running/total + container list.",
        host_id="dw_host", host_str="widget_label_docker") + '''
    <TextView
        android:id="@+id/dw_summary"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="13sp"
        android:textStyle="bold"
        android:textColor="#22c55e"
        android:maxLines="1" />

    <TextView
        android:id="@+id/dw_list"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:fontFamily="monospace"
        android:maxLines="8"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 4x3 fleet
    "widget_fleet": HEADER.format(
        desc="4×3 fleet: per-server health dots.",
        host_id="fleet_host", host_str="widget_label_fleet") + '''
    <TextView
        android:id="@+id/fleet_summary"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#9ca3af"
        android:maxLines="1" />

    <TextView
        android:id="@+id/fleet_rows"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="8"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 2x2 health
    "widget_health": HEADER.format(
        desc="2×2 health score.",
        host_id="health_host", host_str="widget_label_health") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:orientation="vertical"
        android:gravity="center">

        <TextView
            android:id="@+id/health_score"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="44sp"
            android:textStyle="bold"
            android:textColor="#22c55e" />

        <TextView
            android:id="@+id/health_sub"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="10sp"
            android:textColor="#9ca3af" />
    </LinearLayout>

    <TextView
        android:id="@+id/health_issue"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#9ca3af"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 2x2 updates
    "widget_updates": HEADER.format(
        desc="2×2 pending updates + security + reboot.",
        host_id="upd_host", host_str="widget_label_updates") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:orientation="vertical"
        android:gravity="center">

        <TextView
            android:id="@+id/upd_count"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="40sp"
            android:textStyle="bold"
            android:textColor="#22c55e" />
    </LinearLayout>

    <TextView
        android:id="@+id/upd_detail"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#9ca3af"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 2x2 certs
    "widget_certs": HEADER.format(
        desc="2×2 certificate expiry.",
        host_id="cert_host", host_str="widget_label_certs") + '''
    <TextView
        android:id="@+id/cert_rows"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="6"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 4x2 processes with row tap targets
    "widget_processes": HEADER.format(
        desc="4×2 top processes, tap row to kill (double-tap confirm).",
        host_id="proc_host", host_str="widget_label_processes") + '''
    <TextView
        android:id="@+id/proc_notice"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="10sp"
        android:textColor="#f59e0b"
        android:maxLines="1"
        android:ellipsize="end" />

    <TextView
        android:id="@+id/proc_row0"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
    <TextView
        android:id="@+id/proc_row1"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
    <TextView
        android:id="@+id/proc_row2"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
    <TextView
        android:id="@+id/proc_row3"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
    <TextView
        android:id="@+id/proc_row4"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 4x2 net
    "widget_net": HEADER.format(
        desc="4×2 network: ports, connections, top remotes, ping.",
        host_id="net_host", host_str="widget_label_net") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:orientation="horizontal">

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:gravity="center">
            <TextView
                android:id="@+id/net_listen"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="22sp"
                android:textStyle="bold"
                android:textColor="#e5e7eb" />
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_net_ports"
                android:textSize="9sp"
                android:textColor="#9ca3af" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical"
            android:gravity="center">
            <TextView
                android:id="@+id/net_est"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="22sp"
                android:textStyle="bold"
                android:textColor="#e5e7eb" />
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_net_conns"
                android:textSize="9sp"
                android:textColor="#9ca3af" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="2"
            android:orientation="vertical">
            <TextView
                android:id="@+id/net_top"
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:textSize="10sp"
                android:textColor="#9ca3af"
                android:maxLines="3"
                android:ellipsize="end" />
        </LinearLayout>
    </LinearLayout>

    <TextView
        android:id="@+id/net_sub"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="4dp"
        android:textSize="10sp"
        android:textColor="#9ca3af"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 4x2 services
    "widget_services": HEADER.format(
        desc="4×2 failed systemd units with restart taps.",
        host_id="svc_host", host_str="widget_label_services") + '''
    <TextView
        android:id="@+id/svc_state"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="12sp"
        android:textStyle="bold"
        android:textColor="#22c55e"
        android:maxLines="1" />

    <TextView
        android:id="@+id/svc_row0"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
    <TextView
        android:id="@+id/svc_row1"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
    <TextView
        android:id="@+id/svc_row2"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />
    <TextView
        android:id="@+id/svc_row3"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="11sp"
        android:textColor="#e5e7eb"
        android:maxLines="1"
        android:ellipsize="end" />

    <TextView
        android:id="@+id/svc_hint"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="10sp"
        android:textColor="#9ca3af"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
''',
    # 4x2 log watch
    "widget_logwatch": HEADER.format(
        desc="4×2 live log tail.",
        host_id="log_host", host_str="widget_label_logwatch") + '''
    <TextView
        android:id="@+id/log_body"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:textSize="10sp"
        android:textColor="#e5e7eb"
        android:fontFamily="monospace"
        android:maxLines="10"
        android:ellipsize="end" />

    <TextView
        android:id="@+id/log_stamp"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:textSize="9sp"
        android:textColor="#9ca3af"
        android:maxLines="1" />
</LinearLayout>
''',
    # 2x2 server clock
    "widget_clock": '''<?xml version="1.0" encoding="utf-8"?>
<!-- 2×2 server clock: server-zone time + NTP flag. -->
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/widget_root"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical"
    android:background="@drawable/widget_bg"
    android:padding="10dp">

    <TextView
        android:id="@+id/clock_host"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:text="@string/widget_label_clock"
        android:textSize="11sp"
        android:textColor="#9ca3af"
        android:maxLines="1"
        android:ellipsize="end" />

    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:orientation="vertical"
        android:gravity="center">

        <TextView
            android:id="@+id/clock_time"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="40sp"
            android:textStyle="bold"
            android:textColor="#e5e7eb" />

        <TextView
            android:id="@+id/clock_date"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="12sp"
            android:textColor="#9ca3af" />

        <TextView
            android:id="@+id/clock_zone"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="11sp"
            android:textColor="#6ef535" />
    </LinearLayout>

    <ImageView
        android:id="@+id/widget_settings"
        android:layout_width="20dp"
        android:layout_height="20dp"
        android:layout_gravity="end"
        android:src="@android:drawable/ic_menu_preferences"
        android:contentDescription="@string/widget_settings_desc" />
</LinearLayout>
''',
}

for name, content in FILES.items():
    (L / f"{name}.xml").write_text(content, encoding="utf-8")
    print("wrote", name)
print(f"{len(FILES)} layouts")
