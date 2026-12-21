"""AppContext: wires storage, SSH and dialogs together for the UI."""
from __future__ import annotations

import asyncio
import shlex
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import flet as ft

from core.errors import SftpError, TakError
from core.events import CONNECTION_STATUS, EventBus
from core.models import Credentials
from core.ssh_client import SSHClient, Status
from services import sysinfo as sysinfo_svc
from services.alerts import Alert, AlertRunner
from services.monitor import MonitorPoller, MonitorState, Thresholds
from services.transfers import TransferQueue
from services.transfer_history import (TransferHistory, history_path, load as load_history,
                                       save as save_history, record_finished, dedupe_against_queue)
from storage.activity import ActivityLog
from storage.applock import AppLockStore
from storage.ai_profiles import AIProfileStore
from storage.ai_prompts import PromptStore
from storage.chats import ChatStore
from storage.dbprofiles import DbProfileStore
from storage.snippets import RunHistory, SnippetStore
from services.redact import redact
from services.risk import LEVELS, classify
from services.runner import WRONG_SUDO
from services.i18n import translate
from core.tunnels import TunnelManager
from services.snippets import new_id
from services.tunnels import FavoritesStore
from storage.connections import ConnectionConfigError, ConnectionProfile, ConnectionStore
from storage.settings import SettingsStore, data_dir
from storage.vault import Vault, VaultError
from .components.common import risk_badge, risk_title, toast

# Single source of truth for the user-facing app version. Bump this here
# (and in pyproject.toml's `version`) when cutting a release — the Settings →
# About row and any future version displays read from this constant.
APP_VERSION = "1.7.0"

SYSINFO_EVENT = "sysinfo"


@dataclass
class FilesState:
    """File-manager state shared by the tab, the side panel and the phone dialog."""
    path: str = ""
    cache: dict = field(default_factory=dict)       # path -> list[RemoteEntry]
    clip: list = field(default_factory=list)         # paths copied/cut
    clip_mode: str = "copy"                          # "copy" | "move"


class AppContext:
    def __init__(self, page: ft.Page, store: SettingsStore) -> None:
        self.page = page
        self.store = store
        # Apply the saved terminal color theme early so the first terminal
        # render uses the right 16-color palette + background.
        from services.terminal import set_theme
        try:
            set_theme(getattr(store.data, "terminal_theme", "default"))
        except Exception:  # noqa: BLE001
            pass
        self.vault = Vault(data_dir())
        self.conns = ConnectionStore(data_dir() / "connections.json")
        self.bus = EventBus()
        self.ssh = SSHClient(self.bus, store.data.known_hosts, self.trust, self._persist_hosts)
        self.active: Optional[ConnectionProfile] = None
        self.sysinfo: Optional[sysinfo_svc.SysInfo] = None
        # monitoring: state/history live here so they survive page rebuilds
        self.monitor = MonitorState()
        self.monitor_view = None
        self.poller = MonitorPoller(
            self.ssh, self.monitor, lambda: self.store.data.monitor_interval,
            self._monitor_update, self._monitor_error, page.run_task,
            custom_metrics=lambda: getattr(self.store.data, "custom_metrics", []))
        self.bus.subscribe(CONNECTION_STATUS, self._on_status)
        self.applock = AppLockStore(data_dir() / "applock.json")
        self.alert_history: list[Alert] = []
        self.env_path = ""                                      # set by the Files page to open the .env editor
        self.tunnels = TunnelManager(self.ssh)
        self.db_profiles = DbProfileStore(data_dir() / "db_profiles.json")
        self.tunnel_favs = FavoritesStore(data_dir() / "tunnels.json")
        self.index: dict[str, list] = {}                       # names seen this session, for the command palette
        self.fleet: dict = {}                                  # last multi-server results
        self.palette_pages: Callable[[], list[tuple[str, str]]] = lambda: []
        self.system_notify: Callable[[str, str], bool] = lambda title, body: False   # hook: OS notifications
        # badge counts for nav icons.
        self._alert_count: int = 0
        self._activity_count: int = 0
        self.alerts = AlertRunner(self.ssh, lambda: float(store.data.alert_interval), self._thresholds,
                                  lambda: list(store.data.alert_services), self._on_alert, page.run_task)
        self.ai_profiles = AIProfileStore(data_dir() / "ai_profiles.json")
        self.ai_prompts = PromptStore(data_dir() / "ai_prompts.json")
        self.chats = ChatStore(data_dir() / "chats")
        self.activity = ActivityLog(data_dir() / "activity.jsonl")
        self.snippets = SnippetStore(data_dir() / "snippets.json")
        self.snippet_runs = RunHistory(data_dir() / "snippet_runs.jsonl")
        # Home-screen widgets (native Android) read widget_export.json from
        # the data dir; keep it fresh at boot. Save paths below re-export.
        self._export_for_widgets()
        self._sudo_pw: Optional[str] = None                # memory only, cleared on (dis)connect
        self.page_hooks: dict[str, Callable[[str], None]] = {}   # called with the visible page key
        self.chat = None                                   # set by the shell
        self.open_chat: Callable[..., None] = lambda prefill=None: None
        self.save_snippet: Callable[[str], None] = lambda cmd: None  # set by the shell
        # traffic budgets (#8): per-connection (ts, cumulative rx bytes) samples
        # and threshold crossings already alerted this session.
        self._traffic_samples: dict[str, list[tuple[float, int]]] = {}
        self._traffic_alerted: set[str] = set()
        self.files_state = FilesState()
        self.transfers = TransferQueue(self.ssh, page.run_task, self._transfers_changed)
        self.transfers_view = None
        # persistent transfer history — survives app restarts.
        self.transfer_history: TransferHistory = load_history(history_path(data_dir()))
        self.open_editor: Callable[[str], None] = lambda path: toast(
            self.page, translate("The code editor is loading.", self.store.data.language))
        # set by the shell
        self.navigate: Callable[[str], None] = lambda key: None
        self.refresh_ui: Callable[[], None] = lambda: None

    def _transfers_changed(self) -> None:
        # persist any newly-finished transfers to the history file.
        try:
            new_done = [t for t in self.transfers.items
                        if t.status in ("done", "failed", "cancelled")
                        and not getattr(t, "_hist_recorded", False)]
            for t in new_done:
                record_finished(t, self.transfer_history)
                t._hist_recorded = True     # type: ignore[attr-defined]
            if new_done:
                save_history(history_path(data_dir()), self.transfer_history)
        except Exception:  # noqa: BLE001
            # History is best-effort; never break the UI over a failed write.
            pass
        if self.transfers_view:
            self.transfers_view.refresh()
        # tick the file manager's transfer status bar.
        # The file manager lives in the FilesState; we find it via page_hooks
        # or just call a ctx-stored callback.
        cb = getattr(self, "_files_transfer_tick", None)
        if cb:
            try:
                cb()
            except Exception:  # noqa: BLE001
                pass

    def _export_for_widgets(self) -> None:
        """Refresh widget_export.json for the native home-screen widgets.
        Called at boot and after every connection/snippet save — never
        raises (a stale export never blocks the app)."""
        try:
            from services import widget_bridge
            widget_bridge.write_export(self.conns, self.vault, self.snippets)
        except Exception:  # noqa: BLE001
            pass

    def _monitor_update(self, m) -> None:
        if self.monitor_view:
            self.monitor_view.apply(m)
        # v5 (#8): feed the traffic-budget integrator on every successful poll.
        self.note_traffic_sample()

    def _monitor_error(self, msg: str) -> None:
        if self.monitor_view:
            self.monitor_view.set_status(f"Paused: {msg}")

    def _thresholds(self) -> Thresholds:
        s = self.store.data
        return Thresholds(tuple(s.thr_cpu), tuple(s.thr_ram), tuple(s.thr_disk))

    def _on_alert(self, a: Alert) -> None:
        self.alert_history.insert(0, a)
        del self.alert_history[50:]
        self._alert_count += 1     # increment badge
        self.notify(a.title, a.detail)
        # v1.7: deliver to outbound channels (Telegram/Discord/ntfy/...).
        # Fire-and-forget so a slow webhook never blocks the alert loop.
        if getattr(self.store.data, "alert_channels", None):
            self.page.run_task(self._dispatch_alerts, a)

    async def _dispatch_alerts(self, a: Alert) -> None:
        try:
            from services import notifiers
            chans = [notifiers.decrypt_config(c, self.vault)
                     for c in self.store.data.alert_channels]
            await notifiers.dispatch(a, chans)
        except Exception:  # noqa: BLE001
            pass

    def notify(self, title: str, body: str) -> None:
        """In-app notification (always). OS-level notifications need a plugin Flet doesn't ship by default;
        `system_notify` is the hook for it."""
        toast(self.page, f"⚠ {title}: {body}", error=True)
        try:
            self.system_notify(title, body)
        except Exception:  # noqa: BLE001
            pass

    def sync_alerts(self) -> None:
        self.alerts.set_active(bool(self.store.data.alerts_enabled))

    # ---------- v5 (#7): scheduled digests ----------

    async def collect_digest_servers(self) -> list:
        """Build the per-server digest inputs. Uses the ACTIVE connection's
        live metrics when connected; falls back to the fleet cache (last
        multi-server probe) so a digest can still go out about the fleet."""
        from services.digests import ServerDigest
        out: list[ServerDigest] = []
        s = self.store.data
        try:
            if self.active is not None and self.monitor.last is not None:
                m = self.monitor.last
                out.append(ServerDigest(
                    name=self.active.name or self.active.host,
                    load=f"{m.load:.2f}" if m.load is not None else None,
                    disk_pct=max((d.pct for d in m.mounts), default=None),
                    failed_units=0,
                    certs_min_days=None,
                ))
            for pid, fs in (self.fleet or {}).items():
                # fleet cache: FleetStatus keyed by profile id — map back to a name
                prof = self.conns.get(pid)
                out.append(ServerDigest(
                    name=(prof.name or prof.host) if prof else pid,
                    load=f"{fs.load1:.2f}" if getattr(fs, "load1", None) else None,
                    disk_pct=getattr(fs, "disk_pct", None),
                    failed_units=int(getattr(fs, "failed", 0) or 0),
                    reboot_needed=bool(getattr(fs, "reboot", False)),
                ))
        except Exception:  # noqa: BLE001
            pass
        # traffic budgets (#8) for every configured quota
        try:
            seen: set[str] = set()
            for d in out:
                seen.add(d.name)
            for cid, quota_gb in (s.traffic_budgets or {}).items():
                if not quota_gb or quota_gb <= 0:
                    continue
                st = self.traffic_budget_state(cid, quota_gb)
                if st is None:
                    continue
                prof = self.conns.get(cid)
                name = (prof.name or prof.host) if prof else cid
                if name in seen:
                    for d in out:
                        if d.name == name:
                            d.traffic_used_gb = st.used_gb
                            d.traffic_quota_gb = st.quota_gb
                            break
                else:
                    out.append(ServerDigest(
                        name=name,
                        traffic_used_gb=st.used_gb, traffic_quota_gb=st.quota_gb))
        except Exception:  # noqa: BLE001
            pass
        return out

    def traffic_budget_state(self, conn_id: str, quota_gb: float):
        """Evaluate one connection's traffic budget from its sample history."""
        from services import traffic_budgets as tb
        samples = self._traffic_samples.get(conn_id, [])
        if len(samples) < 2:
            return None
        used = tb.month_usage(samples)
        rate = tb.daily_rate(samples)
        return tb.evaluate(used, quota_gb, daily_rate_gb=rate)

    def note_traffic_sample(self) -> None:
        """Called from the monitor update path: append (ts, cumulative rx)
        for the active connection. Kept in-memory, capped at 2000 samples."""
        try:
            if self.active is None:
                return
            snap = self.monitor.prev  # Snapshot: .net = iface -> (rx, tx) bytes
            if snap is None:
                return
            total_rx = sum(v[0] for v in snap.net.values())
            cid = self.active.id
            lst = self._traffic_samples.setdefault(cid, [])
            if lst and lst[-1][1] == total_rx:
                return                      # unchanged counter, skip
            lst.append((time.time(), total_rx))
            del lst[:-2000]
            # fire a toast + channel alert when crossing warn/crit thresholds
            quota = (self.store.data.traffic_budgets or {}).get(cid)
            if quota and quota > 0:
                st = self.traffic_budget_state(cid, quota)
                if st is not None and st.level in ("warn", "crit", "over"):
                    key = f"traffic:{cid}:{st.level}"
                    if key not in self._traffic_alerted:
                        self._traffic_alerted.add(key)
                        from services.i18n import translate
                        lang = self.store.data.language
                        from services import traffic_budgets as tb
                        msg = tb.warning_text(st, self.active.name or cid, lang)
                        self.notify(translate("Traffic budget", lang), msg)
        except Exception:  # noqa: BLE001
            pass

    async def maybe_send_due_digest(self) -> None:
        """Boot-time hook: if the configured digest is due (phone slept through
        the hour), build + send it now."""
        try:
            s = self.store.data
            if s.digest_period not in ("daily", "weekly"):
                return
            if not s.alert_channels:
                return
            from services.digests import DigestScheduler
            sched = DigestScheduler(s.digest_period, s.digest_last_sent or 0.0)
            if not sched.maybe_due():
                return
            servers = await self.collect_digest_servers()
            from services.digests import build_digest
            d = build_digest(s.digest_period, servers)
            from services import notifiers
            chans = [notifiers.decrypt_config(c, self.vault) for c in s.alert_channels]
            await notifiers.dispatch(d, chans)
            s.digest_last_sent = time.time()
            self.store.save()
        except Exception:  # noqa: BLE001
            pass

    async def safe_confirm(self, title: str, detail: str = "") -> bool:
        """Safe mode: ask before every write. Without Safe mode this is a no-op that returns True."""
        if not self.store.data.safe_mode:
            return True
        return await self.ask_yes_no(f"Safe mode: {title}", detail or "Safe mode asks before every change.", "Continue")

    def _on_status(self, st) -> None:
        if st is Status.CONNECTED:
            self.monitor.reset()          # new session: counters/history restart
        else:
            self.tunnels.stop_all()       # forwards belong to the old connection

    def _persist_hosts(self, known: dict) -> None:
        self.store.data.known_hosts = known
        self.store.save()

    # ---------- dialogs ----------
    async def trust(self, host: str, fingerprint: str, changed_from: Optional[str]) -> bool:
        """Host-key prompt. A changed key gets a loud, red warning."""
        from services.i18n import translate
        lang = self.store.data.language
        _t = lambda s: translate(s, lang)  # noqa: E731
        from .theme import SPACE_SM, SPACE_XL, RADIUS_MD
        fut: asyncio.Future = asyncio.get_running_loop().create_future()

        def done(v: bool) -> None:
            self.page.pop_dialog()
            if not fut.done():
                fut.set_result(v)

        changed = changed_from is not None
        mono = "monospace"
        body: list[ft.Control] = [
            ft.Text(host, weight=ft.FontWeight.W_600),
            ft.Text(_t("SHA256 fingerprint"), size=12, opacity=0.7),
            # Fingerprint in a soft surface container so it reads as code/monospace.
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=SPACE_SM, vertical=SPACE_SM),
                border_radius=RADIUS_MD, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                content=ft.Text(fingerprint, selectable=True, font_family=mono, size=12),
            ),
        ]
        if changed:
            body = [ft.Text(_t("The key for this server is DIFFERENT from the one you trusted. "
                            "This could mean the server was reinstalled — or that someone is "
                            "intercepting your connection. Do not continue unless you expect this."),
                            color=ft.Colors.ERROR, weight=ft.FontWeight.W_600),
                    ft.Text(_t("Previously trusted"), size=12, opacity=0.7),
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=SPACE_SM, vertical=SPACE_SM),
                        border_radius=RADIUS_MD, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                        content=ft.Text(changed_from, selectable=True, font_family=mono, size=12),
                    )] + body
        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text(_t("⚠ HOST KEY CHANGED") if changed else _t("Trust this server?"),
                          weight=ft.FontWeight.W_600),
            content=ft.Column(body, tight=True, spacing=SPACE_SM, scroll=ft.ScrollMode.AUTO),
            actions=[
                # Modern dialog action order: Cancel (leading) → Trust (trailing).
                ft.TextButton(_t("Reject"), on_click=lambda _: done(False)),
                ft.FilledButton(_t("Trust anyway") if changed else _t("Trust"),
                               bgcolor=ft.Colors.ERROR if changed else None,
                               on_click=lambda _: done(True)),
            ]))
        return await fut

    async def ask_text(self, title: str, label: str, password: bool = False,
                       ok: str = "OK", value: str = "") -> Optional[str]:
        from services.i18n import translate
        lang = self.store.data.language
        _t = lambda s: translate(s, lang)  # noqa: E731
        from .theme import RADIUS_MD, SPACE_SM
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        field = ft.TextField(label=label, password=password, can_reveal_password=password,
                             autofocus=True, value=value, border_radius=RADIUS_MD)

        def done(v: Optional[str]) -> None:
            self.page.pop_dialog()
            if not fut.done():
                fut.set_result(v)

        field.on_submit = lambda _: done(field.value)
        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text(title, weight=ft.FontWeight.W_600),
            content=field,
            actions=[
                ft.TextButton(_t("Cancel"), on_click=lambda _: done(None)),
                ft.FilledButton(ok, on_click=lambda _: done(field.value)),
            ]))
        return await fut

    async def ask_yes_no(self, title: str, body: str, yes: str = "Yes",
                         risk_level: str | None = None) -> bool:
        from services.i18n import translate
        lang = self.store.data.language
        _t = lambda s: translate(s, lang)  # noqa: E731
        from .theme import SPACE_SM
        fut: asyncio.Future = asyncio.get_running_loop().create_future()

        def done(v: bool) -> None:
            self.page.pop_dialog()
            if not fut.done():
                fut.set_result(v)
        # When a risk tier is supplied (gate_risk passes the worst command's
        # level), show its colored badge above the body so the user sees the
        # risk at a glance — the same green/amber/red/deep-red language every
        # risk-gated confirmation uses, instead of a plain un-colored prompt.
        if risk_level:
            content = ft.Column([risk_badge(risk_level, lang),
                                 ft.Text(body, color=ft.Colors.ON_SURFACE_VARIANT)],
                                tight=True, spacing=SPACE_SM)
        else:
            content = ft.Text(body, color=ft.Colors.ON_SURFACE_VARIANT)
        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            # The title adopts the tier's color + icon (green/amber/red/deep-red)
            # so the whole dialog header reads as the risk level at a glance —
            # not just the body badge. Non-risk prompts get a plain weighted title.
            title=risk_title(title, risk_level),
            # Modern dialog body: muted body text (so it doesn't compete with the title).
            content=content,
            actions=[
                ft.TextButton(_t("Cancel"), on_click=lambda _: done(False)),
                ft.FilledButton(yes, on_click=lambda _: done(True)),
            ]))
        return await fut

    async def ask_typed(self, title: str, body: str, word: str,
                        risk_level: str | None = None) -> bool:
        """Typed confirmation: the user must type `word` to proceed.

        Modern UX: the title is red (destructive), the body uses the
        secondary text color, the input has a soft surface container
        background, and the Confirm button is disabled (greyed) until the
        user types the exact word. The "Type X to continue" hint text
        uses guillemets «…» so it reads naturally in both English and Persian.
        When `risk_level` is supplied (gate_risk passes "dangerous"), a
        deep-red risk badge is shown above the body so the tier is visible,
        not just implied by the red title.
        """
        from services.i18n import translate
        lang = self.store.data.language
        _t = lambda s: translate(s, lang)  # noqa: E731
        from .theme import RADIUS_MD, SPACE_SM
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        field = ft.TextField(
            hint_text=_t('Type "{word}" to continue').format(word=word),
            autofocus=True, border_radius=RADIUS_MD)
        ok = ft.FilledButton(_t("Confirm"), bgcolor=ft.Colors.ERROR, disabled=True)

        def done(v: bool) -> None:
            self.page.pop_dialog()
            if not fut.done():
                fut.set_result(v)

        def changed(_):
            ok.disabled = (field.value or "").strip() != word
            self.page.update()

        field.on_change = changed
        ok.on_click = lambda _: done(True)
        content_controls: list[ft.Control] = []
        if risk_level:
            content_controls.append(risk_badge(risk_level, lang))
        content_controls.append(ft.Text(body, selectable=True, color=ft.Colors.ON_SURFACE_VARIANT))
        content_controls.append(field)
        self.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=(risk_title(title, risk_level) if risk_level
                   else ft.Text(title, color=ft.Colors.ERROR, weight=ft.FontWeight.W_600)),
            content=ft.Column(
                content_controls,
                tight=True, spacing=SPACE_SM, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton(_t("Cancel"), on_click=lambda _: done(False)),
                ok,
            ]))
        return await fut

    # ---------- sudo / risk helpers ----------
    async def get_sudo(self) -> tuple[bool, Optional[str]]:
        """(ok, password). No password needed for root/passwordless sudo. Asked once per connection and
        kept in memory only; reusing the saved connection password is the user's explicit choice."""
        info = self.sysinfo
        if info and info.sudo in ("root", "passwordless"):
            return True, None
        if self._sudo_pw:
            return True, self._sudo_pw
        if info and info.sudo == "none":
            toast(self.page, translate("This user has no sudo access on the server.", self.store.data.language), error=True)
            return False, None
        a = self.active
        if a and a.auth == "password" and a.password_enc and await self.ensure_unlocked():
            if await self.ask_yes_no("Sudo password", "Use this server's saved connection password for sudo "
                                     "(kept in memory for this session only)?", "Use it"):
                try:
                    self._sudo_pw = self.vault.decrypt(a.password_enc)
                    return True, self._sudo_pw
                except VaultError:
                    pass
        pw = await self.ask_text("Sudo password", f"Password for {a.username if a else 'sudo'}",
                                 password=True, ok="Continue")
        if pw is None:
            return False, None
        self._sudo_pw = pw
        return True, pw

    async def run_privileged(self, cmd: str, timeout: float = 60, input_text: Optional[str] = None,
                             log_as: Optional[str] = None):
        """Run `cmd` as root (plain for root users, sudo otherwise). None if the user cancels sudo."""
        info = self.sysinfo
        if info and info.sudo == "root":
            r = await self.ssh.run(cmd, timeout=timeout, input_text=input_text)
            self.log_action(log_as or cmd, r.exit_code)
            return r
        ok, pw = await self.get_sudo()
        if not ok:
            return None
        r = await self.ssh.run(cmd, timeout=timeout, sudo=True, sudo_password=pw, input_text=input_text)
        if WRONG_SUDO.search(r.stderr + r.stdout):
            self.forget_sudo()
        self.log_action(log_as or cmd, r.exit_code)
        return r

    async def open_url(self, url: str) -> None:
        """Open a URL in the system browser/app using Flet 1.x's UrlLauncher service."""
        try:
            from services.urlutil import launch_url
            await launch_url(self.page, url)
        except Exception:  # noqa: BLE001
            toast(self.page, translate("Couldn't open the browser.", self.store.data.language), error=True)

    def log_action(self, cmd: str, exit_code, source: str = "action") -> None:
        """Record a state-changing command in the local activity log (secrets redacted)."""
        a = self.active
        try:
            self.activity.add(a.id if a else "", a.name if a else "", redact(cmd)[0], exit_code, source,
                              classify(cmd).level)
            self._activity_count += 1     # increment badge
        except OSError:
            pass

    async def safe_run(self, cmd: str, timeout: float = 30, sudo: bool = False,
                         input_text: str = None) -> "RunResult":
        """Run a command safely — catches TakError and returns a fake result with the error."""
        try:
            return await self.ssh.run(cmd, timeout=timeout, sudo=sudo,
                                      sudo_password=getattr(self, "_sudo_pw", None) if sudo else None,
                                      input_text=input_text)
        except TakError as e:
            # Return a fake result with the error message
            from core.ssh_client import RunResult
            return RunResult(stdout="", stderr=e.message, exit_code=-1)

    async def write_privileged(self, path: str, data: bytes, mode: Optional[int] = None,
                               owner: str = "root", group: str = "root") -> None:
        """Write a root-owned file: upload to /tmp, then `sudo install` it into place."""
        info = self.sysinfo
        if info and info.sudo == "root":
            await self.ssh.write_file(path, data, keep_perms=True)
            return
        if mode is None:
            try:
                mode = ((await self.ssh.stat(path)).permissions or 0o644) & 0o7777
            except TakError:
                mode = 0o644
        tmp = f"/tmp/.takvps-{new_id()}"
        await self.ssh.write_file(tmp, data, keep_perms=False)
        try:
            r = await self.run_privileged(
                f"install -m {mode:o} -o {shlex.quote(owner)} -g {shlex.quote(group)} -- {shlex.quote(tmp)} {shlex.quote(path)}")
            if r is None:
                raise SftpError("Cancelled.")
            if not r.ok:
                raise SftpError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "Could not write the file.")
        finally:
            try:
                await self.ssh.remove(tmp)
            except TakError:
                pass

    def forget_sudo(self) -> None:
        self._sudo_pw = None

    async def gate_risk(self, title: str, commands: list[str], force_confirm: bool = False) -> bool:
        """Confirm according to the worst risk: dangerous → typed, destructive → confirm,
        writes → confirm only in Safe mode. Safe → no prompt."""
        risks = [(c, classify(c)) for c in commands if c.strip()]
        if not risks:
            return True
        cmd, worst = max(risks, key=lambda x: LEVELS[x[1].level])
        shown = cmd if len(cmd) < 400 else cmd[:400] + "…"
        if worst.level == "dangerous":
            return await self.ask_typed("Dangerous command",
                                        f"{title}\n\n{shown}\n\n⚠ {worst.explanation}", "RUN",
                                        risk_level=worst.level)
        if worst.level == "destructive" or force_confirm or (worst.level == "writes" and self.store.data.safe_mode):
            return await self.ask_yes_no(title, f"{shown}\n\n{worst.explanation}", "Run",
                                         risk_level=worst.level)
        return True

    async def ensure_unlocked(self) -> bool:
        while self.vault.locked:
            pw = await self.ask_text("Unlock TAKVPS", "Passphrase", password=True, ok="Unlock")
            if pw is None:
                return False
            # scrypt is CPU-heavy: keep it off the UI thread
            if not await asyncio.to_thread(self.vault.unlock, pw):
                toast(self.page, translate("Wrong passphrase.", self.store.data.language), error=True)
                continue
            # Secrets are readable again — re-export for the widgets (an
            # export written while the vault was locked carries empties).
            self._export_for_widgets()
        return True

    async def fill_password(self, creds: Credentials, auth: str) -> bool:
        """If password auth has no saved password, ask once (never stored)."""
        if auth == "password" and not creds.password:
            pw = await self.ask_text("Password", f"Password for {creds.username}@{creds.host}",
                                     password=True, ok="Connect")
            if pw is None:
                return False
            creds.password = pw
        return True

    # ---------- connection ----------
    async def connect(self, p: ConnectionProfile) -> bool:
        try:
            # Per-connection PIN gate: servers flagged requires_pin must be
            # re-confirmed with the app PIN before connecting, even if the
            # vault is already unlocked. Intended for "production" servers.
            if getattr(p, "requires_pin", False):
                if not self.applock.enabled:
                    toast(self.page, translate(
                        "This server requires the app PIN, but no PIN is set. "
                        "Enable App lock in Settings first.", self.store.data.language), error=True)
                    return False
                pin = await self.ask_text(
                    translate("Confirm PIN", self.store.data.language),
                    translate(f"Enter the app PIN to connect to {p.name}", self.store.data.language),
                    password=True, ok=translate("Verify", self.store.data.language))
                if pin is None:
                    return False
                ok, wait = self.applock.check(pin)
                if not ok:
                    msg = (translate("Too many attempts. Try again in", self.store.data.language) + f" {wait} s."
                           if wait else translate("Wrong PIN.", self.store.data.language))
                    toast(self.page, msg, error=True)
                    return False
            if not await self.ensure_unlocked():
                return False
            creds = self.conns.credentials(p, self.vault)
            if not await self.fill_password(creds, p.auth):
                return False
            await self.ssh.connect(creds)
        except TakError as e:
            toast(self.page, e.message, error=True)
            return False
        except (ConnectionConfigError, VaultError) as e:
            toast(self.page, str(e), error=True)
            return False
        self.active = p
        self.files_state = FilesState()       # new server: start at its home folder
        self._sudo_pw = None
        self.conns.touch(p.id)
        self.store.data.last_connection_id = p.id
        self.store.save()
        # The vault just got used successfully — credentials are definitely
        # available in plaintext right now, so refresh the widget export
        # (covers the "vault was locked at boot → empty export" case).
        self._export_for_widgets()
        await self.refresh_sysinfo()
        self.sync_alerts()
        return True

    async def disconnect(self) -> None:
        self._sudo_pw = None
        await self.ssh.disconnect()
        self.sysinfo = None
        await self.bus.publish(SYSINFO_EVENT, None)

    async def reconnect(self) -> None:
        if self.active:
            await self.connect(self.active)
        else:
            self.navigate("servers")

    async def refresh_sysinfo(self) -> None:
        try:
            self.sysinfo = await sysinfo_svc.fetch(self.ssh)
        except TakError as e:
            self.sysinfo = None
            toast(self.page, e.message, error=True)
        await self.bus.publish(SYSINFO_EVENT, self.sysinfo)

    async def test(self, creds: Credentials) -> tuple[bool, str]:
        """Reachability + auth check on a throwaway client (nothing is saved)."""
        tmp = SSHClient(EventBus(), self.store.data.known_hosts, self.trust, self._persist_hosts)
        try:
            await tmp.connect(creds)
            r = await tmp.run("id -un", timeout=10)
            await tmp.disconnect()
            return True, f"Connected as {r.stdout.strip() or creds.username}"
        except TakError as e:
            return False, e.message
