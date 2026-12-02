"""App Stacks page: multi-container compose (app + DB + cache)."""
from __future__ import annotations

import flet as ft

from services import stacks
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


def stacks_page(ctx: AppContext) -> ft.Control:
    """Browse curated multi-service stacks, install, and manage them as one unit."""
    return wizard_page(
        ctx, tool_id="stacks",
        title="App Stacks",
        catalog=stacks.CATALOG, module=stacks,
        icon=ft.Icons.VIEW_MODULE,
    )
