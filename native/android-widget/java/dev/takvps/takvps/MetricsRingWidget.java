package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

/**
 * Metrics ring widget (2×2): CPU and RAM as donut gauges drawn with the
 * same android.graphics stack as the sparkline — ProgressBar bars need a
 * full row each, rings read better in a square.
 */
public class MetricsRingWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_metrics_ring;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.ring_sub, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.ring_sub, ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                String[] err = new String[1];
                Metrics m = Metrics.fetch(s, err);
                if (m == null) {
                    v.setTextViewText(R.id.ring_sub,
                            s.credentialHint(ctx) + Ui.firstLine(err[0]));
                    v.setTextColor(R.id.ring_sub, Palette.of(ctx, id).crit());
                } else {
                    Palette p = Palette.of(ctx, id);
                    boolean compact = WidgetPrefs.loadCompact(ctx, id);
                    int px = compact ? 96 : 132;
                    v.setImageViewBitmap(R.id.ring_cpu, ring(m.cpu, px, p));
                    v.setImageViewBitmap(R.id.ring_ram, ring(m.ram, px, p));
                    v.setTextViewText(R.id.ring_cpu_value, Ui.pct(m.cpu));
                    v.setTextColor(R.id.ring_cpu_value, p.text());
                    v.setTextViewText(R.id.ring_ram_value, Ui.pct(m.ram));
                    v.setTextColor(R.id.ring_ram_value, p.text());
                    v.setTextViewText(R.id.ring_sub, ctx.getString(R.string.widget_label_load) + m.fmtLoad()
                            + " · up " + MetricsWidget.fmtUp(m.uptimeH)
                            + " · " + Ui.ago(ctx, System.currentTimeMillis()));
                    v.setTextColor(R.id.ring_sub, p.muted());
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics_ring);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.ring_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setTextColor(R.id.ring_host, p.text());
        v.setTextColor(R.id.ring_sub, p.muted());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, MetricsRingWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }

    /** Donut: value arc in the level color + faint track ring + no text
     *  (the % text sits beside it in the layout). */
    static android.graphics.Bitmap ring(Integer pct, int size, Palette p) {
        android.graphics.Bitmap bmp = android.graphics.Bitmap.createBitmap(size, size,
                android.graphics.Bitmap.Config.ARGB_8888);
        android.graphics.Canvas c = new android.graphics.Canvas(bmp);
        int val = pct == null ? 0 : Math.max(0, Math.min(100, pct));
        int color = val >= 90 ? p.crit() : val >= 70 ? p.warn() : p.ok();
        float inset = size * 0.08f;
        android.graphics.RectF box = new android.graphics.RectF(inset, inset,
                size - inset, size - inset);
        android.graphics.Paint track = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        track.setStyle(android.graphics.Paint.Style.STROKE);
        track.setStrokeWidth(size * 0.09f);
        track.setColor(p.track());
        c.drawArc(box, -90, 360, false, track);
        android.graphics.Paint arc = new android.graphics.Paint(track);
        arc.setColor(color);
        arc.setStrokeCap(android.graphics.Paint.Cap.ROUND);
        if (val > 0) {
            c.drawArc(box, -90, 360f * val / 100f, false, arc);
        }
        return bmp;
    }
}
