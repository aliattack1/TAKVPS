"""Command palette: search pages, servers, snippets, recent commands + names
seen this session.

The palette is the app's hub — opened from the topbar search button on every
page. It aggregates every navigable surface into one fuzzy-searchable list and
dispatches the chosen entry via the app context (pages navigate, servers
connect, snippets/recent commands run through the existing risk-gated runner).

UX layer on top of the pure ``services.palette`` ranker:
  * Risk badges — snippet + recent items carry a ``risk_level`` and render the
    same ``risk_badge`` as the confirmation dialog, so the danger is visible
    BEFORE you run anything (the unified risk language now reaches the hub).
  * Section grouping — results are grouped under translated headers (Pages /
    Servers / Commands / Recent / …) instead of a flat list.
  * Keyboard nav — ↑/↓ move the selection, Enter activates, Esc closes. The
    previous ``page.on_keyboard_event`` (e.g. the terminal's) is saved and
    restored on close so this never collides with page-specific key handling.
  * Risk legend — a "Risk tiers help" entry opens a dialog teaching the color
    language, completing the risk spine's learnability.
"""
from __future__ import annotations

import posixpath
from typing import Optional

import flet as ft

from services.i18n import translate
from services.palette import Item, group_by, search
from .. import theme
from .common import risk_badge, risk_title

_ICON = {"page": ft.Icons.ARROW_FORWARD, "server": ft.Icons.DNS, "snippet": ft.Icons.BOLT,
         "recent": ft.Icons.HISTORY, "service": ft.Icons.SETTINGS_SUGGEST,
         "container": ft.Icons.VIEW_IN_AR, "site": ft.Icons.LANGUAGE,
         "file": ft.Icons.INSERT_DRIVE_FILE, "folder": ft.Icons.FOLDER, "help": ft.Icons.HELP_OUTLINE}
_PAGE_OF = {"service": "services", "container": "docker", "site": "nginx"}

# Kind → translated label key for the subtitle (so "snippet" reads as
# "Command" / «فرمان» not the raw english kind).
_KIND_LABEL = {"page": "Page", "server": "Server", "snippet": "Command", "recent": "Recent",
               "service": "Service", "container": "Container", "site": "Site",
               "file": "File", "folder": "Folder", "help": "Help"}

# The four risk tiers for the legend dialog — (level, description-key, example).
# The label on each badge comes from risk_tier_style (already translated); the
# description + example here give the user a concrete mental model per tier.
_RISK_TIERS = [
    ("safe", "Read-only — lists, shows, inspects. Cannot change the server.",
     "ls -la  ·  df -h  ·  ps aux"),
    ("writes", "Changes state — installs packages, starts/stops services, edits config.",
     "apt install nginx  ·  systemctl restart ssh"),
    ("destructive", "Deletes data — removes files or drops tables. Reversible only from backups.",
     "rm -rf /var/log  ·  dropdb app"),
    ("dangerous", "Dangerous — can take the server offline or lock you out.",
     "reboot  ·  iptables -F  ·  passwd"),
]


def _attr(obj, name):
    """Read ``name`` from a dict OR an object — recent-command records are
    dicts (from ActivityLog) while everything else is a dataclass."""
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def _classify(cmd: str) -> Optional[str]:
    """Risk level for a command, or None if the classifier isn't importable.
    Lazy import keeps this module importable in contexts without the full
    service stack (e.g. the test suite)."""
    try:
        from services.risk import classify
        return classify(cmd or "").level
    except Exception:  # noqa: BLE001
        return None


def build_items(ctx, lang: str = "en") -> list[Item]:
    """Aggregate the app's navigable surfaces into one flat action list.

    Order is intentional (pages → servers → commands → recent → server
    inventory → files → help) and preserved within each section by
    :func:`search`. Snippet + recent items carry a ``risk_level`` so the UI can
    show a risk badge. Pure data — no Flet controls — so it's testable with a
    fake context.
    """
    _t = lambda s: translate(s, lang)  # noqa: E731
    items = [Item("page", label, _t("Go to page"), key) for key, label in ctx.palette_pages()]
    items += [Item("server", p.name, getattr(p, "target", "") or "", p.id) for p in ctx.conns.list()]
    cid = ctx.active.id if ctx.active else ""
    for s in ctx.snippets.list_snippets(cid):
        first = s.command.strip().splitlines()[0][:60] if s.command.strip() else ""
        items.append(Item("snippet", s.name, first, s.id, risk_level=_classify(s.command)))
    # Recent commands — the "repeat last" power-user flow. risk_level is carried
    # from the activity log so the palette shows the same danger cue as the
    # confirm dialog before the user re-runs anything.
    recent = getattr(getattr(ctx, "activity", None), "recent", None)
    if callable(recent):
        for r in recent(12):
            cmd = (_attr(r, "cmd") or "")
            if not cmd.strip():
                continue
            items.append(Item("recent", cmd.strip().splitlines()[0][:50] or "…",
                              _attr(r, "name") or "", cmd,
                              risk_level=(_attr(r, "risk") or _classify(cmd))))
    for kind in ("service", "container", "site"):
        items += [Item(kind, n, kind, n) for n in ctx.index.get(kind, [])]
    for entries in list(ctx.files_state.cache.values()):
        for e in entries[:300]:
            items.append(Item("folder" if e.is_dir else "file", e.name, e.path, e.path))
    # Risk-tier legend — the palette is also the entry point to "what do the
    # colors mean?", completing the risk visual language's learnability.
    items.append(Item("help", _t("Risk tiers help"), _t("What the colors mean"), "risk"))
    return items


async def _go(ctx, it: Item) -> None:
    if it.kind == "page":
        ctx.navigate(it.key)
    elif it.kind == "server":
        p = ctx.conns.get(it.key)
        if p and await ctx.connect(p):
            ctx.navigate("overview")
    elif it.kind == "snippet":
        from ..pages.snippets import run_snippet
        sn = ctx.snippets.snippets.get(it.key)
        if sn:
            await run_snippet(ctx, sn)
    elif it.kind == "recent":
        # Repeat a recent command — reuse run_snippet with a throwaway snippet
        # so the existing risk-gate + execution + activity-logging all apply.
        # The throwaway name is the command's first line so the gate prompt
        # reads naturally ("Run "systemctl restart nginx"?").
        from ..pages.snippets import run_snippet
        from services.snippets import Snippet
        name = (it.key.strip().splitlines()[0][:40] or "Repeat")
        await run_snippet(ctx, Snippet(name=name, command=it.key))
    elif it.kind == "help" and it.key == "risk":
        open_risk_legend(ctx)
    elif it.kind in _PAGE_OF:
        ctx.navigate(_PAGE_OF[it.kind])
    elif it.kind in ("file", "folder"):
        ctx.files_state.path = it.key if it.kind == "folder" else posixpath.dirname(it.key) or "/"
        ctx.navigate("files")


def open_risk_legend(ctx) -> None:
    """A dialog teaching the four risk tiers — each with its badge, a one-line
    description, and an example command. The palette's "Risk tiers help" entry
    opens this; it's the learnability capstone for the unified risk language."""
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    rows: list[ft.Control] = []
    for level, desc, example in _RISK_TIERS:
        rows.append(ft.Row([risk_badge(level, lang),
                            ft.Text(_t(desc), size=12, expand=True, selectable=True)], spacing=8))
        rows.append(ft.Text(example, size=11, font_family="monospace", opacity=0.6, selectable=True))
        rows.append(ft.Divider(height=1, opacity=0.2))
    page.show_dialog(ft.AlertDialog(
        modal=True, scrollable=True,
        title=risk_title(_t("Risk tiers"), None),   # plain weighted title — the dialog shows ALL tiers
        content=ft.Container(
            width=min(420, (page.width or 400) - 32),
            content=ft.Column([
                ft.Text(_t("Every command you run is graded into one of four risk tiers. "
                           "The same color appears on the command, in the confirmation dialog, "
                           "and here — so you always know how careful to be."),
                        size=12, opacity=0.8, selectable=True),
                ft.Divider(height=1, opacity=0.2),
                *rows,
            ], tight=True, spacing=8, scroll=ft.ScrollMode.AUTO)),
        actions=[ft.TextButton(_t("Close"), on_click=lambda _: page.pop_dialog())]))


# Keyboard shortcuts reference — keys are language-neutral (Ctrl+K, F1, arrows);
# only the descriptions are translated. Kept here because the palette is the
# shortcuts hub: Ctrl+K opens it, F1 opens this reference, and the page-help
# dialog links here too.
_SHORTCUTS = [
    ("Ctrl + K", "Open the command palette — search pages, servers, commands, recent runs."),
    ("↑   ↓", "Move the selection within the palette."),
    ("Enter", "Activate the selected entry (or run the top match)."),
    ("Esc", "Close the palette or any dialog."),
    ("Ctrl + ↑   Ctrl + ↓", "Scroll the terminal scrollback (Terminal page only)."),
    ("F1", "Show this keyboard shortcuts reference."),
]


def open_shortcuts_help(ctx) -> None:
    """The keyboard-shortcuts reference dialog. Opened by F1 (globally, on
    non-terminal pages) + by a button in the page-help dialog. Lists every
    shortcut the app exposes so users can discover Ctrl+K etc. without guessing."""
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    rows: list[ft.Control] = []
    for keys, desc in _SHORTCUTS:
        rows.append(ft.Row([
            ft.Container(width=140, content=ft.Text(keys, size=12, weight=ft.FontWeight.W_600,
                                                     font_family="monospace")),
            ft.Text(_t(desc), size=12, expand=True, selectable=True),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START))
    page.show_dialog(ft.AlertDialog(
        modal=True, scrollable=True,
        title=ft.Text(_t("Keyboard shortcuts"), weight=ft.FontWeight.W_600),
        content=ft.Container(width=min(440, (page.width or 400) - 32),
            content=ft.Column(rows, tight=True, spacing=10)),
        actions=[ft.TextButton(_t("Close"), on_click=lambda _: page.pop_dialog())]))


def open_palette(ctx) -> None:
    page = ctx.page
    lang = ctx.store.data.language
    _t = lambda s: translate(s, lang)  # noqa: E731
    items = build_items(ctx, lang)
    # use expand=True instead of a fixed height so the list shrinks when the
    # keyboard opens on Android (the dialog's height is constrained by the viewport).
    results = ft.ListView(spacing=0, expand=True)
    field = ft.TextField(hint_text=_t("Search pages, servers, commands, services, files…"), autofocus=True,
                         prefix_icon=ft.Icons.SEARCH, dense=True)
    # Mutable UI state held in a closure: the flat (header-stripped) list of
    # currently-shown items + the selected index for keyboard navigation, plus
    # a one-shot guard so Enter + on_submit can't double-fire the same pick.
    state: dict = {"flat": [], "sel": 0}
    done = [False]
    # Save the page's existing key handler (e.g. the terminal's on_key) and
    # restore it on close — the palette never permanently clobbers page key handling.
    prev_handler = [page.on_keyboard_event]

    def pick(it: Item) -> None:
        if done[0] or it is None:
            return
        done[0] = True
        page.on_keyboard_event = prev_handler[0]
        page.pop_dialog()
        page.run_task(_go, ctx, it)

    def close() -> None:
        page.on_keyboard_event = prev_handler[0]
        page.pop_dialog()

    def _section_header(label: str) -> ft.Control:
        return ft.Container(padding=ft.Padding.only(left=12, top=8, bottom=2),
                            content=ft.Text(label, size=11, weight=ft.FontWeight.W_600, opacity=0.6))

    def _row(it: Item, idx: int) -> ft.Control:
        sel = idx == state["sel"]
        badge = risk_badge(it.risk_level, lang) if it.risk_level else ft.Container(width=0)
        sub_text = it.subtitle or ""
        sub = ft.Text(_t(_KIND_LABEL.get(it.kind, it.kind))
                      + (f" · {sub_text}" if sub_text else ""),
                      size=11, no_wrap=True, opacity=0.7)
        return ft.Container(
            ink=True,
            on_click=lambda _, i=idx: (state.__setitem__("sel", i), pick(state["flat"][i])),
            bgcolor=ft.Colors.SECONDARY_CONTAINER if sel else None,
            border_radius=theme.RADIUS_SM, padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            content=ft.Row([
                ft.Icon(_ICON.get(it.kind, ft.Icons.CIRCLE), size=20,
                        color=ft.Colors.PRIMARY if sel else ft.Colors.ON_SURFACE_VARIANT),
                ft.Column([
                    ft.Row([ft.Text(it.title, no_wrap=True, expand=True,
                                    weight=ft.FontWeight.W_600 if sel else ft.FontWeight.NORMAL),
                            badge], spacing=6),
                    sub,
                ], spacing=1, expand=True),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER))

    def draw(_=None) -> None:
        found = search(items, field.value or "", 40)
        grouped = group_by(found)
        flat = [it for _g, group in grouped for it in group]
        state["flat"] = flat
        state["sel"] = min(state["sel"], len(flat) - 1) if flat else 0
        controls: list[ft.Control] = []
        idx = 0
        for g, group in grouped:
            controls.append(_section_header(_t(g)))
            for it in group:
                controls.append(_row(it, idx))
                idx += 1
        if not flat:
            controls = [ft.Container(padding=20, content=ft.Text(_t("No matches."), opacity=0.7))]
        results.controls = controls
        page.update()

    def on_key(e) -> None:
        flat = state["flat"]
        if e.key == "Escape":
            close()
            return
        if not flat:
            return
        if e.key == "ArrowDown":
            state["sel"] = (state["sel"] + 1) % len(flat)
            draw()
        elif e.key == "ArrowUp":
            state["sel"] = (state["sel"] - 1) % len(flat)
            draw()
        elif e.key == "Enter":
            pick(flat[state["sel"]])

    field.on_change = draw
    # Soft-keyboard Enter (mobile, no physical keyboard) — picks the top match.
    # `done` guards against a double-pick if the desktop key handler also fires.
    field.on_submit = lambda _: (pick(search(items, field.value or "", 1)[0])
                                 if search(items, field.value or "", 1) else None)
    page.on_keyboard_event = on_key
    page.show_dialog(ft.AlertDialog(
        scrollable=True,
        title=ft.Text(_t("Search everything"), weight=ft.FontWeight.W_600),
        content=ft.Container(
            width=360,
            height=min(400, (page.height or 600) - 250),   # leave room for chrome + keyboard
            content=ft.Column([field, results], tight=True, expand=True)),
        actions=[ft.TextButton(_t("Close"), on_click=lambda _: close())]))
    page.run_task(_first_draw, draw)


async def _first_draw(draw) -> None:
    draw()
