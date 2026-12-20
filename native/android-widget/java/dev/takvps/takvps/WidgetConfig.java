package dev.takvps.takvps;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * Per-widget settings. One SharedPreferences file, keys prefixed by appWidgetId:
 *   server_<id>   — id of the server (into the exported server list) to poll
 *   interval_<id> — refresh seconds (15/30/60/300; 0 = manual/tap only)
 *   items_<id>    — comma-separated item ids the widget shows (snippets for
 *                   the Commands widget, game unit names for the Games widget)
 *
 * The server NEVER stores a URL anymore — the widget talks SSH directly to
 * the host, exactly like the app does.
 */
final class WidgetConfig {
    private static final String PREFS = "takvps_widget";

    private WidgetConfig() {
    }

    static SharedPreferences prefs(Context ctx) {
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static void saveServer(Context ctx, int appWidgetId, String serverId) {
        prefs(ctx).edit().putString(key("server", appWidgetId), serverId).commit();
    }

    static String loadServer(Context ctx, int appWidgetId) {
        return prefs(ctx).getString(key("server", appWidgetId), null);
    }

    static void saveInterval(Context ctx, int appWidgetId, int seconds) {
        prefs(ctx).edit().putInt(key("interval", appWidgetId), seconds).commit();
    }

    /** Refresh interval in seconds; default 60. 0 = manual (tap) only. */
    static int loadInterval(Context ctx, int appWidgetId) {
        return prefs(ctx).getInt(key("interval", appWidgetId), 60);
    }

    static void saveItems(Context ctx, int appWidgetId, String csv) {
        prefs(ctx).edit().putString(key("items", appWidgetId), csv).commit();
    }

    /** Selected item ids (CSV); empty = all items. */
    static String loadItems(Context ctx, int appWidgetId) {
        return prefs(ctx).getString(key("items", appWidgetId), "");
    }

    static void clear(Context ctx, int appWidgetId) {
        SharedPreferences.Editor e = prefs(ctx).edit();
        for (String k : prefs(ctx).getAll().keySet()) {
            if (k.endsWith("_" + appWidgetId)) {
                e.remove(k);
            }
        }
        e.commit();
    }

    private static String key(String what, int appWidgetId) {
        return what + "_" + appWidgetId;
    }
}
