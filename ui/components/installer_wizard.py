"""Shared installer wizard: catalog browser → detail → install → instance manager.

Used by all four Service Installer tools (game servers, self-hosted apps,
mail servers, static sites). Each tool module supplies its CATALOG and
this component renders:

  1. A "Your instances" section at the top — one card per installed
     instance for the current server, with status + start/stop + manage.
  2. A "Browse catalog" section — catalog entries grouped by category,
     searchable, each card showing name + short description + a hardware
     badge (RAM / disk / CPU).
  3. A detail dialog when a catalog entry is tapped — full long
     description, hardware requirements table, ports, license, homepage,
     notes, and an "Install…" button.
  4. The install runs the catalog entry's `install_steps` via the shared
     `run_in_sheet` (live streaming output, stop, rollback). On success,
     an Instance is recorded by InstanceStore and a new tile appears.
  5. An instance manager dialog (open from a tile): live status, start /
     stop / restart / logs / uninstall.

For the Static Site tool, the wizard accepts an extra `deploy_form`
callback so the user supplies the repo URL, branch, domain, and web
server before the install sheet runs.
"""
from __future__ import annotations

import json
import posixpath
import shlex
import time
from typing import Awaitable, Callable, Optional

import flet as ft

from core.errors import TakError
from services.i18n import translate
from services.runner import Step
from services.backups import archive_command
from services.service_installer import (CatalogEntry, ConfigFile, ContentDir,
                                        Instance, InstanceStore,
                                        apply_config_updates, http_probe_cmd,
                                        new_instance_id, parse_properties, substitute)
from ui import theme
from ui.components.common import card, empty_state, status_pill, toast
from ui.components.runsheet import run_in_sheet
from ui.context import AppContext


def _fmt_ram(mb: int) -> str:
    return f"{mb // 1024} GB" if mb >= 1024 else f"{mb} MB"


def _fmt_disk(mb: int) -> str:
    if mb >= 1024:
        return f"{mb / 1024:.0f} GB"
    return f"{mb} MB"


def _hw_badge(entry: CatalogEntry) -> str:
    """Compact 'RAM · Disk · CPU' string for a catalog card."""
    return f"RAM {_fmt_ram(entry.ram_mb)} · Disk {_fmt_disk(entry.disk_mb)} · CPU {entry.cpu_cores:g}"


def _icon(name, **kw) -> ft.Icon:
    """Build an ft.Icon from a catalog entry's icon, which is stored as a
    STRING name (e.g. 'GRID_GOLDENRATIO', 'GRASS').

    Flet 1.x's ft.Icon requires the ft.Icons ENUM member. Passing the raw
    string does NOT raise — it renders a giant gray blank block that expands
    to fill its parent. That was the actual "gray blank oversized element"
    bug: every catalog tile's icon, the detail-dialog body's header icon,
    and the instance-card icon were all string icons, so each rendered as a
    huge gray rectangle swallowing the rest of the card/dialog (confirmed by
    rendering ft.Icon('GRID_GOLDENRATIO') vs ft.Icon(ft.Icons.GRID_GOLDENRATIO)
    — only the enum renders; the string fills the screen with gray).

    Resolve the name to the enum, falling back to APPS for empty/unknown
    names. Enums passed through unchanged (the wizard's own `icon` arg).
    """
    if not name:
        ic = ft.Icons.APPS
    elif isinstance(name, str):
        ic = getattr(ft.Icons, name, ft.Icons.APPS)
    else:                                   # already an Icons enum member
        ic = name
    return ft.Icon(ic, **kw)


class InstallerWizard:
    """Reusable catalog browser + installer + instance manager."""

    def __init__(
        self,
        ctx: AppContext,
        tool_id: str,                         # "game_servers" | "selfhosted" | "mail" | "static_sites"
        title: str,
        catalog: list[CatalogEntry],
        module,                               # the tool module (for by_id / categories)
        icon: str = ft.Icons.APPS,
        # Optional: a function that builds extra form fields to show in the
        # install dialog (e.g. repo URL for static sites) and returns a dict
        # of overrides to merge into the Instance config. Receives the
        # wizard's `_t` (translate) so form labels follow the user's language.
        deploy_form: Optional[Callable[[CatalogEntry, list[ft.Control], Callable[[str], str]], Callable[[], Optional[dict]]]] = None,
        # Optional: a function that returns the install steps for a catalog
        # entry, given the form data. Used by static sites to build the
        # pipeline from the user's repo URL + domain.
        build_steps: Optional[Callable[[CatalogEntry, dict], list[Step]]] = None,
    ) -> None:
        self.ctx, self.page = ctx, ctx.page
        self.tool_id = tool_id
        self.title = title
        self.catalog = catalog
        self.module = module
        self.icon = icon
        self._deploy_form = deploy_form
        self._build_steps = build_steps
        self._lang = ctx.store.data.language
        self._t = lambda s: translate(s, self._lang)  # noqa: E731
        self._t = self._t
        self.store = InstanceStore()
        # NOTE: no expand=True on the search field. In the Column below, a
        # TextField with expand=True expands along the Column's MAIN axis
        # (vertical) -> a tall search box eating half the screen and leaving
        # a big white gap above the catalog. A TextField already fills the
        # Column's cross-axis (full width) without expand; leave it single-
        # line and let the body ListView take all remaining vertical space.
        self.search = ft.TextField(
            label=self._t("Search"), prefix_icon=ft.Icons.SEARCH,
            on_change=lambda _: self.render(),
            border_radius=theme.RADIUS_MD,
        )
        # Page structure matches the proven packages.py / snippets.py layout:
        #   Container(expand=True) > Column(expand=True) > [header, search, ListView(expand=True)]
        # The body ListView is the *bounded* scroll container. (Previously the
        # body was a Column(expand=True) nested inside the top-level ListView,
        # which gave it unbounded height — the empty_state(expand=True) inside
        # then expanded to fill a giant gray box, the "gray blank oversized
        # element" bug. Putting the ListView inside a bounded Column fixes it.)
        self.body = ft.ListView(spacing=theme.SPACE, expand=True, padding=0)
        self.control = ft.Container(
            padding=theme.SPACE, expand=True,
            content=ft.Column([
                ft.Row([
                    ft.Text(self.title, size=22, weight=ft.FontWeight.W_600, expand=True),
                    ft.IconButton(ft.Icons.REFRESH, width=44, height=44,
                                  tooltip=self._t("Refresh"),
                                  on_click=lambda _: self.page.run_task(self.load)),
                ], scroll=ft.ScrollMode.AUTO),
                self.search,
                self.body,
            ], expand=True, spacing=theme.SPACE),
        )

    # ---- lifecycle ----
    @property
    def cid(self) -> str:
        return self.ctx.active.id if self.ctx.active else ""

    def _instances(self) -> list[Instance]:
        return self.store.for_tool_and_connection(self.tool_id, self.cid)

    async def load(self) -> None:
        """Refresh statuses of all instances on the current server."""
        if self.ctx.ssh.status.value != "connected":
            self.render()
            return
        for inst in self._instances():
            entry = self.module.by_id(inst.catalog_id)
            if entry and entry.status_cmd:
                cmd = substitute(entry.status_cmd, inst)
                try:
                    r = await self.ctx.safe_run(cmd, timeout=8,
                                               sudo=("systemctl" in cmd or "docker" in cmd))
                    inst._status = (r.stdout or r.stderr).strip()[:80]  # type: ignore[attr-defined]
                except Exception:  # noqa: BLE001
                    inst._status = ""  # type: ignore[attr-defined]
            # v1.7: HTTP health probe for web apps (http_probe set on the entry).
            if entry and entry.http_probe and inst.ports:
                try:
                    r = await self.ctx.safe_run(http_probe_cmd(inst.ports[0]), timeout=8)
                    code = (r.stdout or "").strip().strip("'")
                    inst._http = code or "000"  # type: ignore[attr-defined]
                except Exception:  # noqa: BLE001
                    inst._http = ""  # type: ignore[attr-defined]
        self.render()

    # ---- rendering ----
    def render(self) -> None:
        cols: list[ft.Control] = []
        if self.ctx.ssh.status.value != "connected":
            cols.append(empty_state(
                self.icon, self._t("Not connected."),
                self._t("Connect to a server to install and manage {tool}.").format(tool=self.title),
            ))
            self.body.controls = cols
            self._safe_update()
            return

        # 1. Your instances section
        insts = self._instances()
        if insts:
            cols.append(ft.Text(self._t("Your instances ({n})").format(n=len(insts)),
                                size=16, weight=ft.FontWeight.W_600))
            cols.append(self._bulk_bar(insts))
            for inst in insts:
                cols.append(self._instance_card(inst))
        else:
            # Compact hint (NOT the full empty_state — that has expand=True
            # baked in and would balloon to fill the viewport, pushing the
            # catalog below it off-screen). A small muted line is enough
            # since the catalog is the main content right underneath.
            cols.append(ft.Container(
                padding=ft.Padding.symmetric(horizontal=theme.SPACE_SM, vertical=theme.SPACE_SM),
                content=ft.Row([
                    _icon(self.icon, size=18, opacity=0.5,
                            color=ft.Colors.ON_SURFACE_VARIANT),
                    ft.Text(self._t("Nothing installed yet — pick from the catalog below."),
                            size=12, opacity=0.7, expand=True),
                ], spacing=8),
            ))

        # 2. Catalog section
        cols.append(ft.Container(height=4))
        cols.append(ft.Text(self._t("Browse catalog ({n})").format(n=len(self.catalog)),
                            size=16, weight=ft.FontWeight.W_600))
        q = (self.search.value or "").strip().lower()
        # Group by category, preserving catalog order.
        from collections import OrderedDict
        groups: "OrderedDict[str, list[CatalogEntry]]" = OrderedDict()
        for e in self.catalog:
            if q and q not in e.name.lower() and q not in e.description.lower() \
                    and q not in e.category.lower() and q not in e.id.lower():
                continue
            groups.setdefault(e.category, []).append(e)
        if not groups:
            cols.append(ft.Text(self._t("No matches."), opacity=0.7))
        for cat, entries in groups.items():
            cols.append(ft.Text(cat, size=13, weight=ft.FontWeight.W_600, opacity=0.7))
            cols.extend(self._catalog_rows(entries))
        self.body.controls = cols
        self._safe_update()

    def _safe_update(self) -> None:
        try:
            self.page.update()
        except Exception:  # noqa: BLE001
            pass

    def _tile(self, e: CatalogEntry) -> ft.Control:
        """One full-width catalog card — a direct ListView child.

        Proven pattern (packages.py:266, connections.py:133): a Container
        with NO expand and NO width fills the ListView's cross-axis (width)
        and sizes to its content's natural height. expand=True is used ONLY
        on the inner name/description Column (horizontal fill inside a
        bounded-width Row) — NEVER on the card itself.

        Putting expand=True on a DIRECT ListView child makes it expand into
        the ListView's unbounded scroll axis: the card balloons to ~320px
        tall and its content fails to paint — the solid gray blank block
        visible in the screenshot. Same root cause as the detail-dialog bug
        (a scrollable nested in a scrollable gets unbounded height).

        This is a single-column list (one card per row) — deliberately NOT a
        2-column grid. GridView and Row(wrap=True) both failed (both inherit
        ScrollableControl and collapse/balloon when nested in the ListView),
        and a 2-col Row of expand=True tiles balloons the tiles too. A flat
        list of full-width cards is the one pattern already proven in this
        app, so it is the one used here.
        """
        return ft.Container(
            border_radius=theme.RADIUS,
            padding=theme.SPACE,
            ink=True,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            on_click=lambda _, e=e: self._open_detail(e),
            content=ft.Row([
                _icon(e.icon, size=28, color=ft.Colors.PRIMARY),
                ft.Column([
                    ft.Text(e.name, weight=ft.FontWeight.W_600, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(e.description, size=11, opacity=0.7, max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS),
                ], spacing=2, expand=True),
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                    border_radius=theme.RADIUS_PILL,
                    bgcolor=ft.Colors.SECONDARY_CONTAINER,
                    content=ft.Text(_hw_badge(e), size=10, weight=ft.FontWeight.W_500,
                                    color=ft.Colors.ON_SECONDARY_CONTAINER),
                ),
            ], spacing=10),
        )

    def _catalog_rows(self, entries: list[CatalogEntry]) -> list[ft.Control]:
        """Catalog tiles as full-width cards, one per row (direct ListView
        children). See _tile for why this is a flat list, not a grid."""
        return [self._tile(e) for e in entries]

    def _instance_card(self, inst: Instance) -> ft.Control:
        entry = self.module.by_id(inst.catalog_id)
        status = getattr(inst, "_status", "") or ""
        running = False
        if status:
            low = status.lower()
            running = ("active" in low and "inactive" not in low) or low.startswith("up ") or low == "true"
        name = inst.name or (entry.name if entry else inst.catalog_id)
        # The status pill color depends on the live status.
        pill = status_pill(self._t("Running") if running else self._t("Stopped") if status else self._t("Unknown"),
                           state="ok" if running else ("muted" if not status else "warning"))
        body = ft.Column([
            ft.Row([
                _icon(entry.icon if entry else None, color=ft.Colors.PRIMARY, size=22),
                ft.Column([
                    ft.Text(name, weight=ft.FontWeight.W_600, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(inst.install_path, size=11, opacity=0.7,
                            font_family="monospace", max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                ], spacing=0, expand=True),
                pill,
            ], spacing=8),
            ft.Row([
                ft.IconButton(ft.Icons.TUNE, width=36, height=36,
                              tooltip=self._t("Manage"),
                              on_click=lambda _, i=inst: self._open_manage(i)),
                ft.IconButton(ft.Icons.PLAY_ARROW, width=36, height=36,
                              tooltip=self._t("Start"),
                              on_click=lambda _, i=inst: self.page.run_task(self._toggle, i, True)),
                ft.IconButton(ft.Icons.STOP, width=36, height=36,
                              tooltip=self._t("Stop"),
                              on_click=lambda _, i=inst: self.page.run_task(self._toggle, i, False)),
                ft.IconButton(ft.Icons.RESTART_ALT, width=36, height=36,
                              tooltip=self._t("Restart"),
                              on_click=lambda _, i=inst: self.page.run_task(self._restart, i)),
                ft.IconButton(ft.Icons.ARTICLE, width=36, height=36,
                              tooltip=self._t("Logs"),
                              on_click=lambda _, i=inst: self._show_logs(i)),
                ft.IconButton(ft.Icons.DELETE_FOREVER, width=36, height=36,
                              tooltip=self._t("Uninstall"),
                              on_click=lambda _, i=inst: self.page.run_task(self._uninstall, i)),
            ], spacing=0, wrap=True),
        ], spacing=6)
        return card(body, padding=theme.SPACE)

    # ---- v1.7 bulk operations across all instances on this server ----
    def _bulk_bar(self, insts: list[Instance]) -> ft.Control:
        _t = self._t
        return ft.Row([
            ft.TextButton(_t("Restart all"), icon=ft.Icons.RESTART_ALT,
                          on_click=lambda _: self.page.run_task(self._bulk, "restart", insts)),
            ft.TextButton(_t("Stop all"), icon=ft.Icons.STOP_CIRCLE_OUTLINED,
                          on_click=lambda _: self.page.run_task(self._bulk, "stop", insts)),
            ft.TextButton(_t("Update all"), icon=ft.Icons.DOWNLOAD,
                          on_click=lambda _: self.page.run_task(self._bulk, "update", insts)),
            ft.TextButton(_t("Back up all"), icon=ft.Icons.BACKUP,
                          on_click=lambda _: self.page.run_task(self._bulk, "backup", insts)),
        ], spacing=4, wrap=True)

    def _bulk_steps(self, kind: str, insts: list[Instance]) -> list[Step]:
        """Build the runsheet steps for a bulk action over `insts`."""
        steps: list[Step] = []
        for inst in insts:
            entry = self.module.by_id(inst.catalog_id)
            if not entry:
                continue
            if kind == "stop" and entry.stop_cmd:
                steps.append(Step(f"Stop {inst.name}", substitute(entry.stop_cmd, inst), sudo=True))
            elif kind == "restart":
                if entry.stop_cmd:
                    steps.append(Step(f"Stop {inst.name}", substitute(entry.stop_cmd, inst),
                                     sudo=True, ignore_failure=True))
                if entry.start_cmd:
                    steps.append(Step(f"Start {inst.name}", substitute(entry.start_cmd, inst), sudo=True))
            elif kind == "update":
                # Re-running install_steps is idempotent for Docker entries
                # (docker rm -f + run pulls the latest image, same volumes/env).
                for s in entry.install_steps:
                    steps.append(Step(f"{inst.name}: {s.name}", substitute(s.cmd, inst),
                                      sudo=s.sudo, ignore_failure=s.ignore_failure))
            elif kind == "backup":
                home = self.ctx.ssh.home if self.ctx.ssh.status.value == "connected" else "/root"
                dest = posixpath.join(home, "takvps-backups")
                try:
                    cmd, _p = archive_command(inst.install_path, dest, inst.name, time.time(), [])
                    steps.append(Step(f"Backup {inst.name}", cmd, sudo=True))
                except ValueError:
                    pass  # invalid path — skip this instance
        return steps

    async def _bulk(self, kind: str, insts: list[Instance]) -> None:
        _t = self._t
        steps = self._bulk_steps(kind, insts)
        if not steps:
            toast(self.page, _t("Nothing to do for these instances."))
            return
        names = {"restart": _t("Restart all"), "stop": _t("Stop all"),
                 "update": _t("Update all"), "backup": _t("Back up all")}[kind]
        body = _t("{n} instance(s): {list}").format(
            n=len(insts), list=", ".join(i.name for i in insts)[:300])
        if not await self.ctx.ask_yes_no(f"{names}?", body, names):
            return
        rep = await run_in_sheet(self.ctx, names, steps,
                                 {"kind": f"bulk-{kind}", "risk": "writes"})
        if rep and rep.ok:
            toast(self.page, _t("Done."))
        await self.load()

    # ---- detail dialog ----
    def _open_detail(self, entry: CatalogEntry) -> None:
        _t = self._t
        # Build the hardware requirements table.
        hw_table = ft.Column([
            ft.Row([ft.Text(_t("RAM (min)"), size=12, opacity=0.7, expand=True),
                    ft.Text(_fmt_ram(entry.ram_mb), size=12, weight=ft.FontWeight.W_600)]),
            ft.Row([ft.Text(_t("Disk (min)"), size=12, opacity=0.7, expand=True),
                    ft.Text(_fmt_disk(entry.disk_mb), size=12, weight=ft.FontWeight.W_600)]),
            ft.Row([ft.Text(_t("CPU (min)"), size=12, opacity=0.7, expand=True),
                    ft.Text(f"{entry.cpu_cores:g} " + _t("cores"), size=12, weight=ft.FontWeight.W_600)]),
            ft.Row([ft.Text(_t("Install method"), size=12, opacity=0.7, expand=True),
                    ft.Text(entry.install_method, size=12, weight=ft.FontWeight.W_600)]),
        ], spacing=4)
        # Ports
        ports_col: list[ft.Control] = []
        if entry.ports:
            ports_col.append(ft.Text(_t("Network ports"), size=12, weight=ft.FontWeight.W_600, opacity=0.7))
            for spec, purpose in entry.port_notes.items():
                ports_col.append(ft.Row([
                    ft.Container(padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                 border_radius=theme.RADIUS_PILL,
                                 bgcolor=ft.Colors.SECONDARY_CONTAINER,
                                 content=ft.Text(spec, size=10, weight=ft.FontWeight.W_600,
                                                 font_family="monospace",
                                                 color=ft.Colors.ON_SECONDARY_CONTAINER)),
                    ft.Text(purpose, size=11, expand=True, opacity=0.8),
                ], spacing=6))
            if not entry.port_notes:
                ports_col.append(ft.Text(", ".join(str(p) for p in entry.ports), size=11, opacity=0.8,
                                         font_family="monospace"))
        else:
            ports_col.append(ft.Text(_t("No inbound ports (daemon only)."), size=11, opacity=0.7))
        # Form fields (only for static sites deploy)
        form_fields: list[ft.Control] = []
        form_collector: Optional[Callable[[], Optional[dict]]] = None
        if self._deploy_form is not None:
            form_collector = self._deploy_form(entry, form_fields, self._t)
        # Install button
        install_btn = ft.FilledButton(_t("Install…"), icon=ft.Icons.DOWNLOAD,
                                      on_click=lambda _: self._begin_install(entry, form_collector))

        body = ft.Column([
            ft.Row([
                _icon(entry.icon, size=32, color=ft.Colors.PRIMARY),
                ft.Text(entry.name, size=18, weight=ft.FontWeight.W_700, expand=True),
            ], spacing=10),
            ft.Text(entry.long_description, size=12, selectable=True),
            ft.Container(height=4),
            card(hw_table, padding=theme.SPACE_SM),
            ft.Container(height=4),
            ft.Column(ports_col, spacing=4),
            ft.Container(height=4),
            ft.Row([
                ft.TextButton(entry.license, icon=ft.Icons.GAVEL, on_click=lambda _: self.ctx.open_url(entry.homepage) if entry.homepage else None)
                if entry.homepage else ft.Text(entry.license, size=11, opacity=0.7),
                ft.TextButton(_t("Homepage"), icon=ft.Icons.OPEN_IN_NEW,
                              on_click=lambda _: self.page.run_task(self.ctx.open_url, entry.homepage))
                if entry.homepage else ft.Container(),
            ], spacing=8),
            *form_fields,
            ft.Container(height=4),
            ft.Text(entry.notes, size=11, selectable=True, color=ft.Colors.ON_SURFACE_VARIANT)
            if entry.notes else ft.Container(),
        ], spacing=8, tight=True)
        # Do NOT add `scroll=` to this Column. The AlertDialog below is
        # scrollable=True, so its content slot is a SingleChildScrollView
        # that gives this Column UNBOUNDED height. A Column(scroll=AUTO)
        # inside an unbounded-height parent cannot determine its viewport and
        # renders as a tall empty gray box — the "gray blank oversized
        # element" in the detail dialog (the screenshot showed the title
        # "Mindustry" + Close/Install buttons rendered fine, but the body —
        # long description, hardware table, ports, notes — was a solid
        # ~1100px gray rectangle). Let the dialog itself scroll the content.

        dlg = ft.AlertDialog(
            title=ft.Text(entry.name, size=16, weight=ft.FontWeight.W_600),
            modal=True, scrollable=True,
            content=ft.Container(width=min(420, (self.page.width or 400) - 32), content=body),
            actions=[
                ft.TextButton(_t("Close"), on_click=lambda _: self.page.pop_dialog()),
                install_btn,
            ],
        )
        self.page.show_dialog(dlg)

    # ---- install ----
    def _begin_install(self, entry: CatalogEntry, form_collector: Optional[Callable[[], Optional[dict]]]) -> None:
        _t = self._t
        form_data: dict = {}
        if form_collector is not None:
            data = form_collector()
            if data is None:
                return   # validation failed; the form already showed a toast
            form_data = data
        # Build the instance name. For most tools: catalog name + short ts.
        # For static sites: the domain (from the form).
        if self.tool_id == "static_sites":
            name = form_data.get("name") or form_data.get("domain", "site")
        else:
            name = entry.name
        self.page.pop_dialog()
        self.page.run_task(self._install, entry, name, form_data)

    async def _install(self, entry: CatalogEntry, name: str, form_data: dict) -> None:
        _t = self._t
        # Build steps: either from build_steps (static sites) or from the catalog entry directly.
        if self._build_steps is not None:
            steps = self._build_steps(entry, form_data)
        else:
            steps = list(entry.install_steps)
        if not steps:
            toast(self.page, _t("No install plan for this entry."), error=True)
            return
        # Auto port fallback: if the entry opts in (port_fallback=True) and
        # its default port is already in use on the server, walk default+1
        # .. default+60 and use the first free TCP port. {port} in the steps
        # is substituted with the chosen port so the config write, firewall
        # and (for Docker) port mapping all agree. If port_fallback is off,
        # {port} resolves to the declared default (so catalog authors can use
        # {port} everywhere without opting into fallback).
        chosen_port = await self._pick_port(entry)
        port_str = str(chosen_port) if chosen_port else ""
        if port_str:
            steps = [Step(s.name, s.cmd.replace("{port}", port_str),
                          sudo=s.sudo, ignore_failure=s.ignore_failure, stdin=s.stdin)
                     for s in steps]
        # Pre-create the Instance so the install path is known to substitute()
        # in the lifecycle commands later. The install_path follows the
        # convention used by the catalog helpers (/opt/takvps-<tool>/<id>).
        inst_id = new_instance_id(entry.id)
        # Figure out install_path from the catalog conventions.
        from services import game_servers, selfhosted as selfhosted_mod, mail_server, static_sites
        if self.tool_id == "game_servers":
            install_path = f"{game_servers.ROOT}/{entry.id}"
        elif self.tool_id == "selfhosted":
            install_path = f"{selfhosted_mod.ROOT}/{entry.id}"
        elif self.tool_id == "mail":
            install_path = f"{mail_server.ROOT}/{entry.id}"
        elif self.tool_id == "static_sites":
            install_path = f"{static_sites.ROOT}/{form_data.get('name', entry.id)}"
        else:
            install_path = f"/opt/takvps-{self.tool_id}/{entry.id}"
        inst_ports = [chosen_port] if chosen_port else list(entry.ports)
        inst = Instance(
            id=inst_id, catalog_id=entry.id, tool=self.tool_id, name=name,
            install_path=install_path, ports=inst_ports,
            created_at=str(int(__import__("time").time())),
            config=form_data, connection_id=self.cid,
        )
        # Run the install via the shared runsheet (live streaming output).
        meta = {"kind": self.tool_id, "id": inst_id, "name": name,
                "command": f"install {entry.id}", "risk": "writes"}
        rep = await run_in_sheet(self.ctx, _t("Install {name}").format(name=entry.name),
                                 steps, meta)
        if rep is None or not rep.ok:
            toast(self.page, _t("Install did not complete."), error=True)
            return
        # Save the instance so it appears as a tile.
        self.store.add(inst)
        toast(self.page, _t("Installed: {name}").format(name=name))
        await self.load()

    # ---- instance management ----
    async def _toggle(self, inst: Instance, up: bool) -> None:
        _t = self._t
        entry = self.module.by_id(inst.catalog_id)
        if not entry:
            return
        cmd = substitute(entry.start_cmd if up else entry.stop_cmd, inst)
        if not await self.ctx.safe_confirm(
                _t("Start {name}").format(name=inst.name) if up else _t("Stop {name}").format(name=inst.name),
                _t("Run: {cmd}").format(cmd=cmd)):
            return
        try:
            await self.ctx.run_privileged(cmd, timeout=20, log_as=f"{'start' if up else 'stop'} {inst.name}")
            toast(self.page, _t("Started.") if up else _t("Stopped."))
        except TakError as e:
            toast(self.page, e.message, error=True)
        await self.load()

    async def _restart(self, inst: Instance) -> None:
        await self._toggle(inst, False)
        await self._toggle(inst, True)

    def _show_logs(self, inst: Instance) -> None:
        _t = self._t
        entry = self.module.by_id(inst.catalog_id)
        if not entry or not entry.logs_cmd:
            toast(self.page, _t("No logs command for this entry."), error=True)
            return
        cmd = substitute(entry.logs_cmd, inst)
        self.page.run_task(self._fetch_logs, inst, cmd)

    async def _fetch_logs(self, inst: Instance, cmd: str) -> None:
        _t = self._t
        try:
            r = await self.ctx.safe_run(cmd, timeout=15,
                                        sudo=("journalctl" in cmd or "docker" in cmd))
            text = (r.stdout or r.stderr or "(empty)").strip()[:4000]
        except Exception as e:  # noqa: BLE001
            text = str(e)
        dlg = ft.AlertDialog(
            title=ft.Text(inst.name, size=14, weight=ft.FontWeight.W_600),
            modal=True, scrollable=True,
            content=ft.Container(
                width=min(520, (self.page.width or 400) - 32), height=420,
                padding=theme.SPACE_SM,
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                border_radius=theme.RADIUS_MD,
                content=ft.ListView(
                    [ft.Text(text, font_family="monospace", size=11, selectable=True)],
                    expand=True, auto_scroll=True,
                ),
            ),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: self.page.pop_dialog())],
        )
        self.page.show_dialog(dlg)

    async def _uninstall(self, inst: Instance) -> None:
        _t = self._t
        entry = self.module.by_id(inst.catalog_id)
        if not entry:
            return
        # Build an uninstall command: stop the service + remove files.
        stop = substitute(entry.stop_cmd, inst) if entry.stop_cmd else ""
        rm = f"rm -rf {shlex.quote(inst.install_path)}"
        full = f"{stop} && {rm}" if stop else rm
        if not await self.ctx.ask_typed(
                _t("Uninstall {name}?").format(name=inst.name),
                _t("This will stop the service and remove {path}.\n\nRun: {cmd}").format(
                    path=inst.install_path, cmd=full[:300]),
                "UNINSTALL"):
            return
        try:
            await self.ctx.run_privileged(full, timeout=60, log_as=f"uninstall {inst.name}")
        except TakError as e:
            toast(self.page, e.message, error=True)
            return
        self.store.remove(inst.id)
        toast(self.page, _t("Uninstalled: {name}").format(name=inst.name))
        await self.load()

    # ---- port fallback ----
    async def _pick_port(self, entry: CatalogEntry) -> int:
        """Return the port to bind. If entry.port_fallback is False (or the
        entry has no ports), return the declared default (or 0). Otherwise
        probe default..default+60 on the server with `ss` and return the
        first free TCP port. Unknown output / `ss` missing is treated as
        FREE so a missing tool never blocks an install."""
        default = entry.ports[0] if entry.ports else 0
        if not default or not entry.port_fallback:
            return default
        _t = self._t
        for offset in range(0, 61):
            p = default + offset
            try:
                r = await self.ctx.safe_run(
                    "ss -tulnH 2>/dev/null | awk '{print $4}' | grep -qE '[:.]%d$' && echo BUSY || echo FREE" % p,
                    timeout=8)
                out = (r.stdout or "").strip()
            except Exception:  # noqa: BLE001
                out = "FREE"
            if "BUSY" not in out:
                if p != default:
                    toast(self.page, _t("Default port {d} is busy — using {p} instead.").format(d=default, p=p))
                return p
        toast(self.page, _t("Could not find a free port near {d}; using the default.").format(d=default))
        return default

    # ---- instance manager dialog (Status / Config / Content) ----
    def _open_manage(self, inst: Instance) -> None:
        """Open a scrollable manager dialog for an installed instance.

        The dialog is a single ListView with three labelled sections (Flet
        1.x replaced ``ft.Tab(text=, content=)`` with a TabBar+TabBarView+
        TabController combo that is fiddly to wire and — like any control
        nested in a scrollable — prone to the unbounded-height gray-block
        bug. A flat ListView of sections is the same pattern the catalog
        already uses, so it renders reliably).

        Status  — port, install path, live status, start/stop/restart/logs.
        Config  — a form for the entry's declared ConfigFile fields (server
                  name, gamemode, max players, PvP, ...) plus an "Open in
                  editor" button for the raw file. Saves rewrite the file
                  and restart the service.
        Content — for each ContentDir (mods / maps / plugins / resource
                  packs / saves): list installed files, add from URL, delete.
        Entries without config_tabs/content_dirs still get Status + raw
        "Open in editor" buttons for any config_files paths.
        """
        _t = self._t
        entry = self.module.by_id(inst.catalog_id)
        if not entry:
            toast(self.page, _t("Catalog entry not found."), error=True)
            return
        items: list[ft.Control] = []
        items.append(ft.Text(_t("Status"), size=15, weight=ft.FontWeight.W_700))
        items.extend(self._status_items(inst, entry))
        if entry.config_tabs or entry.config_files:
            items.append(ft.Container(height=6))
            items.append(ft.Text(_t("Config"), size=15, weight=ft.FontWeight.W_700))
            items.extend(self._config_items(inst, entry))
        if entry.content_dirs:
            items.append(ft.Container(height=6))
            items.append(ft.Text(_t("Content"), size=15, weight=ft.FontWeight.W_700))
            items.extend(self._content_items(inst, entry))
        dlg = ft.AlertDialog(
            title=ft.Text(inst.name, size=16, weight=ft.FontWeight.W_600),
            modal=True, scrollable=False,
            content=ft.Container(
                width=min(560, (self.page.width or 400) - 32),
                height=min(620, (getattr(self.page, "height", None) or 600) - 240),
                content=ft.ListView(items, expand=True, spacing=10, padding=theme.SPACE_SM),
            ),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: self.page.pop_dialog())],
        )
        self.page.show_dialog(dlg)
        # Populate form values + content lists asynchronously (the dialog
        # already renders with defaults / empty lists; these fill them in).
        if entry.config_tabs or entry.config_files:
            self.page.run_task(self._load_config_values, inst, entry)
        if entry.content_dirs:
            self.page.run_task(self._load_content_lists, inst, entry)

    def _status_items(self, inst: Instance, entry: CatalogEntry) -> list[ft.Control]:
        _t = self._t
        status = getattr(inst, "_status", "") or ""
        pill = status_pill(status or "unknown")
        port_row = (", ".join(str(p) for p in inst.ports) if inst.ports
                    else _t("(no port)"))
        items: list[ft.Control] = [
            ft.Row([ft.Text(_t("State"), size=12, opacity=0.7, expand=True), pill], spacing=8),
            ft.Row([ft.Text(_t("Port"), size=12, opacity=0.7, expand=True),
                    ft.Text(port_row, size=12, weight=ft.FontWeight.W_600, font_family="monospace")]),
        ]
        # v1.7: HTTP health probe row for web apps (set via entry.http_probe).
        if entry.http_probe and inst.ports:
            items.append(self._http_row(getattr(inst, "_http", "") or ""))
        items += [
            ft.Row([ft.Text(_t("Install path"), size=12, opacity=0.7, expand=True),
                    ft.Text(inst.install_path, size=11, font_family="monospace",
                            overflow=ft.TextOverflow.ELLIPSIS, max_lines=1, expand=True)],
                   spacing=8),
            ft.Container(height=4),
            ft.Row([
                ft.IconButton(ft.Icons.PLAY_ARROW, width=40, height=40, tooltip=_t("Start"),
                              on_click=lambda _, i=inst: self.page.run_task(self._toggle, i, True)),
                ft.IconButton(ft.Icons.STOP, width=40, height=40, tooltip=_t("Stop"),
                              on_click=lambda _, i=inst: self.page.run_task(self._toggle, i, False)),
                ft.IconButton(ft.Icons.RESTART_ALT, width=40, height=40, tooltip=_t("Restart"),
                              on_click=lambda _, i=inst: self.page.run_task(self._restart, i)),
                ft.IconButton(ft.Icons.ARTICLE, width=40, height=40, tooltip=_t("Logs"),
                              on_click=lambda _, i=inst: self._show_logs(i)),
            ], spacing=4, wrap=True),
        ]
        return items

    def _http_row(self, code: str) -> ft.Control:
        """Colored 'HTTP health' row: green 2xx, amber 3xx/4xx, red 5xx/000, grey unknown."""
        _t = self._t
        col = ft.Colors.GREY
        label = code or "—"
        if code == "000":
            col, label = ft.Colors.RED, _t("no response")
        elif code.isdigit():
            n = int(code)
            col = (ft.Colors.GREEN if 200 <= n < 300 else
                   ft.Colors.AMBER if 300 <= n < 500 else ft.Colors.RED)
        return ft.Row([ft.Text(_t("HTTP health"), size=12, opacity=0.7, expand=True),
                       ft.Text(label, size=12, weight=ft.FontWeight.W_600, color=col,
                               font_family="monospace")], spacing=8)

    # ---- Config section ----
    def _config_items(self, inst: Instance, entry: CatalogEntry) -> list[ft.Control]:
        _t = self._t
        items: list[ft.Control] = []
        # field controls keyed by (config_file index, field key) for load/save.
        self._cfg_fields: dict = {}
        for cf_idx, cf in enumerate(entry.config_tabs):
            items.append(ft.Text(cf.label, size=14, weight=ft.FontWeight.W_600))
            if cf.format == "raw" or not cf.fields:
                items.append(ft.Text(_t("Open the file in the editor to change it directly."),
                                     size=11, opacity=0.7))
            else:
                for f in cf.fields:
                    ctrl = self._make_field_ctrl(f)
                    self._cfg_fields[(cf_idx, f.key)] = ctrl
                    items.append(ctrl)
            items.append(ft.Row([
                ft.TextButton(_t("Open in editor"), icon=ft.Icons.EDIT_NOTE,
                              on_click=lambda _, p=self._config_path(inst, cf): self._open_in_editor(p)),
                ft.FilledButton(_t("Save & restart"), icon=ft.Icons.SAVE,
                                on_click=lambda _, i=inst, e=entry, cfi=cf_idx:
                                    self.page.run_task(self._save_config, i, e, cfi)),
            ], spacing=8))
            items.append(ft.Container(height=2))
        # Raw config_files paths: editor-only buttons (backward compat).
        for p in entry.config_files:
            items.append(ft.TextButton(self._short_path(p), icon=ft.Icons.EDIT_NOTE,
                                       on_click=lambda _, pp=p: self._open_in_editor(pp)))
        return items

    def _make_field_ctrl(self, f) -> ft.Control:
        if f.kind == "bool":
            return ft.Switch(label=f.label, value=str(f.default).lower() in ("true", "1", "yes"),
                             label_position=ft.LabelPosition.RIGHT)
        if f.kind == "select":
            return ft.Dropdown(label=f.label,
                               options=[ft.dropdown.Option(o) for o in f.options],
                               value=f.default, dense=True)
        if f.kind == "int":
            return ft.TextField(label=f.label, value=str(f.default),
                                keyboard_type=ft.KeyboardType.NUMBER, dense=True,
                                border_radius=theme.RADIUS_MD)
        if f.kind == "password":
            return ft.TextField(label=f.label, value=str(f.default), password=True,
                                can_reveal_password=True, dense=True,
                                border_radius=theme.RADIUS_MD)
        return ft.TextField(label=f.label, value=str(f.default), dense=True,
                            border_radius=theme.RADIUS_MD)

    def _config_path(self, inst: Instance, cf: ConfigFile) -> str:
        return cf.path if cf.path.startswith("/") else f"{inst.install_path.rstrip('/')}/{cf.path}"

    def _content_path(self, inst: Instance, cd: ContentDir) -> str:
        return cd.path if cd.path.startswith("/") else f"{inst.install_path.rstrip('/')}/{cd.path}"

    def _short_path(self, p: str) -> str:
        return p if len(p) <= 48 else "…" + p[-47:]

    def _open_in_editor(self, path: str) -> None:
        opener = getattr(self.ctx, "open_editor", None)
        if callable(opener):
            opener(path)
        else:
            toast(self.page, self._t("Open {p} in the Files tool.").format(p=path))

    async def _load_config_values(self, inst: Instance, entry: CatalogEntry) -> None:
        """Read each config file and fill the form fields with current values."""
        for cf_idx, cf in enumerate(entry.config_tabs):
            if cf.format == "raw" or not cf.fields:
                continue
            path = self._config_path(inst, cf)
            try:
                data = await self.ctx.ssh.read_file(path)
                text = data.decode("utf-8", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
            except Exception:  # noqa: BLE001  -- file not created yet
                continue
            if cf.format == "json":
                try:
                    values = json.loads(text) if text.strip() else {}
                except json.JSONDecodeError:
                    values = {}
            else:
                values = parse_properties(text)
            for f in cf.fields:
                ctrl = self._cfg_fields.get((cf_idx, f.key))
                if ctrl is None or f.key not in values:
                    continue
                val = str(values[f.key])
                if f.kind == "bool":
                    ctrl.value = val.lower() in ("true", "1", "yes")
                else:
                    ctrl.value = val
        self._safe_update()

    async def _save_config(self, inst: Instance, entry: CatalogEntry, cf_idx: int) -> None:
        _t = self._t
        cf = entry.config_tabs[cf_idx]
        if cf.format == "raw" or not cf.fields:
            toast(self.page, _t("Use 'Open in editor' for this file."), error=True)
            return
        path = self._config_path(inst, cf)
        updates: dict[str, str] = {}
        for f in cf.fields:
            ctrl = self._cfg_fields.get((cf_idx, f.key))
            if ctrl is None:
                continue
            v = ctrl.value
            if f.kind == "bool":
                updates[f.key] = "true" if v else "false"
            elif v is None:
                updates[f.key] = ""
            else:
                updates[f.key] = str(v)
        try:
            data = await self.ctx.ssh.read_file(path)
            text = data.decode("utf-8", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
        except Exception:  # noqa: BLE001  -- new file does not exist yet
            text = ""
        new_text = apply_config_updates(text, cf.format, updates)
        try:
            payload = new_text.encode("utf-8")
            if cf.sudo_write:
                await self.ctx.write_privileged(path, payload)
            else:
                await self.ctx.ssh.write_file(path, payload, keep_perms=True)
        except TakError as e:
            toast(self.page, e.message, error=True)
            return
        except Exception as e:  # noqa: BLE001
            toast(self.page, str(e), error=True)
            return
        toast(self.page, _t("Saved. Restarting {name}…").format(name=inst.name))
        await self._restart(inst)

    # ---- Content section ----
    def _content_items(self, inst: Instance, entry: CatalogEntry) -> list[ft.Control]:
        _t = self._t
        items: list[ft.Control] = []
        self._content_lists: dict = {}
        self._content_urls: dict = {}
        for cd_idx, cd in enumerate(entry.content_dirs):
            items.append(ft.Text(cd.label, size=14, weight=ft.FontWeight.W_600))
            if cd.help:
                items.append(ft.Text(cd.help, size=11, opacity=0.7))
            if cd.exts:
                items.append(ft.Text(_t("Accepted: {e}").format(e=", ".join(cd.exts)),
                                     size=10, opacity=0.5, font_family="monospace"))
            url = ft.TextField(label=_t("Add from URL"), prefix_icon=ft.Icons.LINK,
                               dense=True, border_radius=theme.RADIUS_MD)
            self._content_urls[cd_idx] = url
            lv = ft.ListView([ft.Text(_t("Loading…"), size=11, opacity=0.5)],
                             spacing=2, height=140)
            self._content_lists[cd_idx] = lv
            items.append(ft.Row([
                url,
                ft.IconButton(ft.Icons.FILE_DOWNLOAD, width=40, height=40, tooltip=_t("Add"),
                              on_click=lambda _, i=inst, e=entry, cdi=cd_idx:
                                  self.page.run_task(self._content_add, i, e, cdi)),
            ], spacing=4))
            items.append(lv)
            items.append(ft.Container(height=2))
        return items

    async def _load_content_lists(self, inst: Instance, entry: CatalogEntry) -> None:
        _t = self._t
        for cd_idx, cd in enumerate(entry.content_dirs):
            lv = self._content_lists.get(cd_idx)
            if lv is None:
                continue
            path = self._content_path(inst, cd)
            try:
                r = await self.ctx.safe_run(f"ls -1 {shlex.quote(path)} 2>/dev/null", timeout=8)
                files = [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
            except Exception:  # noqa: BLE001
                files = []
            rows: list[ft.Control] = []
            if not files:
                rows.append(ft.Text(_t("(empty — add a file from URL above)"), size=11, opacity=0.5))
            else:
                for fn in files:
                    rows.append(ft.Row([
                        ft.Icon(ft.Icons.INSERT_DRIVE_FILE, size=16, opacity=0.7),
                        ft.Text(fn, size=11, expand=True, max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS),
                        ft.IconButton(ft.Icons.DELETE, width=30, height=30, tooltip=_t("Delete"),
                                      on_click=lambda _, i=inst, e=entry, cdi=cd_idx, f=fn:
                                          self.page.run_task(self._content_delete, i, e, cdi, f)),
                    ], spacing=4))
            lv.controls = rows
        self._safe_update()

    async def _content_add(self, inst: Instance, entry: CatalogEntry, cd_idx: int) -> None:
        _t = self._t
        cd = entry.content_dirs[cd_idx]
        url_field = self._content_urls.get(cd_idx)
        url = (url_field.value if url_field else "").strip() if url_field else ""
        if not url:
            toast(self.page, _t("Enter a URL."), error=True)
            return
        base = url.split("?")[0].rstrip("/")
        fn = base.split("/")[-1] or "file"
        if cd.exts and not any(base.lower().endswith(ext) for ext in cd.exts):
            toast(self.page, _t("URL must end with one of: {e}").format(e=", ".join(cd.exts)),
                  error=True)
            return
        dest_dir = self._content_path(inst, cd)
        dest = f"{dest_dir}/{fn}"
        steps = [Step(f"Create {cd.label} folder", f"mkdir -p {shlex.quote(dest_dir)}", sudo=True),
                 Step(f"Download {fn}", f"curl -fsSL {shlex.quote(url)} -o {shlex.quote(dest)}",
                      sudo=True)]
        if fn.lower().endswith(".zip"):
            steps.append(Step(f"Unzip {fn}",
                              f"unzip -o {shlex.quote(dest)} -d {shlex.quote(dest_dir)}", sudo=True,
                              ignore_failure=True))
        meta = {"kind": self.tool_id, "id": inst.id, "name": fn,
                "command": f"content add {fn}", "risk": "writes"}
        await run_in_sheet(self.ctx, _t("Add {n}").format(n=fn), steps, meta)
        if url_field:
            url_field.value = ""
        await self._load_content_lists(inst, entry)

    async def _content_delete(self, inst: Instance, entry: CatalogEntry,
                              cd_idx: int, fn: str) -> None:
        _t = self._t
        cd = entry.content_dirs[cd_idx]
        path = f"{self._content_path(inst, cd)}/{fn}"
        if not await self.ctx.safe_confirm(_t("Delete {n}?").format(n=fn),
                                           _t("Run: rm {p}").format(p=path)):
            return
        try:
            await self.ctx.run_privileged(f"rm -f {shlex.quote(path)}", timeout=10,
                                          log_as=f"delete {fn}")
        except TakError as e:
            toast(self.page, e.message, error=True)
            return
        await self._load_content_lists(inst, entry)


# ---------------------------------------------------------------------------
# Helper to build a wizard page for a tool.
# ---------------------------------------------------------------------------

def wizard_page(ctx: AppContext, tool_id: str, title: str, catalog: list[CatalogEntry],
                module, icon: str = ft.Icons.APPS,
                deploy_form: Optional[Callable[[CatalogEntry, list[ft.Control], Callable[[str], str]], Callable[[], Optional[dict]]]] = None,
                build_steps: Optional[Callable[[CatalogEntry, dict], list[Step]]] = None) -> ft.Control:
    """Construct the wizard view, schedule its initial load, return its control."""
    w = InstallerWizard(ctx, tool_id, title, catalog, module, icon=icon,
                        deploy_form=deploy_form, build_steps=build_steps)
    ctx.page.run_task(w.load)
    return w.control
