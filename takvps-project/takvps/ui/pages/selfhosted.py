"""Self-Hosted App Installer page."""
from __future__ import annotations

import flet as ft

from services import selfhosted as SH
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


def selfhosted_page(ctx: AppContext) -> ft.Control:
    """Browse the self-hosted app catalog, install, and manage instances."""
    return wizard_page(
        ctx, tool_id="selfhosted",
        title="Self-Hosted Apps",
        catalog=SH.CATALOG, module=SH,
        icon=ft.Icons.APPS,
    )
