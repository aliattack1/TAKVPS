"""Compliance report export (v5, idea #24).

The data for an auditor already exists — hardening actions and their
status_cmd results, certificate inventory, firewall state, failed units,
audit-chain verification — but it's scattered across pages. This module
gathers it into ONE self-contained HTML report the user can share/print.

Design:
  * `collect(ssh, ...)` — one SSH pass: run every hardening entry's
    status_cmd + the cert scan + firewall + failed units. Returns a dict.
  * `build_html(data)` — PURE: dict in, standalone HTML out (inline CSS,
    no external assets, print-friendly). Tests feed fixture dicts.
  * `verify_summary(results)` — formats the audit-chain verification
    result (services/audit_chain.py) for the report.
"""
from __future__ import annotations

import html
import time
from typing import Optional


# ---------------------------------------------------------------------------
# data collection (one connection, many commands)
# ---------------------------------------------------------------------------

async def collect(ssh, hardening_module, timeout: int = 20) -> dict:
    """Run every hardening status_cmd + supporting queries. Returns a dict
    with: server, generated, items[{name, category, status}], certs[],
    firewall, failed_units[], audit (filled by the caller if available)."""
    from services import certificates as CERT

    items = []
    for entry in hardening_module.CATALOG:
        try:
            r = await ssh.run(entry.status_cmd, timeout=timeout)
            out = (r.stdout or "").strip().splitlines()
            status = out[0].strip() if out else "unknown"
        except Exception:  # noqa: BLE001
            status = "error"
        items.append({"name": entry.name, "category": entry.category,
                      "status": status.lower()})

    certs = []
    try:
        r = await ssh.run(CERT.list_certs_cmd(), timeout=timeout)
        from services.certificates import parse_certs
        certs = [{"name": c.name, "domains": c.domains, "days_left": c.days_left}
                 for c in parse_certs(r.stdout)]
    except Exception:  # noqa: BLE001
        pass

    firewall = "unknown"
    try:
        r = await ssh.run(
            "b=$(for t in ufw firewall-cmd nft iptables; do command -v $t >/dev/null 2>&1 "
            "&& echo $t && break; done); echo backend=$b; "
            "command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | head -1", timeout=15)
        for line in (r.stdout or "").splitlines():
            if line.startswith("backend="):
                firewall = line[8:] or "none"
    except Exception:  # noqa: BLE001
        pass

    failed_units = []
    try:
        r = await ssh.run("systemctl --failed --no-legend --plain 2>/dev/null | head -20",
                          timeout=15)
        failed_units = [l.split()[0] for l in (r.stdout or "").splitlines()
                        if l.strip() and not l.strip().startswith("(")]
    except Exception:  # noqa: BLE001
        pass

    return {"server": "", "generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
            "items": items, "certs": certs, "firewall": firewall,
            "failed_units": failed_units, "audit": None}


def verify_summary(verify_results) -> str:
    """One-line audit-chain status from audit_chain.verify output."""
    try:
        from services.audit_chain import is_log_intact, summary_text
        if not verify_results:
            return "No activity log yet."
        return summary_text(verify_results) + (" (intact)" if is_log_intact(verify_results) else "")
    except Exception:  # noqa: BLE001
        return "unknown"


# ---------------------------------------------------------------------------
# pure HTML rendering
# ---------------------------------------------------------------------------

_CSS = """
  :root {--ok:#1b8e3e;--bad:#c0392b;--unk:#8a92a3;--ink:#0b0f19;--muted:#5b6373;
         --bg:#f5f6f8;--card:#fff;--line:#e3e6ee;}
  * {box-sizing:border-box;}
  body {margin:0;font:15px/1.55 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--ink);}
  .wrap {max-width:760px;margin:0 auto;padding:28px 16px;}
  h1 {font-size:1.5rem;margin:0 0 2px;}
  h2 {font-size:1.05rem;margin:26px 0 10px;}
  .sub {color:var(--muted);font-size:13px;margin-bottom:18px;}
  .pill {display:inline-block;padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;}
  .pill.active {background:#e6f4ea;color:var(--ok);}
  .pill.inactive {background:#fdeceb;color:var(--bad);}
  .pill.unknown, .pill.error {background:#eef0f4;color:var(--unk);}
  table {width:100%;border-collapse:collapse;background:var(--card);border-radius:10px;overflow:hidden;}
  th, td {text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);font-size:13.5px;vertical-align:top;}
  th {background:#f0f2f6;font-size:12.5px;letter-spacing:.02em;}
  tr:last-child td {border-bottom:none;}
  .foot {color:var(--muted);font-size:12px;margin-top:22px;}
  .bad-list {background:#fdeceb;border-radius:10px;padding:10px 14px;color:var(--bad);font-size:13.5px;}
  @media print {.wrap{padding:0} body{background:#fff}}
"""


def _esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def _status_class(status: str) -> str:
    s = (status or "").lower()
    if s in ("active", "ok", "enabled", "running"):
        return "active"
    if s in ("inactive", "failed", "down", "stopped"):
        return "inactive"
    return "unknown"


def build_html(data: dict) -> str:
    """PURE: data dict → standalone responsive HTML."""
    server = _esc(data.get("server") or "server")
    generated = _esc(data.get("generated") or
                     time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()))
    items = data.get("items") or []
    certs = data.get("certs") or []
    failed = data.get("failed_units") or []
    firewall = _esc(data.get("firewall") or "unknown")
    audit = _esc(data.get("audit") or "not included in this report")

    applied = sum(1 for i in items if _status_class(i.get("status", "")) == "active")
    score = f"{applied}/{len(items)}" if items else "—"

    rows = "\n".join(
        f'<tr><td>{_esc(i.get("name",""))}</td><td>{_esc(i.get("category",""))}</td>'
        f'<td><span class="pill {_status_class(i.get("status",""))}">{_esc(i.get("status",""))}</span></td></tr>'
        for i in items)
    cert_rows = "\n".join(
        f'<tr><td>{_esc(c.get("name",""))}</td><td>{_esc(c.get("domains",""))}</td>'
        f'<td>{_esc(c.get("days_left","—"))}</td></tr>'
        for c in certs) or '<tr><td colspan="3">No certificates found.</td></tr>'
    failed_html = (f'<div class="bad-list">Failed units: '
                   + _esc(", ".join(failed)) + '</div>') if failed else \
        '<div class="pill active">No failed units</div>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TAKVPS compliance report — {server}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="wrap">
  <h1>Compliance report — {server}</h1>
  <div class="sub">Generated {generated} · hardening applied: {score}</div>
  <h2>Hardening controls</h2>
  <table><tr><th>Control</th><th>Category</th><th>Status</th></tr>{rows}</table>
  <h2>Firewall</h2>
  <div>Backend: <span class="pill {_status_class(firewall if firewall != 'none' else 'inactive')}">{firewall}</span></div>
  <h2>TLS certificates</h2>
  <table><tr><th>Certificate</th><th>Domains</th><th>Days left</th></tr>{cert_rows}</table>
  <h2>Failed units</h2>
  {failed_html}
  <h2>Audit log integrity</h2>
  <div>{audit}</div>
  <div class="foot">Generated by TAKVPS (client-only; data collected over SSH at report time).
  Statuses reflect the moment of generation and are not continuous monitoring.</div>
</div>
</body>
</html>"""
