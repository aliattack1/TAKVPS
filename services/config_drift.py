"""Config drift detection (v5, idea #9): re-capture a server's state and
diff it against the last known snapshot.

Profiles (services/profiles.py) capture *installed apps*; nothing watches
whether the server's *configuration* quietly changed — a new sudoer, sshd
directives flipped, extra cron jobs, an unknown listening port. This module
turns Profiles from an installer into a security monitor.

Design:
  * `capture()` builds a FINGERPRINT from one SSH pass: a single sh script
    that emits stable `key=value` lines. PURE given the command output —
    tests feed fixture output.
  * `diff()` compares two fingerprints and returns human-readable drift
    entries, classified add/remove/change. Empty diff = no drift.
  * The UI (Profiles page) offers "Check for changes": runs the capture,
    diffs against the stored fingerprint for that server, and shows the
    result. Accepting the result stores the new fingerprint as baseline.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# the capture command (ONE ssh exec; POSIX sh, busybox-safe, no sudo)
# ---------------------------------------------------------------------------

CAPTURE_CMD = (
    # sudoers: every authorized user line (stripped of comments)
    "echo '---sudoers'; "
    "for f in /etc/sudoers /etc/sudoers.d/*; do "
    "[ -f \"$f\" ] && grep -vE '^[[:space:]]*(#|$)' \"$f\" 2>/dev/null; done; "
    # sshd effective directives that matter for security
    "echo '---sshd'; "
    "sshd -T 2>/dev/null | grep -E '^(permitrootlogin|passwordauthentication|"
    "kbdinteractiveauthentication|pubkeyauthentication|x11forwarding|"
    "allowtcpforwarding|maxauthtries|port) ' ; "
    # cron jobs (root + spool) — one line each, user-prefixed
    "echo '---cron'; "
    "for u in $(cut -d: -f1 /etc/passwd 2>/dev/null); do "
    "crontab -l -u \"$u\" 2>/dev/null | grep -vE '^[[:space:]]*(#|$)' "
    "| sed \"s/^/$u /\"; done; "
    "ls /etc/cron.d 2>/dev/null | grep -vE '^\\.' | while read f; do "
    "echo \"cron.d/$f\"; done; "
    # listening ports (ss; number-only, sorted)
    "echo '---listen'; "
    "ss -tuln 2>/dev/null | awk 'NR>1 {print $5}' | rev | cut -d: -f1 | rev "
    "| grep -E '^[0-9]+$' | sort -un; "
    # enabled non-template systemd units
    "echo '---enabled'; "
    "systemctl list-unit-files --state=enabled --no-legend --no-pager 2>/dev/null "
    "| awk '{print $1}' | grep -vE '\\.(target|slice)$'; "
    # installed hardening-relevant packages
    "echo '---pkgs'; "
    "for p in ufw fail2ban unattended-upgrades apparmor auditd; do "
    "command -v \"$p\" >/dev/null 2>&1 || dpkg -s \"$p\" >/dev/null 2>&1 && echo \"$p\"; done"
)


# ---------------------------------------------------------------------------
# parse + diff
# ---------------------------------------------------------------------------

SECTIONS = ("sudoers", "sshd", "cron", "listen", "enabled", "pkgs")


def parse_capture(out: str) -> dict[str, list[str]]:
    """Split CAPTURE_CMD output into {section: [lines]} (sorted, deduped)."""
    result: dict[str, list[str]] = {k: [] for k in SECTIONS}
    current: Optional[str] = None
    for raw in (out or "").splitlines():
        line = raw.rstrip()
        if line.startswith("---") and line[3:] in SECTIONS:
            current = line[3:]
            continue
        if current and line.strip():
            result[current].append(line.strip())
    for k in SECTIONS:
        result[k] = sorted(set(result[k]))
    return result


@dataclass
class DriftEntry:
    kind: str          # "added" | "removed"
    section: str
    line: str


@dataclass
class DriftReport:
    server: str
    changed: bool
    entries: list[DriftEntry] = field(default_factory=list)

    def summary(self) -> str:
        if not self.changed:
            return f"{self.server}: no drift — configuration matches the baseline."
        n = len(self.entries)
        return f"{self.server}: {n} change{'s' if n != 1 else ''} since the baseline."

    def lines(self) -> list[str]:
        out = []
        for e in self.entries:
            mark = "+" if e.kind == "added" else "−"
            out.append(f"{mark} {e.section}: {e.line}")
        return out


def diff(baseline: dict[str, list[str]], current: dict[str, list[str]]) -> list[DriftEntry]:
    """Compare two fingerprints. Added = in current only; removed = baseline only."""
    out: list[DriftEntry] = []
    for sec in SECTIONS:
        base = set(baseline.get(sec) or [])
        cur = set(current.get(sec) or [])
        for ln in sorted(cur - base):
            out.append(DriftEntry("added", sec, ln))
        for ln in sorted(base - cur):
            out.append(DriftEntry("removed", sec, ln))
    return out


def compare(server: str, baseline_out: str, current_out: str) -> DriftReport:
    """Convenience: parse both command outputs and diff them."""
    entries = diff(parse_capture(baseline_out), parse_capture(current_out))
    return DriftReport(server=server, changed=bool(entries), entries=entries)


# ---------------------------------------------------------------------------
# fingerprint store (one file per app data dir, JSON)
# ---------------------------------------------------------------------------

def store_path(data_dir) -> "object":
    return data_dir / "drift_baselines.json"


def load_baselines(path) -> dict:
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def save_baseline(path, server: str, capture_out: str) -> None:
    data = load_baselines(path)
    data[server] = {"ts": __import__("time").time(),
                    "fingerprint": parse_capture(capture_out)}
    path.write_text(json.dumps(data, indent=2), "utf-8")
