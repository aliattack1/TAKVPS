"""Tests for the Service Installer framework and its four tool catalogs.

Validates that every catalog entry has the required fields populated
(name, description, hardware requirements, ports, install steps) and
that the shared helpers produce sane shell commands.
"""
from __future__ import annotations

import pytest

from services import (game_servers, mail_server, selfhosted as selfhosted_mod,
                      static_sites)
from services.runner import Step
from services.service_installer import (CatalogEntry, Instance, InstanceStore,
                                        docker_run_cmd, download_cmd, mkdir_cmd,
                                        new_instance_id, open_ports_cmd,
                                        parse_status, substitute, systemd_unit)


# ---------------------------------------------------------------------------
# Catalog integrity — every entry has the required user-facing fields.
# ---------------------------------------------------------------------------

ALL_CATALOGS = [
    ("game_servers", game_servers.CATALOG),
    ("selfhosted", selfhosted_mod.CATALOG),
    ("mail", mail_server.CATALOG),
    ("static_sites", static_sites.CATALOG),
]


@pytest.mark.parametrize("tool,catalog", ALL_CATALOGS)
def test_catalog_entries_have_required_fields(tool, catalog):
    """Every entry shown to the user has a description + hardware reqs + ports."""
    assert catalog, f"{tool} catalog is empty"
    for e in catalog:
        assert isinstance(e, CatalogEntry)
        assert e.id and e.name, f"{tool}: entry missing id/name"
        assert e.description, f"{tool}.{e.id}: missing short description"
        assert e.long_description and len(e.long_description) > 80, (
            f"{tool}.{e.id}: long description too short")
        # Hardware requirements are shown BEFORE install — they must be sane.
        assert e.ram_mb >= 64, f"{tool}.{e.id}: RAM too low ({e.ram_mb})"
        assert e.disk_mb >= 50, f"{tool}.{e.id}: disk too low ({e.disk_mb})"
        assert e.cpu_cores > 0, f"{tool}.{e.id}: CPU cores must be positive"
        assert e.license, f"{tool}.{e.id}: license not set"
        # Lifecycle commands. static_sites has no per-entry install_steps
        # (they're built per-instance from the deploy form), so skip that
        # check for it. The other tools must have install_steps.
        if tool != "static_sites":
            assert e.install_steps, f"{tool}.{e.id}: no install steps"
            assert all(isinstance(s, Step) for s in e.install_steps)
            assert e.start_cmd and e.stop_cmd and e.status_cmd, (
                f"{tool}.{e.id}: missing lifecycle commands")


@pytest.mark.parametrize("tool,catalog", ALL_CATALOGS)
def test_catalog_ids_are_unique(tool, catalog):
    ids = [e.id for e in catalog]
    assert len(ids) == len(set(ids)), f"{tool}: duplicate ids: {ids}"


@pytest.mark.parametrize("tool,catalog", ALL_CATALOGS)
def test_by_id_lookups_work(tool, catalog):
    mod = {"game_servers": game_servers, "selfhosted": selfhosted_mod,
           "mail": mail_server, "static_sites": static_sites}[tool]
    for e in catalog:
        found = mod.by_id(e.id)
        assert found is not None and found.id == e.id


def test_game_catalog_no_steam_only_games():
    """The user explicitly excluded SteamCMD-only games. Verify the
    well-known Steam-only titles aren't in the game catalog."""
    steam_only = {"valheim", "palworld", "rust", "ark", "csgo", "cs2",
                  "7d2d", "dayz", "gmod", "satisfactory", "dst", "project-zomboid",
                  "core-keeper", "v-rising"}
    ids = {e.id for e in game_servers.CATALOG}
    assert not (ids & steam_only), f"Steam-only games leaked in: {ids & steam_only}"


def test_selfhosted_catalog_is_long():
    """The user asked for a 'pretty long list' of self-hosted apps."""
    assert len(selfhosted_mod.CATALOG) >= 50


def test_mail_catalog_has_multiple_hosts():
    """The user asked for 'different mail hosts'. Mailcow, Mailu, Stalwart,
    Maddy, and the classic apt stack should all be present."""
    ids = {e.id for e in mail_server.CATALOG}
    assert {"mailcow", "mailu", "stalwart", "maddy"} <= ids


def test_mail_catalog_auto_opens_standard_ports():
    """Auto port management: every mail entry's install plan opens its
    declared ports via ufw, and SSH is always re-allowed first.

    Postal is outbound-only (no IMAP/POP3) so it doesn't declare 110/143/
    465/587/993/995 — but it must still open the ports it does declare.
    """
    for e in mail_server.CATALOG:
        # Every entry has a step that opens ports with ufw.
        port_steps = [s for s in e.install_steps if "ufw allow" in s.cmd]
        assert port_steps, f"{e.id}: no ufw port-opening step"
        # SSH is always re-allowed first so a bad rule can't lock the user out.
        joined = " ".join(s.cmd for s in port_steps)
        assert "ufw allow 22/tcp" in joined, f"{e.id}: ufw step doesn't protect SSH"
        # Every port the entry declares must be opened.
        for p in e.ports:
            assert f"ufw allow {p}/tcp" in joined, f"{e.id}: port {p} not opened by ufw"


def test_mail_inbound_stacks_have_all_mail_ports():
    """The full inbox stacks (Mailcow, Mailu, Stalwart, Maddy, classic apt)
    open the full standard mail port set. Postal is excluded — outbound-only."""
    mail_ports = {25, 80, 443, 110, 143, 465, 587, 993, 995}
    inbound = [e for e in mail_server.CATALOG if e.id != "postal"]
    for e in inbound:
        assert mail_ports <= set(e.ports), f"{e.id}: missing mail ports"


def test_static_sites_has_generators():
    """Static site deployer supports the popular generators."""
    ids = {g.id for g in static_sites.GENERATORS}
    assert {"hugo", "jekyll", "astro", "eleventy", "vite", "mkdocs"} <= ids


# ---------------------------------------------------------------------------
# Command helpers — produce sane shell, protect SSH.
# ---------------------------------------------------------------------------

def test_open_ports_cmd_protects_ssh():
    cmd = open_ports_cmd([25565, 80])
    # SSH port 22 is always re-allowed first.
    assert "ufw allow 22/tcp" in cmd
    assert "ufw allow 25565/tcp" in cmd
    assert "ufw allow 80/tcp" in cmd


def test_open_ports_cmd_empty_is_noop():
    assert open_ports_cmd([]) == "true"


def test_systemd_unit_writes_unit_file():
    cmd = systemd_unit("foo", "/bin/foo -bar", working_dir="/opt/foo",
                       description="Foo server")
    assert "/etc/systemd/system/foo.service" in cmd
    assert "ExecStart=/bin/foo -bar" in cmd
    assert "WorkingDirectory=/opt/foo" in cmd
    assert "systemctl daemon-reload" in cmd
    assert "systemctl enable foo" in cmd


def test_docker_run_cmd_idempotent_and_named():
    cmd = docker_run_cmd("app", "image:latest", [80, 443],
                         {"/host/data": "/data"}, {"FOO": "bar"})
    # Removes any existing container with the same name first.
    assert "docker rm -f app" in cmd
    assert "--name app" in cmd
    assert "--restart unless-stopped" in cmd
    assert "-p 80:80" in cmd and "-p 443:443" in cmd
    assert "-v /host/data:/data" in cmd
    assert "-e FOO=bar" in cmd


def test_download_cmd_tar():
    cmd = download_cmd("https://x/y.tar.gz", "/tmp/y.tar.gz", "tar.gz")
    assert "curl -fsSL" in cmd and "/tmp/y.tar.gz" in cmd
    assert "tar -xzf" in cmd


def test_parse_status_states():
    assert parse_status("active")["running"] is True
    assert parse_status("inactive")["running"] is False
    assert parse_status("failed")["running"] is False
    assert parse_status("Up 2 hours")["running"] is True
    assert parse_status("Exited (0)")["running"] is False
    assert parse_status("")["state"] == "unknown"


def test_substitute_placeholders():
    inst = Instance(id="i1", catalog_id="mindustry", tool="game_servers",
                    name="Survival", install_path="/opt/mindustry")
    out = substitute("systemctl start {name} --root {path}", inst)
    assert "Survival" in out and "/opt/mindustry" in out


# ---------------------------------------------------------------------------
# InstanceStore persistence.
# ---------------------------------------------------------------------------

def test_instance_store_roundtrip(tmp_path):
    store = InstanceStore(path=tmp_path / "inst.json")
    assert store.all() == []
    inst = Instance(id=new_instance_id("mindustry"), catalog_id="mindustry",
                    tool="game_servers", name="Test", install_path="/opt/m",
                    ports=[6567], connection_id="conn1")
    store.add(inst)
    # Re-open the store from disk — should still see the instance.
    store2 = InstanceStore(path=tmp_path / "inst.json")
    assert len(store2.all()) == 1
    assert store2.get(inst.id).name == "Test"
    # Filtering by tool + connection.
    assert len(store2.for_tool_and_connection("game_servers", "conn1")) == 1
    assert len(store2.for_tool_and_connection("game_servers", "other")) == 0
    # Remove.
    store2.remove(inst.id)
    assert store2.all() == []


# ---------------------------------------------------------------------------
# Static sites deploy pipeline.
# ---------------------------------------------------------------------------

def test_static_deploy_pipeline_has_clone_build_stage_serve():
    gen = static_sites.gen_by_id("hugo")
    steps = static_sites.deploy_steps("blog", gen,
                                      "https://github.com/me/blog.git", "main",
                                      "blog.example.org", use_caddy=True)
    names = " ".join(s.name for s in steps)
    assert "Clone repository" in names
    assert "Build with Hugo" in names
    assert "Stage output" in names
    assert "Add Caddy site block" in names
    assert "Reload Caddy" in names
    # The Caddy block must reference the domain.
    caddy_step = next(s for s in steps if "Caddy site block" in s.name)
    assert "blog.example.org" in caddy_step.cmd


def test_static_deploy_nginx_branch():
    gen = static_sites.gen_by_id("mkdocs")
    steps = static_sites.deploy_steps("docs", gen, "https://x.git", "main",
                                      "docs.example.org", use_caddy=False)
    names = " ".join(s.name for s in steps)
    assert "nginx server block" in names
    assert "Reload nginx" in names


# ---------------------------------------------------------------------------
# Mail DNS record generation.
# ---------------------------------------------------------------------------

def test_mail_dns_records_include_spf_dmarc_dkim_mx():
    recs = mail_server.dns_records_for("example.org", host_ip="1.2.3.4")
    types = {r.type for r in recs}
    assert "MX" in types and "TXT" in types and "A" in types
    txt_values = " ".join(r.value for r in recs if r.type == "TXT")
    assert "v=spf1" in txt_values
    assert "v=DMARC1" in txt_values
    assert "v=DKIM1" in txt_values


# ---------------------------------------------------------------------------
# UI wiring — exercise the wizard's connected render + detail dialog so the
# Flet control graph is regression-tested, not just the pure helpers.
# ---------------------------------------------------------------------------

class _StubStatus:
    value = "connected"


class _StubSSH:
    status = _StubStatus()


class _StubActive:
    id = "conn-test"
    name = "test-server"


class _StubStoreData:
    language = "en"


class _StubStore:
    data = _StubStoreData()


class _StubPage:
    """Minimal page stub: records dialogs shown and width."""
    def __init__(self):
        self.dialogs = []
        self._width = 400
        self._toasts = []
    def update(self):
        pass
    def show_dialog(self, dlg):
        self.dialogs.append(dlg)
    def pop_dialog(self):
        if self.dialogs:
            self.dialogs.pop()
    def run_task(self, fn, *a, **k):
        # Don't actually run async tasks in tests — just record.
        pass
    @property
    def width(self):
        return self._width


class _StubCtx:
    """Stub AppContext with just the surface the wizard touches."""
    def __init__(self):
        self.store = _StubStore()
        self.active = _StubActive()
        self.ssh = _StubSSH()
        self.page = _StubPage()
    async def safe_run(self, cmd, timeout=30, sudo=False, input_text=None):
        # Return a fake result so load() status checks don't crash.
        from core.ssh_client import RunResult
        return RunResult(stdout="active", stderr="", exit_code=0)
    async def safe_confirm(self, title, detail=""):
        return False
    async def run_privileged(self, cmd, timeout=60, input_text=None, log_as=None):
        from core.ssh_client import RunResult
        return RunResult(stdout="ok", stderr="", exit_code=0)
    async def ask_typed(self, title, body, word):
        return False
    async def open_url(self, url):
        pass


def _build_wizard(tool_id, title, catalog, module):
    from ui.components.installer_wizard import InstallerWizard
    import flet as ft
    ctx = _StubCtx()
    icon = {"game_servers": ft.Icons.SPORTS_ESPORTS, "selfhosted": ft.Icons.APPS,
            "mail": ft.Icons.MAIL, "static_sites": ft.Icons.WEB}[tool_id]
    return InstallerWizard(ctx, tool_id, title, catalog, module, icon=icon), ctx


@pytest.mark.parametrize("tool_id,title,catalog,module", [
    ("game_servers", "Game Servers", game_servers.CATALOG, game_servers),
    ("selfhosted", "Self-Hosted Apps", selfhosted_mod.CATALOG, selfhosted_mod),
    ("mail", "Mail Server", mail_server.CATALOG, mail_server),
    ("static_sites", "Static Sites", static_sites.CATALOG, static_sites),
])
def test_wizard_constructs_and_renders_connected(tool_id, title, catalog, module):
    """The wizard builds its control tree on a connected server without
    raising, and the catalog grid contains one tile per catalog entry."""
    w, ctx = _build_wizard(tool_id, title, catalog, module)
    w.render()
    # The body should have at least: a "Your instances" hint + a "Browse
    # catalog" header + a category header + a grid (non-wrap Rows of
    # expand=True tiles) per category.
    assert len(w.body.controls) > 0
    # Count catalog tiles: every CatalogEntry renders as a Container with
    # on_click (opens the detail dialog). Walk the body recursively. The
    # grid is now deterministic non-wrap Rows of expand=True tiles appended
    # directly to the ListView (the proven packages.py/connections.py
    # pattern) — NOT a GridView (ScrollableControl, can't nest in ListView)
    # and NOT a Row(wrap=True) (also ScrollableControl; without an explicit
    # width it collapsed to zero height in the ListView).
    import flet as ft

    def _count_tiles(ctrl: ft.Control) -> int:
        # A catalog tile is a Container with on_click set.
        if isinstance(ctrl, ft.Container) and ctrl.on_click:
            return 1
        n = 0
        children = getattr(ctrl, "controls", None) or getattr(ctrl, "content", None)
        if isinstance(children, list):
            for ch in children:
                n += _count_tiles(ch)
        elif children is not None:
            n += _count_tiles(children)
        return n

    tile_count = sum(_count_tiles(c) for c in w.body.controls)
    assert tile_count == len(catalog), (
        f"{tool_id}: expected {len(catalog)} catalog tiles, got {tile_count}")


def test_wizard_detail_dialog_opens_with_hardware_table():
    """Tapping a catalog entry opens a dialog showing the hardware reqs
    table (RAM/Disk/CPU) and the long description."""
    w, ctx = _build_wizard("game_servers", "Game Servers",
                           game_servers.CATALOG, game_servers)
    entry = game_servers.by_id("mindustry")
    w._open_detail(entry)
    assert ctx.page.dialogs, "no dialog shown"
    dlg = ctx.page.dialogs[-1]
    # The dialog content is a Column; walk it for the hardware strings.
    body_text = _flatten_text(dlg.content.content)
    assert "RAM (min)" in body_text
    assert "Disk (min)" in body_text
    assert "CPU (min)" in body_text
    assert "Mindustry" in body_text
    # The long description should appear verbatim.
    assert entry.long_description[:60] in body_text


def test_wizard_detail_dialog_lists_ports():
    """The detail dialog lists every declared port with its purpose."""
    w, ctx = _build_wizard("mail", "Mail Server", mail_server.CATALOG, mail_server)
    entry = mail_server.by_id("mailcow")
    w._open_detail(entry)
    body_text = _flatten_text(ctx.page.dialogs[-1].content.content)
    # Mailcow declares the standard mail ports; each should appear.
    for p in (25, 80, 443, 465, 587, 993):
        assert str(p) in body_text, f"port {p} not shown in detail dialog"


def test_wizard_search_filters_catalog():
    """Typing in the search box filters the catalog grid."""
    w, ctx = _build_wizard("selfhosted", "Self-Hosted Apps",
                           selfhosted_mod.CATALOG, selfhosted_mod)
    w.search.value = "nextcloud"
    w.render()
    import flet as ft

    def _count_tiles(ctrl: ft.Control) -> int:
        if isinstance(ctrl, ft.Container) and ctrl.on_click:
            return 1
        n = 0
        children = getattr(ctrl, "controls", None) or getattr(ctrl, "content", None)
        if isinstance(children, list):
            for ch in children:
                n += _count_tiles(ch)
        elif children is not None:
            n += _count_tiles(children)
        return n

    tile_count = sum(_count_tiles(c) for c in w.body.controls)
    # "nextcloud" matches the Nextcloud entry (and maybe a few others by
    # description), but should be far fewer than the full 82.
    assert 1 <= tile_count <= 5
    assert tile_count < len(selfhosted_mod.CATALOG)


def test_wizard_instance_card_renders_for_installed_instance(tmp_path):
    """When an Instance is recorded for the current connection, the wizard
    shows an instance card with start/stop/logs/uninstall buttons."""
    from services.service_installer import InstanceStore, Instance, new_instance_id
    # Point the wizard's store at a temp file so the instance is visible.
    inst = Instance(id=new_instance_id("mindustry"), catalog_id="mindustry",
                    tool="game_servers", name="Survival server",
                    install_path="/opt/takvps-games/mindustry",
                    ports=[6567], connection_id="conn-test")
    store = InstanceStore(path=tmp_path / "inst.json")
    store.add(inst)
    w, ctx = _build_wizard("game_servers", "Game Servers",
                           game_servers.CATALOG, game_servers)
    # Swap in the temp-backed store so the wizard sees our instance.
    w.store = store
    w.render()
    body_text = _flatten_text(w.body)
    assert "Survival server" in body_text
    # The install path should appear (monospace label under the name).
    assert "/opt/takvps-games/mindustry" in body_text


def test_static_sites_deploy_form_builds_fields():
    """The static-sites deploy form adds the repo URL / branch / domain /
    web-server fields to the dialog."""
    from ui.pages.static_sites import _make_deploy_form
    import flet as ft
    entry = static_sites.by_id("hugo")
    fields = []
    _t = lambda s: s  # identity translate for the test
    collector = _make_deploy_form(entry, fields, _t)
    assert len(fields) > 0
    # Verify the collector validates: empty repo returns None.
    # (We can't drive the TextFields without a page, so just confirm the
    # collector is callable and the fields include a Dropdown for the web
    # server choice.)
    assert callable(collector)
    labels = " ".join(getattr(f, "label", "") or "" for f in fields)
    assert "Git repo URL" in labels
    assert "Branch" in labels
    assert "Domain" in labels
    assert "Web server" in labels


def _flatten_text(control):
    """Recursively extract all Text .value strings from a Flet control tree."""
    out = []
    if control is None:
        return ""
    # Text controls store their string in .value
    val = getattr(control, "value", None)
    if isinstance(val, str):
        out.append(val)
    # Recurse into common container fields.
    for attr in ("content", "controls", "children", "columns", "rows", "actions",
                 "segments", "title"):
        child = getattr(control, attr, None)
        if child is None:
            continue
        if isinstance(child, (list, tuple)):
            for c in child:
                out.append(_flatten_text(c))
        else:
            out.append(_flatten_text(child))
    return " ".join(out)


# ---------------------------------------------------------------------------
# Config-file helpers (pure functions) + {port} substitution.
# ---------------------------------------------------------------------------
from services.service_installer import (apply_config_updates,
                                        parse_properties, update_json_config,
                                        update_properties)


def test_parse_and_update_properties_preserves_comments_and_order():
    text = "# server props\nserver-name=old\nmax-players=20\n"
    assert parse_properties(text) == {"server-name": "old", "max-players": "20"}
    out = update_properties(text, {"server-name": "NEW", "motd": "hello"})
    # existing key updated in place, comment + order preserved, new key appended
    assert "server-name=NEW" in out
    assert "# server props" in out
    assert "max-players=20" in out
    assert "motd=hello" in out


def test_update_json_config_merges_top_level_keys():
    out = update_json_config('{"name":"a","port":1,"nested":{"x":1}}', {"port": 2, "max": 5})
    import json as _j
    obj = _j.loads(out)
    assert obj["port"] == 2 and obj["max"] == 5
    assert obj["name"] == "a" and obj["nested"] == {"x": 1}   # untouched


def test_apply_config_updates_dispatches_by_format():
    assert "server-name=X" in apply_config_updates("server-name=Y\n", "properties", {"server-name": "X"})
    import json as _j
    assert _j.loads(apply_config_updates('{"a":1}', "json", {"b": 2}))["b"] == 2


def test_substitute_fills_port_placeholder():
    inst = Instance(id="i", catalog_id="mindustry", tool="game_servers",
                    name="n", install_path="/opt/x", ports=[6568])
    assert substitute("ufw allow {port}/tcp && cd {path} && {name}", inst) == \
        "ufw allow 6568/tcp && cd /opt/x && n"


# ---------------------------------------------------------------------------
# Auto port fallback.
# ---------------------------------------------------------------------------
class _PortCtx(_StubCtx):
    """safe_run returns BUSY for `busy_port`, FREE for everything else."""
    def __init__(self, busy_port):
        super().__init__()
        self._busy = busy_port

    async def safe_run(self, cmd, timeout=30, sudo=False, input_text=None):
        from core.ssh_client import RunResult
        p = None
        # the probe cmd ends with '[:.]NNN$' — pull the port out.
        if "grep -qE '[:.]" in cmd:
            p = int(cmd.split("grep -qE '[:.]")[1].split("$'")[0])
        out = "BUSY" if p == self._busy else "FREE"
        return RunResult(stdout=out, stderr="", exit_code=0)


@pytest.mark.asyncio
async def test_pick_port_returns_default_when_fallback_disabled():
    w, _ = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    e = game_servers.by_id("veloren")          # port_fallback not set (False)
    assert await w._pick_port(e) == e.ports[0]


@pytest.mark.asyncio
async def test_pick_port_finds_next_free_when_default_busy():
    w, ctx = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    w.ctx = _PortCtx(busy_port=6567)           # default mindustry port is busy
    e = game_servers.by_id("mindustry")        # port_fallback=True, default 6567
    chosen = await w._pick_port(e)
    assert chosen == 6568                       # first free after the busy default


@pytest.mark.asyncio
async def test_pick_port_returns_default_when_probe_says_free():
    w, _ = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    w.ctx = _PortCtx(busy_port=99999)          # nothing busy -> default is free
    e = game_servers.by_id("mindustry")
    assert await w._pick_port(e) == 6567


# ---------------------------------------------------------------------------
# Manage dialog: Status / Config / Content tabs build for an enriched entry.
# ---------------------------------------------------------------------------
def _mindustry_instance():
    return Instance(id="mindustry-1", catalog_id="mindustry", tool="game_servers",
                    name="Mindustry", install_path="/opt/takvps-games/mindustry",
                    ports=[6567], created_at="1", connection_id="conn-test")


def test_open_manage_builds_status_config_content_sections():
    w, ctx = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    w._open_manage(_mindustry_instance())
    assert ctx.page.dialogs, "manage dialog was not shown"
    dlg = ctx.page.dialogs[-1]
    items = dlg.content.content.controls          # Container -> ListView
    texts = [getattr(c, "value", None) for c in items if type(c).__name__ == "Text"]
    assert "Status" in texts and "Config" in texts and "Content" in texts


def _walk_labels(ctrl, out):
    if isinstance(ctrl, (list, tuple)):
        for c in ctrl:
            _walk_labels(c, out)
        return
    lab = getattr(ctrl, "label", None)
    if lab:
        out.append(lab)
    for attr in ("controls", "tabs"):
        ch = getattr(ctrl, attr, None) or []
        if isinstance(ch, list):
            for c in ch:
                _walk_labels(c, out)
    cont = getattr(ctrl, "content", None)
    if cont is not None:
        _walk_labels(cont, out)


def test_manage_config_renders_form_fields_for_mindustry():
    w, ctx = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    w._open_manage(_mindustry_instance())
    dlg = ctx.page.dialogs[-1]
    labels: list = []
    for c in dlg.content.content.controls:
        _walk_labels(c, labels)
    assert "Server name" in labels
    assert "Port" in labels
    assert "Description" in labels


def test_manage_content_renders_add_from_url_for_each_dir():
    w, ctx = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    w._open_manage(_mindustry_instance())
    dlg = ctx.page.dialogs[-1]
    labels: list = []
    for c in dlg.content.content.controls:
        _walk_labels(c, labels)
    # Mindustry declares 3 content dirs -> 3 "Add from URL" fields.
    assert labels.count("Add from URL") == 3


# ---------------------------------------------------------------------------
# _install substitutes {port} into steps and records the chosen port.
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_install_substitutes_port_into_steps(monkeypatch):
    w, ctx = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    captured = {}

    class _Rep:
        ok = True

    async def _fake_run_in_sheet(c, title, steps, meta, rollback=None, hints=None):
        captured["steps"] = list(steps)
        return _Rep()

    monkeypatch.setattr("ui.components.installer_wizard.run_in_sheet", _fake_run_in_sheet)
    # default port is free -> chosen == 6567
    w.ctx = _PortCtx(busy_port=99999)
    w.store._items.clear(); w.store.save()      # isolate from any persisted instances
    entry = game_servers.by_id("mindustry")
    await w._install(entry, "Mindustry", {})
    steps = captured["steps"]
    # No literal {port} should remain; the config write + firewall use the port.
    assert all("{port}" not in s.cmd for s in steps)
    assert any("port=6567" in s.cmd for s in steps)          # config.properties write
    assert any("ufw allow 6567/tcp" in s.cmd for s in steps)  # firewall
    # Instance persisted with the chosen port.
    inst = w.store.for_tool_and_connection("game_servers", "conn-test")
    assert inst and inst[0].ports == [6567]


@pytest.mark.asyncio
async def test_install_uses_next_free_port_when_default_busy(monkeypatch):
    w, ctx = _build_wizard("game_servers", "Game Servers", game_servers.CATALOG, game_servers)
    captured = {}

    class _Rep:
        ok = True

    async def _fake_run_in_sheet(c, title, steps, meta, rollback=None, hints=None):
        captured["steps"] = list(steps)
        return _Rep()

    monkeypatch.setattr("ui.components.installer_wizard.run_in_sheet", _fake_run_in_sheet)
    w.ctx = _PortCtx(busy_port=6567)   # default busy -> use 6568
    w.store._items.clear(); w.store.save()      # isolate from any persisted instances
    entry = game_servers.by_id("mindustry")
    await w._install(entry, "Mindustry", {})
    steps = captured["steps"]
    assert any("port=6568" in s.cmd for s in steps)
    assert any("ufw allow 6568/tcp" in s.cmd for s in steps)
    inst = w.store.for_tool_and_connection("game_servers", "conn-test")
    assert inst and inst[0].ports == [6568]
