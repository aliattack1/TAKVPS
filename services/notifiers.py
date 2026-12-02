"""Outbound notification channels for alerts.

Alerts only fire while the app is running (see services/alerts.py), but
previously they only appeared as an in-app toast — useless if the phone
is in a pocket or the app is backgrounded. This module delivers each
alert to every enabled channel the user configured (Telegram, Discord,
ntfy, Pushover, or a generic webhook) over HTTP.

Design:
  * `build_request(channel, alert)` is PURE: it turns a channel + an
    Alert into a normalized request dict {method, url, headers, json,
    params, data}. No network. This is what tests cover.
  * `send(request, client=None)` does the single httpx call.
  * `dispatch(alert, channels, ...)` walks the enabled channels and
    sends to each, swallowing per-channel errors so one bad token
    can't silence the others.

Secrets (bot tokens, webhook URLs with embedded secrets) are stored
encrypted in the vault by the UI; this module only sees the decrypted
channel dict at send time.
"""
from __future__ import annotations

import json as _json
from dataclasses import dataclass
from typing import Any, Optional

# Channel kinds the UI offers. Each maps to a builder below.
KINDS = ("telegram", "discord", "ntfy", "pushover", "webhook")


def _level_emoji(level: str) -> str:
    return {"crit": "🔴", "warn": "🟡", "info": "🔵"}.get(level, "⚠️")


def _format_text(alert) -> str:
    """Human-readable message body shared by text channels."""
    return f"{_level_emoji(getattr(alert, 'level', 'crit'))} {alert.title}\n{alert.detail}"


def _telegram(channel: dict, alert) -> dict:
    cfg = channel.get("config", {})
    token = cfg.get("bot_token", "")
    chat_id = cfg.get("chat_id", "")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    return {"method": "POST", "url": url,
            "json": {"chat_id": chat_id, "text": _format_text(alert),
                     "disable_web_page_preview": True}}


def _discord(channel: dict, alert) -> dict:
    url = channel.get("config", {}).get("webhook_url", "")
    level = getattr(alert, "level", "crit")
    color = {"crit": 0xC0392B, "warn": 0xB26A00, "info": 0x3D5AFF}.get(level, 0xC0392B)
    return {"method": "POST", "url": url,
            "json": {"embeds": [{"title": alert.title, "description": alert.detail,
                                 "color": color}]}}


def _ntfy(channel: dict, alert) -> dict:
    cfg = channel.get("config", {})
    url = cfg.get("server", "https://ntfy.sh").rstrip("/") + "/" + cfg.get("topic", "")
    # ntfy takes the message as the request body with the title in a header.
    headers = {"Title": alert.title, "Tags": _level_emoji(getattr(alert, "level", "crit")).strip()}
    if cfg.get("priority"):
        headers["Priority"] = str(cfg["priority"])
    return {"method": "POST", "url": url, "headers": headers,
            "content": alert.detail}


def _pushover(channel: dict, alert) -> dict:
    cfg = channel.get("config", {})
    url = "https://api.pushover.net/1/messages.json"
    return {"method": "POST", "url": url,
            "json": {"token": cfg.get("app_token", ""), "user": cfg.get("user_key", ""),
                     "title": alert.title, "message": alert.detail,
                     "priority": int(cfg.get("priority", 0))}}


def _webhook(channel: dict, alert) -> dict:
    url = channel.get("config", {}).get("url", "")
    return {"method": "POST", "url": url,
            "json": {"title": alert.title, "detail": alert.detail,
                     "level": getattr(alert, "level", "crit"),
                     "key": getattr(alert, "key", ""), "ts": getattr(alert, "ts", 0)}}


_BUILDERS = {"telegram": _telegram, "discord": _discord, "ntfy": _ntfy,
             "pushover": _pushover, "webhook": _webhook}


def build_request(channel: dict, alert) -> dict:
    """Pure: turn a channel dict + Alert into a normalized HTTP request.

    The returned dict has at most: method, url, headers, json, params,
    content. `send()` consumes it. Returns {} for an unknown kind.
    """
    kind = channel.get("kind", "")
    builder = _BUILDERS.get(kind)
    if not builder:
        return {}
    return builder(channel, alert)


async def send(request: dict, client: Any = None) -> tuple[bool, str]:
    """Execute one normalized request via httpx. Returns (ok, detail).

    `client` may be an httpx.AsyncClient (for tests / batching); if
    omitted a short-lived one is created per call.
    """
    if not request or not request.get("url"):
        return False, "no URL"
    import httpx
    own = client is None
    if own:
        client = httpx.AsyncClient(timeout=15.0)
    try:
        r = await client.request(
            request.get("method", "POST"), request["url"],
            headers=request.get("headers"), json=request.get("json"),
            params=request.get("params"), content=request.get("content"))
        ok = 200 <= r.status_code < 300
        return ok, f"HTTP {r.status_code}"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:200]
    finally:
        if own:
            await client.aclose()


async def dispatch(alert, channels: list[dict], client: Any = None) -> list[tuple[str, bool, str]]:
    """Send `alert` to every enabled channel. One failure doesn't stop the rest.

    Returns [(channel_name, ok, detail), ...] for the UI/test surface.
    """
    results: list[tuple[str, bool, str]] = []
    enabled = [c for c in channels if c.get("enabled", True) and c.get("kind") in KINDS]
    if not enabled:
        return results
    import httpx
    async with httpx.AsyncClient(timeout=15.0) as ac:
        for c in enabled:
            req = build_request(c, alert)
            if not req:
                results.append((c.get("name", c.get("kind", "?")), False, "unknown kind"))
                continue
            ok, detail = await send(req, client=ac)
            results.append((c.get("name", c.get("kind", "?")), ok, detail))
    return results


@dataclass
class ChannelSpec:
    """UI hint: which config fields a channel kind needs."""
    kind: str
    label: str
    fields: list[tuple[str, str]]   # (config_key, field_label)
    icon: str = "NOTIFICATIONS"


SPECS: list[ChannelSpec] = [
    ChannelSpec("telegram", "Telegram",
                [("bot_token", "Bot token"), ("chat_id", "Chat ID")], icon="SEND"),
    ChannelSpec("discord", "Discord",
                [("webhook_url", "Webhook URL")], icon="FORUM"),
    ChannelSpec("ntfy", "ntfy",
                [("topic", "Topic"), ("server", "Server (default ntfy.sh)"),
                 ("priority", "Priority 1-5 (optional)")], icon="BROADCAST_ON_PERSONAL"),
    ChannelSpec("pushover", "Pushover",
                [("app_token", "App token"), ("user_key", "User key"),
                 ("priority", "Priority -2..2 (optional)")], icon="PUSH_PIN"),
    ChannelSpec("webhook", "Generic webhook",
                [("url", "Webhook URL")], icon="WEBHOOK"),
]


def spec_for(kind: str) -> Optional[ChannelSpec]:
    for s in SPECS:
        if s.kind == kind:
            return s
    return None


def validate_channel(channel: dict) -> Optional[str]:
    """Return an error message if a channel is missing required fields, else None."""
    kind = channel.get("kind", "")
    spec = spec_for(kind)
    if spec is None:
        return f"Unknown channel type: {kind}"
    cfg = channel.get("config", {})
    for key, _label in spec.fields:
        if key in ("priority", "server"):
            continue  # optional
        if not str(cfg.get(key, "")).strip():
            return f"{kind}: missing {key}"
    return None


# ---------------------------------------------------------------------------
# Secret handling: tokens / webhook URLs are stored encrypted in the vault.
# Encrypted values are prefixed with ENC_PREFIX so we can tell them apart
# from plaintext (e.g. a server URL that isn't secret).
# ---------------------------------------------------------------------------

ENC_PREFIX = "enc:"


def encrypt_config(channel: dict, vault) -> dict:
    """Return a copy of the channel with sensitive config values encrypted.

    Sensitive = every non-empty string value that is not the optional
    `server`/`priority` field. The vault must be unlocked (the UI only
    saves channels while the app is unlocked). On any error the value is
    left as-is so a save never destroys data.
    """
    if vault is None or getattr(vault, "locked", False):
        return dict(channel)
    cfg = dict(channel.get("config", {}))
    out = {}
    for k, v in cfg.items():
        if k in ("server", "priority") or not isinstance(v, str) or not v.strip():
            out[k] = v
            continue
        if v.startswith(ENC_PREFIX):
            out[k] = v  # already encrypted
        else:
            try:
                out[k] = ENC_PREFIX + vault.encrypt(v)
            except Exception:  # noqa: BLE001
                out[k] = v
    return {**channel, "config": out}


def decrypt_config(channel: dict, vault) -> dict:
    """Return a copy with `enc:` values decrypted for sending.

    If the vault is locked the encrypted values are left in place (the
    send will fail with a bad URL/token, which is reported in the result —
    better than crashing the alert loop). Non-enc: values pass through.
    """
    cfg = dict(channel.get("config", {}))
    out = {}
    for k, v in cfg.items():
        if isinstance(v, str) and v.startswith(ENC_PREFIX) and vault is not None \
                and not getattr(vault, "locked", False):
            try:
                out[k] = vault.decrypt(v[len(ENC_PREFIX):])
            except Exception:  # noqa: BLE001
                out[k] = v
        else:
            out[k] = v
    return {**channel, "config": out}

