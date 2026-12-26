"""CI guard: the widget family must stay free of UI defects.

Runs the mechanical UI audit (scripts/widget_ui_audit.py) — RemoteViews
view whitelist, layout budgets at 3 sizes (ellipsis/overflow/collision/
bounds), WCAG contrast for every theme × accent, preview parity, info-XML
sizing, Java<->layout id cross-check, RTL safety, string parity — and fails
on any ERROR. Introduced with the v6 UI wave that took the family from 114
errors to 0.

The full sweep renders 19 widgets × 4 themes × 3 scenarios × 3 sizes; the
test narrows to the dark theme + ok scenario (fast) while every structural
check runs in full. Run the whole thing locally:
    python3 scripts/widget_ui_audit.py
"""
import sys
import unittest
from pathlib import Path

try:
    import PIL  # noqa: F401
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


@unittest.skipUnless(HAVE_PIL, "Pillow not installed (pip install Pillow)")
class WidgetUiAuditTests(unittest.TestCase):
    def test_zero_ui_errors(self):
        import widget_ui_audit as audit
        audit.ERRORS.clear()
        audit.WARNINGS.clear()
        audit.check_whitelist()
        audit.check_renders(themes=["dark"], scenarios=["ok"])
        audit.check_contrast()
        audit.check_parity()
        audit.check_info()
        audit.check_java_ids()
        audit.check_misc()
        self.assertEqual(
            audit.ERRORS, [],
            "widget UI regressions:\n" + "\n".join(audit.ERRORS[:25]))


if __name__ == "__main__":
    unittest.main()
