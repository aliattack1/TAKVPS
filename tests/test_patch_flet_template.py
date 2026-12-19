"""Tests for scripts/patch_flet_template.py — the template-level widget fix.

The rendered-tree patcher (patch_android_widget.py) gets wiped by flet's
second-pass shell re-render (verified on CI run 50525006029: the APK had no
WidgetProvider). These tests pin the template-level fix:

  1. The patcher splices the receiver/activity into the template's
     AndroidManifest.xml and embeds all java/res files.
  2. Idempotency: a second run is a no-op.
  3. END-TO-END: cookiecutter renders the patched template exactly like
     `flet build` does, and the rendered tree carries the widget —
     manifest receiver, java sources and res files.
"""
from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "patch_flet_template.py"

# Real flet template URL (same as flet_cli's DEFAULT_TEMPLATE_URL).
FLET_TEMPLATE_URL = ("https://github.com/flet-dev/flet/releases/download/"
                     "v1.1.4/flet-build-template.zip")
TPL_MANIFEST = ("build/{{cookiecutter.out_dir}}/android/app/src/main/"
                "AndroidManifest.xml")


def load_patcher():
    spec = importlib.util.spec_from_file_location("patch_flet_template", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_fake_cache(tmp_path: Path) -> Path:
    """A minimal fake template zip with the manifest + a couple of stock
    entries, used for fast unit tests (no network)."""
    manifest = (
        '<?xml version="1.0" encoding="utf-8"?>\n<manifest>\n'
        "    <application>\n"
        '        <activity android:name=".MainActivity" />\n'
        "    </application>\n</manifest>\n"
    )
    cache = tmp_path / ".flet" / "cache" / "build-template" / "v1.1.4"
    cache.mkdir(parents=True)
    zpath = cache / "flet-build-template.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        # out_dir is the only cookiecutter var our fake paths reference.
        zf.writestr("build/cookiecutter.json", '{"out_dir": "flutter"}')
        zf.writestr(TPL_MANIFEST, manifest)
        zf.writestr("build/{{cookiecutter.out_dir}}/pubspec.yaml", "name: x")
    return zpath


class TestPatchFletTemplate:
    def test_patches_manifest_and_files(self, tmp_path):
        mod = load_patcher()
        zpath = make_fake_cache(tmp_path)
        with patch.dict(sys.modules, {}), \
             patch.object(mod, "find_template_zip", return_value=zpath), \
             patch.object(mod.Path, "home", return_value=tmp_path):
            mod.patch_zip(zpath)
        with zipfile.ZipFile(zpath) as zf:
            names = set(zf.namelist())
            manifest = zf.read(TPL_MANIFEST).decode()
            java = [n for n in names if n.endswith(".java")]
            res = [n for n in names if "/main/res/" in n]
        assert "dev.takvps.takvps.WidgetProvider" in manifest
        assert "android.appwidget.action.APPWIDGET_UPDATE" in manifest
        assert "android.appwidget.provider" in manifest
        assert "@xml/widget_info" in manifest
        assert "WidgetConfigActivity" in manifest
        assert len(java) == 4, java
        assert len(res) == 5, res
        # markers guard the splice
        assert mod.MARK_BEGIN in manifest and mod.MARK_END in manifest

    def test_idempotent(self, tmp_path):
        mod = load_patcher()
        zpath = make_fake_cache(tmp_path)
        mod.patch_zip(zpath)
        first = zpath.read_bytes()
        mod.patch_zip(zpath)
        assert zpath.read_bytes() == first, "second run must be byte-identical"

    def test_rejects_manifest_without_application(self, tmp_path):
        mod = load_patcher()
        cache = tmp_path / ".flet" / "cache" / "build-template" / "v1.1.4"
        cache.mkdir(parents=True)
        zpath = cache / "flet-build-template.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr(TPL_MANIFEST, "<manifest></manifest>")
        try:
            mod.patch_zip(zpath)
            raise AssertionError("expected SystemExit(1)")
        except SystemExit as e:
            assert e.code == 1

    def test_end_to_end_cookiecutter_render(self, tmp_path):
        """Render the PATCHED template with cookiecutter the way flet does
        and assert the widget survives into the rendered flutter project."""
        cookiecutter = pytest_import_cookiecutter()
        if cookiecutter is None:
            import pytest
            pytest.skip("cookiecutter not installed")
        mod = load_patcher()
        zpath = make_fake_cache(tmp_path)
        mod.patch_zip(zpath)

        # cookiecutter renders local dirs (zips are treated as URLs/repos);
        # extract the patched zip — same files, same render path.
        tpl_dir = tmp_path / "tpl"
        tpl_dir.mkdir()
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(tpl_dir)

        out = tmp_path / "rendered"
        out.mkdir()
        cookiecutter(
            template=str(tpl_dir / "build"),
            no_input=True,
            overwrite_if_exists=True,
            output_dir=str(out),
            extra_context={"out_dir": "flutter"},
        )
        rendered = out / "flutter"
        assert (rendered / "android/app/src/main/AndroidManifest.xml").is_file()
        man = (rendered / "android/app/src/main/AndroidManifest.xml").read_text()
        assert "WidgetProvider" in man, "widget receiver lost in render!"
        assert (rendered / "android/app/src/main/java/dev/takvps/takvps/"
                "WidgetProvider.java").is_file()
        assert (rendered / "android/app/src/main/res/xml/widget_info.xml").is_file()


def pytest_import_cookiecutter():
    try:
        from cookiecutter.main import cookiecutter
        return cookiecutter
    except ImportError:
        return None
