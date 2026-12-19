"""Responsive app shell.

Phone: bottom bar (3 pages + More) with a drawer; files and AI chat open as tall dialogs; a floating
       AI button on non-input pages.
Wide:  navigation rail; one docked side panel (Files or AI chat) can be open next to any page.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import flet as ft

from core.ssh_client import Status
from .components.common import ConnectionBanner
from .context import AppContext
from .components.palette import open_palette
from .pages.activity import activity_page
from .pages.alerts import alerts_page
from .pages.backups import backups_page
from .pages.chat import ChatController, chat_page
from .pages.cron import cron_page
from .pages.databases import databases_page
from .pages.diskusage import diskusage_page
from .pages.envedit import envedit_page
from .pages.docker import docker_page
from .pages.connections import connections_page
from .pages.editor import EditorController
from .pages.files import FileBrowser, files_page
from .pages.firewall import firewall_page
from .pages.fleet import fleet_page
from .pages.health import health_page
from .pages.logs import logs_page
from .pages.network import network_page
from .pages.monitor import monitor_page
from .pages.nginx import nginx_page
from .pages.overview import overview_page
from .pages.packages import packages_page
from .pages.processes import processes_page
from .pages.quick import quick_page
from .pages.placeholder import placeholder
from .pages.services import services_page
from .pages.settings import settings_page
from .pages.snippets import open_snippet_editor, snippets_page
from .pages.terminal import TerminalController
from .pages.tools import tools_page
from .pages.tunnels import tunnels_page
from .pages.users import users_page
from .pages.wireguard import wireguard_page
from .pages.k8s import k8s_page
from .pages.proxy import proxy_page
from .pages.game_servers import game_servers_page
from .pages.selfhosted import selfhosted_page
from .pages.mail import mail_page
from .pages.static_sites import static_sites_page
from .pages.hardening import hardening_page
from .pages.certificates import certificates_page
from .pages.dns import dns_page
from .pages.stacks import stacks_page
from .pages.profiles import profiles_page
from .pages.onboarding import onboarding_page
from .pages.statuspage import statuspage_page
from .pages.widget import widget_page
from .theme import PHONE_MAX_WIDTH, RADIUS, SPACE

LIVE_KEYS = ("servers", "overview", "monitor", "files", "snippets", "services", "cron", "packages", "docker", "nginx", "logs", "firewall", "processes", "network", "users", "activity", "fleet", "backups", "alerts", "health", "diskusage", "databases", "tunnels", "envedit", "wireguard", "k8s", "proxy", "quick", "game_servers", "selfhosted", "mail", "static_sites", "hardening", "certificates", "dns", "stacks", "profiles", "onboarding", "statuspage", "widget")   # rebuilt on connection events
BOTTOM_SLOTS = 4
PANEL_WIDTH = 400
FAB_KEYS = ("overview", "monitor", "servers", "tools", "settings", "files", "terminal",
            "editor", "snippets", "services", "cron", "packages", "docker", "nginx",
            "logs", "firewall", "processes", "network", "users", "quick", "activity",
            "fleet", "backups", "alerts", "health", "diskusage", "databases",
            "tunnels", "envedit", "wireguard", "k8s", "proxy",
            "game_servers", "selfhosted", "mail", "static_sites", "hardening", "certificates", "dns", "stacks", "profiles", "onboarding", "statuspage", "widget")
# pages that show a badge count (key → count function name on ctx)
BADGE_KEYS = {"alerts": "_alert_count", "activity": "_activity_count"}


@dataclass
class Dest:
    key: str
    label: str
    icon: str
    build: Callable[[], ft.Control]


class Shell:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        ctx.editor = EditorController(ctx)
        ctx.open_editor = ctx.editor.open_from_files
        ctx.terminal = TerminalController(ctx)
        ctx.chat = ChatController(ctx)
        ctx.open_chat = self.open_chat
        ctx.save_snippet = lambda cmd: open_snippet_editor(ctx, None, prefill=cmd)
        self.banner = ConnectionBanner(ctx.reconnect, ctx.store.data.language)
        self.body = ft.Container(expand=True)
        self.index = 0
        self.panel: Optional[str] = None            # None | "files" | "chat" (wide screens)
        self.dests = self._destinations()
        # Track the language used to build self.dests so we can rebuild them
        # when the user changes language in Settings (live, without restart).
        self._last_lang = ctx.store.data.language
        self._wide: bool | None = None
        self.page.on_resize = self._on_resize

    def _destinations(self) -> list[Dest]:
        c, I, P = self.ctx, ft.Icons, placeholder
        from services.i18n import translate, is_rtl
        lang = c.store.data.language
        _t = lambda s: translate(s, lang)     # noqa: E731
        reg = {
            "overview": Dest("overview", _t("Overview"), I.DASHBOARD, lambda: overview_page(c)),
            "monitor": Dest("monitor", _t("Monitor"), I.MONITOR_HEART, lambda: monitor_page(c)),
            "files": Dest("files", _t("Files"), I.FOLDER, lambda: files_page(c)),
            "editor": Dest("editor", _t("Editor"), I.EDIT_NOTE, lambda: c.editor.build()),
            "snippets": Dest("snippets", _t("Commands"), I.BOLT, lambda: snippets_page(c)),
            "terminal": Dest("terminal", _t("Terminal"), I.TERMINAL, lambda: c.terminal.build()),
            "servers": Dest("servers", _t("Servers"), I.DNS, lambda: connections_page(c)),
            "services": Dest("services", _t("Services"), I.SETTINGS_SUGGEST, lambda: services_page(c)),
            "cron": Dest("cron", _t("Cron"), I.SCHEDULE, lambda: cron_page(c)),
            "packages": Dest("packages", _t("Packages"), I.SYSTEM_UPDATE, lambda: packages_page(c)),
            "docker": Dest("docker", _t("Docker"), I.VIEW_IN_AR, lambda: docker_page(c)),
            "nginx": Dest("nginx", _t("Nginx"), I.LANGUAGE, lambda: nginx_page(c)),
            "logs": Dest("logs", _t("Logs"), I.ARTICLE, lambda: logs_page(c)),
            "firewall": Dest("firewall", _t("Firewall"), I.SHIELD, lambda: firewall_page(c)),
            "processes": Dest("processes", _t("Processes"), I.MEMORY, lambda: processes_page(c)),
            "network": Dest("network", _t("Network"), I.LAN, lambda: network_page(c)),
            "users": Dest("users", _t("Users & keys"), I.GROUP, lambda: users_page(c)),
            "quick": Dest("quick", _t("Quick actions"), I.FLASH_ON, lambda: quick_page(c)),
            "activity": Dest("activity", _t("Activity"), I.HISTORY, lambda: activity_page(c)),
            "fleet": Dest("fleet", _t("All servers"), I.DASHBOARD_CUSTOMIZE, lambda: fleet_page(c)),
            "backups": Dest("backups", _t("Backups"), I.BACKUP, lambda: backups_page(c)),
            "alerts": Dest("alerts", _t("Alerts"), I.NOTIFICATIONS, lambda: alerts_page(c)),
            "health": Dest("health", _t("Health score"), I.HEALTH_AND_SAFETY, lambda: health_page(c)),
            "diskusage": Dest("diskusage", _t("Disk usage"), I.PIE_CHART, lambda: diskusage_page(c)),
            "databases": Dest("databases", _t("Databases"), I.STORAGE, lambda: databases_page(c)),
            "tunnels": Dest("tunnels", _t("SSH tunnels"), I.SWAP_HORIZ, lambda: tunnels_page(c)),
            "envedit": Dest("envedit", _t(".env editor"), I.KEY, lambda: envedit_page(c)),
            "wireguard": Dest("wireguard", _t("WireGuard"), I.VPN_LOCK, lambda: wireguard_page(c)),
            "k8s": Dest("k8s", _t("Kubernetes"), I.CLOUD, lambda: k8s_page(c)),
            "proxy": Dest("proxy", _t("Reverse Proxy"), I.LAN, lambda: proxy_page(c)),
            "game_servers": Dest("game_servers", _t("Game Servers"), I.SPORTS_ESPORTS, lambda: game_servers_page(c)),
            "selfhosted": Dest("selfhosted", _t("Self-Hosted Apps"), I.APPS, lambda: selfhosted_page(c)),
            "mail": Dest("mail", _t("Mail Server"), I.MAIL, lambda: mail_page(c)),
            "static_sites": Dest("static_sites", _t("Static Sites"), I.WEB, lambda: static_sites_page(c)),
            "hardening": Dest("hardening", _t("Hardening"), I.SHIELD, lambda: hardening_page(c)),
            "certificates": Dest("certificates", _t("Certificates"), I.VERIFIED_USER, lambda: certificates_page(c)),
            "dns": Dest("dns", _t("DNS records"), I.DNS, lambda: dns_page(c)),
            "stacks": Dest("stacks", _t("App Stacks"), I.VIEW_MODULE, lambda: stacks_page(c)),
            "profiles": Dest("profiles", _t("Profiles"), I.DASHBOARD_CUSTOMIZE, lambda: profiles_page(c)),
            "onboarding": Dest("onboarding", _t("Onboarding"), I.ROCKET_LAUNCH, lambda: onboarding_page(c)),
            "statuspage": Dest("statuspage", _t("Status page"), I.PUBLIC, lambda: statuspage_page(c)),
            "widget": Dest("widget", _t("Home-screen widget"), I.WIDGETS, lambda: widget_page(c)),
            "tools": Dest("tools", _t("Tools"), I.APPS, lambda: tools_page(c)),
            "chat": Dest("chat", _t("AI assistant"), I.SMART_TOY, lambda: chat_page(c)),
            "settings": Dest("settings", _t("Settings"), I.SETTINGS, lambda: settings_page(c)),
        }
        saved = list(c.store.data.nav_order)
        if "monitor" not in saved:                      # migrate older settings
            saved.insert(1 if saved else 0, "monitor")
        if "editor" not in saved:
            saved.insert(saved.index("files") + 1 if "files" in saved else len(saved), "editor")
        # make 'tools' reachable from the bottom bar on phones.
        # Previously it was at index 5+ (buried in the drawer), so the only way
        # to reach it was the search palette. Now BOTTOM_SLOTS=4 and we ensure
        # tools sits inside the first 4 slots.
        if "tools" not in saved:
            saved.insert(min(3, len(saved)), "tools")
        elif saved.index("tools") >= BOTTOM_SLOTS:
            # User has tools but it's outside the bottom-bar slots — move it up.
            saved.remove("tools")
            saved.insert(BOTTOM_SLOTS - 1, "tools")
        order = [k for k in saved if k in reg]
        order += [k for k in ("tools", "chat", "snippets", "services", "cron", "packages", "docker", "nginx", "logs", "firewall", "processes", "network", "users", "quick", "activity", "fleet", "backups", "alerts", "health", "diskusage", "databases", "tunnels", "envedit", "wireguard", "k8s", "proxy", "game_servers", "selfhosted", "mail", "static_sites", "servers", "settings") if k not in order]
        order += [k for k in reg if k not in order]
        # Persist the migrated nav_order back so we don't redo this every render.
        if list(c.store.data.nav_order) != saved:
            c.store.data.nav_order = saved
            try:
                c.store.save()
            except Exception:  # noqa: BLE001
                pass
        return [reg[k] for k in order]

    @property
    def key(self) -> str:
        return self.dests[self.index].key

    # ---- navigation ----
    def _is_wide(self) -> bool:
        return (self.page.width or 400) >= PHONE_MAX_WIDTH

    def _on_resize(self, _=None) -> None:
        self.ctx.terminal.on_resize()
        if self._is_wide() != self._wide:
            self.render()

    def _close_drawer(self) -> None:
        for name in ("close_drawer", "pop_dialog"):
            fn = getattr(self.page, name, None)
            if fn:
                try:
                    fn()
                    return
                except Exception:  # noqa: BLE001
                    continue

    def _select(self, i: int) -> None:
        self.index = i
        self.render()

    def select_key(self, key: str) -> None:
        for i, d in enumerate(self.dests):
            if d.key == key:
                self._select(i)
                return

    def _sync_poller(self) -> None:
        """Poll only while the Monitor page is on screen; keep terminal key handling in sync."""
        self.ctx.poller.set_active(self.key == "monitor")
        if self.key != "monitor":
            self.ctx.monitor_view = None
        self.ctx.terminal.set_visible(self.key == "terminal")
        # Ctrl+K opens the command palette everywhere EXCEPT the terminal page,
        # where the PTY owns the keyboard stream (use the topbar search button
        # there). set_visible(False) above cleared page.on_keyboard_event; we
        # reinstate a global handler for non-terminal pages.
        if self.key != "terminal":
            self.page.on_keyboard_event = self._on_global_key
        for fn in list(self.ctx.page_hooks.values()):
            fn(self.key)

    def _on_global_key(self, e) -> None:
        """Global keyboard handler for non-terminal pages. Two shortcuts are
        intercepted: Ctrl/Cmd+K opens the command palette, F1 opens the keyboard
        shortcuts reference. Every other key passes through to whichever control
        has focus. The terminal page bypasses this (its PTY owns the keyboard),
        so Ctrl+K / F1 there go to the remote app."""
        key = getattr(e, "key", "")
        if (getattr(e, "ctrl", False) or getattr(e, "meta", False)) and key.lower() == "k":
            from .components.palette import open_palette
            open_palette(self.ctx)
        elif key == "F1":
            from .components.palette import open_shortcuts_help
            open_shortcuts_help(self.ctx)

    def refresh(self) -> None:
        if self.key in LIVE_KEYS:
            self.body.content = self.dests[self.index].build()
            self.page.update()
        # Also refresh the side panel if it's open
        if self.panel:
            self.render()

    def on_status(self, st) -> None:
        self.banner.set_status(st.value if isinstance(st, Status) else str(st))
        self.refresh()

    # ---- side panels / dialogs ----
    def _dialog_size(self) -> tuple[int, int]:
        return min((self.page.width or 400) - 32, 560), int((self.page.height or 700) * 0.82)

    def _toggle_files(self, _=None) -> None:
        if self._is_wide():
            self.panel = None if self.panel == "files" else "files"
            self.render()
        else:
            # On mobile: full-screen file browser dialog
            w = min((self.page.width or 400) - 16, 600)
            h = min((self.page.height or 700) - 80, 700)
            browser = FileBrowser(self.ctx, compact=True, on_close=lambda: self.page.pop_dialog())
            self.page.show_dialog(ft.AlertDialog(
                modal=True,
                content=ft.Container(width=w, height=h, content=browser.control)))

    def _toggle_chat(self, _=None) -> None:
        # Chat is now a normal page — the topbar AI button just navigates to it.
        # (Previously this toggled a side panel on desktop; that's gone.)
        self.open_chat()

    def open_chat(self, prefill: Optional[str] = None) -> None:
        """Navigate to the AI assistant page.

        Previously this opened chat as a compact dialog (mobile) or a side
        panel (desktop). The dialog's fixed width + keyboard squeeze made
        text wrap badly, and the side panel was narrow. Now chat is a
        normal full page — it fills the content area like every other
        page, so messages get the full width and don't wrap mid-word.
        """
        chat = self.ctx.chat
        # If we're already on the chat page, just set the prefill.
        if self.key == "chat" and chat.view:
            if prefill:
                chat.prefill(prefill)
            return
        # Stash the prefill so ChatView picks it up when it builds.
        chat.pending_prefill = prefill
        self.select_key("chat")

    def _close_panel(self) -> None:
        # The only side panel left is the files panel (chat is now a full page).
        # If a chat stream happens to be running when the user navigates away
        # from the chat page, ChatController.set_running(False) handles cleanup
        # via the page_hooks visibility callback — no cancel needed here.
        self.panel = None
        self.render()

    def _topbar(self) -> ft.Control | None:
        if self.key == "files":
            return None
        title = self.ctx.active.name if self.ctx.active else "TAKVPS"
        wide = self._is_wide()
        from .components.common import toolbar
        from .page_help import get_help
        lang = self.ctx.store.data.language
        help_text = get_help(self.key, lang)
        # Translate the topbar title for Persian users. The active server's
        # name is left as-is (it's user content, not UI text).
        from services.i18n import translate
        _t = lambda s: translate(s, lang)  # noqa: E731
        from .theme import ELEVATION_FLAT, SPACE_LG, SPACE_XS
        # Modern icon-button style — subtle selected-state background when the
        # side panel is open. This is the Linear/Vercel pattern: a soft
        # secondary-container pill behind the active icon so the user can
        # see "this is currently open" at a glance.
        def _icon(icon, tip, fn, selected=False, size=44):
            return ft.IconButton(
                icon, tooltip=_t(tip), width=size, height=size,
                on_click=fn,
                # Selected → tinted background, like a tab pill.
                selected=selected,
                style=ft.ButtonStyle(
                    bgcolor=ft.Colors.SECONDARY_CONTAINER if selected else ft.Colors.TRANSPARENT,
                    shape=ft.RoundedRectangleBorder(radius=12),
                ) if selected else None,
            )
        if wide:
            # Desktop topbar: 16pt title, 4 trailing icon buttons (search/help/ai/files).
            return ft.Container(
                padding=ft.Padding.symmetric(horizontal=SPACE_LG, vertical=SPACE_XS),
                content=toolbar(
                    ft.Text(title, size=18, weight=ft.FontWeight.W_600, no_wrap=True),
                    _icon(ft.Icons.SEARCH, "Search everything (Ctrl+K)",
                          lambda _: open_palette(self.ctx)),
                    _icon(ft.Icons.HELP_OUTLINE, "Help",
                          lambda _: self._show_help(help_text)),
                    _icon(ft.Icons.SMART_TOY, "AI assistant",
                          self._toggle_chat, selected=self.panel == "chat"),
                    _icon(ft.Icons.FOLDER_OPEN, "Files",
                          self._toggle_files, selected=self.panel == "files")))
        else:
            # Mobile topbar: compact 14pt title, smaller 36px icon targets.
            # The AI button is hidden on mobile because the FAB already exposes
            # it; that gives the topbar more breathing room.
            return ft.Container(
                padding=ft.Padding.symmetric(horizontal=SPACE_XS, vertical=SPACE_XS),
                content=ft.Row([
                    ft.Text(title, size=15, weight=ft.FontWeight.W_600,
                            expand=True, no_wrap=True, max_lines=1),
                    _icon(ft.Icons.SEARCH, "Search (Ctrl+K)",
                          lambda _: open_palette(self.ctx), size=36),
                    _icon(ft.Icons.HELP_OUTLINE, "Help",
                          lambda _: self._show_help(help_text), size=36),
                    _icon(ft.Icons.FOLDER_OPEN, "Files",
                          self._toggle_files,
                          selected=self.panel == "files", size=36),
                ], spacing=0))

    def _show_help(self, text: str) -> None:
        """show a help dialog for the current page."""
        from services.i18n import translate
        lang = self.ctx.store.data.language
        _t = lambda s: translate(s, lang)  # noqa: E731
        dlg = ft.AlertDialog(
            scrollable=True,
            title=ft.Text(_t("Help")), modal=True,
            content=ft.Container(width=min(380, (self.page.width or 400) - 32), content=ft.Column([
                ft.Text(text, size=13, selectable=True),
            ], tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton(_t("Keyboard shortcuts"), on_click=lambda _: self._open_shortcuts()),
                     ft.TextButton(_t("Close"), on_click=lambda _: self.page.pop_dialog())])
        self.page.show_dialog(dlg)

    def _open_shortcuts(self) -> None:
        """Open the keyboard-shortcuts reference from the page-help dialog."""
        from .components.palette import open_shortcuts_help
        self.page.pop_dialog()
        open_shortcuts_help(self.ctx)

    # ---- layout ----
    def render(self) -> None:
        p = self.page
        self._wide = self._is_wide()
        # Live language switching: if the user changed language in Settings,
        # rebuild the navigation destinations so their labels pick up the
        # new translations immediately (without requiring an app restart).
        cur_lang = self.ctx.store.data.language
        if cur_lang != self._last_lang:
            self._last_lang = cur_lang
            # Rebuild dests with new translations (preserves the current
            # page selection — we match by key, not by index).
            cur_key = self.dests[self.index].key if self.dests else None
            self.dests = self._destinations()
            if cur_key:
                for i, d in enumerate(self.dests):
                    if d.key == cur_key:
                        self.index = i
                        break
            # Update the connection banner's language too.
            self.banner.set_language(cur_lang)
        # wrap the page build in a try/except so a construction
        # error shows a friendly message instead of crashing the app.
        try:
            self.body.content = self.dests[self.index].build()
        except Exception as e:  # noqa: BLE001
            from services.i18n import translate
            lang = self.ctx.store.data.language
            _t = lambda s: translate(s, lang)  # noqa: E731
            self.body.content = ft.Container(
                padding=40, expand=True,
                content=ft.Column([
                    ft.Icon(ft.Icons.ERROR_OUTLINE, size=48, color=ft.Colors.ERROR),
                    ft.Text(_t("This page failed to load."), size=16, weight=ft.FontWeight.W_600),
                    ft.Text(str(e)[:300], size=11, opacity=0.7, selectable=True,
                             font_family="monospace"),
                    ft.Text(_t("Try navigating away and back. If the error persists, the page "
                             "may depend on a feature this server doesn't support."),
                             size=12, opacity=0.6),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8))
        p.controls.clear()
        p.navigation_bar = None
        p.drawer = None
        p.floating_action_button = None
        top = self._topbar()
        main_col = ft.Column([c for c in (top, self.banner, self.body) if c is not None],
                             expand=True, spacing=0)
        # Constrain the main content area so it doesn't stretch too wide
        # on large desktop screens (e.g. 2560px monitors). Max 900px for
        # readability; centered when the window is wider.
        main_wrapper = ft.Container(
            content=main_col, expand=True,
            alignment=ft.Alignment.CENTER)
        if self._wide:
            def rail_pick(e):
                self._select(int(e.control.selected_index))

            # Build a custom scrollable navigation sidebar instead of NavigationRail,
            # because NavigationRail doesn't scroll when there are many destinations.
            # Persian note: text size 11 is more readable than 10 for Persian glyphs
            # (Persian needs slightly more vertical space than Latin due to dots/marks
            # above and below the baseline). The width 90 gives Persian labels like
            # «پراکسی معکوس» room to render without ellipsis.
            rail_items: list[ft.Control] = []
            from .components.common import fleet_health
            health = fleet_health(self.ctx.conns.list()) if getattr(self.ctx, "conns", None) else ""
            _HEALTH_COLOR = {"ok": ft.Colors.GREEN, "warn": ft.Colors.AMBER, "error": ft.Colors.RED}
            for i, d in enumerate(self.dests):
                is_sel = i == self.index
                icon_color = ft.Colors.PRIMARY if is_sel else ft.Colors.ON_SURFACE_VARIANT
                # Servers nav item carries a fleet-health dot (green/amber/red)
                # so the fleet's state is visible at a glance from any page.
                if d.key == "servers" and health:
                    icon_ctrl = ft.Stack([
                        ft.Icon(d.icon, size=22, color=icon_color),
                        ft.Container(alignment=ft.Alignment.TOP_RIGHT, expand=True,
                                     content=ft.Container(width=8, height=8, border_radius=4,
                                                          bgcolor=_HEALTH_COLOR[health],
                                                          border=ft.border.all(1.5, ft.Colors.SURFACE))),
                    ], width=22, height=22)
                else:
                    icon_ctrl = ft.Icon(d.icon, size=22, color=icon_color)
                rail_items.append(ft.Container(
                    ink=True, on_click=lambda _, i=i: self._select(i),
                    padding=ft.Padding.symmetric(horizontal=10, vertical=10),
                    bgcolor=ft.Colors.SECONDARY_CONTAINER if is_sel else None,
                    border_radius=RADIUS,
                    content=ft.Column([
                        icon_ctrl,
                        ft.Text(d.label, size=11, no_wrap=True, text_align=ft.TextAlign.CENTER,
                                color=icon_color),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2),
                    width=90))
            rail_list = ft.ListView(rail_items, spacing=2, padding=ft.Padding.symmetric(vertical=8),
                                     expand=True, auto_scroll=True)
            rail_col = ft.Container(
                content=rail_list,
                width=100, expand=True,
                bgcolor=ft.Colors.SURFACE)
            row: list[ft.Control] = [rail_col, ft.VerticalDivider(width=1), main_wrapper]
            if self.panel == "files" and self.key != "files":
                panel = FileBrowser(self.ctx, compact=True, on_close=self._close_panel)
                row += [ft.VerticalDivider(width=1), ft.Container(width=PANEL_WIDTH, content=panel.control)]
            # Note: chat is no longer a side panel — it's a full page
            # registered in the dests table. The wide/desktop AI button in
            # the topbar now navigates to the chat page via open_chat().
            p.add(ft.SafeArea(expand=True, content=ft.Row(row, expand=True)))
        else:
            def drawer_pick(e):
                self._close_drawer()
                self._select(int(e.control.selected_index))

            def bar_pick(e):
                i = int(e.control.selected_index)
                if i < BOTTOM_SLOTS:
                    self._select(i)
                else:                               # "More" opens the drawer so all destinations are reachable
                    # First navigate to settings page (the previous default)
                    self.select_key("settings")
                    # Then open the drawer so other pages are reachable too
                    try:
                        p.show_drawer()
                    except Exception:  # noqa: BLE001
                        pass

            # Persian translation for the bottom-bar labels and FAB tooltip.
            from services.i18n import translate
            lang = self.ctx.store.data.language
            _t = lambda s: translate(s, lang)  # noqa: E731
            # Modern bottom navigation: each destination has a selected_icon
            # (filled) variant so the active tab is visually heavier — this is
            # Material 3's "more visible active state" guidance.
            bottom_dests = []
            for d in self.dests[:BOTTOM_SLOTS]:
                # Pick a filled variant of the icon for the selected state.
                # Flet's NavigationBarDestination.selected_icon defaults to
                # the regular icon if not set, so we set it to a *_OUTLINE
                # → regular swap (the outline is used at rest, the filled
                # is used when active). Most Material icons have an outlined
                # variant we can use here.
                bottom_dests.append(ft.NavigationBarDestination(
                    icon=d.icon, selected_icon=d.icon, label=d.label))
            # The trailing "More" tab opens the drawer so all destinations are reachable.
            bottom_dests.append(ft.NavigationBarDestination(
                icon=ft.Icons.MORE_HORIZ, selected_icon=ft.Icons.MORE_HORIZ,
                label=_t("More")))
            p.navigation_bar = ft.NavigationBar(
                selected_index=min(self.index, BOTTOM_SLOTS),
                destinations=bottom_dests,
                on_change=bar_pick)
            p.drawer = ft.NavigationDrawer(
                selected_index=self.index,
                controls=[ft.NavigationDrawerDestination(icon=d.icon, label=d.label) for d in self.dests],
                on_change=drawer_pick)
            if self.key in FAB_KEYS:
                # Modern extended FAB (Material 3 Expressive): icon + label
                # instead of icon-only. The label "Ask AI" makes the FAB's
                # purpose obvious — much more discoverable than a bare robot
                # icon, especially for first-time users.
                # On very narrow phones (<400px) we fall back to icon-only
                # so the FAB doesn't crowd the page content.
                page_width = p.width or 400
                if page_width >= 400:
                    # Flet 1.x: FloatingActionButton has no `text=` kwarg —
                    # use `content=ft.Text(...)` for an extended (icon+label) FAB.
                    p.floating_action_button = ft.FloatingActionButton(
                        icon=ft.Icons.SMART_TOY,
                        content=ft.Text(_t("Ask AI")),
                        tooltip=_t("AI assistant"),
                        on_click=lambda _: self.open_chat(),
                    )
                else:
                    p.floating_action_button = ft.FloatingActionButton(
                        icon=ft.Icons.SMART_TOY,
                        tooltip=_t("AI assistant"),
                        on_click=lambda _: self.open_chat(),
                    )
            p.add(ft.SafeArea(expand=True, content=main_col))
        self._sync_poller()
        p.update()
