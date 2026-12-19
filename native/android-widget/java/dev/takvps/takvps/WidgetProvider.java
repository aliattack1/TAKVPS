package dev.takvps.takvps;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.HandlerThread;
import android.widget.RemoteViews;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * Home-screen widget: shows the server health score (0-100) polled from the
 * widget endpoint this app deploys to the VPS (see services/widget_endpoint.py).
 *
 * Data flow: Android refreshes widgets at most every 30 min (updatePeriodMillis
 * floor) and on every tap (ACTION_REFRESH) — the endpoint's cron refreshes the
 * JSON every 5 min, so the widget is never more than ~35 min stale and a tap
 * always fetches fresh data.
 *
 * Networking never runs on the main thread: each fetch is posted to a single
 * shared background HandlerThread (created lazily, quit on nothing — the
 * process lives as long as the widget host keeps it around).
 */
public class WidgetProvider extends AppWidgetProvider {
    /** Tap-to-refresh action (also the initial fill before the first fetch). */
    public static final String ACTION_REFRESH = "dev.takvps.takvps.WIDGET_REFRESH";
    /** Fallback shown before the first successful fetch. */
    private static final int DEFAULT_SCORE = -1;

    private static HandlerThread sThread;
    private static Handler sBg;

    @Override
    public void onUpdate(Context context, AppWidgetManager mgr, int[] appWidgetIds) {
        for (int id : appWidgetIds) {
            String url = WidgetConfig.loadUrl(context, id);
            RemoteViews views = WidgetUi.bind(context, url, null, null, null, null);
            // Tap = refresh (open config on long-press via the layout's other button).
            views.setOnClickPendingIntent(R.id.widget_root,
                    refreshPendingIntent(context, id));
            views.setOnClickPendingIntent(R.id.widget_settings,
                    WidgetConfigActivity.pendingIntent(context, id));
            mgr.updateAppWidget(id, views);
        }
        fetchAll(context, appWidgetIds);
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        super.onReceive(context, intent);
        if (ACTION_REFRESH.equals(intent.getAction())) {
            int id = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                    AppWidgetManager.INVALID_APPWIDGET_ID);
            int[] ids = id != AppWidgetManager.INVALID_APPWIDGET_ID
                    ? new int[]{id} : allIds(context);
            if (ids.length > 0) {
                // Show a "refreshing…" state immediately, then fetch.
                AppWidgetManager mgr = AppWidgetManager.getInstance(context);
                for (int w : ids) {
                    RemoteViews views = WidgetUi.bind(context,
                            WidgetConfig.loadUrl(context, w), null, null, null, "refreshing");
                    views.setOnClickPendingIntent(R.id.widget_root,
                            refreshPendingIntent(context, w));
                    views.setOnClickPendingIntent(R.id.widget_settings,
                            WidgetConfigActivity.pendingIntent(context, w));
                    mgr.updateAppWidget(w, views);
                }
                fetchAll(context, ids);
            }
        }
    }

    @Override
    public void onDeleted(Context context, int[] appWidgetIds) {
        for (int id : appWidgetIds) {
            WidgetConfig.clear(context, id);
        }
    }

    private static int[] allIds(Context context) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(context);
        return mgr.getAppWidgetIds(new ComponentName(context, WidgetProvider.class));
    }

    private static PendingIntent refreshPendingIntent(Context context, int id) {
        Intent i = new Intent(context, WidgetProvider.class);
        i.setAction(ACTION_REFRESH);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        try {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        } catch (NoSuchFieldError ignored) {
            // minSdk 24: FLAG_IMMUTABLE exists since API 23 — always available here.
        }
        return PendingIntent.getBroadcast(context, id, i, flags);
        // Per-widget request code (id) keeps each widget's PendingIntent distinct.
    }

    /** Fetch every given widget's URL on the background thread, then update. */
    static void fetchAll(final Context context, final int[] ids) {
        if (sBg == null) {
            sThread = new HandlerThread("takvps-widget-fetch");
            sThread.start();
            sBg = new Handler(sThread.getLooper());
        }
        sBg.post(new Runnable() {
            @Override
            public void run() {
                AppWidgetManager mgr = AppWidgetManager.getInstance(context);
                for (int id : ids) {
                    String url = WidgetConfig.loadUrl(context, id);
                    String err = null;
                    WidgetUi.Data d = null;
                    if (url == null || url.isEmpty()) {
                        err = "no url";
                    } else {
                        try {
                            d = fetchOne(url);
                        } catch (Exception e) {
                            err = e.getClass().getSimpleName();
                        }
                    }
                    RemoteViews views = WidgetUi.bind(context, url, d, null, null, err);
                    views.setOnClickPendingIntent(R.id.widget_root,
                            refreshPendingIntent(context, id));
                    views.setOnClickPendingIntent(R.id.widget_settings,
                            WidgetConfigActivity.pendingIntent(context, id));
                    mgr.updateAppWidget(id, views);
                }
            }
        });
    }

    /**
     * Synchronous GET (background thread only). 10s connect / 10s read,
     * max 64 KB body — the JSON is ~100 bytes. Returns null score on a
     * "score":null body (probe ran but couldn't compute).
     */
    private static WidgetUi.Data fetchOne(String urlStr) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(urlStr).openConnection();
        c.setConnectTimeout(10000);
        c.setReadTimeout(10000);
        try {
            int code = c.getResponseCode();
            if (code != 200) {
                throw new RuntimeException("http " + code);
            }
            InputStream in = c.getInputStream();
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            byte[] b = new byte[2048];
            int n, total = 0;
            while ((n = in.read(b)) > 0) {
                total += n;
                if (total > 65536) {
                    throw new RuntimeException("body too large");
                }
                buf.write(b, 0, n);
            }
            in.close();
            JSONObject o = new JSONObject(new String(buf.toByteArray(), StandardCharsets.UTF_8));
            WidgetUi.Data d = new WidgetUi.Data();
            d.score = o.isNull("score") ? null : o.getInt("score");
            d.mem = o.isNull("mem") ? null : o.getInt("mem");
            d.disk = o.isNull("disk") ? null : o.getInt("disk");
            d.load = o.isNull("load") ? null : o.getInt("load");
            return d;
        } finally {
            c.disconnect();
        }
    }

    static int defaultScore() {
        return DEFAULT_SCORE;
    }
}
