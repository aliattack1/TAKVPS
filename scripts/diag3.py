"""Diag3: isolate whether a STRING icon name (ft.Icon('GRID_GOLDENRATIO'))
vs the ENUM (ft.Icon(ft.Icons.GRID_GOLDENRATIO)) causes the gray tile."""
import sys
sys.path.insert(0, "/home/z/my-project")
import flet as ft
from ui import theme

GRAY = ft.Colors.SURFACE_CONTAINER_HIGH


def tile(label, icon):
    return ft.Container(
        border_radius=theme.RADIUS, padding=theme.SPACE,
        ink=True, bgcolor=GRAY, on_click=lambda _: None,
        content=ft.Row([
            ft.Icon(icon, size=28, color=ft.Colors.PRIMARY),
            ft.Column([ft.Text(label, weight=ft.FontWeight.W_600),
                       ft.Text("desc here", size=11, opacity=0.7)],
                      spacing=2, expand=True),
            ft.Container(padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                         border_radius=theme.RADIUS_PILL,
                         bgcolor=ft.Colors.SECONDARY_CONTAINER,
                         content=ft.Text("badge", size=10,
                                         color=ft.Colors.ON_SECONDARY_CONTAINER)),
        ], spacing=10))


async def main(page: ft.Page):
    page.title = "diag3"
    page.window.width = 412
    page.window.height = 900
    items = [
        ft.Text("Tile S: STRING icon ft.Icon('GRID_GOLDENRATIO')", size=12, opacity=0.7),
        tile("Mindustry (string icon)", "GRID_GOLDENRATIO"),
        ft.Text("Tile E: ENUM icon ft.Icon(ft.Icons.GRID_GOLDENRATIO)", size=12, opacity=0.7),
        tile("Mindustry (enum icon)", ft.Icons.GRID_GOLDENRATIO),
        ft.Text("Tile S2: STRING 'GRASS'", size=12, opacity=0.7),
        tile("Veloren (string icon)", "GRASS"),
        ft.Text("Tile E2: ENUM GRASS", size=12, opacity=0.7),
        tile("Veloren (enum icon)", ft.Icons.GRASS),
    ]
    page.add(ft.Container(padding=theme.SPACE, expand=True,
        content=ft.Column([ft.ListView(items, expand=True, spacing=8)], expand=True)))


ft.run(main, view=ft.AppView.FLET_APP_WEB, host="127.0.0.1",
        port=8736, no_cdn=True)
