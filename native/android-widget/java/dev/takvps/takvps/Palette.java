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
    /** Accent choices shown in the config screen (name res, hex). */
    static final int[][] ACCENTS = {
            {0xFF6EF535, 0xFF4ADE80, 0xFF86EFAC},   // green (brand default)
            {0xFF38BDF8, 0xFF0EA5E9, 0xFF7DD3FC},   // sky
            {0xFFA78BFA, 0xFF8B5CF6, 0xFFC4B5FD},   // violet
            {0xFFF472B6, 0xFFEC4899, 0xFFF9A8D4},   // pink
            {0xFFFBBF24, 0xFFF59E0B, 0xFFFDE68A},   // amber
            {0xFFF87171, 0xFFEF4444, 0xFFFCA5A5},   // rose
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
        return new Palette(WidgetPrefs.loadTheme(ctx, id), WidgetPrefs.loadAccent(ctx, id));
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
            case 2: return Color.parseColor("#6B7280");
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
            default: return Color.parseColor("#EF4444");
        }
    }

    /** Accent: [0] normal, [1] strong (buttons), [2] soft (chips). */
    int accent()      { return ACCENTS[accent][0]; }
    int accentStrong(){ return ACCENTS[accent][1]; }
    int accentSoft()  { return ACCENTS[accent][2]; }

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
