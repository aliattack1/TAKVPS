"""Public status page tool: generate a self-contained HTML status page from
the services you watch, and deploy it to Caddy or nginx."""
from __future__ import annotations

import flet as ft

from services import statuspage as SP
from services.i18n import translate
from services.runner import Step
from .. import theme
from ..components.common import toast
from ..components.runsheet import run_in_sheet
from ..context import AppContext


class StatusPageView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self._t = lambda s: translate(s, ctx.store.data.language)  # noqa: E731
        home = ctx.ssh.home if ctx.ssh.status.value == "connected" else "/var/www"
        self.title = ft.TextField(label=self._t("Page title"), value="Service status",
                                  border_radius=theme.RADIUS_MD)
        self.domain = ft.TextField(label=self._t("Domain (blank = no web server block)"),
                                   hint_text="status.example.com", border_radius=theme.RADIUS_MD)
        self.svcs = ft.TextField(label=self._t("Services to show (comma separated)"),
                                 value=", ".join(ctx.store.data.alert_services) or "nginx, ssh, docker",
                                 border_radius=theme.RADIUS_MD)
        self.web = ft.Dropdown(label=self._t("Web server"), value="caddy",
                               options=[ft.DropdownOption(key="caddy", text="Caddy"),
                                        ft.DropdownOption(key="nginx", text="nginx")])
        self.dest = ft.TextField(label=self._t("Web root on the server"),
                                 value=f"{home}/takvps-status", border_radius=theme.RADIUS_MD)
        self.control = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, controls=[
            ft.Text(self._t("Status page"), size=22, weight=ft.FontWeight.W_600),
            ft.Text(self._t("Generate a self-contained HTML status page from the services you watch, then "
                            "deploy it to Caddy or nginx so you can link to it or share it with a team. "
                            "A snapshot, not 24/7 monitoring."), size=12, opacity=0.7),
            self.title, self.svcs, self.domain, self.web, self.dest,
            ft.Row([
                ft.FilledButton(self._t("Generate + deploy"), icon=ft.Icons.PUBLIC,
                                on_click=lambda _: self.page.run_task(self.run)),
                ft.OutlinedButton(self._t("Preview"), icon=ft.Icons.VISIBILITY,
                                  on_click=lambda _: self.page.run_task(self.preview)),
            ], spacing=8),
        ])

    def _services(self) -> list[str]:
        return [x.strip() for x in (self.svcs.value or "").split(",") if x.strip()][:30]

    async def _states(self) -> list[tuple[str, str]]:
        names = self._services()
        if not names or self.ctx.ssh.status.value != "connected":
            return [(n, "unknown") for n in names]
        out = []
        for n in names:
            try:
                r = await self.ctx.safe_run(f"systemctl is-active {n}", timeout=8)
                out.append((n, (r.stdout or "").strip() or "unknown"))
            except Exception:  # noqa: BLE001
                out.append((n, "unknown"))
        return out

    async def run(self) -> None:
        _t = self._t
        if self.ctx.ssh.status.value != "connected":
            toast(self.page, _t("Connect to a server first."), error=True)
            return
        states = await self._states()
        html = SP.generate_html(self.title.value or "Service status", states)
        use_caddy = (self.web.value == "caddy")
        domain = (self.domain.value or "").strip()
        steps = SP.deploy_steps(html, self.dest.value or "/var/www/takvps-status",
                                "index.html", domain, use_caddy)
        if not await self.ctx.ask_yes_no(
                _t("Deploy status page?"),
                _t("{n} services → {dest}/index.html").format(n=len(states), dest=self.dest.value),
                _t("Deploy")):
            return
        rep = await run_in_sheet(self.ctx, _t("Deploy status page"), steps,
                                 {"kind": "status-page", "risk": "writes"})
        if rep and rep.ok:
            url = f"https://{domain}/" if domain else f"{self.dest.value}/index.html"
            toast(self.page, _t("Deployed → {url}").format(url=url))

    async def preview(self) -> None:
        _t = self._t
        states = await self._states() or [("demo", "active"), ("web", "inactive")]
        html = SP.generate_html(self.title.value or "Service status", states)
        dlg = ft.AlertDialog(
            modal=True, title=ft.Text(_t("Preview"), weight=ft.FontWeight.W_600), scrollable=True,
            content=ft.Container(width=min(560, (self.page.width or 400) - 32), height=460,
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST, border_radius=theme.RADIUS_MD,
                content=ft.ListView([ft.Text(html, font_family="monospace", size=10, selectable=True)],
                                    expand=True)),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: self.page.pop_dialog())])
        self.page.show_dialog(dlg)


def statuspage_page(ctx: AppContext) -> ft.Control:
    return StatusPageView(ctx).control
