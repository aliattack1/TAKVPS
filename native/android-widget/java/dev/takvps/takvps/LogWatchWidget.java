package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Log watch widget (4×2): tail -n of any file on the server — access logs,
 * journal drops, app logs. A NEW gadget category (not a port of an app
 * page): the app's terminal is interactive-only, this is the "glance at the
 * log while it burns" tile. Path + line count are per-widget config.
 */
public class LogWatchWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_logwatch;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null, null);
        v.setTextViewText(R.id.log_body, ctx.getString(R.string.widget_refreshing));
        mgr.updateAppWidget(id, v);
    }

    @Override
    void refresh(final Context ctx, final AppWidgetManager mgr, final int id) {
        post(new Runnable() {
            @Override
            public void run() {
                Server s = serverOf(ctx, id);
                String path = WidgetPrefs.loadExtra(ctx, id, "logpath", "/var/log/syslog");
                int lines = 8;
                try {
                    lines = Integer.parseInt(WidgetPrefs.loadExtra(ctx, id, "loglines", "8"));
                } catch (NumberFormatException ignored) {
                }
                RemoteViews v = base(ctx, id, s, path);
                if (s == null) {
                    v.setTextViewText(R.id.log_body,
                            ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Palette p = Palette.of(ctx, id);
                Ssh.Result r = Ssh.exec(s, RemoteCmd.logTailCmd(path, lines), 15000);
                if (r.failed()) {
                    v.setTextViewText(R.id.log_body,
                            s.credentialHint(ctx) + Ui.errText(ctx, r.transportErr));
                    v.setTextColor(R.id.log_body, p.crit());
                } else {
                    String body = r.out.trim();
                    if (body.isEmpty()) {
                        body = ctx.getString(R.string.widget_log_empty);
                    }
                    v.setTextViewText(R.id.log_body, body);
                    v.setTextColor(R.id.log_body, p.text());
                    v.setTextViewText(R.id.log_stamp,
                            Ui.ago(ctx, System.currentTimeMillis()));
                    v.setTextColor(R.id.log_stamp, p.muted());
                    Ui.stamp(ctx, id);
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s, String path) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_logwatch);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        String title = path == null || path.isEmpty()
                ? ctx.getString(R.string.widget_label_logwatch) : path;
        v.setTextViewText(R.id.log_host,
                (s == null ? "" : s.label() + " · ") + title);
        v.setTextColor(R.id.log_host, p.accentText());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, LogWatchWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
