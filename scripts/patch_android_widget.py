#!/usr/bin/env python3
"""Inject the TAKVPS home-screen widget (native Android code) into a flet
build's generated Flutter/Android project.

Run it AFTER the flutter template has been rendered (i.e. after a first
`flet build apk` pass — CI runs the real build right after) and BEFORE the
final APK assembly. It is idempotent: running twice leaves the same tree.

Why a patch step: flet's `[tool.flet.android.receiver]` pyproject support
cannot emit the `<meta-data android:name="android.appwidget.provider">`
pointer the widget requires, and the template renders once (hash-stamped),
so injecting between pre-fetch and build is safe — the same pattern as the
existing serious_python mobilePyPiUrl patch in CI.

What it does:
  1. Reads the namespace from android/app/build.gradle.kts (dev.takvps.takvps).
  2. Copies native/android-widget/java/**  → android/app/src/main/java/<ns>/
  3. Copies native/android-widget/res/**   → android/app/src/main/res/
  4. Merges <receiver> + <activity> into android/app/src/main/AndroidManifest.xml
     (marker-comment guarded, no XML libs — plain text splice so the template's
     Jinja leftovers are never touched).

Exit codes: 0 = patched (or already patched), 1 = misconfiguration.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "native" / "android-widget"

RECEIVER_BLOCK = """\
        <!-- takvps-widget:begin (managed by scripts/patch_android_widget.py) -->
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
    print(f"patch_android_widget: ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def read_namespace(gradle: Path) -> str:
    text = gradle.read_text(encoding="utf-8")
    m = re.search(r'namespace\s*=\s*"([^"]+)"', text)
    if not m:
        fail(f"no `namespace = \"...\"` found in {gradle}")
    return m.group(1)


def copy_tree(src: Path, dst: Path) -> list[Path]:
    """Copy src → dst recursively, overwriting. Returns copied file paths."""
    if not src.is_dir():
        fail(f"missing source dir {src}")
    files = []
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(src)
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, out)
        files.append(out)
    return files


def patch_manifest(manifest: Path) -> str:
    """Merge receiver + activity into the rendered AndroidManifest.xml."""
    text = manifest.read_text(encoding="utf-8")
    if MARK_BEGIN in text:
        return "manifest already patched"
    if "</application>" not in text:
        fail(f"no </application> in {manifest}")
    patched = text.replace("</application>",
                           f"{RECEIVER_BLOCK}\n    </application>", 1)
    if patched == text:
        fail("manifest replace failed")
    manifest.write_text(patched, encoding="utf-8")
    return "manifest patched"


def main() -> None:
    android_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "build" / "flutter" / "android"
    if not android_dir.is_dir():
        fail(f"{android_dir} does not exist — run `flet build apk` once first "
             f"(the pre-fetch step in CI does this)")
    gradle = android_dir / "app" / "build.gradle.kts"
    manifest = android_dir / "app" / "src" / "main" / "AndroidManifest.xml"
    for p in (gradle, manifest):
        if not p.is_file():
            fail(f"missing {p}")

    ns = read_namespace(gradle)
    java_dst = android_dir / "app" / "src" / "main" / "java"
    res_dst = android_dir / "app" / "src" / "main" / "res"

    # Java sources ship under java/dev/takvps/takvps/ (their literal `package`
    # dir). Copied as-is: Java package names are absolute, so they're valid
    # under any app namespace; the ns read above stays informational.
    java_files = copy_tree(SRC / "java", java_dst)
    res_files = copy_tree(SRC / "res", res_dst)
    status = patch_manifest(manifest)

    print(f"patch_android_widget: namespace={ns}")
    print(f"patch_android_widget: {len(java_files)} java files → {java_dst}")
    print(f"patch_android_widget: {len(res_files)} res files → {res_dst}")
    print(f"patch_android_widget: {status}")


if __name__ == "__main__":
    main()
