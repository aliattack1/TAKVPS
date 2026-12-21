package dev.takvps.takvps;

import android.content.Context;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

import java.util.List;

/**
 * v5 (idea #4): quick-settings tile — fleet status in the pull-down shade.
 *
 * Shows the rollup of every exported server: STATE_ACTIVE (all healthy),
 * STATE_INACTIVE with the warn/crit counts (attention needed),
 * STATE_UNAVAILABLE (no servers configured). Tapping refreshes immediately;
 * long-press opens the app's settings screen (the standard tile contract
 * offers the qs tile settings intent — we route to the app launcher).
 *
 * Polls ONLY while the shade listens (onStartListening→onStopListening),
 * one lightweight FLEET_CMD per server on the shared background thread —
 * the same budget a fleet widget tick spends.
 */
public class FleetTileService extends TileService {

    @Override
    public void onStartListening() {
        super.onStartListening();
        refresh();
    }

    @Override
    public void onClick() {
        super.onClick();
        // Immediate refresh on tap — the shade is open, so the user watches.
        refresh();
    }

    private void refresh() {
        final Context ctx = getApplicationContext();
        final Tile tile = getQsTile();
        if (tile == null) {
            return;
        }
        BaseWidget.post(new Runnable() {
            @Override
            public void run() {
                Server[] all = ServerStore.loadServers(ctx);
                if (all.length == 0) {
                    tile.setState(Tile.STATE_UNAVAILABLE);
                    tile.setLabel(ctx.getString(R.string.widget_tile_label));
                    tile.setStateDescription(ctx.getString(R.string.widget_tile_none));
                    tile.updateTile();
                    return;
                }
                int ok = 0, warn = 0, crit = 0, down = 0;
                String worstDown = "";
                for (Server s : all) {
                    Ssh.Result r = Ssh.exec(s, RemoteCmd.FLEET_CMD, 12000);
                    if (r.failed()) {
                        down++;
                        if (worstDown.isEmpty()) {
                            worstDown = s.label();
                        }
                        continue;
                    }
                    RemoteCmd.Fleet f = RemoteCmd.Fleet.parse(r.out);
                    String h = f.health();
                    if ("crit".equals(h)) {
                        crit++;
                    } else if ("warn".equals(h)) {
                        warn++;
                    } else {
                        ok++;
                    }
                }
                tile.setLabel(ctx.getString(R.string.widget_tile_label));
                if (down == 0 && crit == 0 && warn == 0) {
                    tile.setState(Tile.STATE_ACTIVE);
                    tile.setStateDescription(ctx.getString(R.string.widget_tile_desc_ok));
                } else if (down > 0) {
                    tile.setState(Tile.STATE_INACTIVE);
                    tile.setStateDescription(
                            ctx.getString(R.string.widget_tile_desc_crit, worstDown));
                } else {
                    tile.setState(Tile.STATE_INACTIVE);
                    tile.setStateDescription(
                            ctx.getString(R.string.widget_tile_desc_warn, warn + crit));
                }
                tile.updateTile();
            }
        });
    }
}
