package dev.takvps.takvps;

import android.app.Activity;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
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
 * Widget config screen — v4 redesign.
 *
 * Style: full-bleed dark canvas (#0D1117), rounded 16dp CARDS per section
 * (#161D26 surface) with 16dp insets and 12dp vertical rhythm, 11sp
 * overline section labels in accent, 14sp body, chips (pill shape, filled
 * accent when selected) instead of rows of grey buttons, and a live theme
 * preview at the top showing the picked theme on a mini widget mock.
 *
 * Sections (cards): Server → Appearance (theme chips, accent dots, compact)
 * → per-type extras (log path/lines, ping, kill) → Refresh interval chips
 * → diagnostics → Save. Same logic as v3; only the presentation changed.
 */
public class WidgetConfigActivity extends Activity {
    public static final String EXTRA_VARIANT = "takvps_variant";

    // canvas + surface palette (dark-only activity, matches app branding)
    private static final int CANVAS = 0xFF0D1117;
    private static final int SURFACE = 0xFF161D26;
    private static final int SURFACE_2 = 0xFF1D2634;
    private static final int HAIRLINE = 0xFF263243;
    private static final int TXT = 0xFFE6EDF3;
    private static final int TXT_2 = 0xFF8B98A9;
    private static final int ACCENT = 0xFF6EF535;

    private int appWidgetId = AppWidgetManager.INVALID_APPWIDGET_ID;
    private String variant = "metrics";
    private String pickedServer = null;
    private final List<String> pickedItems = new ArrayList<>();
    private int pickedInterval = 60;
    private int pickedTheme = 0;
    private int pickedAccent = 0;
    private boolean pickedCompact = false;
    private TextView previewMock;
    private LinearLayout itemsBox;
    private EditText logPathInput, logLinesInput, pingInput;
    private CheckBox killBox, compactBox;
    private LinearLayout accentRow;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        previewCtx = this;                 // for the "system" preview resolution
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
        scroll.setBackgroundColor(CANVAS);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(16);
        root.setPadding(pad, dp(20), pad, dp(24));
        scroll.addView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // ---------- header ----------
        TextView kind = new TextView(this);
        kind.setText(variantTitle(variant));
        kind.setTextSize(24);
        kind.setTypeface(Typeface.DEFAULT_BOLD);
        kind.setTextColor(TXT);
        root.addView(kind);

        TextView hint = new TextView(this);
        hint.setText(R.string.widget_config_hint);
        hint.setTextSize(13);
        hint.setLineSpacing(dp(2), 1f);
        hint.setPadding(0, dp(4), 0, 0);
        hint.setTextColor(TXT_2);
        root.addView(hint);

        // ---------- live preview mock ----------
        root.addView(previewCard());

        // ---------- server ----------
        Server[] servers = ServerStore.loadServers(this);
        LinearLayout serverCard = card(R.string.widget_config_pick_server);
        if (servers.length == 0) {
            TextView empty = new TextView(this);
            empty.setText(R.string.widget_config_no_servers);
            empty.setTextSize(14);
            empty.setTextColor(0xFFF59E0B);
            serverCard.addView(empty);
        } else if ("fleet".equals(variant)) {
            TextView note = new TextView(this);
            note.setText(R.string.widget_config_fleet_note);
            note.setTextSize(14);
            note.setTextColor(TXT);
            serverCard.addView(note);
            pickedServer = servers[0].id;
        } else {
            RadioGroup rg = new RadioGroup(this);
            String savedServer = WidgetConfig.loadServer(this, appWidgetId);
            for (final Server s : servers) {
                RadioButton rb = new RadioButton(this);
                rb.setText(serverLabel(s));
                rb.setTextSize(14);
                rb.setTextColor(TXT);
                rb.setPadding(dp(8), dp(6), dp(8), dp(6));
                rb.setButtonTintList(android.content.res.ColorStateList.valueOf(ACCENT));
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
            serverCard.addView(rg);
        }
        root.addView(serverCard);

        // ---------- items (commands/games) ----------
        if ("commands".equals(variant) || "games".equals(variant)) {
            boolean isCmd = "commands".equals(variant);
            LinearLayout itemsCard = card(isCmd ? R.string.widget_config_pick_commands
                    : R.string.widget_config_pick_games);
            itemsBox = new LinearLayout(this);
            itemsBox.setOrientation(LinearLayout.VERTICAL);
            String savedCsv = WidgetConfig.loadItems(this, appWidgetId);
            List<String> saved = savedCsv == null || savedCsv.trim().isEmpty()
                    ? null : java.util.Arrays.asList(savedCsv.split(","));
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
            itemsCard.addView(itemsBox);
            root.addView(itemsCard);
        }

        // ---------- appearance ----------
        pickedTheme = WidgetPrefs.loadTheme(this, appWidgetId);
        pickedAccent = WidgetPrefs.loadAccent(this, appWidgetId);

        LinearLayout lookCard = card(R.string.widget_config_theme);
        LinearLayout themeChipRow = new LinearLayout(this);
        themeChipRow.setOrientation(LinearLayout.HORIZONTAL);
        int[] themeNames = {R.string.widget_config_theme_dark,
                R.string.widget_config_theme_light, R.string.widget_config_theme_amoled,
                R.string.widget_config_theme_midnight, R.string.widget_theme_system};
        for (int i = 0; i < themeNames.length; i++) {
            addChip(themeChipRow, getString(themeNames[i]), i == pickedTheme, i, new ChipTap() {
                @Override
                public void tap(LinearLayout row, int idx) {
                    pickedTheme = idx;
                    restyleChipsByTag(row, idx);
                    updatePreview();
                }
            });
        }
        lookCard.addView(themeChipRow);

        TextView accentLbl = overline(R.string.widget_config_accent);
        accentLbl.setPadding(0, dp(12), 0, dp(6));
        lookCard.addView(accentLbl);
        accentRow = new LinearLayout(this);
        accentRow.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < Palette.ACCENTS.length; i++) {
            addAccentDot(i);
        }
        lookCard.addView(accentRow);

        compactBox = new CheckBox(this);
        compactBox.setText(R.string.widget_config_compact);
        compactBox.setTextSize(14);
        compactBox.setTextColor(TXT);
        compactBox.setPadding(dp(8), dp(8), dp(8), dp(2));
        compactBox.setButtonTintList(android.content.res.ColorStateList.valueOf(ACCENT));
        compactBox.setChecked(WidgetPrefs.loadCompact(this, appWidgetId));
        pickedCompact = compactBox.isChecked();
        compactBox.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override
            public void onCheckedChanged(CompoundButton b, boolean on) {
                pickedCompact = on;
            }
        });
        lookCard.addView(compactBox);
        root.addView(lookCard);

        // ---------- per-type extras ----------
        if ("logwatch".equals(variant)) {
            LinearLayout card = card(R.string.widget_label_logwatch);
            card.addView(fieldLabel(R.string.widget_config_logpath));
            logPathInput = field(WidgetPrefs.loadExtra(this, appWidgetId, "logpath",
                    "/var/log/syslog"));
            card.addView(logPathInput);
            card.addView(fieldLabel(R.string.widget_config_loglines));
            logLinesInput = field(WidgetPrefs.loadExtra(this, appWidgetId, "loglines", "8"));
            logLinesInput.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
            card.addView(logLinesInput);
            root.addView(card);
        }
        if ("net".equals(variant)) {
            LinearLayout card = card(R.string.widget_label_net);
            card.addView(fieldLabel(R.string.widget_config_ping));
            pingInput = field(WidgetPrefs.loadExtra(this, appWidgetId, "ping", ""));
            pingInput.setHint("1.1.1.1");
            card.addView(pingInput);
            root.addView(card);
        }
        if ("processes".equals(variant)) {
            LinearLayout card = card(R.string.widget_label_processes);
            killBox = new CheckBox(this);
            killBox.setText(R.string.widget_config_kill);
            killBox.setTextSize(14);
            killBox.setTextColor(TXT);
            killBox.setPadding(dp(8), dp(8), dp(8), dp(2));
            killBox.setButtonTintList(android.content.res.ColorStateList.valueOf(ACCENT));
            killBox.setChecked(WidgetPrefs.loadExtraBool(this, appWidgetId, "kill", true));
            card.addView(killBox);
            root.addView(card);
        }

        // ---------- interval ----------
        LinearLayout ivCard = card(R.string.widget_config_interval);
        int savedInterval = WidgetConfig.loadInterval(this, appWidgetId);
        pickedInterval = savedInterval;
        int[] secs = {15, 30, 60, 300, 0};
        String[] labels = {"15s", "30s", "1m", "5m",
                getString(R.string.widget_config_manual)};
        LinearLayout intervalChipRow = new LinearLayout(this);
        intervalChipRow.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < secs.length; i++) {
            final int sec = secs[i];
            addChip(intervalChipRow, labels[i], sec == savedInterval, sec, new ChipTap() {
                @Override
                public void tap(LinearLayout row, int idx) {
                    Button b = (Button) row.getChildAt(idx);
                    pickedInterval = (Integer) b.getTag();
                    restyleChipsByTag(row, pickedInterval);
                }
            });
        }
        ivCard.addView(intervalChipRow);
        root.addView(ivCard);

        // ---------- diagnostics ----------
        String savedServer = WidgetConfig.loadServer(this, appWidgetId);
        if (savedServer != null) {
            String lastErr = Ssh.lastError(savedServer);
            if (lastErr != null && !lastErr.isEmpty()) {
                LinearLayout card = card(R.string.widget_config_last_error);
                TextView errBox = new TextView(this);
                errBox.setText(lastErr);
                errBox.setTextSize(12);
                errBox.setTextColor(0xFFF87171);
                errBox.setTextIsSelectable(true);
                card.addView(errBox);
                root.addView(card);
            }
        }

        // ---------- save ----------
        Button save = new Button(this);
        save.setText(R.string.widget_config_save);
        save.setTextSize(16);
        save.setTypeface(Typeface.DEFAULT_BOLD);
        save.setTextColor(0xFF10240A);
        save.setAllCaps(false);
        save.setPadding(dp(16), dp(14), dp(16), dp(14));
        GradientDrawable saveBg = new GradientDrawable();
        saveBg.setColor(ACCENT);
        saveBg.setCornerRadius(dp(14));
        save.setBackground(saveBg);
        save.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                saveAndFinish();
            }
        });
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bp.topMargin = dp(16);
        root.addView(save, bp);

        setContentView(scroll);
    }

    // ------------------------------------------------------------------
    // UI builders
    // ------------------------------------------------------------------

    /** Rounded surface card with an overline section label. */
    private LinearLayout card(int titleRes) {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(SURFACE);
        bg.setCornerRadius(dp(16));
        bg.setStroke(1, HAIRLINE);
        c.setBackground(bg);
        c.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        c.setLayoutParams(lp);
        c.addView(overline(titleRes));
        return c;
    }

    /** 11sp bold letter-spaced accent overline label. */
    private TextView overline(int res) {
        TextView t = new TextView(this);
        t.setText(res);
        t.setTextSize(11);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setLetterSpacing(0.08f);
        t.setTextColor(ACCENT);
        t.setAllCaps(true);
        return t;
    }

    private TextView fieldLabel(int res) {
        TextView t = new TextView(this);
        t.setText(res);
        t.setTextSize(13);
        t.setTextColor(TXT_2);
        t.setPadding(0, dp(10), 0, dp(4));
        return t;
    }

    private EditText field(String value) {
        EditText e = new EditText(this);
        e.setText(value);
        e.setTextSize(14);
        e.setTextColor(TXT);
        e.setHintTextColor(TXT_2);
        e.setBackgroundTintList(android.content.res.ColorStateList.valueOf(HAIRLINE));
        e.setPadding(dp(10), dp(10), dp(10), dp(10));
        return e;
    }

    private String serverLabel(Server s) {
        return s.label() + "\n" + s.username + "@" + s.host
                + (s.hasSecret ? "" : "  ⚠");
    }

    interface ChipTap {
        void tap(LinearLayout row, int idx);
    }

    /** Pill chip; `tag` is the identity for restyling (theme idx or seconds). */
    private void addChip(LinearLayout row, String label, boolean selected, Object tag,
                         final ChipTap onTap) {
        final Button b = new Button(this);
        b.setText(label);
        b.setTextSize(13);
        b.setAllCaps(false);
        b.setTextColor(selected ? 0xFF0D1117 : TXT);
        b.setPadding(dp(14), 0, dp(14), 0);
        b.setMinHeight(dp(36));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(selected ? ACCENT : SURFACE_2);
        bg.setCornerRadius(dp(18));
        bg.setStroke(1, selected ? ACCENT : HAIRLINE);
        b.setBackground(bg);
        b.setTag(tag);
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                LinearLayout parent = (LinearLayout) v.getParent();
                onTap.tap(parent, parent.indexOfChild(v));
            }
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(36));
        lp.rightMargin = dp(8);
        row.addView(b, lp);
    }

    private void addAccentDot(final int idx) {
        Button b = new Button(this);
        b.setText("●");
        b.setTextSize(20);
        b.setPadding(0, 0, 0, 0);
        b.setMinWidth(dp(44));
        b.setMinHeight(dp(44));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(idx == pickedAccent ? Palette.ACCENTS[idx][1] : SURFACE_2);
        bg.setCornerRadius(dp(22));
        bg.setStroke(dp(2), idx == pickedAccent ? Palette.ACCENTS[idx][1] : HAIRLINE);
        b.setBackground(bg);
        b.setTextColor(Palette.ACCENTS[idx][0]);
        b.setTag(idx);
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                pickedAccent = idx;
                restyleDots(accentRow, idx);
                updatePreview();
            }
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(44), dp(44));
        lp.rightMargin = dp(8);
        accentRow.addView(b, lp);
    }

    private void restyleChipsByTag(LinearLayout row, Object value) {
        for (int j = 0; j < row.getChildCount(); j++) {
            Button o = (Button) row.getChildAt(j);
            boolean on = o.getTag() != null && o.getTag().equals(value);
            GradientDrawable bg = new GradientDrawable();
            bg.setColor(on ? ACCENT : SURFACE_2);
            bg.setCornerRadius(dp(18));
            bg.setStroke(1, on ? ACCENT : HAIRLINE);
            o.setBackground(bg);
            o.setTextColor(on ? 0xFF0D1117 : TXT);
        }
    }

    private void restyleDots(LinearLayout row, int pickedIdx) {
        for (int j = 0; j < row.getChildCount(); j++) {
            Button o = (Button) row.getChildAt(j);
            int i = (Integer) o.getTag();
            GradientDrawable bg = new GradientDrawable();
            bg.setColor(i == pickedIdx ? Palette.ACCENTS[i][1] : SURFACE_2);
            bg.setCornerRadius(dp(22));
            bg.setStroke(dp(2), i == pickedIdx ? Palette.ACCENTS[i][1] : HAIRLINE);
            o.setBackground(bg);
        }
    }

    // ------------------------------------------------------------------
    // preview
    // ------------------------------------------------------------------

    /** Mini widget mock that live-reflects the theme pick. */
    private LinearLayout previewCard() {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        c.setLayoutParams(lp);
        c.addView(overline(R.string.widget_config_preview));

        previewMock = new TextView(this);
        previewMock.setText("●  my-server\n\n98%");
        previewMock.setTextSize(20);
        previewMock.setTypeface(Typeface.DEFAULT_BOLD);
        previewMock.setPadding(dp(14), dp(12), dp(14), dp(12));
        c.addView(previewMock);
        updatePreview();
        return c;
    }

    private void updatePreview() {
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(previewBg(pickedTheme));
        bg.setCornerRadius(dp(16));
        bg.setStroke(1, previewBorder(pickedTheme));
        previewMock.setBackground(bg);
        previewMock.setTextColor(previewText(pickedTheme));
    }

    private static int previewBg(int theme) {
        switch (theme) {
            case 1: return 0xFFF7F9FC;
            case 2: return 0xFF000000;
            case 3: return 0xFF0B1220;
            // "system" preview: resolve to the device's current mode
            case 4: return Palette.isNight(previewCtx) ? 0xFF16202E : 0xFFF7F9FC;
            default: return 0xFF16202E;
        }
    }

    private static int previewBorder(int theme) {
        switch (theme) {
            case 1: return 0xFFE2E8F0;
            case 2: return 0xFF1A1A1A;
            case 3: return 0xFF1E3A5F;
            case 4: return Palette.isNight(previewCtx) ? 0xFF223046 : 0xFFE2E8F0;
            default: return 0xFF223046;
        }
    }

    private static int previewText(int theme) {
        switch (theme) {
            case 1: return 0xFF1F2937;
            case 4: return Palette.isNight(previewCtx) ? 0xFFE5E7EB : 0xFF1F2937;
            default: return 0xFFE5E7EB;
        }
    }

    /** Context for resolving the "system" preview (set in onCreate). */
    static android.content.Context previewCtx;

    // ------------------------------------------------------------------
    // save
    // ------------------------------------------------------------------

    private void saveAndFinish() {
        if (pickedServer == null) {
            android.widget.Toast.makeText(this, R.string.widget_config_need_server,
                    android.widget.Toast.LENGTH_SHORT).show();
            return;
        }
        WidgetConfig.saveServer(this, appWidgetId, pickedServer);
        WidgetConfig.saveInterval(this, appWidgetId, pickedInterval);
        WidgetPrefs.saveTheme(this, appWidgetId, pickedTheme);
        WidgetPrefs.saveAccent(this, appWidgetId, pickedAccent);
        WidgetPrefs.saveCompact(this, appWidgetId, pickedCompact);
        if (logPathInput != null) {
            WidgetPrefs.saveExtra(this, appWidgetId, "logpath",
                    logPathInput.getText().toString().trim());
        }
        if (logLinesInput != null) {
            WidgetPrefs.saveExtra(this, appWidgetId, "loglines",
                    logLinesInput.getText().toString().trim());
        }
        if (pingInput != null) {
            WidgetPrefs.saveExtra(this, appWidgetId, "ping",
                    pingInput.getText().toString().trim());
        }
        if (killBox != null) {
            WidgetPrefs.saveExtraBool(this, appWidgetId, "kill", killBox.isChecked());
        }
        StringBuilder csv = new StringBuilder();
        for (String id : pickedItems) {
            if (csv.length() > 0) {
                csv.append(',');
            }
            csv.append(id);
        }
        WidgetConfig.saveItems(this, appWidgetId, csv.toString());
        WidgetHistory.clear(this, appWidgetId);
        BaseWidget w = variantWidget(variant);
        if (w != null) {
            AppWidgetManager mgr = AppWidgetManager.getInstance(this);
            w.refresh(this, mgr, appWidgetId);
        }
        Intent result = new Intent();
        result.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId);
        setResult(RESULT_OK, result);
        finish();
    }

    // ------------------------------------------------------------------
    // variant mapping (unchanged logic from v3)
    // ------------------------------------------------------------------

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
        cb.setTextColor(TXT);
        cb.setChecked(checked);
        cb.setPadding(dp(8), dp(4), dp(8), dp(4));
        cb.setButtonTintList(android.content.res.ColorStateList.valueOf(ACCENT));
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
