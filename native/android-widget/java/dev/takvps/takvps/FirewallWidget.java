package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Firewall widget (4×1): backend + state at a glance — the same detection
 * command the app's Firewall page uses (ufw/firewalld/nft/iptables), plus
 * UFW's active/inactive state when present.
 */
public class FirewallWidget extends BaseWidget {
    private static final String CMD =
            "b=$(for t in ufw firewall-cmd nft iptables; do command -v $t >/dev/null 2>&1 "
            + "&& echo $t && break; done); echo backend=$b; "
            + "command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | head -1";

    @Override
    int layout() {
        return R.layout.widget_firewall;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.fw_state, ctx.getString(R.string.widget_refreshing));
        mgr.updateAppWidget(id, v);
    }

    @Override
    void refresh(final Context ctx, final AppWidgetManager mgr, final int id) {
        post(new Runnable() {
            @Override
            public void run() {
                Server s = serverOf(ctx, id);
                Palette p = Palette.of(ctx, id);
                RemoteViews v = base(ctx, id, s);
                if (s == null) {
                    v.setTextViewText(R.id.fw_state, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, CMD, 15000);
                if (r.failed()) {
                    v.setTextViewText(R.id.fw_state,
                            s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
                    v.setTextColor(R.id.fw_state, p.crit());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                String backend = "";
                String ufwLine = "";
                for (String line : r.out.split("\n")) {
                    String t = line.trim();
                    if (t.startsWith("backend=")) {
                        backend = t.substring(8);
                    } else if (!t.isEmpty() && ufwLine.isEmpty() && !t.startsWith("backend")) {
                        ufwLine = t;
                    }
                }
                String state;
                int color;
                if (backend.isEmpty()) {
                    state = ctx.getString(R.string.widget_fw_none);
                    color = p.warn();
                } else if ("ufw".equals(backend)) {
                    boolean active = ufwLine.toLowerCase().contains("active")
                            && !ufwLine.toLowerCase().contains("inactive");
                    state = "UFW · " + ctx.getString(active
                            ? R.string.widget_fw_active : R.string.widget_fw_inactive);
                    color = active ? p.ok() : p.warn();
                } else if ("firewall-cmd".equals(backend)) {
                    state = "firewalld";
                    color = p.ok();              // state query needs sudo; presence is enough
                } else {
                    state = backend;
                    color = p.ok();
                }
                v.setTextViewText(R.id.fw_state, state);
                v.setTextColor(R.id.fw_state, color);
                v.setTextViewText(R.id.fw_detail,
                        "backend: " + (backend.isEmpty() ? "—" : backend));
                v.setTextColor(R.id.fw_detail, p.muted());
                Ui.stamp(ctx, id);
                v.setTextViewText(R.id.fw_stamp, Ui.ago(ctx, System.currentTimeMillis()));
                v.setTextColor(R.id.fw_stamp, p.muted());
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_firewall);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.fw_host,
                s == null ? ctx.getString(R.string.widget_label_firewall) : s.label());
        v.setTextColor(R.id.fw_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, FirewallWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
