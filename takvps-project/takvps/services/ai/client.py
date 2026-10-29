"""Async HTTP streaming client (httpx, imported lazily so tests don't need it)."""
from __future__ import annotations

from typing import AsyncIterator
from urllib.parse import urlparse

from .providers import (ProviderConfig, ProviderError, SSEParser, build_request, friendly_http_error,
                        models_request, parse_models, parse_stream_event)


def _httpx():
    try:
        import httpx
        return httpx
    except ImportError as e:
        raise ProviderError("The 'httpx' package isn't installed.") from e


async def stream_chat(cfg: ProviderConfig, messages: list[dict], system: str) -> AsyncIterator[str]:
    httpx = _httpx()
    req = build_request(cfg, messages, system)
    host = urlparse(req.url).netloc
    timeout = httpx.Timeout(connect=15, read=120, write=30, pool=15)
    sse = SSEParser()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream("POST", req.url, headers=req.headers, json=req.body) as r:
                if r.status_code >= 400:
                    body = (await r.aread()).decode(errors="replace")
                    raise ProviderError(friendly_http_error(r.status_code, body))
                async for line in r.aiter_lines():
                    ev = sse.feed(line)
                    if ev:
                        text = parse_stream_event(cfg.kind, ev[1])
                        if text:
                            yield text
    except httpx.ConnectError as e:
        raise ProviderError(f"Can't reach {host}. Is the server running and the URL correct?") from e
    except httpx.TimeoutException as e:
        raise ProviderError("The AI server timed out.") from e
    except httpx.HTTPError as e:
        raise ProviderError(f"Network error talking to {host}.") from e


async def list_models(cfg: ProviderConfig) -> list[str]:
    httpx = _httpx()
    url, headers = models_request(cfg)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20)) as client:
            r = await client.get(url, headers=headers)
    except httpx.HTTPError as e:
        raise ProviderError(f"Can't reach {urlparse(url).netloc}.") from e
    if r.status_code >= 400:
        raise ProviderError(friendly_http_error(r.status_code, r.text))
    try:
        return parse_models(cfg.kind, r.json())
    except (ValueError, KeyError, TypeError) as e:
        raise ProviderError("The server's model list wasn't in the expected format.") from e


async def test_connection(cfg: ProviderConfig) -> str:
    """Raises ProviderError on failure; returns a short success message."""
    got = ""
    small = ProviderConfig(**{**cfg.__dict__, "max_tokens": 16})
    async for chunk in stream_chat(small, [{"role": "user", "content": "Reply with the single word: OK"}], ""):
        got += chunk
        if len(got) > 2:
            break
    return "Connected — the model replied." if got else "Connected, but the model returned no text."
