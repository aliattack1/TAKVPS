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
                Server s = serverOf(ctx, id);
                RemoteViews v = base(ctx, id, s);
                if (s == null) {
                    v.setTextViewText(R.id.bar_values, ctx.getString(R.string.widget_pick_server));
                } else {
                    String[] err = new String[1];
                    Metrics m = Metrics.fetch(s, err);
                    if (m == null) {
                        v.setTextViewText(R.id.bar_values,
                                s.credentialHint(ctx) + Ui.firstLine(err[0]));
                        v.setTextColor(R.id.bar_values, Palette.of(ctx, id).crit());
                    } else {
                        Ui.stamp(ctx, id);
                        // v6: compact single line — the old "CPU 23%   RAM 41%
                        //   SWAP 12%   DISK 94%" (triple-space separated) ran
                        // past the 4x1 box and ellipsized DISK away. SWAP is
                        // dropped here (least critical of the four; the full
                        // metrics widget shows it).
                        v.setTextViewText(R.id.bar_values,
                                ctx.getString(R.string.widget_label_cpu) + Ui.pct(m.cpu) + " · RAM " + Ui.pct(m.ram)
                                        + " · DISK " + Ui.pct(m.disk));
                        v.setTextColor(R.id.bar_values, Palette.of(ctx, id).text());
                    }
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics_bar);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.bar_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setTextColor(R.id.bar_host, p.accentText());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, MetricsBarWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
