"""Server provisioning profiles: capture what's installed on one server and
replay it on another in one action.

The fleet page watches many servers but can't *provision* one. This module
records a server's installed service instances (which game servers /
self-hosted apps / stacks / mail / sites are installed, with their config)
plus its saved snippets as a replayable profile, then builds the install
plan to apply that profile on a fresh server.

`build_profile` and `apply_steps` are PURE (no SSH, no UI) so they are
fully testable; the page feeds in InstanceStore + SnippetStore data and
runs the returned steps through the shared runsheet on the target server.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from services.runner import Step
from services.service_installer import Instance, InstanceStore, substitute

# Tools whose catalogs we can replay installs from.
_TOOL_MODULES = None


def _tool_modules():
    """Lazy import to avoid a circular import at module load."""
    global _TOOL_MODULES
    if _TOOL_MODULES is None:
        from services import (game_servers, hardening, mail_server,
                              selfhosted, stacks, static_sites)
        _TOOL_MODULES = {
            "game_servers": game_servers,
            "selfhosted": selfhosted,
            "mail": mail_server,
            "static_sites": static_sites,
            "hardening": hardening,
            "stacks": stacks,
        }
    return _TOOL_MODULES


@dataclass
class ProfileEntry:
    """One installed instance captured into a profile."""
    tool: str
    catalog_id: str
    name: str
    install_path: str
    ports: list[int] = field(default_factory=list)
    config: dict = field(default_factory=dict)


@dataclass
class Profile:
    name: str
    server: str = ""                  # source server name
    created_at: str = ""
    entries: list[ProfileEntry] = field(default_factory=list)
    snippets: list[dict] = field(default_factory=list)   # [{name, command}]

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Profile":
        entries = [ProfileEntry(**e) for e in d.get("entries", [])]
        return Profile(name=d.get("name", ""), server=d.get("server", ""),
                       created_at=d.get("created_at", ""), entries=entries,
                       snippets=d.get("snippets", []))


def build_profile(name: str, server: str, instances: list[Instance],
                  snippets: list = None) -> Profile:
    """Pure: snapshot a list of instances (+ snippets) into a Profile."""
    snippets = snippets or []
    entries = [ProfileEntry(tool=i.tool, catalog_id=i.catalog_id, name=i.name,
                            install_path=i.install_path, ports=list(i.ports),
                            config=dict(i.config))
               for i in instances]
    # Snippets may be objects (SnippetStore) or plain dicts.
    snip = []
    for s in snippets:
        if isinstance(s, dict):
            snip.append({"name": s.get("name", ""), "command": s.get("command", "")})
        else:
            snip.append({"name": getattr(s, "name", ""), "command": getattr(s, "command", "")})
    return Profile(name=name, server=server, created_at=str(int(time.time())),
                   entries=entries, snippets=snip)


def apply_steps(profile: Profile) -> list[Step]:
    """Pure: build the runsheet steps to replay `profile` on the current server.

    For each captured instance, look up its catalog entry and re-run the
    entry's install_steps (idempotent — docker rm -f + run, or apt install).
    {port} is substituted with the captured port so re-installed apps bind
    the same ports as on the source server. Unknown entries (catalog id no
    longer present) are skipped with a note step.
    """
    mods = _tool_modules()
    steps: list[Step] = []
    for e in profile.entries:
        mod = mods.get(e.tool)
        entry = mod.by_id(e.catalog_id) if mod else None
        if entry is None:
            steps.append(Step(f"Skip {e.name} (not in catalog)",
                              f"echo 'Cannot replay {e.tool}/{e.catalog_id}: not in catalog'", sudo=False,
                              ignore_failure=True))
            continue
        inst = Instance(id=f"replay-{e.catalog_id}", catalog_id=e.catalog_id, tool=e.tool,
                        name=e.name, install_path=e.install_path, ports=list(e.ports),
                        config=dict(e.config))
        for s in entry.install_steps:
            steps.append(Step(f"{e.name}: {s.name}", substitute(s.cmd, inst),
                              sudo=s.sudo, ignore_failure=s.ignore_failure, stdin=s.stdin))
    return steps


class ProfileStore:
    """Persists profiles to ~/.takvps/profiles.json."""

    def __init__(self, path: Optional[Path] = None) -> None:
        from storage.settings import data_dir
        self.path = path or data_dir() / "profiles.json"
        self._items: list[Profile] = []
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
            self._items = [Profile.from_dict(d) for d in raw.get("profiles", [])]
        except (OSError, ValueError):
            self._items = []

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps({"profiles": [p.to_dict() for p in self._items]}, indent=2), "utf-8")
        except OSError:
            pass

    def all(self) -> list[Profile]:
        return list(self._items)

    def add(self, p: Profile) -> None:
        # unique name
        names = {x.name for x in self._items}
        base, n = p.name, 1
        while p.name in names:
            n += 1
            p.name = f"{base} {n}"
        self._items.insert(0, p)
        self.save()

    def remove(self, name: str) -> None:
        self._items = [p for p in self._items if p.name != name]
        self.save()

    def get(self, name: str) -> Optional[Profile]:
        for p in self._items:
            if p.name == name:
                return p
        return None
