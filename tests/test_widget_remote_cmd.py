"""Unit tests for the v3 widget RemoteCmd parsers (pure JVM, no SSH):
fleet health classification, health score inputs, updates, certs, procs,
net, ping, services, log-tail quoting.

The Java is compiled with the same stub trick as test_widget_ssh_jvm
(android classes excluded), then a tiny test main is compiled against it
and driven from Python with fixture strings. Parsing bugs here are what
the widget shows as garbage data — worth locking down without a server.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
JAVA_DIR = REPO / "native" / "android-widget" / "java"
LIBS = REPO / "native" / "android-widget" / "libs"


def find_javac() -> str | None:
    for cand in (os.environ.get("WIDGET_JAVAC"),
                 shutil.which("javac"),
                 "/tmp/jdk17/bin/javac", "/tmp/jdk-dl/jdk-21.0.13.1+2/bin/javac"):
        if cand and Path(cand).is_file():
            return cand
    return None


@pytest.fixture(scope="module")
def jvm_build(tmp_path_factory) -> Path:
    javac = find_javac()
    if not javac:
        pytest.skip("no JDK available for the JVM parser tests")

    out = tmp_path_factory.mktemp("remotecmd-jvm")
    stub = out / "stubs"
    (stub / "android" / "content").mkdir(parents=True)
    (stub / "android" / "content" / "Context.java").write_text(
        "package android.content;\npublic class Context {\n"
        "  public String getString(int id) { return \"\"; }\n"
        "  public java.io.File getFilesDir() { return new java.io.File(\".\"); }\n"
        "}\n")
    (stub / "android" / "graphics").mkdir(parents=True)
    (stub / "android" / "graphics" / "Color.java").write_text(
        "package android.graphics;\npublic final class Color {\n"
        "  public static int parseColor(String s) { return 0; }\n}\n")
    (stub / "dev" / "takvps" / "takvps").mkdir(parents=True)
    ids = ["widget_err_no_secret_saved", "widget_err_secret_not_exported",
           "widget_ssh_fail", "widget_ago_now", "widget_ago_s", "widget_ago_m",
           "widget_ago_h"]
    r = ["package dev.takvps.takvps;", "public final class R {",
         "    public static final class string {"]
    r += [f"        public static final int {i} = 0x7f000000;" for i in ids]
    r += ["    }\n}"]
    (stub / "dev" / "takvps" / "takvps" / "R.java").write_text("\n".join(r))

    # Only the parse-only classes + their deps — everything Android-bound
    # (RemoteViews, AppWidgetManager) stays out.
    wanted = {"Ssh.java", "Server.java", "Metrics.java", "Ui.java",
              "RemoteCmd.java", "MetricsWidget.java"}
    # MetricsWidget references many R.id ids through bindMetric — excluded
    # (it needs R.id fields we don't want to stub); drop it again:
    wanted.discard("MetricsWidget.java")
    # Metrics.fmtLoad needs nothing Android; but MetricsWidget.fmtUp is
    # referenced by RemoteCmd (Fleet.upH) → stub MetricsWidget? RemoteCmd
    # uses MetricsWidget.fmtUp — provide a minimal stub instead.
    # WidgetConfig is Android-bound (SharedPreferences); stub it — the
    # Ui.stamp/ago helpers only need prefs() to exist for compilation.
    # Palette stub (Metrics.levelColor(pct, Palette) compiles against it).
    (stub / "dev" / "takvps" / "takvps" / "Palette.java").write_text(
        "package dev.takvps.takvps;\npublic final class Palette {\n"
        "  Palette(int t, int a) { }\n"
        "  public int muted() { return 0; }\n"
        "  public int crit() { return 0; }\n"
        "  public int warn() { return 0; }\n"
        "  public int ok() { return 0; }\n"
        "  public int text() { return 0; }\n"
        "  public int track() { return 0; }\n"
        "}\n")
    (stub / "dev" / "takvps" / "takvps" / "WidgetConfig.java").write_text(
        "package dev.takvps.takvps;\n"
        "public final class WidgetConfig {\n"
        "  public static _P prefs(Object ctx) { return new _P(); }\n"
        "}\n"
        "class _P {\n"
        "  public _E edit() { return new _E(); }\n"
        "  public long getLong(String k, long d) { return 0L; }\n"
        "}\n"
        "class _E {\n"
        "  public _E putLong(String k, long v) { return this; }\n"
        "  public boolean commit() { return true; }\n"
        "}\n")
    (stub / "dev" / "takvps" / "takvps" / "MetricsWidget.java").write_text(
        "package dev.takvps.takvps;\npublic class MetricsWidget {\n"
        "  static String fmtUp(double h) { return \"1d\"; }\n}\n")

    srcs = [JAVA_DIR / "dev" / "takvps" / "takvps" / n for n in wanted]
    cp = [str(p) for p in sorted(LIBS.glob("*.jar"))] + [str(stub)]
    proc = subprocess.run(
        [javac, "-nowarn", "-classpath", ":".join(cp),
         "-d", str(out)] + [str(s) for s in srcs],
        capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        pytest.fail(f"JVM compile failed:\n{proc.stderr}")

    test_main = out / "ParserTestMain.java"
    test_main.write_text(textwrap.dedent("""
        package dev.takvps.takvps;
        import java.util.*;
        public class ParserTestMain {
            public static void main(String[] a) {
                String what = a[0];
                if (what.equals("fleet")) {
                    RemoteCmd.Fleet f = RemoteCmd.Fleet.parse(a[1].replace("\\\\n", "\\n"));
                    System.out.println("health=" + f.health());
                    System.out.println("load=" + f.load + " cores=" + f.cores
                        + " ram=" + f.ram + " disk=" + f.disk + " up=" + f.upH
                        + " failed=" + f.failed + " reboot=" + f.reboot);
                } else if (what.equals("health")) {
                    RemoteCmd.Health h = RemoteCmd.Health.parse(a[1].replace("\\\\n", "\\n"));
                    System.out.println("score=" + h.score + " issue=" + h.topIssueCode);
                } else if (what.equals("updates")) {
                    RemoteCmd.Updates u = RemoteCmd.Updates.parse(a[1].replace("\\\\n", "\\n"));
                    System.out.println("pm=" + u.pm + " total=" + u.total
                        + " security=" + u.security + " reboot=" + u.reboot);
                } else if (what.equals("certs")) {
                    List<RemoteCmd.Cert> cs = RemoteCmd.parseCerts(a[1].replace("\\\\n", "\\n"));
                    for (RemoteCmd.Cert c : cs) System.out.println(c.name + ":" + c.daysLeft);
                } else if (what.equals("procs")) {
                    List<RemoteCmd.Proc> ps = RemoteCmd.parseProcs(a[1].replace("\\\\n", "\\n"));
                    for (RemoteCmd.Proc p : ps)
                        System.out.println(p.pid + ":" + p.comm + ":" + p.cpu + ":" + p.mem);
                } else if (what.equals("net")) {
                    RemoteCmd.Net n = RemoteCmd.parseNet(a[1].replace("\\\\n", "\\n"));
                    System.out.println("listen=" + n.listen + " est=" + n.est
                        + " top=" + n.top.size());
                } else if (what.equals("ping")) {
                    System.out.println("avg=" + RemoteCmd.parsePing(a[1].replace("\\\\n", "\\n")));
                } else if (what.equals("services")) {
                    List<String[]> units = RemoteCmd.parseFailedUnits(a[1].replace("\\\\n", "\\n"));
                    System.out.println("state=" + RemoteCmd.parseSystemState(a[1].replace("\\\\n", "\\n"))
                        + " units=" + units.size());
                    for (String[] u : units) System.out.println("unit=" + u[0]);
                } else if (what.equals("logtail")) {
                    System.out.println(RemoteCmd.logTailCmd(a[1], Integer.parseInt(a[2])));
                }
            }
        }
    """))
    proc = subprocess.run(
        [javac, "-nowarn", "-classpath", ":".join(cp + [str(out)]),
         "-d", str(out), str(test_main)],
        capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        pytest.fail(f"test main compile failed:\n{proc.stderr}")
    (out / "cp.txt").write_text(":".join(cp + [str(out)]))
    return out


def run_parser(jvm_build: Path, what: str, fixture: str, *extra) -> str:
    cp = (jvm_build / "cp.txt").read_text()
    java = str(Path(find_javac()).parent / "java")
    proc = subprocess.run(
        [java, "-cp", cp, "dev.takvps.takvps.ParserTestMain", what, fixture] + list(extra),
        capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        pytest.fail(f"parser run failed: {proc.stderr}")
    return proc.stdout


# ---------------------------------------------------------------------------
# fleet
# ---------------------------------------------------------------------------
def test_fleet_healthy(jvm_build):
    out = run_parser(jvm_build, "fleet",
                     "load=0.20\ncores=2\nram=41\ndisk=23\nup=987654\nfailed=0\nreboot=0")
    assert "health=ok" in out


def test_fleet_warn_reboot(jvm_build):
    out = run_parser(jvm_build, "fleet",
                     "load=0.20\ncores=4\nram=50\ndisk=50\nup=987654\nfailed=0\nreboot=1")
    assert "health=warn" in out


def test_fleet_crit_disk(jvm_build):
    out = run_parser(jvm_build, "fleet",
                     "load=0.10\ncores=4\nram=50\ndisk=95\nup=987654\nfailed=0\nreboot=0")
    assert "health=crit" in out


def test_fleet_crit_failed_units(jvm_build):
    out = run_parser(jvm_build, "fleet",
                     "load=0.10\ncores=4\nram=50\ndisk=50\nup=987654\nfailed=3\nreboot=0")
    assert "health=crit" in out


# ---------------------------------------------------------------------------
# health score
# ---------------------------------------------------------------------------
def test_health_all_good(jvm_build):
    out = run_parser(jvm_build, "health",
                     "load=0.20\ncores=4\nram=40\ndisk=30\nswap=5\nup=987654\nfailed=0\nreboot=0")
    assert "score=100" in out and "issue=none" in out


def test_health_disk_top_issue(jvm_build):
    out = run_parser(jvm_build, "health",
                     "load=0.20\ncores=4\nram=40\ndisk=95\nswap=5\nup=987654\nfailed=0\nreboot=0")
    assert "issue=disk" in out
    assert "score=8" in out          # 100 - (12 + 5)


# ---------------------------------------------------------------------------
# updates
# ---------------------------------------------------------------------------
def test_updates_apt(jvm_build):
    out = run_parser(jvm_build, "updates",
                     "pm=apt\ntotal=14\nsecurity=3\nreboot=1")
    assert "pm=apt" in out and "total=14" in out
    assert "security=3" in out and "reboot=true" in out


def test_updates_unknown_pm(jvm_build):
    out = run_parser(jvm_build, "updates", "pm=\ntotal=0\nsecurity=0\nreboot=0")
    assert "total=0" in out


# ---------------------------------------------------------------------------
# certs
# ---------------------------------------------------------------------------
def test_certs_parse(jvm_build):
    out = run_parser(jvm_build, "certs",
                     "example.com|example.com www|74\nmail.example.org|mail|9")
    assert "example.com:74" in out and "mail.example.org:9" in out


def test_certs_empty(jvm_build):
    assert run_parser(jvm_build, "certs", "") == ""


# ---------------------------------------------------------------------------
# procs
# ---------------------------------------------------------------------------
def test_procs_parse(jvm_build):
    out = run_parser(jvm_build, "procs",
                     "123|98.4|2.1|python3\n456|1.2|0.5|sshd")
    assert "123:python3:98.4:2.1" in out and "456:sshd" in out


# ---------------------------------------------------------------------------
# net + ping
# ---------------------------------------------------------------------------
def test_net_parse(jvm_build):
    out = run_parser(jvm_build, "net",
                     "listen=7\nest=23\n12|1.2.3.4\n5|5.6.7.8")
    assert "listen=7" in out and "est=23" in out and "top=2" in out


def test_ping_avg(jvm_build):
    out = run_parser(jvm_build, "ping", "min=10.1 avg=12.5 max=15.2")
    assert "avg=12.5" in out


def test_ping_failed(jvm_build):
    out = run_parser(jvm_build, "ping", "avg=-1")
    assert "avg=-1.0" in out


# ---------------------------------------------------------------------------
# services
# ---------------------------------------------------------------------------
def test_services_failed(jvm_build):
    out = run_parser(jvm_build, "services",
                     "nginx.service|failed\n---\ndegraded")
    assert "state=degraded" in out and "units=1" in out
    assert "unit=nginx.service" in out


def test_services_none_failed(jvm_build):
    out = run_parser(jvm_build, "services", "---\nrunning")
    assert "state=running" in out and "units=0" in out


# ---------------------------------------------------------------------------
# log-tail quoting (command injection safety)
# ---------------------------------------------------------------------------
def test_logtail_quotes_path(jvm_build):
    out = run_parser(jvm_build, "logtail", "/var/log/my app.log", "8")
    assert out.startswith("tail -n 8 -- '") and "/var/log/my app.log" in out


def test_logtail_escapes_quote(jvm_build):
    """A single quote in the path must not break out of the shell quote."""
    out = run_parser(jvm_build, "logtail", "/var/log/o'brien.log", "5")
    assert "'\\''" in out
    assert out.count("'") % 2 == 1  # odd count keeps the wrapping intact


def test_logtail_clamps_lines(jvm_build):
    out = run_parser(jvm_build, "logtail", "/var/log/x.log", "500")
    assert "tail -n 50 " in out
