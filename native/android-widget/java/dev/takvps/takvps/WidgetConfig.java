package dev.takvps.takvps;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * Per-widget URL storage. One SharedPreferences file; key = appWidgetId.
 * The URL contains the unguessable token deployed by the app (see
 * services/widget_endpoint.py) — stored only on the device, never logged.
 */
final class WidgetConfig {
    private static final String PREFS = "takvps_widget";

    private WidgetConfig() {
    }

    static SharedPreferences prefs(Context ctx) {
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static void saveUrl(Context ctx, int appWidgetId, String url) {
        prefs(ctx).edit().putString(key(appWidgetId), url).commit();
    }

    static String loadUrl(Context ctx, int appWidgetId) {
        return prefs(ctx).getString(key(appWidgetId), null);
    }

    static void clear(Context ctx, int appWidgetId) {
        prefs(ctx).edit().remove(key(appWidgetId)).commit();
    }

    private static String key(int appWidgetId) {
        return "url_" + appWidgetId;
    }
}
