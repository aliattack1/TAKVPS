"""Tools hub: one tap to any manager page."""
from __future__ import annotations

import flet as ft

from services.i18n import translate
from services.service_installer import InstanceStore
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
    # ---- Service Installer framework tools ----
    ("game_servers", "Game Servers", I.SPORTS_ESPORTS, "Install & manage game servers"),
    ("selfhosted", "Self-Hosted Apps", I.APPS, "One-tap install 50+ apps"),
    ("mail", "Mail Server", I.MAIL, "Mailcow / Mailu / Stalwart / Maddy"),
    ("static_sites", "Static Sites", I.WEB, "Deploy git repos to Caddy/nginx"),
    ("hardening", "Hardening", I.SHIELD, "One-tap SSH, firewall, updates, rootkit checks"),
    ("certificates", "Certificates", I.VERIFIED_USER, "List, renew, issue Let's Encrypt certs"),
    ("dns", "DNS records", I.DNS, "Cloudflare / Porkbun / DigitalOcean"),
    ("stacks", "App Stacks", I.VIEW_MODULE, "Multi-app compose: app + DB + cache"),
    ("profiles", "Profiles", I.DASHBOARD_CUSTOMIZE, "Capture + replay a server's setup"),
    ("onboarding", "Onboarding", I.ROCKET_LAUNCH, "Secure a fresh server step by step"),
    ("statuspage", "Status page", I.PUBLIC, "Generate + deploy an HTML status page"),
    ("widget", "Home-screen widget", I.WIDGETS, "VPS health score on your Android home screen"),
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

# Maps an instance's tool id → (label, icon, navigate key) for dynamic tiles.
_INSTANCE_TILES = {
    "game_servers": ("Game", I.SPORTS_ESPORTS, "game_servers"),
    "selfhosted": ("App", I.APPS, "selfhosted"),
    "mail": ("Mail", I.MAIL, "mail"),
    "static_sites": ("Site", I.WEB, "static_sites"),
    "hardening": ("Hardening", I.SHIELD, "hardening"),
    "stacks": ("Stack", I.VIEW_MODULE, "stacks"),
}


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


def _instance_tiles(ctx: AppContext) -> list[ft.Container]:
    """Dynamic tiles for installed service instances on the current server.

    When you install a game server / app / mail stack / static site, a
    tile appears here named after that instance. Tapping it opens the
    parent tool's page so you can manage that instance.
    """
    cid = ctx.active.id if ctx.active else ""
    if not cid:
        return []
    store = InstanceStore()
    tiles: list[ft.Container] = []
    for inst in store.for_connection(cid):
        meta = _INSTANCE_TILES.get(inst.tool)
        if not meta:
            continue
        prefix, icon, nav_key = meta
        # Subtle badge on the icon so dynamic tiles are distinguishable
        # from the static catalog tiles above.
        def _open(_=None, k=nav_key):
            ctx.navigate(k)
        tiles.append(ft.Container(
            border_radius=theme.RADIUS,
            padding=theme.SPACE,
            ink=True,
            bgcolor=ft.Colors.SECONDARY_CONTAINER,
            on_click=_open,
            content=ft.Column([
                ft.Row([
                    ft.Icon(icon, size=22, color=ft.Colors.PRIMARY),
                    ft.Container(padding=ft.Padding.symmetric(horizontal=5, vertical=1),
                                 border_radius=theme.RADIUS_PILL,
                                 bgcolor=ft.Colors.PRIMARY_CONTAINER,
                                 content=ft.Text(prefix, size=9, weight=ft.FontWeight.W_700,
                                                 color=ft.Colors.ON_PRIMARY_CONTAINER)),
                ], spacing=4),
                ft.Text(inst.name, weight=ft.FontWeight.W_600, max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS, size=13),
                ft.Text("Tap to manage", size=10, opacity=0.7, max_lines=1),
            ], spacing=2),
        ))
    return tiles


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

    # Dynamic tiles for installed service instances.
    inst_tiles = _instance_tiles(ctx)
    if inst_tiles:
        tiles.extend(inst_tiles)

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
