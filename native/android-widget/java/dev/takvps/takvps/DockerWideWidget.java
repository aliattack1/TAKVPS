package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Docker wide widget (4×3): running/total + per-container state with a
 * colored dot per line — the Docker page's container list, on the home
 * screen. Shares DockerWidget's command + parsing (no Go templates: the
 * Jinja collision documented there).
 */
public class DockerWideWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_docker_wide;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.dw_summary, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.dw_summary, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, DockerWidget.psCmd(), 15000);
                Palette p = Palette.of(ctx, id);
                if (r.failed()) {
                    // v6: hero = glyph, the 12sp list carries the full error
                    // (the old 28sp-single-line version ellipsized into noise).
                    v.setTextViewText(R.id.dw_summary, "!");
                    v.setTextColor(R.id.dw_summary, p.crit());
                    v.setTextViewText(R.id.dw_list,
                            s.credentialHint(ctx) + Ui.errText(ctx, r.transportErr));
                    v.setTextColor(R.id.dw_list, p.crit());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                if (!r.ok() || !r.out.contains("---")) {
                    v.setTextViewText(R.id.dw_summary, ctx.getString(R.string.widget_docker_na));
                    v.setTextColor(R.id.dw_summary, p.warn());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                String[] parts = r.out.split("---");
                String[] lines = parts[0].split("\n");
                String[] counts = parts[1].trim().split("\n");
                int running = 0, total = 0;
                try {
                    running = Integer.parseInt(counts[0].trim());
                    total = Integer.parseInt(counts[counts.length - 1].trim());
                } catch (Exception ignored) {
                }
                v.setTextViewText(R.id.dw_summary, running + "/" + total);
                v.setTextColor(R.id.dw_summary, p.text());
                Ui.stamp(ctx, id);
                v.setTextViewText(R.id.dw_stamp,
                        running + " " + ctx.getString(R.string.widget_running) + " · "
                                + Ui.ago(ctx, System.currentTimeMillis()));
                v.setTextColor(R.id.dw_stamp, p.muted());

                StringBuilder sb = new StringBuilder();
                int shown = 0;
                for (String line : lines) {
                    String t = line.trim();
                    if (t.isEmpty() || !t.contains("|")) {
                        continue;
                    }
                    int bar = t.indexOf('|');
                    String name = t.substring(0, bar);
                    String state = t.substring(bar + 1);
                    String mark = "running".equals(state) ? "●"
                            : "stopped".equals(state) ? "○" : "•";
                    sb.append(mark).append(' ').append(name).append('\n');
                    shown++;
                }
                if (shown == 0) {
                    sb.append(ctx.getString(R.string.widget_no_containers));
                }
                v.setTextViewText(R.id.dw_list, sb.toString().trim());
                v.setTextColor(R.id.dw_list, p.text());
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_docker_wide);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.dw_host,
                s == null ? ctx.getString(R.string.widget_label_docker) : s.label());
        v.setTextColor(R.id.dw_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, DockerWideWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
