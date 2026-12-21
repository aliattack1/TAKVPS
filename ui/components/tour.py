"""First-run tour (v5, idea #26): four swipeable cards shown once.

Cards: connect a server → browse files → watch the monitor → ask the AI.
Skippable (Skip button + Esc), shown once (settings.tour_done), and never
blocks the app — any failure in showing it is swallowed by the caller.
"""
from __future__ import annotations

import flet as ft

from services.i18n import translate
from .. import theme


def _cards(lang: str) -> list[tuple[str, str, str]]:
    _t = lambda s: translate(s, lang)  # noqa: E731
    return [
        (ft.Icons.DNS, _t("Connect a server"),
         _t("Add your VPS on the Servers page — host, user, password or key. "
            "TAKVPS talks SSH straight from your phone; nothing is installed on the server.")),
        (ft.Icons.FOLDER_OPEN, _t("Browse and edit files"),
         _t("The Files page is a full SFTP browser: upload by drag-and-drop, "
            "edit configs in the multi-tab editor, diff them against backups.")),
        (ft.Icons.MONITOR, _t("Watch the server"),
         _t("The Monitor shows live CPU / RAM / disk / network charts, a 0–100 "
            "health score, and threshold alerts to Telegram, Discord, ntfy or webhook.")),
        (ft.Icons.SMART_TOY, _t("Ask the AI"),
         _t("The AI assistant knows this server's context. Every command it "
            "proposes passes the risk classifier before it can run — you confirm.")),
    ]


def show_tour(ctx) -> None:
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    cards = _cards(lang)
    idx = {"i": 0}

    dots = ft.Row(spacing=6, alignment=ft.MainAxisAlignment.CENTER)
    body = ft.Column(spacing=theme.SPACE, horizontal_alignment=ft.CrossAxisAlignment.CENTER)

    def render() -> None:
        i = idx["i"]
        icon, title, text = cards[i]
        body.controls = [
            ft.Container(padding=14, bgcolor=ft.Colors.PRIMARY_CONTAINER,
                         border_radius=99, content=ft.Icon(icon, size=34, color=ft.Colors.PRIMARY)),
            ft.Text(title, size=20, weight=ft.FontWeight.W_600, text_align=ft.TextAlign.CENTER),
            ft.Text(text, size=13, opacity=0.8, text_align=ft.TextAlign.CENTER,
                    selectable=True),
        ]
        dots.controls = [
            ft.Container(width=8 if j == i else 8, height=8, border_radius=4,
                         bgcolor=ft.Colors.PRIMARY if j == i else ft.Colors.OUTLINE_VARIANT)
            for j in range(len(cards))]
        nxt.text = _t("Start") if i == len(cards) - 1 else _t("Next")
        try:
            page.update()
        except Exception:  # noqa: BLE001
            pass

    def close(_: object = None) -> None:
        try:
            page.pop_dialog()
        except Exception:  # noqa: BLE001
            pass

    def next_one(_: object = None) -> None:
        if idx["i"] + 1 >= len(cards):
            close()
            return
        idx["i"] += 1
        render()

    nxt = ft.FilledButton(_t("Next"), on_click=next_one)
    render()
    dlg = ft.AlertDialog(
        modal=False, title=ft.Text(_t("Welcome to TAKVPS"), weight=ft.FontWeight.W_600),
        content=ft.Container(width=min(380, (page.width or 400) - 40), content=ft.Column(
            [body, dots], tight=True, spacing=theme.SPACE, horizontal_alignment=ft.CrossAxisAlignment.CENTER)),
        actions=[ft.TextButton(_t("Skip"), on_click=close), nxt],
        on_dismiss=lambda _: close(),
    )
    page.show_dialog(dlg)
