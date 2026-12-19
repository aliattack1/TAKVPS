#!/usr/bin/env python3
"""Patch the TAKVPS home-screen widget into flet's CACHED BUILD TEMPLATE.

Why this exists: `flet build apk` re-renders the flutter shell on every run
(cookiecutter, overwrite_if_exists=True) whenever the template hash changes —
e.g. when the real build passes signing flags the pre-fetch pass didn't
(android_signing False → True changes template_data). Scripts that patch the
RENDERED tree (scripts/patch_android_widget.py) get wiped by that re-render,
and the APK silently ships without the widget (verified: run 50525006029's
APK has zero WidgetProvider refs in classes.dex).

Patching the cached template zip fixes every render at the source:
  ~/.flet/cache/build-template/v<flet_version>/flet-build-template.zip
     (or $FLET_CACHE_DIR/build-template/v<...>/flet-build-template.zip)

What it does to the zip (idempotent, marker-guarded):
  1. Adds native/android-widget/java/** under
     build/{{cookiecutter.out_dir}}/android/app/src/main/java/
     (the literal package path — Java packages are absolute).
  2. Adds native/android-widget/res/**  under .../main/res/
  3. Splices the <receiver> + <activity> blocks into the template's
     AndroidManifest.xml before </application>, guarded by the same
     takvps-widget markers as the rendered-tree patcher.

The widget files contain no Jinja syntax, so cookiecutter renders them
verbatim (no copy_without_render entry needed).

Runs in CI right after the pre-fetch `flet build apk` (which populates the
cache), BEFORE the real build. Also usable locally.

Exit codes: 0 = patched (or already patched), 1 = misconfiguration.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "native" / "android-widget"

# Paths inside the template zip. The Android dir prefix is the same for every
# platform the template carries; we only patch the Android part.
TPL_PREFIX = "build/{{cookiecutter.out_dir}}/android/app/src/main"
MANIFEST_IN_ZIP = f"{TPL_PREFIX}/AndroidManifest.xml"
JAVA_DIR_IN_ZIP = f"{TPL_PREFIX}/java"
RES_DIR_IN_ZIP = f"{TPL_PREFIX}/res"

RECEIVER_BLOCK = """\
        <!-- takvps-widget:begin (managed by scripts/patch_flet_template.py) -->
        <receiver
            android:name="dev.takvps.takvps.WidgetProvider"
            android:exported="false">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_UPDATE" />
            </intent-filter>
            <meta-data
                android:name="android.appwidget.provider"
                android:resource="@xml/widget_info" />
        </receiver>
        <activity
            android:name="dev.takvps.takvps.WidgetConfigActivity"
            android:exported="true"
            android:theme="@android:style/Theme.Material.Dialog.Alert">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_CONFIGURE" />
            </intent-filter>
        </activity>
        <!-- takvps-widget:end -->"""

MARK_BEGIN = "<!-- takvps-widget:begin"
MARK_END = "takvps-widget:end -->"


def fail(msg: str) -> None:
    print(f"patch_flet_template: ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def find_template_zip() -> Path:
    """Locate flet's cached build template zip (same path logic as
    flet_cli.utils.template_cache.get_cache_root)."""
    env = os.environ.get("FLET_CACHE_DIR")
    root = Path(env).expanduser() if env else Path.home() / ".flet" / "cache"
    root = root / "build-template"
    if not root.is_dir():
        fail(f"no flet template cache at {root} — run `flet build apk` once first "
             f"(the pre-fetch step in CI does this)")
    zips = sorted(root.glob("v*/flet-build-template.zip"))
    if not zips:
        fail(f"no flet-build-template.zip under {root}")
    # Newest flet version last (v1.10 > v1.9 lexicographically is fine for
    # the majors we care about; sort by version tuple to be safe).
    def vkey(p: Path) -> tuple:
        try:
            return tuple(int(x) for x in p.parent.name[1:].split("."))
        except ValueError:
            return (0,)
    return sorted(zips, key=vkey)[-1]


def _rel_files_under(src: Path) -> dict[str, Path]:
    """{zip-relative-path: source-file} for every file under src."""
    out = {}
    for f in sorted(src.rglob("*")):
        if f.is_file():
            out[f.relative_to(src).as_posix()] = f
    return out


def patch_zip(zip_path: Path) -> None:
    java_files = _rel_files_under(SRC / "java")
    res_files = _rel_files_under(SRC / "res")
    if not java_files or not res_files:
        fail(f"missing sources under {SRC}")

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if MANIFEST_IN_ZIP not in names:
            fail(f"{MANIFEST_IN_ZIP} not in template zip")
        manifest = zf.read(MANIFEST_IN_ZIP).decode("utf-8")
        already = MARK_BEGIN in manifest
        # Read all entries once; we rewrite the whole zip.
        entries = {n: zf.read(n) for n in zf.namelist()}

    if already:
        print("patch_flet_template: template already patched — refreshing sources")
        # Fall through: re-add files (overwrites stale copies), skip manifest.

    if MARK_BEGIN not in manifest:
        if "</application>" not in manifest:
            fail("no </application> in template manifest")
        patched = manifest.replace(
            "</application>", f"{RECEIVER_BLOCK}\n    </application>", 1)
        if patched == manifest:
            fail("manifest splice failed")
        entries[MANIFEST_IN_ZIP] = patched.encode("utf-8")
        status = "manifest patched"
    else:
        status = "manifest already patched"

    added = 0
    for rel, src in {**java_files, **res_files}.items():
        prefix = JAVA_DIR_IN_ZIP if rel in java_files else RES_DIR_IN_ZIP
        zpath = f"{prefix}/{rel}"
        if entries.get(zpath) != src.read_bytes():
            entries[zpath] = src.read_bytes()
            added += 1
    status += f", {added} file(s) updated"

    # Rewrite the zip atomically (temp + replace), preserving entry order.
    with tempfile.NamedTemporaryFile(dir=zip_path.parent, delete=False,
                                     suffix=".tmp") as tf:
        tmp_path = Path(tf.name)
    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    os.chmod(zip_path, 0o644)
    os.replace(tmp_path, zip_path)

    print(f"patch_flet_template: {zip_path}")
    print(f"patch_flet_template: {status}")
    print(f"patch_flet_template: {len(java_files)} java + {len(res_files)} res "
          f"files embedded — every `flet build` render now carries the widget")


if __name__ == "__main__":
    z = find_template_zip()
    patch_zip(z)
