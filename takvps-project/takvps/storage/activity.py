"""Local activity log of commands the app ran on servers (JSON lines)."""
from __future__ import annotations

import json
import time
from pathlib import Path

MAX_LINES = 3000
KEEP = 2000


class ActivityLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def add(self, conn_id: str, conn_name: str, command: str, exit_code: int, source: str, risk: str) -> None:
        """`source`: "ai" for AI-initiated commands, "user" otherwise. Commands are redacted by callers."""
        rec = {"ts": time.time(), "conn": conn_id, "name": conn_name, "cmd": command[:2000],
               "exit": exit_code, "source": source, "risk": risk}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        try:
            lines = self.path.read_text("utf-8").splitlines()
            if len(lines) > MAX_LINES:
                self.path.write_text("\n".join(lines[-KEEP:]) + "\n", "utf-8")
        except OSError:
            pass

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def recent(self, n: int = 100) -> list[dict]:
        try:
            lines = self.path.read_text("utf-8").splitlines()[-n:]
        except OSError:
            return []
        out = []
        for ln in reversed(lines):
            try:
                out.append(json.loads(ln))
            except ValueError:
                continue
        return out
