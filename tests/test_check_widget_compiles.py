"""Test for scripts/check_widget_compiles.py — real javac compile-check of
the native widget Java against the Android framework jar.

Skips when the toolchain (javac + android.jar) isn't available locally, so
the suite stays green on machines without a JDK. CI runs it for real: both
APK workflows call the script (with the CI-provisioned JDK + android.jar)
before the Gradle build, and this test runs in the sandbox where both exist.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "check_widget_compiles.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_widget_compiles", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _toolchain_available(mod) -> bool:
    import shutil
    return bool(shutil.which("javac")) and mod.find_android_jar() is not None


class TestWidgetCompileCheck(unittest.TestCase):
    def test_r_java_generation(self):
        """R.java must expose every id/layout/string/drawable/xml the Java
        sources reference — mirrors what aapt2 generates in the real build."""
        mod = _load()
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            r = mod.gen_r_java(Path(td))
            text = r.read_text(encoding="utf-8")
            # ids from the layout
            for i in ("widget_root", "widget_title", "widget_host",
                      "widget_score", "widget_sub", "widget_settings"):
                self.assertIn(f"int {i} =", text, f"R.id.{i} missing")
            # layouts / strings / xml / drawable
            self.assertIn("int widget_health =", text)
            for s in ("widget_title", "widget_out_of", "widget_waiting",
                      "widget_refreshing", "widget_error", "widget_settings_desc",
                      "widget_description", "widget_config_title", "widget_config_hint",
                      "widget_config_hint_url", "widget_config_save",
                      "widget_config_invalid"):
                self.assertIn(f"int {s} =", text, f"R.string.{s} missing")
            self.assertIn("int widget_info =", text)
            self.assertIn("int widget_bg =", text)

    def test_java_sources_compile(self):
        """The full check: all four sources + R.java compile against the real
        android.jar. Skipped when no local toolchain."""
        mod = _load()
        if not _toolchain_available(mod):
            self.skipTest("javac/android.jar not available on this machine")
        rc = subprocess_call()
        self.assertEqual(rc, 0, "widget Java failed to compile — see "
                                "scripts/check_widget_compiles.py output")


def subprocess_call() -> int:
    import subprocess
    import sys
    return subprocess.run([sys.executable, str(SCRIPT)],
                          capture_output=True, text=True, timeout=180).returncode


if __name__ == "__main__":
    unittest.main()
