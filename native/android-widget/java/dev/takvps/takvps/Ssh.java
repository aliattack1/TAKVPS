package dev.takvps.takvps;

import com.jcraft.jsch.ChannelExec;
import com.jcraft.jsch.JSch;
import com.jcraft.jsch.JSchException;
import com.jcraft.jsch.Session;
import com.jcraft.jsch.UIKeyboardInteractive;
import com.jcraft.jsch.UserInfo;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.ConnectException;
import java.net.NoRouteToHostException;
import java.net.SocketTimeoutException;
import java.net.UnknownHostException;
import java.util.HashMap;
import java.util.Map;

/**
 * Minimal SSH client on top of JSch (vendored jar), used by all widgets.
 *
 * Mirrors what the app's asyncssh client does, minus everything a widget
 * doesn't need (tunnels, sftp, keepalive tuning UI):
 *   - password or OpenSSH private-key auth (RSA/ECDSA natively; Ed25519 via
 *     the vendored eddsa jar), AND keyboard-interactive — many servers
 *     (Ubuntu/Debian defaults, hardened setups) offer kbd-int instead of
 *     plain "password", and asyncssh answers both transparently.
 *   - strict host-key checking OFF for the widget's own connections — the
 *     app already manages known_hosts for the user; the widget would only
 *     ever see a mismatch after the user accepted the host in the app, so
 *     prompting again from a RemoteViews surface is impossible. (TOFU is
 *     still enforced by the app itself on first connect.)
 *   - session reuse: one cached Session per server id; exec channels are
 *     cheap on an established connection, so a 15s refresh interval costs
 *     one channel open, not a full handshake. Reconnect on any failure.
 *
 * DIAGNOSTIC MODE (v2.1): while the user reported "connection error" we
 * return RICH error text everywhere — exception class, JSch message, the
 * full cause chain, and a short human prefix (DNS/CONNECT/AUTH/KEX/EXEC).
 * Providers show it verbatim in the widget body and the config activity
 * shows the last error in full. Once the problem is diagnosed this can be
 * dialed back to the short prefixes only.
 *
 * All methods MUST be called from a background thread.
 */
final class Ssh {
    /** One command result. `transportErr != null` means the SSH layer
     *  itself failed (connect/exec/IO — details inside); otherwise the
     *  command ran remotely: check `exit`, read `out` / `errText` (stderr).
     *  NOTE: stderr is a SEPARATE field — a successful command with empty
     *  stderr must never look like a transport failure (v2.1 bug: every
     *  widget showed "connection error" because of exactly that). */
    static final class Result {
        final int exit;
        final String out;
        final String errText;       // remote stderr text (may be "")
        final String transportErr;  // transport failure details, or null

        Result(int exit, String out, String errText, String transportErr) {
            this.exit = exit;
            this.out = out;
            this.errText = errText;
            this.transportErr = transportErr;
        }

        boolean ok() {
            return transportErr == null && exit == 0;
        }

        boolean failed() {
            return transportErr != null;
        }

        /** Diagnostic text for display: transport error, or stderr. */
        String displayErr() {
            return transportErr != null ? transportErr : errText;
        }

        String firstLine() {
            int i = out.indexOf('\n');
            return i < 0 ? out.trim() : out.substring(0, i).trim();
        }

        static Result transport(String err) {
            return new Result(-1, "", "", err);
        }
    }

    private static final Map<String, Session> SESSIONS = new HashMap<>();

    /** Last transport error per server id (for the config screen). */
    private static final Map<String, String> LAST_ERR = new HashMap<>();

    private Ssh() {
    }

    static String lastError(String serverId) {
        String e = LAST_ERR.get(serverId);
        return e == null ? "" : e;
    }

    /** Run one command on the server. Never returns null: on transport
     *  failure Result.transportErr carries the diagnostic text.
     *  `stdin` (may be null) is written to the channel before reading
     *  output — used to feed `sudo -S` its password, exactly like
     *  core/ssh_client.py. */
    static Result exec(Server s, String cmd, int timeoutMs, String stdin) {
        Session sess = null;
        try {
            sess = session(s);
            // Bound SOCKET reads too: the deadline check below only runs
            // BETWEEN reads, but in.read(b,0,1) on a silent channel blocks
            // INDEFINITELY without a socket timeout. JSch's Session.setTimeout
            // sets the underlying socket SO_TIMEOUT, turning a wedged read
            // into an InterruptedIOException we can catch. 5s slices keep
            // interactive streams (log tails) flowing while still bounded.
            sess.setTimeout(Math.max(1000, Math.min(timeoutMs, 5000)));
            ChannelExec ch = (ChannelExec) sess.openChannel("exec");
            ch.setCommand(cmd);
            ch.setInputStream(null);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            ByteArrayOutputStream err = new ByteArrayOutputStream();
            ch.setOutputStream(out);
            ch.setErrStream(err);
            ch.connect(timeoutMs);
            if (stdin != null) {
                OutputStream pin = ch.getOutputStream();
                pin.write((stdin + "\n").getBytes("UTF-8"));
                pin.flush();
                pin.close();
            }
            InputStream in = ch.getInputStream();
            byte[] b = new byte[4096];
            // Canonical JSch exec loop: read() BLOCKS until data or EOF, so
            // no sleep-polling, no double reads, no missed tail.
            // DEADLINE: ch.connect(timeoutMs) bounds only the channel SETUP;
            // a wedged remote (channel open, no data, never closes — e.g.
            // sudo waiting on a tty, a fork bomb, netfilter drop) would
            // block the single widget HandlerThread forever, freezing every
            // widget at once. Read at most timeoutMs total, then force-close.
            long deadline = System.currentTimeMillis() + timeoutMs;
            while (!ch.isClosed() || in.available() > 0) {
                if (!ch.isClosed() && in.available() == 0
                        && System.currentTimeMillis() >= deadline) {
                    ch.disconnect();
                    throw new java.io.InterruptedIOException(
                            "exec timed out after " + timeoutMs + " ms (no close, no data)");
                }
                int n;
                try {
                    n = in.read(b, 0, Math.max(1,
                            Math.min(b.length, in.available() > 0 ? in.available() : 1)));
                } catch (java.io.InterruptedIOException slice) {
                    // SO_TIMEOUT slice fired: re-check the deadline (top of
                    // loop) instead of treating it as a hard failure — a slow
                    // but alive stream keeps going until the deadline.
                    if (ch.isClosed() && in.available() == 0) {
                        break;
                    }
                    if (System.currentTimeMillis() >= deadline) {
                        ch.disconnect();
                        throw new java.io.InterruptedIOException(
                                "exec timed out after " + timeoutMs + " ms (socket idle)");
                    }
                    continue;
                }
                if (n > 0) {
                    out.write(b, 0, n);
                } else if (n < 0) {
                    break;
                }
            }
            int exit = ch.getExitStatus() == -1 ? 1 : ch.getExitStatus();
            ch.disconnect();
            // Restore the idle socket timeout for the cached session so a
            // later long-running exec isn't clipped by this one's slice.
            sess.setTimeout(0);
            return new Result(exit, out.toString("UTF-8"), err.toString("UTF-8"), null);
        } catch (Exception e) {
            drop(s.id);
            if ("1".equals(System.getenv("WIDGET_TEST_VERBOSE"))) {
                java.io.StringWriter sw = new java.io.StringWriter();
                e.printStackTrace(new java.io.PrintWriter(sw));
                System.err.println("[WIDGET-EXC] " + sw);
            }
            String msg = "EXEC " + describe(e) + " (after connect)";
            LAST_ERR.put(s.id, msg);
            return Result.transport(msg);
        }
    }

    /** exec without stdin (no sudo password pipe). */
    static Result exec(Server s, String cmd, int timeoutMs) {
        return exec(s, cmd, timeoutMs, null);
    }

    /** Wrap a command in sudo exactly like the app (core/ssh_client.py). */
    static String sudoWrap(Server s, String cmd) {
        if ("password".equals(s.auth) && s.password != null && !s.password.isEmpty()) {
            // sudo -S reads the password from stdin; we pipe it in after.
            return "sudo -S -p '' sh -c " + shellQuote(cmd);
        }
        return cmd;
    }

    private static String shellQuote(String v) {
        return "'" + v.replace("'", "'\\''") + "'";
    }

    // ------------------------------------------------------------------
    // connection
    // ------------------------------------------------------------------

    private static synchronized Session session(Server s) throws JSchException {
        Session sess = SESSIONS.get(s.id);
        if (sess != null && sess.isConnected()) {
            return sess;
        }
        drop(s.id);

        // Pre-flight: missing credentials produce a precise message instead
        // of a confusing JSch auth failure.
        if (s.host == null || s.host.trim().isEmpty()) {
            throw new JSchException("host is empty (export incomplete?)");
        }
        boolean keyAuth = "key".equals(s.auth);
        if (keyAuth && (s.privateKey == null || s.privateKey.trim().isEmpty())) {
            throw new JSchException("private key missing in export "
                    + "(re-save the key in the app, then Re-export)");
        }
        if (!keyAuth && (s.password == null || s.password.isEmpty())) {
            throw new JSchException("password missing in export "
                    + "(connect once in the app or re-save the password, then Re-export)");
        }

        JSch jsch = new JSch();
        if (keyAuth) {
            byte[] pass = s.keyPassphrase == null || s.keyPassphrase.isEmpty()
                    ? null : s.keyPassphrase.getBytes();
            jsch.addIdentity("takvps", s.privateKey.getBytes(), null, pass);
        }
        sess = jsch.getSession(s.username, s.host, s.port);
        if (!keyAuth) {
            sess.setPassword(s.password);
        }
        java.util.Properties cfg = new java.util.Properties();
        cfg.put("StrictHostKeyChecking", "no");
        sess.setConfig(cfg);
        // Answer BOTH password and keyboard-interactive challenges with the
        // saved password (asyncssh does the same; servers with
        // KbdInteractiveAuthentication and PasswordAuthentication=no only
        // accept kbd-int).
        sess.setConfig("PreferredAuthentications", keyAuth
                ? "publickey" : "password,keyboard-interactive");
        sess.setUserInfo(new KbdIntHandler(s.password));
        sess.setServerAliveInterval(30_000);     // same default as the app
        sess.setServerAliveCountMax(3);
        try {
            sess.connect(20000);
        } catch (JSchException e) {
            // Distinguish "couldn't authenticate" from "couldn't reach" —
            // JSch's message already says which; prefix a short tag.
            throw new JSchException(describe(e), e);
        }
        SESSIONS.put(s.id, sess);
        LAST_ERR.remove(s.id);
        return sess;
    }

    /** Human tag + full chain for an exception, e.g.
     *  "AUTH failed: Auth fail (JSchException: Auth cancel)" */
    private static String describe(Throwable e) {
        String tag = tagFor(e);
        StringBuilder chain = new StringBuilder();
        Throwable cur = e;
        for (int depth = 0; cur != null && depth < 5; depth++) {
            String m = cur.getMessage();
            String line = cur.getClass().getSimpleName();
            if (m != null && !m.isEmpty()) {
                line += ": " + m;
            }
            if (chain.length() > 0) {
                chain.append(" ← ");
            }
            chain.append(line);
            cur = cur.getCause();
        }
        return tag + " " + chain;
    }

    /** Short classification prefix for fast reading on the widget. */
    private static String tagFor(Throwable e) {
        String m = e.getMessage() == null ? "" : e.getMessage();
        for (Throwable c = e; c != null; c = c.getCause()) {
            if (c instanceof UnknownHostException) {
                return "DNS";
            }
            if (c instanceof ConnectException) {
                return "REFUSED";           // connection refused / no route
            }
            if (c instanceof NoRouteToHostException) {
                return "UNREACHABLE";
            }
            if (c instanceof SocketTimeoutException) {
                return "TIMEOUT";
            }
            String cm = c.getMessage() == null ? "" : c.getMessage();
            if (cm.contains("Auth fail") || cm.contains("Auth cancel")
                    || cm.contains("auth") && cm.contains("fail")
                    || cm.contains("Permission denied")) {
                return "AUTH";
            }
            if (cm.contains("Algorithm negotiation") || cm.contains("fail to exchange")
                    || cm.contains("kex") || cm.contains("no suitable")) {
                return "KEX";
            }
            if (cm.contains("timeout") || cm.contains("timed out")) {
                return "TIMEOUT";
            }
            if (cm.contains("refused")) {
                return "REFUSED";
            }
        }
        if (m.contains("packet corrupt") || m.contains("invalid")) {
            return "PROTOCOL";
        }
        return "SSH";
    }

    private static synchronized void drop(String serverId) {
        Session old = SESSIONS.remove(serverId);
        if (old != null) {
            try {
                old.disconnect();
            } catch (Exception ignored) {
            }
        }
    }

    static synchronized void closeAll() {
        for (Session s : SESSIONS.values()) {
            try {
                s.disconnect();
            } catch (Exception ignored) {
            }
        }
        SESSIONS.clear();
    }

    /** Feeds the saved password to keyboard-interactive prompts. */
    private static final class KbdIntHandler implements UserInfo, UIKeyboardInteractive {
        private final String password;

        KbdIntHandler(String password) {
            this.password = password == null ? "" : password;
        }

        @Override
        public String[] promptKeyboardInteractive(String destination, String name,
                                                  String instruction, String[] prompt,
                                                  boolean[] echo) {
            if (prompt == null || prompt.length == 0) {
                return new String[0];       // server sent nothing to answer
            }
            String[] answers = new String[prompt.length];
            for (int i = 0; i < prompt.length; i++) {
                answers[i] = password;      // every prompt wants the password
            }
            return answers;
        }

        @Override public String getPassphrase() { return password; }
        @Override public String getPassword() { return password; }
        @Override public boolean promptPassphrase(String message) { return true; }
        @Override public boolean promptPassword(String message) { return true; }
        @Override public boolean promptYesNo(String message) { return true; }
        @Override public void showMessage(String message) { }
    }
}
