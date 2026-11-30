"""Compare a file between two servers, or between a local file and the server.

Opens a file on the active server and compares it with either:
  - the same path on another saved server (remote-vs-remote), or
  - a file on the local device (local-vs-remote).

Shows a colorized unified diff.
"""
from __future__ import annotations

import difflib
from pathlib import Path
from typing import Optional

import flet as ft

from core.errors import TakError
from core.events import EventBus
from core.ssh_client import SSHClient
from services.i18n import translate
from .. import theme
from ..components.common import toast
from ..context import AppContext


async def open_diff_dialog(ctx: AppContext) -> None:
    """Show the diff dialog: pick a remote file path and a comparison source."""
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    if ctx.ssh.status.value != "connected":
        toast(page, _t("Connect to a server first."), error=True)
        return
    others = [p for p in ctx.conns.list() if p.id != (ctx.active.id if ctx.active else "")]

    path_field = ft.TextField(label=_t("File path on active server"), value="/etc/nginx/nginx.conf",
                               dense=True, expand=True, border_radius=8)
    # Source selector: compare against another server OR a local file.
    source_options = [("server", _t("Another server"))]
    source_options.append(("local", _t("Local file")))
    source_dd = ft.Dropdown(label=_t("Compare with"), value="server", expand=True,
                            options=[ft.DropdownOption(key=k, text=v) for k, v in source_options])
    other_dd = ft.Dropdown(label=_t("Compare with server"), expand=True,
                           options=[ft.DropdownOption(key=p.id, text=p.name) for p in others],
                           visible=bool(others))
    local_path = ft.Text("", size=11, opacity=0.7, visible=False)
    local_btn = ft.FilledTonalButton(_t("Pick local file…"), icon=ft.Icons.FOLDER_OPEN,
                                     visible=False, width=180)
    result_box = ft.Container(bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST, padding=8,
                              border_radius=8, height=300, content=ft.Text("", size=11,
                              font_family="monospace", selectable=True, no_wrap=False))

    def _on_source(_):
        is_local = source_dd.value == "local"
        other_dd.visible = not is_local and bool(others)
        local_btn.visible = is_local
        local_path.visible = is_local
        if is_local and not others and source_dd.value == "server":
            source_dd.value = "local"
        page.update()
    source_dd.on_change = _on_source

    async def _pick_local(_):
        try:
            picker = ft.FilePicker()
            page.services.append(picker)
            page.update()
            files = await picker.pick_files(dialog_title=_t("Pick a local file to compare"))
            if files:
                local_path.value = files[0].path
                local_path.data = files[0].path
                page.update()
        except Exception:  # noqa: BLE001
            toast(page, _t("Could not pick a file."), error=True)
    local_btn.on_click = lambda _: page.run_task(_pick_local)

    async def do_diff(_=None) -> None:
        path = (path_field.value or "").strip()
        if not path:
            toast(page, _t("Enter a file path."), error=True)
            return
        # Clear the result box and show a loading state.
        result_box.content = ft.Text(_t("Fetching files…"), size=11, opacity=0.7)
        page.update()
        # Read the file from the active server.
        try:
            text_a = (await ctx.ssh.run(f"cat {path} 2>/dev/null", timeout=10)).stdout
        except TakError as e:
            result_box.content = ft.Text(f"Active server: {e.message}", size=11,
                                         font_family="monospace", selectable=True)
            page.update()
            return

        if source_dd.value == "local":
            lp = local_path.data or local_path.value
            if not lp:
                toast(page, _t("Pick a local file first."), error=True)
                return
            try:
                text_b = Path(lp).read_text("utf-8", errors="replace")
            except OSError as e:
                result_box.content = ft.Text(f"Local file: {e}", size=11,
                                             font_family="monospace", selectable=True)
                page.update()
                return
            label_b = f"local:{Path(lp).name}"
        else:
            other_id = other_dd.value
            if not other_id:
                toast(page, _t("Pick a server to compare with."), error=True)
                return
            other = ctx.conns.get(other_id)
            if other is None:
                toast(page, _t("Server not found."), error=True)
                return
            try:
                creds = ctx.conns.credentials(other, ctx.vault)
            except Exception as e:
                result_box.content = ft.Text(f"Can't read credentials for {other.name}: {e}",
                                             size=11, font_family="monospace", selectable=True)
                page.update()
                return

            async def deny(host, fp, changed):
                return False

            tmp = SSHClient(EventBus(), ctx.store.data.known_hosts, deny)
            text_b = ""
            try:
                await tmp.connect(creds)
                r = await tmp.run(f"cat {path} 2>/dev/null", timeout=10)
                text_b = r.stdout
            except Exception as e:
                result_box.content = ft.Text(f"{other.name}: {getattr(e, 'message', None) or e}",
                                             size=11, font_family="monospace", selectable=True)
                page.update()
                return
            finally:
                try:
                    await tmp.disconnect()
                except Exception:
                    pass
            label_b = f"{other.name}:{path}"

        # Compute unified diff.
        lines_a = text_a.splitlines(keepends=True)
        lines_b = text_b.splitlines(keepends=True)
        diff = list(difflib.unified_diff(lines_a, lines_b,
                                          fromfile=f"{ctx.active.name}:{path}" if ctx.active else path,
                                          tofile=label_b, n=3))
        if not diff:
            result_box.content = ft.Text(_t("✓ Files are identical."), size=12,
                                         color=ft.Colors.GREEN, weight=ft.FontWeight.W_600)
        else:
            spans = []
            for ln in diff:
                if ln.startswith("+") and not ln.startswith("+++"):
                    spans.append(ft.TextSpan(ln, ft.TextStyle(color=ft.Colors.GREEN)))
                elif ln.startswith("-") and not ln.startswith("---"):
                    spans.append(ft.TextSpan(ln, ft.TextStyle(color=ft.Colors.RED)))
                elif ln.startswith("@@"):
                    spans.append(ft.TextSpan(ln, ft.TextStyle(color=ft.Colors.BLUE)))
                else:
                    spans.append(ft.TextSpan(ln, ft.TextStyle(color=ft.Colors.ON_SURFACE_VARIANT)))
            result_box.content = ft.Text(spans=spans, font_family="monospace", size=10,
                                         selectable=True, no_wrap=False)
        page.update()

    page.show_dialog(ft.AlertDialog(
                title=ft.Text(_t("Compare file")), modal=True, scrollable=True,
        content=ft.Container(width=min(440, (page.width or 400) - 32), content=ft.Column([
            ft.Text(_t("Compare a file on the active server with the same path on another server, "
                       "or with a file on this device."), size=12, opacity=0.7),
            path_field,
            source_dd,
            other_dd,
            ft.Row([local_btn, local_path], spacing=8),
            ft.FilledButton(_t("Compare"), icon=ft.Icons.COMPARE_ARROWS, on_click=lambda _: page.run_task(do_diff)),
            result_box,
        ], tight=True, scroll=ft.ScrollMode.AUTO, spacing=8)),
        actions=[ft.TextButton(_t("Close"), on_click=lambda _: page.pop_dialog())]))
