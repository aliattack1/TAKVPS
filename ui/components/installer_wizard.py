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

import shlex
from typing import Awaitable, Callable, Optional

import flet as ft

from core.errors import TakError
from services.i18n import translate
from services.runner import Step
from services.service_installer import (CatalogEntry, Instance, InstanceStore,
                                        new_instance_id, substitute)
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
        inst = Instance(
            id=inst_id, catalog_id=entry.id, tool=self.tool_id, name=name,
            install_path=install_path, ports=list(entry.ports),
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
