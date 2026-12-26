package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Games widget (4×2): live status of the game servers the app has installed
 * (their systemd units — the same status_cmd the app's Games page uses).
 * Shows active/failed/inactive per game with a colored dot.
 */
public class GamesWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_games;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.games_summary, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.games_summary, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                List<ServerStore.Game> games = picked(ctx, id);
                if (games.isEmpty()) {
                    v.setTextViewText(R.id.games_summary, ctx.getString(R.string.widget_no_games));
                    v.setTextViewText(R.id.games_list, "");
                    v.setTextColor(R.id.games_list, p.muted());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                // One round-trip: is-active for every unit.
                StringBuilder cmd = new StringBuilder();
                for (ServerStore.Game g : games) {
                    cmd.append("echo ").append(shellQuote(g.unit)).append(' ')
                            .append("$(systemctl is-active ").append(shellQuote(g.unit))
                            .append(" 2>/dev/null); ");
                }
                Ssh.Result r = Ssh.exec(s, cmd.toString(), 15000);
                if (r.failed()) {
                    // v6: hero = glyph, list carries the message (28sp/22sp
                    // single-line heroes ellipsized it into noise).
                    v.setTextViewText(R.id.games_summary, "!");
                    v.setTextColor(R.id.games_summary, Palette.of(ctx, id).crit());
                    v.setTextViewText(R.id.games_list,
                            s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
                    v.setTextColor(R.id.games_list, Palette.of(ctx, id).crit());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                int up = 0;
                StringBuilder sb = new StringBuilder();
                for (String line : r.out.split("\n")) {
                    String t = line.trim();
                    if (t.isEmpty()) {
                        continue;
                    }
                    int sp = t.lastIndexOf(' ');
                    if (sp < 0) {
                        continue;
                    }
                    String unit = t.substring(0, sp);
                    String state = t.substring(sp + 1);
                    String mark = "active".equals(state) ? "●"
                            : "failed".equals(state) ? "○" : "•";
                    if ("active".equals(state)) {
                        up++;
                    }
                    String name = unit;
                    for (ServerStore.Game g : games) {
                        if (g.unit.equals(unit)) {
                            name = g.name == null || g.name.isEmpty() ? unit : g.name;
                            break;
                        }
                    }
                    sb.append(mark).append(' ').append(name).append("  ·  ")
                            .append(state).append('\n');
                }
                v.setTextViewText(R.id.games_summary,
                        up + "/" + games.size() + " " + ctx.getString(R.string.widget_running));
                v.setTextColor(R.id.games_summary, up == 0 ? p.warn() : p.ok());
                Ui.stamp(ctx, id);
                v.setTextViewText(R.id.games_list, sb.toString().trim());
                v.setTextColor(R.id.games_list, p.text());
                v.setTextViewText(R.id.games_stamp, Ui.ago(ctx, System.currentTimeMillis()));
                v.setTextColor(R.id.games_stamp, p.muted());
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private List<ServerStore.Game> picked(Context ctx, int id) {
        List<ServerStore.Game> all = Arrays.asList(ServerStore.loadGames(ctx));
        String csv = WidgetConfig.loadItems(ctx, id);
        if (csv == null || csv.trim().isEmpty()) {
            return all;
        }
        Set<String> want = new HashSet<>(Arrays.asList(csv.split(",")));
        List<ServerStore.Game> out = new ArrayList<>();
        for (ServerStore.Game g : all) {
            if (want.contains(g.id)) {
                out.add(g);
            }
        }
        return out;
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_games);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.games_host,
                s == null ? ctx.getString(R.string.widget_label_games) : s.label());
        v.setTextColor(R.id.games_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, GamesWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }

    private static String shellQuote(String v) {
        return "'" + v.replace("'", "'\\''") + "'";
    }
}
