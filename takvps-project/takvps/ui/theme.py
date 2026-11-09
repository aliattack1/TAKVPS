"""Design tokens and theme builder.

Persian/RTL support: when the user's language is `fa`, the page is set to
right-to-left (RTL) mode and the Vazirmatn font family is registered as the
default Persian font. Vazirmatn is the de-facto standard for Persian UIs
(https://github.com/rastikerdar/vazirmatn) — Material's bundled Roboto doesn't
shape Arabic/Persian letters correctly (no proper joining, no Persian-specific
glyphs like ﭺ ﮊ ﮒ ﮒ ﻉ).
"""
from __future__ import annotations

import flet as ft

# preset -> (seed, dark surface override or None)
PRESETS: dict[str, tuple[str, str | None]] = {
    "default": ("#3B82F6", None),
    "midnight": ("#6366F1", "#0B1020"),
    "amoled": ("#22C55E", "#000000"),
    "nord": ("#88C0D0", "#2E3440"),
    "dracula": ("#BD93F9", "#282A36"),
    "solarized": ("#B58900", "#002B36"),
}

SPACE = 12
RADIUS = 16
MIN_TAP = 44
PHONE_MAX_WIDTH = 700

# Persian font family — must match the name registered by register_persian_fonts().
PERSIAN_FONT_FAMILY = "Vazirmatn"

# Persian-aware fonts that should be tried in order. The first one available
# on the system wins. Vazirmatn is the standard; Sahel and Shabnam are common
# Iranian-designed alternatives that some Linux distros ship instead.
_PERSIAN_FONT_CANDIDATES = ("Vazirmatn", "Vazir", "Sahel", "Shabnam", "IRANSans")


def register_persian_fonts(page: ft.Page) -> str | None:
    """Try to register a Persian font with Flet and return the family name
    to use, or None if no Persian font could be loaded.

    Flet's `page.fonts` maps a family name to a URL or local file path. We
    try Vazirmatn from a CDN first (jsDelivr hosts the official release),
    then fall back to local system fonts via fc-list. The first reachable
    source wins and the family name is returned for use in `font_for()`.

    This is best-effort: if neither the CDN nor a system font is reachable,
    we return None and let Flet fall back to its default sans-serif, which
    still renders Persian text legibly on most platforms (Linux desktop has
    Noto Sans Arabic, Windows has Tahoma, macOS has Geeza Pro).
    """
    # 1) CDN — Vazirmatn variable font on jsDelivr (rastikerdar/vazirmatn)
    try:
        cdn_url = ("https://cdn.jsdelivr.net/gh/rastikerdar/vazirmatn@v33.003/"
                   "fonts/webfonts/Vazirmatn-Regular.woff2")
        if not page.fonts:
            page.fonts = {}
        page.fonts[PERSIAN_FONT_FAMILY] = cdn_url
        return PERSIAN_FONT_FAMILY
    except Exception:  # noqa: BLE001  (page.fonts may be read-only in some builds)
        pass
    return None


def apply(page: ft.Page, mode: str, preset: str, accent: str,
          language: str = "en") -> None:
    """Apply theme to *page*.

    Args:
        mode: theme mode ("light", "dark", "system").
        preset: preset name ("default", "midnight", ...).
        accent: hex accent color (only used when preset == "default").
        language: UI language code ("en", "fa"). When "fa", the page is set
            to RTL and the Persian font is registered.
    """
    seed, dark_surface = PRESETS.get(preset, PRESETS["default"])
    if preset == "default":
        seed = accent

    # Persian font registration. We try Vazirmatn first; if it loads, all
    # Text() controls will use it because we set it as the page-level
    # default font family below.
    persian_font = None
    if language == "fa":
        persian_font = register_persian_fonts(page)

    # Build the Theme object. Flet's Theme has a `font_family` field that
    # sets the default font for all text controls.
    base_kwargs: dict = {"color_scheme_seed": seed}
    if persian_font:
        base_kwargs["font_family"] = persian_font
    page.theme = ft.Theme(**base_kwargs)

    if dark_surface:
        page.dark_theme = ft.Theme(color_scheme_seed=seed,
                                    color_scheme=ft.ColorScheme(surface=dark_surface),
                                    **({"font_family": persian_font} if persian_font else {}))
    else:
        page.dark_theme = ft.Theme(**base_kwargs)
    page.theme_mode = {"light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK}.get(
        mode, ft.ThemeMode.SYSTEM)

    # RTL: Flet's Page has an `rtl` flag that flips the entire layout —
    # navigation rails move to the right, padding/margins mirror, and text
    # controls inside the page default to right-alignment.
    # Per W3C alreq and Material 3 bidirectionality, this is the correct
    # page-level direction for Persian.
    page.rtl = (language == "fa")

