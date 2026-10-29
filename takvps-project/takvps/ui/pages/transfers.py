"""Transfers queue/history dialog."""
from __future__ import annotations

from pathlib import Path

import flet as ft

from core.fmt import human_size
from services.transfers import CANCELLED, DONE, FAILED, QUEUED, RUNNING, Transfer
from ..components.common import toast
from ..context import AppContext

_LABEL = {QUEUED: "Queued", RUNNING: "Running", DONE: "Done", FAILED: "Failed", CANCELLED: "Cancelled"}
_SAVE_COPY_MAX = 50_000_000


class TransfersView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self._picker = None
        self.col = ft.ListView(spacing=8, expand=True)
        self.control = ft.Container(width=340, height=420, content=self.col)
        self.refresh(update=False)

    def refresh(self, update: bool = True) -> None:
        items = list(reversed(self.ctx.transfers.items))
        self.col.controls = [self._row(t) for t in items] or [
            ft.Text("No transfers yet.", opacity=0.7)]
        if update:
            self.page.update()

    def _row(self, t: Transfer) -> ft.Control:
        sub: list[ft.Control] = []
        size = f" · {human_size(t.total)}" if t.total else ""
        sub.append(ft.Text(_LABEL[t.status] + size + (f" — {t.error}" if t.error else ""),
                           size=11, opacity=0.7,
                           color=ft.Colors.ERROR if t.status == FAILED else None))
        if t.status == RUNNING:
            sub.append(ft.ProgressBar(value=t.fraction))
        if t.status == DONE and t.kind == "down":
            sub.append(ft.Text(t.local, size=10, opacity=0.6, selectable=True))
        trailing: ft.Control = ft.Container(width=44)
        if t.active:
            trailing = ft.IconButton(ft.Icons.CLOSE, tooltip="Cancel", width=44, height=44,
                                     on_click=lambda _, i=t.id: self.ctx.transfers.cancel(i))
        elif t.status == DONE and t.kind == "down":
            trailing = ft.IconButton(ft.Icons.SAVE_ALT, tooltip="Save a copy…", width=44, height=44,
                                     on_click=lambda _, x=t: self.page.run_task(self._save_copy, x))
        return ft.Row([ft.Icon(ft.Icons.DOWNLOAD if t.kind == "down" else ft.Icons.UPLOAD),
                       ft.Column([ft.Text(t.name, no_wrap=True, weight=ft.FontWeight.W_500), *sub],
                                 spacing=2, expand=True), trailing],
                      vertical_alignment=ft.CrossAxisAlignment.START)

    async def _save_copy(self, t: Transfer) -> None:
        """Best effort: let the user pick a visible location (needed on Android scoped storage)."""
        try:
            p = Path(t.local)
            if p.stat().st_size > _SAVE_COPY_MAX:
                toast(self.page, "File is too large to copy this way.", error=True)
                return
            if self._picker is None:
                self._picker = ft.FilePicker()
                self.page.services.append(self._picker)
                self.page.update()
            dest = await self._picker.save_file(file_name=t.name, src_bytes=p.read_bytes())
            if dest:
                toast(self.page, "Saved.")
        except Exception:  # noqa: BLE001
            toast(self.page, f"Couldn't open a save dialog here. The file is at {t.local}", error=True)


def open_transfers(ctx: AppContext) -> None:
    view = TransfersView(ctx)
    ctx.transfers_view = view

    def close(_=None) -> None:
        ctx.transfers_view = None
        ctx.page.pop_dialog()

    ctx.page.show_dialog(ft.AlertDialog(
        title=ft.Text("Transfers"), content=view.control,
        on_dismiss=lambda _: setattr(ctx, "transfers_view", None),
        actions=[ft.TextButton("Clear finished", on_click=lambda _: ctx.transfers.clear_finished()),
                 ft.TextButton("Close", on_click=close)]))
