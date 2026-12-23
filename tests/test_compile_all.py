import ast
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _tracked_pys():
    out = subprocess.run(
        ["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [ROOT / p for p in out.splitlines() if p.strip()]


class CompileAllTests(unittest.TestCase):
    """Parse every tracked .py file, not just the ones tests import.

    Guards against the b16c4fc failure mode: services/demo_server.py shipped
    with a broken string literal, 1013 tests stayed green (nothing imports
    that module), and only CI's serious_python packaging step caught it -
    after a 5-minute Gradle build. This test fails in seconds instead, on
    every matrix interpreter (3.10/3.11/3.12), which also catches
    version-specific syntax (e.g. PEP 701 nested f-string quotes, fine on
    3.12, SyntaxError on 3.11).
    """

    def test_every_tracked_py_file_parses(self):
        files = _tracked_pys()
        self.assertGreater(len(files), 100, "suspiciously few tracked .py files found")
        bad = []
        for path in files:
            try:
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except SyntaxError as e:
                bad.append(f"{path.relative_to(ROOT)}:{e.lineno}: {e.msg}")
            except (OSError, UnicodeDecodeError) as e:
                bad.append(f"{path.relative_to(ROOT)}: {e}")
        self.assertEqual(bad, [], f"{len(bad)} file(s) failed to parse:\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
