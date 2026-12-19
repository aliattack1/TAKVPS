package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

import java.util.Locale;

/**
 * Tiny status pill (2×1): server up/down + uptime + load — the smallest
 * useful live tile, for a slot where even the metrics bar doesn't fit.
 */
public class StatusWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_status;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.status_state, "…");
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
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_pick_server));
                    v.setTextColor(R.id.status_state, Ui.COLOR_MUTED);
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, "read _ up _ < /proc/uptime; "
                        + "read l1 _ _ < /proc/loadavg; echo \"$up $l1\"", 12000);
                if (r == null || !r.ok()) {
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_down));
                    v.setTextColor(R.id.status_state, Ui.COLOR_CRIT);
                } else {
                    String[] p = r.out.trim().split("\\s+");
                    double upH = 0;
                    String load = "—";
                    try {
                        upH = Double.parseDouble(p[0]) / 3600.0;
                        load = p.length > 1 ? p[1] : "—";
                    } catch (Exception ignored) {
                    }
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_up));
                    v.setTextColor(R.id.status_state, Ui.COLOR_OK);
                    v.setTextViewText(R.id.status_detail,
                            String.format(Locale.US, "%s · load %s",
                                    MetricsWidget.fmtUp(upH), load));
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, ServerStore.Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_status);
        v.setTextViewText(R.id.status_host,
                s == null ? ctx.getString(R.string.widget_title)
                        : (s.name == null || s.name.isEmpty() ? s.host : s.name));
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, StatusWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
