"""Connection manager: list, add/edit, test, duplicate, delete, import/export."""
from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path

import flet as ft

from core.errors import TakError
from core.fmt import time_ago
from core.ssh_client import Status
from storage.connections import ConnectionConfigError, ConnectionProfile, Secrets
from storage.vault import VaultError
from .. import theme
from ..components.common import confirm, empty_state, toast
from ..context import AppContext

COLORS = ["#3B82F6", "#22C55E", "#EF4444", "#F59E0B", "#A855F7", "#14B8A6"]


def connections_page(ctx: AppContext) -> ft.Control:
    page = ctx.page
    profiles = ctx.conns.list()

    def is_active(p: ConnectionProfile) -> bool:
        return bool(ctx.active and ctx.active.id == p.id and ctx.ssh.status is Status.CONNECTED)

    async def open_profile(p: ConnectionProfile):
        if is_active(p) or await ctx.connect(p):
            ctx.navigate("overview")

    def menu(p: ConnectionProfile) -> ft.Control:
        async def dup(_):
            ctx.conns.duplicate(p.id)
            ctx.refresh_ui()

        def delete(_):
            def do():
                ctx.conns.delete(p.id)
                ctx.refresh_ui()
            confirm(page, "Delete server?", f"'{p.name}' and its saved credentials will be removed.",
                    do, yes_label="Delete")

        return ft.PopupMenuButton(items=[
            ft.PopupMenuItem(content=ft.Text("Edit"), icon=ft.Icons.EDIT,
                             on_click=lambda _: open_editor(ctx, p)),
            ft.PopupMenuItem(content=ft.Text("Duplicate"), icon=ft.Icons.CONTENT_COPY, on_click=dup),
            ft.PopupMenuItem(content=ft.Text("Delete"), icon=ft.Icons.DELETE, on_click=delete)])

    def tile(p: ConnectionProfile) -> ft.Control:
        sub = [ft.Text(p.target, size=12, opacity=0.7)]
        if p.tags:
            sub.append(ft.Text(" · ".join(p.tags), size=11, opacity=0.6))
        sub.append(ft.Text("Connected" if is_active(p) else f"Last connected: {time_ago(p.last_connected)}",
                           size=11, opacity=0.6,
                           color=ft.Colors.GREEN if is_active(p) else None))

        async def tap(_):
            await open_profile(p)

        return ft.Container(
            border_radius=theme.RADIUS, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            padding=theme.SPACE, on_click=tap, ink=True, height=None,
            content=ft.Row([
                ft.Container(width=6, height=56, border_radius=3, bgcolor=p.color),
                ft.Column([ft.Text(p.name, size=16, weight=ft.FontWeight.W_600), *sub],
                          spacing=2, expand=True),
                ft.Icon(ft.Icons.CIRCLE, size=12,
                        color=ft.Colors.GREEN if is_active(p) else ft.Colors.OUTLINE),
                menu(p)], vertical_alignment=ft.CrossAxisAlignment.CENTER))

    top = ft.Row([
        ft.Text("Servers", size=22, weight=ft.FontWeight.W_600, expand=True),
        ft.PopupMenuButton(items=[
            ft.PopupMenuItem(content=ft.Text("Import connections"), icon=ft.Icons.UPLOAD,
                             on_click=lambda _: open_import(ctx)),
            ft.PopupMenuItem(content=ft.Text("Export connections"), icon=ft.Icons.DOWNLOAD,
                             on_click=lambda _: page.run_task(do_export, ctx))]),
        ft.FilledButton("Add", icon=ft.Icons.ADD, on_click=lambda _: open_editor(ctx, None))])
    body: ft.Control = (ft.ListView([tile(p) for p in profiles], spacing=theme.SPACE, expand=True)
                        if profiles else empty_state(ft.Icons.DNS, "No servers yet",
                                                     "Tap Add to save your first server."))
    return ft.Container(padding=theme.SPACE, expand=True,
                        content=ft.Column([top, body], expand=True, spacing=theme.SPACE))


# ---------------------------------------------------------------- editor
def open_editor(ctx: AppContext, existing: ConnectionProfile | None) -> None:
    page = ctx.page
    p = existing or ConnectionProfile(name="", host="", username="root")
    others = [x for x in ctx.conns.list() if x.id != p.id]
    saved_pw = bool(existing and existing.password_enc)
    saved_key = bool(existing and existing.key_enc)

    name = ft.TextField(label="Name", value=p.name)
    host = ft.TextField(label="Host or IP", value=p.host, keyboard_type=ft.KeyboardType.URL)
    port = ft.TextField(label="Port", value=str(p.port), keyboard_type=ft.KeyboardType.NUMBER, width=100)
    user = ft.TextField(label="Username", value=p.username, expand=True)
    password = ft.TextField(label="Password", password=True, can_reveal_password=True,
                            hint_text="Leave blank to keep saved" if saved_pw else "Blank = ask each time")
    key = ft.TextField(label="Private key (paste PEM)", multiline=True, min_lines=3, max_lines=5,
                       hint_text="Saved — paste to replace" if saved_key else "-----BEGIN OPENSSH PRIVATE KEY-----")
    passphrase = ft.TextField(label="Key passphrase (optional)", password=True, can_reveal_password=True,
                              hint_text="Leave blank to keep saved" if (existing and existing.passphrase_enc) else None)
    jump = ft.Dropdown(label="Jump host (optional)", value=p.jump_id or "",
                       options=[ft.DropdownOption(key="", text="None")] +
                               [ft.DropdownOption(key=o.id, text=o.name) for o in others])
    tags = ft.TextField(label="Tags (comma separated)", value=", ".join(p.tags))
    color = [p.color]
    swatch_row = ft.Row(wrap=True)
    result = ft.Text("", size=12)

    def draw_swatches():
        swatch_row.controls = [
            ft.Container(width=40, height=40, border_radius=20, bgcolor=c, data=c,
                         border=ft.Border.all(3, ft.Colors.ON_SURFACE) if c == color[0] else None,
                         on_click=pick_color) for c in COLORS]

    def pick_color(e):
        color[0] = e.control.data
        draw_swatches()
        page.update()

    pw_box = ft.Column([password], visible=p.auth == "password")
    async def import_key(_):
        try:
            picker = ft.FilePicker()
            page.services.append(picker)
            page.update()
            files = await picker.pick_files(dialog_title="Select private key file")
            if files:
                key.value = Path(files[0].path).read_text("utf-8")
                page.update()
        except Exception:  # noqa: BLE001
            toast(page, "Could not read that file. Paste the key text instead.", error=True)

    key_box = ft.Column([key, ft.TextButton("Import key file", icon=ft.Icons.FILE_OPEN, on_click=import_key),
                         passphrase], visible=p.auth == "key")
    auth = ft.SegmentedButton(
        selected=[p.auth],
        segments=[ft.Segment(value="password", label=ft.Text("Password")),
                  ft.Segment(value="key", label=ft.Text("SSH key"))],
        on_change=lambda e: (setattr(pw_box, "visible", "password" in e.control.selected),
                             setattr(key_box, "visible", "key" in e.control.selected), page.update()))
    draw_swatches()

    def collect() -> tuple[ConnectionProfile, Secrets]:
        try:
            prt = int(port.value)
        except ValueError:
            prt = 0
        prof = replace(p, name=name.value.strip(), host=host.value.strip(), port=prt,
                       username=user.value.strip(), auth=next(iter(auth.selected)),
                       tags=[t.strip() for t in tags.value.split(",") if t.strip()],
                       color=color[0], jump_id=jump.value or "")
        sec = Secrets(password=password.value or None,
                      private_key=(key.value.strip() + "\n") if key.value.strip() else None,
                      passphrase=passphrase.value or None)
        return prof, sec

    async def test(_):
        try:
            prof, sec = collect()
            ctx.conns.validate(prof)
            if not await ctx.ensure_unlocked():
                return
            creds = ctx.conns.credentials(prof, ctx.vault, sec)
            if not await ctx.fill_password(creds, prof.auth):
                return
        except (ConnectionConfigError, VaultError) as e:
            result.value, result.color = f"✗ {e}", ft.Colors.ERROR
            page.update()
            return
        result.value, result.color = "Testing…", None
        page.update()
        ok, msg = await ctx.test(creds)
        result.value = ("✓ " if ok else "✗ ") + msg
        result.color = ft.Colors.GREEN if ok else ft.Colors.ERROR
        page.update()

    async def save(_):
        prof, sec = collect()
        try:
            ctx.conns.validate(prof)
            has_secret = any(v is not None for v in (sec.password, sec.private_key, sec.passphrase))
            if has_secret and not await ctx.ensure_unlocked():
                return
            ctx.conns.save(prof, sec if has_secret else None, ctx.vault)
        except (ConnectionConfigError, VaultError) as e:
            toast(page, str(e), error=True)
            return
        page.pop_dialog()
        ctx.refresh_ui()

    page.show_dialog(ft.AlertDialog(
        title=ft.Text("Edit server" if existing else "Add server"), scrollable=True,
        content=ft.Container(width=340, content=ft.Column(
            [name, host, ft.Row([user, port]), auth, pw_box, key_box, jump, tags,
             ft.Text("Color", size=12, opacity=0.7), swatch_row, result],
            tight=True, spacing=theme.SPACE)),
        actions=[ft.TextButton("Test", on_click=test),
                 ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                 ft.FilledButton("Save", on_click=save)]))


# ---------------------------------------------------------------- import / export
async def do_export(ctx: AppContext) -> None:
    page = ctx.page
    if not ctx.conns.list():
        toast(page, "Nothing to export.")
        return
    pw = await ctx.ask_text("Export connections",
                            "Choose an export passphrase (min 8 chars)", password=True, ok="Export")
    if pw is None:
        return
    if len(pw) < 8:
        toast(page, "Passphrase must be at least 8 characters.", error=True)
        return
    try:
        if not await ctx.ensure_unlocked():
            return
        blob = await asyncio.to_thread(ctx.conns.export_encrypted, ctx.vault, pw)
    except (VaultError, ConnectionConfigError) as e:
        toast(page, str(e), error=True)
        return
    page.show_dialog(ft.AlertDialog(
        title=ft.Text("Encrypted export"),
        content=ft.Column([
            ft.Text("Long-press the text to select and copy it. It contains your saved credentials, "
                    "encrypted with the passphrase you just chose. Keep that passphrase safe.", size=12),
            ft.TextField(value=blob, multiline=True, min_lines=4, max_lines=6, read_only=True)],
            tight=True, width=340),
        actions=[ft.FilledButton("Close", on_click=lambda _: page.pop_dialog())]))


def open_import(ctx: AppContext) -> None:
    page = ctx.page
    text = ft.TextField(label="Paste export text", multiline=True, min_lines=4, max_lines=6)
    pw = ft.TextField(label="Export passphrase", password=True, can_reveal_password=True)

    async def do(_):
        try:
            if not await ctx.ensure_unlocked():
                return
            created = await asyncio.to_thread(ctx.conns.import_encrypted, text.value, pw.value, ctx.vault)
        except (VaultError, ConnectionConfigError) as e:
            toast(page, str(e), error=True)
            return
        page.pop_dialog()
        ctx.refresh_ui()
        toast(page, f"Imported {len(created)} server(s).")

    page.show_dialog(ft.AlertDialog(
        title=ft.Text("Import connections"), scrollable=True,
        content=ft.Container(width=340, content=ft.Column([text, pw], tight=True)),
        actions=[ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()),
                 ft.FilledButton("Import", on_click=do)]))
