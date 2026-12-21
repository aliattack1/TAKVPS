"""Traffic budgets (v5, idea #8): monthly quota warnings for each server.

The Monitor already samples `down`/`up` counters (bytes) every poll; nobody
summed them into a monthly figure. This module turns a series of cumulative
counter snapshots into a month-to-date usage estimate, compares it with a
per-connection quota (GB), and produces warnings at 80% / 95% plus a
projected overage date.

PURE functions — no SSH, no UI. The caller (monitor poller / digest
collector / #10's probe history) feeds snapshots in; tests cover the math.

Counter model: Linux `/proc/net/dev` (and our MONITOR_CMD) report
cumulative bytes since boot, resetting on reboot. `month_usage()`
therefore takes [(ts, rx_bytes)] pairs and integrates the positive deltas
within the current calendar month, skipping negative jumps (reboot reset).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

WARN_PCT = 80.0
CRIT_PCT = 95.0


@dataclass
class BudgetState:
    """Result of evaluating one server's month-to-date usage vs its quota."""
    used_gb: float
    quota_gb: float
    pct: float
    level: str                     # "ok" | "warn" | "crit" | "over"
    projected_overage_days: Optional[int] = None


def month_start(now: Optional[float] = None) -> float:
    """Local-time midnight of the 1st of the current month."""
    now = now if now is not None else time.time()
    d = datetime.fromtimestamp(now)
    return datetime(d.year, d.month, 1).timestamp()


def month_usage(samples: list[tuple[float, int]], now: Optional[float] = None) -> float:
    """Bytes used this month from (ts, cumulative_rx_bytes) snapshots.

    Integrates positive deltas between consecutive samples that fall in the
    current calendar month. A negative delta (counter reset / reboot) is
    skipped, not counted as negative. Returns GB (float).
    """
    now = now if now is not None else time.time()
    start = month_start(now)
    pts = sorted([p for p in samples if p[0] is not None and p[1] is not None
                  and p[0] >= start], key=lambda p: p[0])
    total = 0
    for a, b in zip(pts, pts[1:]):
        delta = b[1] - a[1]
        if delta > 0:
            total += delta
    # An open-ended last sample: if the last snapshot is old, the delta to
    # `now` is unknowable — we deliberately do NOT extrapolate.
    return total / 1e9


def evaluate(used_gb: float, quota_gb: float,
             daily_rate_gb: Optional[float] = None,
             now: Optional[float] = None) -> BudgetState:
    """Compare usage with the quota; warn at 80/95%, project overage date.

    `daily_rate_gb` (recent average) powers the projection: days until the
    quota is exhausted at the current pace. None → no projection.
    """
    now = now if now is not None else time.time()
    if quota_gb <= 0:
        return BudgetState(used_gb=used_gb, quota_gb=quota_gb, pct=0.0, level="ok")
    pct = 100.0 * used_gb / quota_gb
    level = ("over" if used_gb > quota_gb
             else "crit" if pct >= CRIT_PCT
             else "warn" if pct >= WARN_PCT
             else "ok")
    projected = None
    if daily_rate_gb and daily_rate_gb > 0 and level in ("warn", "crit"):
        remaining = quota_gb - used_gb
        if remaining > 0:
            projected = max(1, int((remaining / daily_rate_gb) + 0.5))
        else:
            projected = 0
    return BudgetState(used_gb=used_gb, quota_gb=quota_gb, pct=pct,
                       level=level, projected_overage_days=projected)


def daily_rate(samples: list[tuple[float, int]], days: int = 7,
               now: Optional[float] = None) -> Optional[float]:
    """Average GB/day over the last `days` days of samples (for projection).
    Returns None when there's too little history (< 2 days span)."""
    now = now if now is not None else time.time()
    cutoff = now - days * 86400
    pts = sorted([p for p in samples if p[0] is not None and p[1] is not None
                  and cutoff <= p[0] <= now], key=lambda p: p[0])
    if len(pts) < 2 or pts[-1][0] - pts[0][0] < 2 * 86400:
        return None
    total = 0
    for a, b in zip(pts, pts[1:]):
        delta = b[1] - a[1]
        if delta > 0:
            total += delta
    span_days = max(1e-9, (pts[-1][0] - pts[0][0]) / 86400)
    return (total / 1e9) / span_days


def warning_text(st: BudgetState, name: str, lang: str = "en") -> str:
    """Human line for digests/toasts. English and Persian."""
    if st.level == "ok":
        return ""
    pct = f"{st.pct:.0f}%"
    if lang == "fa":
        base = f"{name}: {st.used_gb:.1f} از {st.quota_gb:.0f} گیگابایت ({pct})"
        if st.projected_overage_days is not None and st.projected_overage_days > 0:
            base += f" — حدود {st.projected_overage_days} روز تا سقف"
        elif st.level == "over":
            base = f"{name}: {st.used_gb:.1f} از {st.quota_gb:.0f} گیگابایت — فراتر از سقف!"
        return base
    base = f"{name}: {st.used_gb:.1f} of {st.quota_gb:.0f} GB ({pct})"
    if st.projected_overage_days is not None and st.projected_overage_days > 0:
        base += f" — ~{st.projected_overage_days}d to the cap"
    elif st.level == "over":
        base = f"{name}: {st.used_gb:.1f} of {st.quota_gb:.0f} GB — over the cap!"
    return base
