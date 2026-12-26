package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.os.Bundle;
import android.widget.RemoteViews;

import java.util.List;

/**
 * Metrics wide widget (4×3): the four bars PLUS a CPU/RAM sparkline built
 * from per-widget history (WidgetHistory ring buffer) — the home-screen
 * twin of the Monitor page's charts. Two samples per refresh would make the
 * line advance at 2× the wall-clock rate, so history is pushed once per
 * successful refresh only.
 */
public class MetricsWideWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_metrics_wide;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.mw_sub, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.mw_sub, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                String[] err = new String[1];
                Metrics m = Metrics.fetch(s, err);
                Palette p = Palette.of(ctx, id);
                if (m == null) {
                    v.setTextViewText(R.id.mw_sub,
                            s.credentialHint(ctx) + Ui.errText(ctx, err[0]));
                    v.setTextColor(R.id.mw_sub, p.crit());
                } else {
                    WidgetHistory.push(ctx, id, "cpu", m.cpu == null ? 0 : m.cpu);
                    WidgetHistory.push(ctx, id, "ram", m.ram == null ? 0 : m.ram);
                    Ui.stamp(ctx, id);

                    MetricsWidget.bindMetric(v, R.id.mw_cpu_value, R.id.mw_cpu_bar, m.cpu, p);
                    MetricsWidget.bindMetric(v, R.id.mw_ram_value, R.id.mw_ram_bar, m.ram, p);
                    MetricsWidget.bindMetric(v, R.id.mw_swap_value, R.id.mw_swap_bar, m.swap, p);
                    MetricsWidget.bindMetric(v, R.id.mw_disk_value, R.id.mw_disk_bar, m.disk, p);

                    // sparkline: density-aware width, fixed height
                    float density = ctx.getResources().getDisplayMetrics().density;
                    int w = Math.round(320 * density);
                    int h = Math.round(64 * density);
                    v.setImageViewBitmap(R.id.mw_spark, WidgetHistory.sparkline(
                            WidgetHistory.read(ctx, id, "cpu"),
                            WidgetHistory.read(ctx, id, "ram"),
                            // cpu=accentLine, ram=accentSoft (same hue family,
                            // lighter): series must not borrow the semantic
                            // warn/crit colors (Tufte: multifunctioning
                            // elements become puzzles). accentLine: the vivid
                            // tone-80 accents are 1.35-2.6:1 on light surfaces
                            // (WCAG 1.4.11 needs 3:1 for data lines).
                            w, h, p.accentLine(), p.accentSoft(), p.accentSoft(), p.track()));
                    v.setTextViewText(R.id.mw_sub, ctx.getString(R.string.widget_label_load) + m.fmtLoad()
                            + " · up " + MetricsWidget.fmtUp(m.uptimeH)
                            + " · " + Ui.ago(ctx, System.currentTimeMillis()));
                    v.setTextColor(R.id.mw_sub, p.muted());

                    // v5 (#3): trend arrows on CPU/RAM + disk days-to-full.
                    // Pure math over the same history the sparkline plots.
                    List<Integer> cpuHist = WidgetHistory.read(ctx, id, "cpu");
                    List<Integer> ramHist = WidgetHistory.read(ctx, id, "ram");
                    String cpuArrow = Trend.arrow(Trend.direction(cpuHist));
                    String ramArrow = Trend.arrow(Trend.direction(ramHist));
                    v.setTextViewText(R.id.mw_cpu_value,
                            (m.cpu == null ? "—" : m.cpu + "%") + " " + cpuArrow);
                    v.setTextViewText(R.id.mw_ram_value,
                            (m.ram == null ? "—" : m.ram + "%") + " " + ramArrow);
                    // disk: separate series (df % per refresh) → prediction
                    WidgetHistory.push(ctx, id, "disk", m.disk == null ? 0 : m.disk);
                    List<Integer> diskHist = WidgetHistory.read(ctx, id, "disk");
                    int interval = WidgetConfig.loadInterval(ctx, id);
                    int daysFull = Trend.capDays(Trend.daysToTarget(diskHist, 100, interval));
                    if (daysFull > 0) {
                        String pred = ctx.getString(R.string.widget_pred_disk_full, daysFull);
                        v.setTextViewText(R.id.mw_disk_value,
                                (m.disk == null ? "—" : m.disk + "%") + " · " + pred);
                        v.setTextColor(R.id.mw_disk_value, daysFull <= 7 ? p.warn() : p.text());
                    } else if (m.disk != null) {
                        v.setTextViewText(R.id.mw_disk_value, m.disk + "% "
                                + Trend.arrow(Trend.direction(diskHist)));
                    }
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics_wide);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.mw_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setTextColor(R.id.mw_host, p.text());
        v.setTextColor(R.id.mw_sub, p.muted());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, MetricsWideWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }

    /** Option APIs kept for the config activity (resize-aware rendering). */
    static boolean compact(Context ctx, int id) {
        return WidgetPrefs.loadCompact(ctx, id);
    }

    static void onOptionsChanged(Context ctx, int id, Bundle opts) {
        // resize → nothing history-dependent to reload; next tick re-renders
        AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
        new MetricsWideWidget().refresh(ctx, mgr, id);
    }
}
