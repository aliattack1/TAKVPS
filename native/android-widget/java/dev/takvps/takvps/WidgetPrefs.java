package dev.takvps.takvps;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * Personalization: per-widget theme, accent color and display options,
 * stored beside WidgetConfig in the same prefs file.
 *
 * Theme values: "dark" (default, the classic look), "light", "system"
 * (follows the launcher's night mode via RemoteViews.onLightBackground?
 * Not exposed pre-API 31; "system" is resolved at render time from
 * Ui.isNight(ctx) and stored as the effective theme instead).
 */
final class WidgetPrefs {
    static final String[] THEMES = {"dark", "light", "amoled", "midnight", "system"};
    static final int DEFAULT_THEME = 0;             // dark
    static final int THEME_SYSTEM = 4;

    private WidgetPrefs() {
    }

    static void saveTheme(Context ctx, int id, int themeIdx) {
        WidgetConfig.prefs(ctx).edit().putInt(k("theme", id), themeIdx).commit();
    }

    static int loadTheme(Context ctx, int id) {
        int t = WidgetConfig.prefs(ctx).getInt(k("theme", id), DEFAULT_THEME);
        return t >= 0 && t < THEMES.length ? t : DEFAULT_THEME;
    }

    static void saveAccent(Context ctx, int id, int accentIdx) {
        WidgetConfig.prefs(ctx).edit().putInt(k("accent", id), accentIdx).commit();
    }

    static int loadAccent(Context ctx, int id) {
        int a = WidgetConfig.prefs(ctx).getInt(k("accent", id), 0);
        return a >= 0 && a < Palette.ACCENTS.length ? a : 0;
    }

    /** Compact mode: smaller text + tighter spacing (for resized widgets). */
    static void saveCompact(Context ctx, int id, boolean on) {
        WidgetConfig.prefs(ctx).edit().putBoolean(k("compact", id), on).commit();
    }

    static boolean loadCompact(Context ctx, int id) {
        return WidgetConfig.prefs(ctx).getBoolean(k("compact", id), false);
    }

    /** Free-form per-type option, e.g. log path / ping target / kill toggle. */
    static void saveExtra(Context ctx, int id, String key, String value) {
        WidgetConfig.prefs(ctx).edit().putString(k(key, id), value).commit();
    }

    static String loadExtra(Context ctx, int id, String key, String def) {
        return WidgetConfig.prefs(ctx).getString(k(key, id), def);
    }

    static boolean loadExtraBool(Context ctx, int id, String key, boolean def) {
        return WidgetConfig.prefs(ctx).getBoolean(k(key, id), def);
    }

    static void saveExtraBool(Context ctx, int id, String key, boolean v) {
        WidgetConfig.prefs(ctx).edit().putBoolean(k(key, id), v).commit();
    }

    private static String k(String what, int id) {
        return what + "_" + id;
    }
}
