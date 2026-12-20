package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Health widget (2×2): the app's 0-100 health score as a big ring + the
 * top issue line — computed client-side from the same inputs as
 * services/health.py (disk/ram/swap/load/failed-units/reboot).
 */
public class HealthWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_health;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.health_score, "…");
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
                    v.setTextViewText(R.id.health_score, "—");
                    v.setTextViewText(R.id.health_issue,
                            ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, RemoteCmd.HEALTH_CMD, 15000);
                Palette p = Palette.of(ctx, id);
                if (r.failed()) {
                    v.setTextViewText(R.id.health_score, "!");
                    v.setTextColor(R.id.health_score, p.crit());
                    v.setTextViewText(R.id.health_issue,
                            s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
                    v.setTextColor(R.id.health_issue, p.crit());
                } else {
                    RemoteCmd.Health h = RemoteCmd.Health.parse(r.out);
                    v.setTextViewText(R.id.health_score, String.valueOf(h.score));
                    v.setTextColor(R.id.health_score,
                            h.score >= 80 ? p.ok() : h.score >= 50 ? p.warn() : p.crit());
                    v.setTextViewText(R.id.health_issue, issueText(ctx, h.topIssueCode));
                    v.setTextColor(R.id.health_issue, p.muted());
                    Ui.stamp(ctx, id);
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    static String issueText(Context ctx, String code) {
        int res;
        if ("disk".equals(code)) res = R.string.widget_issue_disk;
        else if ("ram".equals(code)) res = R.string.widget_issue_ram;
        else if ("swap".equals(code)) res = R.string.widget_issue_swap;
        else if ("load".equals(code)) res = R.string.widget_issue_load;
        else if ("failed".equals(code)) res = R.string.widget_issue_failed;
        else if ("reboot".equals(code)) res = R.string.widget_issue_reboot;
        else if ("updates".equals(code)) res = R.string.widget_issue_updates;
        else res = R.string.widget_issue_none;
        return ctx.getString(res);
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_health);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.health_host,
                s == null ? ctx.getString(R.string.widget_label_health) : s.label());
        v.setTextColor(R.id.health_host, p.text());
        v.setTextColor(R.id.health_sub, p.muted());
        v.setTextViewText(R.id.health_sub, ctx.getString(R.string.widget_health_sub));
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, HealthWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
