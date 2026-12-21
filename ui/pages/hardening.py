"""Security Hardening page: one-tap SSH / firewall / updates / rootkit actions.

v5 (#24): carries the "Export compliance report" action — gathers the
hardening catalog statuses, certificate inventory, firewall backend,
failed units and audit-chain verification into one shareable HTML.
"""
from __future__ import annotations

import flet as ft

from services import hardening
from services.i18n import translate
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


def hardening_page(ctx: AppContext) -> ft.Control:
    """Browse the hardening catalog, apply an action, and review what's applied."""
    wiz = wizard_page(
        ctx, tool_id="hardening",
        title="Hardening",
        catalog=hardening.CATALOG, module=hardening,
        icon=ft.Icons.SHIELD,
    )
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731

    async def _export(_e=None):
        from services import compliance
        page = ctx.page
        if ctx.ssh.status.value != "connected":
            from ..components.common import toast
            toast(page, _t("Connect to a server first."), error=True)
            return
        from ..components.common import toast
        toast(page, _t("Collecting report data…"))
        try:
            data = await compliance.collect(ctx.ssh, hardening)
        except Exception as e:  # noqa: BLE001
            toast(page, _t("Collection failed:") + f" {e}", error=True)
            return
        data["server"] = (ctx.active.name or ctx.active.host) if ctx.active else "server"
        try:
            results = ctx.activity.verify()
            data["audit"] = compliance.verify_summary(results)
        except Exception:  # noqa: BLE001
            data["audit"] = "not available"
        html_text = compliance.build_html(data)
        # save into the app's data dir + offer download
        from storage.settings import data_dir
        out = data_dir() / "compliance_report.html"
        out.write_text(html_text, "utf-8")
        try:
            page.launch_url(f"file://{out}") if hasattr(page, "launch_url") else None
        except Exception:  # noqa: BLE001
            pass
        toast(page, _t("Report saved:") + f" {out}")

    from .. import theme
    bar = ft.Container(
        padding=theme.SPACE, bgcolor=ft.Colors.SECONDARY_CONTAINER,
        border_radius=theme.RADIUS,
        content=ft.Row([
            ft.Icon(ft.Icons.FACT_CHECK, color=ft.Colors.PRIMARY),
            ft.Text(_t("Compliance report"), weight=ft.FontWeight.W_600, expand=True),
            ft.FilledTonalButton(_t("Export HTML"), icon=ft.Icons.SIM_CARD_DOWNLOAD,
                                 on_click=lambda e: ctx.page.run_task(_export, e)),
        ], spacing=10))
    # the wizard is a Column; wrap both in one column
    return ft.Column([bar, wiz], expand=True, spacing=theme.SPACE)
