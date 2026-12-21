package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.os.Build;
import android.widget.RemoteViews;

/**
 * The big metrics widget (4×2): CPU / RAM / SWAP / DISK as live bars —
 * exactly what the user asked for instead of a single health score —
 * plus load average and uptime in the header. Fully client-side: every
 * refresh is one SSH round-trip over a cached session.
 *
 * Error rendering (diagnostic mode): the transport error text is shown
 * under the bars, prefixed with the generic hint. Tap the gear for the
 * full error in the config screen.
 */
public class MetricsWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_metrics;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics);
        header(ctx, id, v, null, ctx.getString(R.string.widget_refreshing));
        wireRoot(ctx, v, id);
        mgr.updateAppWidget(id, v);
    }

    @Override
    void refresh(final Context ctx, final AppWidgetManager mgr, final int id) {
        post(new Runnable() {
            @Override
            public void run() {
                Server s = serverOf(ctx, id);
                RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics);
                wireRoot(ctx, v, id);
                if (s == null) {
                    header(ctx, id, v, null, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                header(ctx, id, v, s, null);
                String[] err = new String[1];
                Metrics m = Metrics.fetch(s, err);
                Palette p = Palette.of(ctx, id);
                if (m == null) {
                    bindErr(v, R.id.metric_cpu_value, R.id.metric_cpu_bar, p);
                    bindErr(v, R.id.metric_ram_value, R.id.metric_ram_bar, p);
                    bindErr(v, R.id.metric_swap_value, R.id.metric_swap_bar, p);
                    bindErr(v, R.id.metric_disk_value, R.id.metric_disk_bar, p);
                    v.setTextViewText(R.id.metric_sub,
                            s.credentialHint(ctx) + Ui.firstLine(err[0]));
                    v.setTextColor(R.id.metric_sub, Palette.of(ctx, id).crit());
                } else {
                    bindMetric(v, R.id.metric_cpu_value, R.id.metric_cpu_bar, m.cpu, p);
                    bindMetric(v, R.id.metric_ram_value, R.id.metric_ram_bar, m.ram, p);
                    bindMetric(v, R.id.metric_swap_value, R.id.metric_swap_bar, m.swap, p);
                    bindMetric(v, R.id.metric_disk_value, R.id.metric_disk_bar, m.disk, p);
                    Ui.stamp(ctx, id);
                    String sub = "load " + m.fmtLoad() + "  ·  up " + fmtUp(m.uptimeH)
                            + "  ·  " + Ui.ago(ctx, System.currentTimeMillis());
                    v.setTextViewText(R.id.metric_sub, sub);
                    v.setTextColor(R.id.metric_sub, Palette.of(ctx, id).muted());
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private static void bindErr(RemoteViews v, int valueId, int barId, Palette p) {
        // '!' prefix: color isn't the only failure signal (WCAG 1.4.1);
        // the em-dash placeholder is otherwise identical to 'no data'.
        v.setTextViewText(valueId, "! —");
        v.setTextColor(valueId, p.crit());
        v.setProgressBar(barId, 100, 0, false);
        tintBar(v, barId, p.crit(), p);
    }

    static void bindMetric(RemoteViews v, int valueId, int barId, Integer pct, Palette p) {
        v.setTextViewText(valueId, Ui.pct(pct));
        v.setTextColor(valueId, Metrics.levelColor(pct, p));
        v.setProgressBar(barId, 100, Ui.barLevel(pct), false);
        tintBar(v, barId, Metrics.levelColor(pct, p), p);
    }

    /** Recolor a ProgressBar's fill + track. RemoteViews gained
     *  setColorStateList(viewId, method, ColorStateList) on API 31; before
     *  that the XML default green/track stays (acceptable on 24-30). */
    static void tintBar(RemoteViews v, int barId, int fillColor, Palette p) {
        if (Build.VERSION.SDK_INT >= 31) {
            v.setColorStateList(barId, "setProgressTintList",
                    android.content.res.ColorStateList.valueOf(fillColor));
            v.setColorStateList(barId, "setProgressBackgroundTintList",
                    android.content.res.ColorStateList.valueOf(p.track()));
        }
    }

    private void header(Context ctx, int id, RemoteViews v, Server s, String override) {
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        if (override != null) {
            v.setTextViewText(R.id.metric_host, override);
        } else if (s != null) {
            v.setTextViewText(R.id.metric_host, s.label());
        }
        v.setTextColor(R.id.metric_host, p.text());
    }

    private void wireRoot(Context ctx, RemoteViews v, int id) {
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, MetricsWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
    }

    static String fmtUp(double hours) {
        if (hours <= 0) {
            return "—";
        }
        if (hours < 1) {
            return Math.round(hours * 60) + "m";
        }
        if (hours < 48) {
            return String.format(java.util.Locale.US, "%.1fh", hours);
        }
        return Math.round(hours / 24) + "d";
    }
}
