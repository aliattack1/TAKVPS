package dev.takvps.takvps;

import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.widget.RemoteViews;

import java.util.List;

/**
 * Certificates widget (2×2): every Let's Encrypt cert with days-to-expiry,
 * color-coded with the app's certificates page semantics (<14d = warn,
 * expired = crit). The one widget that can save a domain from lapsing —
 * glance value days before the cert dies.
 */
public class CertsWidget extends BaseWidget {

    @Override
    int layout() {
        return R.layout.widget_certs;
    }

    @Override
    void bindBusy(Context ctx, AppWidgetManager mgr, int id) {
        RemoteViews v = base(ctx, id, null);
        v.setTextViewText(R.id.cert_rows, ctx.getString(R.string.widget_refreshing));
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
                    v.setTextViewText(R.id.cert_hero, "");
                    v.setTextViewText(R.id.cert_rows,
                            ctx.getString(R.string.widget_pick_server));
                    mgr.updateAppWidget(id, v);
                    return;
                }
                Ssh.Result r = Ssh.exec(s, RemoteCmd.CERTS_CMD, 20000);
                Palette p = Palette.of(ctx, id);
                if (r.failed()) {
                    v.setTextViewText(R.id.cert_rows,
                            s.credentialHint(ctx) + Ui.errText(ctx, r.transportErr));
                    v.setTextColor(R.id.cert_rows, p.crit());
                } else {
                    List<RemoteCmd.Cert> certs = RemoteCmd.parseCerts(r.out);
                    if (certs.isEmpty()) {
                        v.setTextViewText(R.id.cert_rows,
                                ctx.getString(R.string.widget_no_certs));
                        v.setTextColor(R.id.cert_rows, p.muted());
                    } else {
                        int worst = Integer.MAX_VALUE;
                        StringBuilder sb = new StringBuilder();
                        int shown = 0;
                        for (RemoteCmd.Cert c : certs) {
                            if (shown >= 5) {
                                break;
                            }
                            if (shown > 0) {
                                sb.append('\n');
                            }
                            String mark = c.daysLeft < 0 ? "○"
                                    : c.daysLeft < 14 ? "•" : "●";
                            sb.append(mark).append(' ').append(c.name)
                                    .append("  ·  ")
                                    .append(c.daysLeft < 0
                                            ? ctx.getString(R.string.widget_cert_expired)
                                            : c.daysLeft + " " + ctx.getString(R.string.widget_cert_days))
                                    .append('\n');
                            worst = Math.min(worst, c.daysLeft);
                            shown++;
                        }
                        v.setTextViewText(R.id.cert_rows, sb.toString().trim());
                        v.setTextColor(R.id.cert_rows, p.text());
                        // HIG hero: nearest expiry as the glanceable number.
                        v.setTextViewText(R.id.cert_hero,
                                (worst == Integer.MAX_VALUE ? "—" : String.valueOf(Math.max(worst, 0)))
                                        + " " + ctx.getString(R.string.widget_cert_days));
                        v.setTextColor(R.id.cert_hero,
                                worst == Integer.MAX_VALUE || worst < 0 ? p.crit()
                                        : worst < 14 ? p.warn() : p.ok());
                        // v5 (#3): renewal countdown line — the prediction a
                        // cert widget exists for. Renewal due = <=30d.
                        if (worst != Integer.MAX_VALUE) {
                            v.setTextViewText(R.id.cert_stamp,
                                    worst >= 0 ? ctx.getString(R.string.widget_pred_cert_days, Math.max(worst, 0))
                                            : ctx.getString(R.string.widget_cert_expired));
                            v.setTextColor(R.id.cert_stamp,
                                    worst < 0 ? p.crit() : worst < 14 ? p.warn() : p.muted());
                        }
                    }
                    Ui.stamp(ctx, id);
                    v.setTextViewText(R.id.cert_stamp, Ui.ago(ctx, System.currentTimeMillis()));
                    v.setTextColor(R.id.cert_stamp, p.muted());
                }
                mgr.updateAppWidget(id, v);
                schedule(ctx, id);
            }
        });
    }

    private RemoteViews base(Context ctx, int id, Server s) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.widget_certs);
        Palette p = Palette.of(ctx, id);
        p.applyBg(v);
        v.setTextViewText(R.id.cert_host,
                s == null ? ctx.getString(R.string.widget_label_certs) : s.label());
        v.setTextColor(R.id.cert_host, p.text());
        v.setOnClickPendingIntent(R.id.widget_root,
                refreshPendingIntent(ctx, id, CertsWidget.class));
        v.setOnClickPendingIntent(R.id.widget_settings, settingsPendingIntent(ctx, id));
        return v;
    }
}
