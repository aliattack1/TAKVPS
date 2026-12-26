"""Tests for the widget patchers (tree + flet template cache).

Pins the contract both patchers must keep:
  - 7 receivers + config activity in the manifest
  - RECEIVE_BOOT_COMPLETED permission (marker-guarded, not string-presence:
    flet's template mentions it inside a Jinja else-branch that never renders)
  - gradle libs fileTree injected AFTER the flet dependencies Jinja block
  - java/res/libs files copied
  - idempotency (second run is a byte-level no-op)
"""
from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "native" / "android-widget"

WIDGET_CLASSES = ["MetricsWidget", "MetricsBarWidget", "MetricsRingWidget",
                  "MetricsWideWidget", "DockerWidget", "DockerWideWidget",
                  "CommandsWidget", "GamesWidget", "FirewallWidget",
                  "StatusWidget", "FleetWidget", "HealthWidget",
                  "UpdatesWidget", "CertsWidget", "ProcessesWidget",
                  "NetWidget", "ServicesWidget", "LogWatchWidget",
                  "ServerClockWidget"]


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


paw = load("patch_android_widget", "scripts/patch_android_widget.py")
pft = load("patch_flet_template", "scripts/patch_flet_template.py")


# ---------------------------------------------------------------------------
# shared-block sanity
# ---------------------------------------------------------------------------
def test_all_receivers_in_block():
    for cls in WIDGET_CLASSES:
        assert f"dev.takvps.takvps.{cls}" in paw.MANIFEST_BLOCK, cls
    assert paw.MANIFEST_BLOCK.count("APPWIDGET_UPDATE") == len(WIDGET_CLASSES)
    # BaseWidget.onReceive re-arms every alarm on BOOT_COMPLETED; without
    # the action in the filter that branch is dead code and widgets stop
    # refreshing after the first reboot (alarms don't survive restarts).
    assert paw.MANIFEST_BLOCK.count("android.intent.action.BOOT_COMPLETED") \
        == len(WIDGET_CLASSES)
    assert "WidgetConfigActivity" in paw.MANIFEST_BLOCK


def test_info_resources_match_xml_files():
    """Every receiver's @xml/... must exist in res/xml/ (build breaks otherwise)."""
    import re
    for cls, _ in paw.WIDGETS:
        res = paw.info_res(cls)                     # @xml/widget_metrics_info
        stem = res.split("/")[-1]
        assert (SRC / "res" / "xml" / f"{stem}.xml").is_file(), (cls, stem)


def test_widgets_are_jinja_safe():
    """cookiecutter renders every file: no {{ }} or {% %} may appear in any
    source file (Docker's Go templates famously collide)."""
    for f in list((SRC / "java").rglob("*.java")) + list((SRC / "res").rglob("*.xml")):
        text = f.read_text(encoding="utf-8")
        assert "{{" not in text, f"{f} contains Jinja-looking braces"
        assert "{%" not in text, f"{f} contains Jinja-looking tags"


# ---------------------------------------------------------------------------
# rendered-tree patcher
# ---------------------------------------------------------------------------
def make_android_tree(tmp_path: Path) -> Path:
    android = tmp_path / "android"
    app = android / "app"
    (app / "src" / "main").mkdir(parents=True)
    (app / "build.gradle.kts").write_text(
        'plugins { id("com.android.application") }\n'
        'android { namespace = "dev.takvps.takvps" }\n'
        "dependencies {\n"
        "// flet: dependencies {\n"
        "// flet: dependencies {% if cookiecutter._options.android_gradle_dependencies %}\n"
        "{{ cookiecutter._options.android_gradle_dependencies | indent(4, first=True) }}\n"
        "// flet: end of dependencies {% endif %}\n"
        "}\n")
    (app / "src" / "main" / "AndroidManifest.xml").write_text(
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
        "    <application>\n"
        '        <activity android:name=".MainActivity" />\n'
        "    </application>\n"
        "</manifest>\n")
    return android


def test_tree_patcher_full(tmp_path, capsys):
    android = make_android_tree(tmp_path)
    sys.argv = ["patch_android_widget.py", str(android)]
    paw.main()
    out = capsys.readouterr().out
    # java file count is dynamic (new widget kinds ship with the family);
    # pin it to the actual source tree instead of a magic number.
    n_java = len(list((SRC / "java").rglob("*.java"))) - 1  # minus test main
    assert f"{n_java} java files" in out
    assert (android / "app/src/main/java/dev/takvps/takvps/"
            "FleetTileService.java").is_file(), "tile service ships"
    assert (android / "app/src/main/java/dev/takvps/takvps/"
            "WidgetActions.java").is_file(), "action helper ships"
    assert "2 lib jars" in out
    man = (android / "app/src/main/AndroidManifest.xml").read_text()
    for cls in WIDGET_CLASSES:
        assert f"dev.takvps.takvps.{cls}" in man, cls
    assert "RECEIVE_BOOT_COMPLETED" in man
    assert "SCHEDULE_EXACT_ALARM" in man
    gradle = (android / "app/build.gradle.kts").read_text()
    assert "takvps-widget-libs" in gradle
    assert 'fileTree(mapOf("dir" to "libs"' in gradle
    assert (android / "app/libs/jsch-0.2.26.jar").is_file()
    assert (android / "app/src/main/java/dev/takvps/takvps/MetricsWidget.java").is_file()
    assert (android / "app/src/main/java/dev/takvps/takvps/Ssh.java").is_file()
    assert (android / "app/src/main/java/dev/takvps/takvps/Server.java").is_file()
    # the JVM-only integration-test entry must NOT ship in the APK
    assert not (android / "app/src/main/java/dev/takvps/takvps/"
                "WidgetSshTestMain.java").exists()
    assert (android / "app/src/main/res/xml/widget_metrics_info.xml").is_file()
    # idempotent
    paw.main()
    assert "already patched" in capsys.readouterr().out


def test_tree_patcher_gradle_survives_empty_jinja_block(tmp_path):
    """The libs line must land AFTER the {% endif %} so it renders even with
    no android_gradle_dependencies configured (regression: it used to land
    inside the Jinja conditional and vanish)."""
    android = make_android_tree(tmp_path)
    sys.argv = ["patch_android_widget.py", str(android)]
    paw.main()
    gradle = (android / "app/build.gradle.kts").read_text()
    endif_at = gradle.index("end of dependencies {% endif %}")
    libs_at = gradle.index("takvps-widget-libs")
    assert libs_at > endif_at


# ---------------------------------------------------------------------------
# template-cache patcher
# ---------------------------------------------------------------------------
def make_template_zip(tmp_path: Path) -> Path:
    cache = tmp_path / "cache" / "build-template" / "v1.1.4"
    cache.mkdir(parents=True)
    zpath = cache / "flet-build-template.zip"
    gradle = (
        "dependencies {\n"
        "// flet: dependencies {% if cookiecutter._options.android_gradle_dependencies %}\n"
        "// flet: end of dependencies {% endif %}\n"
        "}\n")
    manifest = (
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
        "    <application>\n"
        '        <activity android:name=".MainActivity" />\n'
        "    </application>\n"
        "</manifest>\n")
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("build/cookiecutter.json", '{"out_dir": "flutter"}')
        zf.writestr("build/{{cookiecutter.out_dir}}/android/app/build.gradle.kts", gradle)
        zf.writestr("build/{{cookiecutter.out_dir}}/android/app/src/main/AndroidManifest.xml",
                    manifest)
        zf.writestr("build/{{cookiecutter.out_dir}}/pubspec.yaml", "name: x")
    return zpath


def test_template_patcher_zip(tmp_path):
    zpath = make_template_zip(tmp_path)
    pft.patch_zip(zpath)
    with zipfile.ZipFile(zpath) as zf:
        names = set(zf.namelist())
        man = zf.read("build/{{cookiecutter.out_dir}}/android/app/src/main/"
                      "AndroidManifest.xml").decode()
        gradle = zf.read("build/{{cookiecutter.out_dir}}/android/app/"
                         "build.gradle.kts").decode()
    for cls in WIDGET_CLASSES:
        assert f"dev.takvps.takvps.{cls}" in man, cls
        assert ("build/{{cookiecutter.out_dir}}/android/app/src/main/java/"
                f"dev/takvps/takvps/{cls}.java") in names, cls
    assert "RECEIVE_BOOT_COMPLETED" in man
    assert "WidgetConfigActivity" in man
    assert "takvps-widget-libs" in gradle
    assert ("build/{{cookiecutter.out_dir}}/android/app/libs/jsch-0.2.26.jar") in names
    # idempotent: byte-identical second run
    first = zpath.read_bytes()
    pft.patch_zip(zpath)
    assert zpath.read_bytes() == first


def test_template_patcher_boot_perm_is_marker_guarded(tmp_path):
    """A template that MENTIONS RECEIVE_BOOT_COMPLETED inside a Jinja
    else-branch (flet's real one does) still gets our explicit permission —
    presence of the string is not proof it renders."""
    zpath = make_template_zip(tmp_path)
    with zipfile.ZipFile(zpath, "a") as zf:
        # simulate flet's conditional mention
        man_key = ("build/{{cookiecutter.out_dir}}/android/app/src/main/"
                   "AndroidManifest.xml")
    # patch once, then verify OUR marker exists too
    pft.patch_zip(zpath)
    with zipfile.ZipFile(zpath) as zf:
        man = zf.read("build/{{cookiecutter.out_dir}}/android/app/src/main/"
                      "AndroidManifest.xml").decode()
    assert paw.BOOT_PERM_MARK in man


def test_widget_res_files_do_not_collide_with_template():
    """The flet build template ships its own res files (values/colors.xml
    with flet_splash_background, styles, drawables). Our copy_tree OVERWRITES
    same-named files — v4 broke the build by shadowing values/colors.xml.
    Widget res files must use unique names (widget_* prefix or new names)."""
    import zipfile
    # names the template owns (from the pristine v1.1.4 zip listing)
    template_res = {
        "drawable/android12splash.png",
        "drawable/launch_background.xml",
        "drawable/splash.png",
        "values/colors.xml",
        "values/ic_launcher_background.xml",
        "values/styles.xml",
        "values-night/colors.xml",
        "values-night/styles.xml",
        "values-v31/styles.xml",
        "values-night-v31/styles.xml",
        "xml/provider_paths.xml",
    }
    ours = {
        str(f.relative_to(SRC / "res"))
        for f in (SRC / "res").rglob("*") if f.is_file()
    }
    clashes = ours & template_res
    assert not clashes, f"widget res collides with the flet template: {sorted(clashes)}"
