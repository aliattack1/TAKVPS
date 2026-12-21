package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

import java.util.List;

/**
 * Fleet widget (4×3): one colored dot + name + one-line health per server —
 * the sidebar's fleet view on the home screen. Polls every exported server
 * sequentially on the shared background thread (each uses its cached SSH
 * session, so steady-state cost is one exec per server per tick).
 *
 * Offline servers show the DNS/REFUSED/TIMEOUT tag instead of a health line,
 * the same diagnostic tags as the single-server widgets.
 */
public class FleetWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_fleet;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id);
        v.setTextViewText(R.id.fleet_rows, ctx.getString(R.string.widget_refreshing));
        mgr.updateAppWidget(id, v);
    }

    @Override
    void refresh(final Context ctx, final AppWidgetManager mgr, final int id) {
        post(new Runnable() {
            @Override
            public void run() {
                RemoteViews v = base(ctx, id);
                Palette p = Palette.of(ctx, id);
                Server[] all = ServerStore.loadServers(ctx);
                if (all.length == 0) {
                    v.setTextViewText(R.id.fleet_rows,
                            ctx.getString(R.string.widget_config_no_servers));
                    v.setTextColor(R.id.fleet_rows, p.warn());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                StringBuilder sb = new StringBuilder();
                int ok = 0, warn = 0, crit = 0, down = 0;
                int shown = 0;
                for (Server s : all) {
                    if (shown >= 8) {                       // tile capacity
                        break;
                    }
                    if (shown > 0) {
                        sb.append('\n');
                    }
                    Ssh.Result r = Ssh.exec(s, RemoteCmd.FLEET_CMD, 12000);
                    String dot;
                    String line;
                    if (r.failed()) {
                        down++;
                        dot = "●";
                        line = Ui.firstLine(r.transportErr);
                        if (line.isEmpty()) {
                            line = ctx.getString(R.string.widget_down);
                        }
                    } else {
                        RemoteCmd.Fleet f = RemoteCmd.Fleet.parse(r.out);
                        String h = f.health();
                        if ("crit".equals(h)) {
                            crit++;
                            dot = "●";
                            line = fleetLine(ctx, f);
                        } else if ("warn".equals(h)) {
                            warn++;
                            dot = "●";
                            line = fleetLine(ctx, f);
                        } else {
                            ok++;
                            dot = "●";
                            line = fleetLine(ctx, f);
                        }
                    }
                    sb.append(dot).append(' ').append(s.label()).append("  ·  ")
                            .append(line);
                    shown++;
                }
                v.setTextViewText(R.id.fleet_rows, sb.toString());
                v.setTextColor(R.id.fleet_rows, p.text());
                v.setTextViewText(R.id.fleet_summary,
                        ctx.getString(R.string.widget_label_up) + ok + "   warn " + warn + "   crit " + crit + "   down " + down);
                v.setTextColor(R.id.fleet_summary, p.muted());
                v.setTextViewText(R.id.fleet_stamp, Ui.ago(ctx, System.currentTimeMillis()));
                v.setTextColor(R.id.fleet_stamp, p.muted());
                Ui.stamp(ctx, id);
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private static String fleetLine(Context ctx, RemoteCmd.Fleet f) {
        StringBuilder b = new StringBuilder();
        b.append("load ").append(f.load == null ? "—" : f.load);
        if (f.ram != null) {
            b.append(" · ram ").append(f.ram).append('%');
        }
        if (f.disk != null) {
            b.append(" · disk ").append(f.disk).append('%');
        }
        if ("1".equals(f.reboot)) {
            b.append(" · ").append(ctx.getString(R.string.widget_reboot_needed));
        }
        return b.toString();
    }

    private RemoteViews base(Context ctx, int id) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_fleet);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.fleet_host, ctx.getString(R.string.widget_label_fleet));
        v.setTextColor(R.id.fleet_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, FleetWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
