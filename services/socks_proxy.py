"""Minimal async SOCKS4/5 client — connects through a proxy and hands the
tunneled socket to asyncssh via its ``sock=`` parameter.

This is intentionally tiny: it supports the no-auth and username/password
SOCKS5 methods (RFC 1928 / RFC 1929) and the SOCKS4 CONNECT command, which
covers the vast majority of proxy setups (ssh -D, Dante, microsocks, Tor,
clash, etc.). Authenticated proxies that use GSSAPI or CHAP aren't handled —
those are rare and better served by a dedicated SOCKS client.

The function returns a connected socket that asyncssh can use directly; it
does NOT keep the asyncio streams open (they're detached from the socket so
asyncssh owns the transport thereafter).
"""
from __future__ import annotations

import asyncio
import socket
import struct
from urllib.parse import urlparse


class SOCKSError(Exception):
    """A SOCKS handshake failed (proxy unreachable, auth rejected, etc.)."""


def parse_proxy(url: str) -> tuple[str, int, str, str]:
    """Parse a ``socks5://[user:pass@]host:port`` URL.

    Returns (host, port, username, password). Accepts socks4://, socks5://,
    and socks5h:// (the ``h`` means hostnames are resolved by the proxy — we
    always ask the proxy to resolve, so socks5h and socks5 behave the same).
    """
    u = urlparse(url)
    if u.scheme not in ("socks4", "socks5", "socks5h", "socks"):
        raise SOCKSError(f"Unsupported proxy scheme: {u.scheme or '(none)'}")
    if not u.hostname:
        raise SOCKSError("Proxy URL is missing a host.")
    port = u.port or 1080
    return u.hostname, port, (u.username or ""), (u.password or "")


async def _handshake_socks5(reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                            target_host: str, target_port: int,
                            user: str, pw: str) -> None:
    # Greeting: which auth methods we offer.
    methods = b"\x00" if not user else b"\x00\x02"   # 0=none, 2=user/pass
    writer.write(b"\x05" + bytes([len(methods)]) + methods)
    await writer.drain()
    ver = await reader.readexactly(2)
    if ver[0] != 0x05:
        raise SOCKSError("Proxy is not SOCKS5.")
    method = ver[1]
    if method == 0x02:          # username/password auth (RFC 1929)
        ub = user.encode("utf-8")[:255]
        pb = pw.encode("utf-8")[:255]
        writer.write(b"\x01" + bytes([len(ub)]) + ub + bytes([len(pb)]) + pb)
        await writer.drain()
        st = await reader.readexactly(2)
        if st[1] != 0x00:
            raise SOCKSError("SOCKS5 proxy rejected the username/password.")
    elif method != 0x00:
        raise SOCKSError("SOCKS5 proxy requires an auth method we don't support.")
    # CONNECT request — always ask the proxy to resolve the hostname (ATYP=3).
    hb = target_host.encode("utf-8")[:255]
    req = b"\x05\x01\x00\x03" + bytes([len(hb)]) + hb + struct.pack("!H", target_port)
    writer.write(req)
    await writer.drain()
    rep = await reader.readexactly(4)
    if rep[1] != 0x00:
        raise SOCKSError(f"SOCKS5 CONNECT failed (code {rep[1]}).")
    atyp = rep[3]
    if atyp == 0x01:            # IPv4
        await reader.readexactly(4 + 2)
    elif atyp == 0x03:          # domain
        n = (await reader.readexactly(1))[0]
        await reader.readexactly(n + 2)
    elif atyp == 0x04:          # IPv6
        await reader.readexactly(16 + 2)
    else:
        raise SOCKSError(f"SOCKS5 returned unknown address type {atyp}.")


async def _handshake_socks4(reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                            target_host: str, target_port: int, user: str) -> None:
    # SOCKS4 has no hostname support — resolve here first.
    try:
        ip = socket.gethostbyname(target_host)
    except OSError as e:
        raise SOCKSError(f"Could not resolve {target_host} for SOCKS4: {e}") from e
    writer.write(b"\x04\x01" + struct.pack("!H", target_port) +
                 socket.inet_aton(ip) + (user.encode("utf-8") + b"\x00"))
    await writer.drain()
    rep = await reader.readexactly(8)
    if rep[1] != 0x5a:          # 0x5a = request granted
        raise SOCKSError(f"SOCKS4 CONNECT failed (code {rep[1]:#x}).")


async def open_through_proxy(proxy_url: str, target_host: str, target_port: int) -> socket.socket:
    """Open a TCP connection to ``target_host:target_port`` via ``proxy_url``.

    Returns a connected, detached socket suitable for ``asyncssh.connect(sock=...)``.
    The asyncio streams are closed without closing the underlying socket so
    asyncssh owns the transport from here on.
    """
    phost, pport, user, pw = parse_proxy(proxy_url)
    scheme = urlparse(proxy_url).scheme
    try:
        reader, writer = await asyncio.open_connection(phost, pport)
    except OSError as e:
        raise SOCKSError(f"Could not reach the proxy at {phost}:{pport}: {e}") from e
    try:
        if scheme in ("socks5", "socks5h", "socks"):
            await _handshake_socks5(reader, writer, target_host, target_port, user, pw)
        else:
            await _handshake_socks4(reader, writer, target_host, target_port, user)
        # Pull the raw socket out and detach it from the asyncio transport so
        # asyncssh can take ownership without a "socket already in use" error.
        sock = writer.get_extra_info("socket")
        if sock is None:
            raise SOCKSError("Proxy connected but the socket could not be extracted.")
        sock.setblocking(False)
        # Detach: tell asyncio to release the fd without closing the socket.
        transport = writer.transport
        transport._closing = True
        try:
            sock.detach()
        except OSError:
            pass
        return sock
    except (SOCKSError, asyncio.IncompleteReadError, OSError):
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:  # noqa: BLE001
            pass
        raise
