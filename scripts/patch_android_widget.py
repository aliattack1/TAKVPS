#!/usr/bin/env python3
"""Inject the TAKVPS home-screen widgets (native Android code) into a flet
build's generated Flutter/Android project.

Client-side widget family (7 widgets, all SSH-from-phone via JSch):
  Metrics 4×2 + 4×1, Docker, Commands, Games, Firewall 4×1, Status 2×1.

Run AFTER the flutter template has been rendered (the CI pre-fetch pass does
it) and BEFORE the final APK assembly. Idempotent.

What it does:
  1. Copies native/android-widget/java/** → android/app/src/main/java/
  2. Copies native/android-widget/res/**  → android/app/src/main/res/
  3. Copies native/android-widget/libs/*.jar → android/app/libs/ (JSch + eddsa)
  4. Adds the vendored jars to the gradle dependencies block (marker-guarded).
  5. Merges the 7 <receiver> blocks + config <activity> + RECEIVE_BOOT_COMPLETED
     permission into AndroidManifest.xml (marker-guarded plain-text splice).

scripts/patch_flet_template.py does the same to the CACHED template so the
(re-)render itself carries the widgets; this patcher covers the rendered
tree and is the belt-and-braces second layer.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "native" / "android-widget"

# (class, label string) for all widget kinds. The @xml/... info resource is
# derived from the class name below (MetricsWidget → widget_metrics_info).
WIDGETS = [
    ("MetricsWidget", "@string/widget_label_metrics"),
    ("MetricsBarWidget", "@string/widget_label_metrics_bar"),
    ("MetricsRingWidget", "@string/widget_label_metrics_ring"),
    ("MetricsWideWidget", "@string/widget_label_metrics_wide"),
    ("DockerWidget", "@string/widget_label_docker"),
    ("DockerWideWidget", "@string/widget_label_docker_wide"),
    ("CommandsWidget", "@string/widget_label_commands"),
    ("GamesWidget", "@string/widget_label_games"),
    ("FirewallWidget", "@string/widget_label_firewall"),
    ("StatusWidget", "@string/widget_label_status"),
    ("FleetWidget", "@string/widget_label_fleet"),
    ("HealthWidget", "@string/widget_label_health"),
    ("UpdatesWidget", "@string/widget_label_updates"),
    ("CertsWidget", "@string/widget_label_certs"),
    ("ProcessesWidget", "@string/widget_label_processes"),
    ("NetWidget", "@string/widget_label_net"),
    ("ServicesWidget", "@string/widget_label_services"),
    ("LogWatchWidget", "@string/widget_label_logwatch"),
    ("ServerClockWidget", "@string/widget_label_clock"),
]


def info_res(cls: str) -> str:
    """MetricsWidget → @xml/widget_metrics_info (matches res/xml/*.xml)."""
    stem = cls[:-len("Widget")]                       # MetricsBar
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", stem).lower()
    return f"@xml/widget_{snake}_info"


RECEIVERS_XML = "\n".join(
    f"""        <receiver
            android:name="dev.takvps.takvps.{cls}"
            android:label="{label}"
            android:exported="false">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_UPDATE" />
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED" />
            </intent-filter>
            <meta-data
                android:name="android.appwidget.provider"
                android:resource="{info_res(cls)}" />
        </receiver>"""
    for cls, label in WIDGETS)

MANIFEST_BLOCK = f"""\
        <!-- takvps-widget:begin (managed by scripts/patch_android_widget.py) -->
        <activity
            android:name="dev.takvps.takvps.WidgetConfigActivity"
            android:exported="true"
            android:theme="@android:style/Theme.Material.Dialog.Alert">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_CONFIGURE" />
            </intent-filter>
        </activity>
        <activity
            android:name="dev.takvps.takvps.BiometricUnlockActivity"
            android:exported="false"
            android:theme="@android:style/Theme.Material.Dialog.Alert" />
{RECEIVERS_XML}
        <service
            android:name="dev.takvps.takvps.FleetTileService"
            android:exported="true"
            android:label="@string/widget_tile_label"
            android:icon="@android:drawable/ic_menu_manage"
            android:permission="android.permission.BIND_QUICK_SETTINGS_TILE">
            <intent-filter>
                <action android:name="android.service.quicksettings.action.QS_TILE" />
            </intent-filter>
        </service>
        <!-- takvps-widget:end -->"""

# Inserted before </manifest> with its own marker. NOT a plain
# "RECEIVE_BOOT_COMPLETED" string check: flet's template already mentions
# that permission inside a Jinja {% else %} branch that only renders when a
# permission is disabled — string presence in the source means nothing.
BOOT_PERM_MARK = "<!-- takvps-widget-perm -->"
BOOT_PERM = (f'{BOOT_PERM_MARK}\n'
             '    <uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED" />\n'
             '    <!-- Android 12+: exact alarms (the widgets\' self-scheduled\n'
             '         refresh) need this; on 13+ without it we fall back to\n'
             '         inexact alarms via the SecurityException path. -->\n'
             '    <uses-permission android:name="android.permission.SCHEDULE_EXACT_ALARM" />\n'
             '    <!-- v5 (#4): quick-settings tile service needs to see the tile.\n'
             '         BIND_QUICK_SETTINGS_TILE is held by the system; declaring\n'
             '         it on the service is the standard tile contract. -->\n'
             '    <uses-permission android:name="android.permission.BIND_QUICK_SETTINGS_TILE" />')

MARK_BEGIN = "<!-- takvps-widget:begin"
MARK_END = "takvps-widget:end -->"
GRADLE_MARK = "// takvps-widget-libs"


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
    if not src.is_dir():
        fail(f"missing source dir {src}")
    files = []
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        if f.name == "WidgetSshTestMain.java":
            continue          # JVM-only integration-test entry, not shipped
        rel = f.relative_to(src)
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, out)
        files.append(out)
    return files


def patch_manifest(manifest: Path) -> str:
    text = manifest.read_text(encoding="utf-8")
    changed = False
    if MARK_BEGIN not in text:
        if "</application>" not in text:
            fail(f"no </application> in {manifest}")
        text = text.replace("</application>",
                            f"{MANIFEST_BLOCK}\n    </application>", 1)
        changed = True
    if BOOT_PERM_MARK not in text:
        if "</manifest>" not in text:
            fail(f"no </manifest> in {manifest}")
        text = text.replace("</manifest>", f"{BOOT_PERM}\n</manifest>", 1)
        changed = True
    if changed:
        manifest.write_text(text, encoding="utf-8")
        return "manifest patched"
    return "manifest already patched"


def patch_gradle(gradle: Path) -> str:
    """Add fileTree(libs) to the dependencies block (marker-guarded).

    Injects before the block's closing `}` — NOT before flet's
    `// flet: end of dependencies` comment: that comment carries the Jinja
    `{% endif %}` of the android_gradle_dependencies conditional, so
    anything before it renders only when the user configures gradle deps."""
    text = gradle.read_text(encoding="utf-8")
    if GRADLE_MARK in text:
        return "gradle already patched"
    marker = "// flet: end of dependencies {% endif %}"
    inject = (f"    {GRADLE_MARK}\n"
              "    implementation(fileTree(mapOf(\"dir\" to \"libs\", \"include\" to listOf(\"*.jar\"))))")
    if marker in text:
        text = text.replace(marker, marker + "\n" + inject, 1)
    else:
        m = re.search(r"dependencies\s*\{", text)
        if not m:
            text += f"\ndependencies {{\n{inject}\n}}\n"
        else:
            # append inside the (plain) dependencies block: before its last }
            at = text.rindex("}")
            text = text[:at] + inject + "\n" + text[at:]
    gradle.write_text(text, encoding="utf-8")
    return "gradle patched (libs fileTree)"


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
    libs_dst = android_dir / "app" / "libs"

    java_files = copy_tree(SRC / "java", java_dst)
    res_files = copy_tree(SRC / "res", res_dst)
    lib_files = copy_tree(SRC / "libs", libs_dst) if (SRC / "libs").is_dir() else []
    m_status = patch_manifest(manifest)
    g_status = patch_gradle(gradle)

    print(f"patch_android_widget: namespace={ns}")
    print(f"patch_android_widget: {len(java_files)} java files → {java_dst}")
    print(f"patch_android_widget: {len(res_files)} res files → {res_dst}")
    print(f"patch_android_widget: {len(lib_files)} lib jars → {libs_dst}")
    print(f"patch_android_widget: {m_status}")
    print(f"patch_android_widget: {g_status}")


if __name__ == "__main__":
    main()
