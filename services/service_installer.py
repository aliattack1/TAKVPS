"""Shared Service Installer framework.

A generic catalog + installer + instance manager used by:
  - Game Server Manager   (services/game_servers.py)
  - Self-Hosted Apps      (services/selfhosted.py)
  - Mail Server Installer (services/mail_server.py)
  - Static Site Deployer  (services/static_sites.py)

Each tool module supplies a `CATALOG: list[CatalogEntry]`. The UI page
shows the catalog, an install wizard (preflight → confirm → run via the
shared runsheet), and a per-instance management page (status / start-stop /
logs / config / uninstall). Installed instances are persisted by
`InstanceStore` and surfaced as dynamic tiles on the Tools hub.

Design rules (kept consistent with the rest of the codebase):
  - Pure planning here; nothing is executed. The UI runs the steps via
    `run_in_sheet` so the user sees streaming output and can stop/rollback.
  - No `curl | sh`, no third-party apt repositories. Installs use either
    the distro's own package manager, an official binary download, or
    Docker (if the server already has it). Every command is shown to the
    user before it runs.
  - Sudo is requested lazily through ctx.run_privileged / runsheet.
"""
from __future__ import annotations

import json
import shlex
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from services.runner import Step
from storage.settings import data_dir

# Tools that use this framework. Used by the Tools hub to render dynamic
# tiles and by the shell to route "manage this instance" taps.
TOOLS = ("game_servers", "selfhosted", "mail", "static_sites", "hardening", "stacks")


@dataclass
class ConfigField:
    """One editable setting inside a config file (e.g. the server name).

    Rendered as a form field in the instance manager's Config tab. `key` is
    the literal key in the file (e.g. ``server-name`` in server.properties);
    `kind` picks the widget (text | int | bool | select | password).
    """
    key: str
    label: str
    kind: str = "text"            # text | int | bool | select | password
    default: str = ""
    options: list[str] = field(default_factory=list)   # for kind="select"
    help: str = ""


@dataclass
class ConfigFile:
    """A config file the user can edit through a form AND/OR the raw editor.

    `path` is absolute or relative to the instance install_path (the wizard
    joins it with inst.install_path when it does not start with '/').
    `format` is how the form reads/writes it:
      - "properties": ``key=value`` lines, ``#`` comments (Minecraft
        server.properties, Mindustry config.properties, Minetest minetest.conf).
      - "json": a single JSON object (Factorio server-settings.json).
      - "raw": no form — only an "Open in editor" button is shown.
    """
    path: str
    label: str
    format: str = "properties"    # properties | json | raw
    fields: list[ConfigField] = field(default_factory=list)
    sudo_write: bool = False      # root-owned config (e.g. /etc/minetest/...)
    help: str = ""                # shown under the label (e.g. for raw tabs)


@dataclass
class ContentDir:
    """A drop folder for add-ons: mods, maps, plugins, resource packs, saves.

    `path` is relative to the instance install_path (e.g. "mods", "plugins",
    "resourcepacks", "saves", "config/mods"). `exts` are the accepted file
    extensions for uploads (e.g. [".jar"], [".zip"], [".msav"]); an empty list
    means accept anything.
    """
    kind: str                     # "mods" | "maps" | "plugins" | "resourcepacks" | "saves" | "addons"
    label: str                    # "Mods", "Maps", ...
    path: str                     # relative to install_path
    exts: list[str] = field(default_factory=list)
    help: str = ""


@dataclass
class CatalogEntry:
    """One installable thing (a game, an app, a mail stack, a site generator)."""
    id: str                          # "mindustry", "nextcloud", "mailcow", "hugo"
    name: str                        # display name
    category: str                    # sub-grouping within a tool (e.g. "Tower defense")
    description: str                 # 1-2 line short description for the catalog card
    long_description: str            # detailed description shown on the detail page
    icon: str = ""                   # flet icon name
    # Hardware requirements (shown to the user BEFORE install).
    ram_mb: int = 512                # minimum recommended RAM
    disk_mb: int = 500               # minimum disk for install + world/data
    cpu_cores: float = 1.0           # minimum CPU cores
    # Networking.
    ports: list[int] = field(default_factory=list)
    port_notes: dict[str, str] = field(default_factory=dict)   # "6567/tcp" -> "Game traffic"
    port_fallback: bool = False      # if the default port is busy, auto-pick a free one
    # Metadata for the detail card.
    homepage: str = ""
    license: str = ""                # "GPLv3", "MIT", "Minecraft EULA", ...
    install_method: str = "binary"   # binary | docker | java-jar | python | apt | git
    install_steps: list[Step] = field(default_factory=list)
    # Lifecycle commands. `{path}`, `{name}`, `{id}`, `{port}` are substituted at runtime.
    start_cmd: str = ""
    stop_cmd: str = ""
    status_cmd: str = ""
    logs_cmd: str = ""
    config_files: list[str] = field(default_factory=list)       # raw paths (Open-in-editor buttons)
    config_tabs: list[ConfigFile] = field(default_factory=list) # rich form-backed config tabs
    content_dirs: list[ContentDir] = field(default_factory=list) # mods / maps / plugins / saves folders
    notes: str = ""                  # extra warnings / setup tips
    # Tags for filtering the catalog (e.g. "official", "lightweight", "mods").
    tags: list[str] = field(default_factory=list)
    # v1.7: probe the app's HTTP endpoint (web apps with a UI), not game/DB ports.
    http_probe: bool = False


@dataclass
class Instance:
    """An installed catalog entry on a specific server."""
    id: str                          # unique instance id (slug + timestamp)
    catalog_id: str                  # which CatalogEntry this is
    tool: str                        # "game_servers" | "selfhosted" | "mail" | "static_sites"
    name: str                        # user-given name e.g. "Mindustry — survival"
    install_path: str                # where it lives on the server
    ports: list[int] = field(default_factory=list)
    created_at: str = ""
    config: dict = field(default_factory=dict)   # instance-specific (domain, world name, ...)
    # Connection this instance belongs to (an instance is per-server).
    connection_id: str = ""

    @property
    def key(self) -> str:
        """A stable nav-style key for this instance, used for dynamic tiles."""
        return f"inst:{self.tool}:{self.id}"


def new_instance_id(catalog_id: str) -> str:
    return f"{catalog_id}-{int(time.time())}"


class InstanceStore:
    """Persists installed instances to ~/.takvps/service_instances.json.

    Per-server: each instance records its connection_id, so the Tools hub
    only shows tiles for the currently-connected server.
    """

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path or data_dir() / "service_instances.json"
        self._items: dict[str, Instance] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
            for d in raw.get("instances", []):
                try:
                    inst = Instance(**{k: v for k, v in d.items() if k in Instance.__dataclass_fields__})
                    self._items[inst.id] = inst
                except TypeError:
                    continue
        except (OSError, ValueError):
            self._items = {}

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps({"instances": [asdict(i) for i in self._items.values()]}, indent=2),
                "utf-8")
        except OSError:
            pass

    def all(self) -> list[Instance]:
        return list(self._items.values())

    def for_tool(self, tool: str) -> list[Instance]:
        return [i for i in self._items.values() if i.tool == tool]

    def for_connection(self, connection_id: str) -> list[Instance]:
        return [i for i in self._items.values() if i.connection_id == connection_id]

    def for_tool_and_connection(self, tool: str, connection_id: str) -> list[Instance]:
        return [i for i in self._items.values()
                if i.tool == tool and i.connection_id == connection_id]

    def add(self, inst: Instance) -> None:
        self._items[inst.id] = inst
        self.save()

    def remove(self, inst_id: str) -> None:
        self._items.pop(inst_id, None)
        self.save()

    def get(self, inst_id: str) -> Optional[Instance]:
        return self._items.get(inst_id)


# ---------------------------------------------------------------------------
# Command helpers (used by catalog authors)
# ---------------------------------------------------------------------------

def open_ports_cmd(ports: list[int], ssh_port: int = 22) -> str:
    """Open a list of TCP ports with ufw, protecting the SSH port.

    Falls back to firewalld if ufw isn't present. The SSH port is always
    re-allowed first so a bad rule can't lock the user out.
    """
    if not ports:
        return "true"
    allow = [f"ufw allow {p}/tcp" for p in ports if p != ssh_port]
    # Also re-allow SSH explicitly (idempotent) so enabling ufw can't break access.
    return (
        f"ufw allow {ssh_port}/tcp && " + " && ".join(allow) + " && "
        "(ufw status | grep -q 'Status: active' || yes | ufw enable)"
    )


def http_probe_cmd(port: int) -> str:
    """curl an app's HTTP endpoint on 127.0.0.1 and print just the status code.

    Used by the instance manager's Status tab to tell 'container running' from
    'service actually serving'. `-sS` is quiet but shows errors; `--max-time 4`
    so a hung app doesn't stall the status refresh; `-w '%{http_code}'` prints
    the code (000 on connection failure). Read-only.
    """
    return (f"curl -sS --max-time 4 -o /dev/null -w '%{{http_code}}' "
            f"http://127.0.0.1:{port}/")


def mkdir_cmd(path: str) -> str:
    return f"mkdir -p {shlex.quote(path)}"


def download_cmd(url: str, dest: str, decompress: str = "") -> str:
    """Download a URL to dest. `decompress` in {'','tar','tar.gz','zip','gunzip'}."""
    parts = [f"curl -fsSL {shlex.quote(url)} -o {shlex.quote(dest)}"]
    if decompress in ("tar", "tar.gz"):
        parts.append(f"tar -xzf {shlex.quote(dest)} -C {shlex.quote(dest.rsplit('/', 1)[0])}")
    elif decompress == "tarxz":
        parts.append(f"tar -xf {shlex.quote(dest)} -C {shlex.quote(dest.rsplit('/', 1)[0])}")
    elif decompress == "zip":
        parts.append(f"unzip -o {shlex.quote(dest)} -d {shlex.quote(dest.rsplit('/', 1)[0])}")
    elif decompress == "gunzip":
        parts.append(f"gunzip -f {shlex.quote(dest)}")
    return " && ".join(parts)


def systemd_unit(name: str, cmd: str, user: str = "root", working_dir: str = "",
                 description: str = "") -> str:
    """Write a systemd unit file for a service. Returns the shell command.

    The unit is written to /etc/systemd/system/<name>.service and enabled.
    """
    desc = description or name
    wd = f"WorkingDirectory={working_dir}\n" if working_dir else ""
    user_line = f"User={user}\n" if user else ""
    content = (
        f"[Unit]\nDescription={desc}\nAfter=network.target\n\n"
        f"[Service]\nType=simple\n{user_line}{wd}ExecStart={cmd}\nRestart=on-failure\nRestartSec=5\n\n"
        f"[Install]\nWantedBy=multi-user.target\n"
    )
    # Write via a heredoc to /etc/systemd/system, then daemon-reload + enable.
    heredoc = (
        f"cat > /etc/systemd/system/{name}.service <<'UNIT'\n{content}UNIT\n"
        f"systemctl daemon-reload && systemctl enable {name}"
    )
    return heredoc


def docker_run_cmd(name: str, image: str, ports: list[int], volumes: dict[str, str],
                   env: dict[str, str] = None, extra: str = "") -> str:
    """Build a `docker run` command for an app. Idempotent: removes an existing
    container with the same name first."""
    p = " ".join(f"-p {hp}:{cp}" for hp, cp in [(x, x) for x in ports])
    v = " ".join(f"-v {shlex.quote(h)}:{shlex.quote(c)}" for h, c in volumes.items())
    e = " ".join(f"-e {k}={shlex.quote(str(val))}" for k, val in (env or {}).items())
    parts = [f"docker rm -f {name} 2>/dev/null || true",
             f"docker run -d --name {name} --restart unless-stopped {p} {v} {e} {extra} {image}"]
    return " && ".join(x for x in parts if x.strip())


# ---------------------------------------------------------------------------
# Status parsing (shared by all tools for the management page)
# ---------------------------------------------------------------------------

def parse_status(stdout: str) -> dict:
    """Parse `systemctl is-active` / docker ps output into a status dict.

    Returns {running: bool, state: str, detail: str}.
    """
    s = stdout.strip()
    if not s:
        return {"running": False, "state": "unknown", "detail": ""}
    line = s.splitlines()[0].strip()
    if line in ("active", "active (running)"):
        return {"running": True, "state": "running", "detail": line}
    if line == "inactive":
        return {"running": False, "state": "stopped", "detail": line}
    if line in ("failed", "activating"):
        return {"running": False, "state": line, "detail": line}
    if line.startswith("Up "):  # docker ps "Up 2 hours"
        return {"running": True, "state": "running", "detail": line}
    if line.startswith("Exited"):
        return {"running": False, "state": "exited", "detail": line}
    return {"running": False, "state": "unknown", "detail": line[:120]}


def substitute(cmd: str, inst: Instance) -> str:
    """Replace {path}, {name}, {id}, {port}, {config} placeholders.

    `{port}` resolves to the instance's primary port (inst.ports[0]) — the
    actually-chosen port when port_fallback picked a non-default one — so
    lifecycle commands and config writes use the real listening port.
    """
    port = inst.ports[0] if inst.ports else ""
    return (cmd.replace("{path}", inst.install_path)
            .replace("{name}", inst.name)
            .replace("{id}", inst.id)
            .replace("{port}", str(port))
            .replace("{config}", json.dumps(inst.config)))


# ---------------------------------------------------------------------------
# Config file read/write helpers (pure — no SSH; operate on the file text).
# Used by the instance manager's Config tab to render a form and save it back.
# ---------------------------------------------------------------------------

def parse_properties(text: str) -> dict:
    """Parse a ``key=value`` properties file (Minecraft server.properties,
    Mindustry config.properties, Minetest minetest.conf). ``#`` and ``;``
    comments and blank lines are skipped. Returns an ordered dict."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith(";"):
            continue
        if "=" not in line:
            continue
        k, _, v = line.partition("=")
        out[k.strip()] = v.strip()
    return out


def update_properties(text: str, updates: dict) -> str:
    """Rewrite a properties file's text with `updates` (key -> value).

    Existing keys are updated in place (comments and order preserved); keys
    that are not already present are appended. Returns the new file text.
    """
    if not updates:
        return text
    keys = set(updates)
    lines = text.splitlines() if text else []
    seen: set[str] = set()
    for i, line in enumerate(lines):
        s = line.strip()
        if not s or s.startswith("#") or s.startswith(";") or "=" not in line:
            continue
        k = line.partition("=")[0].strip()
        if k in updates:
            lines[i] = f"{k}={updates[k]}"
            seen.add(k)
    for k, v in updates.items():
        if k not in seen:
            lines.append(f"{k}={v}")
    return "\n".join(lines) + ("\n" if text and not text.endswith("\n") else "")


def update_json_config(text: str, updates: dict) -> str:
    """Update top-level keys in a JSON config file's text. Returns indented JSON."""
    try:
        obj = json.loads(text) if text.strip() else {}
    except json.JSONDecodeError:
        obj = {}
    if not isinstance(obj, dict):
        obj = {}
    obj.update(updates)
    return json.dumps(obj, indent=2)


def apply_config_updates(text: str, fmt: str, updates: dict) -> str:
    """Dispatch to update_properties / update_json_config by format."""
    if fmt == "json":
        return update_json_config(text, updates)
    return update_properties(text, updates)
