package dev.takvps.takvps;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.widget.RemoteViews;

import java.util.HashMap;
import java.util.Map;

/**
 * Shared machinery for INTERACTIVE widget actions (v5):
 *
 *  - runCommand: run a mutating command over SSH with the right sudo-wrap,
 *    and re-render the owning widget with a notice line. Used by the
 *    Services switches, the Firewall toggle and (idea #5) undo.
 *  - snapshot/undo: a 30-second pre-action state store per widget id, so
 *    the follow-up render can offer a one-tap "Undo" row (idea #5).
 *
 * Two-tap confirm is RETAINED even with switches: a RemoteViews Switch
 * flip is one pocket-press away, so tap 1 only arms (renders "tap again to
 * run"), tap 2 runs. The switch visual state is only committed AFTER the
 * command succeeds — setCompoundButtonChecked drives it, checked means
 * "action done", unchecked means "pending".
 */
final class WidgetActions {

    /** One undoable action. `undoCmd` reverses it (best effort). */
    static final class Snapshot {
        final long at;
        final String kind;      // "restart" | "stop" | "fw"
        final String subject;   // unit / "ufw"
        final String cmd;
        final String undoCmd;
        final String describe;  // "nginx" — for the undo hint line

        Snapshot(long at, String kind, String subject, String cmd, String undoCmd, String describe) {
            this.at = at;
            this.kind = kind;
            this.subject = subject;
            this.cmd = cmd;
            this.undoCmd = undoCmd;
            this.describe = describe;
        }
    }

    private static final Map<Integer, Snapshot> PENDING = new HashMap<>();

    private static final long UNDO_WINDOW_MS = 30_000L;

    private WidgetActions() {
    }

    // ------------------------------------------------------------------
    // command execution
    // ------------------------------------------------------------------

    /** Run `cmd` as this server (sudo-wrapped for password auth), 20s cap.
     *  Returns null on transport failure (caller shows firstLine), or the
     *  exec Result otherwise. */
    static Ssh.Result runCommand(Server s, String cmd) {
        return "password".equals(s.auth) && s.password != null && !s.password.isEmpty()
                ? Ssh.exec(s, Ssh.sudoWrap(s, cmd), 20000, s.password)
                : Ssh.exec(s, cmd, 20000);
    }

    /** True when the switch UI path is available (RemoteViews
     *  setCompoundButtonChecked is API 31+). */
    static boolean switchesAvailable() {
        return Build.VERSION.SDK_INT >= 31;
    }

    // ------------------------------------------------------------------
    // undo store (idea #5)
    // ------------------------------------------------------------------

    /** Record what was just done, so the next render can offer Undo. */
    static void saveUndo(int id, String kind, String subject, String cmd, String undoCmd, String describe) {
        synchronized (PENDING) {
            if (PENDING.size() > 32) {
                PENDING.clear();            // paranoia: never grow unbounded
            }
            PENDING.put(id, new Snapshot(System.currentTimeMillis(), kind, subject,
                    cmd, undoCmd, describe));
        }
    }

    /** The still-valid undo offer, or null if none/expired (30s window). */
    static Snapshot takeUndo(int id) {
        synchronized (PENDING) {
            Snapshot sn = PENDING.remove(id);
            if (sn == null) {
                return null;
            }
            if (System.currentTimeMillis() - sn.at > UNDO_WINDOW_MS) {
                return null;                // too late — the offer lapses
            }
            return sn;
        }
    }

    /** Peek without consuming (for the render path). */
    static Snapshot peekUndo(int id) {
        synchronized (PENDING) {
            Snapshot sn = PENDING.get(id);
            if (sn == null || System.currentTimeMillis() - sn.at > UNDO_WINDOW_MS) {
                return null;
            }
            return sn;
        }
    }

    // ------------------------------------------------------------------
    // pending-intent factory (shared by switches + undo rows)
    // ------------------------------------------------------------------

    /** Broadcast PI to `cls` with ACTION + extras, unique data URI per
     *  payload so PendingIntent dedup never merges distinct taps. */
    static PendingIntent broadcast(Context ctx, Class<?> cls, String action,
                                   int id, Map<String, Object> extras, String dataPath) {
        Intent i = new Intent(ctx, cls);
        i.setAction(action);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        if (extras != null) {
            for (Map.Entry<String, Object> e : extras.entrySet()) {
                Object v = e.getValue();
                if (v instanceof String) {
                    i.putExtra(e.getKey(), (String) v);
                } else if (v instanceof Boolean) {
                    i.putExtra(e.getKey(), (Boolean) v);
                } else if (v instanceof Integer) {
                    i.putExtra(e.getKey(), (Integer) v);
                }
            }
        }
        i.setData(android.net.Uri.parse("takvps://" + dataPath));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getBroadcast(ctx, dataPath.hashCode(), i, flags);
    }

    /** Render a hint line into a text view (used for confirm/undo notices). */
    static void notice(RemoteViews v, int viewId, String text, int color) {
        v.setTextViewText(viewId, text);
        v.setTextColor(viewId, color);
    }
}
