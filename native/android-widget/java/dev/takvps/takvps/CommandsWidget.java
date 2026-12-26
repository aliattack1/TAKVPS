package dev.takvps.takvps;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.widget.RemoteViews;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Commands widget (4×2): one-tap buttons that run the user's saved commands
 * (the app's "Commands" snippets) on the chosen server — the user picks
 * which ones when adding the widget. Output of the last run is shown inline;
 * NOT a terminal, exactly as specified: only pre-set commands the user
 * already defined in the app, never arbitrary input.
 */
public class CommandsWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_commands;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        // No busy state: buttons stay; the result line shows the last run.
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

    void render(Context ctx, AppWidgetManager mgr, int id, String lastResult) {
        Server s = serverOf(ctx, id);
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_commands);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.cmd_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setTextColor(R.id.cmd_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, CommandsWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));

        List<ServerStore.Command> all = Arrays.asList(ServerStore.loadCommands(ctx));
        List<ServerStore.Command> picked = filterPicked(ctx, id, all);

        if (picked.isEmpty()) {
            v.setTextViewText(R.id.cmd_result, ctx.getString(R.string.widget_no_commands));
        v.setTextColor(R.id.cmd_result, Palette.of(ctx, id).muted());
            mgr.updateAppWidget(id, v);
            return;
        }

        // Up to 4 buttons (layout has 4 slots).
        int[] btnIds = {R.id.cmd_btn1, R.id.cmd_btn2, R.id.cmd_btn3, R.id.cmd_btn4};
        // v6: no runtime setTextColor on the buttons — the old accentText()
        // over the static accent backgroundTint produced vivid-on-vivid
        // (light launcher) or light-on-light (dark launcher) unreadable text.
        // The layout's @color tokens (accent bg + container text) carry
        // day/night pairs that re-resolve on config change and pass 4.5:1.
        int[] btnRow2 = {R.id.cmd_btn3, R.id.cmd_btn4};
        int n = Math.min(4, picked.size());
        for (int i = 0; i < btnIds.length; i++) {
            if (i < n) {
                ServerStore.Command c = picked.get(i);
                v.setTextViewText(btnIds[i], c.name);
                v.setOnClickPendingIntent(btnIds[i], runPendingIntent(ctx, id, c.id));
            } else {
                v.setTextViewText(btnIds[i], "");
            }
        }
        v.setTextViewText(R.id.cmd_result, lastResult != null ? lastResult
                : ctx.getString(R.string.widget_tap_command));
        v.setTextColor(R.id.cmd_result, Palette.of(ctx, id).text());
        mgr.updateAppWidget(id, v);
    }

    static List<ServerStore.Command> filterPicked(Context ctx, int id,
                                                  List<ServerStore.Command> all) {
        String csv = WidgetConfig.loadItems(ctx, id);
        List<ServerStore.Command> out = new ArrayList<>();
        if (csv == null || csv.trim().isEmpty()) {
            out.addAll(all);
        } else {
            Set<String> want = new HashSet<>(Arrays.asList(csv.split(",")));
            for (ServerStore.Command c : all) {
                if (want.contains(c.id)) {
                    out.add(c);
                }
            }
        }
        return out;
    }

    /** Run one command now (called from BaseWidget's ACTION_RUN handler). */
    static void runNow(Context ctx, int appWidgetId, String commandId) {
        Server s = serverOf(ctx, appWidgetId);
        AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
        if (s == null) {
            toast(ctx, ctx.getString(R.string.widget_pick_server));
            return;
        }
        ServerStore.Command cmd = null;
        for (ServerStore.Command c : ServerStore.loadCommands(ctx)) {
            if (c.id.equals(commandId)) {
                cmd = c;
                break;
            }
        }
        if (cmd == null) {
            return;
        }
        String full = cmd.command;
        if (cmd.cwd != null && !cmd.cwd.isEmpty()) {
            full = "cd " + shellQuote(cmd.cwd) + " && " + full;
        }
        String stdin = null;
        if (cmd.sudo) {
            // sudo -S reads the password from stdin (core/ssh_client.py).
            full = "sudo -S -p '' sh -c " + shellQuote(full);
            stdin = (s.password == null ? "" : s.password);
        }
        Ssh.Result r = Ssh.exec(s, full, 30000, stdin);
        String text;
        if (r.failed()) {
            text = s.credentialHint(ctx) + Ui.errText(ctx, r.transportErr);
        } else {
            String out = (r.out + " " + r.errText).trim();
            if (out.length() > 300) {
                out = out.substring(0, 300) + "…";
            }
            text = cmd.name + " → exit " + r.exit + (out.isEmpty() ? "" : "\n" + out);
        }
        final String result = text;
        // Render on the main thread (RemoteViews is fine from bg too, but
        // Toast needs a looper).
        android.os.Handler main = new android.os.Handler(ctx.getMainLooper());
        final Context appCtx = ctx;
        final int id = appWidgetId;
        main.post(new Runnable() {
            @Override
            public void run() {
                new CommandsWidget().render(appCtx, AppWidgetManager.getInstance(appCtx),
                        id, result);
            }
        });
    }

    private static PendingIntent runPendingIntent(Context ctx, int id, String commandId) {
        Intent i = new Intent(ctx, CommandsWidget.class);
        i.setAction(ACTION_RUN);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        i.putExtra(EXTRA_COMMAND_ID, commandId);
        i.setData(android.net.Uri.parse("takvps-run://" + id + "/" + commandId));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getBroadcast(ctx, (id + " " + commandId).hashCode(), i, flags);
    }

    private static String shellQuote(String v) {
        return "'" + v.replace("'", "'\\''") + "'";
    }

    private static void toast(Context ctx, String msg) {
        try {
            Toast.makeText(ctx, msg, Toast.LENGTH_SHORT).show();
        } catch (Exception ignored) {
        }
    }
}
