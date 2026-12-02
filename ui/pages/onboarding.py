"""First-run onboarding page: a guided checklist that links to the tools a
fresh VPS needs, in order."""
from __future__ import annotations

import flet as ft

from services import onboarding as OB
from services.i18n import translate
from .. import theme
from ..context import AppContext


def onboarding_page(ctx: AppContext) -> ft.Control:
    s = ctx.store.data
    lang = s.language
    _t = lambda x: translate(x, lang)  # noqa: E731
    done = set(getattr(s, "onboarding_done", []))

    def save():
        try:
            s.onboarding_done = sorted(done)
        except AttributeError:
            pass
        ctx.store.save()

    def toggle(step_id, value):
        if value:
            done.add(step_id)
        else:
            done.discard(step_id)
        save()
        render()

    def render():
        body.controls.clear()
        n = len(done)
        body.controls.append(ft.Text(_t("{n}/{total} done").format(n=n, total=len(OB.STEPS)),
                                       size=14, weight=ft.FontWeight.W_600))
        body.controls.append(ft.ProgressBar(value=n / len(OB.STEPS) if OB.STEPS else 0))
        for st in OB.STEPS:
            is_done = st.id in done
            body.controls.append(ft.Container(
                border_radius=theme.RADIUS, padding=theme.SPACE,
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.CHECK_CIRCLE if is_done else ft.Icons.RADIO_BUTTON_UNCHECKED,
                                color=ft.Colors.GREEN if is_done else ft.Colors.OUTLINE, size=22),
                        ft.Text(st.title, weight=ft.FontWeight.W_600, expand=True),
                    ], spacing=8),
                    ft.Text(st.detail, size=12, opacity=0.8),
                    ft.Text(st.why, size=11, opacity=0.6, italic=True) if st.why else ft.Container(),
                    ft.Row([
                        ft.Switch(label=_t("Done"), value=is_done,
                                  on_change=lambda e, sid=st.id: toggle(sid, e.control.value)),
                        ft.FilledButton(_t("Open"), icon=ft.Icons.OPEN_IN_NEW,
                                        on_click=lambda _, tool=st.tool: ctx.navigate(tool)),
                    ], spacing=8),
                ], spacing=4)))
        try:
            ctx.page.update()
        except Exception:  # noqa: BLE001
            pass

    body = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, expand=True)
    render()
    return ft.Column([
        ft.Text(_t("Onboarding"), size=22, weight=ft.FontWeight.W_600),
        ft.Text(_t("Secure + baseline a fresh server in order. Each step opens the tool that does it."),
                size=12, opacity=0.7),
        body,
    ], expand=True)
