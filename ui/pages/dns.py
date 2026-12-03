"""DNS records manager page: list zones → records, add / edit / delete via API.

Talks directly to Cloudflare / Porkbun / DigitalOcean from the phone (no
server connection needed — DNS is an API call, not a shell job). Tokens
live encrypted in the vault.
"""
from __future__ import annotations

import flet as ft

from services import dns as D
from services.i18n import translate
from .. import theme
from ..components.common import empty_row, toast
from ..context import AppContext

_TYPES = ["A", "AAAA", "CNAME", "MX", "TXT", "NS", "SRV", "CAA"]


class DNSView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        self._t = lambda s: translate(s, ctx.store.data.language)  # noqa: E731
        self.provider_dd = ft.Dropdown(label=self._t("Provider"), on_select=lambda _: self.page.run_task(self.load_zones))
        self._refresh_providers()
        self.zone_dd = ft.Dropdown(label=self._t("Domain / zone"), on_select=lambda _: self.page.run_task(self.load_records))
        self.records = ft.Column(spacing=theme.SPACE_SM, controls=[])
        self.control = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, controls=[
            ft.Text(self._t("DNS records"), size=22, weight=ft.FontWeight.W_600),
            ft.Text(self._t("Manage DNS records at your provider. Closes the loop for mail + self-hosted "
                            "apps: publish the MX/SPF/DKIM/DMARC and app records the other tools generated."),
                    size=12, opacity=0.7),
            ft.Row([
                self.provider_dd,
                ft.TextButton(self._t("Manage providers"), icon=ft.Icons.MANAGE_ACCOUNTS,
                              on_click=lambda _: self._open_provider_dialog()),
            ], spacing=8),
            ft.Row([self.zone_dd,
                    ft.IconButton(ft.Icons.REFRESH, tooltip=self._t("Refresh"), on_click=lambda _: self.page.run_task(self.load_zones)),
                    ft.FilledButton(self._t("Add record"), icon=ft.Icons.ADD,
                                    on_click=lambda _: self._open_record_dialog())], spacing=8),
            self.records,
        ])

    # ---- providers ----
    def _refresh_providers(self) -> None:
        opts = []
        for i, p in enumerate(self.ctx.store.data.dns_providers):
            spec = D.provider_spec(p.get("kind", ""))
            opts.append(ft.DropdownOption(key=str(i), text=f"{p.get('name', spec.label if spec else p.get('kind'))} ({spec.label if spec else p.get('kind')})"))
        self.provider_dd.options = opts or [ft.DropdownOption(key="", text=self._t("(add a provider first)"))]
        self.provider_dd.value = opts[0].key if opts else None

    def _selected_provider(self):
        key = self.provider_dd.value
        if key is None or key == "":
            return None
        try:
            p = self.ctx.store.data.dns_providers[int(key)]
            return D.decrypt_provider_config(p, self.ctx.vault)
        except (ValueError, IndexError):
            return None

    # ---- zones ----
    async def load_zones(self) -> None:
        _t = self._t
        p = self._selected_provider()
        self.zone_dd.options = []
        self.zone_dd.value = None
        self.records.controls = []
        if p is None:
            self.zone_dd.options = [ft.DropdownOption(key="", text=_t("(add a provider first)"))]
            self.page.update()
            return
        data = await D.call(D.build_request("list_zones", p))
        zones = D.parse_zones(p, data)
        if not zones:
            self.zone_dd.options = [ft.DropdownOption(key="", text=_t("(no domains found)"))]
            if not D.api_ok(p, data):
                toast(self.page, _t("Provider call failed — check the token."), error=True)
        else:
            self.zone_dd.options = [ft.DropdownOption(key=f"{zid}|{zname}", text=zname) for zid, zname in zones]
        self.page.update()

    # ---- records ----
    async def load_records(self) -> None:
        _t = self._t
        p = self._selected_provider()
        sel = self.zone_dd.value
        if not p or not sel:
            return
        zid, zname = sel.split("|", 1)
        data = await D.call(D.build_request("list_records", p, zone_id=zid, domain=zname))
        recs = D.parse_records(p, data)
        if not recs:
            self.records.controls = [empty_row(ft.Icons.LIST_ALT, _t("No records (or the API call failed)."))]
        else:
            self.records.controls = [self._record_row(p, zid, zname, r, i) for i, r in enumerate(recs)]
        self.page.update()

    def _record_row(self, p, zid, zname, r: D.Record, idx: int) -> ft.Control:
        _t = self._t
        return ft.Container(border_radius=theme.RADIUS, padding=theme.SPACE,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            content=ft.Row([
                ft.Column([
                    ft.Text(f"{r.type}  {r.name}", weight=ft.FontWeight.W_600, no_wrap=True, max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(r.content, size=11, opacity=0.8, font_family="monospace", no_wrap=True,
                            max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    ft.Text(f"TTL {r.ttl}" + (" · proxied" if r.proxied else ""), size=10, opacity=0.6),
                ], spacing=0, expand=True),
                ft.IconButton(ft.Icons.EDIT, tooltip=_t("Edit"),
                              on_click=lambda _, r=r: self._open_record_dialog(existing=r, zid=zid, zname=zname)),
                ft.IconButton(ft.Icons.DELETE, tooltip=_t("Delete"),
                              on_click=lambda _, r=r: self.page.run_task(self._delete_record, zid, zname, r)),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER))

    # ---- add / edit ----
    def _open_record_dialog(self, existing: D.Record | None = None, zid: str = "", zname: str = "") -> None:
        _t = self._t
        p = self._selected_provider()
        if p is None:
            toast(self.page, _t("Pick a provider first."), error=True)
            return
        if not zid and not zname:
            sel = self.zone_dd.value
            if not sel:
                toast(self.page, _t("Pick a domain first."), error=True)
                return
            zid, zname = sel.split("|", 1)
        rtype = ft.Dropdown(label=_t("Type"), value=(existing.type if existing else "A"),
                            options=[ft.DropdownOption(key=t, text=t) for t in _TYPES])
        name = ft.TextField(label=_t("Name (or @ for root)"), value=(existing.name if existing else ""),
                            border_radius=theme.RADIUS_MD)
        content = ft.TextField(label=_t("Content"), value=(existing.content if existing else ""),
                               border_radius=theme.RADIUS_MD)
        ttl = ft.TextField(label=_t("TTL (seconds)"), value=str(existing.ttl if existing else 3600),
                           keyboard_type=ft.KeyboardType.NUMBER, border_radius=theme.RADIUS_MD)
        proxied = ft.Switch(label=_t("Proxied (Cloudflare)"), value=bool(existing and existing.proxied),
                            visible=(p.get("kind") == "cloudflare"))

        def save(_):
            self.page.pop_dialog()
            self.page.run_task(self._save_record, p, zid, zname, existing,
                               rtype.value or "A", name.value or "", content.value or "",
                               int(ttl.value or 3600), proxied.value)

        self.page.show_dialog(ft.AlertDialog(
            modal=True, title=ft.Text(_t("Edit record") if existing else _t("Add record"),
                                      weight=ft.FontWeight.W_600),
            content=ft.Column([rtype, name, content, ttl, proxied], tight=True, spacing=theme.SPACE_SM,
                              scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton(_t("Cancel"), on_click=lambda _: self.page.pop_dialog()),
                     ft.FilledButton(_t("Save"), on_click=save)]))

    async def _save_record(self, p, zid, zname, existing, rtype, name, content, ttl, proxied) -> None:
        _t = self._t
        if existing:
            # Cloudflare + DO support PUT; Porkbun has no update → delete + create.
            req = D.build_request("update_record", p, zone_id=zid, domain=zname,
                                  record_id=existing.id, type=rtype, name=name, content=content,
                                  ttl=ttl, proxied=proxied)
            if req:
                await D.call(req)
            else:
                await D.call(D.build_request("delete_record", p, zone_id=zid, domain=zname,
                                             record_id=existing.id))
                await D.call(D.build_request("create_record", p, zone_id=zid, domain=zname,
                                             type=rtype, name=name, content=content, ttl=ttl, proxied=proxied))
        else:
            await D.call(D.build_request("create_record", p, zone_id=zid, domain=zname,
                                         type=rtype, name=name, content=content, ttl=ttl, proxied=proxied))
        toast(self.page, _t("Saved."))
        await self.load_records()

    async def _delete_record(self, zid, zname, r: D.Record) -> None:
        _t = self._t
        p = self._selected_provider()
        if p is None:
            return
        if not await self.ctx.ask_yes_no(_t("Delete this record?"), f"{r.type} {r.name} = {r.content}", _t("Delete")):
            return
        await D.call(D.build_request("delete_record", p, zone_id=zid, domain=zname, record_id=r.id))
        toast(self.page, _t("Deleted."))
        await self.load_records()

    # ---- provider manager ----
    def _open_provider_dialog(self) -> None:
        _t = self._t
        s = self.ctx.store.data
        rows: list[ft.Control] = []
        for i, p in enumerate(s.dns_providers):
            spec = D.provider_spec(p.get("kind", ""))
            label = spec.label if spec else p.get("kind", "?")

            def edit(_e, idx=i):
                self.page.pop_dialog()
                self._open_provider_form(existing=s.dns_providers[idx], idx=idx)

            def delete(_e, idx=i):
                s.dns_providers.pop(idx)
                self.ctx.store.save()
                self.page.pop_dialog()
                self._refresh_providers()
                self._open_provider_dialog()

            rows.append(ft.Container(border_radius=theme.RADIUS, padding=theme.SPACE,
                bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                content=ft.Row([
                    ft.Column([ft.Text(p.get("name", label), weight=ft.FontWeight.W_600),
                               ft.Text(label, size=11, opacity=0.7)], expand=True, spacing=0),
                    ft.TextButton(_t("Edit"), on_click=edit),
                    ft.TextButton(_t("Delete"), on_click=delete),
                ])))
        rows.append(ft.FilledButton(_t("Add provider"), icon=ft.Icons.ADD,
                     on_click=lambda _: (self.page.pop_dialog(), self._open_provider_form())))
        if not s.dns_providers:
            rows.insert(0, ft.Text(_t("No DNS providers yet. Add a Cloudflare / Porkbun / DigitalOcean token to "
                                      "publish records from this app."), size=12, opacity=0.7))
        self.page.show_dialog(ft.AlertDialog(
            modal=True, title=ft.Text(_t("DNS providers"), weight=ft.FontWeight.W_600),
            content=ft.Column(rows, tight=True, spacing=theme.SPACE_SM, scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: self.page.pop_dialog())]))

    def _open_provider_form(self, existing=None, idx=None) -> None:
        from .. import theme as th
        _t = self._t
        s = self.ctx.store.data
        kind_dd = ft.Dropdown(label=_t("Provider"), value=(existing or {}).get("kind", "cloudflare"))
        for sp in D.PROVIDERS:
            kind_dd.options.append(ft.DropdownOption(key=sp.kind, text=sp.label))
        name_field = ft.TextField(label=_t("Name"), value=(existing or {}).get("name", ""),
                                  border_radius=th.RADIUS_MD)
        cfg_src = D.decrypt_provider_config(existing, self.ctx.vault).get("config", {}) if existing else {}
        fields_col = ft.Column(spacing=th.SPACE_SM, controls=[])
        field_map: dict[str, ft.TextField] = {}

        def sync():
            sp = D.provider_spec(kind_dd.value or "cloudflare")
            field_map.clear()
            fields_col.controls = []
            if not sp:
                return
            for key, label in sp.fields:
                f = ft.TextField(label=_t(label), value=str(cfg_src.get(key, "")),
                                 password=("key" in key or "token" in key),
                                 border_radius=th.RADIUS_MD)
                field_map[key] = f
                fields_col.controls.append(f)
            self.page.update()
        sync()

        def save(_):
            kind = kind_dd.value or "cloudflare"
            cfg = {k: (f.value or "").strip() for k, f in field_map.items()}
            p = {"kind": kind, "name": (name_field.value or "").strip() or kind, "config": cfg}
            err = D.validate_provider(p)
            if err:
                toast(self.page, err, error=True)
                return
            p = D.encrypt_provider_config(p, self.ctx.vault)
            if existing is not None and idx is not None:
                s.dns_providers[idx] = p
            else:
                s.dns_providers.append(p)
            self.ctx.store.save()
            self.page.pop_dialog()
            self._refresh_providers()
            self._open_provider_dialog()

        self.page.show_dialog(ft.AlertDialog(
            modal=True, title=ft.Text(_t("Edit provider") if existing else _t("Add provider"),
                                      weight=ft.FontWeight.W_600),
            content=ft.Column([kind_dd, name_field, fields_col], tight=True, spacing=th.SPACE_SM,
                              scroll=ft.ScrollMode.AUTO),
            actions=[ft.TextButton(_t("Cancel"), on_click=lambda _: self.page.pop_dialog()),
                     ft.FilledButton(_t("Save"), on_click=save)]))


def dns_page(ctx: AppContext) -> ft.Control:
    v = DNSView(ctx)
    return v.control
