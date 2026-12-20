"""One-off local check: patch the REAL flet 1.1.4 template zip and render it
with cookiecutter using a realistic extra_context, then assert the widget
family survives. Not part of the suite (needs network); run manually:
    python scripts/check_template_render_e2e.py
"""
import sys
import zipfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

from patch_flet_template import find_template_zip, patch_zip  # noqa: E402

WIDGET_CLASSES = ["MetricsWidget", "MetricsBarWidget", "MetricsRingWidget",
                  "MetricsWideWidget", "DockerWidget", "DockerWideWidget",
                  "CommandsWidget", "GamesWidget", "FirewallWidget",
                  "StatusWidget", "FleetWidget", "HealthWidget",
                  "UpdatesWidget", "CertsWidget", "ProcessesWidget",
                  "NetWidget", "ServicesWidget", "LogWatchWidget",
                  "ServerClockWidget"]


def main() -> int:
    z = find_template_zip()
    print("template:", z)
    patch_zip(z)

    from cookiecutter.main import cookiecutter
    with tempfile.TemporaryDirectory() as td:
        tpl = Path(td) / "tpl"
        tpl.mkdir()
        with zipfile.ZipFile(z) as zf:
            zf.extractall(tpl)
        out = Path(td) / "rendered"
        out.mkdir()
        from collections import OrderedDict
        # Reproduce get_android_proguard_rules() from flet-cli 1.1.4: its
        # two default keep lines + [tool.flet.android].proguard_rules from
        # pyproject.toml (what the real `flet build apk` passes here).
        import tomllib
        _rules = tomllib.loads((REPO / "pyproject.toml").read_text())["tool"]["flet"]["android"]["proguard_rules"]
        _pg_rules = ["-keep class com.flet.serious_python_android.** { *; }",
                     "-keepnames class * { *; }"] + list(_rules)
        opts = OrderedDict([
            ("android_activity", {"intent_filters": []}),
            ("android_application_attributes", {}),
            ("android_compile_options", {}),
            ("android_excluded_abis", []),
            ("android_features", {}),
            ("android_gradle_dependencies", []),
            ("android_gradle_properties", {}),
            ("android_legacy_packaging", False),
            ("android_meta_data", {}),
            ("android_permissions", {}),
            ("android_proguard_rules", _pg_rules),
            ("android_providers", {}),
            ("android_queries", {"packages": [], "intents": [], "providers": []}),
            ("android_receivers", {}),
            ("android_services", {}),
            ("android_signing", True),
            ("config_platform", ""),
            ("deep_linking", {"scheme": None, "host": None}),
            ("impeller", False),
            ("info_plist", {}),
            ("ios_entitlements", {}),
            ("ios_export_options", {}),
            ("macos_entitlements", {}),
            ("target_arch", ""),
        ])
        cookiecutter(
            template=str(tpl / "build"),
            no_input=True,
            overwrite_if_exists=True,
            output_dir=str(out),
            extra_context={
                "out_dir": "flutter",
                "project_name": "takvps",
                "project_name_slug": "takvps",
                "bundle_id": "dev.takvps.takvps",
                "org_name": "dev.takvps",
                "package_name": "takvps",
                "sep": "/",
                "python_module_name": "main",
                "product_name": "TAKVPS",
                "flutter": {"dependencies": {}},
                "boot_screen": {"name": "", "options_b64": ""},
                "_options": opts,
                "_pyproject": {"project": {"name": "takvps"}},
            },
        )
        rendered = out / "flutter"
        man = (rendered / "android/app/src/main/AndroidManifest.xml").read_text()
        for cls in WIDGET_CLASSES:
            assert f"dev.takvps.takvps.{cls}" in man, f"{cls} receiver missing!"
        assert "WidgetConfigActivity" in man, "config activity missing!"
        assert "RECEIVE_BOOT_COMPLETED" in man, "boot permission missing!"
        assert man.count("APPWIDGET_UPDATE") == 19, man.count("APPWIDGET_UPDATE")
        assert "{%" not in man and "{{" not in man, "unrendered Jinja left!"
        # all 7 java files + resources + jars land in the rendered tree
        for cls in WIDGET_CLASSES:
            assert (rendered / f"android/app/src/main/java/dev/takvps/takvps/{cls}.java").is_file(), cls
        for res in ("widget_metrics_info", "widget_status_info", "widget_docker_info",
                    "widget_fleet_info", "widget_health_info", "widget_updates_info",
                    "widget_certs_info", "widget_processes_info", "widget_net_info",
                    "widget_services_info", "widget_log_watch_info",
                    "widget_server_clock_info", "widget_metrics_ring_info",
                    "widget_metrics_wide_info", "widget_docker_wide_info"):
            assert (rendered / f"android/app/src/main/res/xml/{res}.xml").is_file(), res
        assert (rendered / "android/app/src/main/res/layout/widget_metrics.xml").is_file()
        assert (rendered / "android/app/libs/jsch-0.2.26.jar").is_file(), "jsch jar missing!"
        # gradle carries the libs fileTree
        gradle = (rendered / "android/app/build.gradle.kts").read_text()
        assert "takvps-widget-libs" in gradle and "libs" in gradle
        # proguard keep rules render through (v2.2: without them R8 strips
        # JSch's reflection-loaded crypto → ClassNotFoundException
        # com.jcraft.jsch.jce.Random in every widget on release builds)
        import tomllib
        rules = tomllib.loads((REPO / "pyproject.toml").read_text())["tool"]["flet"]["android"]["proguard_rules"]
        assert (rendered / "android/app/proguard-rules.pro").is_file(), "proguard-rules.pro missing!"
        pg = (rendered / "android/app/proguard-rules.pro").read_text()
        for rule in rules:
            assert rule in pg, f"proguard rule missing from rendered file: {rule}"
        assert "-keepnames class * { *; }" in pg, "flet defaults should precede our rules"
        print("E2E OK: real template renders with all 7 widgets intact")
    return 0


if __name__ == "__main__":
    sys.exit(main())
