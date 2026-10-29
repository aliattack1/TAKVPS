"""Terminal UI: tabs of PTY sessions rendered from the emulator in services/terminal.py.

Input model (first try): a one-line TextField holds an invisible sentinel character. Whatever the
user types is diffed against the sentinel and sent straight to the PTY (so passwords, vim, etc.
work); deleting the sentinel sends Backspace. A toolbar provides Esc/Tab/Ctrl/arrows/symbols.
"""
from __future__ import annotations

import asyncio
from typing import Optional

import flet as ft

from core.errors import TakError
from services.terminal import (BOLD, ITAL, REV, UNDER, Screen, TerminalSession, color_hex, ctrl_char,
                               key_sequence)
from .. import theme
from ..components.common import toast
from ..context import AppContext

BG, FG = "#0b0f14", "#d6dde6"
SENTINEL = "\u200b"
MAX_SCROLLBACK_CONTROLS = 600


def _span(text: str, style: tuple) -> ft.TextSpan:
    fg, bg, fl = style
    if fl & REV:
        fg_c, bg_c = color_hex(bg) or BG, color_hex(fg) or FG
    else:
        fg_c, bg_c = color_hex(fg), color_hex(bg)
    return ft.TextSpan(text, ft.TextStyle(
        color=fg_c, bgcolor=bg_c, weight=ft.FontWeight.W_700 if fl & BOLD else None,
        italic=bool(fl & ITAL),
        decoration=ft.TextDecoration.UNDERLINE if fl & UNDER else None))


class TerminalController:
    def __init__(self, ctx: AppContext) -> None:
        self.ctx, self.page, self.s = ctx, ctx.page, ctx.store.data
        self.sessions: list[TerminalSession] = []
        self.active = 0
        self.view: Optional["TerminalView"] = None
        self.ctrl_armed = False
        self._clip = None

    # ---------------------------------------------------------------- sessions
    @property
    def session(self) -> Optional[TerminalSession]:
        return self.sessions[self.active] if self.sessions else None

    def size(self) -> tuple[int, int]:
        """Estimate cols/rows from the window size (monospace advance ≈ 0.6 × font size)."""
        fs = self.s.terminal_font_size
        wide = (self.page.width or 400) >= theme.PHONE_MAX_WIDTH
        w = (self.page.width or 400) - (96 if wide else 0) - 20
        h = (self.page.height or 700) - (300 if wide else 380)
        return max(20, int(w / (fs * 0.6))), max(8, int(h / (fs * 1.3)))

    def build(self) -> ft.Control:
        self.view = TerminalView(self)
        self.page.run_task(self.ensure_session)
        return self.view.control

    async def ensure_session(self) -> None:
        if not self.sessions and self.ctx.ssh.status.value == "connected":
            await self.new_session()

    async def new_session(self) -> None:
        if self.ctx.ssh.status.value != "connected":
            toast(self.page, "Not connected.", error=True)
            return
        cols, rows = self.size()
        sess = TerminalSession(self.ctx.ssh, self.page.run_task, cols, rows, self._on_update)
        try:
            await sess.start()
        except TakError as e:
            toast(self.page, e.message, error=True)
            return
        except Exception:  # noqa: BLE001
            toast(self.page, "Could not start a shell on the server.", error=True)
            return
        self.sessions.append(sess)
        self.active = len(self.sessions) - 1
        if self.view:
            self.view.attach()
            self.page.update()

    def close_session(self, i: int) -> None:
        self.sessions.pop(i).close()
        self.active = max(0, min(self.active, len(self.sessions) - 1))
        if self.view:
            self.view.attach()
            self.page.update()

    def select(self, i: int) -> None:
        self.active = i
        if self.view:
            self.view.attach()
            self.page.update()

    def _on_update(self, sess: TerminalSession) -> None:
        if self.view and sess is self.session:
            self.view.request_render()

    # ---------------------------------------------------------------- input
    def send(self, data: str) -> None:
        if (s := self.session) and s.alive:
            s.write(data)

    def send_key(self, name: str) -> None:
        s = self.session
        self.send(key_sequence(name, bool(s and s.screen.app_cursor)))

    def send_text(self, text: str) -> None:
        if self.ctrl_armed and len(text) == 1 and (c := ctrl_char(text)):
            text = c
            self.ctrl_armed = False
            if self.view:
                self.view.refresh_ctrl()
        self.send(text)

    def toggle_ctrl(self) -> None:
        self.ctrl_armed = not self.ctrl_armed
        if self.view:
            self.view.refresh_ctrl()
            self.page.update()

    def on_key(self, e) -> None:
        """Hardware-keyboard special keys (desktop / Bluetooth). Printable keys come via the field."""
        names = {"Arrow Up": "up", "Arrow Down": "down", "Arrow Left": "left", "Arrow Right": "right",
                 "Escape": "esc", "Home": "home", "End": "end", "Page Up": "pgup", "Page Down": "pgdn",
                 "Delete": "del"}
        key = getattr(e, "key", "")
        if key in names:
            self.send_key(names[key])
        elif key == "Tab":
            self.send_key("tab")
        elif getattr(e, "ctrl", False) and len(key) == 1 and (c := ctrl_char(key)):
            self.send(c)

    def set_visible(self, visible: bool) -> None:
        self.page.on_keyboard_event = self.on_key if visible else None
        if not visible:
            self.view = None

    def on_resize(self) -> None:
        if not self.sessions:
            return
        cols, rows = self.size()
        for s in self.sessions:
            s.resize(cols, rows)
        if self.view:
            self.view.attach()
            self.page.update()

    # ---------------------------------------------------------------- clipboard
    async def _clipboard(self):
        if self._clip is None:
            self._clip = ft.Clipboard()
            self.page.services.append(self._clip)
            self.page.update()
        return self._clip

    async def copy_output(self) -> None:
        if not self.session:
            return
        try:
            await (await self._clipboard()).set(self.session.screen.text())
            toast(self.page, "Terminal output copied.")
        except Exception:  # noqa: BLE001
            toast(self.page, "Couldn't access the clipboard here.", error=True)

    async def copy_text(self, text: str) -> None:
        try:
            await (await self._clipboard()).set(text)
            toast(self.page, "Copied.")
        except Exception:  # noqa: BLE001
            toast(self.page, "Couldn't access the clipboard here.", error=True)

    def tail(self, lines: int = 60) -> str:
        s = self.session
        return "\n".join(s.screen.text().splitlines()[-lines:]) if s else ""

    def ask_ai_about_output(self) -> None:
        tail = self.tail(60)
        if not tail.strip():
            toast(self.page, "The terminal is empty.")
            return
        self.ctx.open_chat("Explain this terminal output and tell me what to do next:\n\n```\n" + tail + "\n```")

    async def paste(self) -> None:
        try:
            text = await (await self._clipboard()).get()
        except Exception:  # noqa: BLE001
            toast(self.page, "Couldn't read the clipboard here.", error=True)
            return
        if text and (s := self.session):
            text = text.replace("\r\n", "\n").replace("\n", "\r")
            self.send(f"\x1b[200~{text}\x1b[201~" if s.screen.bracketed else text)

    def clear(self) -> None:
        if s := self.session:
            s.screen.scrollback.clear()
            s.screen.scrolled_total = 0
            self.send("\x0c")
            if self.view:
                self.view.attach()
                self.page.update()

    def change_font(self, d: int) -> None:
        self.s.terminal_font_size = max(8, min(22, self.s.terminal_font_size + d))
        self.ctx.store.save()
        self.on_resize()
        if self.view:
            self.view.attach()
            self.page.update()


class TerminalView:
    def __init__(self, ctl: TerminalController) -> None:
        self.ctl, self.page = ctl, ctl.page
        self._pending = False
        self._seen = 0
        self._sigs: list = []
        self._rows: list[ft.Text] = []
        self._scroll_ctrls: list[ft.Control] = []
        self._alt = False

        self.tabs = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=4)
        self.screen_col = ft.Column(spacing=0)
        self.out = ft.ListView(expand=True, spacing=0, auto_scroll=True)
        self.title = ft.Text("", size=11, opacity=0.7, no_wrap=True)
        self.ctrl_btn = ft.TextButton("Ctrl", height=44, on_click=lambda _: ctl.toggle_ctrl())
        self.input = self._make_input()
        self.control = ft.Column([
            ft.Container(self.tabs, padding=ft.Padding.symmetric(horizontal=4)),
            ft.Container(self.out, bgcolor=BG, expand=True, padding=6, border_radius=8),
            self.title, self._keys(), self.input], expand=True, spacing=4)
        self.attach()

    # ---------------------------------------------------------------- build
    def _make_input(self) -> ft.TextField:
        kw = dict(value=SENTINEL, hint_text="Tap to type", dense=True, on_change=self._on_input,
                  on_submit=self._on_submit, border_radius=8)
        try:                                           # not every Flet version has these options
            return ft.TextField(autocorrect=False, enable_suggestions=False, **kw)
        except TypeError:
            return ft.TextField(**kw)

    def _keys(self) -> ft.Control:
        ctl = self.ctl

        def k(label: str, fn) -> ft.Control:
            return ft.TextButton(label, height=44, on_click=lambda _: fn())

        def t(label: str, data: str) -> ft.Control:
            return k(label, lambda: ctl.send(data))

        row1 = [k("Esc", lambda: ctl.send_key("esc")), k("Tab", lambda: ctl.send_key("tab")), self.ctrl_btn,
                k("↑", lambda: ctl.send_key("up")), k("↓", lambda: ctl.send_key("down")),
                k("←", lambda: ctl.send_key("left")), k("→", lambda: ctl.send_key("right")),
                k("Home", lambda: ctl.send_key("home")), k("End", lambda: ctl.send_key("end")),
                k("PgUp", lambda: ctl.send_key("pgup")), k("PgDn", lambda: ctl.send_key("pgdn")),
                t("^C", "\x03"), t("^D", "\x04"), t("^Z", "\x1a")]
        row2 = [t("|", "|"), t("/", "/"), t("~", "~"), t("-", "-"), t("_", "_"), t(".", "."),
                t("\\", "\\"), t("*", "*"), t("&", "&"), t(">", ">"), t("$", "$"),
                ft.IconButton(ft.Icons.CONTENT_PASTE, tooltip="Paste", width=44, height=44,
                              on_click=lambda _: self.page.run_task(ctl.paste)),
                ft.IconButton(ft.Icons.COPY, tooltip="Copy output", width=44, height=44,
                              on_click=lambda _: self.page.run_task(ctl.copy_output)),
                ft.IconButton(ft.Icons.SMART_TOY, tooltip="Ask AI about this output", width=44, height=44,
                              on_click=lambda _: ctl.ask_ai_about_output()),
                ft.IconButton(ft.Icons.CLEAR_ALL, tooltip="Clear", width=44, height=44,
                              on_click=lambda _: ctl.clear()),
                ft.IconButton(ft.Icons.TEXT_DECREASE, tooltip="Smaller", width=44, height=44,
                              on_click=lambda _: ctl.change_font(-1)),
                ft.IconButton(ft.Icons.TEXT_INCREASE, tooltip="Larger", width=44, height=44,
                              on_click=lambda _: ctl.change_font(+1))]
        return ft.Column([ft.Row(row1, scroll=ft.ScrollMode.AUTO, spacing=0),
                          ft.Row(row2, scroll=ft.ScrollMode.AUTO, spacing=0)], spacing=0)

    def refresh_ctrl(self) -> None:
        self.ctrl_btn.content = "Ctrl ●" if self.ctl.ctrl_armed else "Ctrl"

    # ---------------------------------------------------------------- input handling
    def _reset_input(self) -> None:
        self.input.value = SENTINEL

    def _on_input(self, e) -> None:
        v = e.control.value or ""
        if v == SENTINEL:
            return
        if SENTINEL not in v:                          # the sentinel was deleted → Backspace
            self.ctl.send_key("backspace")
        else:
            text = v.replace(SENTINEL, "").replace("\n", "\r")
            if text:
                self.ctl.send_text(text)
        self._reset_input()
        self.page.update()

    def _on_submit(self, e) -> None:
        self.ctl.send_key("enter")
        self._reset_input()
        self.page.update()
        self.page.run_task(self._refocus)

    async def _refocus(self) -> None:
        try:
            await self.input.focus()
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------------------------- rendering
    def attach(self) -> None:
        """(Re)bind to the active session: rebuild tabs, scrollback and screen rows."""
        ctl = self.ctl
        chips = []
        for i, s in enumerate(ctl.sessions):
            sel = i == ctl.active
            chips.append(ft.Container(
                height=40, padding=ft.Padding.only(left=10, right=2), border_radius=theme.RADIUS, ink=True,
                bgcolor=ft.Colors.PRIMARY_CONTAINER if sel else ft.Colors.SURFACE_CONTAINER_HIGH,
                on_click=lambda _, i=i: ctl.select(i),
                content=ft.Row([ft.Text(s.name + ("" if s.alive else " ✕"), size=13, no_wrap=True),
                                ft.IconButton(ft.Icons.CLOSE, icon_size=16, width=36, height=36,
                                              on_click=lambda _, i=i: ctl.close_session(i))], spacing=2)))
        chips.append(ft.IconButton(ft.Icons.ADD, tooltip="New terminal", width=44, height=44,
                                   on_click=lambda _: self.page.run_task(ctl.new_session)))
        self.tabs.controls = chips

        s = ctl.session
        self._sigs, self._scroll_ctrls = [], []
        if s is None:
            msg = ("Not connected. Connect to a server to open a terminal."
                   if ctl.ctx.ssh.status.value != "connected" else "Starting shell…")
            self.out.controls = [ft.Text(msg, color=FG, opacity=0.7)]
            return
        scr = s.screen
        fs = ctl.s.terminal_font_size
        self._rows = [ft.Text(spans=[ft.TextSpan(" ")], size=fs, font_family="monospace", color=FG,
                              no_wrap=True) for _ in range(scr.rows)]
        self._sigs = [None] * scr.rows
        self.screen_col.controls = self._rows
        self._alt = scr.alt_active
        rows = list(scr.scrollback)[-MAX_SCROLLBACK_CONTROLS:]
        self._scroll_ctrls = [self._scroll_text(r) for r in rows]
        self._seen = scr.scrolled_total
        self._layout()
        self.render(update=False)

    def _scroll_text(self, row: list) -> ft.Control:
        return ft.Text(spans=[_span(t, st) for t, st in Screen.spans_of_row(row)],
                       size=self.ctl.s.terminal_font_size, font_family="monospace", color=FG, no_wrap=True)

    def _layout(self) -> None:
        self.out.controls = ([self.screen_col] if self._alt
                             else [*self._scroll_ctrls, self.screen_col])

    def request_render(self) -> None:
        if self._pending:
            return
        self._pending = True
        self.page.run_task(self._render_later)

    async def _render_later(self) -> None:
        await asyncio.sleep(0.06)
        self._pending = False
        if self.ctl.view is self:
            self.render()

    def render(self, update: bool = True) -> None:
        s = self.ctl.session
        if s is None:
            return
        scr = s.screen
        if len(self._rows) != scr.rows:
            self.attach()
            if update:
                self.page.update()
            return
        relayout = scr.alt_active != self._alt
        self._alt = scr.alt_active
        new = scr.scrolled_total - self._seen
        if new > 0:
            rows = list(scr.scrollback)
            fresh = rows[-min(new, len(rows)):]
            self._scroll_ctrls += [self._scroll_text(r) for r in fresh]
            del self._scroll_ctrls[:-MAX_SCROLLBACK_CONTROLS]
            self._seen = scr.scrolled_total
            relayout = True
        if relayout:
            self._layout()
        for y in range(scr.rows):
            cur = scr.cx if (scr.cursor_visible and y == scr.cy and s.alive) else None
            spans = scr.row_spans(y, cur)
            sig = tuple(spans)
            if sig != self._sigs[y]:
                self._sigs[y] = sig
                self._rows[y].spans = [_span(t, st) for t, st in spans]
        self.title.value = (scr.title or "") + ("" if s.alive else "   — session closed, tap + for a new one")
        if update:
            self.page.update()
