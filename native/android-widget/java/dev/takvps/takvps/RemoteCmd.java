package dev.takvps.takvps;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Remote commands + parsers for the v3 widget categories — every command is
 * ONE sh script producing "key=value" lines, parsed by a tiny generic
 * reader, so a refresh is one SSH exec like Metrics (the pattern that kept
 * the 15s interval cheap).
 *
 * Command sources mirror the app's services/*: fleet LIGHT_CMD, health
 * HEALTH_CMD, packages script_upgradable, certificates certbot scan,
 * processes ps, network ss, services systemctl. All POSIX sh; busybox-safe
 * (no bashisms), no sudo needed for any read-only query.
 */
final class RemoteCmd {

    private RemoteCmd() {
    }

    /** Generic "k=v" line reader. Duplicate keys keep the LAST value. */
    static Map<String, String> kv(String out) {
        Map<String, String> m = new LinkedHashMap<>();
        if (out != null) {
            for (String line : out.split("\n")) {
                line = line.trim();
                int eq = line.indexOf('=');
                if (eq > 0) {
                    m.put(line.substring(0, eq).trim(), line.substring(eq + 1).trim());
                }
            }
        }
        return m;
    }

    /** `seq|value` lines (for repeated rows like containers/certs). */
    static List<String[]> rows(String out, String sep) {
        List<String[]> rows = new ArrayList<>();
        if (out != null) {
            for (String line : out.split("\n")) {
                line = line.trim();
                if (!line.isEmpty() && line.contains(sep)) {
                    rows.add(line.split(java.util.regex.Pattern.quote(sep), -1));
                }
            }
        }
        return rows;
    }

    // ------------------------------------------------------------------
    // FLEET — one server's light health (the app's fleet LIGHT_CMD fields)
    // ------------------------------------------------------------------

    static final String FLEET_CMD =
            "read _ l1 _ _ < /proc/loadavg; echo \"load=$l1\";"
            + "echo \"cores=$(nproc 2>/dev/null || grep -c processor /proc/cpuinfo)\";"
            + "awk '/^MemTotal:/ {t=$2} /^MemAvailable:/ {a=$2} END {printf \"ram=%d%%\\n\", t>0 ? 100*(t-a)/t : 0}' /proc/meminfo;"
            + "df -Pk / | awk 'NR==2{gsub(\"%\",\"\",$5); print \"disk=\" $5}';"
            + "read _ up _ < /proc/uptime; echo \"up=$up\";"
            + "echo \"failed=$(systemctl --failed --no-legend 2>/dev/null | grep -c . )\";"
            + "[ -f /var/run/reboot-required ] && echo reboot=1 || echo reboot=0";

    static final class Fleet {
        String load, cores, ram, disk, upH, failed, reboot;

        static Fleet parse(String out) {
            Map<String, String> m = kv(out);
            Fleet f = new Fleet();
            f.load = m.get("load");
            f.cores = m.get("cores");
            f.ram = m.get("ram");
            f.disk = m.get("disk");
            try {
                f.upH = m.containsKey("up") && !"0".equals(m.get("up"))
                        ? MetricsWidget.fmtUp(Double.parseDouble(m.get("up")) / 3600.0) : "—";
            } catch (Exception e) {
                f.upH = "—";
            }
            f.failed = m.get("failed");
            f.reboot = m.get("reboot");
            return f;
        }

        /** ok / warn / crit — mirrors services/fleet.py health(). */
        String health() {
            try {
                double l = Double.parseDouble(load == null ? "0" : load);
                int c = Integer.parseInt(cores == null ? "1" : cores);
                int r = Integer.parseInt(ram == null ? "0" : ram);
                int d = Integer.parseInt(disk == null ? "0" : disk);
                int f = Integer.parseInt(failed == null ? "0" : failed);
                if (f > 0 || d >= 90 || r >= 92) return "crit";
                if ("1".equals(reboot) || d >= 80 || r >= 85 || l > 0.8 * c) return "warn";
                return "ok";
            } catch (Exception e) {
                return "warn";
            }
        }
    }

    // ------------------------------------------------------------------
    // HEALTH — the app's 0-100 score inputs, computed client-side with the
    // same weights as services/health.py (simplified to the SSH-visible set)
    // ------------------------------------------------------------------

    static final String HEALTH_CMD = FLEET_CMD + ";"
            + "awk '/^SwapTotal:/ {t=$2} /^SwapFree:/ {f=$2} END {printf \"swap=%d%%\\n\", t>0 ? 100*(t-f)/t : 0}' /proc/meminfo;";

    static final class Health {
        int score;
        String topIssue;      // en text; widgets map to localized strings by code
        String topIssueCode;  // disk|ram|swap|load|failed|reboot|updates|none

        /** Same weighting family as services/health.py compute(). */
        static Health parse(String out) {
            Fleet f = Fleet.parse(out);
            Map<String, String> m = kv(out);
            int score = 100;
            String code = "none";
            int worst = 0;
            try {
                int d = Integer.parseInt(f.disk == null ? "0" : f.disk);
                int r = Integer.parseInt(f.ram == null ? "0" : f.ram);
                int sw = Integer.parseInt(m.get("swap") == null ? "0" : m.get("swap"));
                double l = Double.parseDouble(f.load == null ? "0" : f.load);
                int c = Integer.parseInt(f.cores == null ? "1" : f.cores);
                int fail = Integer.parseInt(f.failed == null ? "0" : f.failed);
                if (d >= 90) { int pen = 12 + (d - 90); score -= pen; if (pen > worst) { worst = pen; code = "disk"; } }
                else if (d >= 80) { score -= 6; if (worst == 0) { worst = 6; code = "disk"; } }
                if (r >= 92) { int pen = 10 + (r - 92); score -= pen; if (pen > worst) { worst = pen; code = "ram"; } }
                else if (r >= 85) { score -= 5; if (worst == 0) { worst = 5; code = "ram"; } }
                if (sw >= 90) { score -= 4; if (worst == 0) { worst = 4; code = "swap"; } }
                double perCore = c > 0 ? l / c : l;
                if (perCore >= 1.5) { int pen = 8; score -= pen; if (pen > worst) { worst = pen; code = "load"; } }
                else if (perCore >= 1.0) { score -= 4; if (worst == 0) { worst = 4; code = "load"; } }
                if (fail > 0) { int pen = 8 * Math.min(3, fail); score -= pen; if (pen > worst) { worst = pen; code = "failed"; } }
                if ("1".equals(f.reboot)) { score -= 3; if (worst == 0) { worst = 3; code = "reboot"; } }
            } catch (Exception ignored) {
            }
            Health h = new Health();
            h.score = Math.max(0, Math.min(100, score));
            h.topIssueCode = code;
            h.topIssue = code;
            return h;
        }
    }

    // ------------------------------------------------------------------
    // UPDATES — packages (apt/dnf/pacman/apk/zypper), like packages.detect()
    // ------------------------------------------------------------------

    static final String UPDATES_CMD =
            "PM=; command -v apt-get >/dev/null && PM=apt;"
            + "command -v dnf >/dev/null && PM=dnf;"
            + "command -v pacman >/dev/null && PM=pacman;"
            + "command -v apk >/dev/null && PM=apk;"
            + "command -v zypper >/dev/null && PM=zypper;"
            + "echo \"pm=$PM\";"
            + "if [ \"$PM\" = apt ]; then"
            + "  apt-get -s upgrade 2>/dev/null | grep -c '^Inst ' | sed 's/^/total=/';"
            + "  apt-get -s upgrade 2>/dev/null | grep '^Inst ' | grep -ci securi | sed 's/^/security=/';"
            + "elif [ \"$PM\" = dnf ]; then"
            + "  dnf -q check-update 2>/dev/null | grep -c '^[a-z0-9]' | sed 's/^/total=/'; echo security=0;"
            + "elif [ \"$PM\" = pacman ]; then"
            + "  pacman -Qu 2>/dev/null | grep -c '^[a-z]' | sed 's/^/total=/'; echo security=0;"
            + "elif [ \"$PM\" = apk ]; then"
            + "  apk version 2>/dev/null | grep -c '<' | sed 's/^/total=/'; echo security=0;"
            + "elif [ \"$PM\" = zypper ]; then"
            + "  zypper -q lu 2>/dev/null | grep -c '^[a-z0-9]' | sed 's/^/total=/'; echo security=0;"
            + "else echo total=0; echo security=0; fi;"
            + "[ -f /var/run/reboot-required ] && echo reboot=1 || echo reboot=0";

    static final class Updates {
        String pm; int total, security; boolean reboot;

        static Updates parse(String out) {
            Map<String, String> m = kv(out);
            Updates u = new Updates();
            u.pm = m.get("pm");
            u.total = parseIntOr(m.get("total"), 0);
            u.security = parseIntOr(m.get("security"), 0);
            u.reboot = "1".equals(m.get("reboot"));
            return u;
        }

        boolean available() {
            return pm != null && !pm.isEmpty();
        }
    }

    // ------------------------------------------------------------------
    // CERTS — expiry days for certbot certs (or /etc/letsencrypt/live scan)
    // ------------------------------------------------------------------

    static final String CERTS_CMD =
            "if command -v certbot >/dev/null 2>&1; then"
            + "  certbot certificates 2>/dev/null | awk '/Certificate Name:/ {n=$3}"
            + "    /Domains:/ {d=$0; sub(/^ *Domains: */,\"\",d)}"
            + "    /Expiry Date:/ {match($0, /[0-9]{4}-[0-9]{2}-[0-9]{2}/); "
            + "      e=substr($0, RSTART, RLENGTH); "
            + "      cmd=\"date -d \" e \" +%s\"; cmd | getline es; close(cmd); "
            + "      now=systime(); days=int((es-now)/86400); "
            + "      print n \"|\" d \"|\" days}' ;"
            + "elif [ -d /etc/letsencrypt/live ]; then"
            + "  for c in /etc/letsencrypt/live/*/; do n=$(basename \"$c\");"
            + "    pem=\"$c/fullchain.pem\"; [ -f \"$pem\" ] || continue;"
            + "    end=$(openssl x509 -enddate -noout -in \"$pem\" 2>/dev/null | cut -d= -f2);"
            + "    es=$(date -d \"$end\" +%s 2>/dev/null); [ -n \"$es\" ] || continue;"
            + "    echo \"$n|$n|$(( (es - $(date +%s)) / 86400 ))\";"
            + "  done;"
            + "fi";

    static final class Cert {
        String name, domains; int daysLeft;
    }

    static List<Cert> parseCerts(String out) {
        List<Cert> list = new ArrayList<>();
        for (String[] r : rows(out, "|")) {
            if (r.length >= 3) {
                Cert c = new Cert();
                c.name = r[0];
                c.domains = r[1];
                try {
                    c.daysLeft = Integer.parseInt(r[2].trim());
                } catch (NumberFormatException e) {
                    continue;
                }
                list.add(c);
            }
        }
        return list;
    }

    // ------------------------------------------------------------------
    // PROCESSES — top CPU/MEM hogs (ps, like processes.py)
    // ------------------------------------------------------------------

    static final String PROCS_CMD =
            "ps -eo pid,pcpu,pmem,comm --no-headers 2>/dev/null | sort -k2 -rn | head -5 | awk '{print $1 \"|\" $2 \"|\" $3 \"|\" $4}'";

    static final class Proc {
        String pid, cpu, mem, comm;
    }

    static List<Proc> parseProcs(String out) {
        List<Proc> list = new ArrayList<>();
        for (String[] r : rows(out, "|")) {
            if (r.length >= 4) {
                Proc p = new Proc();
                p.pid = r[0].trim();
                p.cpu = trimNum(r[1]);
                p.mem = trimNum(r[2]);
                p.comm = r[3].trim();
                list.add(p);
            }
        }
        return list;
    }

    // ------------------------------------------------------------------
    // NETWORK — listening ports + connections + ping (network.py)
    // ------------------------------------------------------------------

    static final String NET_CMD =
            "LISTEN=$(ss -tuln 2>/dev/null | awk 'NR>1 {print $5}' | rev | cut -d: -f1 | rev | grep -E '^[0-9]+$' | sort -un | wc -l);"
            + "echo \"listen=$LISTEN\";"
            + "EST=$(ss -tn state established 2>/dev/null | awk 'NR>1' | wc -l); echo \"est=$EST\";"
            + "ss -tn 2>/dev/null | awk 'NR>1 {split($5,a,\":\"); print a[1]}' | sort | uniq -c | sort -rn | head -3 | awk '{print $1 \"|\" $2}'";

    static final String PING_CMD_FMT =
            "ping -c 3 -W 2 %s 2>/dev/null | awk -F'/' '/rtt|round-trip/ {print \"min=\" $4 \" avg=\" $5 \" max=\" $6; found=1} END {if (!found) print \"avg=-1\"}'";

    static final class Net {
        int listen, est;
        final List<String[]> top = new ArrayList<>();
    }

    static Net parseNet(String out) {
        Net n = new Net();
        Map<String, String> m = kv(out);
        n.listen = parseIntOr(m.get("listen"), -1);
        n.est = parseIntOr(m.get("est"), -1);
        for (String[] r : rows(out, "|")) {
            if (r.length == 2 && !r[0].contains("=")) {
                n.top.add(new String[]{r[0].trim(), r[1].trim()});
            }
        }
        return n;
    }

    /** avg ms from PING_CMD output; -1 = failed. The ping line is
     *  "min=.. avg=.. max=.." (ONE line, several pairs) so a plain kv()
     *  split on '=' would only catch min — scan for the avg token instead. */
    static double parsePing(String out) {
        if (out == null) {
            return -1;
        }
        for (String tok : out.trim().split("[ \\t\\n\\r\\f]+")) {
            if (tok.startsWith("avg=")) {
                try {
                    return Double.parseDouble(tok.substring(4));
                } catch (NumberFormatException ignored) {
                }
            }
        }
        return -1;
    }

    // ------------------------------------------------------------------
    // SERVICES — failed systemd units (services page)
    // ------------------------------------------------------------------

    static final String SERVICES_CMD =
            "systemctl --failed --no-legend --plain 2>/dev/null | awk '{print $1 \"|\" $4}';"
            + "echo ---;"
            + "systemctl is-system-running 2>/dev/null | head -1";

    static List<String[]> parseFailedUnits(String out) {
        List<String[]> units = new ArrayList<>();
        boolean afterSep = false;
        for (String line : out.split("\n")) {
            String t = line.trim();
            if (t.equals("---")) {
                afterSep = true;
                continue;
            }
            if (!afterSep && t.contains("|")) {
                units.add(t.split("\\|"));
            }
        }
        return units;
    }

    static String parseSystemState(String out) {
        boolean afterSep = false;
        for (String line : out.split("\n")) {
            String t = line.trim();
            if (t.equals("---")) {
                afterSep = true;
                continue;
            }
            if (afterSep && !t.isEmpty()) {
                return t;
            }
        }
        return "unknown";
    }

    // ------------------------------------------------------------------
    // LOG WATCH — tail of a user-chosen log file (new gadget type)
    // ------------------------------------------------------------------

    static String logTailCmd(String path, int lines) {
        // path comes from the user's config; hard-quote it. tail -n only.
        String safe = path.replace("'", "'\\''");
        return "tail -n " + Math.max(1, Math.min(50, lines)) + " -- '" + safe + "' 2>&1 | cut -c1-160";
    }

    // ------------------------------------------------------------------
    // helpers
    // ------------------------------------------------------------------

    static int parseIntOr(String v, int def) {
        try {
            return Integer.parseInt(v.trim());
        } catch (Exception e) {
            return def;
        }
    }

    private static String trimNum(String v) {
        return v == null ? "0" : v.trim();
    }

    /** "1.23" → "1.2" for display. */
    static String fmt1(double v) {
        return String.format(Locale.US, "%.1f", v);
    }
}
