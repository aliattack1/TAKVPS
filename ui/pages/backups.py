"""Backups helper: tar a folder on the server, optionally download it, optionally schedule it with cron."""
from __future__ import annotations

import posixpath
import shlex
import time

import flet as ft

from core.errors import TakError
from core.fmt import fmt_mtime, human_size
from services import backups as B
from services import cron as C
from services import files as F
from services.i18n import translate
from services.runner import Step
from services.snippets import new_id
from services.transfers import unique_local_path
from storage.settings import data_dir, resolve_download_dir
from .. import theme
from ..components.common import confirm, empty_row, toast
from ..components.runsheet import run_in_sheet
from ..context import AppContext

_FREE_CMD = ('d={d}; while [ ! -d "$d" ]; do d=$(dirname "$d"); done; df -Pk "$d" | tail -n 1')


class BackupsView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        # Persian translation helper bound to the user's language.
        self._lang = ctx.store.data.language
        self._t = lambda s: translate(s, self._lang)  # noqa: E731
        _t = self._t
        home = ctx.ssh.home if ctx.ssh.status.value == "connected" else "/root"
        self.src = ft.TextField(label=_t("Folder to back up"), value=ctx.files_state.path or "", hint_text="/var/www/mysite")
        self.name = ft.TextField(label=_t("Backup name"), value="", hint_text="mysite")
        self.dest = ft.TextField(label=_t("Save backups in (on the server)"), value=posixpath.join(home, "takvps-backups"))
        self.excl = ft.TextField(label=_t("Exclude (comma separated, optional)"), hint_text="*.log, node_modules, .cache")
        self.sudo = ft.Switch(label=_t("Read files as administrator (sudo)"), value=False)
        self.dl = ft.Switch(label=_t("Download to this phone when finished"), value=False)
        self.dest_dd = ft.Dropdown(label=_t("Also upload to (off-server)"), value="local")
        self._refresh_dests()
        self.sched = ft.Switch(label=_t("Also schedule it daily"), value=False, on_change=lambda _: self._sched_changed())
        self.hour = ft.TextField(label=_t("Hour"), value="3", width=90, keyboard_type=ft.KeyboardType.NUMBER, visible=False)
        self.minute = ft.TextField(label=_t("Minute"), value="0", width=90, keyboard_type=ft.KeyboardType.NUMBER, visible=False)
        self.keep = ft.TextField(label=_t("Delete backups older than (days, 0 = never)"), value="14", visible=False,
                                 keyboard_type=ft.KeyboardType.NUMBER)
        self.existing = ft.Column(spacing=6)
        self.control = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, controls=[
            ft.Text(_t("Backups"), size=22, weight=ft.FontWeight.W_600),
            ft.Text(_t("Creates a .tar.gz of a folder on the server (nothing is installed there). You can also download it to "
                       "this phone and schedule it with cron."), size=12, opacity=0.7),
            self.src, self.name, self.dest, self.excl, self.sudo, self.dl, self.dest_dd,
            ft.TextButton(_t("Manage off-server destinations"), icon=ft.Icons.CLOUD_UPLOAD,
                          on_click=lambda _: self._open_dest_dialog()),
            self.sched,
            ft.Row([self.hour, self.minute]), self.keep,
            ft.FilledButton(_t("Back up now"), icon=ft.Icons.BACKUP, on_click=lambda _: self.page.run_task(self.run)),
            ft.Divider(), ft.Row([ft.Text(_t("Existing backups"), weight=ft.FontWeight.W_600, expand=True),
                                  ft.IconButton(ft.Icons.REFRESH, tooltip=self._t("Refresh"), width=44, height=44,
                                                on_click=lambda _: self.page.run_task(self.load))]), self.existing])

    def _sched_changed(self) -> None:
        for c in (self.hour, self.minute, self.keep):
            c.visible = self.sched.value
        self.page.update()

    def _opts(self) -> tuple[str, str, str, list[str]]:
        src = (self.src.value or "").strip().rstrip("/") or "/"
        name = (self.name.value or "").strip() or posixpath.basename(src)
        return src, (self.dest.value or "").strip(), name, [x for x in (self.excl.value or "").split(",") if x.strip()]

    # ---- off-server destinations (v1.7) ----
    def _refresh_dests(self) -> None:
        _t = self._t
        opts = [ft.DropdownOption(key="local", text=_t("On the server only"))]
        for i, d in enumerate(self.ctx.store.data.backup_destinations):
            spec = B.dest_spec(d.get("kind", "local"))
            kind_label = spec.label if spec else d.get("kind", "?")
            opts.append(ft.DropdownOption(key=str(i), text=f"{d.get('name', kind_label)} ({kind_label})"))
        self.dest_dd.options = opts
        if self.dest_dd.value not in {o.key for o in opts}:
            self.dest_dd.value = "local"

    def _selected_dest(self):
        key = self.dest_dd.value or "local"
        if key == "local":
            return None
        try:
            return self.ctx.store.data.backup_destinations[int(key)]
        except (ValueError, IndexError):
            return None

    def _open_dest_dialog(self) -> None:
        _t = self._t
        s = self.ctx.store.data
        rows: list[ft.Control] = []
        for i, d in enumerate(s.backup_destinations):
            spec = B.dest_spec(d.get("kind", "local"))
            kind_label = spec.label if spec else d.get("kind", "?")

            def edit(_e, idx=i):
                self.page.pop_dialog()
                self._open_dest_form(existing=s.backup_destinations[idx], idx=idx)

            def delete(_e, idx=i):
                s.backup_destinations.pop(idx)
                self.ctx.store.save()
                self.page.pop_dialog()
                self._refresh_dests()
                self._open_dest_dialog()

            rows.append(ft.Container(border_radius=theme.RADIUS, padding=theme.SPACE,
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                content=ft.Row([
                    ft.Column([ft.Text(d.get("name", kind_label), weight=ft.FontWeight.W_600),
                               ft.Text(kind_label, size=11, opacity=0.7)], expand=True, spacing=0),
                    ft.TextButton(_t("Edit"), on_click=edit),
                    ft.TextButton(_t("Delete"), on_click=delete),
                ])))
        rows.append(ft.FilledButton(_t("Add destination"), icon=ft.Icons.ADD,
                     on_click=lambda _: (self.page.pop_dialog(), self._open_dest_form())))
        if not s.backup_destinations:
            rows.insert(0, ft.Text(_t("No off-server destinations yet. A backup that stays on the server "
                                      "it backs up is not a backup — add an S3 / SFTP / rclone target."),
                                   size=12, opacity=0.7))
        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text(_t("Off-server destinations"), weight=ft.FontWeight.W_600),
            content=ft.Column(rows, tight=True, spacing=theme.SPACE_SM, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: self.page.pop_dialog())]))

    def _open_dest_form(self, existing=None, idx=None) -> None:
        from .. import theme as th
        _t = self._t
        s = self.ctx.store.data
        kind_dd = ft.Dropdown(label=_t("Type"), value=(existing or {}).get("kind", "rclone"),
                              on_select=lambda _: _sync())
        for sp in B.DEST_SPECS:
            kind_dd.options.append(ft.DropdownOption(key=sp.kind, text=sp.label))
        name_field = ft.TextField(label=_t("Name"), value=(existing or {}).get("name", ""),
                                  border_radius=th.RADIUS_MD)
        cfg_src = B.decrypt_dest_config(existing, self.ctx.vault).get("config", {}) if existing else {}
        fields_col = ft.Column(spacing=th.SPACE_SM, controls=[])
        field_map: dict[str, ft.TextField] = {}

        def _sync():
            sp = B.dest_spec(kind_dd.value or "rclone")
            field_map.clear()
            fields_col.controls = []
            if not sp:
                return
            for key, label in sp.fields:
                f = ft.TextField(label=_t(label), value=str(cfg_src.get(key, "")),
                                 password=("key" in key),
                                 border_radius=th.RADIUS_MD)
                field_map[key] = f
                fields_col.controls.append(f)
            self.page.update()

        _sync()

        def save(_):
            kind = kind_dd.value or "rclone"
            cfg = {k: (f.value or "").strip() for k, f in field_map.items()}
            dest = {"kind": kind, "name": (name_field.value or "").strip() or kind,
                    "enabled": existing.get("enabled", True) if existing else True, "config": cfg}
            err = B.validate_destination(dest)
            if err:
                toast(self.page, err, error=True)
                return
            dest = B.encrypt_dest_config(dest, self.ctx.vault)
            if existing is not None and idx is not None:
                s.backup_destinations[idx] = dest
            else:
                s.backup_destinations.append(dest)
            self.ctx.store.save()
            self.page.pop_dialog()
            self._refresh_dests()
            self._open_dest_dialog()

        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text(_t("Edit destination") if existing else _t("Add destination"),
                          weight=ft.FontWeight.W_600),
            content=ft.Column([kind_dd, name_field, fields_col], tight=True, spacing=th.SPACE_SM,
                              scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton(_t("Cancel"), on_click=lambda _: self.page.pop_dialog()),
                     ft.FilledButton(_t("Save"), on_click=save)]))

    # ---- list ----
    async def load(self) -> None:
        _t = self._t
        d = (self.dest.value or "").strip()
        rows: list[ft.Control] = []
        if self.ctx.ssh.status.value != "connected":
            rows = [ft.Text(_t("Not connected."), opacity=0.7)]
        else:
            try:
                ents = [e for e in await self.ctx.ssh.listdir(d) if not e.is_dir and B.is_backup_file(e.name)]
                for e in sorted(ents, key=lambda x: -x.mtime)[:50]:
                    rows.append(ft.Container(border_radius=theme.RADIUS, padding=theme.SPACE, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                        content=ft.Row([ft.Icon(ft.Icons.ARCHIVE), ft.Column([
                            ft.Text(e.name, size=13, weight=ft.FontWeight.W_600, no_wrap=True),
                            ft.Text(f"{human_size(e.size)} · {fmt_mtime(e.mtime)}", size=11, opacity=0.7)], spacing=0, expand=True),
                            ft.IconButton(ft.Icons.DOWNLOAD, tooltip=_t("Download"), width=44, height=44,
                                          on_click=lambda _, e=e: self._download(e.path, e.name, e.size)),
                            ft.IconButton(ft.Icons.DELETE, tooltip=_t("Delete"), width=44, height=44,
                                          on_click=lambda _, e=e: self._delete(e))],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER)))
                rows = rows or [empty_row(ft.Icons.FOLDER_OFF, _t("No backups in that folder yet."))]
            except TakError:
                rows = [ft.Text(_t("That folder doesn't exist yet. It's created by the first backup."), opacity=0.7)]
        self.existing.controls = rows
        try:
            self.page.update()
        except Exception:  # noqa: BLE001
            pass

    def _download(self, remote: str, name: str, size: int) -> None:
        _t = self._t
        dest = resolve_download_dir(self.ctx.store.data)
        self.ctx.transfers.add_download(remote, str(unique_local_path(dest, name)), name, size)
        toast(self.page, _t("Queued download → {dest}").format(dest=dest))

    def _delete(self, e) -> None:
        _t = self._t
        async def do():
            try:
                await self.ctx.ssh.remove(e.path)
                self.ctx.log_action(f"rm {shlex.quote(e.path)}", 0)
            except TakError as ex:
                toast(self.page, ex.message, error=True)
            await self.load()
        confirm(self.page, _t("Delete this backup?"), e.name, do, yes_label=_t("Delete"))

    # ---- run ----
    async def run(self) -> None:
        ctx = self.ctx
        _t = self._t
        if ctx.ssh.status.value != "connected":
            toast(self.page, _t("Not connected."), error=True)
            return
        src, dest, name, excl = self._opts()
        dest_obj = self._selected_dest()
        try:
            cmd, remote = B.archive_command(src, dest, name, time.time(), excl)
            upload_steps = B.build_upload_steps(dest_obj, remote, sudo=self.sudo.value) if dest_obj else []
            sched_line = None
            if self.sched.value:
                expr = C.build_schedule("daily", hour=int(self.hour.value), minute=int(self.minute.value))
                if (err := C.validate_schedule(expr)):
                    raise ValueError(err)
                sched_line = (expr, B.cron_command_with_dest(
                    src, dest, name, excl, max(0, int(self.keep.value or 0)), dest_obj))
        except ValueError as e:
            toast(self.page, str(e) if "must" in str(e) or "can't" in str(e) or "isn't" in str(e) or "outside" in str(e) or "needs" in str(e)
                  else _t("Check the numbers you entered."), error=True)
            return
        # size + free-space estimate (read-only)
        try:
            used = F.parse_du_kb(await ctx.ssh.folder_size(src)) or 0
            free = B.parse_df_avail((await ctx.ssh.run("sh -c " + shlex.quote(_FREE_CMD.format(d=shlex.quote(dest))), timeout=20)).stdout) * 1024
        except TakError as e:
            toast(self.page, e.message, error=True)
            return
        warn = ("\n⚠ " + _t("Free space ({size}) is less than the folder size.").format(size=human_size(free))
                if free and used and free < used else "")
        body = (f"{src}\n→ {remote}\n\n"
                + _t("Folder size ≈ {size}, free ≈ {free}.").format(size=human_size(used), free=human_size(free))
                + warn
                + ("\n" + _t("A daily cron job will also be added.") if sched_line else ""))
        if not await ctx.ask_yes_no(_t("Create backup?"), body, _t("Back up")):
            return
        steps = [Step("tar", cmd, sudo=self.sudo.value)] + upload_steps
        rep = await run_in_sheet(ctx, _t("Backup {name}").format(name=name), steps,
                                 {"kind": "backup", "name": f"backup {name}", "command": cmd, "risk": "writes"})
        if rep is None or not rep.ok:
            return
        if self.dl.value:
            try:
                st = await ctx.ssh.stat(remote)
                self._download(remote, posixpath.basename(remote), st.size or 0)
            except TakError as e:
                toast(self.page, e.message, error=True)
        if sched_line:
            await self._install_cron(*sched_line)
        await self.load()

    async def _install_cron(self, expr: str, command: str) -> None:
        ctx = self.ctx
        _t = self._t
        line = f"{expr} {command}"
        if not await ctx.ask_yes_no(_t("Add this cron job?"), f"{C.describe(expr)}\n\n{line}", _t("Add job")):
            return
        tmp = f"/tmp/.takvps-cron-{new_id()}"
        try:
            cur = (await ctx.ssh.run("crontab -l 2>/dev/null", timeout=15)).stdout
            if cur.strip() and ctx.active:                               # keep the previous crontab locally
                d = data_dir() / "crontab_backups"
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{ctx.active.id}-me-{int(time.time())}.txt").write_text(cur, "utf-8")
            text = C.serialize(C.parse_crontab(cur) + [C.make_job(expr, command)])
            await ctx.ssh.write_file(tmp, text.encode(), keep_perms=False)
            r = await ctx.ssh.run(f"crontab {shlex.quote(tmp)}", timeout=15)
            ctx.log_action(f"crontab (backup job): {command[:120]}", r.exit_code)
            toast(self.page, _t("Schedule added.") if r.ok else (r.stderr.strip() or _t("crontab rejected the job.")), error=not r.ok)
        except TakError as e:
            toast(self.page, e.message, error=True)
        finally:
            try:
                await ctx.ssh.remove(tmp)
            except TakError:
                pass


def backups_page(ctx: AppContext) -> ft.Control:
    v = BackupsView(ctx)
    ctx.page.run_task(v.load)
    return v.control
