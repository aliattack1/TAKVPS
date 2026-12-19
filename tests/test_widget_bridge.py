"""Tests for services/widget_bridge.py — the client-side widget export.

The widgets (native Android, JSch) read widget_export.json from the app's
private data dir. These tests pin:
  - servers export with credentials decrypted from the vault
  - commands export from the snippet store
  - the file is written atomically, private, and re-readable
  - a locked/corrupt vault degrades to empty secrets (never raises)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from services import widget_bridge
from services.snippets import Snippet
from storage.connections import ConnectionProfile, ConnectionStore, Secrets
from storage.snippets import SnippetStore
from storage.vault import Vault


@pytest.fixture()
def stores(tmp_path, monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "data"))
    (tmp_path / "vault").mkdir()
    vault = Vault(tmp_path / "vault")
    conns = ConnectionStore(tmp_path / "connections.json")
    conns.save(ConnectionProfile(name="prod", host="203.0.113.7", username="root",
                                 auth="password"),
               Secrets(password="s3cret"), vault)
    conns.save(ConnectionProfile(name="keybox", host="example.com", username="dev",
                                 auth="key"),
               Secrets(private_key="-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n"
                                   "-----END OPENSSH PRIVATE KEY-----\n"),
               vault)
    snips = SnippetStore(tmp_path / "snippets.json")
    snips.save_snippet(Snippet(name="restart nginx", command="systemctl restart nginx",
                               sudo=True))
    snips.save_snippet(Snippet(name="df", command="df -h /"))
    return conns, vault, snips, tmp_path / "data"


def test_export_shape_and_secrets(stores):
    conns, vault, snips, data_dir = stores
    path = widget_bridge.write_export(conns, vault, snips)
    assert path == data_dir / "widget_export.json"
    data = json.loads(path.read_text())
    assert data["v"] == 2
    assert len(data["servers"]) == 2
    prod = next(s for s in data["servers"] if s["name"] == "prod")
    assert prod["password"] == "s3cret"
    assert prod["auth"] == "password"
    assert prod["host"] == "203.0.113.7"
    keybox = next(s for s in data["servers"] if s["name"] == "keybox")
    assert keybox["key"].startswith("-----BEGIN")
    assert keybox["password"] == ""
    cmds = {c["name"]: c for c in data["commands"]}
    assert cmds["restart nginx"]["sudo"] is True
    assert cmds["df"]["command"] == "df -h /"


def test_export_file_is_private(stores):
    conns, vault, snips, _ = stores
    path = widget_bridge.write_export(conns, vault, snips)
    mode = path.stat().st_mode & 0o777
    assert mode == 0o600, oct(mode)


def test_locked_vault_degrades_to_empty_secret(stores, tmp_path, monkeypatch):
    conns, _, snips, _ = stores
    # A passphrase-mode vault that was never unlocked.
    locked_dir = tmp_path / "locked"
    locked_dir.mkdir()
    fresh = Vault(locked_dir)
    fresh.enable_passphrase("pw")
    locked = Vault(locked_dir)
    assert locked.locked
    path = widget_bridge.write_export(conns, locked, snips)
    data = json.loads(path.read_text())
    prod = next(s for s in data["servers"] if s["name"] == "prod")
    assert prod["password"] == ""      # degraded, never raises


def test_current_export_after_write(stores):
    conns, vault, snips, _ = stores
    widget_bridge.write_export(conns, vault, snips)
    cur = widget_bridge.current_export()
    assert len(cur["servers"]) == 2
    assert len(cur["commands"]) == 2


def test_current_export_missing_file(monkeypatch, tmp_path):
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "nothing"))
    cur = widget_bridge.current_export()
    assert cur == {"v": 2, "servers": [], "commands": [], "games": []}


def test_live_games_override(stores):
    conns, vault, snips, _ = stores
    widget_bridge.write_export(conns, vault, snips,
                               live_games=[("mc", "Minecraft", "minecraft-paper")])
    data = widget_bridge.current_export()
    assert data["games"] == [{"id": "mc", "name": "Minecraft",
                              "unit": "minecraft-paper"}]


def test_catalog_games_derive_units(stores):
    """Without live games the catalog's systemd units are exported."""
    conns, vault, snips, _ = stores
    widget_bridge.write_export(conns, vault, snips)
    data = widget_bridge.current_export()
    units = {g["unit"] for g in data["games"]}
    assert "minecraft-paper" in units
    assert all(u and " " not in u for u in units)
