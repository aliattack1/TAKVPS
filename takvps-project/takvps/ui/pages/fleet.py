"""Multi-server dashboard: one light, read-only check per saved server, run in parallel."""
from __future__ import annotations

import asyncio

import flet as ft

from core.errors import HostKeyRejected, TakError
from core.events import EventBus
from core.fmt import human_duration, time_ago
from core.ssh_client import SSHClient
from services.fleet import LIGHT_CMD, FleetStatus, health, parse_light
from storage.connections import ConnectionConfigError, ConnectionProfile
from storage.vault import VaultError
from .. import theme
from ..context import AppContext

_COLOR = {"ok": ft.Colors.GREEN, "warn": ft.Colors.AMBER_700, "crit": ft.Colors.RED, "down": ft.Colors.OUTLINE}
_LABEL = {"ok": "Healthy", "warn": "Warning", "crit": "Critical", "down": "Unreachable"}


async def probe(ctx: AppContext, p: ConnectionProfile) -> FleetStatus:
    """Connect on a throwaway client (never prompts: unknown host keys and missing passwords are skipped)."""
    try:
        creds = ctx.conns.credentials(p, ctx.vault)
    except (ConnectionConfigError, VaultError) as e:
        return FleetStatus(error=str(e))
    if p.auth == "password" and not creds.password:
        return FleetStatus(error="No saved password. Connect once from Servers.")

    async def deny(host: str, fp: str, changed) -> bool:
        return False

    tmp = SSHClient(EventBus(), ctx.store.data.known_hosts, deny)
    try:
        await asyncio.wait_for(tmp.connect(creds), 25)
        return parse_light((await tmp.run(LIGHT_CMD, timeout=15)).stdout)
    except HostKeyRejected:
        return FleetStatus(error="Host key not trusted yet. Connect once from Servers.")
    except TakError as e:
        return FleetStatus(error=e.message)
    except asyncio.TimeoutError:
        return FleetStatus(error="Timed out.")
    finally:
        try:
            await tmp.disconnect()
        except Exception:  # noqa: BLE001
            pass


class FleetView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self.busy = False
        self.progress = ft.ProgressBar(visible=False)
        self.list = ft.ListView(expand=True, spacing=8)
        self.control = ft.Container(padding=theme.SPACE, expand=True, content=ft.Column([
            ft.Row([ft.Text("All servers", size=22, weight=ft.FontWeight.W_600, expand=True),
                    ft.IconButton(ft.Icons.REFRESH, tooltip="Check all", width=44, height=44,
                                  on_click=lambda _: self.page.run_task(self.refresh))]),
            ft.Text("A quick read-only check of every saved server. CPU is load average ÷ cores.", size=11, opacity=0.6),
            self.progress, self.list], expand=True, spacing=8))
        self.render()

    async def refresh(self) -> None:
        if self.busy:
            return
        profiles = self.ctx.conns.list()
        if not profiles:
            self.render()
            return
        if not await self.ctx.ensure_unlocked():
            return
        self.busy = True
        self.progress.visible = True
        self.page.update()
        sem = asyncio.Semaphore(4)

        async def one(p: ConnectionProfile) -> None:
            async with sem:
                self.ctx.fleet[p.id] = await probe(self.ctx, p)
            self.render()

        await asyncio.gather(*(one(p) for p in profiles))
        self.busy = False
        self.progress.visible = False
        self.render()

    def render(self) -> None:
        thr = self.ctx._thresholds()
        tiles: list[ft.Control] = []
        for p in self.ctx.conns.list():
            s = self.ctx.fleet.get(p.id)
            h = health(s, thr) if s else "down"
            body: list[ft.Control] = [ft.Row([ft.Icon(ft.Icons.CIRCLE, size=12, color=_COLOR[h]),
                                              ft.Text(p.name, weight=ft.FontWeight.W_600, expand=True, no_wrap=True),
                                              ft.Text(_LABEL[h] if s else "not checked", size=11, opacity=0.8)]),
                                      ft.Text(p.target, size=11, opacity=0.6)]
            if s and s.ok:
                def bar(label, pct, lv):
                    return ft.Row([ft.Text(label, size=11, width=42), ft.ProgressBar(value=min(pct, 100) / 100, expand=True,
                                                                                    color=_COLOR[lv]), ft.Text(f"{pct:.0f}%", size=11, width=40)])
                from services.monitor import level
                body += [bar("CPU", s.cpu_pct, level(min(s.cpu_pct, 100), thr.cpu)), bar("RAM", s.mem_pct, level(s.mem_pct, thr.ram)),
                         bar("Disk", s.disk_pct, level(s.disk_pct, thr.disk)),
                         ft.Text(f"up {human_duration(s.uptime_s)}" + (f" · {s.failed} failed service(s)" if s.failed else "")
                                 + (" · reboot required" if s.reboot else "") + f" · {time_ago(s.taken_at)}", size=10, opacity=0.7)]
            elif s:
                body.append(ft.Text(s.error or "Unreachable.", size=11, color=ft.Colors.ERROR))
            tiles.append(ft.Container(border_radius=theme.RADIUS, padding=theme.SPACE, ink=True,
                                      bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH, on_click=lambda _, p=p: self.page.run_task(self.open, p),
                                      content=ft.Column(body, spacing=4)))
        self.list.controls = tiles or [ft.Container(padding=24, content=ft.Text("Add servers first.", opacity=0.7))]
        try:
            self.page.update()
        except Exception:  # noqa: BLE001
            pass

    async def open(self, p: ConnectionProfile) -> None:
        if await self.ctx.connect(p):
            self.ctx.navigate("overview")


def fleet_page(ctx: AppContext) -> ft.Control:
    v = FleetView(ctx)
    if not ctx.fleet:
        ctx.page.run_task(v.refresh)
    return v.control
