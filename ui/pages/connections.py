"""Connection manager: list, add/edit, test, duplicate, delete, import/export."""
from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path

import flet as ft

from core.errors import TakError
from core.fmt import time_ago
from core.ssh_client import Status
from services.i18n import translate
from storage.connections import ConnectionConfigError, ConnectionProfile, Secrets
from storage.vault import VaultError
from .. import theme
from ..components.common import confirm, empty_state, status_pill, toast
from ..context import AppContext

COLORS = ["#3B82F6", "#22C55E", "#EF4444", "#F59E0B", "#A855F7", "#14B8A6"]


def unique_tags(profiles) -> list[str]:
    """Every distinct tag across the given profiles, sorted alphabetically.

    Pure helper so tag aggregation is testable without a Flet page. Profiles
    without a ``tags`` attribute (or with an empty one) contribute nothing.
    """
    seen: set[str] = set()
    for p in profiles:
        for t in getattr(p, "tags", None) or []:
            t = t.strip()
            if t:
                seen.add(t)
    return sorted(seen)


def filter_by_tag(profiles, tag: str) -> list:
    """Profiles that carry ``tag`` (case-insensitive). Empty/blank tag → all.

    Pure helper paired with ``unique_tags``. Matching is case-insensitive so
    a filter chip for ``prod`` still matches a profile tagged ``Prod`` — the
    tags are free-form text the user typed, not enums.
    """
    if not tag or not tag.strip():
        return list(profiles)
    want = tag.strip().lower()
    return [p for p in profiles
            if any(t.strip().lower() == want for t in (getattr(p, "tags", None) or []))]


def sort_profiles(profiles, mode: str) -> list:
    """Sort profiles by ``mode``. Pure helper (testable without a Flet page).

      "name"   — A→Z by name (the default; matches ConnectionStore.list()).
      "recent" — most-recently-connected first (last_connected desc).
      "status" — health-grouped: seen within 24h → seen ever → never connected,
                 newest first within each group (mirrors the tile's status pill).

    Returns a new list; never mutates the input. Profiles without a
    ``last_connected`` attribute are treated as never-connected (rank last).
    Unknown modes fall back to "name" so a stale persisted mode never breaks
    the page.
    """
    import time as _time
    ps = list(profiles)
    if mode == "recent":
        return sorted(ps, key=lambda p: getattr(p, "last_connected", 0) or 0, reverse=True)
    if mode == "status":
        now = _time.time()

        def rank(p):
            lc = getattr(p, "last_connected", 0) or 0
            if lc > 0 and (now - lc) < 86400:
                return (0, -lc)   # active / seen < 24h — freshest first
            if lc > 0:
                return (1, -lc)   # stale — freshest first
            return (2, 0)         # never connected
        return sorted(ps, key=rank)
    return sorted(ps, key=lambda p: getattr(p, "name", "").lower())


def connections_page(ctx: AppContext) -> ft.Control:
    page = ctx.page
    profiles = ctx.conns.list()
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731

    def is_active(p: ConnectionProfile) -> bool:
        return bool(ctx.active and ctx.active.id == p.id and ctx.ssh.status is Status.CONNECTED)

    async def open_profile(p: ConnectionProfile):
        if is_active(p) or await ctx.connect(p):
            ctx.navigate("overview")

    def menu(p: ConnectionProfile) -> ft.Control:
        async def dup(_):
            ctx.conns.duplicate(p.id)
            ctx._export_for_widgets()
            ctx.refresh_ui()

        def delete(_):
            def do():
                ctx.conns.delete(p.id)
                ctx._export_for_widgets()
                ctx.refresh_ui()
            confirm(page, _t("Delete server?"),
                    f"'{p.name}' " + _t("and its saved credentials will be removed."),
                    do, yes_label=_t("Delete"))

        return ft.PopupMenuButton(items=[
            ft.PopupMenuItem(content=ft.Text(_t("Edit")), icon=ft.Icons.EDIT,
                             on_click=lambda _: open_editor(ctx, p)),
            ft.PopupMenuItem(content=ft.Text(_t("Duplicate")), icon=ft.Icons.CONTENT_COPY, on_click=dup),
            ft.PopupMenuItem(content=ft.Text(_t("Delete")), icon=ft.Icons.DELETE, on_click=delete)])

    def tile(p: ConnectionProfile) -> ft.Control:
        # Modern tile: colored left edge + name + target + tags + status pill
        # (instead of plain text + dot).
        active = is_active(p)
        sub = [ft.Text(p.target, size=12, opacity=0.7)]
        if p.tags:
            sub.append(ft.Text(" · ".join(p.tags), size=11, opacity=0.6))
        # 3-tier health badge:
        #   green   = currently connected (active session)
        #   amber   = connected within the last 24h but not active now
        #   muted   = never connected, or last seen > 24h ago (stale)
        import time as _time
        age = _time.time() - p.last_connected if p.last_connected else 0
        if active:
            status = status_pill(_t("Connected"), "ok", dot=True)
            dot_color = ft.Colors.GREEN
        elif p.last_connected > 0 and age < 86400:
            status = status_pill(f"{_t('Last connected')} {time_ago(p.last_connected)}",
                                 "warning", dot=False)
            dot_color = ft.Colors.AMBER
        elif p.last_connected > 0:
            status = status_pill(f"{_t('Last connected')} {time_ago(p.last_connected)}",
                                 "neutral", dot=False)
            dot_color = ft.Colors.OUTLINE
        else:
            status = status_pill(_t("Never connected"), "muted", dot=False)
            dot_color = ft.Colors.OUTLINE
        sub.append(status)
        # Show a lock icon on PIN-gated (production) servers so the extra
        # auth step is visible before tapping Connect.
        lock_icon = [ft.Icon(ft.Icons.LOCK, size=14, color=ft.Colors.ON_SURFACE_VARIANT,
                             tooltip=_t("Requires app PIN"))] if getattr(p, "requires_pin", False) else []

        async def tap(_):
            await open_profile(p)

        return ft.Container(
            border_radius=theme.RADIUS, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            padding=theme.SPACE, on_click=tap, ink=True, height=None,
            content=ft.Row([
                # Colored left edge — uses the user-picked accent for this server.
                ft.Container(width=6, height=56, border_radius=3, bgcolor=p.color),
                ft.Column([ft.Text(p.name, size=16, weight=ft.FontWeight.W_600), *sub],
                          spacing=2, expand=True),
                *lock_icon,
                # Active indicator dot — 3-tier color matches the status pill.
                ft.Icon(ft.Icons.CIRCLE, size=10, color=dot_color),
                menu(p)], vertical_alignment=ft.CrossAxisAlignment.CENTER))

    top = ft.Row([
        ft.Text(_t("Servers"), size=22, weight=ft.FontWeight.W_600, expand=True),
        ft.PopupMenuButton(items=[
            ft.PopupMenuItem(content=ft.Text(_t("Import connections")), icon=ft.Icons.UPLOAD,
                             on_click=lambda _: open_import(ctx)),
            ft.PopupMenuItem(content=ft.Text(_t("Export connections")), icon=ft.Icons.DOWNLOAD,
                             on_click=lambda _: page.run_task(do_export, ctx))]),
        ft.FilledButton(_t("Add"), icon=ft.Icons.ADD, on_click=lambda _: open_editor(ctx, None))], scroll=ft.ScrollMode.AUTO)

    # quick-connect recent servers bar.
    recent = [p for p in profiles if p.last_connected > 0]
    recent.sort(key=lambda p: p.last_connected, reverse=True)
    recent_bar = ft.Container(visible=False, padding=ft.Padding.symmetric(horizontal=theme.SPACE, vertical=2),
                              bgcolor=ft.Colors.TERTIARY_CONTAINER)
    if recent:
        chips: list[ft.Control] = [ft.Icon(ft.Icons.HISTORY, size=14, opacity=0.7)]
        for p in recent[:8]:
            chips.append(ft.Container(
                ink=True, on_click=lambda _, p=p: page.run_task(_quick_connect, ctx, p),
                padding=ft.Padding.symmetric(horizontal=8, vertical=3),
                border_radius=14, bgcolor=ft.Colors.PRIMARY_CONTAINER,
                content=ft.Row([
                    ft.Icon(ft.Icons.CIRCLE, size=8,
                            color=ft.Colors.GREEN if is_active(p) else ft.Colors.OUTLINE),
                    ft.Text(p.name, size=11, no_wrap=True),
                ], spacing=4)))
        recent_bar.visible = True
        recent_bar.content = ft.Row(chips, spacing=6, scroll=ft.ScrollMode.AUTO)

    # ---- tag filter bar (H8) + smart empty states (H2) ----
    # A horizontal row of filter chips: "All" + one per distinct tag. Tapping a
    # chip filters the list in place (no full page rebuild). `selected` is a
    # one-element list used as a mutable closure holder so chip callbacks can
    # update the active filter without re-binding.
    selected: list[str] = [""]
    sort_mode: list[str] = ["name"]
    tags = unique_tags(profiles)
    body_host = ft.Container(expand=True)

    def paint_body() -> None:
        """Re-render the server list (or an empty state) for the active sort + filter."""
        filtered = filter_by_tag(sort_profiles(profiles, sort_mode[0]), selected[0])
        if not filtered:
            if profiles:
                # A tag yielded no matches — offer to clear the filter.
                body_host.content = empty_state(
                    ft.Icons.FILTER_ALT_OFF, _t("No servers match this tag"),
                    _t("Clear the filter to see all servers."),
                    action_label=_t("Clear filter"),
                    on_action=lambda _: (selected.__setitem__(0, ""), paint_body()),
                    action_icon=ft.Icons.FILTER_ALT_OFF)
            else:
                # No servers at all — point the user at the Add button.
                body_host.content = empty_state(
                    ft.Icons.DNS, _t("No servers yet"),
                    _t("Tap Add to save your first server."),
                    action_label=_t("Add server"),
                    on_action=lambda _: open_editor(ctx, None))
        else:
            body_host.content = ft.ListView(
                [tile(p) for p in filtered], spacing=theme.SPACE, expand=True)
        try:
            page.update()
        except Exception:  # noqa: BLE001  (page not mounted yet during initial build)
            pass

    def filter_chip(label: str, tag: str) -> ft.Control:
        active = selected[0] == tag
        return ft.Container(
            ink=True,
            on_click=lambda _, t=tag: (selected.__setitem__(0, t), paint_body()),
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            border_radius=theme.RADIUS_PILL,
            bgcolor=ft.Colors.PRIMARY_CONTAINER if active else ft.Colors.SURFACE_CONTAINER_HIGH,
            content=ft.Text(label, size=12, weight=ft.FontWeight.W_600,
                            color=(ft.Colors.ON_PRIMARY_CONTAINER if active
                                   else ft.Colors.ON_SURFACE_VARIANT)))

    filter_bar = ft.Row(
        [filter_chip(_t("All"), "")] + [filter_chip(t, t) for t in tags],
        spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)
    # Only show the filter chips when there's at least one tag to filter by.
    filter_bar.visible = bool(tags)

    # Sort control — pairs with the tag filter so the user can both narrow AND
    # order the list. Lives on the same row as the filter chips; the whole row
    # is hidden when there's only one (or zero) servers, where sorting adds no
    # value. Persists only for the page's lifetime (a fresh view resets to
    # "name"), matching the filter's transient behaviour.
    sort_dd = ft.Dropdown(
        value=sort_mode[0], dense=True, width=150,
        options=[
            ft.DropdownOption(key="name", text=_t("Sort: Name")),
            ft.DropdownOption(key="recent", text=_t("Sort: Recent")),
            ft.DropdownOption(key="status", text=_t("Sort: Status")),
        ],
        on_select=lambda e: (sort_mode.__setitem__(0, sort_dd.value or "name"), paint_body()))
    controls_row = ft.Row([filter_bar, sort_dd], spacing=theme.SPACE_SM,
                          vertical_alignment=ft.CrossAxisAlignment.CENTER)
    controls_row.visible = len(profiles) > 1
    paint_body()

    return ft.Container(padding=theme.SPACE, expand=True,
                        content=ft.Column([top, recent_bar, controls_row, body_host],
                                          expand=True, spacing=theme.SPACE))


async def _quick_connect(ctx: AppContext, p: ConnectionProfile) -> None:
    """one-tap connect from the recent-servers bar."""
    if await ctx.connect(p):
        ctx.navigate("overview")


# ---------------------------------------------------------------- editor
def open_editor(ctx: AppContext, existing: ConnectionProfile | None) -> None:
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    p = existing or ConnectionProfile(name="", host="", username="root")
    others = [x for x in ctx.conns.list() if x.id != p.id]
    saved_pw = bool(existing and existing.password_enc)
    saved_key = bool(existing and existing.key_enc)

    name = ft.TextField(label=_t("Name"), value=p.name)
    host = ft.TextField(label=_t("Host or IP"), value=p.host, keyboard_type=ft.KeyboardType.URL)
    port = ft.TextField(label=_t("Port"), value=str(p.port), keyboard_type=ft.KeyboardType.NUMBER, width=100)
    user = ft.TextField(label=_t("Username"), value=p.username, expand=True)
    password = ft.TextField(label=_t("Password"), password=True, can_reveal_password=True,
                            hint_text=_t("Leave blank to keep saved") if saved_pw else _t("Blank = ask each time"))
    key = ft.TextField(label=_t("Private key (paste PEM)"), multiline=True, min_lines=3, max_lines=5,
                       hint_text=_t("Saved — paste to replace") if saved_key else "-----BEGIN OPENSSH PRIVATE KEY-----")
    passphrase = ft.TextField(label=_t("Key passphrase (optional)"), password=True, can_reveal_password=True,
                              hint_text=_t("Leave blank to keep saved") if (existing and existing.passphrase_enc) else None)
    jump = ft.Dropdown(label=_t("Jump host (optional)"), value=p.jump_id or "",
                       options=[ft.DropdownOption(key="", text=_t("None"))] +
                               [ft.DropdownOption(key=o.id, text=o.name) for o in others])
    tags = ft.TextField(label=_t("Tags (comma separated)"), value=", ".join(p.tags))
    color = [p.color]
    swatch_row = ft.Row(wrap=True)
    # per-server custom instructions for the AI assistant.
    ai_note = ft.TextField(
        label=_t("AI instructions for this server (optional)"),
        value=getattr(p, "ai_context", "") or "",
        multiline=True, min_lines=2, max_lines=4,
        hint_text=_t("e.g.") + " 'Production blog — don't restart nginx during 09:00–17:00 UTC'")
    # Per-server keep-alive tuning. The defaults (30s / 3) work for most
    # servers; users on flaky mobile networks can lower the interval or raise
    # the count so idle sessions don't get killed by NAT timeouts.
    ka_interval = ft.TextField(
        label=_t("Keep-alive interval (s)"),
        value=str(getattr(p, "keepalive_interval", 30)),
        keyboard_type=ft.KeyboardType.NUMBER, width=120,
        hint_text="30")
    ka_count = ft.TextField(
        label=_t("Max unanswered"),
        value=str(getattr(p, "keepalive_count_max", 3)),
        keyboard_type=ft.KeyboardType.NUMBER, width=120,
        hint_text="3")
    # v5 (#8): monthly traffic quota (GB). Warn/digest lines come from
    # services/traffic_budgets.py; 0/blank = no budget for this server.
    _budget_gb = float(ctx.store.data.traffic_budgets.get(p.id, 0) or 0)
    budget_field = ft.TextField(
        label=_t("Monthly traffic budget (GB, optional)"),
        value=str(int(_budget_gb)) if _budget_gb else "",
        keyboard_type=ft.KeyboardType.NUMBER,
        hint_text="2000")
    # SOCKS proxy — route the SSH connection through a proxy (e.g. to escape
    # networks that block direct port 22). Empty = direct connection.
    socks_field = ft.TextField(
        label=_t("SOCKS proxy (optional)"),
        value=getattr(p, "socks_proxy", "") or "",
        hint_text="socks5://127.0.0.1:1080")
    # Require the app PIN before connecting to this server.
    requires_pin_sw = ft.Switch(
        label=_t("Require app PIN before connecting"),
        value=getattr(p, "requires_pin", False))
    result = ft.Text("", size=12)

    def draw_swatches():
        swatch_row.controls = [
            ft.Container(width=40, height=40, border_radius=20, bgcolor=c, data=c,
                         border=ft.Border.all(3, ft.Colors.ON_SURFACE) if c == color[0] else None,
                         on_click=pick_color) for c in COLORS]

    def pick_color(e):
        color[0] = e.control.data
        draw_swatches()
        page.update()

    pw_box = ft.Column([password], visible=p.auth == "password")
    async def import_key(_):
        try:
            picker = ft.FilePicker()
            page.services.append(picker)
            page.update()
            files = await picker.pick_files(dialog_title=_t("Select private key file"))
            if files:
                key.value = Path(files[0].path).read_text("utf-8")
                page.update()
        except Exception:  # noqa: BLE001
            toast(page, _t("Could not read that file. Paste the key text instead."), error=True)

    # in-app SSH key generation. Generates an ed25519 key pair
    # (the modern default) and fills the private-key field; the public key is
    # shown in a dialog so the user can install it on the server.
    def generate_key(_=None):
        from services.sshkeygen import (DEFAULT_ALG, DEFAULT_RSA_BITS, SUPPORTED_ALGS,
                                         default_comment, generate_keypair)
        alg_dd = ft.Dropdown(label=_t("Algorithm"), value=DEFAULT_ALG, expand=True,
                            options=[ft.DropdownOption(key=a, text=a) for a in SUPPORTED_ALGS])
        comment_field = ft.TextField(label=_t("Comment (optional)"),
                                       value=default_comment(p.username, p.host),
                                       dense=True, expand=True)
        result_text = ft.Text("", size=11, selectable=True)

        def do_generate(_=None):
            from services.sshkeygen import generate_keypair
            alg = alg_dd.value or DEFAULT_ALG
            comment = (comment_field.value or "").strip()
            try:
                gen = generate_keypair(algorithm=alg, comment=comment)
            except (ValueError, ImportError) as e:
                result_text.value = f"✗ {e}"
                result_text.color = ft.Colors.ERROR
                page.update()
                return
            # Fill the private-key field with the generated key.
            key.value = gen.private_key
            # Show the public key + fingerprint so the user can install it.
            result_text.value = (
                f"✓ Generated {gen.algorithm} key.\n"
                f"Fingerprint: {gen.fingerprint}\n\n"
                f"Public key (add this to ~/.ssh/authorized_keys on the server):\n"
                f"{gen.public_key}"
            )
            result_text.color = ft.Colors.GREEN
            page.update()

        dlg = ft.AlertDialog(
            scrollable=True,
            title=ft.Text(_t("Generate SSH key pair")), modal=True,
            content=ft.Container(width=min(420, (page.width or 400) - 32), content=ft.Column([
                ft.Text(_t("Generates a new key pair in OpenSSH format. The private key will fill the connection editor's key field; the public key below must be installed on the server before you can connect."),
                         size=12, opacity=0.7),
                ft.Row([alg_dd, comment_field], spacing=8),
                ft.FilledTonalButton(_t("Generate"), icon=ft.Icons.KEY, on_click=do_generate),
                result_text,
            ], scroll=ft.ScrollMode.AUTO, tight=True)),
            actions=[
                ft.TextButton(_t("Install on server…"), on_click=lambda _: _install_generated_key(page, ctx, result_text)),
                ft.TextButton(_t("Done"), on_click=lambda _: page.pop_dialog()),
            ])
        page.show_dialog(dlg)

    def _install_generated_key(page, ctx, result_text):
        """Parse the public key from the result_text and install it on the server
        via the existing authorized_keys flow. Only available when connected."""
        from services.sshkeygen import public_key_for_authorized_keys
        # Extract the public key line from the result text.
        lines = (result_text.value or "").splitlines()
        pub_line = ""
        for ln in lines:
            if ln.startswith("ssh-"):
                pub_line = ln.strip()
                break
        if not pub_line:
            toast(page, _t("Generate a key first."), error=True)
            return
        if ctx.ssh.status.value != "connected":
            toast(page, _t("Connect to a server first, then use this to install the key."),
                  error=True)
            return
        page.run_task(_install_key_on_server, ctx, pub_line)

    async def _install_key_on_server(ctx, pub_key_line):
        """Install the public key on the currently-connected server's user account."""
        from services.sshkeygen import install_command, is_already_installed
        from services.users import validate_new_key, parse_authorized_keys
        from core.errors import TakError
        # Read the current authorized_keys for the logged-in user.
        home = ctx.ssh.home if ctx.ssh.status.value == "connected" else "/"
        auth_file = f"{home.rstrip('/')}/.ssh/authorized_keys"
        try:
            r = await ctx.ssh.run(f"cat {auth_file} 2>/dev/null || true", timeout=10)
            existing_text = r.stdout
        except TakError as e:
            toast(ctx.page, e.message, error=True)
            return
        # Check it's not already installed.
        if is_already_installed(existing_text, pub_key_line):
            toast(ctx.page, _t("That key is already authorized on this server."))
            return
        # Validate the key format.
        parsed, err = validate_new_key(pub_key_line, parse_authorized_keys(existing_text))
        if err:
            toast(ctx.page, err, error=True)
            return
        # Confirm before writing.
        if not await ctx.safe_confirm(_t("Install public key"),
                                       f"Append this key to {auth_file}?\n\n{pub_key_line}"):
            return
        # Install: mkdir + append.
        mkdir_cmd, append_cmd = install_command(home, pub_key_line)
        try:
            await ctx.ssh.run(mkdir_cmd, timeout=10)
            await ctx.ssh.run(append_cmd, timeout=10)
        except TakError as e:
            toast(ctx.page, e.message, error=True)
            return
        ctx.log_action(f"install authorized_keys for {home}", 0, "action")
        toast(ctx.page, f"✓ Public key installed. You can now connect with the new key.")

    key_box = ft.Column([key,
                         ft.Row([
                             ft.TextButton(_t("Import key file"), icon=ft.Icons.FILE_OPEN, on_click=import_key),
                             ft.TextButton(_t("Generate new…"), icon=ft.Icons.KEY, on_click=generate_key),
                         ], spacing=8),
                         passphrase], visible=p.auth == "key")
    auth = ft.SegmentedButton(
        selected=[p.auth],
        segments=[ft.Segment(value="password", label=ft.Text(_t("Password"))),
                  ft.Segment(value="key", label=ft.Text(_t("SSH key")))],
        on_change=lambda e: (setattr(pw_box, "visible", "password" in e.control.selected),
                             setattr(key_box, "visible", "key" in e.control.selected), page.update()))
    draw_swatches()

    def collect() -> tuple[ConnectionProfile, Secrets]:
        try:
            prt = int(port.value)
        except ValueError:
            prt = 0
        try:
            ka_i = max(0, int(ka_interval.value or 30))
        except ValueError:
            ka_i = 30
        try:
            ka_c = max(1, int(ka_count.value or 3))
        except ValueError:
            ka_c = 3
        prof = replace(p, name=name.value.strip(), host=host.value.strip(), port=prt,
                       username=user.value.strip(), auth=next(iter(auth.selected)),
                       tags=[t.strip() for t in tags.value.split(",") if t.strip()],
                       color=color[0], jump_id=jump.value or "",
                       ai_context=(ai_note.value or "").strip(),
                       keepalive_interval=ka_i, keepalive_count_max=ka_c,
                       socks_proxy=(socks_field.value or "").strip(),
                       requires_pin=bool(requires_pin_sw.value))
        sec = Secrets(password=password.value or None,
                      private_key=(key.value.strip() + "\n") if key.value.strip() else None,
                      passphrase=passphrase.value or None)
        return prof, sec

    async def test(_):
        try:
            prof, sec = collect()
            ctx.conns.validate(prof)
            if not await ctx.ensure_unlocked():
                return
            creds = ctx.conns.credentials(prof, ctx.vault, sec)
            if not await ctx.fill_password(creds, prof.auth):
                return
        except (ConnectionConfigError, VaultError) as e:
            result.value, result.color = f"✗ {e}", ft.Colors.ERROR
            page.update()
            return
        result.value, result.color = _t("Testing…"), None
        page.update()
        ok, msg = await ctx.test(creds)
        result.value = ("✓ " if ok else "✗ ") + msg
        result.color = ft.Colors.GREEN if ok else ft.Colors.ERROR
        page.update()

    async def save(_):
        prof, sec = collect()
        try:
            ctx.conns.validate(prof)
            has_secret = any(v is not None for v in (sec.password, sec.private_key, sec.passphrase))
            if has_secret and not await ctx.ensure_unlocked():
                return
            ctx.conns.save(prof, sec if has_secret else None, ctx.vault)
            # v5 (#8): persist the traffic budget (0 = remove).
            try:
                gb = int(float(budget_field.value or 0))
            except ValueError:
                gb = 0
            if gb > 0:
                ctx.store.data.traffic_budgets[prof.id] = gb
            else:
                ctx.store.data.traffic_budgets.pop(prof.id, None)
            ctx.store.save()
            ctx._export_for_widgets()
        except (ConnectionConfigError, VaultError) as e:
            toast(page, str(e), error=True)
            return
        page.pop_dialog()
        ctx.refresh_ui()

    page.show_dialog(ft.AlertDialog(
                title=ft.Text(_t("Edit server") if existing else _t("Add server")), scrollable=True,
        content=ft.Container(width=340, content=ft.Column(
            [name, host, ft.Row([user, port]), auth, pw_box, key_box, jump, tags,
             ft.Text(_t("Color"), size=12, opacity=0.7), swatch_row,
             ft.Divider(height=1),
             ft.Text(_t("AI instructions"), size=12, opacity=0.7),
             ai_note,
             ft.Text(_t("Added to the AI assistant's system prompt when this server is active. Use it for hard constraints the model should never violate."),
                     size=11, opacity=0.6),
             ft.Divider(height=1),
             ft.Text(_t("Connection"), size=12, opacity=0.7),
             ft.Row([ka_interval, ka_count], spacing=theme.SPACE),
             socks_field,
             requires_pin_sw,
             budget_field,
             ft.Text(_t("Keep-alive packets keep idle sessions alive across NAT/firewall timeouts. SOCKS proxy routes the connection through a relay (useful when port 22 is blocked). The PIN gate re-prompts for the app PIN before connecting. The traffic budget warns at 80% / 95% and appears in the scheduled digest."),
                     size=11, opacity=0.6),
             result],
            tight=True, spacing=theme.SPACE)),
        actions=[ft.TextButton(_t("Test"), on_click=test),
                 ft.TextButton(_t("Cancel"), on_click=lambda _: page.pop_dialog()),
                 ft.FilledButton(_t("Save"), on_click=save)]))


# ---------------------------------------------------------------- import / export
async def do_export(ctx: AppContext) -> None:
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    if not ctx.conns.list():
        toast(page, _t("Nothing to export."))
        return
    pw = await ctx.ask_text(_t("Export connections"),
                            _t("Choose an export passphrase (min 8 chars)"), password=True, ok=_t("Export"))
    if pw is None:
        return
    if len(pw) < 8:
        toast(page, _t("Passphrase must be at least 8 characters."), error=True)
        return
    try:
        if not await ctx.ensure_unlocked():
            return
        blob = await asyncio.to_thread(ctx.conns.export_encrypted, ctx.vault, pw)
    except (VaultError, ConnectionConfigError) as e:
        toast(page, str(e), error=True)
        return
    page.show_dialog(ft.AlertDialog(
        scrollable=True,
        title=ft.Text(_t("Encrypted export")),
        content=ft.Column([
            ft.Text(_t("Long-press the text to select and copy it. It contains your saved credentials, encrypted with the passphrase you just chose. Keep that passphrase safe."), size=12),
            ft.TextField(value=blob, multiline=True, min_lines=4, max_lines=6, read_only=True)],
            tight=True, width=340),
        actions=[ft.FilledButton(_t("Close"), on_click=lambda _: page.pop_dialog())]))


def open_import(ctx: AppContext) -> None:
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    text = ft.TextField(label=_t("Paste export text"), multiline=True, min_lines=4, max_lines=6)
    pw = ft.TextField(label=_t("Export passphrase"), password=True, can_reveal_password=True)

    async def do(_):
        try:
            if not await ctx.ensure_unlocked():
                return
            created = await asyncio.to_thread(ctx.conns.import_encrypted, text.value, pw.value, ctx.vault)
        except (VaultError, ConnectionConfigError) as e:
            toast(page, str(e), error=True)
            return
        page.pop_dialog()
        ctx.refresh_ui()
        toast(page, f"Imported {len(created)} server(s).")

    page.show_dialog(ft.AlertDialog(
                title=ft.Text(_t("Import connections")), scrollable=True,
        content=ft.Container(width=340, content=ft.Column([text, pw], tight=True)),
        actions=[ft.TextButton(_t("Cancel"), on_click=lambda _: page.pop_dialog()),
                 ft.FilledButton(_t("Import"), on_click=do)]))
