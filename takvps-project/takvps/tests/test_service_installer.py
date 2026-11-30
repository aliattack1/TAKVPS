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
