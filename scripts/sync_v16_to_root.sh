#!/usr/bin/env bash
# Sync the v1.6.0 work from the nested duplicate (takvps-project/takvps/)
# into the ROOT app that the CI workflow actually builds, then remove the
# duplicate and stop committing __pycache__ noise.
#
# Root cause: all v1.6.0 edits landed in takvps-project/takvps/ (a full
# duplicate of the app), but .github/workflows/android-apk.yml runs
# `flet build apk` from the repo root, which has its OWN (v1.5.0) copy.
# The APK therefore never included the new tools.
set -euo pipefail

ROOT="/home/z/my-project"
NESTED="$ROOT/takvps-project/takvps"

echo "==> 1. Copying 10 new source files: nested -> root"
for f in \
  services/game_servers.py \
  services/selfhosted.py \
  services/mail_server.py \
  services/static_sites.py \
  services/service_installer.py \
  ui/components/installer_wizard.py \
  ui/pages/game_servers.py \
  ui/pages/selfhosted.py \
  ui/pages/mail.py \
  ui/pages/static_sites.py ; do
  mkdir -p "$ROOT/$(dirname "$f")"
  cp "$NESTED/$f" "$ROOT/$f"
  echo "   copied $f"
done

echo "==> 2. Copying test file"
cp "$NESTED/tests/test_service_installer.py" "$ROOT/tests/test_service_installer.py"
echo "   copied tests/test_service_installer.py"

echo "==> 3. Overwriting 4 modified shared files with nested versions"
# Verified safe: main.py & runner.py are byte-identical between root and
# nested, and the only diffs in these 4 files are the v1.6.0 additions.
for f in ui/shell.py ui/pages/tools.py ui/page_help.py services/i18n.py ; do
  cp "$NESTED/$f" "$ROOT/$f"
  echo "   synced $f"
done

echo "==> 4. Bumping root pyproject.toml version 1.5.0 -> 1.6.0"
sed -i 's/^version = "1.5.0"/version = "1.6.0"/' "$ROOT/pyproject.toml"
grep '^version' "$ROOT/pyproject.toml"

echo "==> 5. Removing the nested duplicate (nothing references it)"
rm -rf "$ROOT/takvps-project"
echo "   removed takvps-project/"

echo "==> 6. Adding __pycache__ / *.pyc to .gitignore"
if ! grep -q '__pycache__' "$ROOT/.gitignore" 2>/dev/null; then
  printf '__pycache__/\n*.pyc\n*.pyo\n' >> "$ROOT/.gitignore"
fi
cat "$ROOT/.gitignore"

echo "==> DONE. Run tests next: cd $ROOT && python -m pytest tests/ -q"
