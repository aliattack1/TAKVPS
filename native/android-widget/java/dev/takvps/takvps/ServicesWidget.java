package dev.takvps.takvps;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.widget.RemoteViews;

import java.util.List;

/**
 * Services widget (4×2): failed systemd units with a restart button each —
 * the fastest path from "site is down" to "systemctl restart nginx".
 * Two-tap confirm like Processes: arm with tap 1, run with tap 2.
 * `systemctl restart` may need root: sudo-wrapped for password auth.
 */
public class ServicesWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_services;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.svc_row0, ctx.getString(R.string.widget_refreshing));
        mgr.updateAppWidget(id, v);
    }

    @Override
    void refresh(final Context ctx, final AppWidgetManager mgr, final int id) {
        post(new Runnable() {
            @Override
            public void run() {
                render(ctx, mgr, id, null);
            }
        });
    }

    private void render(Context ctx, AppWidgetManager mgr, int id, String notice) {
        Server s = serverOf(ctx, id);
        RemoteViews v = base(ctx, id, s);
        Palette p = Palette.of(ctx, id);
        if (s == null) {
            v.setTextViewText(R.id.svc_row0, ctx.getString(R.string.widget_pick_server));
            mgr.updateAppWidget(id, v);
            return;
        }
        Ssh.Result r = Ssh.exec(s, RemoteCmd.SERVICES_CMD, 15000);
        if (r.failed()) {
            v.setTextViewText(R.id.svc_row0,
                    s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
            v.setTextColor(R.id.svc_row0, p.crit());
            for (int i = 1; i < 4; i++) {
                v.setTextViewText(rowView(i), "");
            }
        } else {
            List<String[]> failed = RemoteCmd.parseFailedUnits(r.out);
            String state = RemoteCmd.parseSystemState(r.out);
            v.setTextViewText(R.id.svc_state,
                    "running".equals(state) ? ctx.getString(R.string.widget_svc_running)
                            : ctx.getString(R.string.widget_svc_state, state));
            v.setTextColor(R.id.svc_state,
                    "running".equals(state) ? p.ok() : p.warn());

            for (int i = 0; i < 4; i++) {
                String text = "";
                if (i < failed.size()) {
                    text = "✗ " + failed.get(i)[0] + "  ·  ⟳ restart";
                } else if (i == 0 && failed.isEmpty()) {
                    text = ctx.getString(R.string.widget_svc_none_failed);
                }
                v.setTextViewText(rowView(i), text);
                v.setTextColor(rowView(i), failed.isEmpty() ? p.muted() : p.crit());
                if (i < failed.size()) {
                    v.setOnClickPendingIntent(rowView(i),
                            unitPendingIntent(ctx, id, failed.get(i)[0], false));
                }
            }
            v.setTextViewText(R.id.svc_hint,
                    failed.isEmpty() ? "" : ctx.getString(R.string.widget_svc_restart_hint));
            v.setTextColor(R.id.svc_hint, p.muted());
            Ui.stamp(ctx, id);
        }
        if (notice != null) {
            v.setTextViewText(R.id.svc_hint, notice);
            v.setTextColor(R.id.svc_hint, p.accent());
        }
        mgr.updateAppWidget(id, v);
        schedule(ctx, id);
    }

    static int rowView(int row) {
        switch (row) {
            case 0: return R.id.svc_row0;
            case 1: return R.id.svc_row1;
            case 2: return R.id.svc_row2;
            default: return R.id.svc_row3;
        }
    }

    static void onUnitTap(Context ctx, AppWidgetManager mgr, int id, String unit, boolean confirm) {
        if (unit == null || unit.isEmpty()) {
            return;
        }
        if (!confirm) {
            RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_services);
            v.setTextViewText(R.id.svc_hint,
                    ctx.getString(R.string.widget_svc_confirm, unit));
            v.setTextColor(R.id.svc_hint, 0xFFF59E0B);
            v.setOnClickPendingIntent(R.id.svc_row0,
                    unitPendingIntent(ctx, id, unit, true));
            mgr.updateAppWidget(id, v);
            return;
        }
        Server s = serverOf(ctx, id);
        if (s == null) {
            return;
        }
        String restart = "systemctl restart " + unit;
        Ssh.Result r = "password".equals(s.auth) && s.password != null && !s.password.isEmpty()
                ? Ssh.exec(s, Ssh.sudoWrap(s, restart), 20000, s.password)
                : Ssh.exec(s, restart, 20000);
        String notice = r.failed() ? Ui.firstLine(r.transportErr)
                : r.ok() ? ctx.getString(R.string.widget_svc_restarted, unit)
                : ctx.getString(R.string.widget_svc_restart_failed, unit);
        new ServicesWidget().render(ctx, mgr, id, notice);
    }

    static PendingIntent unitPendingIntent(Context ctx, int id, String unit, boolean confirm) {
        Intent i = new Intent(ctx, ServicesWidget.class);
        i.setAction(ACTION_UNIT);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        i.putExtra(EXTRA_UNIT, unit);
        i.putExtra(EXTRA_CONFIRM, confirm);
        i.setData(android.net.Uri.parse("takvps://unit/" + id + "/" + unit + "/" + confirm));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getBroadcast(ctx, (id + unit).hashCode() + (confirm ? 1 : 0), i, flags);
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_services);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.svc_host,
                s == null ? ctx.getString(R.string.widget_label_services) : s.label());
        v.setTextColor(R.id.svc_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, ServicesWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
