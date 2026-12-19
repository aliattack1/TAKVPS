"""Home-screen widget endpoint: deploys a tiny probe + cron + web config to the
VPS so the Android widget can poll server health without the app running.

Architecture (mirrors services/statuspage.py):

    Android widget ──GET──▶ http://<server>/takvps-widget/<token>/widget.json
                                    ▲
                          nginx/Caddy serves the web root (static JSON)
                                    ▲
                          cron every 5 min runs takvps-probe.sh → widget.json

The probe re-runs the app's health command (the same ##-section script as
services/health.HEALTH_CMD) and computes the same score the Health page shows
(same penalty tiers as services/health.compute), so the widget always agrees
with the app. The token in the path makes the URL unguessable (24 hex chars
≈ 96 bits) — standard for static status endpoints that must be public but not
enumerable. The endpoint is read-only (the widget never writes), so there is
no CSRF surface; the token only gates read access.

Pure functions (`build_widget_json`, `probe_script`, `probe_cron_entry`,
`deploy_steps`, `remove_steps`, `widget_url`) are unit-tested in
tests/test_widget_endpoint.py; the awk score is verified against Python's
`compute()` on the same health output there too.
"""
from __future__ import annotations

import json
import re
import secrets
import shlex
import time

from services.health import HEALTH_CMD
from services.runner import Step
from services.service_installer import mkdir_cmd

# Paths on the server.
WIDGET_DIR = "/var/www/takvps-widget"          # web root (each token is a subdir)
PROBE_NAME = "takvps-probe.sh"                 # cron-run probe script (in token dir)
CRON_FILE = "/etc/cron.d/takvps-widget"        # cron.d entry (system cron)

# How often cron refreshes widget.json. The Android widget refreshes on its
# own schedule too (30 min + on tap); 5 minutes keeps the gap small without
# loading the server (the probe is a handful of /proc reads).
CRON_SCHEDULE = "*/5 * * * *"

# Score levels — same thresholds the Health page + nav-rail dot use.
LEVELS = ((90, "ok"), (60, "warn"), (0, "crit"))


def level_for(score: int | None) -> str:
    """Pure: score → ok/warn/crit (null → unknown)."""
    if score is None:
        return "unknown"
    for floor, name in LEVELS:
        if score >= floor:
            return name
    return "crit"


def new_token() -> str:
    """A fresh unguessable path token (24 hex chars)."""
    return secrets.token_hex(12)


def _health_script_raw() -> str:
    """HEALTH_CMD is `sh -c '<script>'`; return the raw <script> body so the
    probe can inline it (embedding the already-quoted wrapper would nest
    quotes and break)."""
    m = re.match(r"sh -c '(.*)'$", HEALTH_CMD, re.S)
    if not m:
        raise ValueError("HEALTH_CMD shape changed — update _health_script_raw()")
    return m.group(1)


def probe_script() -> str:
    """The shell script cron runs: runs the app's health script, computes the
    score + mem/disk/load in awk, and writes widget.json atomically.

    The awk is section-aware (##LOAD/##CORES/##MEM/##DISK/##FAILED/##REBOOT —
    the sections the health script emits) and applies the same penalty tiers
    as services/health.compute():
      disk %:       >=95→25, >=90→15, >=80→6
      mem %:        >=95→15, >=90→9,  >=80→3
      swap %:       >=80→4
      load/core:    >=2→15,  >=1→8,   >=0.7→3
      failed units: min(24, 8·n)   (service/socket/timer/mount)
      reboot req.:  6
    (security/updates need apt/dnf and would slow the probe — the widget is a
    glance, not a full audit; the Health page keeps those.)
    The script writes next to itself (its token dir), so no config is needed.
    """
    return f"""#!/bin/sh
# Managed by TAKVPS — home-screen widget probe. Do not edit; re-deploy the
# widget endpoint from the app to change it.
set -u
DIR=$(dirname "$0")
OUT="$DIR/widget.json"
TMP=$(mktemp)
HEALTH_OUT=$( {_health_script_raw()} 2>/dev/null)
SCORE=$(printf '%s\\n' "$HEALTH_OUT" | awk '
  BEGIN {{ score = 100; failed = 0; reboot = 0; total = 0; avail = 0; st = 0; sf = 0;
          load1 = 0; cores = 1; dpct = 0 }}
  /^##/ {{ sec = $0; next }}
  {{
    if (sec == "##LOAD") {{ split($0, a, " "); load1 = a[1] + 0 }}
    else if (sec == "##CORES") {{ cores = $1 + 0; if (cores < 1) cores = 1 }}
    else if (sec == "##MEM") {{
      split($0, m, ":")
      split(m[2], v, " ")
      if (m[1] == "MemTotal") total = v[1] + 0
      else if (m[1] == "MemAvailable") avail = v[1] + 0
      else if (m[1] == "SwapTotal") st = v[1] + 0
      else if (m[1] == "SwapFree") sf = v[1] + 0
    }}
    else if (sec == "##DISK") {{
      if (index($0, "/dev/") == 1) {{
        split($0, d, " "); split(d[5], p, "%"); pct = p[1] + 0
        if (pct >= dpct) dpct = pct
      }}
    }}
    else if (sec == "##FAILED") {{ if ($1 ~ /\\.(service|socket|timer|mount)$/) failed++ }}
    else if (sec == "##REBOOT") {{ if ($1 == "yes") reboot = 1 }}
  }}
  END {{
    mem_pct = (total > 0) ? (total - avail) / total * 100 : 0
    swap_pct = (st > 0) ? (st - sf) / st * 100 : 0
    lpc = (cores > 0) ? load1 / cores : 0
    score -= (dpct >= 95) ? 25 : (dpct >= 90) ? 15 : (dpct >= 80) ? 6 : 0
    score -= (mem_pct >= 95) ? 15 : (mem_pct >= 90) ? 9 : (mem_pct >= 80) ? 3 : 0
    score -= (swap_pct >= 90) ? 4 : (swap_pct >= 80) ? 4 : 0
    score -= (lpc >= 2) ? 15 : (lpc >= 1) ? 8 : (lpc >= 0.7) ? 3 : 0
    score -= (failed > 0) ? ((failed * 8 > 24) ? 24 : failed * 8) : 0
    score -= (reboot) ? 6 : 0
    if (score < 0) score = 0
    l = lpc * 100; if (l > 100) l = 100
    printf "%d %d %d %d", score, mem_pct, dpct, l
  }}
')
if [ -n "$SCORE" ]; then
  printf '{{"ts":%s,"score":%s,"mem":%s,"disk":%s,"load":%s}}' \\
    "$(date +%s)" $SCORE > "$TMP" && mv -f "$TMP" "$OUT"
else
  printf '{{"ts":%s,"score":null,"mem":null,"disk":null,"load":null}}' "$(date +%s)" > "$OUT"
  rm -f "$TMP"
fi
"""


def build_widget_json(score: int | None, mem: int | None = None,
                      disk: int | None = None, load: int | None = None,
                      ts: float | None = None) -> str:
    """Pure: the exact JSON the widget expects (tested). score null = the
    probe ran but couldn't compute — the widget shows its error state."""
    return json.dumps({
        "ts": int(ts if ts is not None else time.time()),
        "score": score,
        "mem": mem,
        "disk": disk,
        "load": load,
    }, separators=(",", ":"))


def probe_cron_entry(token: str) -> str:
    """The cron.d file body: run the probe every 5 minutes as root."""
    return f"{CRON_SCHEDULE} root {WIDGET_DIR}/{token}/{PROBE_NAME} >/dev/null 2>&1\n"


def widget_url(scheme: str, host: str, token: str, port: int = 0) -> str:
    """Pure: the URL the user pastes into the widget's config screen."""
    if port:
        return f"{scheme}://{host}:{port}/takvps-widget/{token}/widget.json"
    return f"{scheme}://{host}/takvps-widget/{token}/widget.json"


def _is_bare_ip(host: str) -> bool:
    """True for IPv4 / IPv6 literals (no domain TLS possible)."""
    if host.count(".") == 3 and all(p.isdigit() and 0 <= int(p) <= 255 for p in host.split(".")):
        return True
    return ":" in host and host[0].isdigit()          # rough IPv6 literal check


def deploy_steps(token: str, host: str = "", use_caddy: bool = True) -> list[Step]:
    """Stand the endpoint up, mirroring statuspage's deploy_steps:
    mkdir → probe script → first run → cron → web-server block (if host given).

    `host` is the domain OR IP the widget will fetch from. Bare IPs get a
    plain `http://` Caddy site (no TLS exists for IPs); domains get a normal
    site block (Caddy auto-HTTPS applies when it serves the domain).
    """
    q = shlex.quote
    webroot = f"{WIDGET_DIR}/{token}"
    probe = f"{webroot}/{PROBE_NAME}"
    steps = [
        Step("Create web root", mkdir_cmd(webroot), sudo=True),
        Step("Write probe script",
             f"cat > {q(probe)} <<'TAKVPS_PROBE'\n{probe_script()}TAKVPS_PROBE", sudo=True),
        Step("Make probe executable", f"chmod +x {q(probe)}", sudo=True),
        Step("Run probe once (first widget.json)", probe, sudo=True),
        Step("Install cron (every 5 min)",
             f"cat > {q(CRON_FILE)} <<'TAKVPS_CRON'\n{probe_cron_entry(token)}TAKVPS_CRON", sudo=True),
    ]
    if host:
        if use_caddy:
            # Bare IP → explicit http:// site (Caddy would otherwise try to
            # provision a certificate for the literal, which always fails).
            site = f"http://{host}" if _is_bare_ip(host) else host
            block = f"{site} {{\n  root * {q(WIDGET_DIR)}\n  file_server\n}}\n"
            steps += [
                Step("Add Caddy site block",
                     f"cat > /etc/caddy/Caddyfile.d/{q(host)}.caddy <<'TAKVPS_CAD'\n{block}TAKVPS_CAD",
                     sudo=True),
                Step("Reload Caddy", "systemctl reload caddy", sudo=True, ignore_failure=True),
            ]
        else:
            block = (f"server {{\n  listen 80;\n  server_name {host};\n"
                     f"  root {WIDGET_DIR};\n}}\n")
            steps += [
                Step("Add nginx server block",
                     f"cat > /etc/nginx/sites-available/{q(host)} <<'TAKVPS_NGX'\n{block}TAKVPS_NGX"
                     f" && ln -sf /etc/nginx/sites-available/{q(host)} /etc/nginx/sites-enabled/{q(host)}",
                     sudo=True),
                Step("Test + reload nginx", "nginx -t && systemctl reload nginx",
                     sudo=True, ignore_failure=True),
            ]
    return steps


def remove_steps() -> list[Step]:
    """Tear the endpoint down (cron + web root). Other sites are untouched."""
    q = shlex.quote
    return [
        Step("Remove cron entry", f"rm -f {q(CRON_FILE)}", sudo=True),
        Step("Remove web root", f"rm -rf {q(WIDGET_DIR)}", sudo=True),
    ]
