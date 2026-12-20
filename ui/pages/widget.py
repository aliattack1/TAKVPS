"""Home-screen widgets page: explains the 7 client-side widgets and keeps
the exported server/command/game list fresh.

The widgets are native Android code injected at build time
(native/android-widget/ + scripts/patch_flet_template.py). They connect over
SSH straight from the phone — nothing is deployed to the server, no cron,
no endpoint, no URL. Setup on the home screen is just picking one of the
servers already saved in the app.

This page's job:
  • re-export widget_export.json (usually automatic on every save, but a
    manual button covers edge cases like restoring a backup)
  • show which servers/commands/games the widgets can currently see
"""
from __future__ import annotations

import flet as ft

from services import widget_bridge
from services.i18n import translate
from .. import theme
from ..components.common import card
from ..context import AppContext


class WidgetView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self._lang = ctx.store.data.language
        self._t = lambda s: translate(s, self._lang)  # noqa: E731
        _t = self._t

        self.status = ft.Text("", size=12, opacity=0.75, selectable=True)

        self.control = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, controls=[
            ft.Text(_t("Home-screen widgets"), size=22, weight=ft.FontWeight.W_600),
            ft.Text(_t("Widgets run over SSH straight from your phone — nothing is "
                       "installed on the server, no URL, no cron. Add one from your "
                       "launcher's widget list and pick a server; that's the whole setup."),
                    size=12, opacity=0.7),
            self._variants_card(),
            self._cred_warning(),
            self._list_card(_t("Servers the widgets can see"), "servers"),
            self._list_card(_t("Commands the widget can run"), "commands"),
            self._list_card(_t("Game servers"), "games"),
            ft.Row([
                ft.FilledButton(_t("Re-export now"), icon=ft.Icons.REFRESH,
                                on_click=lambda _: self.page.run_task(self.reexport)),
                self.status,
            ], spacing=8),
        ])

    # ---- cards ------------------------------------------------------
    def _cred_warning(self) -> ft.Control | None:
        """Warn about servers whose credentials didn't make it into the
        export (vault was locked at export time, or no secret was ever
        saved) — those widgets will fail with auth errors."""
        data = widget_bridge.current_export()
        missing = [s.get("name") or s.get("host") for s in data.get("servers", [])
                   if not s.get("has_secret")]
        if not missing:
            return ft.Container()
        return card(ft.Column([
            ft.Text(self._t("⚠ These servers have no usable saved credentials — "
                            "their widgets can't connect:"), size=13,
                    color=ft.Colors.ORANGE, weight=ft.FontWeight.W_600),
            ft.Text(" · ".join(missing[:8]), size=12, selectable=True),
            ft.Text(self._t("Open the app, connect to the server once (or re-save its "
                            "credentials), then press Re-export now."), size=11, opacity=0.7),
        ], spacing=4))

    def _variants_card(self) -> ft.Control:
        _t = self._t
        rows = [ft.Row([ft.Text(name, weight=ft.FontWeight.W_600, expand=True),
                        ft.Container(ft.Text(size, size=11),
                                     bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                                     border_radius=theme.RADIUS_PILL, padding=6),
                        ft.Text(desc, size=12, opacity=0.75, expand=3)],
                       spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
                for name, size, desc in
                [(_t("Server metrics"), "4×2", _t("CPU, RAM, swap and disk — live bars")),
                 (_t("Metrics bar"), "4×1", _t("One line: CPU / RAM / swap / disk percentages")),
                 (_t("Docker"), "4×2", _t("Docker containers and their states")),
                 (_t("Commands"), "4×2", _t("One-tap buttons for your saved commands")),
                 (_t("Game servers"), "4×2", _t("Status of your hosted game servers")),
                 (_t("Firewall"), "4×1", _t("Firewall backend and active state")),
                 (_t("Server status"), "2×1", _t("Tiny online/offline + uptime + load tile"))]]
        return card(ft.Column([ft.Text(_t("The 7 widgets"), size=14,
                                       weight=ft.FontWeight.W_600)] + rows, spacing=6))

    def _list_card(self, title: str, key: str) -> ft.Control:
        data = widget_bridge.current_export()
        items = data.get(key, [])
        body = ft.Text(" · ".join(str(i.get("name") or i.get("unit") or "?") for i in items[:8])
                       or self._t("(none yet)"), size=12, selectable=True)
        return card(ft.Column([
            ft.Row([ft.Text(title, size=13, weight=ft.FontWeight.W_600, expand=True),
                    ft.Text(str(len(items)), size=12, opacity=0.6)], spacing=8),
            body], spacing=4))

    # ---- actions ----------------------------------------------------
    async def reexport(self) -> None:
        _t = self._t
        try:
            widget_bridge.write_export(self.ctx.conns, self.ctx.vault,
                                       self.ctx.snippets)
            n = len(widget_bridge.current_export().get("servers", []))
            self.status.value = _t("Exported — {n} server(s) visible to widgets").format(n=n)
        except Exception as e:  # noqa: BLE001
            self.status.value = f"{e}"
        self.page.update()


def widget_page(ctx: AppContext) -> ft.Control:
    return WidgetView(ctx).control
