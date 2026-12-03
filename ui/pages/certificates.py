"""Certificates manager page: list Let's Encrypt certs, expiry, renew, issue."""
from __future__ import annotations

import flet as ft

from core.errors import TakError
from services import certificates as C
from services.i18n import translate
from services.runner import Step
from .. import theme
from ..components.common import toast
from ..components.runsheet import run_in_sheet
from ..context import AppContext

_COLOR = {"green": ft.Colors.GREEN, "amber": ft.Colors.AMBER, "red": ft.Colors.RED,
          "grey": ft.Colors.GREY}


class CertsView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self._t = lambda s: translate(s, ctx.store.data.language)  # noqa: E731
        self.body = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE_SM, controls=[])
        self.control = ft.Column([
            ft.Text(self._t("Certificates"), size=22, weight=ft.FontWeight.W_600),
            ft.Text(self._t("Let's Encrypt certificates managed by certbot. Shows every cert, its expiry, "
                            "and lets you renew or issue new ones. Caddy handles its own certs automatically."),
                    size=12, opacity=0.7),
            ft.Row([
                ft.FilledButton(self._t("Renew all due"), icon=ft.Icons.AUTORENEW,
                                on_click=lambda _: self.page.run_task(self.renew_all)),
                ft.OutlinedButton(self._t("Issue new cert"), icon=ft.Icons.ADD_CARD,
                                  on_click=lambda _: self._open_issue_dialog()),
                ft.IconButton(ft.Icons.REFRESH, tooltip=self._t("Refresh"), on_click=lambda _: self.page.run_task(self.load)),
            ], spacing=8),
            ft.Divider(),
            self.body,
        ])

    async def load(self) -> None:
        _t = self._t
        if self.ctx.ssh.status.value != "connected":
            self.body.controls = [ft.Text(_t("Not connected."), opacity=0.7)]
            self.page.update()
            return
        r = await self.ctx.run_privileged(C.list_certs_cmd(), timeout=30)
        if r is None:
            return
        certs = C.parse_certs(r.stdout)
        if not certs:
            # Fallback: scan /etc/letsencrypt/live with openssl (certbot absent).
            r2 = await self.ctx.run_privileged(C.scan_live_dirs_cmd(), timeout=30)
            if r2 is not None:
                certs = C.parse_live_scan(r2.stdout)
        if not certs:
            self.body.controls = [ft.Text(_t("No Let's Encrypt certificates found. Issue one with "
                                             "'Issue new cert', or install an app — most set up their own HTTPS."),
                                          opacity=0.7)]
        else:
            due = C.due_for_renewal(certs)
            self.body.controls = []
            if due:
                self.body.controls.append(ft.Container(
                    border_radius=theme.RADIUS, padding=theme.SPACE, bgcolor=ft.Colors.ERROR_CONTAINER,
                    content=ft.Text(_t("{n} certificate(s) expire within 14 days — renew now.").format(n=len(due)),
                                    color=ft.Colors.ON_ERROR_CONTAINER, weight=ft.FontWeight.W_600)))
            self.body.controls.extend(self._card(c) for c in sorted(
                certs, key=lambda x: (x.days_left if x.days_left is not None else 10_000)))
        self.page.update()

    def _card(self, c: C.CertInfo) -> ft.Control:
        _t = self._t
        days = c.days_left
        if days is None:
            label = _t("expiry unknown")
        elif days < 0:
            label = _t("EXPIRED {-n} days ago").format(n=-days)
        else:
            label = _t("{n} days left").format(n=days)
        col = _COLOR.get(C.expiry_color(days), ft.Colors.GREY)
        domains = ", ".join(c.domains) if c.domains else c.name
        return ft.Container(
            border_radius=theme.RADIUS, padding=theme.SPACE, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            content=ft.Row([
                ft.Icon(ft.Icons.VERIFIED_USER, color=col, size=22),
                ft.Column([
                    ft.Text(c.name, weight=ft.FontWeight.W_600, no_wrap=True),
                    ft.Text(domains, size=11, opacity=0.8, no_wrap=True),
                    ft.Text(label, size=11, color=col),
                ], spacing=0, expand=True),
                ft.IconButton(ft.Icons.AUTORENEW, tooltip=_t("Renew"),
                              on_click=lambda _, n=c.name: self.page.run_task(self.renew_one, n)),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER))

    async def renew_all(self) -> None:
        _t = self._t
        if not await self.ctx.ask_yes_no(_t("Renew all due certificates?"),
                                         _t("Runs `certbot renew`. Web services may reload briefly."), _t("Renew")):
            return
        rep = await run_in_sheet(self.ctx, _t("Renew all certificates"),
                                 [Step("certbot renew", C.renew_cmd(), sudo=True)],
                                 {"kind": "cert-renew", "command": C.renew_cmd(), "risk": "writes"})
        if rep and rep.ok:
            toast(self.page, _t("Renewal complete."), )
        await self.load()

    async def renew_one(self, name: str) -> None:
        _t = self._t
        rep = await run_in_sheet(self.ctx, _t("Renew {name}").format(name=name),
                                 [Step(f"certbot renew --cert-name {name}", C.renew_cmd(name), sudo=True)],
                                 {"kind": "cert-renew", "command": C.renew_cmd(name), "risk": "writes"})
        if rep and rep.ok:
            toast(self.page, _t("Renewed {name}.").format(name=name))
        await self.load()

    def _open_issue_dialog(self) -> None:
        _t = self._t
        domain = ft.TextField(label=_t("Domain"), hint_text="example.com", autofocus=True,
                              border_radius=theme.RADIUS_MD)
        email = ft.TextField(label=_t("Email (for expiry notices)"), hint_text="you@example.com",
                             border_radius=theme.RADIUS_MD)
        plugin = ft.Dropdown(label=_t("Verification method"), value="nginx",
                             options=[ft.DropdownOption(key="nginx", text=_t("nginx plugin (recommended)")),
                                      ft.DropdownOption(key="standalone", text=_t("standalone (port 80 free)")),
                                      ft.DropdownOption(key="webroot", text=_t("webroot"))])

        def go(_):
            try:
                cmd = C.issue_cmd(domain.value or "", email.value or "", plugin.value or "nginx")
            except ValueError as e:
                toast(self.page, str(e), error=True)
                return
            self.page.pop_dialog()
            self.page.run_task(self._issue, domain.value.strip(), cmd)

        self.page.show_dialog(ft.AlertDialog(
            modal=True, title=ft.Text(_t("Issue a new certificate"), weight=ft.FontWeight.W_600),
            content=ft.Column([domain, email, plugin], tight=True, spacing=theme.SPACE_SM,
                              scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton(_t("Cancel"), on_click=lambda _: self.page.pop_dialog()),
                     ft.FilledButton(_t("Issue"), on_click=go)]))

    async def _issue(self, domain: str, cmd: str) -> None:
        _t = self._t
        rep = await run_in_sheet(self.ctx, _t("Issue cert for {d}").format(d=domain),
                                 [Step("certbot certonly", cmd, sudo=True)],
                                 {"kind": "cert-issue", "command": cmd, "risk": "writes"})
        if rep and rep.ok:
            toast(self.page, _t("Certificate issued."))
        await self.load()


def certificates_page(ctx: AppContext) -> ft.Control:
    v = CertsView(ctx)
    ctx.page.run_task(v.load)
    return v.control
