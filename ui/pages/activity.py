"""Activity log: everything state-changing this app ran on your servers (stored only on this device)."""
from __future__ import annotations

import asyncio

import flet as ft

from core.fmt import time_ago
from services.i18n import translate
from .. import theme
from ..components.common import confirm, risk_badge
from ..context import AppContext

FILTERS = [("all", "All"), ("ai", "AI"), ("user", "You"), ("snippet", "Commands"), ("other", "Other")]
_KNOWN = {"ai", "user", "snippet", "deploy"}
# Risk filter options — the levels risk_tier_style knows. "all" shows everything.
RISK_LEVELS = ["safe", "writes", "destructive", "dangerous"]


def activity_page(ctx: AppContext) -> ft.Control:
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731

    def _src_label(src: str) -> str:
        """A translated one-word source label for row subtitles + detail."""
        if src == "ai":
            return _t("AI")
        if src == "user":
            return _t("You")
        if src in ("snippet", "deploy"):
            return _t("Command")
        return _t("Other") if src else "—"

    state = {"f": "all", "r": "all", "recs": []}  # recs loaded lazily
    search = ft.TextField(hint_text=_t("Search commands"), dense=True, prefix_icon=ft.Icons.SEARCH, expand=True)
    seg = ft.SegmentedButton(selected=["all"], segments=[ft.Segment(value=k, label=ft.Text(_t(v))) for k, v in FILTERS])
    risk_filter = ft.Dropdown(
        options=[ft.dropdown.Option(key="all", text=_t("All risk"))]
                + [ft.dropdown.Option(key=lvl, text=theme.risk_tier_style(lvl)[2]) for lvl in RISK_LEVELS],
        value="all", dense=True, width=170, tooltip=_t("Filter by risk"))
    lst = ft.ListView(expand=True, spacing=6)
    # defer the disk read to a background task so the page
    # renders immediately with a "Loading…" placeholder instead of blocking.
    recs = []  # will be filled by _first()

    def match(r: dict) -> bool:
        f, src = state["f"], r.get("source", "")
        if f == "snippet" and src not in ("snippet", "deploy"):
            return False
        if f == "ai" and src != "ai":
            return False
        if f == "user" and src != "user":
            return False
        if f == "other" and src in _KNOWN:
            return False
        rf = state["r"]
        if rf != "all" and r.get("risk") != rf:
            return False
        q = (search.value or "").lower()
        return not q or q in r.get("cmd", "").lower() or q in r.get("name", "").lower()

    def detail(r: dict) -> None:
        page.show_dialog(ft.AlertDialog(
                        title=ft.Text(r.get("name") or _t("Command")), scrollable=True,
            content=ft.Container(width=360, content=ft.Column([
                ft.Row([risk_badge(r.get("risk"), lang),
                        ft.Text(f"{_src_label(r.get('source'))} · {time_ago(r['ts'])} · exit: {r.get('exit')}",
                                size=12, opacity=0.8, expand=True)], spacing=8),
                ft.Text(r.get("cmd", ""), font_family="monospace", size=11, selectable=True)], tight=True)),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: page.pop_dialog())]))

    def draw(_=None) -> None:
        state["f"] = next(iter(seg.selected))
        state["r"] = risk_filter.value or "all"
        rows = []
        for r in filter(match, recs):
            ok = r.get("exit") in (0, None)
            src = r.get("source", "")
            rows.append(ft.Container(
                border_radius=theme.RADIUS, padding=theme.SPACE, ink=True, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                on_click=lambda _, r=r: detail(r),
                content=ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE if ok else ft.Icons.ERROR, size=18,
                                        color=ft.Colors.GREEN if ok else ft.Colors.ERROR),
                                ft.Column([ft.Text(r.get("cmd", "").splitlines()[0][:70] if r.get("cmd") else "", font_family="monospace",
                                                   size=11, no_wrap=True),
                                           ft.Text(f"{_src_label(src)} · {r.get('name') or '—'} · {time_ago(r['ts'])}", size=10, opacity=0.7)],
                                          spacing=1, expand=True),
                                risk_badge(r.get("risk"), lang)],
                               vertical_alignment=ft.CrossAxisAlignment.CENTER)))
        lst.controls = rows or [ft.Container(padding=24, content=ft.Text(
            _t("Loading…") if not recs else _t("Nothing logged yet."), opacity=0.7))]
        page.update()

    def clear(_):
        # Undo-able clear: stash the raw file, clear immediately, restore on Undo.
        # This replaces the old confirm-dialog pattern with Material 3's
        # "confirm with undo" — the action happens at once, but the user gets a
        # 5-second window to take it back.
        from ..components.common import undo_snackbar
        stash = ""
        try:
            stash = ctx.activity.path.read_text("utf-8") if ctx.activity.path.exists() else ""
        except OSError:
            pass

        def do():
            ctx.activity.clear()
            ctx.refresh_ui()

        def undo():
            try:
                if stash:
                    ctx.activity.path.write_text(stash, "utf-8")
                    # Reset the chain pointer so new records append correctly.
                    from services.audit_chain import GENESIS
                    ctx.activity._last_hash = GENESIS
                    # Recompute last hash from the restored records.
                    recs = ctx.activity.recent(1)
                    if recs and "hash" in recs[-1]:
                        ctx.activity._last_hash = recs[-1]["hash"]
            except OSError:
                pass
            ctx.refresh_ui()

        do()
        undo_snackbar(page, _t("Cleared the activity log."), undo)

    def verify_integrity(_):
        """check the hash chain and show the result."""
        from services.audit_chain import summary_text, is_log_intact
        results = ctx.activity.verify()
        summary = summary_text(results)
        intact = is_log_intact(results)
        color = ft.Colors.GREEN if intact else ft.Colors.ERROR
        icon = ft.Icons.VERIFIED if intact else ft.Icons.WARNING
        page.show_dialog(ft.AlertDialog(
            scrollable=True,
            title=ft.Text(_t("Activity log integrity")), modal=True,
            content=ft.Container(width=360, content=ft.Column([
                ft.Row([ft.Icon(icon, color=color, size=24), ft.Text(summary, size=14, weight=ft.FontWeight.W_600, color=color)]),
                ft.Text(_t("Each record is chained to the previous one via a SHA-256 hash. "
                           "Editing a single line breaks the chain and is detected here.") if intact else
                       _t("The chain is broken — at least one record was edited, inserted, or deleted "
                          "after it was originally logged."),
                        size=12, opacity=0.7),
            ], tight=True, spacing=8)),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: page.pop_dialog())]))

    def export_log(_):
        """Export the full tamper-evident activity chain as JSON.

        Writes every record (including the prev_hash/hash chain fields) so the
        export can be independently verified later with audit_chain.verify_records.
        Saves to the user's download dir if set, else shows a copyable text dialog.
        """
        import json as _json, time as _time
        from pathlib import Path
        recs = ctx.activity.recent(100000)     # all records
        payload = _json.dumps({
            "exported_at": _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime()),
            "server_count": len({r.get("server", "?") for r in recs}),
            "record_count": len(recs),
            "records": recs,
        }, indent=2, ensure_ascii=False)
        dd = getattr(ctx.store.data, "download_dir", "") or ""
        if dd and Path(dd).exists():
            fn = Path(dd) / f"takvps-activity-{_time.strftime('%Y%m%d-%H%M%S')}.json"
            try:
                fn.write_text(payload, "utf-8")
                toast(page, _t("Exported") + f" {len(recs)} " + _t("records to") + f" {fn}")
                return
            except OSError:
                pass        # fall through to the copyable dialog
        # Fallback: selectable text in a dialog (works everywhere, incl. mobile).
        page.show_dialog(ft.AlertDialog(
            scrollable=True,
            title=ft.Text(_t("Export activity log")), modal=True,
            content=ft.Container(width=380, content=ft.Column([
                ft.Text(_t("Long-press to select and copy. Includes the SHA-256 hash chain for tamper-evidence."),
                        size=12, opacity=0.7),
                ft.TextField(value=payload[:20000], multiline=True, min_lines=8, max_lines=14,
                             read_only=True, text_size=11),
            ], tight=True, spacing=8)),
            actions=[ft.TextButton(_t("Close"), on_click=lambda _: page.pop_dialog())]))

    seg.on_change = draw
    search.on_change = draw
    risk_filter.on_change = draw
    # initial fill without page.update (the page is being built)
    state["f"] = "all"
    state["r"] = "all"
    lst.controls = [ft.Container(padding=24, content=ft.Text(_t("Loading…"), opacity=0.7))]
    page.run_task(_first, draw, ctx, recs)
    return ft.Container(padding=theme.SPACE, expand=True, content=ft.Column([
        ft.Row([ft.Text(_t("Activity"), size=22, weight=ft.FontWeight.W_600, expand=True),
                ft.IconButton(ft.Icons.IOS_SHARE, tooltip=_t("Export log"), width=44, height=44, on_click=export_log),
                ft.IconButton(ft.Icons.VERIFIED, tooltip=_t("Verify integrity"), width=44, height=44, on_click=verify_integrity),
                ft.IconButton(ft.Icons.DELETE_SWEEP, tooltip=_t("Clear log"), width=44, height=44, on_click=clear)], scroll=ft.ScrollMode.AUTO),
        ft.Text(_t("Commands this app ran on your servers (reads are not logged). Stored only on this device."), size=11, opacity=0.6),
        ft.Row([search, risk_filter], spacing=8),
        seg, lst], expand=True, spacing=8))


async def _first(draw, ctx, recs) -> None:
    """load activity records in the background, then draw."""
    # Defer the disk read so the page renders immediately with "Loading…".
    await asyncio.sleep(0.01)
    recs.extend(ctx.activity.recent(300))
    draw()
