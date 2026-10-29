"""Reusable widgets: toast, confirm dialog, connection banner, empty state."""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

import flet as ft

from ..theme import MIN_TAP, RADIUS, SPACE


def toast(page: ft.Page, text: str, error: bool = False) -> None:
    page.show_dialog(ft.SnackBar(
        ft.Text(text), bgcolor=ft.Colors.ERROR_CONTAINER if error else None))


def confirm(page: ft.Page, title: str, body: str, on_yes: Callable[[], Awaitable | None],
            typed: str | None = None, yes_label: str = "Confirm") -> None:
    """Confirm dialog. If `typed` is given, the user must type it to proceed."""
    field = ft.TextField(hint_text=f'Type "{typed}"', autofocus=True) if typed else None
    ok = ft.FilledButton(yes_label, disabled=bool(typed))

    def on_change(_):
        ok.disabled = field.value != typed
        page.update()

    async def yes(_):
        page.pop_dialog()
        res = on_yes()
        if asyncio.iscoroutine(res):
            await res

    ok.on_click = yes
    if field:
        field.on_change = on_change
    page.show_dialog(ft.AlertDialog(
        title=ft.Text(title),
        content=ft.Column([ft.Text(body)] + ([field] if field else []), tight=True),
        actions=[ft.TextButton("Cancel", on_click=lambda _: page.pop_dialog()), ok]))


def empty_state(icon, title: str, subtitle: str = "") -> ft.Control:
    return ft.Container(
        alignment=ft.Alignment.CENTER, expand=True, padding=SPACE * 2,
        content=ft.Column(
            [ft.Icon(icon, size=56, opacity=0.5),
             ft.Text(title, size=18, weight=ft.FontWeight.W_600),
             ft.Text(subtitle, opacity=0.7, text_align=ft.TextAlign.CENTER)],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, tight=True))


def card(content: ft.Control) -> ft.Container:
    return ft.Container(content=content, padding=SPACE, border_radius=RADIUS,
                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH)


class ConnectionBanner(ft.Container):
    """Shown whenever the SSH session is not connected."""

    def __init__(self, on_reconnect: Callable[[], Awaitable | None]) -> None:
        self._label = ft.Text("Not connected", expand=True)
        self._btn = ft.TextButton("Reconnect", height=MIN_TAP)

        async def click(_):
            res = on_reconnect()
            if asyncio.iscoroutine(res):
                await res
        self._btn.on_click = click
        super().__init__(
            content=ft.Row([ft.Icon(ft.Icons.CLOUD_OFF), self._label, self._btn]),
            padding=ft.Padding.symmetric(horizontal=SPACE),
            bgcolor=ft.Colors.ERROR_CONTAINER, visible=True)

    def set_status(self, status: str) -> None:
        self.visible = status != "connected"
        self._label.value = {"connecting": "Connecting…",
                             "reconnecting": "Connection lost, reconnecting…"
                             }.get(status, "Not connected")
        self._btn.visible = status == "disconnected"
        try:
            self.update()
        except Exception:  # noqa: BLE001  (not yet mounted)
            pass
