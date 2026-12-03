"""Profiles page: capture a server's installed apps + snippets as a reusable
profile, and replay it on a fresh server in one runsheet."""
from __future__ import annotations

import flet as ft

from services import profiles as P
from services.i18n import translate
from services.runner import Step
from services.service_installer import InstanceStore
from .. import theme
from ..components.common import empty_row, toast
from ..components.runsheet import run_in_sheet
from ..context import AppContext


class ProfilesView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self._t = lambda s: translate(s, ctx.store.data.language)  # noqa: E731
        self.store = P.ProfileStore()
        self.body = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE_SM, controls=[])
        self.control = ft.Column([
            ft.Text(self._t("Profiles"), size=22, weight=ft.FontWeight.W_600),
            ft.Text(self._t("Capture what's installed on this server (apps + stacks + snippets) as a "
                            "replayable profile, then apply it to a fresh server to provision it the "
                            "same way in one action."), size=12, opacity=0.7),
            ft.Row([
                ft.FilledButton(self._t("Capture this server"), icon=ft.Icons.ADD_A_PHOTO,
                                on_click=lambda _: self._capture()),
                ft.IconButton(ft.Icons.REFRESH, tooltip=self._t("Refresh"), on_click=lambda _: self.render()),
            ], spacing=8),
            ft.Divider(),
            self.body,
        ])
        self.render()

    def render(self) -> None:
        _t = self._t
        profs = self.store.all()
        if not profs:
            self.body.controls = [empty_row(ft.Icons.PERSON_OFF, _t("No profiles yet. Capture this server to create one."))]
            self.page.update()
            return
        self.body.controls = [self._card(p) for p in profs]
        self.page.update()

    def _card(self, p: P.Profile) -> ft.Control:
        _t = self._t
        return ft.Container(border_radius=theme.RADIUS, padding=theme.SPACE,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            content=ft.Column([
                ft.Row([
                    ft.Icon(ft.Icons.DASHBOARD_CUSTOMIZE, color=ft.Colors.PRIMARY, size=22),
                    ft.Column([
                        ft.Text(p.name, weight=ft.FontWeight.W_600, no_wrap=True),
                        ft.Text(f"{p.server} · {len(p.entries)} app(s) · {len(p.snippets)} snippet(s)",
                                size=11, opacity=0.7, no_wrap=True),
                    ], spacing=0, expand=True),
                ], spacing=8),
                ft.Row([
                    ft.FilledButton(_t("Apply here"), icon=ft.Icons.PLAY_CIRCLE,
                                    on_click=lambda _, p=p: self.page.run_task(self._apply, p)),
                    ft.TextButton(_t("Delete"), icon=ft.Icons.DELETE,
                                  on_click=lambda _, p=p: self._delete(p)),
                ], spacing=8),
            ], spacing=6))

    def _capture(self) -> None:
        _t = self._t
        if self.ctx.ssh.status.value != "connected" or not self.ctx.active:
            toast(self.page, _t("Connect to a server first."), error=True)
            return

        def go(name):
            self.page.pop_dialog()
            if not (name or "").strip():
                return
            cid = self.ctx.active.id
            insts = InstanceStore().for_connection(cid)
            snips = []
            try:
                snips = list(getattr(self.ctx.snippets, "all", lambda: [])())
            except Exception:  # noqa: BLE001
                pass
            prof = P.build_profile(name.strip(), self.ctx.active.name, insts, snips)
            self.store.add(prof)
            toast(self.page, _t("Captured {n} app(s).").format(n=len(prof.entries)))
            self.render()

        self.ctx.page.run_task(lambda: self._ask_name(go))

    async def _ask_name(self, done):
        name = await self.ctx.ask_text(self._t("Profile name"), self._t("e.g. web-tier prod"),
                                       ok=self._t("Capture"))
        done(name or "")

    async def _apply(self, p: P.Profile) -> None:
        _t = self._t
        if self.ctx.ssh.status.value != "connected":
            toast(self.page, _t("Connect to a target server first."), error=True)
            return
        steps = P.apply_steps(p)
        if not steps:
            toast(self.page, _t("This profile has nothing to apply."), error=True)
            return
        names = ", ".join(e.name for e in p.entries)[:300]
        if not await self.ctx.ask_yes_no(
                _t("Apply {name} here?").format(name=p.name),
                _t("Replays {n} install(s) on this server: {list}").format(n=len(p.entries), list=names),
                _t("Apply")):
            return
        rep = await run_in_sheet(self.ctx, _t("Apply profile {name}").format(name=p.name), steps,
                                 {"kind": "profile-apply", "risk": "writes"})
        if rep and rep.ok:
            toast(self.page, _t("Profile applied."))
        await self.ctx.refresh_sysinfo()

    def _delete(self, p: P.Profile) -> None:
        _t = self._t
        async def do():
            if await self.ctx.ask_yes_no(_t("Delete profile?"), p.name, _t("Delete")):
                self.store.remove(p.name)
                self.render()
        self.page.run_task(do)


def profiles_page(ctx: AppContext) -> ft.Control:
    v = ProfilesView(ctx)
    return v.control
