"""REAL integration test for the widget SSH layer: runs the actual Java code
(native/android-widget/.../Ssh.java, unmodified) against a local asyncssh
server on a JVM.

Why: v2 of the widgets shipped a Result contract bug (stderr text read as a
transport failure) that made EVERY widget show "connection error" while the
app itself connected fine. That class of bug is invisible to compile checks
— only a live SSH round-trip catches it.

Layout: the asyncssh server + JVM run in a SEPARATE harness process
(tests/widget_ssh_harness.py) — sharing the pytest process with the
asyncssh event loop proved unreliable (channel writes never reached the
JVM under pytest's loop management). The fixture here only compiles the
Java for a plain JVM once; each test runs one harness scenario.

Covered scenarios (one JVM run each):
  password, kbdint (PasswordAuthentication=no), key-rsa (PKCS#8),
  key-ed25519 (needs the vendored eddsa jar), authfail (detailed AUTH tag),
  refused, metrics (real /proc round-trip + parse), exec.

Skips gracefully when no JDK is available.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "native" / "android-widget"
LIBS = SRC / "libs"
JAVA_DIR = SRC / "java"
HARNESS = Path(__file__).resolve().parent / "widget_ssh_harness.py"


def find_javac() -> str | None:
    for cand in (os.environ.get("WIDGET_JAVAC"),
                 shutil.which("javac"),
                 "/tmp/jdk17/bin/javac", "/tmp/jdk-dl/jdk-21.0.13.1+2/bin/javac"):
        if cand and Path(cand).is_file():
            return cand
    return None


def find_org_json() -> Path | None:
    cached = Path("/tmp/org-json/org.json-20240303.jar")
    if cached.is_file():
        return cached
    import urllib.request
    d = cached.parent
    d.mkdir(parents=True, exist_ok=True)
    try:
        urllib.request.urlretrieve(
            "https://repo1.maven.org/maven2/org/json/json/20240303/"
            "json-20240303.jar", cached)
        return cached
    except Exception:  # noqa: BLE001
        return None


@pytest.fixture(scope="module")
def jvm_build(tmp_path_factory) -> Path:
    """Compile the widget package (with WidgetSshTestMain) for a plain JVM.
    Returns the build dir; WIDGET_JVM_CP env carries the classpath."""
    javac = find_javac()
    if not javac:
        pytest.skip("no JDK available for the JVM widget SSH test")
    json_jar = find_org_json()
    if not json_jar:
        pytest.skip("org.json jar unavailable (offline)")

    out = tmp_path_factory.mktemp("widget-jvm")
    stub = out / "stubs"
    (stub / "android" / "content").mkdir(parents=True)
    (stub / "android" / "content" / "Context.java").write_text(
        "package android.content;\npublic class Context {\n"
        "  public String getString(int id) { return \"\"; }\n"
        "  public java.io.File getFilesDir() { return new java.io.File(\".\"); }\n"
        "  public SharedPreferences getSharedPreferences(String n, int m) "
        "{ return new SharedPreferences(); }\n"
        "}\n")
    (stub / "android" / "content" / "SharedPreferences.java").write_text(
        "package android.content;\n"
        "public class SharedPreferences {\n"
        "  public Editor edit() { return new Editor(); }\n"
        "  public String getString(String k, String d) { return d; }\n"
        "  public int getInt(String k, int d) { return d; }\n"
        "  public boolean getBoolean(String k, boolean d) { return d; }\n"
        "  public long getLong(String k, long d) { return d; }\n"
        "  public java.util.Set<String> getAll() "
        "{ return new java.util.HashSet<String>(); }\n"
        "  public static class Editor {\n"
        "    public Editor putString(String k, String v) { return this; }\n"
        "    public Editor putInt(String k, int v) { return this; }\n"
        "    public Editor putBoolean(String k, boolean v) { return this; }\n"
        "    public Editor putLong(String k, long v) { return this; }\n"
        "    public Editor remove(String k) { return this; }\n"
        "    public boolean commit() { return true; }\n"
        "  }\n"
        "}\n")
    (stub / "android" / "graphics").mkdir(parents=True)
    (stub / "android" / "graphics" / "Color.java").write_text(
        "package android.graphics;\npublic final class Color {\n"
        "  public static int parseColor(String s) { return 0; }\n}\n")
    # WidgetHistory (v3 sparkline) graphics surface — compiled, never run.
    (stub / "android" / "graphics" / "Bitmap.java").write_text(
        "package android.graphics;\npublic final class Bitmap {\n"
        "  public static Bitmap createBitmap(int w, int h, Config c) "
        "{ return new Bitmap(); }\n"
        "  public static final class Config { }\n}\n")
    (stub / "android" / "graphics" / "Canvas.java").write_text(
        "package android.graphics;\npublic final class Canvas {\n"
        "  public Canvas(Bitmap b) { }\n"
        "  public void drawRect(float a, float b, float c, float d, Paint p) { }\n"
        "  public void drawPath(Path p, Paint paint) { }\n"
        "  public void drawArc(RectF r, float s, float e, boolean u, Paint p) { }\n}\n")
    (stub / "android" / "graphics" / "Paint.java").write_text(
        "package android.graphics;\npublic final class Paint {\n"
        "  public Paint(int flags) { }\n"
        "  public void setStyle(Style s) { }\n"
        "  public void setStrokeWidth(float w) { }\n"
        "  public void setStrokeCap(Cap c) { }\n"
        "  public void setStrokeJoin(Join j) { }\n"
        "  public void setColor(int c) { }\n"
        "  public void setAlpha(int a) { }\n"
        "  public static final int ANTI_ALIAS_FLAG = 1;\n"
        "  public static final class Style { }\n"
        "  public static final class Cap { public static final Cap ROUND = new Cap(); }\n"
        "  public static final class Join { public static final Join ROUND = new Join(); }\n}\n")
    (stub / "android" / "graphics" / "Path.java").write_text(
        "package android.graphics;\npublic final class Path {\n"
        "  public void moveTo(float x, float y) { }\n"
        "  public void lineTo(float x, float y) { }\n"
        "  public void close() { }\n}\n")
    (stub / "android" / "graphics" / "RectF.java").write_text(
        "package android.graphics;\npublic final class RectF {\n"
        "  public RectF(float l, float t, float r, float b) { }\n}\n")
    ids = ["widget_err_no_secret_saved", "widget_err_secret_not_exported",
           "widget_ssh_fail", "widget_ago_now", "widget_ago_s",
           "widget_ago_m", "widget_ago_h"]
    r = ["package dev.takvps.takvps;", "public final class R {",
         "    public static final class string {"]
    r += [f"        public static final int {i} = 0x7f000000;" for i in ids]
    r += ["    }\n}"]
    pkg = stub / "dev" / "takvps" / "takvps"
    pkg.mkdir(parents=True)
    (pkg / "R.java").write_text("\n".join(r))
    # Ui (v3) references WidgetConfig for the ago-stamp helpers — stub it.
    (pkg / "WidgetConfig.java").write_text(
        "package dev.takvps.takvps;\npublic final class WidgetConfig {\n"
        "  public static android.content.SharedPreferences prefs(Object ctx) "
        "{ return new android.content.SharedPreferences(); }\n"
        "}\n")
    # RemoteCmd (v3) references MetricsWidget.fmtUp — stub the one static.
    (pkg / "MetricsWidget.java").write_text(
        "package dev.takvps.takvps;\npublic class MetricsWidget {\n"
        "  static String fmtUp(double h) { return \"1d\"; }\n"
        "  static void bindMetric(Object v, int a, int b, Integer pct) { }\n"
        "}\n")

    cp = [str(json_jar)] + [str(p) for p in sorted(LIBS.glob("*.jar"))]
    # Android-bound classes stay out; Ssh/Server/Metrics/ServerStore/Ui +
    # the test main are the pieces under test (Ui compiles against the
    # Color stub; ServerStore against the Context stub).
    android_only = {"BaseWidget.java", "MetricsWidget.java", "MetricsBarWidget.java",
                    "MetricsRingWidget.java", "MetricsWideWidget.java",
                    "DockerWidget.java", "DockerWideWidget.java",
                    "CommandsWidget.java", "GamesWidget.java",
                    "FirewallWidget.java", "StatusWidget.java",
                    "FleetWidget.java", "HealthWidget.java", "UpdatesWidget.java",
                    "CertsWidget.java", "ProcessesWidget.java", "NetWidget.java",
                    "ServicesWidget.java", "LogWatchWidget.java",
                    "ServerClockWidget.java", "WidgetConfigActivity.java",
                    "WidgetConfig.java", "WidgetPrefs.java", "Palette.java",
                    "WidgetHistory.java", "WidgetActions.java", "FleetTileService.java",
                    "BiometricUnlockActivity.java", "Trend.java"}
    # Palette stub: Metrics.levelColor(pct, Palette) is compiled-only here.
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
    srcs = [s for s in (JAVA_DIR / "dev" / "takvps" / "takvps").glob("*.java")
            if s.name not in android_only]
    proc = subprocess.run(
        [javac, "-nowarn", "-classpath", ":".join(cp + [str(stub)]),
         "-d", str(out)] + [str(s) for s in srcs],
        capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        pytest.fail(f"JVM compile failed:\n{proc.stderr}")
    (out / "cp.txt").write_text(":".join(cp + [str(out)]))
    return out


def run_scenario(jvm_build: Path, scenario: str) -> str:
    cp = (jvm_build / "cp.txt").read_text()
    java = str(Path(find_javac()).parent / "java")
    env = dict(os.environ, WIDGET_JVM_CP=cp, WIDGET_JAVA=java)
    proc = subprocess.run(
        [sys.executable, str(HARNESS), scenario],
        capture_output=True, text=True, timeout=180, env=env)
    out = proc.stdout + proc.stderr
    if "RESULT:PASS" not in out:
        pytest.fail(f"scenario {scenario} failed:\n{out[-1500:]}")
    return out


# ---------------------------------------------------------------------------
# scenarios — one JVM run each, server in the harness process
# ---------------------------------------------------------------------------

def test_password_auth(jvm_build):
    out = run_scenario(jvm_build, "password")
    assert "CONNECT-OK" in out


def test_keyboard_interactive_only(jvm_build):
    """PasswordAuthentication=no + kbd-int only — the setup that silently
    breaks password-only SSH clients."""
    out = run_scenario(jvm_build, "kbdint")
    assert "CONNECT-OK" in out


def test_publickey_rsa(jvm_build):
    out = run_scenario(jvm_build, "key-rsa")
    assert "CONNECT-OK" in out


def test_publickey_ed25519(jvm_build):
    """Ed25519 requires the vendored net.i2p eddsa jar on the classpath."""
    out = run_scenario(jvm_build, "key-ed25519")
    assert "CONNECT-OK" in out


def test_wrong_password_detailed_auth_error(jvm_build):
    out = run_scenario(jvm_build, "authfail")
    assert "EXPECTED-FAIL" in out
    assert "AUTH" in out


def test_refused_port_connect_error(jvm_build):
    out = run_scenario(jvm_build, "refused")
    assert "EXPECTED-FAIL" in out


def test_metrics_fetch_over_wire(jvm_build):
    """The real one-shot metrics command against this machine's /proc,
    through the widget's Java parse (cpu/ram/swap/disk all present)."""
    out = run_scenario(jvm_build, "metrics")
    assert "METRICS-OK" in out
    assert "ram=" in out and "swap=" in out and "disk=" in out
    assert "ram=null" not in out and "swap=null" not in out


def test_exec_roundtrip(jvm_build):
    out = run_scenario(jvm_build, "exec")
    assert "EXEC-OK" in out
