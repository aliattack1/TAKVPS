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

# Shared manifest block + widget list with the rendered-tree patcher —
# one definition, two consumers, so they can never drift.
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location("patch_android_widget",
                                     str(Path(__file__).resolve().parent / "patch_android_widget.py"))
_paw = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_paw)

MANIFEST_BLOCK = _paw.MANIFEST_BLOCK
BOOT_PERM = _paw.BOOT_PERM
WIDGETS = _paw.WIDGETS

# Paths inside the template zip. The literal {{cookiecutter.out_dir}} is the
# actual directory name in the zip (cookiecutter renders it on extraction).
TPL_PREFIX = "build/{{cookiecutter.out_dir}}/android/app/src/main"
GRADLE_IN_ZIP = "build/{{cookiecutter.out_dir}}/android/app/build.gradle.kts"
MANIFEST_IN_ZIP = f"{TPL_PREFIX}/AndroidManifest.xml"
JAVA_DIR_IN_ZIP = f"{TPL_PREFIX}/java"
RES_DIR_IN_ZIP = f"{TPL_PREFIX}/res"
LIBS_DIR_IN_ZIP = "build/{{cookiecutter.out_dir}}/android/app/libs"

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
        if f.is_file() and f.name != "WidgetSshTestMain.java":
            # WidgetSshTestMain is the JVM-only test entry, never shipped.
            out[f.relative_to(src).as_posix()] = f
    return out


def patch_zip(zip_path: Path) -> None:
    java_files = _rel_files_under(SRC / "java")
    res_files = _rel_files_under(SRC / "res")
    lib_files = _rel_files_under(SRC / "libs")
    if not java_files or not res_files:
        fail(f"missing sources under {SRC}")

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        if MANIFEST_IN_ZIP not in names:
            fail(f"{MANIFEST_IN_ZIP} not in template zip")
        if GRADLE_IN_ZIP not in names:
            fail(f"{GRADLE_IN_ZIP} not in template zip")
        manifest = zf.read(MANIFEST_IN_ZIP).decode("utf-8")
        gradle = zf.read(GRADLE_IN_ZIP).decode("utf-8")
        entries = {n: zf.read(n) for n in zf.namelist()}

    m_status = _paw_status(manifest, entries, MANIFEST_IN_ZIP)
    g_status = _paw_gradle_status(gradle, entries, GRADLE_IN_ZIP)

    added = 0
    for rel, src in {**java_files, **res_files, **lib_files}.items():
        if rel in java_files:
            prefix = JAVA_DIR_IN_ZIP
        elif rel in res_files:
            prefix = RES_DIR_IN_ZIP
        else:
            prefix = LIBS_DIR_IN_ZIP
        zpath = f"{prefix}/{rel}"
        if entries.get(zpath) != src.read_bytes():
            entries[zpath] = src.read_bytes()
            added += 1

    # Deterministic entries: zipfile.writestr(name, data) stamps each local
    # header with the CURRENT second, so two identical-content rewrites can
    # differ byte-wise when they straddle a second boundary — the idempotency
    # test caught exactly that on a slow CI runner. A fixed epoch makes the
    # zip byte-stable for identical inputs.
    fixed_time = (1980, 1, 1, 0, 0, 0)

    with tempfile.NamedTemporaryFile(dir=zip_path.parent, delete=False,
                                     suffix=".tmp") as tf:
        tmp_path = Path(tf.name)
    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            info = zipfile.ZipInfo(name, date_time=fixed_time)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    os.chmod(zip_path, 0o644)
    os.replace(tmp_path, zip_path)

    print(f"patch_flet_template: {zip_path}")
    print(f"patch_flet_template: {m_status}, {g_status}, {added} file(s) updated")
    print(f"patch_flet_template: {len(java_files)} java + {len(res_files)} res + "
          f"{len(lib_files)} lib jar(s) embedded — every render carries the widgets")


def _paw_status(manifest: str, entries: dict, mkey: str) -> str:
    """Manifest splice via the shared block; returns the status line."""
    changed = False
    if _paw.MARK_BEGIN not in manifest:
        if "</application>" not in manifest:
            fail("no </application> in template manifest")
        manifest = manifest.replace("</application>",
                                    f"{_paw.MANIFEST_BLOCK}\n    </application>", 1)
        changed = True
    if _paw.BOOT_PERM_MARK not in manifest:
        if "</manifest>" not in manifest:
            fail("no </manifest> in template manifest")
        manifest = manifest.replace("</manifest>",
                                    f"{_paw.BOOT_PERM}\n</manifest>", 1)
        changed = True
    if changed:
        entries[mkey] = manifest.encode("utf-8")
        return "manifest patched"
    return "manifest already patched"


def _paw_gradle_status(gradle: str, entries: dict, gkey: str) -> str:
    """Gradle libs fileTree via the shared marker; returns the status line.

    Injects AFTER flet's `// flet: end of dependencies {% endif %}` line —
    anything before it is inside the android_gradle_dependencies Jinja
    conditional and vanishes when no gradle deps are configured."""
    if _paw.GRADLE_MARK in gradle:
        return "gradle already patched"
    marker = "// flet: end of dependencies {% endif %}"
    inject = ("    " + _paw.GRADLE_MARK + "\n"
              "    implementation(fileTree(mapOf(\"dir\" to \"libs\", \"include\" to listOf(\"*.jar\"))))")
    if marker in gradle:
        gradle = gradle.replace(marker, marker + "\n" + inject, 1)
    else:
        import re as _re
        m = _re.search(r"dependencies\s*\{", gradle)
        if not m:
            gradle += f"\ndependencies {{\n{inject}\n}}\n"
        else:
            at = gradle.rindex("}")
            gradle = gradle[:at] + inject + "\n" + gradle[at:]
    entries[gkey] = gradle.encode("utf-8")
    return "gradle patched"


if __name__ == "__main__":
    z = find_template_zip()
    patch_zip(z)
