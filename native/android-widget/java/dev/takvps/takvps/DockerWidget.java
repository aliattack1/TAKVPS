package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

import org.json.JSONObject;

/**
 * Docker widget (4×2): running / total containers + the per-container list
 * with state colors. Same `docker ps` the app's Docker page runs —
 * client-side, no server-side endpoint.
 */
public class DockerWidget extends BaseWidget {
    // NOTE: docker --format Go templates are NOT used here — cookiecutter
    // renders every template file and chokes on Jinja-looking double braces.
    // Parse the plain `docker ps` table with awk instead: name is the last
    // column, state comes from the STATUS column text ("Up …" / "Exited …").
    static String psCmd() { return PS_CMD; }
    private static final String PS_CMD =
            "docker ps -a 2>/dev/null | awk 'NR>1{st=\"other\"; "
            + "if ($0 ~ / Up /) st=\"running\"; "
            + "else if ($0 ~ /Exited/ || $0 ~ /Dead/ || $0 ~ /Created/) st=\"stopped\"; "
            + "print $NF \"|\" st}' | head -6; "
            + "echo ---; "
            + "docker ps -a 2>/dev/null | awk '{if ($0 ~ / Up /) r++; if (NR>1) t++} "
            + "END{print r+0; print t+0}'";

    @Override
    int layout() {
        return R.layout.widget_docker;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.docker_summary, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.docker_summary, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, PS_CMD, 15000);
                if (r.failed()) {
                    // v6: hero stays one glyph ("!") — a credentialHint +
                    // error line at 28sp single-line ellipsized into noise;
                    // the 12sp list (empty on this path) carries the message.
                    v.setTextViewText(R.id.docker_summary, "!");
                    v.setTextColor(R.id.docker_summary, p.crit());
                    v.setTextViewText(R.id.docker_list,
                            s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
                    v.setTextColor(R.id.docker_list, p.crit());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                if (!r.ok() || !r.out.contains("---")) {
                    // docker missing/errored — show its stderr (diagnostic mode)
                    String why = r.displayErr() == null ? "" : r.displayErr().trim();
                    if (why.isEmpty()) {
                        why = "docker command failed (exit " + r.exit + ") — docker installed?";
                    }
                    v.setTextViewText(R.id.docker_summary, "?");
                    v.setTextColor(R.id.docker_summary, p.warn());
                    v.setTextViewText(R.id.docker_list, why);
                    v.setTextColor(R.id.docker_list, p.warn());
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
                v.setTextViewText(R.id.docker_summary, running + "/" + total);
                v.setTextColor(R.id.docker_summary, p.text());
                v.setTextViewText(R.id.docker_stamp,
                        running + " " + ctx.getString(R.string.widget_running) + " · "
                                + Ui.ago(ctx, Ui.stamped(ctx, id) == 0
                                        ? System.currentTimeMillis() : Ui.stamped(ctx, id)));
                v.setTextColor(R.id.docker_stamp, p.muted());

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
                    String mark = "running".equals(state) ? "●" : "stopped".equals(state) ? "○" : "•";
                    sb.append(mark).append(' ').append(name).append('\n');
                    shown++;
                }
                Ui.stamp(ctx, id);
                if (shown == 0) {
                    sb.append(ctx.getString(R.string.widget_no_containers));
                }
                v.setTextViewText(R.id.docker_list, sb.toString().trim());
                v.setTextColor(R.id.docker_list, p.text());
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_docker);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.docker_host,
                s == null ? ctx.getString(R.string.widget_label_docker) : s.label());
        v.setTextColor(R.id.docker_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, DockerWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
