"""Diag2: wizard's EXACT wrapper (Container > Column[header Row(scroll=AUTO),
TextField(expand=True), ListView]) but with the SIMPLE D-style tiles that
rendered fine in diag_tiles.py. If these tiles go gray here, the wrapper
(header Row scroll / TextField expand) is the cause — not the tiles."""
import sys
sys.path.insert(0, "/home/z/my-project")
import flet as ft
from ui import theme

GRAY = ft.Colors.SURFACE_CONTAINER_HIGH


def simple_tile(label):
    """The D-style tile that rendered FULLY in diag_tiles.py."""
    return ft.Container(
        border_radius=theme.RADIUS, padding=theme.SPACE,
        ink=True, bgcolor=GRAY, on_click=lambda _: None,
        content=ft.Row([
            ft.Icon(ft.Icons.APPS, size=24, color=ft.Colors.PRIMARY),
            ft.Column([ft.Text(label, weight=ft.FontWeight.W_600),
                       ft.Text("desc here", size=11, opacity=0.7)],
                      spacing=2, expand=True),
            ft.Container(padding=ft.Padding.symmetric(horizontal=8, vertical=4),
                         bgcolor=ft.Colors.SECONDARY_CONTAINER,
                         content=ft.Text("badge", size=10)),
        ], spacing=10))


async def main(page: ft.Page):
    page.title = "diag2"
    page.window.width = 412
    page.window.height = 900
    # EXACT wizard wrapper:
    page.add(ft.Container(
        padding=theme.SPACE, expand=True,
        content=ft.Column([
            ft.Row([ft.Text("Game Servers", size=22, weight=ft.FontWeight.W_600, expand=True),
                    ft.IconButton(ft.Icons.REFRESH, width=44, height=44)],
                   scroll=ft.ScrollMode.AUTO),
            ft.TextField(label="Search", prefix_icon=ft.Icons.SEARCH, expand=True,
                         border_radius=theme.RADIUS_MD),
            ft.ListView(
                [ft.Text("Nothing installed yet", size=12, opacity=0.7),
                 ft.Text("Browse catalog (28)", size=16, weight=ft.FontWeight.W_600),
                 ft.Text("Tower defense / factory", size=13, opacity=0.7),
                 simple_tile("Mindustry"), simple_tile("Veloren"),
                 simple_tile("Tile-3"), simple_tile("Tile-4"),
                 simple_tile("Tile-5"), simple_tile("Tile-6")],
                expand=True, spacing=theme.SPACE, padding=0),
        ], expand=True, spacing=theme.SPACE),
    ))


ft.run(main, view=ft.AppView.FLET_APP_WEB, host="127.0.0.1",
        port=8735, no_cdn=True)
