package dev.takvps.takvps;

import android.graphics.Color;

/** Shared theme tokens + tiny rendering helpers (mirrors ui/theme.py). */
final class Ui {
    static final int COLOR_BG = Color.parseColor("#111827");
    static final int COLOR_CARD = Color.parseColor("#1f2937");
    static final int COLOR_TEXT = Color.parseColor("#e5e7eb");
    static final int COLOR_MUTED = Color.parseColor("#9ca3af");
    static final int COLOR_OK = Color.parseColor("#22c55e");
    static final int COLOR_WARN = Color.parseColor("#f59e0b");
    static final int COLOR_CRIT = Color.parseColor("#ef4444");
    static final int COLOR_ACCENT = Color.parseColor("#6ef535");
    static final int COLOR_TRACK = Color.parseColor("#374151");

    private Ui() {
    }

    /** "12%" → view text for a metric value. */
    static String pct(Integer v) {
        return v == null ? "—" : v + "%";
    }

    /** Progress-bar level for a percentage, RemoteViews style (0-100 int). */
    static int barLevel(Integer v) {
        return v == null ? 0 : Math.max(0, Math.min(100, v));
    }

    static int levelColor(Integer v) {
        return v == null ? COLOR_MUTED
                : v >= 90 ? COLOR_CRIT : v >= 70 ? COLOR_WARN : COLOR_OK;
    }

    /** Detailed error text for the widget body (diagnostic mode): the full
     *  transport error, wrapped to fit. Falls back to the generic string
     *  when the error is empty. */
    static String errText(android.content.Context ctx, String err) {
        if (err == null || err.trim().isEmpty()) {
            return ctx.getString(R.string.widget_ssh_fail);
        }
        // Prefix the generic hint so the user still knows what to try, then
        // the detail on its own line(s).
        return ctx.getString(R.string.widget_ssh_fail) + "\n" + err.trim();
    }
}
