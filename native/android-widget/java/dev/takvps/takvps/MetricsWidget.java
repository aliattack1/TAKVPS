package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * The big metrics widget (4×2): CPU / RAM / SWAP / DISK as live bars —
 * exactly what the user asked for instead of a single health score —
 * plus load average and uptime in the header. Fully client-side: every
 * refresh is one SSH round-trip over a cached session.
 */
public class MetricsWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_metrics;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics);
        header(ctx, v, null, ctx.getString(R.string.widget_refreshing));
        wireRoot(ctx, v, id);
        mgr.updateAppWidget(id, v);
    }

    @Override
    void refresh(final Context ctx, final AppWidgetManager mgr, final int id) {
        post(new Runnable() {
            @Override
            public void run() {
                ServerStore.Server s = serverOf(ctx, id);
                RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics);
                wireRoot(ctx, v, id);
                if (s == null) {
                    header(ctx, v, null, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                header(ctx, v, s, null);
                Metrics m = Metrics.fetch(s);
                if (m == null) {
                    v.setTextViewText(R.id.metric_cpu_value, "!");
                    v.setTextColor(R.id.metric_cpu_value, Ui.COLOR_CRIT);
                    v.setTextViewText(R.id.metric_ram_value, "!");
                    v.setTextColor(R.id.metric_ram_value, Ui.COLOR_CRIT);
                    v.setTextViewText(R.id.metric_swap_value, "!");
                    v.setTextColor(R.id.metric_swap_value, Ui.COLOR_CRIT);
                    v.setTextViewText(R.id.metric_disk_value, "!");
                    v.setTextColor(R.id.metric_disk_value, Ui.COLOR_CRIT);
                    v.setTextViewText(R.id.metric_sub, ctx.getString(R.string.widget_ssh_fail));
                    v.setTextColor(R.id.metric_sub, Ui.COLOR_CRIT);
                } else {
                    bindMetric(v, R.id.metric_cpu_value, R.id.metric_cpu_bar, m.cpu);
                    bindMetric(v, R.id.metric_ram_value, R.id.metric_ram_bar, m.ram);
                    bindMetric(v, R.id.metric_swap_value, R.id.metric_swap_bar, m.swap);
                    bindMetric(v, R.id.metric_disk_value, R.id.metric_disk_bar, m.disk);
                    String sub = "load " + m.fmtLoad() + "  ·  up " + fmtUp(m.uptimeH);
                    v.setTextViewText(R.id.metric_sub, sub);
                    v.setTextColor(R.id.metric_sub, Ui.COLOR_MUTED);
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    static void bindMetric(RemoteViews v, int valueId, int barId, Integer pct) {
        v.setTextViewText(valueId, Ui.pct(pct));
        v.setTextColor(valueId, Ui.levelColor(pct));
        v.setProgressBar(barId, 100, Ui.barLevel(pct), false);
    }

    private void header(Context ctx, RemoteViews v, ServerStore.Server s, String override) {
        if (override != null) {
            v.setTextViewText(R.id.metric_host, override);
        } else if (s != null) {
            v.setTextViewText(R.id.metric_host,
                    (s.name == null || s.name.isEmpty() ? s.host : s.name));
        }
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
