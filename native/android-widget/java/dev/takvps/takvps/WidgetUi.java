package dev.takvps.takvps;

import android.content.Context;
import android.graphics.Color;
import android.widget.RemoteViews;

/**
 * Pure-ish UI binding for the widget: one place that maps (url, data, error)
 * → RemoteViews. Separated from WidgetProvider so the layout logic is testable
 * without a running AppWidgetManager, and so the provider stays small.
 *
 * Colors mirror the app's theme tokens (ui/theme.py): neon green #6ef535 is
 * the brand accent, with ok/warn/crit states like the Health page.
 */
final class WidgetUi {
    static final int COLOR_BG = Color.parseColor("#111827");       // dark surface
    static final int COLOR_TEXT = Color.parseColor("#e5e7eb");     // on-surface
    static final int COLOR_MUTED = Color.parseColor("#9ca3af");    // on-surface-variant
    static final int COLOR_OK = Color.parseColor("#22c55e");
    static final int COLOR_WARN = Color.parseColor("#f59e0b");
    static final int COLOR_CRIT = Color.parseColor("#ef4444");
    static final int COLOR_ACCENT = Color.parseColor("#6ef535");   // brand neon green
    static final int COLOR_ERROR = Color.parseColor("#ef4444");

    /** One fetched endpoint state (all fields nullable). */
    static final class Data {
        Integer score;
        Integer mem;
        Integer disk;
        Integer load;
    }

    private WidgetUi() {
    }

    /**
     * Build the RemoteViews for one widget instance.
     *
     * @param data   fetched JSON values, or null (before first fetch / no data)
     * @param err    short error tag ("http 500", "timeout"…), or null
     * @param status transient status override ("refreshing" pre-fetch)
     */
    static RemoteViews bind(Context ctx, String url, Data data, Integer scoreOverride,
                            String titleOverride, String status) {
        RemoteViews views = new RemoteViews(ctx.getPackageName(), R.layout.widget_health);
        String title = titleOverride != null ? titleOverride
                : (url == null ? "TAKVPS" : hostOf(url));
        views.setTextViewText(R.id.widget_title, title);
        views.setTextViewText(R.id.widget_host, title);

        Integer score = scoreOverride != null ? scoreOverride
                : (data != null ? data.score : null);
        String scoreText;
        int color;
        if (status != null && !status.isEmpty()) {
            scoreText = "…";
            color = COLOR_MUTED;
        } else if (err != null && !err.isEmpty()) {
            scoreText = "!";
            color = COLOR_ERROR;
        } else if (score == null) {
            scoreText = "—";
            color = COLOR_MUTED;
        } else {
            scoreText = String.valueOf(score);
            color = score >= 90 ? COLOR_OK : score >= 60 ? COLOR_WARN : COLOR_CRIT;
        }
        views.setTextViewText(R.id.widget_score, scoreText);
        views.setTextColor(R.id.widget_score, color);
        views.setTextColor(R.id.widget_title, color);

        // Sub-line: live mem/disk/load when we have them, else the status/error.
        String sub;
        if (data != null && data.mem != null && data.disk != null && data.load != null) {
            sub = "RAM " + data.mem + "%  ·  disk " + data.disk + "%  ·  load " + data.load + "%";
        } else if (status != null && !status.isEmpty()) {
            sub = ctx.getString(R.string.widget_refreshing);
        } else if (err != null) {
            sub = ctx.getString(R.string.widget_error, err);
        } else {
            sub = ctx.getString(R.string.widget_waiting);
        }
        views.setTextViewText(R.id.widget_sub, sub);
        views.setTextColor(R.id.widget_sub, data != null && data.mem != null
                ? COLOR_MUTED : COLOR_ERROR);
        return views;
    }

    /** https://vps.example.com/takvps-widget/abc/widget.json → vps.example.com */
    static String hostOf(String url) {
        try {
            int s = url.indexOf("//");
            int e = url.indexOf('/', s + 2);
            return e < 0 ? url.substring(s + 2) : url.substring(s + 2, e);
        } catch (Exception e) {
            return url;
        }
    }
}
