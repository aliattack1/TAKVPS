package dev.takvps.takvps;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.widget.RemoteViews;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Services widget (4×2): failed systemd units with a restart control each —
 * the fastest path from "site is down" to "systemctl restart nginx".
 *
 * v5 (idea #1): on API 31+ each failed unit renders as a real RemoteViews
 * Switch (setCompoundButtonChecked). The switch visual state commits only
 * AFTER the command succeeds, so a failed restart never shows a lie.
 * A12- keeps the classic two-tap text rows.
 *
 * v5 (idea #5): a successful restart offers a 30-second "Undo" row —
 * undoing runs `systemctl stop` (the inverse of restart for a unit that
 * was failed; stopping is the safe direction — a failed unit wasn't
 * running anyway).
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
        if (WidgetActions.switchesAvailable()) {
            v.setTextViewText(R.id.svc_switch0, ctx.getString(R.string.widget_refreshing));
        }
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
        boolean switches = WidgetActions.switchesAvailable();
        if (s == null) {
            v.setTextViewText(switches ? R.id.svc_switch0 : R.id.svc_row0,
                    ctx.getString(R.string.widget_pick_server));
            mgr.updateAppWidget(id, v);
            return;
        }
        Ssh.Result r = Ssh.exec(s, RemoteCmd.SERVICES_CMD, 15000);
        if (r.failed()) {
            String err = s.credentialHint(ctx) + Ui.firstLine(r.transportErr);
            v.setTextViewText(switches ? R.id.svc_switch0 : R.id.svc_row0, err);
            v.setTextColor(switches ? R.id.svc_switch0 : R.id.svc_row0, p.crit());
            for (int i = 1; i < 4; i++) {
                if (!switches) {
                    v.setTextViewText(rowView(i), "");
                }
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
                String unit = i < failed.size() ? failed.get(i)[0] : null;
                if (unit != null) {
                    text = "○ " + unit;
                } else if (i == 0 && failed.isEmpty()) {
                    text = ctx.getString(R.string.widget_svc_none_failed);
                }
                if (switches) {
                    bindSwitchRow(ctx, id, v, p, i, unit, text);
                } else {
                    v.setTextViewText(rowView(i), text);
                    v.setTextColor(rowView(i), failed.isEmpty() ? p.muted() : p.crit());
                    if (unit != null) {
                        v.setOnClickPendingIntent(rowView(i),
                                unitPendingIntent(ctx, id, unit, false));
                    }
                }
            }
            v.setTextViewText(R.id.svc_hint,
                    failed.isEmpty() ? "" : ctx.getString(R.string.widget_svc_restart_hint));
            v.setTextColor(R.id.svc_hint, p.muted());
            Ui.stamp(ctx, id);
        }
        if (notice != null) {
            v.setTextViewText(R.id.svc_hint, notice);
            v.setTextColor(R.id.svc_hint, p.accentText());
        }
        bindUndoRow(ctx, v, p, id);
        mgr.updateAppWidget(id, v);
        schedule(ctx, id);
    }

    /** One switch row: label = unit name; check state only after success. */
    private void bindSwitchRow(Context ctx, int id, RemoteViews v, Palette p,
                                int i, String unit, String fallbackText) {
        int view = switchView(i);
        if (unit == null) {
            v.setTextViewText(view, i == 0 ? fallbackText : "");
            v.setTextColor(view, p.muted());
            v.setCompoundButtonChecked(view, false);
            return;
        }
        v.setTextViewText(view, unit);
        v.setTextColor(view, p.crit());
        // unchecked until the restart actually ran (arm state renders "tap again")
        v.setCompoundButtonChecked(view, false);
        v.setOnClickPendingIntent(view, switchPendingIntent(ctx, id, unit, false));
    }

    static int rowView(int row) {
        switch (row) {
            case 0: return R.id.svc_row0;
            case 1: return R.id.svc_row1;
            case 2: return R.id.svc_row2;
            default: return R.id.svc_row3;
        }
    }

    static int switchView(int row) {
        switch (row) {
            case 0: return R.id.svc_switch0;
            case 1: return R.id.svc_switch1;
            case 2: return R.id.svc_switch2;
            default: return R.id.svc_switch3;
        }
    }

    // ------------------------------------------------------------------
    // tap handling (both UIs)
    // ------------------------------------------------------------------

    /** Entry for both the old text-row taps and the new switch taps. */
    static void onUnitTap(Context ctx, AppWidgetManager mgr, int id, String unit, boolean confirm) {
        if (unit == null || unit.isEmpty()) {
            return;
        }
        if (!confirm) {
            RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_services);
            v.setTextViewText(R.id.svc_hint, ctx.getString(R.string.widget_svc_confirm, unit));
            v.setTextColor(R.id.svc_hint, 0xFFF59E0B);
            v.setOnClickPendingIntent(WidgetActions.switchesAvailable()
                            ? switchView(0) : R.id.svc_row0,
                    unitPendingIntent(ctx, id, unit, true));
            mgr.updateAppWidget(id, v);
            return;
        }
        Server s = serverOf(ctx, id);
        if (s == null) {
            return;
        }
        Ssh.Result r = WidgetActions.runCommand(s, "systemctl restart " + unit);
        String notice = r.failed() ? Ui.firstLine(r.transportErr)
                : r.ok() ? ctx.getString(R.string.widget_svc_restarted, unit)
                : ctx.getString(R.string.widget_svc_restart_failed, unit);
        if (!r.failed() && r.ok()) {
            WidgetActions.saveUndo(id, "restart", unit, "systemctl restart " + unit,
                    "systemctl stop " + unit, unit);
        }
        new ServicesWidget().render(ctx, mgr, id, notice);
    }

    // ------------------------------------------------------------------
    // undo (idea #5)
    // ------------------------------------------------------------------

    /** Render the "Undo restart nginx?" row when a fresh offer exists. */
    private void bindUndoRow(Context ctx, RemoteViews v, Palette p, int id) {
        WidgetActions.Snapshot sn = WidgetActions.peekUndo(id);
        if (sn == null) {
            return;
        }
        WidgetActions.notice(v, R.id.svc_hint,
                ctx.getString(R.string.widget_undo_hint, sn.describe), p.accentText());
        v.setOnClickPendingIntent(R.id.svc_hint, undoPendingIntent(ctx, id));
    }

    /** ACTION_UNDO tap: run the stored undo command, then re-render. */
    static void onUndoTap(Context ctx, AppWidgetManager mgr, int id) {
        WidgetActions.Snapshot sn = WidgetActions.takeUndo(id);
        if (sn == null) {
            new ServicesWidget().render(ctx, mgr, id, null);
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
        new ServicesWidget().render(ctx, mgr, id, notice);
    }

    static PendingIntent unitPendingIntent(Context ctx, int id, String unit, boolean confirm) {
        Map<String, Object> extras = new HashMap<>();
        extras.put(EXTRA_UNIT, unit);
        extras.put(EXTRA_CONFIRM, confirm);
        return WidgetActions.broadcast(ctx, ServicesWidget.class, ACTION_UNIT, id, extras,
                "unit/" + id + "/" + unit + "/" + confirm);
    }

    static PendingIntent switchPendingIntent(Context ctx, int id, String unit, boolean confirm) {
        Map<String, Object> extras = new HashMap<>();
        extras.put(EXTRA_UNIT, unit);
        extras.put(EXTRA_CONFIRM, confirm);
        return WidgetActions.broadcast(ctx, ServicesWidget.class, ACTION_SWITCH, id, extras,
                "sw/" + id + "/" + unit + "/" + confirm);
    }

    static PendingIntent undoPendingIntent(Context ctx, int id) {
        WidgetActions.Snapshot sn = WidgetActions.peekUndo(id);
        long token = sn != null ? sn.at : System.currentTimeMillis();
        return WidgetActions.broadcast(ctx, ServicesWidget.class, ACTION_UNDO, id, null,
                "undo/" + id + "/" + token);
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
