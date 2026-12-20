package dev.takvps.takvps;

import java.util.Locale;

/**
 * Parse the same system stats the app's Monitor reads, but in one round-trip:
 * a single shell line with everything, so a widget refresh costs ONE exec
 * channel even at a 15s interval.
 *
 * Command (no sudo needed — /proc is world-readable):
 *   read /proc/meminfo + /proc/loadavg + df / for disk, emit
 *   cpu=.. ram=.. swap=.. disk=.. load=.. up=.. cores=..
 *
 * CPU needs two samples of /proc/stat; we take them 500ms apart inside the
 * same command so the number is a real 500ms window, not since-boot.
 */
final class Metrics {
    Integer cpu;        // % (0-100)
    Integer ram;        // %
    Integer swap;       // %
    Integer disk;       // % used on /
    Double load1;       // 1-minute load average
    double uptimeH;     // hours

    private Metrics() {
    }

    /** One-shot fetch+parse for a server. Returns the parsed Metrics, or
     *  null with the diagnostic text written into errOut[0] on failure.
     *  /proc/stat fields: cpu user nice system idle iowait irq softirq steal.
     *  busy = user+system (fields 2+4); total = all (2..8) — nice included
     *  in total only (matches the app's Monitor semantics). */
    static Metrics fetch(Server s, String[] errOut) {
        String cmd =
                "awk '{b=$2+$4} END{printf \"s1 %d\\n\", b}' /proc/stat;"
                + "sleep 0.5;"
                + "awk '{b=$2+$4; t=$2+$3+$4+$5+$6+$7+$8} "
                + "END{printf \"s2 %d %d\\n\", b, t}' /proc/stat;"
                + "awk '/^(MemTotal|MemAvailable|SwapTotal|SwapFree):/ {sub(\":\",\"\",$1); print $1 \"=\" $2}' /proc/meminfo;"
                + "read _ l1 _ _ < /proc/loadavg; echo \"load=$l1\";"
                + "read _ up _ < /proc/uptime; echo \"up=$up\";"
                + "df -P / | awk 'NR==2{gsub(\"%\",\"\",$5); print $5}'";
        Ssh.Result r = Ssh.exec(s, cmd, 15000);
        if (r.failed()) {
            if (errOut != null && errOut.length > 0) {
                errOut[0] = r.transportErr;
            }
            return null;
        }
        Metrics m = parse(r.out);
        if (m == null && errOut != null && errOut.length > 0) {
            String flat = r.out.trim().replaceAll("\\s+", " ");
            errOut[0] = "PARSE: unexpected /proc output: "
                    + flat.substring(0, Math.min(120, flat.length()));
        }
        return m;
    }

    static Metrics parse(String out) {
        try {
            Metrics m = new Metrics();
            long s1 = -1, s2u = -1, s2t = -1;
            long memTotal = -1, memAvail = -1, swapTotal = -1, swapFree = -1;
            for (String line : out.split("\n")) {
                line = line.trim();
                if (line.isEmpty()) {
                    continue;
                }
                if (line.startsWith("s1 ")) {
                    s1 = Long.parseLong(line.substring(3).trim());
                } else if (line.startsWith("s2 ")) {
                    String[] p = line.substring(3).trim().split("\\s+");
                    s2u = Long.parseLong(p[0]);
                    s2t = Long.parseLong(p[1]);
                } else if (line.contains("MemTotal=")) {
                    memTotal = num(line, "MemTotal=");
                } else if (line.contains("MemAvailable=")) {
                    memAvail = num(line, "MemAvailable=");
                } else if (line.contains("SwapTotal=")) {
                    swapTotal = num(line, "SwapTotal=");
                } else if (line.contains("SwapFree=")) {
                    swapFree = num(line, "SwapFree=");
                } else if (line.startsWith("load=")) {
                    m.load1 = Double.parseDouble(line.substring(5).trim());
                } else if (line.startsWith("up=")) {
                    m.uptimeH = Double.parseDouble(line.substring(3).trim()) / 3600.0;
                } else if (line.matches("\\d+")) {
                    // nproc output
                    // (ignored — load vs cores judgement uses load1 directly)
                }
            }
            if (s1 >= 0 && s2u >= s1 && s2t >= s2u) {
                long busyDelta = s2u - s1;                  // user+system jiffies
                long totalDelta = s2t - s1;                 // all jiffies
                m.cpu = totalDelta > 0
                        ? (int) Math.round(100.0 * busyDelta / totalDelta) : 0;
                m.cpu = Math.max(0, Math.min(100, m.cpu));
            }
            if (memTotal > 0 && memAvail >= 0) {
                m.ram = (int) (100 * (memTotal - memAvail) / memTotal);
            }
            if (swapTotal > 0 && swapFree >= 0) {
                m.swap = (int) (100 * (swapTotal - swapFree) / swapTotal);
            } else if (swapTotal == 0) {
                m.swap = 0;
            }
            m.disk = diskFromDf(out);
            return m;
        } catch (Exception e) {
            return null;
        }
    }

    private static long num(String line, String key) {
        int i = line.indexOf(key);
        String rest = line.substring(i + key.length()).trim();
        int sp = rest.indexOf(' ');
        try {
            return Long.parseLong(sp < 0 ? rest : rest.substring(0, sp));
        } catch (NumberFormatException e) {
            return -1;
        }
    }

    /** % of / usage — from the df line (last numeric line). */
    static int diskFromDf(String out) {
        try {
            String[] lines = out.split("\n");
            for (int i = lines.length - 1; i >= 0; i--) {
                String t = lines[i].trim();
                if (t.matches("\\d{1,3}") && !t.contains("=") && !t.contains(":")) {
                    return Math.min(100, Integer.parseInt(t));
                }
            }
        } catch (Exception ignored) {
        }
        return 0;
    }

    /** Color for a percentage, matching the app's thresholds. */
    static int pctColor(Integer pct) {
        if (pct == null) {
            return Ui.COLOR_MUTED;
        }
        return pct >= 90 ? Ui.COLOR_CRIT : pct >= 70 ? Ui.COLOR_WARN : Ui.COLOR_OK;
    }

    /** Palette-aware variant used by v4 widgets. */
    static int levelColor(Integer pct, Palette p) {
        if (pct == null) {
            return p.muted();
        }
        return pct >= 90 ? p.crit() : pct >= 70 ? p.warn() : p.ok();
    }

    String fmtLoad() {
        return load1 == null ? "—" : String.format(Locale.US, "%.2f", load1);
    }
}
