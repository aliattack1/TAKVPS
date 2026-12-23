"""Demo server stub.

Provides a read-only fake connection profile so users can explore the app
before connecting a real server. The demo "server" returns canned data for
sysinfo, monitor, and file listings — no SSH connection is made.

This is a stub for testing the UI, not a real server. The data is static.
"""
from __future__ import annotations

DEMO_PROFILE = {
    "id": "demo-server",
    "name": "Demo Server",
    "host": "demo.takvps.local",
    "username": "demo",
    "port": 22,
    "auth": "password",
    "tags": ["demo"],
    "color": "#22C55E",
    "ai_context": "",
}

DEMO_SYSINFO = {
    "distro": "Ubuntu 22.04.3 LTS",
    "kernel": "5.15.0-91-generic",
    "arch": "x86_64",
    "package_manager": "apt",
    "sudo": "passwordless",
}

DEMO_MONITOR = {
    "cpu": 23.5,
    "cores": [15.0, 28.0, 19.0, 32.0],
    "mem_pct": 42.0,
    "mem_total_kb": 4_096_000,
    "mem_used_kb": 1_720_320,
    "swap_pct": 0.0,
    "swap_total_kb": 0,
    "load": [0.92, 0.85, 0.78],
    "uptime_s": 86400 * 12 + 3600 * 3,
    "procs": 142,
    "users": 1,
    "temp_c": 52.0,
    "disk_read": 1_200_000,
    "disk_write": 800_000,
    "net_down": 450_000,
    "net_up": 120_000,
    "mounts": [
        {"mount": "/", "size_kb": 20_000_000, "used_kb": 8_500_000, "pct": 42},
        {"mount": "/home", "size_kb": 50_000_000, "used_kb": 12_000_000, "pct": 24},
    ],
}

DEMO_FILES = [
    {"name": ".bashrc", "size": 3771, "is_dir": False, "perms": 0o644, "owner": "demo", "group": "demo"},
    {"name": ".profile", "size": 807, "is_dir": False, "perms": 0o644, "owner": "demo", "group": "demo"},
    {"name": ".ssh", "size": 0, "is_dir": True, "perms": 0o700, "owner": "demo", "group": "demo"},
    {"name": "projects", "size": 0, "is_dir": True, "perms": 0o755, "owner": "demo", "group": "demo"},
    {"name": "deploy.sh", "size": 1024, "is_dir": False, "perms": 0o755, "owner": "demo", "group": "demo"},
    {"name": "README.md", "size": 512, "is_dir": False, "perms": 0o644, "owner": "demo", "group": "demo"},
]


def is_demo_profile(profile_id: str) -> bool:
    """True if this is the demo server."""
    return profile_id == DEMO_PROFILE["id"]


# ---------------------------------------------------------------------------
# v5 (#28): LIVING demo data — a seeded random walk so the canned numbers
# move like a real server. Deterministic per (day, minute): repeated calls
# within the same minute agree; across minutes the values drift.
# ---------------------------------------------------------------------------

def _day_seed(now=None) -> int:
    import time as _t
    now = now if now is not None else _t.time()
    return int(now // 86400) * 2654435761 % (2 ** 31)


def _bucket(now=None) -> int:
    import time as _t
    now = now if now is not None else _t.time()
    return int(now // 60)          # one value per minute


def _rnd(seed: int, i: int) -> float:
    """Stable pseudo-random in [0,1): xorshift mix — no random module, so
    the same (seed, i) always yields the same number (deterministic tests)."""
    x = (seed * 31 + i * 2654435761) & 0xFFFFFFFF
    x ^= x >> 13
    x = (x * 0x5BD1E995) & 0xFFFFFFFF
    x ^= x >> 15
    return (x % 100000) / 100000.0


def living_metrics(now=None) -> dict:
    """Monitor-shaped live values: CPU/RAM/disk drift around the demo
    baselines. CPU also gets a diurnal sine (busy daytime) so charts look
    like a server with a daily rhythm."""
    import math
    seed, b = _day_seed(now), _bucket(now)
    import time as _t
    now = now if now is not None else _t.time()
    hour = (now % 86400) / 3600.0
    cpu = 18 + 14 * max(0.0, math.sin((hour - 7) / 24 * 2 * math.pi)) + _rnd(seed, b) * 9
    ram = 41 + _rnd(seed, b + 7) * 6 + 3 * math.sin(hour / 24 * 2 * math.pi)
    disk = 61 + (b - 1440) * 0.0008        # imperceptible daily growth
    down = 1.2 + _rnd(seed, b + 13) * 0.9
    up = 0.4 + _rnd(seed, b + 17) * 0.3
    return {"cpu": round(max(1, min(99, cpu)), 1), "ram": round(max(1, min(99, ram)), 1),
            "disk": round(disk, 1), "down_mb": round(down, 2), "up_mb": round(up, 2)}


def living_sysinfo(now=None) -> dict:
    """Sysinfo clone with a moving uptime/load."""
    import copy
    d = copy.deepcopy(DEMO_SYSINFO)
    m = living_metrics(now)
    d["load1"] = round(m["cpu"] / 100 * 2.4 + 0.05, 2)
    d["uptime_s"] = int(d.get("uptime_s", 9 * 86400)) + (_bucket(now) * 60 % 3600)
    return d


def living_tail(n: int = 6, now=None) -> list[str]:
    """Simulated `tail` — a rotating slice of plausible log lines, so a demo
    log view changes between visits. Same per minute."""
    pool = [
        "sshd[911]: Accepted publickey for root from 10.0.0.4 port 51222 ssh2",
        "systemd[1]: Started Docker Application Container Engine.",
        "CRON[2401]: (root) CMD (/usr/bin/certbot renew --quiet)",
        "kernel: [UFW BLOCK] IN=eth0 SRC=45.148.10.9 DPT=23",
        'nginx: 172.17.0.1 - - "GET /health HTTP/1.1" 200 15ms',
        "systemd[1]: takvps-backup.timer: Succeeded.",
        "unattended-upgrade[881]: All upgrades installed",
    ]
    start = _bucket(now) % len(pool)
    return [pool[(start + i) % len(pool)] for i in range(max(1, min(20, n)))]
