"""Uptime accounting (v5, idea #10): persistent probe history per server.

The status page (services/statuspage.py) renders the CURRENT state only —
nobody records history, so it can't show real 30-day uptime percentages.
This module appends one JSONL line per probe result and computes uptime
windows from that history.

Design:
  * `record(path, server, ok, ...)` appends {ts, server, ok, detail} — one
    line per probe, capped at MAX lines with the same trim-keep pattern as
    the activity log.
  * `uptime_pct(rows, days)` is PURE: the percentage of ok probes in the
    last N days (by wall clock window, not by count — a chatty probe
    interval must not weight one day more than another).
  * `server_rows(path, server, days)` reads one server's window.
  * `summary_lines(path, servers, days)` renders the status-page block.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

MAX_LINES = 20000
KEEP = 15000


def record(path: Path, server: str, ok: bool, detail: str = "",
           latency_ms: Optional[float] = None,
           now: Optional[float] = None) -> None:
    """Append one probe result. Best-effort: never raises."""
    now = now if now is not None else time.time()
    line = json.dumps({"ts": round(now, 3), "server": server,
                       "ok": bool(ok), "detail": detail[:200],
                       "ms": latency_ms})
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        _trim(path)
    except OSError:
        pass


def _trim(path: Path) -> None:
    try:
        lines = path.read_text("utf-8").splitlines()
        if len(lines) > MAX_LINES:
            path.write_text("\n".join(lines[-KEEP:]) + "\n", "utf-8")
    except OSError:
        pass


def load(path: Path) -> list[dict]:
    try:
        out = []
        for ln in path.read_text("utf-8").splitlines():
            try:
                out.append(json.loads(ln))
            except ValueError:
                continue
        return out
    except OSError:
        return []


def server_rows(rows: list[dict], server: str, days: int,
                now: Optional[float] = None) -> list[dict]:
    """One server's probes within the last `days` days."""
    now = now if now is not None else time.time()
    cutoff = now - days * 86400
    return [r for r in rows
            if r.get("server") == server and r.get("ts", 0) >= cutoff]


def uptime_pct(rows: list[dict], now: Optional[float] = None) -> Optional[float]:
    """% of ok probes. None when there's no data (≠ 0% — unknown)."""
    if not rows:
        return None
    ok = sum(1 for r in rows if r.get("ok"))
    return 100.0 * ok / len(rows)


def availability_grade(pct: Optional[float]) -> str:
    """Standard availability tier for a percentage (None → unknown)."""
    if pct is None:
        return "—"
    if pct >= 99.9:
        return "three-nines+"
    if pct >= 99.0:
        return "two-nines"
    if pct >= 95.0:
        return "degraded"
    return "poor"


def summary_lines(history_file: Path, servers: list[str], days: int = 30,
                  now: Optional[float] = None) -> list[str]:
    """The status-page block: one 'name: 99.2% (30d, 213 probes)' per server.

    `history_file` is the JSONL path (see `history_path`), NOT the data dir."""
    rows = load(history_file)
    out: list[str] = []
    for name in servers:
        w = server_rows(rows, name, days, now=now)
        pct = uptime_pct(w)
        if pct is None:
            out.append(f"{name}: no probe history yet")
        else:
            out.append(f"{name}: {pct:.1f}% ({days}d, {len(w)} probes)")
    return out


def history_path(data_dir: Path) -> Path:
    return data_dir / "uptime_history.jsonl"
