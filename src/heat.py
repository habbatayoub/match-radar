"""The heat calculator. Pure maths: snapshots in, numbers out.

A snapshot looks like:
  {"minute": 62,
   "home": {"goals": 1, "xg": 0.8, "sot": 3, "shots": 8, "corners": 4,
            "fouls": 9, "big": 1, "box": 14},
   "away": {...same keys...}}
Counters are cumulative, so the difference between two snapshots is
exactly what happened between them.
"""
import math

KEYS = ("goals", "xg", "sot", "shots", "corners", "fouls", "big", "box")
ZERO = {k: 0 for k in KEYS}
RANK = {"cold": 0, "warming": 1, "hot": 2}


def _with_baseline(snaps):
    """Prepend a 0-0 snapshot at minute 0 so the first poll counts too."""
    if snaps and snaps[0]["minute"] <= 0:
        return snaps
    return [{"minute": 0, "home": dict(ZERO), "away": dict(ZERO)}] + list(snaps)


def _delta(a, b):
    return {k: max(0, b.get(k, 0) - a.get(k, 0)) for k in KEYS}


def slice_score(d, w):
    other_shots = max(0, d["shots"] - d["sot"])  # off target + blocked
    return (w["goal"] * d["goals"]
            + w["shot_on_target"] * d["sot"]
            + w["shot_other"] * other_shots
            + w["corner"] * d["corners"]
            + w.get("big_chance", 0) * d["big"]
            + w.get("xg", 0) * d["xg"]
            + w.get("box_touch", 0) * d["box"])


def _momentum(snaps, side, cfg):
    """Sum of what happened in each slice, faded by how long ago it happened.

    A slice covering minutes a..b is weighted by the AVERAGE fade over that
    span, so a late 10-minute poll and a normal 5-minute poll are treated alike.
    """
    latest = snaps[-1]["minute"]
    hl = cfg["half_life_minutes"]
    k = math.log(2) / hl
    total = 0.0
    for a, b in zip(snaps, snaps[1:]):
        score = slice_score(_delta(a[side], b[side]), cfg["weights"])
        if score == 0:
            continue
        dt = max(b["minute"] - a["minute"], 1)
        age_end = max(0, latest - b["minute"])
        age_start = age_end + dt
        fade = (math.exp(-k * age_end) - math.exp(-k * age_start)) / (k * dt)
        total += score * fade
    return total


def _at_or_before(snaps, minute):
    best = snaps[0]
    for s in snaps:
        if s["minute"] <= minute:
            best = s
    return best


def recent(snaps, window):
    """What each side did in the last `window` game-minutes."""
    snaps = _with_baseline(snaps)
    last = snaps[-1]
    ref = _at_or_before(snaps, last["minute"] - window)
    return {side: _delta(ref[side], last[side]) for side in ("home", "away")}


def heat_at(snaps, cfg):
    snaps = _with_baseline(snaps)
    mh = _momentum(snaps, "home", cfg)
    ma = _momentum(snaps, "away", cfg)
    r = recent(snaps, cfg["recent_window_minutes"])
    fouls = r["home"]["fouls"] + r["away"]["fouls"]
    heat = mh + ma + cfg["two_sided_bonus"] * min(mh, ma) - cfg["foul_penalty"] * fouls
    return {"heat": max(0.0, heat), "home": mh, "away": ma}


def score100(heat_value, warm_t, hot_t):
    """Map raw heat to a 0-100 gauge: warming line = 40, hot line = 70, twice the hot line = 100."""
    if heat_value <= 0:
        return 0
    if heat_value < warm_t:
        return round(40 * heat_value / warm_t)
    if heat_value < hot_t:
        return round(40 + 30 * (heat_value - warm_t) / (hot_t - warm_t))
    return min(100, round(70 + 30 * (heat_value - hot_t) / hot_t))


def evaluate(snaps, cfg, league_id=None):
    now = heat_at(snaps, cfg)
    minute = snaps[-1]["minute"]
    earlier = [s for s in snaps if s["minute"] <= minute - cfg["trend_lookback_minutes"]]
    trend = now["heat"] - heat_at(earlier, cfg)["heat"]

    mult = cfg.get("league_threshold_multiplier", {}).get(str(league_id), 1.0)
    hot_t = cfg["thresholds"]["worth_watching"] * mult
    warm_t = cfg["thresholds"]["warming"] * mult

    if minute < cfg["min_minute"]:
        state = "cold"
    elif now["heat"] >= hot_t and trend >= cfg["hot_min_trend"]:
        state = "hot"
    elif now["heat"] >= warm_t and trend > 0:
        state = "warming"
    else:
        state = "cold"
    return {"minute": minute, "heat": round(now["heat"], 2), "score": score100(now["heat"], warm_t, hot_t),
            "trend": round(trend, 2),
            "home": round(now["home"], 2), "away": round(now["away"], 2), "state": state}
