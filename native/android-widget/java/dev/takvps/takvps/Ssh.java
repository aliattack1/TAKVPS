package dev.takvps.takvps;

import com.jcraft.jsch.ChannelExec;
import com.jcraft.jsch.HostKey;
import com.jcraft.jsch.JSch;
import com.jcraft.jsch.JSchException;
import com.jcraft.jsch.Session;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;

/**
 * Minimal SSH client on top of JSch (vendored jar), used by all widgets.
 *
 * Mirrors what the app's asyncssh client does, minus everything a widget
 * doesn't need (tunnels, sftp, keepalive tuning UI):
 *   - password or OpenSSH private-key auth
 *   - strict host-key checking OFF for the widget's own connections — the
 *     app already manages known_hosts for the user; the widget would only
 *     ever see a mismatch after the user accepted the host in the app, so
 *     prompting again from a RemoteViews surface is impossible. (TOFU is
 *     still enforced by the app itself on first connect.)
 *   - session reuse: one cached Session per server id; exec channels are
 *     cheap on an established connection, so a 15s refresh interval costs
 *     one channel open, not a full handshake. Reconnect on any failure.
 *
 * All methods MUST be called from a background thread.
 */
final class Ssh {
    /** One command result. */
    static final class Result {
        final int exit;
        final String out;
        final String err;

        Result(int exit, String out, String err) {
            this.exit = exit;
            this.out = out;
            this.err = err;
        }

        boolean ok() {
            return exit == 0;
        }

        String firstLine() {
            int i = out.indexOf('\n');
            return i < 0 ? out.trim() : out.substring(0, i).trim();
        }
    }

    private static final Map<String, Session> SESSIONS = new HashMap<>();

    private Ssh() {
    }

    /** Run one command on the server. Returns null only on connection failure.
     *  `stdin` (may be null) is written to the channel before reading output —
     *  used to feed `sudo -S` its password, exactly like core/ssh_client.py. */
    static Result exec(ServerStore.Server s, String cmd, int timeoutMs, String stdin) {
        try {
            Session sess = session(s);
            ChannelExec ch = (ChannelExec) sess.openChannel("exec");
            ch.setCommand(cmd);
            ch.setInputStream(null);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            ByteArrayOutputStream err = new ByteArrayOutputStream();
            ch.setOutputStream(out);
            ch.setErrStream(err);
            ch.connect(timeoutMs);
            if (stdin != null) {
                java.io.OutputStream pin = ch.getOutputStream();
                pin.write((stdin + "\n").getBytes("UTF-8"));
                pin.flush();
                pin.close();
            }
            InputStream in = ch.getInputStream();
            byte[] b = new byte[4096];
            while (!ch.isClosed()) {
                while (in.available() > 0) {
                    int n = in.read(b, 0, b.length);
                    if (n < 0) {
                        break;
                    }
                    out.write(b, 0, n);
                }
                try {
                    Thread.sleep(25);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    break;
                }
            }
            while (in.available() > 0) {
                int n = in.read(b, 0, b.length);
                if (n < 0) {
                    break;
                }
                out.write(b, 0, n);
            }
            int exit = ch.getExitStatus() == -1 ? 1 : ch.getExitStatus();
            ch.disconnect();
            return new Result(exit, out.toString("UTF-8"), err.toString("UTF-8"));
        } catch (Exception e) {
            drop(s.id);
            return null;
        }
    }

    /** exec without stdin (no sudo password pipe). */
    static Result exec(ServerStore.Server s, String cmd, int timeoutMs) {
        return exec(s, cmd, timeoutMs, null);
    }

    /** Wrap a command in sudo exactly like the app (core/ssh_client.py). */
    static String sudoWrap(ServerStore.Server s, String cmd) {
        if ("password".equals(s.auth) && s.password != null && !s.password.isEmpty()) {
            // sudo -S reads the password from stdin; we pipe it in after.
            return "sudo -S -p '' sh -c " + shellQuote(cmd);
        }
        return cmd;
    }

    private static String shellQuote(String v) {
        return "'" + v.replace("'", "'\\''") + "'";
    }

    private static synchronized Session session(ServerStore.Server s) throws JSchException {
        Session sess = SESSIONS.get(s.id);
        if (sess != null && sess.isConnected()) {
            return sess;
        }
        drop(s.id);
        JSch jsch = new JSch();
        if ("key".equals(s.auth) && s.privateKey != null && !s.privateKey.isEmpty()) {
            if (s.keyPassphrase != null && !s.keyPassphrase.isEmpty()) {
                jsch.addIdentity("takvps", s.privateKey.getBytes(),
                        null, s.keyPassphrase.getBytes());
            } else {
                jsch.addIdentity("takvps", s.privateKey.getBytes(), null, null);
            }
        }
        sess = jsch.getSession(s.username, s.host, s.port);
        if ("password".equals(s.auth)) {
            sess.setPassword(s.password);
        }
        java.util.Properties cfg = new java.util.Properties();
        cfg.put("StrictHostKeyChecking", "no");
        sess.setConfig(cfg);
        sess.setConfig("PreferredAuthentications",
                "key".equals(s.auth) ? "publickey" : "password");
        sess.connect(12000);
        SESSIONS.put(s.id, sess);
        return sess;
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
}
