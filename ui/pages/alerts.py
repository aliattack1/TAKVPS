"""Alerts: threshold + service-down notifications while the app is running.

v1.7 adds outbound notification channels (Telegram / Discord / ntfy /
Pushover / generic webhook) so alerts reach you even when the app is
backgrounded. Secrets are stored encrypted in the vault.
"""
from __future__ import annotations

import asyncio

import flet as ft

from core.fmt import time_ago
from services.alerts import Alert
from services.i18n import translate
from services.notifiers import (SPECS, build_request, decrypt_config,
                                dispatch, encrypt_config, spec_for,
                                validate_channel)
from .. import theme
from ..components.common import empty_row
from ..context import AppContext


def alerts_page(ctx: AppContext) -> ft.Control:
    s, page = ctx.store.data, ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731

    def on_enabled(e):
        s.alerts_enabled = e.control.value
        ctx.store.save()
        ctx.sync_alerts()

    def on_interval(e):
        s.alert_interval = int(e.control.value)
        ctx.store.save()

    def on_services(e):
        s.alert_services = [x.strip() for x in (e.control.value or "").split(",") if x.strip()][:20]
        ctx.store.save()

    # ---------------- v5 (#7): scheduled digests ----------------
    def _digest_hour() -> int:
        try:
            return max(0, min(23, int(s.digest_hour)))
        except (TypeError, ValueError):
            return 8

    def on_digest_period(e):
        s.digest_period = e.control.value or "off"
        ctx.store.save()

    def on_digest_hour(e):
        try:
            s.digest_hour = max(0, min(23, int(e.control.value)))
        except (TypeError, ValueError):
            s.digest_hour = 8
        ctx.store.save()

    async def _send_digest_now():
        """Manual digest: collect from the connected server (or fleet cache)
        and dispatch to all enabled channels."""
        from services.digests import ServerDigest, build_digest
        servers: list[ServerDigest] = []
        try:
            servers = await ctx.collect_digest_servers()
        except Exception:  # noqa: BLE001
            pass
        d = build_digest(s.digest_period if s.digest_period in ("daily", "weekly") else "weekly",
                         servers)
        chans = [decrypt_config(c, ctx.vault) for c in s.alert_channels]
        ok_any = False
        try:
            res = await dispatch(d, chans)
            ok_any = any(r[1] for r in res) if res else False
        except Exception:  # noqa: BLE001
            ok_any = False
        from ..components.common import toast as _toast
        _toast(page, translate("Digest sent ✓", lang) if ok_any
               else translate("No enabled channels — add one above.", lang), error=not ok_any)

    # ---------------- outbound channels ----------------
    chan_col = ft.Column(spacing=theme.SPACE_SM, controls=[])

    def render_channels():
        chans = s.alert_channels
        if not chans:
            chan_col.controls = [ft.Text(_t("No channels yet. Alerts only show inside the app until you add one."),
                                          size=12, opacity=0.7)]
            return
        cards = []
        for i, c in enumerate(chans):
            spec = spec_for(c.get("kind", ""))
            kind_label = spec.label if spec else c.get("kind", "?")

            def toggle(_e, idx=i):
                s.alert_channels[idx]["enabled"] = _e.control.value
                ctx.store.save()

            def edit(_e, idx=i):
                _open_channel_dialog(existing=s.alert_channels[idx], idx=idx)

            def delete(_e, idx=i):
                s.alert_channels.pop(idx)
                ctx.store.save()
                render_channels()
                page.update()

            def test(_e, idx=i):
                page.run_task(_test_channel, idx)

            cards.append(ft.Container(
                border_radius=theme.RADIUS, padding=theme.SPACE,
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons[spec.icon] if spec else ft.Icons.NOTIFICATIONS,
                                color=ft.Colors.PRIMARY, size=20),
                        ft.Text(c.get("name") or kind_label, weight=ft.FontWeight.W_600, expand=True),
                        ft.Switch(value=c.get("enabled", True), on_change=toggle),
                    ], spacing=6),
                    ft.Text(kind_label, size=11, opacity=0.7),
                    ft.Row([
                        ft.TextButton(_t("Test"), icon=ft.Icons.SEND, on_click=test),
                        ft.TextButton(_t("Edit"), on_click=edit),
                        ft.TextButton(_t("Delete"), on_click=delete),
                    ], spacing=0),
                ], spacing=2)))
        chan_col.controls = cards

    async def _test_channel(idx: int):
        c = decrypt_config(s.alert_channels[idx], ctx.vault)
        a = Alert("test", _t("Test alert from TAKVPS"), _t("If you see this, the channel works."),
                  level="info")
        try:
            res = await dispatch(a, [c])
            ok = res[0][1] if res else False
            msg = res[0][2] if res else "no result"
        except Exception as e:  # noqa: BLE001
            ok, msg = False, str(e)[:120]
        toast = (translate("Test sent ✓", lang) if ok
                 else translate("Test failed", lang) + f": {msg}")
        from ..components.common import toast as _toast
        _toast(page, toast, error=not ok)

    def _open_channel_dialog(existing: dict | None = None, idx: int | None = None):
        from .. import theme as th
        kind_dd = ft.Dropdown(
            label=_t("Channel type"),
            value=(existing or {}).get("kind", "telegram"),
            on_select=lambda _: _sync_fields())
        for sp in SPECS:
            kind_dd.options.append(ft.DropdownOption(key=sp.kind, text=sp.label))
        name_field = ft.TextField(label=_t("Name"), value=(existing or {}).get("name", ""),
                                  border_radius=th.RADIUS_MD)
        fields_col = ft.Column(spacing=th.SPACE_SM, controls=[])

        # pre-fill existing config (decrypted for editing)
        cfg_src = {}
        if existing:
            cfg_src = decrypt_config(existing, ctx.vault).get("config", {})

        field_map: dict[str, ft.TextField] = {}

        def _sync_fields():
            sp = spec_for(kind_dd.value or "telegram")
            field_map.clear()
            fields_col.controls = []
            if not sp:
                return
            for key, label in sp.fields:
                f = ft.TextField(label=_t(label), value=str(cfg_src.get(key, "")),
                                 password=("token" in key or "key" in key),
                                 can_reveal_password=("token" in key or "key" in key),
                                 border_radius=th.RADIUS_MD)
                field_map[key] = f
                fields_col.controls.append(f)
            page.update()

        _sync_fields()

        def save(_):
            kind = kind_dd.value or "telegram"
            cfg = {k: (f.value or "").strip() for k, f in field_map.items()}
            channel = {"kind": kind, "name": (name_field.value or "").strip() or kind,
                       "enabled": existing.get("enabled", True) if existing else True,
                       "config": cfg}
            err = validate_channel(channel)
            if err:
                from ..components.common import toast as _toast
                _toast(page, err, error=True)
                return
            # encrypt secrets before persisting
            channel = encrypt_config(channel, ctx.vault)
            if existing is not None and idx is not None:
                s.alert_channels[idx] = channel
            else:
                s.alert_channels.append(channel)
            ctx.store.save()
            page.pop_dialog()
            render_channels()
            page.update()

        page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text(_t("Edit channel") if existing else _t("Add channel"),
                          weight=ft.FontWeight.W_600),
            content=ft.Column([kind_dd, name_field, fields_col], tight=True,
                              spacing=th.SPACE_SM, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton(_t("Cancel"), on_click=lambda _: page.pop_dialog()),
                ft.FilledButton(_t("Save"), on_click=save),
            ]))

    render_channels()

    # ---------------- history ----------------
    hist = [ft.Container(border_radius=theme.RADIUS, padding=theme.SPACE, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                         content=ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.AMBER_700),
                                         ft.Column([ft.Text(a.title, weight=ft.FontWeight.W_600), ft.Text(a.detail, size=11, opacity=0.8),
                                                    ft.Text(time_ago(a.ts), size=10, opacity=0.6)], spacing=1, expand=True)]))
            for a in ctx.alert_history] or [empty_row(ft.Icons.NOTIFICATIONS_OFF, _t("No alerts yet."))]
    return ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, controls=[
        ft.Text(_t("Alerts"), size=22, weight=ft.FontWeight.W_600),
        ft.Switch(label=_t("Alert me about problems on the connected server"), value=s.alerts_enabled, on_change=on_enabled),
        ft.Dropdown(label=_t("Check every"), value=str(s.alert_interval), on_select=on_interval,
                    options=[ft.DropdownOption(key=str(k),
                                               text=_t("{n} seconds").format(n=k) if k < 60 else _t("{n} min").format(n=k // 60))
                             for k in (30, 60, 300)]),
        ft.TextField(label=_t("Services to watch (comma separated)"), value=", ".join(s.alert_services), on_change=on_services,
                     hint_text=_t("nginx, ssh, docker")),
        ft.Text(_t("Alerts fire at the CRITICAL thresholds set in Settings → Monitoring (CPU, RAM, disk), after two checks in a row, "
                   "then at most every 30 minutes per problem. A watched service that isn't active also alerts."), size=12, opacity=0.7),

        # ---- v1.7 outbound channels ----
        ft.Divider(),
        ft.Row([
            ft.Text(_t("Notification channels"), size=16, weight=ft.FontWeight.W_600, expand=True),
            ft.FilledButton(_t("Add channel"), icon=ft.Icons.ADD,
                            on_click=lambda _: _open_channel_dialog()),
        ]),
        chan_col,
        ft.Text(_t("Channels are contacted from your phone when an alert fires. Secrets are encrypted in the "
                   "vault. This is not 24/7 monitoring — it only works while the app is running."), size=11, opacity=0.6),

        # ---- v5 (#7): scheduled digests ----
        ft.Divider(),
        ft.Text(_t("Scheduled digest"), size=16, weight=ft.FontWeight.W_600),
        ft.Row([
            ft.Dropdown(label=_t("Period"), value=s.digest_period if s.digest_period in ("daily", "weekly", "off") else "off",
                        on_select=on_digest_period, expand=True,
                        options=[ft.DropdownOption(key="off", text=_t("Off")),
                                 ft.DropdownOption(key="daily", text=_t("Daily")),
                                 ft.DropdownOption(key="weekly", text=_t("Weekly"))]),
            ft.Dropdown(label=_t("Send at"), value=str(_digest_hour()),
                        on_select=on_digest_hour, width=130,
                        options=[ft.DropdownOption(key=str(h), text=f"{h:02d}:00") for h in range(24)]),
        ]),
        ft.Text(_t("A digest summarizes every configured server (health, load, disk, failed units, certificate "
                   "countdown, traffic budget) and sends it to all enabled channels. The app must be running "
                   "at the send hour; if the phone was asleep, the digest goes out on next launch."), size=12, opacity=0.7),
        ft.OutlinedButton(_t("Send a digest now"), icon=ft.Icons.MAIL,
                          on_click=lambda _: page.run_task(_send_digest_now)),

        ft.Container(border_radius=8, padding=10, bgcolor=ft.Colors.SECONDARY_CONTAINER, content=ft.Text(
            _t("Alerts only work while this app is running (Android may pause it in the background). This is not 24/7 monitoring, "
               "and nothing is installed on your server. Outbound channels send a message when an alert fires; "
               "in-app notifications still appear here."), size=12)),
        ft.FilledTonalButton(_t("Send a test alert"), icon=ft.Icons.NOTIFICATIONS,
                             on_click=lambda _: ctx.notify(_t("Test alert"), _t("This is how alerts look."))),
        ft.Text(_t("History"), size=14, weight=ft.FontWeight.W_600), *hist])
