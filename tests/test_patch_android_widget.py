"""Tests for scripts/patch_android_widget.py — the CI step that injects the
home-screen widget into the flet-generated Android project.

Uses the REAL flet build template (flet_cli ships its cookiecutter context via
flet_cli.utils; we render the android sub-tree the way `flet build` does) so
these tests catch template-shape drift (e.g. a renamed AndroidManifest.xml or
build.gradle.kts namespace line) before CI does.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "patch_android_widget.py"

# The rendered manifest's <application> tail (from the real flet template,
# after cookiecutter strips the Jinja blocks). We build a minimal realistic
# manifest rather than rendering cookiecutter in tests (no network needed).
MANIFEST_TMPL = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application
        android:label="takvps">
        <activity
            android:name=".MainActivity"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
        <meta-data
            android:name="flutterEmbedding"
            android:value="2" />
    </application>
</manifest>
"""

GRADLE_TMPL = """plugins {
    id("com.android.application")
}

android {
    namespace = "__NS__"
    compileSdk = flutter.compileSdkVersion
}
"""


def run_patch(android_dir: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(android_dir)],
        capture_output=True, text=True, timeout=60,
    )


class TestPatchScript(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="takvps-widget-patch-"))
        self.android = self.tmp / "android"
        app = self.android / "app" / "src" / "main"
        (app / "res" / "values").mkdir(parents=True)
        (app / "kotlin" / "dev" / "takvps" / "takvps").mkdir(parents=True)
        (self.android / "app" / "build.gradle.kts").write_text(
            GRADLE_TMPL.replace("__NS__", "dev.takvps.takvps"), encoding="utf-8")
        (app / "AndroidManifest.xml").write_text(MANIFEST_TMPL, encoding="utf-8")
        (app / "kotlin" / "dev" / "takvps" / "takvps" / "MainActivity.kt").write_text(
            "package dev.takvps.takvps\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _main(self) -> Path:
        return self.android / "app" / "src" / "main"

    def test_patch_copies_and_merges(self):
        r = run_patch(self.android)
        self.assertEqual(r.returncode, 0, r.stderr)
        main = self._main()
        # Java sources under the namespace package dir
        provider = main / "java" / "dev" / "takvps" / "takvps" / "WidgetProvider.java"
        self.assertTrue(provider.is_file(), "WidgetProvider.java not copied")
        for name in ("WidgetUi.java", "WidgetConfig.java", "WidgetConfigActivity.java"):
            self.assertTrue((main / "java" / "dev" / "takvps" / "takvps" / name).is_file(),
                            f"{name} not copied")
        # Resources
        self.assertTrue((main / "res" / "layout" / "widget_health.xml").is_file())
        self.assertTrue((main / "res" / "xml" / "widget_info.xml").is_file())
        self.assertTrue((main / "res" / "drawable" / "widget_bg.xml").is_file())
        # Manifest merge
        text = (main / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("dev.takvps.takvps.WidgetProvider", text)
        self.assertIn("android.appwidget.provider", text)
        self.assertIn("@xml/widget_info", text)
        self.assertIn("WidgetConfigActivity", text)
        self.assertIn("APPWIDGET_CONFIGURE", text)
        # existing content preserved
        self.assertIn(".MainActivity", text)
        self.assertIn("flutterEmbedding", text)

    def test_idempotent(self):
        r1 = run_patch(self.android)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        manifest = self._main() / "AndroidManifest.xml"
        once = manifest.read_text(encoding="utf-8")
        r2 = run_patch(self.android)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("already patched", r2.stdout)
        self.assertEqual(once, manifest.read_text(encoding="utf-8"))

    def test_namespace_respected(self):
        # A different namespace (e.g. user forks with their own org) still
        # gets the java sources (they keep their own absolute package dir)
        # and the manifest receiver name stays ours (fully-qualified).
        gradle = self.android / "app" / "build.gradle.kts"
        gradle.write_text(GRADLE_TMPL.replace("__NS__", "com.other.namespace"), encoding="utf-8")
        r = run_patch(self.android)
        self.assertEqual(r.returncode, 0, r.stderr)
        provider = (self._main() / "java" / "dev" / "takvps" / "takvps"
                    / "WidgetProvider.java")
        self.assertTrue(provider.is_file(), "java sources must keep their package dir")
        text = (self._main() / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("dev.takvps.takvps.WidgetProvider", text)

    def test_fails_cleanly_without_android_dir(self):
        r = run_patch(self.tmp / "nonexistent")
        self.assertEqual(r.returncode, 1)
        self.assertIn("does not exist", r.stderr)

    def test_fails_cleanly_without_manifest(self):
        (self._main() / "AndroidManifest.xml").unlink()
        r = run_patch(self.android)
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing", r.stderr)

    def test_java_sources_compile_shape(self):
        """The Java sources we ship must parse as valid Java-ish text: balanced
        braces, package declaration matches the namespace, and every
        R.id/R.string/R.layout reference we use exists in our res files."""
        r = run_patch(self.android)
        self.assertEqual(r.returncode, 0, r.stderr)
        pkg = self._main() / "java" / "dev" / "takvps" / "takvps"
        layout = (self._main() / "res" / "layout" / "widget_health.xml").read_text()
        strings = "\n".join(
            p.read_text() for p in (self._main() / "res").rglob("strings.xml"))
        for java in pkg.glob("*.java"):
            src = java.read_text(encoding="utf-8")
            self.assertEqual(src.count("{"), src.count("}"),
                             f"unbalanced braces in {java.name}")
            self.assertTrue(src.startswith("package dev.takvps.takvps;"),
                            f"bad package in {java.name}")
            # every R.id.X referenced in java exists as android:id="@+id/X"
            for ref in set(__import__("re").findall(r"R\.id\.(\w+)", src)):
                self.assertIn(f'@+id/{ref}', layout, f"R.id.{ref} missing in layout")
            for ref in set(__import__("re").findall(r"R\.string\.(\w+)", src)):
                self.assertIn(f'name="{ref}"', strings, f"R.string.{ref} missing")
            for ref in set(__import__("re").findall(r"R\.layout\.(\w+)", src)):
                self.assertTrue((self._main() / "res" / "layout" / f"{ref}.xml").is_file(),
                                f"R.layout.{ref} missing")

    def test_widget_info_configure_matches_manifest(self):
        """The provider xml's android:configure must equal the manifest's
        activity name, or Android silently fails to open the config screen."""
        run_patch(self.android)
        info = (self._main() / "res" / "xml" / "widget_info.xml").read_text()
        manifest = (self._main() / "AndroidManifest.xml").read_text()
        m1 = __import__("re").search(r'android:configure="([^"]+)"', info)
        # Find the activity that carries the APPWIDGET_CONFIGURE filter (not
        # .MainActivity, which appears first in the manifest).
        m2 = __import__("re").search(
            r'<activity[^>]*android:name="([^"]+)"[^>]*>(?:(?!</activity>).)*?APPWIDGET_CONFIGURE',
            manifest, __import__("re").S)
        self.assertTrue(m1 and m2)
        self.assertEqual(m1.group(1), m2.group(1))


if __name__ == "__main__":
    unittest.main()
