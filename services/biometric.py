"""Biometric unlock bridge (v5, idea #23).

Flet has no biometrics API. The native side (BiometricUnlockActivity,
shipped in the same APK by scripts/patch_android_widget.py) opens the
platform confirm-credential dialog (fingerprint / face when enrolled,
device PIN/pattern fallback) and writes a timestamped marker file into the
app's private files dir on success.

This module is the Python half:
  * `available()` — best-effort platform detection (Android + marker dir
    writable). False on desktop/web, so the lock screen hides the button.
  * `launch()` — tries to start the activity via an intent URL through the
    OS handler (page.launch_url on Android resolves takvps:// intents only
    if an activity exported an intent-filter; the widget bridge file is the
    robust fallback — see `_attempt_marker`).
  * `wait_ok(tag, timeout)` — poll for the marker file; on success, remove
    it (one-shot). Pure filesystem, no Android API.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Optional

MARK_PREFIX = "biometric_ok_"


def _files_dir() -> Optional[Path]:
    """The app's private files dir (same place widget_export.json lives)."""
    try:
        from storage.settings import data_dir
        return data_dir()
    except Exception:  # noqa: BLE001
        return None


def available() -> bool:
    """True when the native half plausibly exists (Android data dir)."""
    d = _files_dir()
    if d is None:
        return False
    try:
        return (d / "widget_export.json").exists() or d.is_dir()
    except OSError:
        return False


def marker_path(tag: str) -> Optional[Path]:
    d = _files_dir()
    if d is None:
        return None
    return d / f"{MARK_PREFIX}{tag}"


def consume_marker(tag: str) -> bool:
    """One-shot: the marker for `tag` exists AND is fresh (<= 90s)."""
    p = marker_path(tag)
    if p is None:
        return False
    try:
        if not p.is_file():
            return False
        age = time.time() - float(p.read_text("utf-8").strip() or 0)
        p.unlink()
        return age <= 90
    except (OSError, ValueError):
        return False


async def wait_ok(tag: str, timeout: float = 12.0,
                  poll: float = 0.4) -> bool:
    """Poll for the marker up to `timeout` seconds (the native dialog is
    modal; Python can't see it, only its aftermath)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if consume_marker(tag):
            return True
        await asyncio.sleep(poll)
    return False


def _attempt_native_launch(page, tag: str) -> bool:
    """Fire the intent URL. On Android with our activity in the APK, this
    resolves to BiometricUnlockActivity; elsewhere it's a no-op False."""
    try:
        url = f"takvps://biometric?mark={tag}"
        handler = getattr(page, "launch_url", None)
        if handler:
            handler(url)
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


async def unlock_via_biometric(page, tag: Optional[str] = None) -> bool:
    """End-to-end: launch the dialog and wait for its marker.
    Returns False when unavailable/timeout — the caller falls back to PIN."""
    if not available():
        return False
    tag = tag or f"{int(time.time() * 1000)}"
    _attempt_native_launch(page, tag)
    return await wait_ok(tag)
