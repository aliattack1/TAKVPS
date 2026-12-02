"""Tests for the App Stacks catalog (services/stacks.py)."""
from __future__ import annotations

import pytest

from services.runner import Step
from services.service_installer import CatalogEntry
from services.stacks import CATALOG, ROOT, by_id, categories, compose_yaml, write_file_cmd


def test_catalog_has_curated_stacks_and_unique_ids():
    assert len(CATALOG) >= 6
    ids = [e.id for e in CATALOG]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("e", CATALOG)
def test_stack_integrity(e: CatalogEntry):
    assert e.id and e.name and e.description
    assert e.long_description and len(e.long_description) > 80
    assert e.license
    assert e.install_steps, f"{e.id}: no install steps"
    assert all(isinstance(s, Step) for s in e.install_steps)
    # lifecycle uses {path} so it tracks the instance install_path
    assert "{path}" in e.start_cmd and "{path}" in e.stop_cmd
    assert "{path}" in e.status_cmd and "{path}" in e.logs_cmd
    assert e.port_fallback is True        # stacks opt into port relocation
    assert e.http_probe is True           # the app has a web UI


def test_compose_yaml_has_services_and_port_placeholder():
    y = compose_yaml("nextcloud-stack")
    assert "services:" in y
    assert "nextcloud:" in y and "postgres:" in y and "redis:" in y
    assert "{port}" in y                  # substituted by the wizard at install


def test_compose_yaml_unknown_returns_empty():
    assert compose_yaml("nope") == ""


def test_write_file_cmd_uses_quoted_heredoc():
    cmd = write_file_cmd("/opt/takvps-stacks/x/docker-compose.yml", "services:\n  x:\n    image: a\n")
    assert "cat >" in cmd
    assert "<<'TAKVPS_EOF'" in cmd        # quoted delimiter = no shell expansion
    assert cmd.rstrip().endswith("TAKVPS_EOF")


def test_install_steps_write_compose_then_up():
    e = by_id("n8n-stack")
    names = [s.name for s in e.install_steps]
    assert any("docker-compose.yml" in n for n in names)
    assert any("docker compose" in s.cmd for s in e.install_steps)


def test_install_uses_stacks_root_path():
    e = by_id("ghost-stack")
    joined = " ".join(s.cmd for s in e.install_steps)
    assert f"{ROOT}/ghost-stack" in joined


def test_gitea_opens_ssh_port_2222():
    e = by_id("gitea-stack")
    joined = " ".join(s.cmd for s in e.install_steps)
    assert "ufw allow 2222/tcp" in joined


def test_status_cmd_reports_active_when_containers_up():
    e = by_id("redmine-stack")
    # `docker compose ps -q | grep -q .` → active if any container running
    assert "docker compose" in e.status_cmd
    assert "echo active" in e.status_cmd and "echo inactive" in e.status_cmd


def test_by_id_and_categories():
    assert by_id("nextcloud-stack") is not None
    assert by_id("nope") is None
    assert categories() and "Cloud & docs" in categories()
