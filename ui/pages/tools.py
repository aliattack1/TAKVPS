"""Tools hub: one tap to any manager page."""
from __future__ import annotations

import flet as ft

from services.i18n import translate
from .. import theme
from ..context import AppContext

I = ft.Icons
TOOLS = [
    ("snippets", "Commands", I.BOLT, "Saved commands, deploys, packs"),
    ("services", "Services", I.SETTINGS_SUGGEST, "systemd services"),
    ("cron", "Cron", I.SCHEDULE, "Scheduled jobs & timers"),
    ("packages", "Packages", I.SYSTEM_UPDATE, "Install, remove, update"),
    ("docker", "Docker", I.VIEW_IN_AR, "Containers, images, compose"),
    ("nginx", "Nginx", I.LANGUAGE, "Sites, config test, HTTPS"),
    ("proxy", "Reverse Proxy", I.LAN, "Caddy / Traefik manager"),
    ("wireguard", "WireGuard", I.VPN_LOCK, "VPN interface & peers"),
    ("k8s", "Kubernetes", I.CLOUD, "Pods, deployments, services"),
    ("health", "Health score", I.HEALTH_AND_SAFETY, "0-100 with fixes"),
    ("diskusage", "Disk usage", I.PIE_CHART, "What uses space + cleanup"),
    ("databases", "Databases", I.STORAGE, "MySQL, Postgres, SQLite, Redis"),
    ("tunnels", "SSH tunnels", I.SWAP_HORIZ, "Forward server ports to your phone"),
    ("envedit", ".env editor", I.KEY, "Edit secrets safely"),
    ("fleet", "All servers", I.DASHBOARD_CUSTOMIZE, "Health of every saved server"),
    ("backups", "Backups", I.BACKUP, "Archive, download, schedule"),
    ("alerts", "Alerts", I.NOTIFICATIONS, "CPU, RAM, disk, services"),
    ("logs", "Logs", I.ARTICLE, "Journal & log files, live"),
    ("firewall", "Firewall", I.SHIELD, "ufw / firewalld, SSH-safe"),
    ("processes", "Processes", I.MEMORY, "Signals & priority"),
    ("network", "Network", I.LAN, "Ports, connections, ping"),
    ("users", "Users & keys", I.GROUP, "SSH keys, logins"),
    ("quick", "Quick actions", I.FLASH_ON, "Update, clean, reboot"),
    ("activity", "Activity", I.HISTORY, "What this app ran"),
    ("monitor", "Monitor", I.MONITOR_HEART, "Live server stats"),
    ("terminal", "Terminal", I.TERMINAL, "Interactive shell"),
    ("files", "Files", I.FOLDER, "Browse & transfer"),
    ("editor", "Editor", I.EDIT_NOTE, "Edit remote files"),
]


def _tile(ctx: AppContext, label: str, icon: str, desc: str, on_click) -> ft.Container:
    """One tools tile. Width is unconstrained — GridView sizes it via max_extent."""
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    return ft.Container(
        border_radius=theme.RADIUS,
        padding=theme.SPACE,
        ink=True,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
        on_click=on_click,
        # No fixed width — GridView's max_extent controls the column width
        # so the grid is responsive (2 cols on a 360px phone, 4+ on a tablet).
        content=ft.Column([
            ft.Icon(icon, size=28, color=ft.Colors.PRIMARY),
            ft.Text(_t(label), weight=ft.FontWeight.W_600, max_lines=2,
                    overflow=ft.TextOverflow.ELLIPSIS),
            ft.Text(_t(desc), size=11, opacity=0.7, max_lines=2,
                    overflow=ft.TextOverflow.ELLIPSIS),
        ], spacing=4),
    )


def tools_page(ctx: AppContext) -> ft.Control:
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    tiles = [_tile(ctx, label, icon, desc,
                   on_click=lambda _, k=key: ctx.navigate(k))
             for key, label, icon, desc in TOOLS]

    # config diff tool (opens a dialog, not a page)
    def open_diff(_):
        from .config_diff import open_diff_dialog
        ctx.page.run_task(open_diff_dialog, ctx)
    diff_tile = _tile(ctx, "Compare files", ft.Icons.COMPARE_ARROWS,
                      "Diff a file between two servers", on_click=open_diff)
    tiles.append(diff_tile)

    # Responsive grid: max_extent=170 → ~2 columns on a 360px phone,
    # ~4 on a 768px tablet, ~6+ on desktop. child_aspect_ratio=1.25 gives
    # tiles tall enough for icon + 2-line title + 2-line description
    # without internal wrapping (the previous fixed width=160 forced
    # awkward 2-per-row gaps on narrow screens and sparse rows on wide ones).
    grid = ft.GridView(
        controls=tiles,
        max_extent=170,
        child_aspect_ratio=1.25,
        spacing=theme.SPACE,
        run_spacing=theme.SPACE,
        expand=True,
    )
    # NOTE: Flet 1.x removed `padding` from Column/Row (only ListView,
    # GridView, Container still accept it). So we wrap the Column in a
    # Container for the page padding.
    return ft.Container(
        padding=theme.SPACE,
        expand=True,
        content=ft.Column(spacing=theme.SPACE, controls=[
            ft.Text(_t("Tools"), size=22, weight=ft.FontWeight.W_600),
            grid,
        ], expand=True),
    )
