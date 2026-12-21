package dev.takvps.takvps;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;

import java.util.ArrayList;
import java.util.List;

/**
 * Per-widget history ring buffer (kept in SharedPreferences as CSV — tiny
 * data, one line per widget) + sparkline renderer for the wide metrics
 * widget. Values are 0-100 percentages (CPU / RAM), the same series the
 * app's Monitor plots from its 120-sample history.
 *
 * The bitmap is drawn with android.graphics (allowed from any thread) and
 * pushed via RemoteViews.setImageViewBitmap — the standard RemoteViews way
 * to get a live chart into a widget without a CollectionView.
 */
final class WidgetHistory {
    private static final int MAX = 60;            // ~60 samples visible

    private WidgetHistory() {
    }

    static void push(Context ctx, int id, String series, int value) {
        SharedPreferences p = WidgetConfig.prefs(ctx);
        List<Integer> v = read(ctx, id, series);
        v.add(Math.max(0, Math.min(100, value)));
        while (v.size() > MAX) {
            v.remove(0);
        }
        StringBuilder sb = new StringBuilder();
        for (int i : v) {
            if (sb.length() > 0) {
                sb.append(',');
            }
            sb.append(i);
        }
        p.edit().putString("hist_" + series + "_" + id, sb.toString()).commit();
    }

    static List<Integer> read(Context ctx, int id, String series) {
        String raw = WidgetConfig.prefs(ctx).getString("hist_" + series + "_" + id, "");
        List<Integer> out = new ArrayList<>();
        if (raw != null && !raw.isEmpty()) {
            for (String s : raw.split(",")) {
                try {
                    out.add(Integer.parseInt(s.trim()));
                } catch (NumberFormatException ignored) {
                }
            }
        }
        return out;
    }

    static void clear(Context ctx, int id) {
        SharedPreferences.Editor e = WidgetConfig.prefs(ctx).edit();
        for (String k : WidgetConfig.prefs(ctx).getAll().keySet()) {
            if (k.startsWith("hist_") && k.endsWith("_" + id)) {
                e.remove(k);
            }
        }
        e.commit();
    }

    /**
     * Draw a filled sparkline of one series. Two series (cpu + ram) draw
     * as two lines when cpu is non-null, ram as fallback.
     */
    static Bitmap sparkline(List<Integer> cpu, List<Integer> ramOrNull,
                            int w, int h, int lineColor, int secondColor,
                            int fillColor, int trackColor) {
        Bitmap bmp = Bitmap.createBitmap(Math.max(1, w), Math.max(1, h),
                Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(bmp);
        Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
        line.setStyle(Paint.Style.STROKE);
        // Tufte: thinner lines for small charts (data-ink). h/40 with a
        // 1.5px floor keeps the stroke ~2-3% of chart height instead of 5%.
        line.setStrokeWidth(Math.max(1.5f, h / 40f));
        line.setStrokeCap(Paint.Cap.ROUND);
        line.setStrokeJoin(Paint.Join.ROUND);
        Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        fill.setStyle(Paint.Style.FILL);

        // track baseline
        fill.setColor(trackColor);
        c.drawRect(0, h * 0.98f, w, h, fill);

        // ram (second series) is DASHED in the same hue: luminance alone
        // cannot separate two bright series on dark themes (accent vs any
        // bright palette entry measured 1.0-1.8:1), so shape carries the
        // distinction (Tufte; WCAG 1.4.1).
        Paint dashed = new Paint(line);
        dashed.setPathEffect(new android.graphics.DashPathEffect(
                new float[]{8f, 5f}, 0f));
        drawSeries(c, cpu, w, h, lineColor, fillColor, true, line, fill);
        if (ramOrNull != null && ramOrNull.size() > 1) {
            drawSeries(c, ramOrNull, w, h, secondColor, null, false, dashed, fill);
        }
        return bmp;
    }

    private static void drawSeries(Canvas c, List<Integer> v, int w, int h,
                                   int color, Integer fillColor, boolean doFill,
                                   Paint line, Paint fill) {
        if (v == null || v.size() < 2) {
            return;
        }
        float stepX = w / (float) (v.size() - 1);
        Path stroke = new Path();
        Path area = new Path();
        for (int i = 0; i < v.size(); i++) {
            float x = i * stepX;
            float y = h - (v.get(i) / 100f) * (h - 2f) - 1f;
            if (i == 0) {
                stroke.moveTo(x, y);
                area.moveTo(x, h);
                area.lineTo(x, y);
            } else {
                stroke.lineTo(x, y);
                area.lineTo(x, y);
            }
        }
        if (doFill && fillColor != null) {
            area.lineTo(w, h);
            area.close();
            fill.setColor(fillColor);
            fill.setAlpha(42);
            c.drawPath(area, fill);
            fill.setAlpha(255);
        }
        line.setColor(color);
        c.drawPath(stroke, line);
        // endpoint marker on the LAST sample (current level) — the one
        // datum a glance reads. Solid dot for the primary series; hollow
        // ring for the dashed second series (redundant with the dash).
        if (v.size() >= 2) {
            float lastX = (v.size() - 1) * (w / (float) (v.size() - 1));
            float lastY = h - (v.get(v.size() - 1) / 100f) * (h - 2f) - 1f;
            Paint dot = new Paint(Paint.ANTI_ALIAS_FLAG);
            boolean hollow = line.getPathEffect() != null;
            dot.setStyle(hollow ? Paint.Style.STROKE : Paint.Style.FILL);
            dot.setStrokeWidth(Math.max(1.5f, line.getStrokeWidth() * 0.75f));
            dot.setColor(color);
            float r = Math.max(2.5f, line.getStrokeWidth() * 1.6f);
            c.drawCircle(lastX, lastY, r, dot);
        }
    }
}
