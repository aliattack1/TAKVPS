package dev.takvps.takvps;

import java.util.List;

/**
 * v5 (idea #3): trend math over the samples we ALREADY keep per widget
 * (WidgetHistory ring buffers, probe history). Pure functions, no Android —
 * unit-testable on the JVM like RemoteCmd.
 *
 * Method: least-squares slope over the last N samples. For disk usage the
 * slope (%/sample) converts to days-to-full using the sample interval; we
 * deliberately do NOT extrapolate from <8 samples (a two-point line through
 * one noisy hour is astrology, not statistics).
 */
final class Trend {

    private Trend() {
    }

    /** Direction summary for an arrow glyph. */
    static final int UP = 1;
    static final int DOWN = -1;
    static final int FLAT = 0;

    /**
     * Least-squares slope of the series, in units per sample.
     * Returns 0.0 for null/too-short series.
     */
    static double slope(List<Integer> series) {
        if (series == null || series.size() < 2) {
            return 0.0;
        }
        int n = series.size();
        double sumX = 0, sumY = 0, sumXY = 0, sumXX = 0;
        for (int i = 0; i < n; i++) {
            double x = i;
            double y = series.get(i);
            sumX += x;
            sumY += y;
            sumXY += x * y;
            sumXX += x * x;
        }
        double denom = n * sumXX - sumX * sumX;
        if (denom == 0) {
            return 0.0;
        }
        return (n * sumXY - sumX * sumY) / denom;
    }

    /** Arrow direction from the slope, with a dead band so noise reads flat.
     *  Dead band: 0.05%/sample — at a 60s interval that's 3%/hour, well
     *  above measurement jitter on /proc counters. */
    static int direction(List<Integer> series) {
        double s = slope(series);
        if (s > 0.05) {
            return UP;
        }
        if (s < -0.05) {
            return DOWN;
        }
        return FLAT;
    }

    /** Arrow glyph for the direction. */
    static String arrow(int dir) {
        return dir == UP ? "▲" : dir == DOWN ? "▼" : "–";
    }

    /**
     * Days until the series would reach `target` (e.g. 100 for disk-full),
     * given samples taken every `intervalSec` seconds. Negative = never
     * (flat or falling). Requires >= 8 samples — see class doc.
     */
    static int daysToTarget(List<Integer> series, int target, int intervalSec) {
        if (series == null || series.size() < 8) {
            return -1;
        }
        int interval = Math.max(15, intervalSec);
        double s = slope(series);
        if (s <= 0.0) {
            return -1;                        // not growing — cannot fill
        }
        double now = series.get(series.size() - 1);
        if (now >= target) {
            return 0;                         // already there
        }
        double samplesLeft = (target - now) / s;
        double days = samplesLeft * interval / 86400.0;
        return (int) Math.ceil(days);
    }

    /** Cap a prediction so a noisy young series can't claim "full in 400d":
     *  beyond 90 days the trend is meaningless; show "no trend" instead. */
    static int capDays(int days) {
        return days >= 1 && days <= 90 ? days : -1;
    }
}
