"""Runs ONE widget-SSH scenario against a local asyncssh server and a JVM.

Split out of the pytest module on purpose: an asyncssh server sharing the
pytest process had a hang we could not fix (channel data written + drained
+ closed, yet the JVM never received it — only under pytest; the identical
flow in a plain `asyncio.run` process works). A separate server process
sidesteps whatever pytest does to the loop, and matches CI (plain process).

Usage:
  python widget_ssh_harness.py <scenario> <port>
Scenarios: password kbdint key-rsa key-ed25519 authfail refused metrics exec

Prints RESULT:<...> lines; exit 0 = scenario's expectation met.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WIDGET_JAVA = REPO / "native" / "android-widget"
sys.path.insert(0, str(REPO))          # for storage.* if ever needed


def free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def main() -> int:
    scenario = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else free_port()

    import asyncssh

    password = "harness-pass"
    key: asyncssh.SSHKey | None = None

    if scenario == "refused":
        # nothing listens — connect must fail fast with a clear tag
        port = free_port()
    else:
        if scenario in ("key-rsa", "key-ed25519"):
            key = asyncssh.generate_private_key(
                "ssh-rsa" if scenario == "key-rsa" else "ssh-ed25519")

        kbdint_only = scenario == "kbdint"

        async def handle_conn(process: asyncssh.SSHServerProcess):
            cmd = process.command or ""
            # the metrics command needs a real /proc + sleep; run for real
            out = await asyncio.to_thread(
                subprocess.run, ["sh", "-c", cmd],
                capture_output=True, text=True, timeout=15)
            process.stdout.write(out.stdout)
            process.stderr.write(out.stderr)
            try:
                await process.stdout.drain()
            except Exception:  # noqa: BLE001
                pass
            process.exit(out.returncode)
            process.close()

        class Srv(asyncssh.SSHServer):
            def begin_auth(self, username):
                return True

            def password_auth_supported(self):
                return not kbdint_only

            def validate_password(self, username, pw):
                return pw == password

            # NOTE: asyncssh's callback is public_KEY_auth_supported (with
            # underscore) — the publickey_ spelling silently never fires and
            # the default returns False (cost an hour to find).
            def public_key_auth_supported(self):
                return key is not None

            async def validate_public_key(self, username, k):
                return key is not None and \
                    k.export_public_key() == key.export_public_key()

            def kbdint_auth_supported(self):
                return True

            def get_kbdint_challenge(self, username, lang, submethods):
                # asyncssh KbdIntChallenge: (name, instructions, LANG,
                # [(prompt, echo), ...]) — 4 elements, lang third.
                return ("Password", "", "en", [("Password:", False)])

            async def validate_kbdint_response(self, username, responses):
                return bool(responses) and responses[0] == password

        server = await asyncssh.create_server(
            Srv, "127.0.0.1", port,
            server_host_keys=[asyncssh.generate_private_key("ssh-rsa")],
            process_factory=handle_conn)
        print(f"SERVER-UP port={port}", flush=True)

    # ---- build the JVM payload -------------------------------------
    if scenario == "refused":
        auth, pw, key_pem = "password", password, ""
    elif scenario in ("key-rsa", "key-ed25519"):
        # OpenSSH format ("-----BEGIN OPENSSH PRIVATE KEY-----") — what the
        # app's own keygen produces (services/sshkeygen.py) and what users
        # paste; the widget must handle exactly this.
        auth, pw, key_pem = "key", "", key.export_private_key("openssh").decode()
    elif scenario == "authfail":
        auth, pw, key_pem = "password", "definitely-wrong", ""
    else:
        auth, pw, key_pem = "password", password, ""

    mode = {"key-rsa": "key", "key-ed25519": "key"}.get(scenario, scenario)
    payload = {"servers": [{
        "id": "h1", "name": "harness", "host": "127.0.0.1", "port": port,
        "username": "root", "auth": auth, "password": pw, "key": key_pem,
        "key_passphrase": "", "has_secret": True, "color": "#3B82F6",
    }]}

    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
        json.dump(payload, tf)
        payload_path = tf.name

    java = os.environ.get("WIDGET_JAVA", "java")
    cp = os.environ["WIDGET_JVM_CP"]
    proc = await asyncio.create_subprocess_exec(
        java, "-cp", cp, "dev.takvps.takvps.WidgetSshTestMain",
        payload_path, mode,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 60)
    except asyncio.TimeoutError:
        proc.kill()
        print("RESULT:HUNG")
        return 1
    os.unlink(payload_path)
    text = out.decode(errors="replace").strip()
    for line in text.splitlines():
        if not line.startswith("[JSch]") or os.environ.get("WIDGET_TEST_VERBOSE"):
            print("JVM:", line)

    ok_markers = {
        "password": "CONNECT-OK", "kbdint": "CONNECT-OK", "key": "CONNECT-OK",
        "metrics": "METRICS-OK", "exec": "EXEC-OK",
        "authfail": "EXPECTED-FAIL", "refused": "EXPECTED-FAIL",
    }
    want = ok_markers[mode if mode in ok_markers else scenario]
    print(f"RESULT:{'PASS' if want in text else 'FAIL'} want={want}")
    return 0 if want in text else 1


if __name__ == "__main__":
    try:
        rc = asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        print(f"RESULT:HARNESS-ERROR {type(e).__name__}: {e}")
        rc = 1
    sys.exit(rc)
