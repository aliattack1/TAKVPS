"""Game Server Manager page."""
from __future__ import annotations

import flet as ft

from services import game_servers as GS
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


def game_servers_page(ctx: AppContext) -> ft.Control:
    """Browse the game-server catalog, install, and manage instances."""
    return wizard_page(
        ctx, tool_id="game_servers",
        title="Game Servers",
        catalog=GS.CATALOG, module=GS,
        icon=ft.Icons.SPORTS_ESPORTS,
    )
