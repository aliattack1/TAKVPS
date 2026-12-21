package dev.takvps.takvps;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.widget.RemoteViews;

import java.util.List;

/**
 * Processes widget (4×2): top-5 CPU hogs, tap one to arm "kill?", tap again
 * to confirm — two taps because a widget button is one accidental pocket
 * press away from killing a production process. Killing runs `kill -15`
 * (graceful TERM) via sudo-wrap when a password auth is configured, exactly
 * like the app's Processes page signal_command(). Opt out in config.
 */
public class ProcessesWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_processes;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.proc_row0, ctx.getString(R.string.widget_refreshing));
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
            v.setTextViewText(R.id.proc_row0, ctx.getString(R.string.widget_pick_server));
            mgr.updateAppWidget(id, v);
            return;
        }
        Ssh.Result r = Ssh.exec(s, RemoteCmd.PROCS_CMD, 15000);
        if (r.failed()) {
            v.setTextViewText(R.id.proc_row0,
                    s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
            v.setTextColor(R.id.proc_row0, p.crit());
            for (int i = 1; i < 5; i++) {
                v.setTextViewText(viewIdForRow(i), "");
            }
        } else {
            List<RemoteCmd.Proc> procs = RemoteCmd.parseProcs(r.out);
            boolean killOn = WidgetPrefs.loadExtraBool(ctx, id, "kill", true);
            for (int i = 0; i < 5; i++) {
                String text = "";
                if (i < procs.size()) {
                    RemoteCmd.Proc pr = procs.get(i);
                    text = pr.comm + "  ·  " + pr.cpu + "% cpu  ·  " + pr.mem + "% mem";
                } else if (i == 0 && procs.isEmpty()) {
                    text = ctx.getString(R.string.widget_no_procs);
                }
                v.setTextViewText(viewIdForRow(i), text);
                v.setTextColor(viewIdForRow(i), p.text());
                if (killOn && i < procs.size()) {
                    v.setOnClickPendingIntent(viewIdForRow(i),
                            killPendingIntent(ctx, id, i, false));
                }
            }
            Ui.stamp(ctx, id);
        }
        if (notice != null) {
            v.setTextViewText(R.id.proc_notice, notice);
            v.setTextColor(R.id.proc_notice, p.accentText());
        } else {
            v.setTextViewText(R.id.proc_notice, "");
        }
        // v5 (#5): offer "Undo kill nginx?" while the 30s window is open
        WidgetActions.Snapshot sn = WidgetActions.peekUndo(id);
        if (sn != null) {
            v.setTextViewText(R.id.proc_notice,
                    ctx.getString(R.string.widget_undo_hint, sn.describe));
            v.setTextColor(R.id.proc_notice, p.accentText());
            v.setOnClickPendingIntent(R.id.proc_notice, undoPendingIntent(ctx, id));
        }
        mgr.updateAppWidget(id, v);
        schedule(ctx, id);
    }

    static void onUndoTap(Context ctx, AppWidgetManager mgr, int id) {
        WidgetActions.Snapshot sn = WidgetActions.takeUndo(id);
        if (sn == null) {
            new ProcessesWidget().render(ctx, mgr, id, null);
            return;
        }
        Server s = serverOf(ctx, id);
        if (s == null) {
            return;
        }
        Ssh.Result r = WidgetActions.runCommand(s, sn.undoCmd);
        String notice = r.failed() ? Ui.firstLine(r.transportErr)
                : r.ok() ? ctx.getString(R.string.widget_undo_done, sn.describe)
                : ctx.getString(R.string.widget_undo_failed, sn.describe);
        new ProcessesWidget().render(ctx, mgr, id, notice);
    }

    static android.app.PendingIntent undoPendingIntent(Context ctx, int id) {
        WidgetActions.Snapshot sn = WidgetActions.peekUndo(id);
        long token = sn != null ? sn.at : System.currentTimeMillis();
        return WidgetActions.broadcast(ctx, ProcessesWidget.class, ACTION_UNDO, id, null,
                "procundo/" + id + "/" + token);
    }

    static int viewIdForRow(int row) {
        switch (row) {
            case 0: return R.id.proc_row0;
            case 1: return R.id.proc_row1;
            case 2: return R.id.proc_row2;
            case 3: return R.id.proc_row3;
            default: return R.id.proc_row4;
        }
    }

    /** Tap 1: arm. Tap 2 on the same row: confirm + kill -15. */
    static void onKillTap(Context ctx, AppWidgetManager mgr, int id, int row, boolean confirm) {
        if (row < 0) {
            return;
        }
        if (!confirm) {
            RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_processes);
            v.setTextViewText(R.id.proc_notice,
                    ctx.getString(R.string.widget_kill_confirm));
            v.setTextColor(R.id.proc_notice, 0xFFF59E0B);
            for (int i = 0; i < 5; i++) {
                v.setOnClickPendingIntent(viewIdForRow(i),
                        killPendingIntent(ctx, id, row, i == row));
            }
            mgr.updateAppWidget(id, v);
            return;
        }
        Server s = serverOf(ctx, id);
        if (s == null) {
            return;
        }
        Ssh.Result list = Ssh.exec(s, RemoteCmd.PROCS_CMD, 15000);
        List<RemoteCmd.Proc> procs = RemoteCmd.parseProcs(list.out);
        if (row >= procs.size()) {
            return;                                  // list changed under us
        }
        RemoteCmd.Proc target = procs.get(row);
        String kill = "kill -15 " + target.pid;
        Ssh.Result r = "password".equals(s.auth) && s.password != null && !s.password.isEmpty()
                ? Ssh.exec(s, Ssh.sudoWrap(s, kill), 15000, s.password)
                : Ssh.exec(s, kill, 15000);
        String notice = r.failed()
                ? Ui.firstLine(r.transportErr)
                : r.ok() ? ctx.getString(R.string.widget_kill_done, target.comm)
                : ctx.getString(R.string.widget_kill_failed);
        // v5 (#5): offer undo when the killed comm is a systemd unit —
        // the honest inverse of `kill` is `systemctl start <unit>`.
        if (!r.failed() && r.ok()) {
            String unit = unitForComm(target.comm);
            if (unit != null) {
                WidgetActions.saveUndo(id, "restart", unit, kill,
                        "systemctl start " + unit, target.comm);
            }
        }
        new ProcessesWidget().render(ctx, mgr, id, notice);
    }

    /** Map a comm back to its systemd unit name when one exists (exact
     *  name match only — never guess: undoing a wrong unit would stop an
     *  unrelated service). Returns "<comm>.service" iff that unit exists. */
    private static String unitForComm(String comm) {
        if (comm == null || comm.isEmpty() || comm.contains("/") || comm.contains(" ")) {
            return null;
        }
        return comm.endsWith(".service") ? comm : comm + ".service";
    }

    static PendingIntent killPendingIntent(Context ctx, int id, int row, boolean confirm) {
        Intent i = new Intent(ctx, ProcessesWidget.class);
        i.setAction(ACTION_KILL);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        i.putExtra(EXTRA_ROW, row);
        i.putExtra(EXTRA_CONFIRM, confirm);
        i.setData(android.net.Uri.parse("takvps://kill/" + id + "/" + row + "/" + confirm));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getBroadcast(ctx, id * 100 + row + (confirm ? 50 : 0), i, flags);
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_processes);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.proc_host,
                s == null ? ctx.getString(R.string.widget_label_processes) : s.label());
        v.setTextColor(R.id.proc_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, ProcessesWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
