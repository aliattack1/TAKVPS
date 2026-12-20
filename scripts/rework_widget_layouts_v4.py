#!/usr/bin/env python3
"""v4 widget layout rework — ONE design system for all 19 widgets.

Principles (from Android widget quality tiers + Apple HIG research):
- Edge-to-edge background; 12dp content padding, 8dp rhythm.
- Typography, exactly 4 roles per widget:
    header  12sp secondary   (hostname)
    hero    36-48sp bold     (big number / clock)
    value   16-20sp bold     (metric %, counts)
    body    12sp / caption 11sp secondary
- Status = 8dp tinted dot (never emoji), value text stays neutral.
- Left-aligned hierarchy; hero ≥ 2x next size.
- 48dp row heights for tap targets; 4dp bars with rounded ends.
- Gear 24dp top-right inside the header row; footer meta bottom.
All RemoteViews-safe: LinearLayout/FrameLayout/GridLayout only.
"""
from pathlib import Path

L = Path("/home/z/my-project/native/android-widget/res/layout")

# ---- shared snippets -------------------------------------------------------

HEADER = '''<?xml version="1.0" encoding="utf-8"?>
<!-- {desc} -->
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/widget_root"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical"
    android:background="@drawable/widget_bg"
    android:padding="@dimen/widget_padding">

    <!-- header: hostname 12sp secondary + 24dp gear -->
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:orientation="horizontal"
        android:gravity="center_vertical">

        <TextView
            android:id="@+id/{hid}"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:text="@string/{hstr}"
            android:textSize="12sp"
            android:textColor="#9CA3AF"
            android:letterSpacing="0.02"
            android:maxLines="1"
            android:ellipsize="end" />

        <ImageView
            android:id="@+id/widget_settings"
            android:layout_width="@dimen/widget_gear"
            android:layout_height="@dimen/widget_gear"
            android:layout_marginStart="@dimen/widget_gap"
            android:alpha="0.55"
            android:src="@android:drawable/ic_menu_preferences"
            android:contentDescription="@string/widget_settings_desc" />
    </LinearLayout>
'''

FOOTER = '''
    <!-- footer: meta line, 11sp secondary -->
    <TextView
        android:id="@+id/{fid}"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap_tight"
        android:textSize="11sp"
        android:textColor="#9CA3AF"
        android:maxLines="1"
        android:ellipsize="end" />
</LinearLayout>
'''

# one metric cell: label / value / 4dp bar
METRIC_CELL = '''        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_columnWeight="1"
            android:orientation="vertical">
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/{lbl}"
                android:textSize="11sp"
                android:textColor="#9CA3AF" />
            <TextView
                android:id="@+id/{vid}"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="20sp"
                android:textStyle="bold"
                android:textColor="#E5E7EB" />
            <ProgressBar
                android:id="@+id/{bid}"
                style="?android:attr/progressBarStyleHorizontal"
                android:layout_width="match_parent"
                android:layout_height="4dp"
                android:layout_marginTop="2dp"
                android:progressTint="#22C55E"
                android:progressBackgroundTint="#374151"
                android:max="100"
                android:progress="0" />
        </LinearLayout>'''

FILES = {}

# ---------------------------------------------------------------- 1. metrics 4x2
FILES["widget_metrics"] = HEADER.format(
        desc="4×2 metrics — 2×2 grid of value+bar cells.",
        hid="metric_host", hstr="widget_title") + '''
    <GridLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap"
        android:columnCount="2"
        android:rowCount="2"
        android:useDefaultMargins="false"
        android:alignmentMode="alignBounds">
''' + METRIC_CELL.format(lbl="widget_cpu", vid="metric_cpu_value", bid="metric_cpu_bar") + '\n' + \
    METRIC_CELL.format(lbl="widget_ram", vid="metric_ram_value", bid="metric_ram_bar") + '\n' + \
    METRIC_CELL.format(lbl="widget_swap", vid="metric_swap_value", bid="metric_swap_bar") + '\n' + \
    METRIC_CELL.format(lbl="widget_disk", vid="metric_disk_value", bid="metric_disk_bar") + '''
    </GridLayout>
''' + FOOTER.format(fid="metric_sub")

# ---------------------------------------------------------------- 2. metrics bar 4x1
FILES["widget_metrics_bar"] = '''<?xml version="1.0" encoding="utf-8"?>
<!-- 4×1 metrics bar — hostname left, four values right, 12sp+14sp bold. -->
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/widget_root"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:background="@drawable/widget_bg"
    android:padding="@dimen/widget_padding">

    <LinearLayout
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:orientation="vertical">

        <TextView
            android:id="@+id/bar_host"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:text="@string/widget_title"
            android:textSize="12sp"
            android:textColor="#9CA3AF"
            android:maxLines="1"
            android:ellipsize="end" />

        <ImageView
            android:id="@+id/widget_settings"
            android:layout_width="16dp"
            android:layout_height="16dp"
            android:layout_marginTop="2dp"
            android:alpha="0.55"
            android:src="@android:drawable/ic_menu_preferences"
            android:contentDescription="@string/widget_settings_desc" />
    </LinearLayout>

    <TextView
        android:id="@+id/bar_values"
        android:layout_width="0dp"
        android:layout_height="wrap_content"
        android:layout_weight="1"
        android:layout_marginStart="@dimen/widget_gap"
        android:gravity="end"
        android:textSize="14sp"
        android:textStyle="bold"
        android:textColor="#E5E7EB"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
'''

# ---------------------------------------------------------------- 3. metrics ring 2x2
FILES["widget_metrics_ring"] = HEADER.format(
        desc="2×2 metrics rings — CPU + RAM donuts with value+label beside.",
        hid="ring_host", hstr="widget_title") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap"
        android:orientation="horizontal"
        android:gravity="center">

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="horizontal"
            android:gravity="center_vertical">

            <ImageView
                android:id="@+id/ring_cpu"
                android:layout_width="44dp"
                android:layout_height="44dp"
                android:contentDescription="@string/widget_cpu" />

            <LinearLayout
                android:layout_width="0dp"
                android:layout_height="wrap_content"
                android:layout_weight="1"
                android:layout_marginStart="@dimen/widget_gap_tight"
                android:orientation="vertical">

                <TextView
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:text="@string/widget_cpu"
                    android:textSize="11sp"
                    android:textColor="#9CA3AF" />
                <TextView
                    android:id="@+id/ring_cpu_value"
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:textSize="20sp"
                    android:textStyle="bold"
                    android:textColor="#E5E7EB" />
            </LinearLayout>
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:layout_marginStart="@dimen/widget_gap"
            android:orientation="horizontal"
            android:gravity="center_vertical">

            <ImageView
                android:id="@+id/ring_ram"
                android:layout_width="44dp"
                android:layout_height="44dp"
                android:contentDescription="@string/widget_ram" />

            <LinearLayout
                android:layout_width="0dp"
                android:layout_height="wrap_content"
                android:layout_weight="1"
                android:layout_marginStart="@dimen/widget_gap_tight"
                android:orientation="vertical">

                <TextView
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:text="@string/widget_ram"
                    android:textSize="11sp"
                    android:textColor="#9CA3AF" />
                <TextView
                    android:id="@+id/ring_ram_value"
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:textSize="20sp"
                    android:textStyle="bold"
                    android:textColor="#E5E7EB" />
            </LinearLayout>
        </LinearLayout>
    </LinearLayout>
''' + FOOTER.format(fid="ring_sub")

# ---------------------------------------------------------------- 4. metrics wide 4x3
FILES["widget_metrics_wide"] = HEADER.format(
        desc="4×3 metrics + chart — one metric row, sparkline, footer.",
        hid="mw_host", hstr="widget_title") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:orientation="horizontal">
''' + METRIC_CELL.replace("        <LinearLayout", "        <LinearLayout", 1).format(lbl="widget_cpu", vid="mw_cpu_value", bid="mw_cpu_bar") + \
    METRIC_CELL.format(lbl="widget_ram", vid="mw_ram_value", bid="mw_ram_bar") + '''    </LinearLayout>

    <ImageView
        android:id="@+id/mw_spark"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap"
        android:scaleType="fitXY"
        android:contentDescription="@string/widget_cpu" />

    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:orientation="horizontal">
''' + METRIC_CELL.format(lbl="widget_swap", vid="mw_swap_value", bid="mw_swap_bar") + \
    METRIC_CELL.format(lbl="widget_disk", vid="mw_disk_value", bid="mw_disk_bar") + '''    </LinearLayout>
''' + FOOTER.format(fid="mw_sub")

# ---------------------------------------------------------------- 5. docker 4x2
FILES["widget_docker"] = HEADER.format(
        desc="4×2 docker — running/total hero + container rows.",
        hid="docker_host", hstr="widget_label_docker") + '''
    <TextView
        android:id="@+id/docker_summary"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="28sp"
        android:textStyle="bold"
        android:textColor="#E5E7EB"
        android:maxLines="1" />

    <TextView
        android:id="@+id/docker_list"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap_tight"
        android:textSize="12sp"
        android:fontFamily="monospace"
        android:textColor="#9CA3AF"
        android:maxLines="4"
        android:ellipsize="end" />
''' + FOOTER.format(fid="docker_stamp")

# ---------------------------------------------------------------- 6. docker wide 4x3
FILES["widget_docker_wide"] = HEADER.format(
        desc="4×3 docker list — hero counts + per-container rows.",
        hid="dw_host", hstr="widget_label_docker") + '''
    <TextView
        android:id="@+id/dw_summary"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="28sp"
        android:textStyle="bold"
        android:textColor="#E5E7EB"
        android:maxLines="1" />

    <TextView
        android:id="@+id/dw_list"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap_tight"
        android:textSize="12sp"
        android:fontFamily="monospace"
        android:textColor="#9CA3AF"
        android:maxLines="8"
        android:ellipsize="end" />
''' + FOOTER.format(fid="dw_stamp")

# ---------------------------------------------------------------- 7. commands 4x2
FILES["widget_commands"] = HEADER.format(
        desc="4×2 commands — 48dp one-tap buttons, result footer.",
        hid="cmd_host", hstr="widget_title") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:orientation="horizontal">

        <Button
            android:id="@+id/cmd_btn1"
            android:layout_width="0dp"
            android:layout_height="48dp"
            android:layout_weight="1"
            android:textSize="12sp"
            android:textStyle="bold"
            android:textColor="#16202E"
            android:backgroundTint="#6EF535"
            android:maxLines="2" />

        <Button
            android:id="@+id/cmd_btn2"
            android:layout_width="0dp"
            android:layout_height="48dp"
            android:layout_weight="1"
            android:layout_marginStart="@dimen/widget_gap"
            android:textSize="12sp"
            android:textStyle="bold"
            android:textColor="#16202E"
            android:backgroundTint="#6EF535"
            android:maxLines="2" />
    </LinearLayout>

    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:orientation="horizontal">

        <Button
            android:id="@+id/cmd_btn3"
            android:layout_width="0dp"
            android:layout_height="48dp"
            android:layout_weight="1"
            android:textSize="12sp"
            android:textStyle="bold"
            android:textColor="#16202E"
            android:backgroundTint="#6EF535"
            android:maxLines="2" />

        <Button
            android:id="@+id/cmd_btn4"
            android:layout_width="0dp"
            android:layout_height="48dp"
            android:layout_weight="1"
            android:layout_marginStart="@dimen/widget_gap"
            android:textSize="12sp"
            android:textStyle="bold"
            android:textColor="#16202E"
            android:backgroundTint="#6EF535"
            android:maxLines="2" />
    </LinearLayout>

    <TextView
        android:id="@+id/cmd_result"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="11sp"
        android:textColor="#9CA3AF"
        android:fontFamily="monospace"
        android:maxLines="3"
        android:ellipsize="end" />
</LinearLayout>
'''

# ---------------------------------------------------------------- 8. games 4x2
FILES["widget_games"] = HEADER.format(
        desc="4×2 games — online/total hero + per-game rows.",
        hid="games_host", hstr="widget_label_games") + '''
    <TextView
        android:id="@+id/games_summary"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="28sp"
        android:textStyle="bold"
        android:textColor="#E5E7EB"
        android:maxLines="1" />

    <TextView
        android:id="@+id/games_list"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap_tight"
        android:textSize="12sp"
        android:fontFamily="monospace"
        android:textColor="#9CA3AF"
        android:maxLines="4"
        android:ellipsize="end" />
''' + FOOTER.format(fid="games_stamp")

# ---------------------------------------------------------------- 9. firewall 4x2
FILES["widget_firewall"] = HEADER.format(
        desc="4×2 firewall — big status hero + backend lines.",
        hid="fw_host", hstr="widget_label_firewall") + '''
    <TextView
        android:id="@+id/fw_state"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="32sp"
        android:textStyle="bold"
        android:textColor="#22C55E"
        android:maxLines="1" />

    <TextView
        android:id="@+id/fw_detail"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap_tight"
        android:textSize="12sp"
        android:textColor="#9CA3AF"
        android:maxLines="3"
        android:ellipsize="end" />
''' + FOOTER.format(fid="fw_stamp")

# ---------------------------------------------------------------- 10. status 2x1
FILES["widget_status"] = '''<?xml version="1.0" encoding="utf-8"?>
<!-- 2×1 status pill — dot + name / Online 20sp + detail 11sp. -->
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/widget_root"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:background="@drawable/widget_bg"
    android:padding="@dimen/widget_padding">

    <FrameLayout
        android:layout_width="wrap_content"
        android:layout_height="wrap_content">

        <ImageView
            android:id="@+id/status_dot"
            android:layout_width="@dimen/widget_dot"
            android:layout_height="@dimen/widget_dot"
            android:layout_gravity="center_vertical"
            android:src="@drawable/widget_dot"
            android:contentDescription="@string/widget_up" />
    </FrameLayout>

    <LinearLayout
        android:layout_width="0dp"
        android:layout_height="wrap_content"
        android:layout_weight="1"
        android:layout_marginStart="@dimen/widget_gap"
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
                android:text="@string/widget_title"
                android:textSize="11sp"
                android:textColor="#9CA3AF"
                android:maxLines="1"
                android:ellipsize="end" />

            <ImageView
                android:id="@+id/widget_settings"
                android:layout_width="16dp"
                android:layout_height="16dp"
                android:layout_marginStart="@dimen/widget_gap_tight"
                android:alpha="0.55"
                android:src="@android:drawable/ic_menu_preferences"
                android:contentDescription="@string/widget_settings_desc" />
        </LinearLayout>

        <TextView
            android:id="@+id/status_state"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="20sp"
            android:textStyle="bold"
            android:textColor="#22C55E"
            android:maxLines="1" />

        <TextView
            android:id="@+id/status_detail"
            android:layout_width="match_parent"
            android:layout_height="wrap_content"
            android:textSize="11sp"
            android:textColor="#9CA3AF"
            android:maxLines="1"
            android:ellipsize="end" />
    </LinearLayout>
</LinearLayout>
'''

# ---------------------------------------------------------------- 11. fleet 4x3
FILES["widget_fleet"] = HEADER.format(
        desc="4×3 fleet — counts row + per-server rows.",
        hid="fleet_host", hstr="widget_label_fleet") + '''
    <TextView
        android:id="@+id/fleet_summary"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="12sp"
        android:textStyle="bold"
        android:textColor="#9CA3AF"
        android:maxLines="1" />

    <TextView
        android:id="@+id/fleet_rows"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap_tight"
        android:textSize="12sp"
        android:fontFamily="monospace"
        android:textColor="#E5E7EB"
        android:maxLines="8"
        android:ellipsize="end" />
''' + FOOTER.format(fid="fleet_stamp")

# ---------------------------------------------------------------- 12. health 2x2
FILES["widget_health"] = HEADER.format(
        desc="2×2 health — hero score + issue caption.",
        hid="health_host", hstr="widget_label_health") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:orientation="vertical"
        android:gravity="bottom">

        <TextView
            android:id="@+id/health_score"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="48sp"
            android:textStyle="bold"
            android:lineSpacingExtra="-4sp"
            android:textColor="#22C55E" />

        <TextView
            android:id="@+id/health_sub"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="11sp"
            android:textColor="#9CA3AF" />
    </LinearLayout>

    <TextView
        android:id="@+id/health_issue"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="12sp"
        android:textColor="#E5E7EB"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
'''

# ---------------------------------------------------------------- 13. updates 2x2
FILES["widget_updates"] = HEADER.format(
        desc="2×2 updates — hero count + security/reboot caption.",
        hid="upd_host", hstr="widget_label_updates") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:orientation="vertical"
        android:gravity="bottom">

        <TextView
            android:id="@+id/upd_count"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="48sp"
            android:textStyle="bold"
            android:lineSpacingExtra="-4sp"
            android:textColor="#22C55E" />

        <TextView
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:text="@string/widget_label_updates"
            android:textSize="11sp"
            android:textColor="#9CA3AF" />
    </LinearLayout>

    <TextView
        android:id="@+id/upd_detail"
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="12sp"
        android:textColor="#E5E7EB"
        android:maxLines="2"
        android:ellipsize="end" />
</LinearLayout>
'''

# ---------------------------------------------------------------- 14. certs 2x2
FILES["widget_certs"] = HEADER.format(
        desc="2×2 certs — per-cert rows: name + days-right.",
        hid="cert_host", hstr="widget_label_certs") + '''
    <TextView
        android:id="@+id/cert_rows"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="12sp"
        android:textColor="#E5E7EB"
        android:maxLines="5"
        android:ellipsize="end" />
''' + FOOTER.format(fid="cert_stamp")

# ---------------------------------------------------------------- 15. processes 4x2
ROWS = '''    <TextView
        android:id="@+id/{rid}"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="{mt}"
        android:gravity="center_vertical"
        android:textSize="12sp"
        android:textColor="#E5E7EB"
        android:maxLines="1"
        android:ellipsize="end" />'''

FILES["widget_processes"] = HEADER.format(
        desc="4×2 processes — 48dp tap rows + notice line.",
        hid="proc_host", hstr="widget_label_processes") + "\n" + \
    "\n".join(ROWS.format(rid=f"proc_row{i}", mt="@dimen/widget_gap" if i == 0 else "2dp")
              for i in range(5)) + '''
''' + FOOTER.format(fid="proc_notice")

# ---------------------------------------------------------------- 16. net 4x2
FILES["widget_net"] = HEADER.format(
        desc="4×2 network — two hero counts + top IPs + ping footer.",
        hid="net_host", hstr="widget_label_net") + '''
    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:orientation="horizontal">

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:orientation="vertical">
            <TextView
                android:id="@+id/net_listen"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="28sp"
                android:textStyle="bold"
                android:textColor="#E5E7EB" />
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_net_ports"
                android:textSize="11sp"
                android:textColor="#9CA3AF" />
        </LinearLayout>

        <LinearLayout
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:layout_marginStart="@dimen/widget_gap"
            android:orientation="vertical">
            <TextView
                android:id="@+id/net_est"
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:textSize="28sp"
                android:textStyle="bold"
                android:textColor="#E5E7EB" />
            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="@string/widget_net_conns"
                android:textSize="11sp"
                android:textColor="#9CA3AF" />
        </LinearLayout>

        <TextView
            android:id="@+id/net_top"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="2"
            android:layout_marginStart="@dimen/widget_gap"
            android:gravity="end"
            android:textSize="11sp"
            android:textColor="#9CA3AF"
            android:maxLines="3"
            android:ellipsize="end" />
    </LinearLayout>
''' + FOOTER.format(fid="net_sub")

# ---------------------------------------------------------------- 17. services 4x2
FILES["widget_services"] = HEADER.format(
        desc="4×2 services — system state + failed-unit tap rows.",
        hid="svc_host", hstr="widget_label_services") + '''
    <TextView
        android:id="@+id/svc_state"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="20sp"
        android:textStyle="bold"
        android:textColor="#22C55E"
        android:maxLines="1" />
''' + "\n".join(ROWS.format(rid=f"svc_row{i}", mt="@dimen/widget_gap" if i == 0 else "2dp")
               for i in range(4)) + '''
''' + FOOTER.format(fid="svc_hint")

# ---------------------------------------------------------------- 18. logwatch 4x2
FILES["widget_logwatch"] = HEADER.format(
        desc="4×2 log watch — monospace tail + ago footer.",
        hid="log_host", hstr="widget_label_logwatch") + '''
    <TextView
        android:id="@+id/log_body"
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:layout_marginTop="@dimen/widget_gap"
        android:textSize="11sp"
        android:fontFamily="monospace"
        android:lineSpacingExtra="2dp"
        android:textColor="#D1D5DB"
        android:maxLines="9"
        android:ellipsize="end" />
''' + FOOTER.format(fid="log_stamp")

# ---------------------------------------------------------------- 19. clock 2x2
FILES["widget_clock"] = '''<?xml version="1.0" encoding="utf-8"?>
<!-- 2×2 server clock — hero time, date + zone/NTP captions. -->
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/widget_root"
    android:layout_width="match_parent"
    android:layout_height="match_parent"
    android:orientation="vertical"
    android:background="@drawable/widget_bg"
    android:padding="@dimen/widget_padding">

    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="wrap_content"
        android:orientation="horizontal"
        android:gravity="center_vertical">

        <TextView
            android:id="@+id/clock_host"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:text="@string/widget_label_clock"
            android:textSize="12sp"
            android:textColor="#9CA3AF"
            android:maxLines="1"
            android:ellipsize="end" />

        <ImageView
            android:id="@+id/widget_settings"
            android:layout_width="@dimen/widget_gear"
            android:layout_height="@dimen/widget_gear"
            android:layout_marginStart="@dimen/widget_gap"
            android:alpha="0.55"
            android:src="@android:drawable/ic_menu_preferences"
            android:contentDescription="@string/widget_settings_desc" />
    </LinearLayout>

    <LinearLayout
        android:layout_width="match_parent"
        android:layout_height="0dp"
        android:layout_weight="1"
        android:orientation="vertical"
        android:gravity="bottom">

        <TextView
            android:id="@+id/clock_time"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="44sp"
            android:textStyle="bold"
            android:lineSpacingExtra="-4sp"
            android:textColor="#E5E7EB" />

        <TextView
            android:id="@+id/clock_date"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:textSize="12sp"
            android:textColor="#9CA3AF" />

        <TextView
            android:id="@+id/clock_zone"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:layout_marginTop="@dimen/widget_gap_tight"
            android:textSize="11sp"
            android:textStyle="bold"
            android:textColor="#6EF535"
            android:maxLines="1" />
    </LinearLayout>
</LinearLayout>
'''

for name, content in FILES.items():
    (L / f"{name}.xml").write_text(content, encoding="utf-8")
print(f"wrote {len(FILES)} reworked layouts")
