package dev.takvps.takvps;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

/**
 * Reads the server/snippet/game list the Python app exports
 * (services/widget_bridge.py) into the app's private data dir.
 *
 * The exported file lives next to the app's own settings.json under
 * FLET_APP_STORAGE_DATA — on Android that is /data/data/<pkg>/files/data —
 * which the widget code (same process, same package) reads directly.
 *
 * The app re-exports on boot, on every relevant save, and after every
 * successful connect / vault unlock, so the file stays current.
 */
final class ServerStore {
    /** One user-defined command (a "snippet" in the app). */
    static final class Command {
        String id;
        String name;
        String command;
        String cwd = "";
        boolean sudo;
    }

    /** One hosted game server (systemd unit name the app knows about). */
    static final class Game {
        String id;
        String name;
        String unit;                     // systemd unit, e.g. "minecraft-paper"
    }

    private ServerStore() {
    }

    /** The exported JSON file path.
     *  FLET_APP_STORAGE_DATA on Android = <filesDir>/data (path_provider's
     *  getApplicationSupportDirectory + "data", see the flet template's
     *  main.dart) — the same directory settings.json lives in. The widget
     *  code shares the app process, so filesDir is ours too. */
    static File exportFile(Context ctx) {
        return new File(new File(ctx.getFilesDir(), "data"), "widget_export.json");
    }

    /** Read the raw export (for diagnostics). Null when unreadable. */
    static String rawExport(Context ctx) {
        try {
            return readExport(ctx);
        } catch (Exception e) {
            return null;
        }
    }

    static Server[] loadServers(Context ctx) {
        return parseList(ctx, "servers", s -> {
            Server v = new Server();
            v.id = s.optString("id");
            v.name = s.optString("name");
            v.host = s.optString("host");
            v.port = s.optInt("port", 22);
            v.username = s.optString("username", "root");
            v.auth = s.optString("auth", "password");
            v.password = s.optString("password");
            v.privateKey = s.optString("key");
            v.keyPassphrase = s.optString("key_passphrase");
            v.hasSecret = s.optBoolean("has_secret");
            v.color = s.optString("color", "#3B82F6");
            return v.id.isEmpty() || v.host.isEmpty() ? null : v;
        }).toArray(new Server[0]);
    }

    static Command[] loadCommands(Context ctx) {
        return parseList(ctx, "commands", s -> {
            Command v = new Command();
            v.id = s.optString("id");
            v.name = s.optString("name");
            v.command = s.optString("command");
            v.cwd = s.optString("cwd");
            v.sudo = s.optBoolean("sudo");
            return v.id.isEmpty() || v.command.isEmpty() ? null : v;
        }).toArray(new Command[0]);
    }

    static Game[] loadGames(Context ctx) {
        return parseList(ctx, "games", s -> {
            Game v = new Game();
            v.id = s.optString("id");
            v.name = s.optString("name");
            v.unit = s.optString("unit");
            return v.unit.isEmpty() ? null : v;
        }).toArray(new Game[0]);
    }

    static Server findServer(Context ctx, String id) {
        for (Server s : loadServers(ctx)) {
            if (s.id.equals(id)) {
                return s;
            }
        }
        return null;
    }

    private interface Parser<T> {
        T parse(JSONObject o);
    }

    private static <T> List<T> parseList(Context ctx, String key, Parser<T> p) {
        List<T> out = new ArrayList<>();
        try {
            JSONObject root = new JSONObject(readExport(ctx));
            JSONArray arr = root.optJSONArray(key);
            if (arr != null) {
                for (int i = 0; i < arr.length(); i++) {
                    T v = p.parse(arr.getJSONObject(i));
                    if (v != null) {
                        out.add(v);
                    }
                }
            }
        } catch (Exception ignored) {
            // Missing/corrupt export → empty list; the config activity tells
            // the user to open the app once.
        }
        return out;
    }

    private static String readExport(Context ctx) throws Exception {
        File f = exportFile(ctx);
        if (!f.isFile()) {
            throw new IllegalStateException("no export file at " + f);
        }
        java.io.FileInputStream in = new java.io.FileInputStream(f);
        try {
            java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream();
            byte[] b = new byte[8192];
            int n;
            while ((n = in.read(b)) > 0) {
                buf.write(b, 0, n);
            }
            return new String(buf.toByteArray(), java.nio.charset.StandardCharsets.UTF_8);
        } finally {
            in.close();
        }
    }
}
