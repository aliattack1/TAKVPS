package dev.takvps.takvps;

import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Color;

/**
 * Theme palette for the widget family. Four background themes × six accent
 * colors; text/status colors adapt per theme so every combination stays
 * readable. Mirrors the app's ui/theme.py mood.
 *
 * RemoteViews can't swap drawables by theme at inflate time, so providers
 * call {@link #applyBg} to set the background color/intensity at render
 * time via setInt(R.id.widget_root, "setBackgroundResource"/color filter).
 * Rounded corners need a shape drawable per theme — we generate them as
 * static colors instead: setInt on setBackgroundColor loses the radius, so
 * the layouts reference a @null background and providers set a drawable
 * res id (widget_bg_dark/light/amoled/midnight) — the cleanest RemoteViews
 * way to keep corners.
 */
final class Palette {
    /** Accent choices shown in the config screen (name res, hex).
     *  Columns: [0] vivid (dark-theme text+bars), [1] strong (decor bars),
     *  [2] soft (chips on dark), [3] deep (LIGHT-theme text: M3 tone-40
     *  family, all ≥4.5:1 on #F7F9FC — cycle-1 WCAG audit). */
    static final int[][] ACCENTS = {
            // vivid          strong         soft          deep(light text)
            {0xFF6EF535, 0xFF4ADE80, 0xFF86EFAC, 0xFF2E7D32},   // green
            {0xFF38BDF8, 0xFF0EA5E9, 0xFF7DD3FC, 0xFF0369A1},   // sky
            {0xFFA78BFA, 0xFF8B5CF6, 0xFFC4B5FD, 0xFF6D28D9},   // violet
            {0xFFF472B6, 0xFFEC4899, 0xFFF9A8D4, 0xFFBE185D},   // pink
            {0xFFFBBF24, 0xFFF59E0B, 0xFFFDE68A, 0xFFB45309},   // amber
            {0xFFF87171, 0xFFEF4444, 0xFFFCA5A5, 0xFFB91C1C},   // rose
    };

    private final int theme;        // index into WidgetPrefs.THEMES
    private final int accent;       // index into ACCENTS

    static final Palette DARK = new Palette(0, 0);
    static final Palette LIGHT = new Palette(1, 0);

    Palette(int themeIdx, int accentIdx) {
        this.theme = themeIdx;
        this.accent = accentIdx;
    }

    static Palette of(Context ctx, int id) {
        int stored = WidgetPrefs.loadTheme(ctx, id);
        // v5 (#2): "system" resolves to dark or light from the launcher's
        // night mode AT RENDER TIME — the resolution the stub promised.
        // A11- has no day/night launcher concept, falls back to dark.
        int themeIdx = stored == WidgetPrefs.THEME_SYSTEM
                ? (isNight(ctx) ? 0 : 1) : stored;
        return new Palette(themeIdx, WidgetPrefs.loadAccent(ctx, id));
    }

    /** Effective theme AFTER system resolution (never "system" itself). */
    static int effective(Context ctx, int storedIdx) {
        return storedIdx == WidgetPrefs.THEME_SYSTEM ? (isNight(ctx) ? 0 : 1) : storedIdx;
    }

    // ---- background resources (one rounded shape per theme) ----
    int bgRes() {
        switch (theme) {
            case 1: return R.drawable.widget_bg_light;
            case 2: return R.drawable.widget_bg_amoled;
            case 3: return R.drawable.widget_bg_midnight;
            default: return R.drawable.widget_bg;
        }
    }

    // ---- text colors ----
    int text() {
        switch (theme) {
            case 1: return Color.parseColor("#1F2937");
            default: return Color.parseColor("#E5E7EB");
        }
    }

    int muted() {
        switch (theme) {
            case 1: return Color.parseColor("#6B7280");
            // amoled used #6B7280 (4.34:1 on pure black — under WCAG 1.4.3's
            // 4.5:1 for the 11-12sp meta text); #9CA3AF clears ~7:1 like dark.
            default: return Color.parseColor("#9CA3AF");
        }
    }

    // ---- semantic colors (kept vivid on all backgrounds) ----
    int ok() {
        switch (theme) {
            case 1: return Color.parseColor("#15803D");
            default: return Color.parseColor("#22C55E");
        }
    }

    int warn() {
        switch (theme) {
            case 1: return Color.parseColor("#B45309");
            default: return Color.parseColor("#F59E0B");
        }
    }

    int crit() {
        switch (theme) {
            case 1: return Color.parseColor("#B91C1C");
            // #F87171 not #EF4444: crit doubles as ERROR TEXT (23 sites);
            // #EF4444 was 4.36:1 on the default bg — under WCAG 1.4.3's 4.5.
            // The lighter tone-80 red clears 5.9:1 (dark), 7.6:1 (amoled),
            // 6.8:1 (midnight) and still reads unmistakably as an error.
            default: return Color.parseColor("#F87171");
        }
    }

    /** Accent: [0] normal, [1] strong (buttons), [2] soft (chips).
     *  M3 40/80 rule (research cycle 1): on LIGHT themes the vivid tone-80
     *  accent (e.g. #6EF535 on white) is ~1.4:1 — decoration only. Text and
     *  icons that carry meaning use accentText(); bars/decor use accent(). */
    int accent()      { return ACCENTS[accent][0]; }
    int accentStrong(){ return ACCENTS[accent][1]; }
    int accentSoft()  { return ACCENTS[accent][2]; }

    /** Accent for MEANINGFUL graphics (sparklines, data lines) — WCAG 1.4.11
     *  non-text contrast 3:1. The vivid tone-80 accents are 1.35-2.6:1 on the
     *  light surface (near-invisible lines), so light themes use the deep
     *  tone-40 pair; dark themes keep the strong tone-60 for line weight. */
    int accentLine() {
        switch (theme) {
            case 1: return ACCENTS[accent][3];   // deep
            default: return ACCENTS[accent][1];  // strong
        }
    }

    /** WCAG-safe accent for TEXT/ICON tinting: deep tone-40 on light
     *  themes (≥4.5:1 on the light surface), vivid tone-80 on dark. */
    int accentText() {
        switch (theme) {
            case 1: return ACCENTS[accent][3];   // deep
            default: return ACCENTS[accent][0];  // vivid
        }
    }

    /** Progress-bar track color for this theme. */
    int track() {
        switch (theme) {
            case 1: return Color.parseColor("#E5E7EB");
            case 2: return Color.parseColor("#1F2937");
            default: return Color.parseColor("#374151");
        }
    }

    /** Server color, or the accent when the profile has none. */
    int serverColor(Server s) {
        if (s != null && s.color != null && s.color.startsWith("#") && s.color.length() == 7) {
            try {
                return Color.parseColor(s.color);
            } catch (IllegalArgumentException ignored) {
            }
        }
        return accent();
    }

    /** System dark-mode detection (for future "system" theme). */
    static boolean isNight(Context ctx) {
        int flags = ctx.getResources().getConfiguration().uiMode
                & Configuration.UI_MODE_NIGHT_MASK;
        return flags == Configuration.UI_MODE_NIGHT_YES;
    }

    /** Apply the themed background to the widget root. */
    void applyBg(android.widget.RemoteViews v) {
        v.setInt(R.id.widget_root, "setBackgroundResource", bgRes());
    }
}
