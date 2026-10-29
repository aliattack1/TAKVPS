"""Ring gauge and bar sparkline. Plain helper classes exposing `.control`."""
from __future__ import annotations

from typing import Optional, Sequence

import flet as ft

LEVEL_COLORS = {"ok": ft.Colors.GREEN, "warn": ft.Colors.AMBER, "crit": ft.Colors.RED}


class RingGauge:
    def __init__(self, title: str, size: int = 92) -> None:
        self._ring = ft.ProgressRing(value=0, stroke_width=9, width=size, height=size)
        self._pct = ft.Text("—", size=18, weight=ft.FontWeight.W_700)
        self._sub = ft.Text("", size=11, opacity=0.7)
        self.control = ft.Column(
            [ft.Stack([self._ring,
                       ft.Container(width=size, height=size, alignment=ft.Alignment.CENTER,
                                    content=self._pct)], width=size, height=size),
             ft.Text(title, size=12, weight=ft.FontWeight.W_600), self._sub],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2)

    def set(self, pct: Optional[float], lvl: str = "ok", sub: str = "") -> None:
        self._ring.value = 0 if pct is None else max(0.0, min(1.0, pct / 100))
        self._ring.color = LEVEL_COLORS[lvl]
        self._pct.value = "—" if pct is None else f"{pct:.0f}%"
        self._sub.value = sub


class Sparkline:
    """Dependency-free mini chart: a row of bars scaled to the data."""

    def __init__(self, n: int = 60, height: int = 44) -> None:
        self.n, self.height = n, height
        self._bars = [ft.Container(expand=True, height=1, border_radius=1, opacity=0.25)
                      for _ in range(n)]
        self.control = ft.Row(self._bars, spacing=1, height=height,
                              vertical_alignment=ft.CrossAxisAlignment.END)

    def set(self, values: Sequence[float], vmax: Optional[float] = None,
            color: Optional[str] = None) -> None:
        vals = list(values)[-self.n:]
        top = vmax if vmax else (max(vals, default=0) * 1.2 or 1.0)
        pad = self.n - len(vals)
        for i, bar in enumerate(self._bars):
            if i < pad:
                bar.height, bar.opacity = 1, 0.15
            else:
                v = vals[i - pad]
                bar.height = max(1, min(self.height, v / top * self.height))
                bar.opacity = 1.0
                bar.bgcolor = color
