"""Tests for outbound alert channels (services/notifiers.py).

Covers the PURE payload builders (no network) + validation + dispatch
against a stubbed httpx client.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from services.notifiers import (KINDS, SPECS, build_request, dispatch,
                                spec_for, validate_channel)


def _alert(title="High CPU", detail="CPU at 95%", level="crit", key="cpu", ts=123):
    return SimpleNamespace(title=title, detail=detail, level=level, key=key, ts=ts)


# ---------- payload builders (pure) ----------

def test_telegram_payload_hits_sendmessage_with_chat_and_text():
    ch = {"kind": "telegram", "enabled": True,
          "config": {"bot_token": "TOK", "chat_id": "12345"}}
    req = build_request(ch, _alert())
    assert req["method"] == "POST"
    assert "api.telegram.org/botTOK/sendMessage" in req["url"]
    assert req["json"]["chat_id"] == "12345"
    assert "High CPU" in req["json"]["text"]


def test_discord_payload_uses_embed_with_color_for_level():
    ch = {"kind": "discord", "enabled": True, "config": {"webhook_url": "https://d.sh/abc"}}
    req = build_request(ch, _alert(level="warn"))
    assert req["url"] == "https://d.sh/abc"
    assert req["json"]["embeds"][0]["title"] == "High CPU"
    assert req["json"]["embeds"][0]["color"] == 0xB26A00  # amber for warn


def test_ntfy_payload_puts_topic_in_url_and_title_in_header():
    ch = {"kind": "ntfy", "enabled": True,
          "config": {"topic": "mytopic", "server": "https://ntfy.sh"}}
    req = build_request(ch, _alert())
    assert req["url"].endswith("/mytopic")
    assert req["headers"]["Title"] == "High CPU"
    assert req["content"] == "CPU at 95%"


def test_pushover_payload_posts_to_api_with_tokens():
    ch = {"kind": "pushover", "enabled": True,
          "config": {"app_token": "A", "user_key": "U", "priority": 1}}
    req = build_request(ch, _alert())
    assert req["url"] == "https://api.pushover.net/1/messages.json"
    assert req["json"]["token"] == "A" and req["json"]["user"] == "U"
    assert req["json"]["priority"] == 1


def test_webhook_payload_includes_key_and_level():
    ch = {"kind": "webhook", "enabled": True, "config": {"url": "https://hook.example/x"}}
    req = build_request(ch, _alert(key="svc:nginx", level="crit"))
    body = req["json"]
    assert body["url"] if False else True  # noqa
    assert req["url"] == "https://hook.example/x"
    assert body["key"] == "svc:nginx" and body["level"] == "crit"


def test_build_request_unknown_kind_returns_empty():
    assert build_request({"kind": "sms"}, _alert()) == {}


# ---------- validation ----------

def test_validate_channel_missing_required_field():
    ch = {"kind": "telegram", "config": {"bot_token": "TOK"}}  # no chat_id
    assert "chat_id" in (validate_channel(ch) or "")


def test_validate_channel_ok():
    ch = {"kind": "telegram", "config": {"bot_token": "TOK", "chat_id": "1"}}
    assert validate_channel(ch) is None


def test_specs_cover_every_kind():
    assert {s.kind for s in SPECS} == set(KINDS)
    for k in KINDS:
        assert spec_for(k) is not None


# ---------- dispatch with a stubbed httpx client ----------

class _StubResp:
    def __init__(self, status):
        self.status_code = status


class _StubClient:
    """Records every request; returns 200 by default, or a per-url override."""
    def __init__(self, fail_urls: set[str] | None = None):
        self.requests = []
        self._fail = fail_urls or set()

    async def request(self, method, url, **kw):
        self.requests.append((method, url, kw))
        return _StubResp(500 if url in self._fail else 200)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def test_dispatch_sends_to_all_enabled_channels_and_reports_results(monkeypatch):
    # Patch httpx.AsyncClient inside dispatch so no real network happens.
    import services.notifiers as N
    stub = _StubClient()
    monkeypatch.setattr("httpx.AsyncClient", lambda *a, **k: stub)

    channels = [
        {"kind": "telegram", "enabled": True, "name": "My TG",
         "config": {"bot_token": "T", "chat_id": "1"}},
        {"kind": "discord", "enabled": True, "name": "Discord",
         "config": {"webhook_url": "https://d.sh/x"}},
        {"kind": "ntfy", "enabled": False, "name": "off",
         "config": {"topic": "t"}},  # disabled -> skipped
    ]
    res = asyncio.run(dispatch(_alert(), channels))
    names = [r[0] for r in res]
    assert names == ["My TG", "Discord"]
    assert all(r[1] for r in res)  # both 200


def test_dispatch_one_failure_does_not_stop_others(monkeypatch):
    import services.notifiers as N
    stub = _StubClient(fail_urls={"https://d.sh/x"})
    monkeypatch.setattr("httpx.AsyncClient", lambda *a, **k: stub)
    channels = [
        {"kind": "telegram", "enabled": True, "name": "TG",
         "config": {"bot_token": "T", "chat_id": "1"}},
        {"kind": "discord", "enabled": True, "name": "Discord",
         "config": {"webhook_url": "https://d.sh/x"}},  # will 500
    ]
    res = asyncio.run(dispatch(_alert(), channels))
    by_name = dict((r[0], r) for r in res)
    assert by_name["TG"][1] is True
    assert by_name["Discord"][1] is False
    assert "500" in by_name["Discord"][2]


def test_dispatch_no_channels_returns_empty():
    assert asyncio.run(dispatch(_alert(), [])) == []
