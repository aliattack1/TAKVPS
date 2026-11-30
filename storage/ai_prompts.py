"""Saved AI prompt library — user-pinned prompts reusable across servers.

Distinct from ``ai_profiles`` (which stores *provider* credentials) and from
``snippets`` (which stores *shell commands*). This stores natural-language
prompts the user wants to fire often, e.g. "Audit my firewall" or
"Find what's eating disk space". Each prompt has a title, a body, and an
optional mode tag.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from .fsutil import atomic_write


@dataclass
class SavedPrompt:
    title: str
    body: str
    mode: str = ""          # optional: suggest / act / etc. (empty = default)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created_at: float = field(default_factory=time.time)


class PromptStore:
    """JSON-backed list of saved prompts. Stored unencrypted (no secrets)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._items: list[SavedPrompt] = []
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
            for d in raw.get("prompts", []):
                self._items.append(SavedPrompt(
                    title=d.get("title", ""), body=d.get("body", ""),
                    mode=d.get("mode", ""), id=d.get("id", uuid.uuid4().hex[:10]),
                    created_at=float(d.get("created_at", time.time()))))
        except (OSError, ValueError, TypeError):
            self._items = []

    def _flush(self) -> None:
        data = {"v": 1, "prompts": [asdict(p) for p in self._items]}
        atomic_write(self.path, json.dumps(data, indent=2), private=False)

    def list(self) -> list[SavedPrompt]:
        return sorted(self._items, key=lambda p: p.title.lower())

    def get(self, pid: str) -> Optional[SavedPrompt]:
        for p in self._items:
            if p.id == pid:
                return p
        return None

    def save(self, p: SavedPrompt) -> None:
        """Insert or update (matched by id)."""
        for i, existing in enumerate(self._items):
            if existing.id == p.id:
                self._items[i] = p
                self._flush()
                return
        self._items.append(p)
        self._flush()

    def delete(self, pid: str) -> None:
        self._items = [p for p in self._items if p.id != pid]
        self._flush()
