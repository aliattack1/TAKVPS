"""Monitoring dashboard. Built once; controls are updated in place on each poll."""
from __future__ import annotations

import time
from typing import Optional

import flet as ft

from core.errors import TakError
from core.fmt import human_duration, human_size
from services.i18n import translate
from services.monitor import Metrics, ProcInfo, Thresholds, level, overall_level
from .. import theme
from ..components.common import card, confirm, empty_row, loading_row, toast
from ..components.gauge import LEVEL_COLORS, LineChartSpark, RingGauge
from ..context import AppContext

_HEALTH = {"ok": "Healthy", "warn": "Warning", "crit": "Critical"}


def _rate(bps: float) -> str:
    return human_size(bps) + "/s"


def _section(title: str) -> ft.Control:
    return ft.Text(title, size=15, weight=ft.FontWeight.W_600)


def _kv(label: str, value: str) -> ft.Control:
    return ft.Row([ft.Text(label, opacity=0.7), ft.Text(value, weight=ft.FontWeight.W_500)],
                  alignment=ft.MainAxisAlignment.SPACE_BETWEEN)


class MonitorView:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page = ctx, ctx.page
        # Persian translation helper bound to the user's language.
        self._lang = ctx.store.data.language
        self._t = lambda s: translate(s, self._lang)  # noqa: E731
        self.last: Optional[Metrics] = None
        self.proc_mode = "cpu"

        self.health_dot = ft.Icon(ft.Icons.CIRCLE, size=12)
        self.health_txt = ft.Text(self._t("Waiting for data…"))
        self.status = ft.Text("", size=11, opacity=0.6)
        self.g_cpu, self.g_ram, self.g_swap = (RingGauge(self._t("CPU")),
                                                RingGauge(self._t("RAM")),
                                                RingGauge(self._t("Swap")))
        # use real `flet_charts.LineChart` sparklines when available
        # (and the user hasn't disabled them in Settings). LineChartSpark falls
        # back to the bar Sparkline on its own, so we always construct one and
        # let it pick.
        use_lines = bool(self.ctx.store.data.monitor_line_charts)
        self.sp_cpu = LineChartSpark(kind="cpu", enabled=use_lines)
        self.sp_ram = LineChartSpark(kind="ram", enabled=use_lines)
        self.sp_down = LineChartSpark(kind="down", enabled=use_lines)
        self.sp_up = LineChartSpark(kind="up", enabled=use_lines)
        self.t_cpu, self.t_ram = ft.Text("", size=12), ft.Text("", size=12)
        self.t_down, self.t_up = ft.Text("", size=12), ft.Text("", size=12)
        self.cores_col = ft.Column(spacing=4)
        self.disks_col = ft.Column(spacing=8)
        self.net_col = ft.Column(spacing=4)
        self.sys_col = ft.Column(spacing=4)
        self.proc_col = ft.Column(spacing=0)
        self.proc_toggle = ft.SegmentedButton(
            selected=["cpu"], on_change=self._on_proc_mode,
            segments=[ft.Segment(value="cpu", label=ft.Text(self._t("CPU"))),
                      ft.Segment(value="mem", label=ft.Text(self._t("Memory")))])

        def spark_card(title, t_val, sp, extra=None):
            return card(ft.Column([ft.Row([ft.Text(title, size=13, weight=ft.FontWeight.W_600),
                                           t_val], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                                   sp.control], spacing=6))

        self.export_btn = ft.IconButton(
            ft.Icons.IOS_SHARE, tooltip=self._t("Export metrics"), width=36, height=36,
            on_click=lambda _: self._export())

        self.custom_col = ft.Column(spacing=theme.SPACE, visible=False)
        self.control = ft.ListView(padding=theme.SPACE, spacing=theme.SPACE, expand=True, controls=[
            ft.Row([self.health_dot, self.health_txt, ft.Container(expand=True), self.status, self.export_btn]),
            card(ft.Row([self.g_cpu.control, self.g_ram.control, self.g_swap.control],
                        alignment=ft.MainAxisAlignment.SPACE_AROUND)),
            spark_card(self._t("CPU history"), self.t_cpu, self.sp_cpu),
            spark_card(self._t("RAM history"), self.t_ram, self.sp_ram),
            spark_card(self._t("Network ↓ download"), self.t_down, self.sp_down),
            spark_card(self._t("Network ↑ upload"), self.t_up, self.sp_up),
            self.custom_col,
            card(ft.ExpansionTile(title=ft.Text(self._t("Per-core CPU")), controls=[self.cores_col])),
            card(ft.Column([_section(self._t("Disks")), self.disks_col], spacing=8)),
            card(ft.Column([_section(self._t("Network & disk I/O")), self.net_col], spacing=4)),
            card(ft.Column([_section(self._t("System")), self.sys_col], spacing=4)),
            card(ft.Column([_section(self._t("Top processes")), self.proc_toggle, self.proc_col], spacing=6)),
        ])

    # ---- helpers ----
    def _thr(self) -> Thresholds:
        s = self.ctx.store.data
        return Thresholds(tuple(s.thr_cpu), tuple(s.thr_ram), tuple(s.thr_disk))

    def _on_proc_mode(self, e) -> None:
        self.proc_mode = next(iter(e.control.selected))
        if self.last:
            self._draw_procs(self.last)
            self.page.update()

    def set_status(self, text: str, update: bool = True) -> None:
        self.status.value = text
        if update:
            self.page.update()

    def _export(self) -> None:
        """Export the current monitor window as CSV + JSON.

        Writes the rolling history (cpu/ram/down/up time series) and the
        latest snapshot (load, swap, per-core, disks, top procs) to the
        download dir. Falls back to a copyable text dialog on mobile /
        when no download dir is set.
        """
        import csv as _csv, io as _io, json as _json, time as _time
        from pathlib import Path
        from ..components.common import toast
        m = self.last
        h = self.ctx.monitor.history
        # CSV: one row per sample, columns = cpu,ram,down,up
        csv_buf = _io.StringIO()
        w = _csv.writer(csv_buf)
        w.writerow(["sample", "cpu_pct", "ram_pct", "net_down_Bps", "net_up_Bps"])
        series = list(zip(h["cpu"], h["ram"], h["down"], h["up"]))
        for i, (c, r, d, u) in enumerate(series):
            w.writerow([i, f"{c:.1f}", f"{r:.1f}", f"{d:.0f}", f"{u:.0f}"])
        csv_text = csv_buf.getvalue()
        # JSON: history + the latest snapshot
        snap = {}
        if m:
            snap = {
                "taken_at": _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime(m.taken_at)),
                "cpu_pct": round(m.cpu, 1) if m.cpu is not None else None,
                "mem_pct": round(m.mem_pct, 1),
                "mem_used": m.mem_used_kb * 1024,
                "mem_total": m.mem_total_kb * 1024,
                "swap_pct": round(m.swap_pct, 1) if m.swap_total_kb else None,
                "load": list(m.load),
                "cores": m.cores,
                "net_down_Bps": round(m.net_down, 0),
                "net_up_Bps": round(m.net_up, 0),
                "disk_read_Bps": round(m.disk_read, 0),
                "disk_write_Bps": round(m.disk_write, 0),
                "per_core_cpu": [round(c, 1) for c in m.per_core] if m.per_core else [],
                "top_cpu": [{"pid": p.pid, "user": p.user, "cpu": p.cpu, "mem": p.mem, "cmd": p.cmd}
                            for p in m.top_cpu],
                "top_mem": [{"pid": p.pid, "user": p.user, "cpu": p.cpu, "mem": p.mem, "cmd": p.cmd}
                            for p in m.top_mem],
            }
        payload = _json.dumps({
            "server": self.ctx.active.target if self.ctx.active else "?",
            "exported_at": _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime()),
            "history_samples": len(series),
            "history": {"cpu": [round(c, 1) for c in h["cpu"]],
                        "ram": [round(r, 1) for r in h["ram"]],
                        "down": [round(d, 0) for d in h["down"]],
                        "up": [round(u, 0) for u in h["up"]]},
            "snapshot": snap,
        }, indent=2, ensure_ascii=False)
        dd = getattr(self.ctx.store.data, "download_dir", "") or ""
        saved = False
        if dd and Path(dd).exists():
            ts = _time.strftime("%Y%m%d-%H%M%S")
            try:
                Path(dd, f"takvps-metrics-{ts}.csv").write_text(csv_text, "utf-8")
                Path(dd, f"takvps-metrics-{ts}.json").write_text(payload, "utf-8")
                toast(self.page, self._t("Exported") + f" {len(series)} " + self._t("samples (CSV + JSON)"))
                saved = True
            except OSError:
                pass
        if not saved:
            # Fallback: show JSON in a copyable dialog.
            self.page.show_dialog(ft.AlertDialog(
                scrollable=True, modal=True,
                title=ft.Text(self._t("Export metrics")),
                content=ft.Container(width=380, content=ft.Column([
                    ft.Text(self._t("Long-press to select and copy."), size=12, opacity=0.7),
                    ft.TextField(value=payload[:20000], multiline=True, min_lines=8, max_lines=14,
                                 read_only=True, text_size=11)])),
                actions=[ft.TextButton(self._t("Close"),
                                       on_click=lambda _: self.page.pop_dialog())]))

    # ---- main update ----
    def apply(self, m: Optional[Metrics], update: bool = True) -> None:
        if m is None:
            return
        self.last = m
        t = self._thr()
        lc, lr = level(m.cpu, t.cpu), level(m.mem_pct, t.ram)
        ov = overall_level(m, t)
        self.health_dot.color = LEVEL_COLORS[ov]
        self.health_txt.value = self._t(_HEALTH[ov])
        self.status.value = self._t("Live") + " · " + time.strftime("%H:%M:%S", time.localtime(m.taken_at))

        self.g_cpu.set(m.cpu, lc, f"load {m.load[0]:.2f}")
        self.g_ram.set(m.mem_pct, lr, f"{human_size(m.mem_used_kb * 1024)} / {human_size(m.mem_total_kb * 1024)}")
        self.g_swap.set(m.swap_pct if m.swap_total_kb else None, level(m.swap_pct, (50, 80)),
                        human_size(m.swap_total_kb * 1024) if m.swap_total_kb else self._t("none"))

        h = self.ctx.monitor.history
        self.sp_cpu.set(h["cpu"], 100, LEVEL_COLORS[lc])
        self.sp_ram.set(h["ram"], 100, LEVEL_COLORS[lr])
        self.sp_down.set(h["down"], None, ft.Colors.BLUE)
        self.sp_up.set(h["up"], None, ft.Colors.TEAL)
        self.t_cpu.value = "—" if m.cpu is None else f"{m.cpu:.0f}%"
        self.t_ram.value = f"{m.mem_pct:.0f}%"
        self.t_down.value, self.t_up.value = _rate(m.net_down), _rate(m.net_up)

        # User-defined custom metrics: one spark card per metric. Rebuilt each
        # tick so newly-added metrics (from Settings) appear without restart.
        if m.custom:
            self.custom_col.visible = True
            self.custom_col.controls = []
            for name, val in m.custom.items():
                # read the pref per tick (not the __init__ snapshot) so a
                # Settings change applies on the next refresh without a rebuild
                sp = LineChartSpark(kind="custom",
                        enabled=bool(self.ctx.store.data.monitor_line_charts))
                series = list(h.get(name, []))
                sp.set(series, None, ft.Colors.PRIMARY)
                val_txt = ft.Text(f"{val:.0f}" if val is not None else "—", size=12)
                self.custom_col.controls.append(
                    card(ft.Column([ft.Row([ft.Text(name, size=13, weight=ft.FontWeight.W_600),
                                            val_txt],
                                           alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                                    sp.control], spacing=6)))
        else:
            self.custom_col.visible = False

        self.cores_col.controls = [
            ft.Row([ft.Text(str(i), width=24, size=12),
                    ft.ProgressBar(value=v / 100, color=LEVEL_COLORS[level(v, t.cpu)], expand=True),
                    ft.Text(f"{v:.0f}%", width=44, size=12, text_align=ft.TextAlign.END)])
            for i, v in enumerate(m.cores)] or [loading_row(self._t("Collecting…"))]

        self.disks_col.controls = [
            ft.Column([ft.Row([ft.Text(d.mount, expand=True, no_wrap=True),
                               ft.Text(f"{human_size(d.used_kb * 1024)} / {human_size(d.size_kb * 1024)}  "
                                       f"({d.pct}%)", size=12)]),
                       ft.ProgressBar(value=d.pct / 100, color=LEVEL_COLORS[level(d.pct, t.disk)])],
                      spacing=4) for d in m.mounts] or [empty_row(ft.Icons.STORAGE, self._t("No block-device mounts found."))]

        self.net_col.controls = [_kv(f"{i}", f"↓ {_rate(d)}   ↑ {_rate(u)}") for i, (d, u) in m.net.items()]
        self.net_col.controls.append(_kv(self._t("Disk I/O"), f"R {_rate(m.disk_read)}   W {_rate(m.disk_write)}"))

        rows = [_kv(self._t("Uptime"), human_duration(m.uptime_s)),
                _kv(self._t("Load 1 / 5 / 15"), " / ".join(f"{x:.2f}" for x in m.load)),
                _kv(self._t("Processes"), str(m.procs)), _kv(self._t("Logged-in users"), str(m.users))]
        if m.temp_c is not None:
            rows.append(_kv(self._t("Temperature"), f"{m.temp_c:.0f} °C"))
        info = self.ctx.sysinfo
        if info:
            rows += [_kv(self._t("OS"), info.distro or "—"), _kv(self._t("Kernel"), info.kernel or "—")]
        self.sys_col.controls = rows
        self._draw_procs(m)
        if update:
            self.page.update()

    def _draw_procs(self, m: Metrics) -> None:
        procs = m.top_cpu if self.proc_mode == "cpu" else m.top_mem
        if not procs:
            self.proc_col.controls = [empty_row(ft.Icons.PLAYLIST_REMOVE, self._t("Process list not available on this server."))]
            return
        self.proc_col.controls = [
            ft.Text(self._t("CPU % is the average since each process started, not the live value.")
                    if self.proc_mode == "cpu" else self._t("Memory % of RAM."), size=11, opacity=0.6)
        ] + [self._proc_row(p) for p in procs]

    def _proc_row(self, p: ProcInfo) -> ft.Control:
        return ft.Row([
            ft.Column([ft.Text(p.cmd, no_wrap=True, weight=ft.FontWeight.W_500),
                       ft.Text(f"PID {p.pid} · {p.user}", size=11, opacity=0.6)], spacing=0, expand=True),
            ft.Text(f"{p.cpu:.1f}% / {p.mem:.1f}%", size=12),
            ft.IconButton(ft.Icons.CLOSE, icon_size=20, width=44, height=44,
                          tooltip=self._t("Kill process"), on_click=lambda _, q=p: self._kill(q))],
            vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def _kill(self, p: ProcInfo) -> None:
        async def do():
            try:
                r = await self.ctx.ssh.run(f"kill -TERM {int(p.pid)}", timeout=10)
            except TakError as e:
                toast(self.page, e.message, error=True)
                return
            if r.ok:
                toast(self.page, self._t("Sent SIGTERM to") + f" {p.cmd} ({p.pid}).")
            elif "not permitted" in r.stderr.lower():
                toast(self.page, self._t("Permission denied — that process belongs to another user."), error=True)
            else:
                toast(self.page, r.stderr.strip() or self._t("Could not signal the process."), error=True)
        confirm(self.page, self._t("Kill process?"),
                self._t("Send SIGTERM to '{cmd}' (PID {pid}, user {user}). The process may not stop "
                        "immediately, and killing system processes can break the server.")
                .format(cmd=p.cmd, pid=p.pid, user=p.user),
                do, yes_label=self._t("Kill"))


def monitor_page(ctx: AppContext) -> ft.Control:
    view = MonitorView(ctx)
    ctx.monitor_view = view
    if ctx.monitor.last:
        view.apply(ctx.monitor.last, update=False)
    elif ctx.ssh.status.value != "connected":
        view.status.value = view._t("Not connected")
    else:
        view.status.value = view._t("Collecting first sample…")
    return view.control
