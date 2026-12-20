package dev.takvps.takvps;

import android.app.Activity;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * The ONLY setup screen: pick one of the servers already added in the app
 * (no URL, no typing, no server-side deploy), choose a refresh interval,
 * and for the Commands / Games widgets tick which items to show.
 *
 * Programmatic UI (no extra layout resources), dark brand styling.
 * The widget kind is known from the launching intent's extra — the system
 * launcher sets it from the <receiver android:label> the user long-pressed.
 */
public class WidgetConfigActivity extends Activity {
    public static final String EXTRA_VARIANT = "takvps_variant";

    private int appWidgetId = AppWidgetManager.INVALID_APPWIDGET_ID;
    private String variant = "metrics";
    private String pickedServer = null;
    private final List<String> pickedItems = new ArrayList<>();
    private int pickedInterval = 60;
    private TextView pickServerLabel;
    private LinearLayout itemsBox;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setResult(RESULT_CANCELED);
        appWidgetId = getIntent().getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                AppWidgetManager.INVALID_APPWIDGET_ID);
        if (appWidgetId == AppWidgetManager.INVALID_APPWIDGET_ID) {
            finish();
            return;
        }
        String cn = "";
        // Which receiver launched us? The launcher starts the activity named
        // in the widget's android:configure (this one) for any of the 7
        // widget kinds — the kind is in the AppWidgetInfo's provider.
        try {
            android.content.ComponentName provider = AppWidgetManager.getInstance(this)
                    .getAppWidgetInfo(appWidgetId).provider;
            cn = provider == null ? "" : provider.getClassName();
        } catch (Exception e) {
            cn = "";
        }
        if (getIntent().hasExtra(EXTRA_VARIANT)) {
            variant = getIntent().getStringExtra(EXTRA_VARIANT);
        } else if (cn.endsWith("MetricsBarWidget")) {
            variant = "metrics_bar";
        } else if (cn.endsWith("DockerWidget")) {
            variant = "docker";
        } else if (cn.endsWith("CommandsWidget")) {
            variant = "commands";
        } else if (cn.endsWith("GamesWidget")) {
            variant = "games";
        } else if (cn.endsWith("FirewallWidget")) {
            variant = "firewall";
        } else if (cn.endsWith("StatusWidget")) {
            variant = "status";
        } else {
            variant = "metrics";
        }

        ScrollView scroll = new ScrollView(this);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        root.setPadding(pad, pad, pad, pad);
        scroll.addView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView title = new TextView(this);
        title.setText(R.string.widget_config_title);
        title.setTextSize(20);
        title.setGravity(Gravity.CENTER);
        title.setTextColor(0xFFE5E7EB);
        root.addView(title);

        TextView hint = new TextView(this);
        hint.setText(R.string.widget_config_hint);
        hint.setTextSize(13);
        hint.setPadding(0, dp(8), 0, dp(16));
        hint.setTextColor(0xFF9CA3AF);
        root.addView(hint);

        // ---- server list ----
        Server[] servers = ServerStore.loadServers(this);
        if (servers.length == 0) {
            TextView empty = new TextView(this);
            empty.setText(R.string.widget_config_no_servers);
            empty.setTextSize(14);
            empty.setPadding(0, dp(12), 0, dp(12));
            empty.setTextColor(0xFFF59E0B);
            root.addView(empty);
        } else {
            pickServerLabel = new TextView(this);
            pickServerLabel.setText(R.string.widget_config_pick_server);
            pickServerLabel.setTextSize(14);
            pickServerLabel.setTextColor(0xFF6EF535);
            root.addView(pickServerLabel);

            String savedServer = WidgetConfig.loadServer(this, appWidgetId);
            RadioGroup rg = new RadioGroup(this);
            rg.setPadding(0, dp(4), 0, dp(8));
            for (final Server s : servers) {
                RadioButton rb = new RadioButton(this);
                rb.setText(s.label() + "  ·  " + s.username + "@" + s.host
                        + (s.hasSecret ? "" : "  ⚠"));
                rb.setTextSize(14);
                rb.setTextColor(0xFFE5E7EB);
                rb.setButtonTintList(android.content.res.ColorStateList.valueOf(0xFF6EF535));
                if (savedServer != null && savedServer.equals(s.id)) {
                    rb.setChecked(true);
                    pickedServer = s.id;
                }
                rb.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
                    @Override
                    public void onCheckedChanged(CompoundButton b, boolean on) {
                        if (on) {
                            pickedServer = s.id;
                        }
                    }
                });
                rg.addView(rb);
            }
            rg.setOnCheckedChangeListener(new RadioGroup.OnCheckedChangeListener() {
                @Override
                public void onCheckedChanged(RadioGroup group, int checkedId) {
                    // pickedServer set per-button above
                }
            });
            root.addView(rg);
        }

        // ---- items (commands / games only) ----
        if ("commands".equals(variant) || "games".equals(variant)) {
            boolean isCmd = "commands".equals(variant);
            TextView lbl = new TextView(this);
            lbl.setText(isCmd ? R.string.widget_config_pick_commands
                    : R.string.widget_config_pick_games);
            lbl.setTextSize(14);
            lbl.setTextColor(0xFF6EF535);
            lbl.setPadding(0, dp(8), 0, dp(4));
            root.addView(lbl);

            String savedCsv = WidgetConfig.loadItems(this, appWidgetId);
            List<String> saved = savedCsv == null || savedCsv.trim().isEmpty()
                    ? null : java.util.Arrays.asList(savedCsv.split(","));

            itemsBox = new LinearLayout(this);
            itemsBox.setOrientation(LinearLayout.VERTICAL);
            if (isCmd) {
                for (ServerStore.Command c : ServerStore.loadCommands(this)) {
                    addItemCheckbox(c.id, c.name, saved == null || saved.contains(c.id));
                }
                if (ServerStore.loadCommands(this).length == 0) {
                    addEmptyNote(R.string.widget_config_no_commands);
                }
            } else {
                for (ServerStore.Game g : ServerStore.loadGames(this)) {
                    addItemCheckbox(g.id, g.name, saved == null || saved.contains(g.id));
                }
                if (ServerStore.loadGames(this).length == 0) {
                    addEmptyNote(R.string.widget_config_no_games);
                }
            }
            root.addView(itemsBox);
        }

        // ---- interval ----
        TextView iv = new TextView(this);
        iv.setText(R.string.widget_config_interval);
        iv.setTextSize(14);
        iv.setTextColor(0xFF6EF535);
        iv.setPadding(0, dp(8), 0, dp(4));
        root.addView(iv);

        int savedInterval = WidgetConfig.loadInterval(this, appWidgetId);
        int[] secs = {15, 30, 60, 300, 0};
        String[] labels = {"15s", "30s", "1m", "5m",
                getString(R.string.widget_config_manual)};
        LinearLayout intervals = new LinearLayout(this);
        intervals.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < secs.length; i++) {
            final int sec = secs[i];
            Button b = new Button(this);
            b.setText(labels[i]);
            b.setTextSize(12);
            b.setTextColor(sec == savedInterval ? 0xFF111827 : 0xFFE5E7EB);
            b.getBackground().mutate().setTint(sec == savedInterval ? 0xFF6EF535 : 0xFF374151);
            b.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    pickedInterval = sec;
                    // highlight the picked one
                    ViewGroup p = (ViewGroup) v.getParent();
                    for (int j = 0; j < p.getChildCount(); j++) {
                        Button o = (Button) p.getChildAt(j);
                        Object tag = o.getTag();
                        o.setTextColor(tag != null && ((Integer) tag) == sec
                                ? 0xFF111827 : 0xFFE5E7EB);
                        o.getBackground().mutate().setTint(tag != null && ((Integer) tag) == sec
                                ? 0xFF6EF535 : 0xFF374151);
                    }
                }
            });
            b.setTag(sec);
            LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0,
                    ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            bp.setMargins(dp(2), 0, dp(2), 0);
            intervals.addView(b, bp);
        }
        pickedInterval = savedInterval;
        root.addView(intervals);

        // ---- last error (diagnostic mode) ----
        // Shows the last SSH failure for the currently-saved server of this
        // widget — the full text the widget only shows truncated.
        String savedServer = WidgetConfig.loadServer(this, appWidgetId);
        if (savedServer != null) {
            String lastErr = Ssh.lastError(savedServer);
            if (lastErr != null && !lastErr.isEmpty()) {
                TextView errBox = new TextView(this);
                errBox.setText(getString(R.string.widget_config_last_error) + "\n" + lastErr);
                errBox.setTextSize(11);
                errBox.setTextColor(0xFFF87171);
                errBox.setBackgroundColor(0xFF221111);
                errBox.setPadding(dp(8), dp(8), dp(8), dp(8));
                errBox.setTextIsSelectable(true);
                LinearLayout.LayoutParams ep = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                ep.topMargin = dp(8);
                root.addView(errBox, ep);
            }
        }

        // ---- save ----
        Button save = new Button(this);
        save.setText(R.string.widget_config_save);
        save.setTextSize(15);
        save.setTextColor(0xFF111827);
        save.getBackground().mutate().setTint(0xFF6EF535);
        save.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (pickedServer == null) {
                    android.widget.Toast.makeText(WidgetConfigActivity.this,
                            R.string.widget_config_need_server, Toast_LEN_SHORT()).show();
                    return;
                }
                WidgetConfig.saveServer(WidgetConfigActivity.this, appWidgetId, pickedServer);
                WidgetConfig.saveInterval(WidgetConfigActivity.this, appWidgetId, pickedInterval);
                StringBuilder csv = new StringBuilder();
                for (String id : pickedItems) {
                    if (csv.length() > 0) {
                        csv.append(',');
                    }
                    csv.append(id);
                }
                WidgetConfig.saveItems(WidgetConfigActivity.this, appWidgetId, csv.toString());
                // First refresh immediately.
                BaseWidget w = variantWidget(variant);
                if (w != null) {
                    AppWidgetManager mgr = AppWidgetManager.getInstance(WidgetConfigActivity.this);
                    w.refresh(WidgetConfigActivity.this, mgr, appWidgetId);
                }
                Intent result = new Intent();
                result.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId);
                setResult(RESULT_OK, result);
                finish();
            }
        });
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bp.topMargin = dp(16);
        root.addView(save, bp);

        setContentView(scroll);
        getWindow().setBackgroundDrawableResource(android.R.color.background_dark);
    }

    private void addItemCheckbox(final String id, String label, boolean checked) {
        CheckBox cb = new CheckBox(this);
        cb.setText(label);
        cb.setTextSize(14);
        cb.setTextColor(0xFFE5E7EB);
        cb.setChecked(checked);
        cb.setButtonTintList(android.content.res.ColorStateList.valueOf(0xFF6EF535));
        if (checked) {
            pickedItems.add(id);
        }
        cb.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton b, boolean on) {
                if (on) {
                    pickedItems.add(id);
                } else {
                    pickedItems.remove(id);
                }
            }
        });
        itemsBox.addView(cb);
    }

    private void addEmptyNote(int res) {
        TextView t = new TextView(this);
        t.setText(res);
        t.setTextSize(13);
        t.setTextColor(0xFFF59E0B);
        t.setPadding(0, dp(4), 0, dp(4));
        itemsBox.addView(t);
    }

    private static BaseWidget variantWidget(String variant) {
        if ("metrics".equals(variant)) {
            return new MetricsWidget();
        }
        if ("metrics_bar".equals(variant)) {
            return new MetricsBarWidget();
        }
        if ("docker".equals(variant)) {
            return new DockerWidget();
        }
        if ("commands".equals(variant)) {
            return new CommandsWidget();
        }
        if ("games".equals(variant)) {
            return new GamesWidget();
        }
        if ("firewall".equals(variant)) {
            return new FirewallWidget();
        }
        if ("status".equals(variant)) {
            return new StatusWidget();
        }
        return null;
    }

    private int Toast_LEN_SHORT() {
        return android.widget.Toast.LENGTH_SHORT;
    }

    /** PendingIntent that opens this config screen for one widget instance. */
    static PendingIntent pendingIntent(Context ctx, int appWidgetId) {
        Intent i = new Intent(ctx, WidgetConfigActivity.class);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (android.os.Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getActivity(ctx, appWidgetId, i, flags);
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
