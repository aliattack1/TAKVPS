"""Tests for the home-screen widget endpoint service (pure parts).

The critical test is awk_score_matches_python: the probe's awk score must
equal services.health.compute() on the same HEALTH_CMD output, so the widget
always shows what the Health page shows.
"""
from __future__ import annotations

import json
import unittest

from services import widget_endpoint as WE
from services.health import compute, parse_health


def run_probe_awk(health_output: str) -> str:
    """Run the deployed probe's awk section on the given health output and
    return its stdout (score mem disk load). Requires awk + sh (any CI box /
    dev machine)."""
    import re
    import subprocess

    script = WE.probe_script()
    # Extract the awk program: `| awk '` + newline ... newline + `')`.
    m = re.search(r"\| awk '\n(.*?)\n'\)", script, re.S)
    assert m, "awk program not found in probe_script()"
    awk_prog = m.group(1)
    r = subprocess.run(["awk", awk_prog], input=health_output,
                       capture_output=True, text=True, timeout=10)
    assert r.returncode == 0, f"awk failed: {r.stderr}"
    return r.stdout.strip()


class TestWidgetJson(unittest.TestCase):
    def test_full(self):
        s = WE.build_widget_json(92, mem=41, disk=37, load=12, ts=1700000000)
        self.assertEqual(json.loads(s), {"ts": 1700000000, "score": 92,
                                         "mem": 41, "disk": 37, "load": 12})

    def test_null_score(self):
        s = WE.build_widget_json(None, ts=1700000001)
        self.assertEqual(json.loads(s), {"ts": 1700000001, "score": None,
                                         "mem": None, "disk": None, "load": None})

    def test_compact(self):
        self.assertNotIn(" ", WE.build_widget_json(50))


class TestLevelFor(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(WE.level_for(95), "ok")
        self.assertEqual(WE.level_for(90), "ok")
        self.assertEqual(WE.level_for(89), "warn")
        self.assertEqual(WE.level_for(60), "warn")
        self.assertEqual(WE.level_for(59), "crit")
        self.assertEqual(WE.level_for(None), "unknown")


class TestURL(unittest.TestCase):
    def test_no_port(self):
        self.assertEqual(WE.widget_url("https", "vps.example.com", "ab" * 12),
                         "https://vps.example.com/takvps-widget/" + "ab" * 12 + "/widget.json")

    def test_port(self):
        self.assertEqual(WE.widget_url("http", "1.2.3.4", "cd" * 12, 8080),
                         f"http://1.2.3.4:8080/takvps-widget/{'cd' * 12}/widget.json")


class TestProbeScript(unittest.TestCase):
    def test_probe_writes_next_to_itself(self):
        s = WE.probe_script()
        self.assertIn('OUT="$DIR/widget.json"', s)
        self.assertIn("DIR=$(dirname \"$0\")", s)
        self.assertIn("#!/bin/sh", s)

    def test_probe_embeds_health_cmd(self):
        self.assertIn("##LOAD", WE.probe_script())
        self.assertIn("##FAILED", WE.probe_script())


class TestDeploySteps(unittest.TestCase):
    def test_basic_shape(self):
        steps = WE.deploy_steps("tok123")
        cmds = " ".join(s.cmd for s in steps)
        self.assertIn("/var/www/takvps-widget/tok123", cmds)
        self.assertIn("/etc/cron.d/takvps-widget", cmds)
        self.assertIn("chmod +x", cmds)
        # no web-server block without a host
        self.assertNotIn("Caddyfile.d", cmds)
        self.assertNotIn("sites-available", cmds)

    def test_caddy_block_for_domain(self):
        steps = WE.deploy_steps("tok123", host="status.example.com")
        cmds = " ".join(s.cmd for s in steps)
        self.assertIn("/etc/caddy/Caddyfile.d/status.example.com.caddy", cmds)
        self.assertIn("root * /var/www/takvps-widget", cmds)
        self.assertIn("systemctl reload caddy", cmds)

    def test_caddy_ip_gets_http_site(self):
        # bare IP → explicit http:// site so Caddy doesn't try TLS for an IP
        steps = WE.deploy_steps("tok123", host="203.0.113.7")
        cmds = " ".join(s.cmd for s in steps)
        self.assertIn("http://203.0.113.7 {", cmds)

    def test_nginx_block(self):
        steps = WE.deploy_steps("tok123", host="status.example.com", use_caddy=False)
        cmds = " ".join(s.cmd for s in steps)
        self.assertIn("/etc/nginx/sites-available/status.example.com", cmds)
        self.assertIn("nginx -t && systemctl reload nginx", cmds)

    def test_remove(self):
        cmds = " ".join(s.cmd for s in WE.remove_steps())
        self.assertIn("rm -f /etc/cron.d/takvps-widget", cmds)
        self.assertIn("rm -rf /var/www/takvps-widget", cmds)


class TestCronEntry(unittest.TestCase):
    def test_schedule_and_paths(self):
        entry = WE.probe_cron_entry("tok123")
        self.assertTrue(entry.startswith("*/5 * * * *"))
        self.assertIn("/var/www/takvps-widget/tok123/takvps-probe.sh", entry)
        self.assertIn("root", entry)
        self.assertTrue(entry.endswith("\n"))


SAMPLE_HEALTH = """##LOAD
0.30 0.42 0.35 1/312 12345
##CORES
2
##MEM
MemTotal:       2000000 kB
MemFree:        100000 kB
MemAvailable:   1200000 kB
SwapTotal:      500000 kB
SwapFree:       100000 kB
##DISK
/dev/vda1       20480000 10240000  10240000  51% /
##FAILED
nginx.service
##REBOOT
no
"""

SICK_HEALTH = """##LOAD
3.10 2.42 1.35 1/312 12345
##CORES
2
##MEM
MemTotal:       2000000 kB
MemFree:        10000 kB
MemAvailable:   40000 kB
SwapTotal:      500000 kB
SwapFree:       10000 kB
##DISK
/dev/vda1       20480000 20400000 80000  96% /
##FAILED
nginx.service
redis.service
##REBOOT
yes
"""


class TestAwkMatchesPython(unittest.TestCase):
    """The invariant: the probe's awk score == compute() on the same output."""

    def _check(self, health_out: str) -> None:
        py_score, _ = compute(parse_health(health_out))
        awk_out = run_probe_awk(health_out)
        awk_score = int(awk_out.split()[0])
        self.assertEqual(awk_score, py_score,
                         f"awk {awk_score} != python {py_score} for\n{health_out}")

    def test_healthy_server(self):
        self._check(SAMPLE_HEALTH)

    def test_sick_server(self):
        self._check(SICK_HEALTH)

    def test_disk_only(self):
        self._check("##LOAD\n0.10 0.10 0.10 1/1 1\n##CORES\n4\n##MEM\n"
                    "MemTotal: 1000 kB\nMemAvailable: 900 kB\n"
                    "##DISK\n/dev/vda1 1 1 1 91% /data\n"
                    "##FAILED\n\n##REBOOT\nno\n")

    def test_empty_failed_section(self):
        self._check("##LOAD\n0.10 0.10 0.10 1/1 1\n##CORES\n4\n##MEM\n"
                    "MemTotal: 1000 kB\nMemAvailable: 900 kB\n"
                    "##DISK\n/dev/vda1 1 1 1 30% /\n"
                    "##FAILED\n\n##REBOOT\nno\n")


if __name__ == "__main__":
    unittest.main()
