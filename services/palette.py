"""Command palette: items and fuzzy ranking. Pure."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Item:
    kind: str            # page | server | snippet | recent | service | container | site | file | folder | help
    title: str
    subtitle: str = ""
    key: str = ""        # payload (page key, id, path, command…)
    risk_level: Optional[str] = None   # for snippet/recent — drives a risk_badge in the UI


KIND_ORDER = {"page": 0, "server": 1, "snippet": 2, "recent": 3, "service": 4,
              "container": 5, "site": 6, "file": 7, "help": 8}


# Section grouping — items render under a translated header per group so the
# palette isn't an undifferentiated flat list. ``Pages`` first (the common
# "jump to" case), then ``Servers``, then runnable ``Commands`` + ``Recent``,
# then server inventory, then files, then ``Help`` last.
_GROUP_OF = {"page": "Pages", "server": "Servers", "snippet": "Commands", "recent": "Recent",
             "service": "Services", "container": "Containers", "site": "Sites",
             "file": "Files", "folder": "Files", "help": "Help"}
_GROUP_ORDER = ["Pages", "Servers", "Commands", "Recent", "Services",
                "Containers", "Sites", "Files", "Help"]


def group_of(kind: str) -> str:
    """The section-header key for a given item kind (e.g. ``"Commands"``).
    Unknown kinds → ``"Other"``."""
    return _GROUP_OF.get(kind, "Other")


def group_by(items: list[Item]) -> list[tuple[str, list[Item]]]:
    """Split ``items`` into ``(group_key, items)`` pairs in stable group order.

    Within a group the input order is preserved, so :func:`search`'s ranking
    survives grouping. Pure — testable without Flet. Empty input → ``[]``."""
    buckets: dict[str, list[Item]] = {}
    for it in items:
        buckets.setdefault(group_of(it.kind), []).append(it)
    known = [(g, buckets[g]) for g in _GROUP_ORDER if g in buckets]
    extra = [(g, buckets[g]) for g in buckets if g not in _GROUP_ORDER]
    return known + extra


def fuzzy_score(query: str, text: str) -> Optional[int]:
    """Subsequence match; higher is better. None if `query` isn't a subsequence of `text`."""
    q, t = query.lower().strip(), text.lower()
    if not q:
        return 0
    pos, score, prev = 0, 0, -2
    for ch in q:
        i = t.find(ch, pos)
        if i < 0:
            return None
        score += 10
        if i == prev + 1:
            score += 15                                   # consecutive characters
        if i == 0 or t[i - 1] in " -_./:":
            score += 12                                   # start of a word
        prev, pos = i, i + 1
    if t.startswith(q):
        score += 40
    elif q in t:
        score += 20
    return score - min(len(t), 60) // 6                   # prefer shorter titles


def search(items: list[Item], query: str, limit: int = 30) -> list[Item]:
    q = query.strip()
    if not q:
        return sorted(items, key=lambda i: (KIND_ORDER.get(i.kind, 9), i.title.lower()))[:limit]
    scored = []
    for it in items:
        a = fuzzy_score(q, it.title)
        b = fuzzy_score(q, it.subtitle)
        s = max([x for x in ((a + 20) if a is not None else None, b) if x is not None], default=None)
        if s is not None:
            scored.append((-s, KIND_ORDER.get(it.kind, 9), it.title.lower(), it))
    scored.sort(key=lambda x: x[:3])
    return [x[3] for x in scored[:limit]]
