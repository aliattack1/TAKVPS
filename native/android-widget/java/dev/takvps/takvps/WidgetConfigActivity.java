package dev.takvps.takvps;

import android.app.Activity;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/**
 * Shown when the user adds the widget: paste the widget-URL the app shows on
 * its "Home-screen widget" page. Plain Activity (no appcompat dependency —
 * keeps the widget patch dependency-free), programmatic UI (no extra layout
 * resources to merge), dark brand styling to match the widget.
 *
 * The URL contains the per-install unguessable token; the app also offers a
 * "copy" button there, so typing is a fallback, not the norm.
 */
public class WidgetConfigActivity extends Activity {
    private int appWidgetId = AppWidgetManager.INVALID_APPWIDGET_ID;
    private EditText urlEdit;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setResult(RESULT_CANCELED);          // default: cancelled unless saved
        appWidgetId = getIntent().getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,
                AppWidgetManager.INVALID_APPWIDGET_ID);
        if (appWidgetId == AppWidgetManager.INVALID_APPWIDGET_ID) {
            finish();
            return;
        }

        setTitle(R.string.widget_config_title);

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

        urlEdit = new EditText(this);
        urlEdit.setHint(R.string.widget_config_hint_url);
        urlEdit.setText(WidgetConfig.loadUrl(this, appWidgetId));
        urlEdit.setTextSize(14);
        urlEdit.setTextColor(0xFFE5E7EB);
        urlEdit.setHintTextColor(0xFF6B7280);
        urlEdit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) { }
            @Override public void afterTextChanged(Editable s) { }
        });
        root.addView(urlEdit, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Button save = new Button(this);
        save.setText(R.string.widget_config_save);
        save.setTextSize(15);
        save.setTextColor(0xFF111827);
        save.getBackground().mutate().setTint(0xFF6EF535);
        save.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                String url = urlEdit.getText().toString().trim();
                if (!url.startsWith("http://") && !url.startsWith("https://")) {
                    Toast.makeText(WidgetConfigActivity.this,
                            R.string.widget_config_invalid, Toast.LENGTH_SHORT).show();
                    return;
                }
                WidgetConfig.saveUrl(WidgetConfigActivity.this, appWidgetId, url);
                // Immediate first fetch so the widget isn't blank until the
                // next 30-min system tick.
                WidgetProvider.fetchAll(WidgetConfigActivity.this, new int[]{appWidgetId});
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

    /** PendingIntent that opens this config screen for one widget instance. */
    static PendingIntent pendingIntent(Context ctx, int appWidgetId) {
        Intent i = new Intent(ctx, WidgetConfigActivity.class);
        i.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, appWidgetId);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        try {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        } catch (NoSuchFieldError ignored) {
        }
        return PendingIntent.getActivity(ctx, appWidgetId, i, flags);
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
