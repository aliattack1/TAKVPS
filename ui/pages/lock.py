"""PIN lock screen. Full-page; replaces the app shell until the right PIN is entered.

v5 (#23): on Android with the native bridge in the APK, a fingerprint /
device-credential button appears above the PIN field. Biometrics are a
convenience gate only — the vault passphrase is what encrypts secrets.
"""
from __future__ import annotations

from typing import Callable

import flet as ft

from services.i18n import translate
from ..context import AppContext


def show_lock(ctx: AppContext, on_unlock: Callable[[], None]) -> None:
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    try:
        page.pop_dialog()                              # don't leave a dialog open over the lock screen
    except Exception:  # noqa: BLE001
        pass
    ctx.poller.set_active(False)
    page.controls.clear()
    page.navigation_bar = None
    page.drawer = None
    page.floating_action_button = None

    pin = ft.TextField(password=True, keyboard_type=ft.KeyboardType.NUMBER, max_length=8, autofocus=True,
                       text_align=ft.TextAlign.CENTER, width=220, hint_text="PIN")
    msg = ft.Text("", color=ft.Colors.ERROR, size=12)

    def unlocked() -> None:
        page.controls.clear()
        on_unlock()

    want_search = [False]   # v5 (#29): "Unlock & search" opens the palette after the PIN

    def maybe_search() -> None:
        if want_search[0]:
            want_search[0] = False
            try:
                from ..components.palette import open_palette
                open_palette(ctx)
            except Exception:  # noqa: BLE001
                pass

    def attempt(_=None) -> None:
        ok, wait = ctx.applock.check(pin.value or "")
        if ok:
            unlocked()
            maybe_search()
            return
        msg.value = f"Too many attempts. Try again in {wait} s." if wait else "Wrong PIN."
        pin.value = ""
        page.update()

    # ---- v5 (#23): biometric unlock (Android native bridge) ----
    bio_btn = ft.FilledTonalButton(
        _t("Unlock with fingerprint"), icon=ft.Icons.FINGERPRINT,
        visible=False, on_click=lambda _: page.run_task(_bio))

    async def _bio() -> None:
        from services import biometric as BIO
        bio_btn.disabled = True
        msg.value = _t("Confirm your fingerprint…")
        page.update()
        ok = await BIO.unlock_via_biometric(page)
        bio_btn.disabled = False
        if ok:
            msg.value = ""
            unlocked()
            maybe_search()
            return
        msg.value = _t("Biometric unlock unavailable — use your PIN.")
        page.update()

    from services import biometric as BIO
    if BIO.available():
        bio_btn.visible = True

    pin.on_submit = attempt

    def _unlock_search(_=None) -> None:
        want_search[0] = True
        try:
            pin.focus()
        except Exception:  # noqa: BLE001
            pass

    search_btn = ft.OutlinedButton(_t("Unlock & search"), icon=ft.Icons.SEARCH,
                                   on_click=_unlock_search)
    from services import biometric as BIO
    if BIO.available():
        bio_btn.visible = True

    page.add(ft.SafeArea(expand=True, content=ft.Column(
        [ft.Icon(ft.Icons.LOCK, size=56), ft.Text(_t("TAKVPS is locked"), size=20, weight=ft.FontWeight.W_600),
         bio_btn, pin, msg, search_btn,
         ft.FilledButton(_t("Unlock"), icon=ft.Icons.LOCK_OPEN, on_click=attempt)],
        alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, expand=True, spacing=14)))
    page.update()
