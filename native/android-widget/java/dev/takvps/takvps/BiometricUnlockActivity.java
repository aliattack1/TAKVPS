package dev.takvps.takvps;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;

/**
 * v5 (idea #23): biometric unlock bridge (Android).
 *
 * Launches the platform confirm-credential dialog (fingerprint / face when
 * enrolled, device PIN/pattern as the fallback — the same door the launcher
 * uses). On success we write a timestamped marker file into the app's
 * private files dir; the Python side (services/biometric.py) polls for it.
 *
 * Why KeyguardManager and not BiometricPrompt: BiometricPrompt needs the
 * androidx biometric library (a new dependency and manifest plumbing);
 * createConfirmDeviceCredentialIntent is pure framework, works API 21+,
 * and on modern devices shows the biometric sensor first. Good enough for
 * a gate whose secrets stay in the vault anyway.
 */
public class BiometricUnlockActivity extends Activity {
    public static final String EXTRA_MARK = "takvps_biometric_mark";
    private static final int REQ = 4751;

    static boolean available(Context ctx) {
        try {
            KeyguardManager km = (KeyguardManager) ctx.getSystemService(Context.KEYGUARD_SERVICE);
            return km != null && km.isKeyguardSecure() && Build.VERSION.SDK_INT >= 21;
        } catch (Exception e) {
            return false;
        }
    }

    /** The marker file path the Python side polls (one per attempt). */
    static File markerFile(Context ctx, String tag) {
        return new File(ctx.getFilesDir(), "biometric_ok_" + tag);
    }

    static void writeMarker(Context ctx, String tag) {
        try {
            File f = markerFile(ctx, tag);
            OutputStreamWriter w = new OutputStreamWriter(new FileOutputStream(f));
            w.write(Long.toString(System.currentTimeMillis()));
            w.close();
        } catch (Exception ignored) {
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        String tag = getIntent().getStringExtra(EXTRA_MARK);
        if (tag == null || tag.isEmpty() || !available(this)) {
            setResult(RESULT_CANCELED);
            finish();
            return;
        }
        KeyguardManager km = (KeyguardManager) getSystemService(Context.KEYGUARD_SERVICE);
        Intent i = km.createConfirmDeviceCredentialIntent(
                "TAKVPS", "Confirm your fingerprint / device PIN to unlock");
        if (i == null) {
            setResult(RESULT_CANCELED);
            finish();
            return;
        }
        startActivityForResult(i, REQ);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ) {
            setResult(RESULT_CANCELED);
            finish();
            return;
        }
        String tag = getIntent().getStringExtra(EXTRA_MARK);
        if (resultCode == RESULT_OK && tag != null) {
            writeMarker(this, tag);
            setResult(RESULT_OK);
        } else {
            setResult(RESULT_CANCELED);
        }
        finish();
    }
}
