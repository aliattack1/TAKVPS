"""TLS certificate manager: list certs, show expiry, renew, issue new ones.

Closes the partial gap left by the Nginx page (which can issue a cert via
`certbot --nginx` but never lists certs, shows expiry, or renews them).
This tool is a focused manager, not an installer-pattern catalog: it runs
read-only listing commands, parses the output, and offers Renew / Issue
actions through the runsheet.

Works with Let's Encrypt certs managed by certbot (the common case for
self-hosters without Caddy). Caddy auto-renews and is not covered here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


@dataclass
class CertInfo:
    name: str                       # certbot certificate name (primary domain)
    domains: list[str]
    expiry: str                     # raw expiry string from certbot
    days_left: Optional[int]        # None if unparseable
    path: str                       # fullchain.pem path
    source: str = "certbot"         # certbot | scan


# ---------------------------------------------------------------------------
# Listing commands (read-only)
# ---------------------------------------------------------------------------

def list_certs_cmd() -> str:
    """`certbot certificates` — the canonical list. Read-only."""
    return "certbot certificates 2>/dev/null"


def scan_live_dirs_cmd() -> str:
    """Fallback when certbot isn't installed: scan /etc/letsencrypt/live and
    read each cert's expiry with openssl. One line per cert:
    ``name|notAfter=...``."""
    return ("for d in /etc/letsencrypt/live/*/; do "
            "n=$(basename \"$d\"); "
            "e=$(openssl x509 -enddate -noout -in \"${d}cert.pem\" 2>/dev/null); "
            "echo \"$n|$e\"; done 2>/dev/null")


def has_certbot_cmd() -> str:
    return "command -v certbot >/dev/null 2>&1 && echo yes || echo no"


# ---------------------------------------------------------------------------
# Parsers (pure)
# ---------------------------------------------------------------------------

_EXPIRY_CLEAN = re.compile(r"\s*\(.*$")  # strip the "(VALID: 89 days)" suffix


def _days_from_expiry(expiry: str, now: Optional[datetime] = None) -> Optional[int]:
    if not expiry:
        return None
    now = now or datetime.now(timezone.utc)
    raw = _EXPIRY_CLEAN.sub("", expiry).strip()
    # certbot format: "2024-03-15 12:00:00+00:00"
    for fmt in ("%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(raw, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return int((dt - now).total_seconds() // 86400)
        except ValueError:
            continue
    return None


def parse_certs(stdout: str, now: Optional[datetime] = None) -> list[CertInfo]:
    """Parse `certbot certificates` output into CertInfo records."""
    out: list[CertInfo] = []
    cur: dict | None = None
    for line in stdout.splitlines():
        s = line.strip()
        # certbot prints "  Certificate Name: x" (some versions prefix a dash);
        # match either after stripping a leading "- ".
        if s.lstrip("- ").startswith("Certificate Name:"):
            if cur:
                out.append(_mk(cur, now))
            cur = {"name": s.split("Certificate Name:", 1)[1].strip(),
                   "domains": [], "expiry": "", "path": ""}
        elif cur is not None:
            if s.startswith("Domains:"):
                cur["domains"] = s.split(":", 1)[1].split()
            elif s.startswith("Expiry Date:"):
                cur["expiry"] = s.split(":", 1)[1].strip()
            elif s.startswith("Certificate Path:"):
                cur["path"] = s.split(":", 1)[1].strip()
    if cur:
        out.append(_mk(cur, now))
    return out


def _mk(d: dict, now: Optional[datetime]) -> CertInfo:
    return CertInfo(name=d.get("name", ""), domains=d.get("domains", []),
                    expiry=d.get("expiry", ""), days_left=_days_from_expiry(d.get("expiry", ""), now),
                    path=d.get("path", ""), source="certbot")


def parse_live_scan(stdout: str, now: Optional[datetime] = None) -> list[CertInfo]:
    """Parse the scan_live_dirs_cmd output: ``name|notAfter=Mar 15 12:00:00 2024 GMT``."""
    now = now or datetime.now(timezone.utc)
    out: list[CertInfo] = []
    for line in stdout.splitlines():
        if "|" not in line:
            continue
        name, _, exp = line.partition("|")
        name, exp = name.strip(), exp.strip()
        if not name:
            continue
        raw = exp.replace("notAfter=", "").strip()
        days = None
        for fmt in ("%b %d %H:%M:%S %Y %Z", "%b %d %H:%M:%S %Y"):
            try:
                dt = datetime.strptime(raw, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days = int((dt - now).total_seconds() // 86400)
                break
            except ValueError:
                continue
        out.append(CertInfo(name=name, domains=[name], expiry=raw, days_left=days,
                            path=f"/etc/letsencrypt/live/{name}/cert.pem", source="scan"))
    return out


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------

def renew_cmd(cert_name: Optional[str] = None) -> str:
    """Renew all due certs, or just one by name."""
    if cert_name:
        return f"certbot renew --cert-name {cert_name} --quiet"
    return "certbot renew --quiet"


def issue_cmd(domain: str, email: str, plugin: str = "nginx") -> str:
    """Issue a new Let's Encrypt cert for `domain`.

    plugin: 'nginx' (use the nginx authenticator + installer), 'standalone'
    (run a temporary HTTP server on :80 — needs port 80 free), or 'webroot'.
    """
    d = domain.strip()
    m = email.strip()
    if not d or "@" not in m:
        raise ValueError("A domain and a valid email are required.")
    flag = {"nginx": "--nginx", "standalone": "--standalone",
            "webroot": "--webroot -w /var/www/html"}.get(plugin, "--nginx")
    return (f"certbot certonly {flag} -d {d} -m {m} --agree-tos --no-eff-email -n")


def due_for_renewal(certs: list[CertInfo], within_days: int = 14) -> list[CertInfo]:
    """Certs expiring within `within_days` days (or already expired)."""
    return [c for c in certs if c.days_left is not None and c.days_left <= within_days]


def expiry_color(days_left: Optional[int]) -> str:
    """UI hint: green / amber / red for a cert's days-left."""
    if days_left is None:
        return "grey"
    if days_left < 0:
        return "red"
    if days_left <= 7:
        return "red"
    if days_left <= 30:
        return "amber"
    return "green"
