package dev.takvps.takvps;

/**
 * JVM-side entry point for the integration test (tests/test_widget_ssh_jvm.py).
 * NOT shipped in the APK: the compile-check compiles the whole package for
 * android.jar, and Gradle compiles it for the APK too — but this class only
 * runs on a desktop JVM, driven by the test.
 *
 * Usage: java dev.takvps.takvps.WidgetSshTestMain <json> <mode>
 *   json = {"servers":[{...}], "commands":[...]} — same shape as
 *          widget_export.json; the test generates it.
 *   mode = password | key | kbdint | authfail | refused | metrics | exec
 *
 * Prints lines the test asserts on; exit 0 = the asserted result was seen.
 */
public final class WidgetSshTestMain {
    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.out.println("usage: WidgetSshTestMain <json-file> <mode>");
            System.exit(2);
        }
        // Verbose JSch logging to stderr when WIDGET_TEST_VERBOSE=1 —
        // the integration test keeps it off for clean assertions.
        if ("1".equals(System.getenv("WIDGET_TEST_VERBOSE"))) {
            com.jcraft.jsch.JSch.setLogger(new com.jcraft.jsch.Logger() {
                public boolean isEnabled(int level) { return true; }
                public void log(int level, String msg) {
                    System.err.println("[JSch] " + msg);
                }
            });
        }
        java.io.File f = new java.io.File(args[0]);
        String json = new String(java.nio.file.Files.readAllBytes(f.toPath()),
                java.nio.charset.StandardCharsets.UTF_8);
        // Reuse ServerStore's parsing by writing the json where it expects
        // the export... ServerStore reads a fixed path, so replicate the
        // minimal parse here instead (org.json is on the test classpath).
        org.json.JSONObject root = new org.json.JSONObject(json);
        org.json.JSONArray arr = root.getJSONArray("servers");
        Server s = new Server();
        org.json.JSONObject o = arr.getJSONObject(0);
        s.id = o.optString("id", "t1");
        s.name = o.optString("name", "test");
        s.host = o.optString("host");
        s.port = o.optInt("port", 22);
        s.username = o.optString("username", "root");
        s.auth = o.optString("auth", "password");
        s.password = o.optString("password");
        s.privateKey = o.optString("key");
        s.keyPassphrase = o.optString("key_passphrase");
        s.hasSecret = o.optBoolean("has_secret", true);

        String mode = args[1];
        if ("metrics".equals(mode)) {
            String[] err = new String[1];
            Metrics m = Metrics.fetch(s, err);
            if (m == null) {
                System.out.println("METRICS-FAIL " + err[0]);
                System.exit(1);
            }
            System.out.println("METRICS-OK cpu=" + m.cpu + " ram=" + m.ram
                    + " swap=" + m.swap + " disk=" + m.disk
                    + " load=" + m.fmtLoad());
            // sanity: values parsed and in range
            if (m.cpu == null || m.ram == null || m.swap == null || m.disk == null) {
                System.out.println("METRICS-INCOMPLETE");
                System.exit(1);
            }
            // System.exit, not return: JSch's connect thread is non-daemon
            // and the cached session keeps it alive forever.
            System.exit(0);
        }
        if ("exec".equals(mode)) {
            Ssh.Result r = Ssh.exec(s, "echo hello-$USER", 15000, null);
            if (r.failed()) {
                System.out.println("EXEC-FAIL [" + r.transportErr + "]");
                System.exit(1);
            }
            System.out.println("EXEC-OK " + r.out.trim() + " exit=" + r.exit);
            System.exit(0);
        }
        // connection-oriented modes
        Ssh.Result r = Ssh.exec(s, "echo ok", 15000, null);
        if ("password".equals(mode) || "key".equals(mode) || "kbdint".equals(mode)) {
            if (r.failed() || !r.ok()) {
                System.out.println("CONNECT-FAIL " + (r.transportErr == null ? "exit " + r.exit : r.transportErr));
                System.exit(1);
            }
            System.out.println("CONNECT-OK " + r.out.trim());
            System.exit(0);
        }
        if ("authfail".equals(mode) || "refused".equals(mode)) {
            if (r.failed()) {
                String e = r.transportErr == null ? "" : r.transportErr;
                System.out.println("EXPECTED-FAIL " + e);
                System.exit(0);
            }
            System.out.println("UNEXPECTED-SUCCESS");
            System.exit(1);
        }
        System.out.println("unknown mode " + mode);
        System.exit(2);
    }
}
