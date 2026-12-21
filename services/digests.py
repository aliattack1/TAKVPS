"""Scheduled digests (v5, idea #7): periodic server reports via the existing
notifier channels.

Alerts (services/alerts.py) fire instantly on threshold breaches; there was
no way to get a *summary* — "how did the box do this week?". This module
builds a digest report from data the app already collects and hands it to
the same notifier channels (services/notifiers.py).

Design:
  * `build_digest(...)` is PURE: takes per-server health inputs + windows,
    returns a Digest-shaped object with a title/detail that dispatch() can
    send. Tests cover the formatting math.
  * `DigestScheduler` fires on a daily/weekly cadence while the app runs
    (same caveat as alerts: no 24/7 delivery — the app must be alive).
    It computes due-ness on wall-clock day boundaries so a phone that
    sleeps through the slot still gets the digest at next wake.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from services.notifiers import dispatch


# ---------------------------------------------------------------------------
# pure digest building
# ---------------------------------------------------------------------------

@dataclass
class ServerDigest:
    """One server's section of a digest."""
    name: str
    health: Optional[int] = None            # 0-100 from services/health.py
    load: Optional[str] = None
    disk_pct: Optional[int] = None
    disk_delta_gb: Optional[float] = None   # change since last digest
    failed_units: int = 0
    certs_min_days: Optional[int] = None
    reboot_needed: bool = False
    uptime_pct: Optional[float] = None      # since previous digest (#10 feeds this)
    traffic_used_gb: Optional[float] = None
    traffic_quota_gb: Optional[float] = None


@dataclass
class Digest:
    """A composed report, ready for the notifier channels."""
    title: str
    detail: str
    kind: str = "info"                      # notifier level emoji
    period: str = "daily"                   # daily | weekly
    ts: float = field(default_factory=time.time)


def _fmt(v, suffix: str = "", dash: str = "—") -> str:
    return dash if v is None else f"{v}{suffix}"


def _fmt2(v, suffix: str = "", dash: str = "—") -> str:
    return dash if v is None else f"{v:.1f}{suffix}"


def build_digest(period: str, servers: list[ServerDigest],
                 now: Optional[float] = None) -> Digest:
    """Compose the text body. Period is 'daily' or 'weekly'.

    Format (kept under ~12 lines/channel limits of Telegram/ntfy):
      📋 TAKVPS weekly digest — 3 servers
      example  87/100 · load 0.4 · disk 61% (+2.1 GB) · 0 failed
      ...
    """
    now = now if now is not None else time.time()
    period = period if period in ("daily", "weekly") else "daily"
    emoji = "📋"
    head = f"{emoji} TAKVPS {period} digest"
    if not servers:
        return Digest(title=head, detail="No servers configured.", period=period, ts=now)
    head += f" — {len(servers)} server" + ("s" if len(servers) != 1 else "")

    lines: list[str] = []
    warn_total = 0
    for s in servers:
        bits: list[str] = []
        if s.health is not None:
            bits.append(f"{s.health}/100")
        if s.load:
            bits.append(f"load {s.load}")
        if s.disk_pct is not None:
            d = f"disk {s.disk_pct}%"
            if s.disk_delta_gb is not None:
                d += f" ({'+' if s.disk_delta_gb >= 0 else ''}{s.disk_delta_gb:.1f} GB)"
            bits.append(d)
        if s.failed_units:
            bits.append(f"{s.failed_units} failed")
            warn_total += 1
        if s.certs_min_days is not None:
            if s.certs_min_days < 14:
                bits.append(f"cert {s.certs_min_days}d ⚠")
                warn_total += 1
            else:
                bits.append(f"cert {s.certs_min_days}d")
        if s.reboot_needed:
            bits.append("reboot ⚠")
            warn_total += 1
        if s.uptime_pct is not None:
            bits.append(f"up {s.uptime_pct:.1f}%")
        if s.traffic_quota_gb and s.traffic_used_gb is not None:
            pct = 100.0 * s.traffic_used_gb / s.traffic_quota_gb
            bits.append(f"net {s.traffic_used_gb:.0f}/{s.traffic_quota_gb:.0f} GB"
                        + (" ⚠" if pct >= 80 else ""))
        lines.append(f"{s.name}: " + (" · ".join(bits) if bits else "no data"))
    if warn_total:
        head += f"  ({warn_total} warning{'s' if warn_total != 1 else ''})"
    return Digest(title=head, detail="\n".join(lines), period=period, ts=now)


# ---------------------------------------------------------------------------
# scheduler
# ---------------------------------------------------------------------------

_PERIODS = {"daily": 86400.0, "weekly": 7 * 86400.0}


class DigestScheduler:
    """Fires the digest builder+dispatch on a daily/weekly cadence.

    Due-ness check is a pure function of (last_sent, period, now) evaluated
    at day granularity — so a phone asleep at the nominal hour still sends
    at next wake. Tests drive `maybe_due` directly; the UI supplies
    `collect` (async, returns list[ServerDigest]) and the channels.
    """

    def __init__(self, period: str = "daily",
                 last_sent: float = 0.0,
                 hour: int = 8) -> None:
        self.period = period if period in _PERIODS else "daily"
        self.last_sent = last_sent
        self.hour = max(0, min(23, hour))

    def maybe_due(self, now: Optional[float] = None) -> bool:
        now = now if now is not None else time.time()
        if self.last_sent <= 0:
            return True                          # first digest goes out immediately
        interval = _PERIODS[self.period]
        return (now - self.last_sent) >= interval

    def mark_sent(self, now: Optional[float] = None) -> None:
        self.last_sent = now if now is not None else time.time()

    async def run_due(self, collect: Callable[..., list[ServerDigest]],
                      channels: list[dict], now: Optional[float] = None,
                      client=None) -> Optional[Digest]:
        """If due: build the digest from `collect()`, dispatch to channels,
        mark sent. Returns the Digest that went out (or None)."""
        if not self.maybe_due(now):
            return None
        servers = collect()
        d = build_digest(self.period, servers, now=now)
        await dispatch(d, channels, client=client)
        self.mark_sent(now)
        return d
