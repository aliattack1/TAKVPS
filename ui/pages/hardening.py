"""Security Hardening page: one-tap SSH / firewall / updates / rootkit actions."""
from __future__ import annotations

import flet as ft

from services import hardening
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


def hardening_page(ctx: AppContext) -> ft.Control:
    """Browse the hardening catalog, apply an action, and review what's applied."""
    return wizard_page(
        ctx, tool_id="hardening",
        title="Hardening",
        catalog=hardening.CATALOG, module=hardening,
        icon=ft.Icons.SHIELD,
    )
