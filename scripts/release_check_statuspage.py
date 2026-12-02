"""Generate a sample status-page HTML from services.statuspage.generate_html,
validate its structure, save it to download/, and (if Playwright is installed)
render it to a PNG so we can eyeball the deployed result.
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.statuspage import generate_html  # noqa: E402

OUT_DIR = ROOT / "download"
OUT_DIR.mkdir(parents=True, exist_ok=True)

services = [
    ("Web (nginx)", "operational"),
    ("API (Django)", "operational"),
    ("Postgres", "degraded"),
    ("Mail (SMTP)", "operational"),
    ("MinIO object store", "down"),
]
html = generate_html("TAKVPS demo — service status", services, updated="2026-12-02 09:00")

# ---- structural validation ----
checks = {
    "has <title>": "<title>" in html,
    "has the h1 heading": "service status" in html.lower(),
    "lists all 5 services": all(name in html for name, _ in services),
    "shows 'down' state": "down" in html.lower(),
    "shows 'degraded' state": "degraded" in html.lower(),
    "shows 'operational' state": "operational" in html.lower(),
    "non-trivial size (>1KB)": len(html) > 1024,
}
for label, ok in checks.items():
    print(f"  [{'OK' if ok else 'FAIL'}] {label}")

html_path = OUT_DIR / "statuspage-sample.html"
html_path.write_text(html, encoding="utf-8")
print(f"saved: {html_path} ({len(html)} bytes)")

# ---- optional PNG render via Playwright (if available) ----
try:
    from playwright.sync_api import sync_playwright
except Exception as exc:  # noqa: BLE001
    print(f"(Playwright not available — skipping PNG render: {exc})")
    sys.exit(0 if all(checks.values()) else 1)

png = OUT_DIR / "statuspage-sample.png"
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 720, "height": 900})
        page.goto(html_path.as_uri())
        page.screenshot(path=str(png), full_page=True)
        browser.close()
    print(f"rendered: {png} ({png.stat().st_size} bytes)")
except Exception as exc:  # noqa: BLE001
    print(f"(Playwright render failed — HTML still valid: {exc})")

sys.exit(0 if all(checks.values()) else 1)
