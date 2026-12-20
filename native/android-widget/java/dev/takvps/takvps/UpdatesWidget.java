package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Updates widget (2×2): pending package updates + security count + reboot
 * badge — the Packages page's headline on the home screen. Read-only by
 * design: running an upgrade from a widget without a confirmation surface
 * is too easy to trigger by accident.
 */
public class UpdatesWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_updates;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.upd_count, "…");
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
                    v.setTextViewText(R.id.upd_count, "—");
                    v.setTextViewText(R.id.upd_detail,
                            ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, RemoteCmd.UPDATES_CMD, 30000);
                Palette p = Palette.of(ctx, id);
                if (r.failed()) {
                    v.setTextViewText(R.id.upd_count, "!");
                    v.setTextColor(R.id.upd_count, p.crit());
                    v.setTextViewText(R.id.upd_detail,
                            s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
                    v.setTextColor(R.id.upd_detail, p.crit());
                } else {
                    RemoteCmd.Updates u = RemoteCmd.Updates.parse(r.out);
                    v.setTextViewText(R.id.upd_count, String.valueOf(u.total));
                    v.setTextColor(R.id.upd_count,
                            u.security > 0 ? p.crit()
                                    : u.total > 0 ? p.warn() : p.ok());
                    StringBuilder d = new StringBuilder();
                    if (u.security > 0) {
                        d.append(u.security).append(' ')
                                .append(ctx.getString(R.string.widget_upd_security));
                    } else if (u.total == 0) {
                        d.append(ctx.getString(R.string.widget_upd_uptodate));
                    } else {
                        d.append(ctx.getString(R.string.widget_upd_available));
                    }
                    if (u.reboot) {
                        d.append(" · ").append(ctx.getString(R.string.widget_reboot_needed));
                    }
                    d.append(" · ").append(u.pm == null ? "?" : u.pm);
                    v.setTextViewText(R.id.upd_detail, d.toString());
                    v.setTextColor(R.id.upd_detail, p.muted());
                    Ui.stamp(ctx, id);
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_updates);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.upd_host,
                s == null ? ctx.getString(R.string.widget_label_updates) : s.label());
        v.setTextColor(R.id.upd_host, p.text());
        v.setTextColor(R.id.upd_detail, p.muted());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, UpdatesWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
