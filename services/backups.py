"""Backup commands: tar archives on the server, optional cron line. Pure."""
from __future__ import annotations

import posixpath
import re
import shlex
import time
from dataclasses import dataclass, field
from typing import Optional

from services.runner import Step


def slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip("-.")[:40] or "backup"


def backup_filename(name: str, ts: float) -> str:
    return f"{slug(name)}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(ts))}.tar.gz"


def validate_paths(src: str, dest: str) -> Optional[str]:
    for label, p in (("Folder to back up", src), ("Backup folder", dest)):
        if not p.startswith("/") or "\n" in p or "\x00" in p:
            return f"{label} must be an absolute path (starting with /)."
    if posixpath.normpath(src) == "/":
        return "Backing up the whole filesystem (/) isn't supported."
    s, d = posixpath.normpath(src), posixpath.normpath(dest)
    if d == s or d.startswith(s + "/"):
        return "The backup folder can't be inside the folder you're backing up."
    return None


def _excludes(excludes: list[str]) -> str:
    return " ".join(f"--exclude={shlex.quote(e.strip())}" for e in excludes if e.strip() and "\n" not in e)


def archive_command(src: str, dest_dir: str, name: str, ts: float, excludes: list[str]) -> tuple[str, str]:
    """-> (shell command, remote path of the archive)."""
    if (err := validate_paths(src, dest_dir)):
        raise ValueError(err)
    parent, base = posixpath.split(posixpath.normpath(src))
    path = posixpath.join(posixpath.normpath(dest_dir), backup_filename(name, ts))
    q = shlex.quote
    cmd = (f"mkdir -p {q(dest_dir)} && tar -czf {q(path)} {_excludes(excludes)} -C {q(parent or '/')} {q(base)} "
           f"&& ls -lh {q(path)}")
    return re.sub(r"\s{2,}", " ", cmd), path


def cron_command(src: str, dest_dir: str, name: str, excludes: list[str], keep_days: int = 0) -> str:
    """One-line cron command; `%` is escaped for crontab. Optionally prunes archives older than keep_days."""
    if (err := validate_paths(src, dest_dir)):
        raise ValueError(err)
    parent, base = posixpath.split(posixpath.normpath(src))
    q = shlex.quote
    d = posixpath.normpath(dest_dir)
    cmd = (f"mkdir -p {q(d)} && tar -czf {q(d)}/{slug(name)}-$(date +%Y%m%d-%H%M%S).tar.gz {_excludes(excludes)} "
           f"-C {q(parent or '/')} {q(base)}")
    if keep_days > 0:
        cmd += f" && find {q(d)} -maxdepth 1 -name {q(slug(name) + '-*.tar.gz')} -mtime +{int(keep_days)} -delete"
    return re.sub(r"\s{2,}", " ", cmd).replace("%", "\\%")


def parse_df_avail(text: str) -> int:
    """Available KB from the last line of `df -Pk`."""
    try:
        return int(text.strip().splitlines()[-1].split()[3])
    except (IndexError, ValueError):
        return 0


def is_backup_file(filename: str) -> bool:
    return filename.endswith((".tar.gz", ".tgz"))


# ---------------------------------------------------------------------------
# Off-server destinations (v1.7): upload the archive to S3 / SFTP / rclone.
# A backup that stays on the server it backs up is not a backup.
# ---------------------------------------------------------------------------

DEST_KINDS = ("local", "s3", "sftp", "rclone")

ENC_PREFIX = "enc:"


@dataclass
class DestSpec:
    kind: str
    label: str
    fields: list[tuple[str, str]]   # (config_key, label); optional ones below
    optional: set[str] = field(default_factory=set)
    icon: str = "CLOUD_UPLOAD"


DEST_SPECS: list[DestSpec] = [
    DestSpec("local", "On the server (no upload)", [], icon="SAVE"),
    DestSpec("s3", "S3 / B2 / R2 / MinIO",
             [("bucket", "Bucket"), ("prefix", "Path prefix (optional)"),
              ("endpoint", "Endpoint (blank for AWS)"),
              ("access_key", "Access key"), ("secret_key", "Secret key")],
             optional={"prefix", "endpoint"}, icon="CLOUD"),
    DestSpec("sftp", "SFTP / SCP",
             [("host", "Host"), ("user", "User"), ("port", "Port (blank=22)"),
              ("path", "Remote path")],
             optional={"port"}, icon="SWAP_HORIZONTAL"),
    DestSpec("rclone", "rclone remote (covers S3/B2/Drive/SFTP/…)",
             [("remote", "rclone remote name"), ("path", "Path under remote")],
             optional=set(), icon="SYNC"),
]


def dest_spec(kind: str) -> Optional[DestSpec]:
    for s in DEST_SPECS:
        if s.kind == kind:
            return s
    return None


def validate_destination(dest: dict) -> Optional[str]:
    kind = dest.get("kind", "")
    spec = dest_spec(kind)
    if spec is None:
        return f"Unknown destination type: {kind}"
    cfg = dest.get("config", {})
    for key, _label in spec.fields:
        if key in spec.optional:
            continue
        if not str(cfg.get(key, "")).strip():
            return f"{kind}: missing {key}"
    return None


def _basename(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def ensure_tool_cmd(kind: str) -> str:
    """Idempotently ensure the upload tool is present on the server.

    Uses the distro package manager (no curl|sh, per the framework rules).
    rclone/awscli come from the distro repos; scp from openssh-client.
    """
    if kind == "s3":
        return ("command -v aws >/dev/null 2>&1 || "
                "(apt-get install -y awscli 2>/dev/null || dnf install -y awscli 2>/dev/null || "
                "yum install -y awscli 2>/dev/null || apk add --no-cache aws-cli)")
    if kind == "sftp":
        return ("command -v scp >/dev/null 2>&1 || "
                "(apt-get install -y openssh-client 2>/dev/null || dnf install -y openssh-clients 2>/dev/null || "
                "yum install -y openssh-clients 2>/dev/null || apk add --no-cache openssh-client)")
    if kind == "rclone":
        return ("command -v rclone >/dev/null 2>&1 || "
                "(apt-get install -y rclone 2>/dev/null || dnf install -y rclone 2>/dev/null || "
                "yum install -y rclone 2>/dev/null || apk add --no-cache rclone)")
    return "true"


def upload_command(dest: dict, archive_path: str) -> str:
    """Pure: build the shell command that uploads `archive_path` to `dest`.

    Returns "" for the local destination (no upload). Secrets for S3 are
    passed as env prefixes on the command; the activity log redacts them
    (services/redact.py) and the runsheet shows the command to the user
    before it runs (it is their own backup). rclone/SFTP keep credentials
    out of the command entirely (rclone config / server-side SSH keys).
    """
    kind = dest.get("kind", "local")
    cfg = dest.get("config", {})
    base = _basename(archive_path)
    q = shlex.quote
    if kind == "local" or not kind:
        return ""
    if kind == "rclone":
        remote = cfg.get("remote", "").strip()
        path = cfg.get("path", "").strip().strip("/")
        target = f"{remote}:{path}/{base}" if path else f"{remote}:{base}"
        return f"rclone copyto {q(archive_path)} {q(target)} --quiet"
    if kind == "s3":
        bucket = cfg.get("bucket", "").strip()
        prefix = cfg.get("prefix", "").strip().strip("/")
        endpoint = cfg.get("endpoint", "").strip()
        ak = cfg.get("access_key", "").strip()
        sk = cfg.get("secret_key", "").strip()
        key = f"{prefix}/{base}" if prefix else base
        env = f"AWS_ACCESS_KEY_ID={q(ak)} AWS_SECRET_ACCESS_KEY={q(sk)}"
        ep = f" --endpoint-url {q(endpoint)}" if endpoint else ""
        return f"{env} aws s3 cp {q(archive_path)} s3://{bucket}/{key}{ep} --quiet"
    if kind == "sftp":
        host = cfg.get("host", "").strip()
        user = cfg.get("user", "").strip()
        port = cfg.get("port", "").strip() or "22"
        # Keep the remote path absolute (leading /) — scp needs host:/abs/path.
        path = cfg.get("path", "").strip().rstrip("/")
        pflag = f"-P {port}" if port and port != "22" else ""
        target = f"{user}@{host}:{path}/{base}" if path else f"{user}@{host}:~/{base}"
        parts = ["scp"]
        if pflag:
            parts.append(pflag)
        parts += [q(archive_path), q(target)]
        return " ".join(parts)
    return ""


def build_upload_steps(dest: dict, archive_path: str, sudo: bool = False) -> list[Step]:
    """The runsheet steps for an upload: ensure the tool exists, then upload."""
    kind = dest.get("kind", "local")
    if kind == "local" or not kind:
        return []
    tool = ensure_tool_cmd(kind)
    up = upload_command(dest, archive_path)
    if not up:
        return []
    steps = []
    if tool and tool != "true":
        steps.append(Step(f"Ensure {kind} tool is installed", tool, sudo=True, ignore_failure=True))
    steps.append(Step(f"Upload to {dest.get('name', kind)}", up, sudo=sudo))
    return steps


def cron_command_with_dest(src: str, dest_dir: str, name: str, excludes: list[str],
                           keep_days: int, dest: Optional[dict]) -> str:
    """Like cron_command, but if `dest` is set, also upload each fresh archive
    off-server and prune both local and remote (local prune only; remote
    retention is the destination's responsibility). `%` is escaped for cron."""
    base = cron_command(src, dest_dir, name, excludes, keep_days)
    if not dest or dest.get("kind", "local") == "local":
        return base
    # The cron tar writes dest_dir/<slug>-$(date +%Y%m%d-%H%M%S).tar.gz.
    # Upload that exact file, then we're done (remote retention handled by
    # the bucket/lifecycle policy; rclone/SFTP don't prune here).
    slug_name = slug(name)
    latest = f"{dest_dir}/{slug_name}-$(date +%Y%m%d-%H%M%S).tar.gz"
    up = upload_command(dest, latest)
    if not up:
        return base
    return f"{base} && {up}".replace("%", "\\%")


# ---- secret encryption (mirrors services/notifiers.py) ----

def _is_secret_key(k: str) -> bool:
    kl = k.lower()
    return any(w in kl for w in ("key", "secret", "password", "token"))


def encrypt_dest_config(dest: dict, vault) -> dict:
    if vault is None or getattr(vault, "locked", False):
        return dict(dest)
    cfg = dict(dest.get("config", {}))
    out = {}
    for k, v in cfg.items():
        if not _is_secret_key(k) or not isinstance(v, str) or not v.strip() or v.startswith(ENC_PREFIX):
            out[k] = v
            continue
        try:
            out[k] = ENC_PREFIX + vault.encrypt(v)
        except Exception:  # noqa: BLE001
            out[k] = v
    return {**dest, "config": out}


def decrypt_dest_config(dest: dict, vault) -> dict:
    cfg = dict(dest.get("config", {}))
    out = {}
    for k, v in cfg.items():
        if isinstance(v, str) and v.startswith(ENC_PREFIX) and vault is not None \
                and not getattr(vault, "locked", False):
            try:
                out[k] = vault.decrypt(v[len(ENC_PREFIX):])
            except Exception:  # noqa: BLE001
                out[k] = v
        else:
            out[k] = v
    return {**dest, "config": out}

