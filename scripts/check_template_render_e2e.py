"""One-off local check: patch the REAL flet 1.1.4 template zip and render it
with cookiecutter using a realistic extra_context, then assert the widget
survives. Not part of the suite (needs network); run manually:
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

URL = "https://github.com/flet-dev/flet/releases/download/v1.1.4/flet-build-template.zip"


def main() -> int:
    # Ensure the real template is in the cache.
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
        # Realistic extra_context (subset of flet's template_data keys).
        # Realistic extra_context: cookiecutter.json defaults + the _options
        # keys flet passes (every key the template dereferences, with the
        # same shapes flet's normalize_* functions produce).
        from collections import OrderedDict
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
            ("android_proguard_rules", ""),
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
        assert "dev.takvps.takvps.WidgetProvider" in man, "receiver missing!"
        assert "android.appwidget.provider" in man, "meta-data missing!"
        assert "WidgetConfigActivity" in man, "config activity missing!"
        j = rendered / "android/app/src/main/java/dev/takvps/takvps/WidgetProvider.java"
        assert j.is_file(), "java file missing!"
        r = rendered / "android/app/src/main/res/xml/widget_info.xml"
        assert r.is_file(), "res file missing!"
        # The template's own Jinja blocks must still render to valid XML:
        assert "{%" not in man and "{{" not in man, "unrendered Jinja left!"
        print("E2E OK: real template renders with the widget intact")
    return 0


if __name__ == "__main__":
    sys.exit(main())
