"""Mail Server Installer page."""
from __future__ import annotations

import flet as ft

from services import mail_server as MAIL
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


def mail_page(ctx: AppContext) -> ft.Control:
    """Browse the mail-server catalog, install, and manage instances."""
    return wizard_page(
        ctx, tool_id="mail",
        title="Mail Server",
        catalog=MAIL.CATALOG, module=MAIL,
        icon=ft.Icons.MAIL,
    )
