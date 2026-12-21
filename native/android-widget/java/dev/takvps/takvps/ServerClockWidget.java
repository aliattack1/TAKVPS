package dev.takvps.takvps;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.widget.RemoteViews;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Server clock widget (2×2): the SERVER's local time + UTC offset + a
 * synced/unsynced flag — the ops tile nobody ships but every VPS admin
 * needs when cron jobs "run at the wrong time" (the server lives in UTC,
 * the admin doesn't). NEW gadget type.
 *
 * Timezone comes from one SSH read at config/refresh; between ticks the
 * widget computes the server clock from the PHONE clock + offset, so the
 * second-hand updates on every refresh tick without SSH. Set an interval
 * of 0 (manual) + tap for a battery-free desk clock — the render path
 * between SSH syncs costs nothing.
 */
public class ServerClockWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_clock;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.clock_time, "…");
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
                    v.setTextViewText(R.id.clock_time, "--:--");
                    v.setTextViewText(R.id.clock_zone, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Palette p = Palette.of(ctx, id);
                // epoch + zone name + offset in one exec; between syncs we
                // compute from the phone clock.
                Ssh.Result r = Ssh.exec(s,
                        "date +%s; date +%z; timedatectl show -p NTPSynchronized --value 2>/dev/null || echo -",
                        12000);
                String zone = WidgetPrefs.loadExtra(ctx, id, "zone", "");
                if (r.failed()) {
                    v.setTextViewText(R.id.clock_time, "--:--");
                    v.setTextColor(R.id.clock_time, p.crit());
                    v.setTextViewText(R.id.clock_zone,
                            s.credentialHint(ctx) + Ui.firstLine(r.transportErr));
                    v.setTextColor(R.id.clock_zone, p.crit());
                } else {
                    String[] ln = r.out.trim().split("\n");
                    long epoch = RemoteCmd.parseIntOr(ln.length > 0 ? ln[0] : "0", 0);
                    String offset = ln.length > 1 ? ln[1].trim() : "+0000";
                    String ntp = ln.length > 2 ? ln[2].trim() : "-";
                    long skewMs = epoch > 0 ? System.currentTimeMillis() / 1000L * 1000L - epoch * 1000L : 0;
                    WidgetPrefs.saveExtra(ctx, id, "skew", String.valueOf(skewMs));
                    WidgetPrefs.saveExtra(ctx, id, "offset", offset);
                    WidgetPrefs.saveExtra(ctx, id, "ntp", ntp);

                    renderTime(ctx, id, v, p, zone, offset, ntp);
                    Ui.stamp(ctx, id);
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private void renderTime(Context ctx, int id, RemoteViews v, Palette p,
                            String zone, String offset, String ntp) {
        String tzLabel = zone != null && !zone.isEmpty() ? zone : "UTC" + offset;
        // Display in the SERVER's zone: phone zones differ, so render UTC +
        // the server offset (the honest "what time is it THERE" tile).
        SimpleDateFormat hm = new SimpleDateFormat("HH:mm", Locale.US);
        SimpleDateFormat dt = new SimpleDateFormat("EEE d MMM", Locale.US);
        hm.setTimeZone(TimeZone.getTimeZone("UTC"));
        dt.setTimeZone(TimeZone.getTimeZone("UTC"));
        long serverNow = System.currentTimeMillis() + offsetMs(offset);
        v.setTextViewText(R.id.clock_time, hm.format(new Date(serverNow)));
        v.setTextColor(R.id.clock_time, p.text());
        v.setTextViewText(R.id.clock_date, dt.format(new Date(serverNow)));
        v.setTextColor(R.id.clock_date, p.muted());
        String ntpFlag = "yes".equals(ntp) ? " · NTP" : "no".equals(ntp) ? " · NTP off" : "";
        v.setTextViewText(R.id.clock_zone, tzLabel + ntpFlag);
        v.setTextColor(R.id.clock_zone, p.accentText());
    }

    static long offsetMs(String offset) {
        try {
            if (offset == null || offset.length() < 5) {
                return 0;
            }
            int sign = offset.charAt(0) == '-' ? -1 : 1;
            int h = Integer.parseInt(offset.substring(1, 3));
            int m = Integer.parseInt(offset.substring(3, 5));
            return sign * (h * 3600L + m * 60L) * 1000L;
        } catch (Exception e) {
            return 0;
        }
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_clock);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.clock_host,
                s == null ? ctx.getString(R.string.widget_label_clock) : s.label());
        v.setTextColor(R.id.clock_host, p.muted());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, ServerClockWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
