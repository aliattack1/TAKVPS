"""Tests for the fleet-health glance helper used by the nav-rail health dot."""
from __future__ import annotations

import time
import unittest
from types import SimpleNamespace

from ui.components.common import fleet_health


class TestFleetHealth(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(fleet_health([]), "")

    def test_all_recent_is_ok(self):
        now = time.time()
        ps = [SimpleNamespace(last_connected=now - 100),
              SimpleNamespace(last_connected=now - 3600)]
        self.assertEqual(fleet_health(ps), "ok")

    def test_stale_is_warn(self):
        now = time.time()
        ps = [SimpleNamespace(last_connected=now - 100),
              SimpleNamespace(last_connected=now - 90000)]   # 25h
        self.assertEqual(fleet_health(ps), "warn")

    def test_never_connected_is_error(self):
        ps = [SimpleNamespace(last_connected=0),
              SimpleNamespace(last_connected=time.time())]
        self.assertEqual(fleet_health(ps), "error")

    def test_error_precedence_over_warn(self):
        now = time.time()
        ps = [SimpleNamespace(last_connected=0),
              SimpleNamespace(last_connected=now - 90000)]
        self.assertEqual(fleet_health(ps), "error")

    def test_missing_attr_treated_as_never(self):
        ps = [SimpleNamespace()]   # no last_connected attribute
        self.assertEqual(fleet_health(ps), "error")


if __name__ == "__main__":
    unittest.main()
