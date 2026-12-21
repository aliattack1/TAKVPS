package dev.takvps.takvps;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;

/**
 * Common machinery for all TAKVPS widgets:
 *
 *  - self-scheduled refresh: Android's updatePeriodMillis has a 30-minute
 *    floor, but users want "every few seconds". Each widget schedules its
 *    own AlarmManager setExactAndAllowWhileIdle tick at its configured
 *    interval (min 15s — tighter would burn battery and hammer the VPS).
 *  - tap-to-refresh: the widget root refreshes immediately.
 *  - all SSH runs on one shared background thread.
 *  - per-variant rendering lives in the subclasses: {@link #render} maps a
 *    fetch result to RemoteViews.
 *
 * Data flow per tick: load server config → run the variant's commands over
 * one reusable SSH session → parse → render → schedule the next tick.
 */
abstract class BaseWidget extends AppWidgetProvider {
    static final String ACTION_REFRESH = "dev.takvps.takvps.WIDGET_REFRESH";
    static final String ACTION_RUN = "dev.takvps.takvps.WIDGET_RUN";
    /** Processes widget: kill the Nth process (two-tap confirm). */
    static final String ACTION_KILL = "dev.takvps.takvps.WIDGET_KILL";
    /** Services widget: restart a failed unit (two-tap confirm). */
    static final String ACTION_UNIT = "dev.takvps.takvps.WIDGET_UNIT";
    /** v5 (#1): compound-switch taps (Services rows, Firewall toggle). */
    static final String ACTION_SWITCH = "dev.takvps.takvps.WIDGET_SWITCH";
    /** v5 (#1): Firewall enable/disable two-tap. */
    static final String ACTION_TOGGLE = "dev.takvps.takvps.WIDGET_TOGGLE";
    /** v5 (#5): 30-second undo of a just-run action. */
    static final String ACTION_UNDO = "dev.takvps.takvps.WIDGET_UNDO";
    /** Per-widget command to run (Commands widget button tap). */
    static final String EXTRA_COMMAND_ID = "command_id";
    /** Row index / unit name payload for KILL + UNIT. */
    static final String EXTRA_ROW = "row";
    static final String EXTRA_UNIT = "unit";
    /** Second tap of the confirm pair? */
    static final String EXTRA_CONFIRM = "confirm";

    private static HandlerThread sThread;
    static Handler bg;

    /** Subclass providers, for scheduling all widget kinds on boot. */
    static final Class<?>[] PROVIDERS = {
            MetricsWidget.class, MetricsBarWidget.class, MetricsRingWidget.class,
            MetricsWideWidget.class, DockerWidget.class, DockerWideWidget.class,
            CommandsWidget.class, GamesWidget.class, FirewallWidget.class,
            StatusWidget.class, FleetWidget.class, HealthWidget.class,
            UpdatesWidget.class, CertsWidget.class, ProcessesWidget.class,
            NetWidget.class, ServicesWidget.class, LogWatchWidget.class,
            ServerClockWidget.class,
    };

    // ------------------------------------------------------------------
    // subclass API
    // ------------------------------------------------------------------

    /** The layout resource for this widget kind. */
    abstract int layout();

    /** Fetch (background thread) + render one widget. */
    abstract void refresh(final Context ctx, final AppWidgetManager mgr, final int id);

    // ------------------------------------------------------------------
    // framework callbacks
    // ------------------------------------------------------------------

    @Override
    public void onUpdate(Context context, AppWidgetManager mgr, int[] appWidgetIds) {
        for (int id : appWidgetIds) {
            bindBusy(context, mgr, id);
            refresh(context, mgr, id);
            schedule(context, id);
        }
    }

    @Override
    public void onReceive(final Context context, Intent intent) {
        super.onReceive(context, intent);
        String action = intent.getAction();
        if (ACTION_REFRESH.equals(action)) {
            int id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                    AppWidgetManager.INVALID_APPWIDGET_ID);
            final int[] ids = id != AppWidgetManager.INVALID_APPWIDGET_ID
                    ? new int[]{id} : allIds(context);
            if (ids.length > 0) {
                final AppWidgetManager mgr = AppWidgetManager.getInstance(context);
                for (int w : ids) {
                    bindBusy(context, mgr, w);
                }
                post(new Runnable() {
                    @Override
                    public void run() {
                        for (int w : ids) {
                            refresh(context, mgr, w);
                        }
                    }
                });
            }
        } else if (ACTION_RUN.equals(action)) {
            final int id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                    AppWidgetManager.INVALID_APPWIDGET_ID);
            final String cmdId = intent.getStringExtra(EXTRA_COMMAND_ID);
            if (id != AppWidgetManager.INVALID_APPWIDGET_ID) {
                final Context app = context.getApplicationContext();
                post(new Runnable() {
                    @Override
                    public void run() {
                        CommandsWidget.runNow(app, id, cmdId);
                    }
                });
            }
        } else if (ACTION_KILL.equals(action) || ACTION_UNIT.equals(action)
                || ACTION_SWITCH.equals(action)) {
            // Processes kill / Services unit-restart / v5 switch taps: routed
            // to the owning provider class so the pending intents stay per-receiver.
            final int id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                    AppWidgetManager.INVALID_APPWIDGET_ID);
            final int row = intent.getIntExtra(EXTRA_ROW, -1);
            final String unit = intent.getStringExtra(EXTRA_UNIT);
            final boolean confirm = intent.getBooleanExtra(EXTRA_CONFIRM, false);
            if (id != AppWidgetManager.INVALID_APPWIDGET_ID) {
                final Context app = context.getApplicationContext();
                final AppWidgetManager mgr = AppWidgetManager.getInstance(app);
                post(new Runnable() {
                    @Override
                    public void run() {
                        if (ACTION_KILL.equals(action)) {
                            ProcessesWidget.onKillTap(app, mgr, id, row, confirm);
                        } else if (ACTION_SWITCH.equals(action)) {
                            // v5: a switch tap IS a unit tap (same two-tap flow)
                            ServicesWidget.onUnitTap(app, mgr, id, unit, confirm);
                        } else {
                            ServicesWidget.onUnitTap(app, mgr, id, unit, confirm);
                        }
                    }
                });
            }
        } else if (ACTION_TOGGLE.equals(action)) {
            final int id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                    AppWidgetManager.INVALID_APPWIDGET_ID);
            final boolean toActive = intent.getBooleanExtra("to_active", false);
            final boolean confirm = intent.getBooleanExtra(EXTRA_CONFIRM, false);
            if (id != AppWidgetManager.INVALID_APPWIDGET_ID) {
                final Context app = context.getApplicationContext();
                final AppWidgetManager mgr = AppWidgetManager.getInstance(app);
                post(new Runnable() {
                    @Override
                    public void run() {
                        FirewallWidget.onToggleTap(app, mgr, id, toActive, confirm);
                    }
                });
            }
        } else if (ACTION_UNDO.equals(action)) {
            final int id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                    AppWidgetManager.INVALID_APPWIDGET_ID);
            if (id != AppWidgetManager.INVALID_APPWIDGET_ID) {
                final Context app = context.getApplicationContext();
                final AppWidgetManager mgr = AppWidgetManager.getInstance(app);
                post(new Runnable() {
                    @Override
                    public void run() {
                        // Undo lands on the provider that owns the widget id
                        // by kind: Services units, Firewall toggles, Process kills.
                        Class<?> k = BaseWidget.this.getClass();
                        if (k == FirewallWidget.class) {
                            FirewallWidget.onUndoTap(app, mgr, id);
                        } else if (k == ProcessesWidget.class) {
                            ProcessesWidget.onUndoTap(app, mgr, id);
                        } else {
                            ServicesWidget.onUndoTap(app, mgr, id);
                        }
                    }
                });
            }
        } else if ("android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED".equals(action)) {
            // SCHEDULE_EXACT_ALARM granted again after a revoke: exact alarms
            // were canceled system-wide; re-arm every widget so refresh
            // returns to exact timing (docs: respond by rescheduling, same as
            // BOOT_COMPLETED).
            for (Class<?> cls : PROVIDERS) {
                ComponentName cn = new ComponentName(context, cls);
                int[] ids = AppWidgetManager.getInstance(context)
                        .getAppWidgetIds(cn);
                for (int w : ids) {
                    schedule(context, w);
                }
            }
        } else if (Intent.ACTION_BOOT_COMPLETED.equals(action)) {
            // Re-schedule every widget's alarm after reboot (alarms don't
            // survive a restart).
            for (Class<?> cls : PROVIDERS) {
                ComponentName cn = new ComponentName(context, cls);
                int[] ids = AppWidgetManager.getInstance(context).getAppWidgetIds(cn);
                for (int id : ids) {
                    schedule(context, id);
                }
            }
        }
    }

    @Override
    public void onDeleted(Context context, int[] appWidgetIds) {
        for (int id : appWidgetIds) {
            cancel(context, id);
            WidgetConfig.clear(context, id);
            WidgetHistory.clear(context, id);
        }
    }

    // ------------------------------------------------------------------
    // refresh scheduling
    // ------------------------------------------------------------------

    /** Schedule the next self-refresh tick for one widget. */
    void schedule(Context ctx, int id) {
        int seconds = WidgetConfig.loadInterval(ctx, id);
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = tickPendingIntent(ctx, id);
        am.cancel(pi);
        if (seconds <= 0) {
            return;                                // manual mode: tap only
        }
        long at = System.currentTimeMillis() + seconds * 1000L;
        boolean exactOk = true;
        if (Build.VERSION.SDK_INT >= 31) {
            try {                                   // SCHEDULE_EXACT_ALARM granted?
                exactOk = am.canScheduleExactAlarms();
            } catch (Exception ignored) {           // paranoia on odd ROMs
                exactOk = true;
            }
        }
        try {
            if (exactOk) {
                // Fires even in Doze; re-arms itself on every tick.
                am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            } else {
                // Android 12+ without the exact-alarm permission: inexact
                // but still works (may lag by a few minutes in Doze).
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            }
        } catch (SecurityException se) {
            am.setRepeating(AlarmManager.RTC_WAKEUP, at, seconds * 1000L, pi);
        }
    }

    private void cancel(Context ctx, int id) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        am.cancel(tickPendingIntent(ctx, id));
    }

    private PendingIntent tickPendingIntent(Context ctx, int id) {
        Intent i = new Intent(ctx, getClass());
        i.setAction(ACTION_REFRESH);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        i.setData(android.net.Uri.parse("takvps://" + id));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getBroadcast(ctx, id, i, flags);
    }

    // ------------------------------------------------------------------
    // shared helpers
    // ------------------------------------------------------------------

    /** Tap-to-refresh PendingIntent for the widget root. */
    static PendingIntent refreshPendingIntent(Context ctx, int id, Class<?> cls) {
        Intent i = new Intent(ctx, cls);
        i.setAction(ACTION_REFRESH);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        i.setData(android.net.Uri.parse("takvps://" + id));
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getBroadcast(ctx, id, i, flags);
    }

    /** Settings-gear PendingIntent (the small button in the corner). */
    static PendingIntent settingsPendingIntent(Context ctx, int id) {
        return WidgetConfigActivity.pendingIntent(ctx, id);
    }

    int[] allIds(Context ctx) {
        return AppWidgetManager.getInstance(ctx)
                .getAppWidgetIds(new ComponentName(ctx, getClass()));
    }

    static synchronized void post(Runnable r) {
        if (sThread == null) {
            sThread = new HandlerThread("takvps-widget");
            sThread.start();
            bg = new Handler(sThread.getLooper());
        }
        bg.post(r);
    }

    /** The busy state shown while a refresh runs (subclass layout ids). */
    abstract void bindBusy(Context ctx, AppWidgetManager mgr, int id);

    /** The server this widget is bound to, or null (renders a hint). */
    static Server serverOf(Context ctx, int id) {
        String sid = WidgetConfig.loadServer(ctx, id);
        return sid == null ? null : ServerStore.findServer(ctx, sid);
    }
}
