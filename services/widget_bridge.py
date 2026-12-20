"""Client-side widget bridge: exports the server/command/game lists the
native Android widgets read.

The widgets run entirely on the phone (JSch over SSH — see
native/android-widget/java/dev/takvps/takvps/Ssh.java). They need:
  - the servers the user added (with credentials, decrypted from the vault)
  - the user's saved commands (snippets) for the Commands widget
  - the game servers installed via the app (their systemd units)

This module writes ONE json file (widget_export.json) into the app's private
data dir — the same dir settings.json lives in, which the widget code (same
process, same package) reads directly.

Security notes:
  - The export contains plaintext credentials and lives in the app's
    owner-only private storage (/data/data/<pkg>/files/data), exactly like
    vault.key itself; it never leaves the device and is world-unreadable.
  - Widgets only ever run commands the user saved in the app (snippets) or
    the app's own read-only status commands — never free-form input.

The app re-exports on every relevant save (connections, snippets, game
installs) and on startup, so the file is always current.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from storage.connections import ConnectionProfile, ConnectionStore
from storage.fsutil import atomic_write
from storage.settings import data_dir
from storage.vault import Vault
from storage.snippets import SnippetStore

EXPORT_NAME = "widget_export.json"


def export_path() -> Path:
    return data_dir() / EXPORT_NAME


def _server_entry(p: ConnectionProfile, vault: Optional[Vault]) -> dict:
    def dec(token: str) -> str:
        if not token or vault is None:
            return ""
        try:
            return vault.decrypt(token)
        except Exception:  # noqa: BLE001 — locked/corrupt vault → empty
            return ""

    return {
        "id": p.id,
        "name": p.name,
        "host": p.host,
        "port": p.port,
        "username": p.username,
        "auth": p.auth,
        "password": dec(p.password_enc) if p.auth == "password" else "",
        "key": dec(p.key_enc) if p.auth == "key" else "",
        "key_passphrase": dec(p.passphrase_enc),
        # True when a secret is SAVED (independently of whether it could be
        # decrypted right now) — lets the widget flag "credentials didn't
        # make it into the export" vs a real network/auth failure.
        "has_secret": bool(p.password_enc if p.auth == "password" else p.key_enc),
        "color": p.color,
    }


def _command_entry(s) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "command": s.command,
        "cwd": s.cwd or "",
        "sudo": bool(s.sudo),
    }


def _game_entries() -> list[dict]:
    """Installed game servers = systemd units the Games page knows about.

    The app records installed games per connection? — it discovers them live
    by scanning systemd units with the catalog's status commands. For the
    widget we export the catalog's unit names; the widget asks the server
    which are active, so a not-installed game simply shows "inactive".
    To avoid a wall of inactive entries, only export games whose unit is
    KNOWN to exist — determined at export time by the caller passing the
    currently-connected server's live unit list when available.
    """
    # The catalog unit for each entry = the systemd unit its install plan
    # creates. Discoverable without a live connection:
    try:
        from services.game_servers import CATALOG
        return [{"id": g.id, "name": g.name, "unit": g.status_cmd.split()[-1]}
                for g in CATALOG
                if g.status_cmd.startswith("systemctl is-active ")]
    except Exception:  # noqa: BLE001
        return []


def write_export(conns: ConnectionStore, vault: Optional[Vault],
                 snippets: Optional[SnippetStore] = None,
                 live_games: Optional[list[tuple[str, str, str]]] = None) -> Path:
    """Write widget_export.json. `live_games` (id, name, unit) overrides the
    catalog-derived list when the app just discovered the real installed set
    on a connected server."""
    servers = [_server_entry(p, vault) for p in conns.list()]
    commands = [_command_entry(s) for s in (snippets.list_snippets() if snippets else [])]
    if live_games is not None:
        games = [{"id": i, "name": n, "unit": u} for i, n, u in live_games]
    else:
        games = _game_entries()
    payload = {"v": 2, "servers": servers, "commands": commands, "games": games}
    path = export_path()
    atomic_write(path, json.dumps(payload, indent=1), private=True)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def current_export() -> dict:
    """The current export as a dict (for the app's widget page to show)."""
    try:
        return json.loads(export_path().read_text("utf-8"))
    except (OSError, ValueError):
        return {"v": 2, "servers": [], "commands": [], "games": []}
