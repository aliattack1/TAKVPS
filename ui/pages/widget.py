"""Home-screen widget setup page: deploys the poll endpoint to the server,
shows the URL to paste into the Android widget, and tears it down again.

The Android widget itself is native code injected at build time
(native/android-widget/ + scripts/patch_android_widget.py). This page only
manages the SERVER side (services/widget_endpoint.py):
  • Generate a token, deploy probe + cron + web-server block
  • Show the widget URL (copy button) — paste it in the widget's config screen
  • Rotate the token or remove the endpoint entirely
"""
from __future__ import annotations

import flet as ft

from services import widget_endpoint as WE
from services.i18n import translate
from .. import theme
from ..components.common import confirm, toast
from ..components.runsheet import run_in_sheet
from ..context import AppContext


class WidgetView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self._lang = ctx.store.data.language
        self._t = lambda s: translate(s, self._lang)  # noqa: E731
        _t = self._t
        s = ctx.store.data
        connected = ctx.ssh.status.value == "connected"
        p = ctx.active

        # ---- fields ----------------------------------------------------
        self.host_field = ft.TextField(
            label=_t("Domain or IP the widget will use"),
            hint_text="status.example.com  ·  203.0.113.7",
            value=s.widget_host or (p.host if p else ""),
            border_radius=theme.RADIUS_MD, dense=True,
            disabled=not connected)
        self.web_dd = ft.Dropdown(label=_t("Web server"), value="caddy", dense=True,
                                  options=[ft.DropdownOption(key="caddy", text="Caddy"),
                                           ft.DropdownOption(key="nginx", text="nginx")],
                                  disabled=not connected)
        self.status = ft.Text("", size=12, opacity=0.75, selectable=True)
        self.url_box = ft.TextField(label=_t("Widget URL"), dense=True, read_only=True,
                                    border_radius=theme.RADIUS_MD, visible=False)
        self.url_row = ft.Row([self.url_box,
                               ft.IconButton(ft.Icons.CONTENT_COPY, tooltip=_t("Copy URL"),
                                             width=44, height=44, on_click=self.copy_url,
                                             visible=False)],
                              spacing=4)
        self.url_row.visible = False

        self.control = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, controls=[
            ft.Text(_t("Home-screen widget"), size=22, weight=ft.FontWeight.W_600),
            ft.Text(_t("Show this server's health score on your Android home screen. "
                       "The app deploys a tiny probe to the server (cron every 5 min) that "
                       "publishes a JSON score; the widget polls it — the app doesn't need "
                       "to stay running."), size=12, opacity=0.7),
            self._card(ft.Column([
                ft.Text(_t("1 · Deploy the endpoint"), size=14, weight=ft.FontWeight.W_600),
                self.host_field, self.web_dd,
                ft.Row([
                    ft.FilledButton(_t("Deploy"), icon=ft.Icons.ROCKET_LAUNCH,
                                    on_click=lambda _: self.page.run_task(self.deploy),
                                    disabled=not connected),
                    ft.OutlinedButton(_t("Rotate token"), icon=ft.Icons.REFRESH,
                                      on_click=lambda _: self.page.run_task(self.rotate),
                                      disabled=not connected),
                    ft.OutlinedButton(_t("Remove"), icon=ft.Icons.DELETE_OUTLINE,
                                      on_click=lambda _: self.page.run_task(self.remove),
                                      disabled=not connected),
                ], wrap=True, spacing=8),
                self.status,
            ], spacing=8)),
            self._card(ft.Column([
                ft.Text(_t("2 · Add the widget"), size=14, weight=ft.FontWeight.W_600),
                ft.Text(_t("Long-press your Android home screen → Widgets → TAKVPS → "
                           "Health. Paste the URL from step 1 when it asks. The widget "
                           "refreshes every 30 minutes and every time you tap it."),
                        size=12, opacity=0.8),
                self.url_row,
            ], spacing=8)),
            *([] if connected else [self._card(ft.Row([
                ft.Icon(ft.Icons.WIFI_OFF, color=ft.Colors.ERROR),
                ft.Text(_t("Connect to a server first — the endpoint is deployed over SSH."),
                        expand=True)]))]),
        ])

    def _card(self, content: ft.Control) -> ft.Container:
        return ft.Container(padding=theme.SPACE, border_radius=theme.RADIUS,
                            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH, content=content)

    # ---------------------------------------------------------------- state
    def _refresh_url(self) -> None:
        """Show the deployed URL (https for domains, http for bare IPs)."""
        s = self.ctx.store.data
        if not s.widget_token or not s.widget_host:
            return
        host = s.widget_host
        scheme = "http" if WE._is_bare_ip(host) else "https"
        self.url_box.value = WE.widget_url(scheme, host, s.widget_token)
        self.url_box.visible = True
        self.url_row.visible = True

    def _save(self, token: str, host: str) -> None:
        s = self.ctx.store.data
        s.widget_token, s.widget_host = token, host
        self.ctx.store.save()
        self._refresh_url()
        self.page.update()

    # --------------------------------------------------------------- actions
    async def deploy(self) -> None:
        _t, s = self._t, self.ctx.store.data
        host = (self.host_field.value or "").strip()
        if not host:
            self.status.value = _t("Enter the domain or IP the widget will fetch from.")
            self.page.update()
            return
        token = s.widget_token or WE.new_token()
        self.status.value = _t("Deploying probe + cron + web config…")
        self.page.update()
        rep = await run_in_sheet(
            self.ctx, _t("Deploy widget endpoint"),
            WE.deploy_steps(token, host=host, use_caddy=self.web_dd.value == "caddy"),
            {"kind": "widget", "name": "deploy", "command": "widget endpoint deploy",
             "risk": "writes"})
        if rep is not None and rep.ok:
            self._save(token, host)
            self.status.value = _t("Deployed. Paste the URL below into the widget.")
        else:
            self.status.value = _t("Deployment failed — see the run sheet.")

    async def rotate(self) -> None:
        """New token: deploy a fresh token dir + cron, forget the old one."""
        _t, s = self._t, self.ctx.store.data
        if not s.widget_token:
            self.status.value = _t("Nothing deployed yet.")
            self.page.update()
            return
        host = s.widget_host
        token = WE.new_token()
        rep = await run_in_sheet(
            self.ctx, _t("Rotate widget token"),
            WE.deploy_steps(token, host=host, use_caddy=self.web_dd.value == "caddy")
            + [x for x in WE.remove_steps() if x.cmd.startswith("rm -f")],  # old cron only
            {"kind": "widget", "name": "rotate", "command": "widget token rotate",
             "risk": "writes"})
        if rep is not None and rep.ok:
            self._save(token, host)
            self.status.value = _t("Token rotated. Update the URL in your widget.")
        else:
            self.status.value = _t("Rotation failed — the old endpoint still works.")

    async def remove(self) -> None:
        _t, s = self._t, self.ctx.store.data
        if not s.widget_token:
            self.status.value = _t("Nothing deployed yet.")
            self.page.update()
            return
        if not await confirm(self.page, _t("Remove the widget endpoint?"),
                             _t("Deletes the probe, cron entry and web root from the "
                                "server. Widgets using it stop updating."),
                             yes_label=_t("Remove")):
            return
        rep = await run_in_sheet(
            self.ctx, _t("Remove widget endpoint"), WE.remove_steps(),
            {"kind": "widget", "name": "remove", "command": "widget endpoint remove",
             "risk": "destructive"})
        if rep is not None and rep.ok:
            s.widget_token, s.widget_host = "", ""
            self.ctx.store.save()
            self.url_box.visible = False
            self.url_row.visible = False
            self.status.value = _t("Removed. Existing widgets will stop updating.")
            self.page.update()
        else:
            self.status.value = _t("Removal failed — see the run sheet.")

    def copy_url(self, _) -> None:
        if self.url_box.value:
            self.page.run_task(_copy, self.page, self.url_box.value)

    def build(self) -> ft.Control:
        self._refresh_url()
        return self.control


async def _copy(page: ft.Page, text: str) -> None:
    try:
        await page.clipboard.set(text)
        toast(page, "Copied")
    except Exception:  # noqa: BLE001
        try:
            page.set_clipboard(text)
            toast(page, "Copied")
        except Exception:  # noqa: BLE001
            pass


def widget_page(ctx: AppContext) -> ft.Control:
    return WidgetView(ctx).build()
