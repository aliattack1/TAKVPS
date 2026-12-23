"""Syntax sweep: ast-parse every tracked .py file.

Motivation: commit b16c4fc shipped services/demo_server.py with a broken
string literal that NOTHING caught locally - the test suite never imports
that module, so 1013 tests stayed green while the file was unparseable.
CI only failed when serious_python compiled it during packaging.

This is the sweep half; tests/test_compile_all.py is the permanent guard.
Run:  python3 scripts/syntax_sweep.py
"""
import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tracked_pys() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [ROOT / p for p in out.splitlines() if p.strip()]


def main() -> int:
    bad = 0
    for path in tracked_pys():
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as e:
            bad += 1
            print(f"SYNTAX ERROR: {path.relative_to(ROOT)}:{e.lineno}: {e.msg}")
        except (OSError, UnicodeDecodeError) as e:
            bad += 1
            print(f"UNREADABLE: {path.relative_to(ROOT)}: {e}")
    total = len(tracked_pys())
    print(f"{'FAIL' if bad else 'OK'}: {total - bad}/{total} tracked .py files parse cleanly")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
