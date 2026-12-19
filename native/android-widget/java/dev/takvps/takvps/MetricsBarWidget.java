package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Compact metrics bar (4×1): one line, four percentages — for users who
 * want the numbers but not the height. Same single-SSH-round-trip fetch.
 */
public class MetricsBarWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_metrics_bar;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.bar_values, ctx.getString(R.string.widget_refreshing));
        mgr.updateAppWidget(id, v);
    }

    @Override
    void refresh(final Context ctx, final AppWidgetManager mgr, final int id) {
        post(new Runnable() {
            @Override
            public void run() {
                ServerStore.Server s = serverOf(ctx, id);
                RemoteViews v = base(ctx, id, s);
                if (s == null) {
                    v.setTextViewText(R.id.bar_values, ctx.getString(R.string.widget_pick_server));
                } else {
                    Metrics m = Metrics.fetch(s);
                    if (m == null) {
                        v.setTextViewText(R.id.bar_values, ctx.getString(R.string.widget_ssh_fail));
                        v.setTextColor(R.id.bar_values, Ui.COLOR_CRIT);
                    } else {
                        v.setTextViewText(R.id.bar_values,
                                "CPU " + Ui.pct(m.cpu) + "   RAM " + Ui.pct(m.ram)
                                        + "   SWAP " + Ui.pct(m.swap) + "   DISK " + Ui.pct(m.disk));
                        v.setTextColor(R.id.bar_values, Ui.COLOR_TEXT);
                    }
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, ServerStore.Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics_bar);
        v.setTextViewText(R.id.bar_host,
                s == null ? ctx.getString(R.string.widget_title)
                        : (s.name == null || s.name.isEmpty() ? s.host : s.name));
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, MetricsBarWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
