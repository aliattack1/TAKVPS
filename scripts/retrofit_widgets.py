#!/usr/bin/env python3
"""Retrofit the 7 original widgets with Palette theming + ago footers.
Applies targeted textual replacements; every change is verified by the
compile check afterwards."""
from pathlib import Path

J = Path("/home/z/my-project/native/android-widget/java/dev/takvps/takvps")


def patch(name, pairs):
    p = J / name
    s = p.read_text()
    for old, new in pairs:
        if old not in s:
            print(f"  !! {name}: pattern not found: {old[:60]!r}")
            continue
        s = s.replace(old, new)
    p.write_text(s)
    print("patched", name)


# ---- MetricsWidget: theme colors + ago footer ----
patch("MetricsWidget.java", [
    ("""    private void header(Context ctx, RemoteViews v, Server s, String override) {
        if (override != null) {
            v.setTextViewText(R.id.metric_host, override);
        } else if (s != null) {
            v.setTextViewText(R.id.metric_host, s.label());
        }
    }""",
     """    private void header(Context ctx, RemoteViews v, Server s, String override) {
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        if (override != null) {
            v.setTextViewText(R.id.metric_host, override);
        } else if (s != null) {
            v.setTextViewText(R.id.metric_host, s.label());
        }
        v.setTextColor(R.id.metric_host, p.text());
    }"""),
    ("""                if (s == null) {
                    header(ctx, v, null, ctx.getString(R.string.widget_pick_server));""",
     """                if (s == null) {
                    header(ctx, v, null, ctx.getString(R.string.widget_pick_server));"""),
    ("""                    v.setTextViewText(R.id.metric_sub,
                            s.credentialHint(ctx) + Ui.errText(ctx, err[0]));
                    v.setTextColor(R.id.metric_sub, Ui.COLOR_CRIT);""",
     """                    v.setTextViewText(R.id.metric_sub,
                            s.credentialHint(ctx) + Ui.firstLine(err[0]));
                    v.setTextColor(R.id.metric_sub, Palette.of(ctx, id).crit());"""),
    ("""                    String sub = "load " + m.fmtLoad() + "  ·  up " + fmtUp(m.uptimeH);
                    v.setTextViewText(R.id.metric_sub, sub);
                    v.setTextColor(R.id.metric_sub, Ui.COLOR_MUTED);""",
     """                    Ui.stamp(ctx, id);
                    String sub = "load " + m.fmtLoad() + "  ·  up " + fmtUp(m.uptimeH)
                            + "  ·  " + Ui.ago(ctx, System.currentTimeMillis());
                    v.setTextViewText(R.id.metric_sub, sub);
                    v.setTextColor(R.id.metric_sub, Palette.of(ctx, id).muted());"""),
])

# ---- MetricsBarWidget ----
patch("MetricsBarWidget.java", [
    ("""                } else {
                    String[] err = new String[1];
                    Metrics m = Metrics.fetch(s, err);
                    if (m == null) {
                        v.setTextViewText(R.id.bar_values,
                                s.credentialHint(ctx) + Ui.errText(ctx, err[0]));
                        v.setTextColor(R.id.bar_values, Ui.COLOR_CRIT);
                    } else {
                        v.setTextViewText(R.id.bar_values,
                                "CPU " + Ui.pct(m.cpu) + "   RAM " + Ui.pct(m.ram)
                                        + "   SWAP " + Ui.pct(m.swap) + "   DISK " + Ui.pct(m.disk));
                        v.setTextColor(R.id.bar_values, Ui.COLOR_TEXT);
                    }
                }""",
     """                } else {
                    String[] err = new String[1];
                    Metrics m = Metrics.fetch(s, err);
                    if (m == null) {
                        v.setTextViewText(R.id.bar_values,
                                s.credentialHint(ctx) + Ui.firstLine(err[0]));
                        v.setTextColor(R.id.bar_values, Palette.of(ctx, id).crit());
                    } else {
                        Ui.stamp(ctx, id);
                        v.setTextViewText(R.id.bar_values,
                                "CPU " + Ui.pct(m.cpu) + "   RAM " + Ui.pct(m.ram)
                                        + "   SWAP " + Ui.pct(m.swap) + "   DISK " + Ui.pct(m.disk));
                        v.setTextColor(R.id.bar_values, Palette.of(ctx, id).text());
                    }
                }"""),
    ("""    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics_bar);
        v.setTextViewText(R.id.bar_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, MetricsBarWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }""",
     """    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_metrics_bar);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.bar_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setTextColor(R.id.bar_host, p.accent());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, MetricsBarWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }"""),
])

# ---- StatusWidget ----
patch("StatusWidget.java", [
    ("""    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_status);
        v.setTextViewText(R.id.status_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, StatusWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }""",
     """    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_status);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.status_host,
                s == null ? ctx.getString(R.string.widget_title) : s.label());
        v.setTextColor(R.id.status_host, p.text());
        v.setTextColor(R.id.status_state, p.muted());
        v.setTextColor(R.id.status_detail, p.muted());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, StatusWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }"""),
    ("""                if (r.failed()) {
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_down));
                    v.setTextColor(R.id.status_state, Ui.COLOR_CRIT);""",
     """                if (r.failed()) {
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_down));
                    v.setTextColor(R.id.status_state, Palette.of(ctx, id).crit());"""),
    ("""                } else if (!r.ok()) {
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_down));
                    v.setTextColor(R.id.status_state, Ui.COLOR_CRIT);""",
     """                } else if (!r.ok()) {
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_down));
                    v.setTextColor(R.id.status_state, Palette.of(ctx, id).crit());"""),
    ("""                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_up));
                    v.setTextColor(R.id.status_state, Ui.COLOR_OK);
                    v.setTextViewText(R.id.status_detail,
                            String.format(Locale.US, "%s · load %s",
                                    MetricsWidget.fmtUp(upH), load));""",
     """                    Ui.stamp(ctx, id);
                    v.setTextViewText(R.id.status_state, ctx.getString(R.string.widget_up));
                    v.setTextColor(R.id.status_state, Palette.of(ctx, id).ok());
                    v.setTextViewText(R.id.status_detail,
                            String.format(Locale.US, "%s · load %s · %s",
                                    MetricsWidget.fmtUp(upH), load,
                                    Ui.ago(ctx, System.currentTimeMillis())));"""),
])
print("done")
