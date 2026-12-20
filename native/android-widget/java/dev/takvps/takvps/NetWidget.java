package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Network widget (4×2): listening-port count, established connections, top
 * remote IPs, and — when the user sets a ping target in config — a live
 * latency line for that target. The Network page's overview + the ping tool
 * in one tile.
 */
public class NetWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_net;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.net_sub, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.net_sub, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Palette p = Palette.of(ctx, id);
                String target = WidgetPrefs.loadExtra(ctx, id, "ping", "");
                StringBuilder cmd = new StringBuilder(RemoteCmd.NET_CMD);
                if (target != null && !target.trim().isEmpty()) {
                    String safe = target.trim().replace("'", "");
                    cmd.append(";echo ---;").append(String.format(
                            java.util.Locale.US, RemoteCmd.PING_CMD_FMT, safe));
                }
                Ssh.Result r = Ssh.exec(s, cmd.toString(), 20000);
                if (r.failed()) {
                    v.setTextViewText(R.id.net_sub,
                            s.credentialHint(ctx) + Ui.errText(ctx, r.transportErr));
                    v.setTextColor(R.id.net_sub, p.crit());
                } else {
                    String netPart = r.out;
                    String pingPart = "";
                    int sep = r.out.indexOf("\n---");
                    if (sep >= 0) {
                        netPart = r.out.substring(0, sep);
                        pingPart = r.out.substring(sep + 4);
                    }
                    RemoteCmd.Net n = RemoteCmd.parseNet(netPart);
                    v.setTextViewText(R.id.net_listen,
                            n.listen < 0 ? "—" : String.valueOf(n.listen));
                    v.setTextColor(R.id.net_listen, p.text());
                    v.setTextViewText(R.id.net_est,
                            n.est < 0 ? "—" : String.valueOf(n.est));
                    v.setTextColor(R.id.net_est, p.text());

                    StringBuilder top = new StringBuilder();
                    for (String[] t : n.top) {
                        if (top.length() > 0) {
                            top.append('\n');
                        }
                        top.append(t[1]).append("  ×").append(t[0]);
                    }
                    v.setTextViewText(R.id.net_top,
                            top.length() == 0 ? ctx.getString(R.string.widget_net_none) : top.toString());
                    v.setTextColor(R.id.net_top, p.muted());

                    String sub;
                    if (!pingPart.trim().isEmpty()) {
                        double avg = RemoteCmd.parsePing(pingPart);
                        sub = avg >= 0
                                ? ctx.getString(R.string.widget_ping_ok,
                                        RemoteCmd.fmt1(avg)) + " · " + Ui.ago(ctx, System.currentTimeMillis())
                                : ctx.getString(R.string.widget_ping_fail);
                    } else {
                        sub = Ui.ago(ctx, System.currentTimeMillis());
                    }
                    v.setTextViewText(R.id.net_sub, sub);
                    v.setTextColor(R.id.net_sub, p.muted());
                    Ui.stamp(ctx, id);
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_net);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.net_host,
                s == null ? ctx.getString(R.string.widget_label_net) : s.label());
        v.setTextColor(R.id.net_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, NetWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
