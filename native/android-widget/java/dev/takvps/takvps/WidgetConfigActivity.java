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
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * The setup screen for all 19 widget kinds: pick a server, refresh
 * interval, THEME + ACCENT (personalization, v3), and the per-type extras
 * (commands/games items, log path + line count, ping target, kill toggle,
 * compact text).
 *
 * Programmatic UI (no extra layout resources), dark brand styling.
 * The widget kind comes from the AppWidgetInfo's provider class name.
 */
public class WidgetConfigActivity extends Activity {
    public static final String EXTRA_VARIANT = "takvps_variant";

    private int appWidgetId = AppWidgetManager.INVALID_APPWIDGET_ID;
    private String variant = "metrics";
    private String pickedServer = null;
    private final List<String> pickedItems = new ArrayList<>();
    private int pickedInterval = 60;
    private int pickedTheme = 0;
    private int pickedAccent = 0;
    private boolean pickedCompact = false;
    private TextView pickServerLabel;
    private LinearLayout itemsBox;
    private EditText logPathInput, logLinesInput, pingInput;
    private CheckBox killBox, compactBox;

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
        try {
            android.content.ComponentName provider = AppWidgetManager.getInstance(this)
                    .getAppWidgetInfo(appWidgetId).provider;
            cn = provider == null ? "" : provider.getClassName();
        } catch (Exception e) {
            cn = "";
        }
        if (getIntent().hasExtra(EXTRA_VARIANT)) {
            variant = getIntent().getStringExtra(EXTRA_VARIANT);
        } else {
            variant = variantOf(cn);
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

        TextView kind = new TextView(this);
        kind.setText(variantTitle(variant));
        kind.setTextSize(13);
        kind.setGravity(Gravity.CENTER);
        kind.setPadding(0, dp(2), 0, 0);
        kind.setTextColor(0xFF6EF535);
        root.addView(kind);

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
            if ("fleet".equals(variant)) {
                // fleet polls every server — server choice is not needed,
                // but keep the label informative instead of a radio group.
                TextView note = new TextView(this);
                note.setText(R.string.widget_config_fleet_note);
                note.setTextSize(13);
                note.setPadding(0, dp(4), 0, dp(8));
                note.setTextColor(0xFF9CA3AF);
                root.addView(note);
                pickedServer = servers.length > 0 ? servers[0].id : null;
            } else {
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
                root.addView(rg);
            }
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

        // ---- theme + accent (personalization, every widget) ----
        TextView themeHint = new TextView(this);
        themeHint.setText(R.string.widget_config_theme_hint);
        themeHint.setTextSize(11);
        themeHint.setPadding(0, dp(10), 0, dp(4));
        themeHint.setTextColor(0xFF9CA3AF);
        root.addView(themeHint);

        TextView themeLbl = new TextView(this);
        themeLbl.setText(R.string.widget_config_theme);
        themeLbl.setTextSize(14);
        themeLbl.setTextColor(0xFF6EF535);
        root.addView(themeLbl);

        pickedTheme = WidgetPrefs.loadTheme(this, appWidgetId);
        int[] themeNames = {R.string.widget_config_theme_dark,
                R.string.widget_config_theme_light, R.string.widget_config_theme_amoled,
                R.string.widget_config_theme_midnight};
        LinearLayout themes = new LinearLayout(this);
        themes.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < themeNames.length; i++) {
            final int idx = i;
            Button b = new Button(this);
            b.setText(themeNames[i]);
            b.setTextSize(12);
            b.setTextColor(i == pickedTheme ? 0xFF111827 : 0xFFE5E7EB);
            b.getBackground().mutate().setTint(i == pickedTheme ? 0xFF6EF535 : 0xFF374151);
            b.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    pickedTheme = idx;
                    restyleRow(themes, idx);
                }
            });
            b.setTag(i);
            LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0,
                    ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            bp.setMargins(dp(2), 0, dp(2), 0);
            themes.addView(b, bp);
        }
        root.addView(themes);

        TextView accentLbl = new TextView(this);
        accentLbl.setText(R.string.widget_config_accent);
        accentLbl.setTextSize(14);
        accentLbl.setPadding(0, dp(10), 0, dp(4));
        accentLbl.setTextColor(0xFF6EF535);
        root.addView(accentLbl);

        pickedAccent = WidgetPrefs.loadAccent(this, appWidgetId);
        LinearLayout accents = new LinearLayout(this);
        accents.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < Palette.ACCENTS.length; i++) {
            final int idx = i;
            Button b = new Button(this);
            b.setText("●");
            b.setTextColor(Palette.ACCENTS[i][0]);
            b.setTextSize(18);
            b.getBackground().mutate().setTint(i == pickedAccent
                    ? Palette.ACCENTS[i][1] : 0xFF374151);
            b.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    pickedAccent = idx;
                    for (int j = 0; j < accents.getChildCount(); j++) {
                        Button o = (Button) accents.getChildAt(j);
                        o.getBackground().mutate().setTint(
                                ((Integer) o.getTag()) == idx
                                        ? Palette.ACCENTS[idx][1] : 0xFF374151);
                    }
                }
            });
            b.setTag(i);
            LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(0,
                    ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            bp.setMargins(dp(2), 0, dp(2), 0);
            accents.addView(b, bp);
        }
        root.addView(accents);

        // ---- compact text (all widgets) ----
        compactBox = new CheckBox(this);
        compactBox.setText(R.string.widget_config_compact);
        compactBox.setTextSize(13);
        compactBox.setTextColor(0xFFE5E7EB);
        compactBox.setButtonTintList(android.content.res.ColorStateList.valueOf(0xFF6EF535));
        compactBox.setChecked(WidgetPrefs.loadCompact(this, appWidgetId));
        pickedCompact = compactBox.isChecked();
        compactBox.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton b, boolean on) {
                pickedCompact = on;
            }
        });
        root.addView(compactBox);

        // ---- per-type extras ----
        if ("logwatch".equals(variant)) {
            root.addView(sectionLabel(R.string.widget_config_logpath));
            logPathInput = new EditText(this);
            logPathInput.setText(WidgetPrefs.loadExtra(this, appWidgetId, "logpath",
                    "/var/log/syslog"));
            logPathInput.setTextSize(13);
            logPathInput.setTextColor(0xFFE5E7EB);
            root.addView(logPathInput);
            root.addView(sectionLabel(R.string.widget_config_loglines));
            logLinesInput = new EditText(this);
            logLinesInput.setText(WidgetPrefs.loadExtra(this, appWidgetId, "loglines", "8"));
            logLinesInput.setTextSize(13);
            logLinesInput.setTextColor(0xFFE5E7EB);
            logLinesInput.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
            root.addView(logLinesInput);
        }
        if ("net".equals(variant)) {
            root.addView(sectionLabel(R.string.widget_config_ping));
            pingInput = new EditText(this);
            String saved = WidgetPrefs.loadExtra(this, appWidgetId, "ping", "");
            pingInput.setText(saved);
            pingInput.setHint("1.1.1.1");
            pingInput.setTextSize(13);
            pingInput.setTextColor(0xFFE5E7EB);
            root.addView(pingInput);
        }
        if ("processes".equals(variant)) {
            killBox = new CheckBox(this);
            killBox.setText(R.string.widget_config_kill);
            killBox.setTextSize(13);
            killBox.setTextColor(0xFFE5E7EB);
            killBox.setButtonTintList(android.content.res.ColorStateList.valueOf(0xFF6EF535));
            killBox.setChecked(WidgetPrefs.loadExtraBool(this, appWidgetId, "kill", true));
            killBox.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
                @Override
                public void onCheckedChanged(CompoundButton b, boolean on) {
                }
            });
            root.addView(killBox);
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
                    restyleRow(intervals, sec);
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
                WidgetPrefs.saveTheme(WidgetConfigActivity.this, appWidgetId, pickedTheme);
                WidgetPrefs.saveAccent(WidgetConfigActivity.this, appWidgetId, pickedAccent);
                WidgetPrefs.saveCompact(WidgetConfigActivity.this, appWidgetId, pickedCompact);
                if (logPathInput != null) {
                    WidgetPrefs.saveExtra(WidgetConfigActivity.this, appWidgetId,
                            "logpath", logPathInput.getText().toString().trim());
                }
                if (logLinesInput != null) {
                    WidgetPrefs.saveExtra(WidgetConfigActivity.this, appWidgetId,
                            "loglines", logLinesInput.getText().toString().trim());
                }
                if (pingInput != null) {
                    WidgetPrefs.saveExtra(WidgetConfigActivity.this, appWidgetId,
                            "ping", pingInput.getText().toString().trim());
                }
                if (killBox != null) {
                    WidgetPrefs.saveExtraBool(WidgetConfigActivity.this, appWidgetId,
                            "kill", killBox.isChecked());
                }
                StringBuilder csv = new StringBuilder();
                for (String id : pickedItems) {
                    if (csv.length() > 0) {
                        csv.append(',');
                    }
                    csv.append(id);
                }
                WidgetConfig.saveItems(WidgetConfigActivity.this, appWidgetId, csv.toString());
                WidgetHistory.clear(WidgetConfigActivity.this, appWidgetId);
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

    private TextView sectionLabel(int res) {
        TextView t = new TextView(this);
        t.setText(res);
        t.setTextSize(14);
        t.setTextColor(0xFF6EF535);
        t.setPadding(0, dp(10), 0, dp(4));
        return t;
    }

    /** Highlight the picked button in a row of tagged buttons. */
    private void restyleRow(LinearLayout row, Object value) {
        for (int j = 0; j < row.getChildCount(); j++) {
            Button o = (Button) row.getChildAt(j);
            Object tag = o.getTag();
            boolean on = tag != null && tag.equals(value);
            o.setTextColor(on ? 0xFF111827 : 0xFFE5E7EB);
            o.getBackground().mutate().setTint(on ? 0xFF6EF535 : 0xFF374151);
        }
    }

    /** Map a provider class name to the variant key. */
    static String variantOf(String cn) {
        if (cn.endsWith("MetricsBarWidget")) return "metrics_bar";
        if (cn.endsWith("MetricsRingWidget")) return "metrics_ring";
        if (cn.endsWith("MetricsWideWidget")) return "metrics_wide";
        if (cn.endsWith("DockerWideWidget")) return "docker_wide";
        if (cn.endsWith("DockerWidget")) return "docker";
        if (cn.endsWith("CommandsWidget")) return "commands";
        if (cn.endsWith("GamesWidget")) return "games";
        if (cn.endsWith("FirewallWidget")) return "firewall";
        if (cn.endsWith("StatusWidget")) return "status";
        if (cn.endsWith("FleetWidget")) return "fleet";
        if (cn.endsWith("HealthWidget")) return "health";
        if (cn.endsWith("UpdatesWidget")) return "updates";
        if (cn.endsWith("CertsWidget")) return "certs";
        if (cn.endsWith("ProcessesWidget")) return "processes";
        if (cn.endsWith("NetWidget")) return "net";
        if (cn.endsWith("ServicesWidget")) return "services";
        if (cn.endsWith("LogWatchWidget")) return "logwatch";
        if (cn.endsWith("ServerClockWidget")) return "clock";
        return "metrics";
    }

    private String variantTitle(String v) {
        int res;
        if ("metrics_bar".equals(v)) res = R.string.widget_label_metrics_bar;
        else if ("metrics_ring".equals(v)) res = R.string.widget_label_metrics_ring;
        else if ("metrics_wide".equals(v)) res = R.string.widget_label_metrics_wide;
        else if ("docker".equals(v)) res = R.string.widget_label_docker;
        else if ("docker_wide".equals(v)) res = R.string.widget_label_docker_wide;
        else if ("commands".equals(v)) res = R.string.widget_label_commands;
        else if ("games".equals(v)) res = R.string.widget_label_games;
        else if ("firewall".equals(v)) res = R.string.widget_label_firewall;
        else if ("status".equals(v)) res = R.string.widget_label_status;
        else if ("fleet".equals(v)) res = R.string.widget_label_fleet;
        else if ("health".equals(v)) res = R.string.widget_label_health;
        else if ("updates".equals(v)) res = R.string.widget_label_updates;
        else if ("certs".equals(v)) res = R.string.widget_label_certs;
        else if ("processes".equals(v)) res = R.string.widget_label_processes;
        else if ("net".equals(v)) res = R.string.widget_label_net;
        else if ("services".equals(v)) res = R.string.widget_label_services;
        else if ("logwatch".equals(v)) res = R.string.widget_label_logwatch;
        else if ("clock".equals(v)) res = R.string.widget_label_clock;
        else res = R.string.widget_label_metrics;
        return getString(res);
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
        if ("metrics_ring".equals(variant)) {
            return new MetricsRingWidget();
        }
        if ("metrics_wide".equals(variant)) {
            return new MetricsWideWidget();
        }
        if ("docker".equals(variant)) {
            return new DockerWidget();
        }
        if ("docker_wide".equals(variant)) {
            return new DockerWideWidget();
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
        if ("fleet".equals(variant)) {
            return new FleetWidget();
        }
        if ("health".equals(variant)) {
            return new HealthWidget();
        }
        if ("updates".equals(variant)) {
            return new UpdatesWidget();
        }
        if ("certs".equals(variant)) {
            return new CertsWidget();
        }
        if ("processes".equals(variant)) {
            return new ProcessesWidget();
        }
        if ("net".equals(variant)) {
            return new NetWidget();
        }
        if ("services".equals(variant)) {
            return new ServicesWidget();
        }
        if ("logwatch".equals(variant)) {
            return new LogWatchWidget();
        }
        if ("clock".equals(variant)) {
            return new ServerClockWidget();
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
