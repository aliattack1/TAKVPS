package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Firewall widget (4×2): backend + state at a glance — the same detection
 * command the app's Firewall page uses (ufw/firewalld/nft/iptables), plus
 * UFW's active/inactive state when present.
 *
 * v5 (idea #1): on API 31+ with UFW detected, an on/off Switch enables /
 * disables the firewall (`ufw enable` / `ufw disable`, sudo-wrapped, two-tap
 * armed like Services — the switch only commits after the command succeeds).
 * v5 (idea #5): a successful toggle offers 30-second Undo in the footer.
 */
public class FirewallWidget extends BaseWidget {
    private static final String CMD =
            "b=$(for t in ufw firewall-cmd nft iptables; do command -v $t >/dev/null 2>&1 "
            + "&& echo $t && break; done); echo backend=$b; "
            + "command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | head -1";

    @Override
    int layout() {
        return R.layout.widget_firewall;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.fw_state, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.fw_state, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, CMD, 15000);
                if (r.failed()) {
                    v.setTextViewText(R.id.fw_state,
                            s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
                    v.setTextColor(R.id.fw_state, p.crit());
                    mgr.updateAppWidget(id, v);
                    schedule(ctx, id);
                    return;
                }
                String backend = "";
                String ufwLine = "";
                for (String line : r.out.split("\n")) {
                    String t = line.trim();
                    if (t.startsWith("backend=")) {
                        backend = t.substring(8);
                    } else if (!t.isEmpty() && ufwLine.isEmpty() && !t.startsWith("backend")) {
                        ufwLine = t;
                    }
                }
                boolean active = ufwLine.toLowerCase().contains("active")
                        && !ufwLine.toLowerCase().contains("inactive");
                String state;
                int color;
                if (backend.isEmpty()) {
                    state = ctx.getString(R.string.widget_fw_none);
                    color = p.warn();
                } else if ("ufw".equals(backend)) {
                    state = "UFW · " + ctx.getString(active
                            ? R.string.widget_fw_active : R.string.widget_fw_inactive);
                    color = active ? p.ok() : p.warn();
                } else if ("firewall-cmd".equals(backend)) {
                    state = "firewalld";
                    color = p.ok();              // state query needs sudo; presence is enough
                } else {
                    state = backend;
                    color = p.ok();
                }
                v.setTextViewText(R.id.fw_state, state);
                v.setTextColor(R.id.fw_state, color);
                v.setTextViewText(R.id.fw_detail,
                        "backend: " + (backend.isEmpty() ? "—" : backend));
                v.setTextColor(R.id.fw_detail, p.muted());

                // ---- interactive switch (API 31+ + UFW only) ----
                if (WidgetActions.switchesAvailable() && "ufw".equals(backend)) {
                    v.setTextViewText(R.id.fw_switch, ctx.getString(R.string.widget_fw_switch_label));
                    v.setTextColor(R.id.fw_switch, p.text());
                    v.setCompoundButtonChecked(R.id.fw_switch, active);
                    v.setOnClickPendingIntent(R.id.fw_switch,
                            togglePendingIntent(ctx, id, active, false));
                } else {
                    v.setTextViewText(R.id.fw_switch, "");
                }

                Ui.stamp(ctx, id);
                v.setTextViewText(R.id.fw_stamp, Ui.ago(ctx, System.currentTimeMillis()));
                v.setTextColor(R.id.fw_stamp, p.muted());
                bindUndoRow(ctx, v, p, id);
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    // ------------------------------------------------------------------
    // toggle + undo handling
    // ------------------------------------------------------------------

    /** Two-tap: tap 1 arms (notice), tap 2 runs ufw enable/disable. */
    static void onToggleTap(Context ctx, AppWidgetManager mgr, int id, boolean toActive, boolean confirm) {
        if (!confirm) {
            RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_firewall);
            String verb = toActive
                    ? ctx.getString(R.string.widget_fw_enable)
                    : ctx.getString(R.string.widget_fw_disable);
            WidgetActions.notice(v, R.id.fw_stamp, verb + "?", 0xFFF59E0B);
            v.setOnClickPendingIntent(R.id.fw_switch,
                    togglePendingIntent(ctx, id, toActive, true));
            mgr.updateAppWidget(id, v);
            return;
        }
        Server s = serverOf(ctx, id);
        if (s == null) {
            return;
        }
        String cmd = toActive ? "ufw enable" : "ufw disable";
        Ssh.Result r = WidgetActions.runCommand(s, cmd);
        String verb = toActive
                ? ctx.getString(R.string.widget_fw_enable)
                : ctx.getString(R.string.widget_fw_disable);
        String notice = r.failed() ? Ui.firstLine(r.transportErr)
                : r.ok() ? ctx.getString(R.string.widget_fw_toggled, verb)
                : ctx.getString(R.string.widget_fw_toggle_failed, verb);
        if (!r.failed() && r.ok()) {
            String undo = toActive ? "ufw disable" : "ufw enable";
            WidgetActions.saveUndo(id, "fw", "ufw", cmd, undo, verb);
        }
        new FirewallWidget().refresh(ctx, mgr, id);
    }

    static void onUndoTap(Context ctx, AppWidgetManager mgr, int id) {
        WidgetActions.Snapshot sn = WidgetActions.takeUndo(id);
        if (sn == null) {
            new FirewallWidget().refresh(ctx, mgr, id);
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
        new FirewallWidget().refresh(ctx, mgr, id);
    }

    static android.app.PendingIntent togglePendingIntent(Context ctx, int id,
                                                          boolean toActive, boolean confirm) {
        java.util.Map<String, Object> extras = new java.util.HashMap<>();
        extras.put("to_active", toActive);
        extras.put(EXTRA_CONFIRM, confirm);
        return WidgetActions.broadcast(ctx, FirewallWidget.class, ACTION_TOGGLE, id, extras,
                "fw/" + id + "/" + toActive + "/" + confirm);
    }

    static android.app.PendingIntent undoPendingIntent(Context ctx, int id) {
        WidgetActions.Snapshot sn = WidgetActions.peekUndo(id);
        long token = sn != null ? sn.at : System.currentTimeMillis();
        return WidgetActions.broadcast(ctx, FirewallWidget.class, ACTION_UNDO, id, null,
                "fwundo/" + id + "/" + token);
    }

    /** Render the "Undo enable?" row when a fresh offer exists. */
    private void bindUndoRow(Context ctx, RemoteViews v, Palette p, int id) {
        WidgetActions.Snapshot sn = WidgetActions.peekUndo(id);
        if (sn == null) {
            return;
        }
        WidgetActions.notice(v, R.id.fw_stamp,
                ctx.getString(R.string.widget_undo_hint, sn.describe), p.accentText());
        v.setOnClickPendingIntent(R.id.fw_stamp, undoPendingIntent(ctx, id));
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_firewall);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.fw_host,
                s == null ? ctx.getString(R.string.widget_label_firewall) : s.label());
        v.setTextColor(R.id.fw_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, FirewallWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
