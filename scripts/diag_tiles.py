"""Diagnostic render: show tile variants to isolate which Container
property (ink / on_click) causes the gray blank oversized block.
Entry point: ft.run (Flet 1.1.4)."""
import sys
sys.path.insert(0, "/home/z/my-project")
import flet as ft
from ui import theme

GRAY = ft.Colors.SURFACE_CONTAINER_HIGH


async def main(page: ft.Page):
    page.title = "tile diag"
    page.window.width = 412
    page.window.height = 880

    def tile(label, *, ink=False, on_click=False, with_row=False):
        inner = ft.Text(f"{label}: hello world", size=14, color=ft.Colors.WHITE)
        if with_row:
            inner = ft.Row([
                ft.Icon(ft.Icons.APPS, size=24, color=ft.Colors.PRIMARY),
                ft.Column([ft.Text(label, weight=ft.FontWeight.W_600),
                           ft.Text("desc here", size=11, opacity=0.7)],
                          spacing=2, expand=True),
                ft.Container(padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                             bgcolor=ft.Colors.SECONDARY_CONTAINER,
                             content=ft.Text("badge", size=10)),
            ], spacing=10)
        kw = dict(border_radius=theme.RADIUS, padding=theme.SPACE,
                  bgcolor=GRAY, content=inner)
        if ink:
            kw["ink"] = True
        if on_click:
            kw["on_click"] = lambda _: None
        return ft.Container(**kw)

    items = [
        ft.Text("Tile diagnostics", size=20, weight=ft.FontWeight.W_600),
        ft.Text("A: plain (no ink, no click)", size=12, opacity=0.7),
        tile("A-plain", ink=False, on_click=False),
        ft.Text("B: on_click only", size=12, opacity=0.7),
        tile("B-click", ink=False, on_click=True),
        ft.Text("C: ink=True + on_click (my current tile)", size=12, opacity=0.7),
        tile("C-ink", ink=True, on_click=True),
        ft.Text("D: ink+click + Row content (full tile)", size=12, opacity=0.7),
        tile("D-full", ink=True, on_click=True, with_row=True),
        ft.Text("E: plain + Row content (no ink)", size=12, opacity=0.7),
        tile("E-plainfull", ink=False, on_click=False, with_row=True),
    ]
    page.add(ft.Container(
        padding=theme.SPACE, expand=True,
        content=ft.Column([ft.ListView(items, expand=True, spacing=8)], expand=True),
    ))


ft.run(main, view=ft.AppView.FLET_APP_WEB, host="127.0.0.1",
        port=8733, no_cdn=True)
