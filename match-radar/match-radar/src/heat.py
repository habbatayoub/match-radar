"""The heat calculator. Pure maths: snapshots in, numbers out.

A snapshot looks like:
  {"minute": 62,
   "home": {"goals": 1, "sot": 3, "shots": 8, "corners": 4, "fouls": 9},
   "away": {...same keys...}}
Counters are cumulative, so the difference between two snapshots is
exactly what happened between them.
"""

KEYS = ("goals", "sot", "shots", "corners", "fouls")
ZERO = {k: 0 for k in KEYS}
RANK = {"cold": 0, "warming": 1, "hot": 2}


def _with_baseline(snaps):
    """Prepend a 0-0 snapshot at minute 0 so the first poll counts too."""
    if snaps and snaps[0]["minute"] <= 0:
        return snaps
    return [{"minute": 0, "home": dict(ZERO), "away": dict(ZERO)}] + list(snaps)


def _delta(a, b):
    return {k: max(0, b[k] - a[k]) for k in KEYS}


def slice_score(d, w):
    other_shots = max(0, d["shots"] - d["sot"])  # off target + blocked
    return (w["goal"] * d["goals"]
            + w["shot_on_target"] * d["sot"]
            + w["shot_other"] * other_shots
            + w["corner"] * d["corners"])


def _momentum(snaps, side, cfg):
    latest = snaps[-1]["minute"]
    total = 0.0
    for a, b in zip(snaps, snaps[1:]):
        score = slice_score(_delta(a[side], b[side]), cfg["weights"])
        age = max(0, latest - b["minute"])
        total += score * 0.5 ** (age / cfg["half_life_minutes"])  # older = weaker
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
    return {"minute": minute, "heat": round(now["heat"], 2), "trend": round(trend, 2),
            "home": round(now["home"], 2), "away": round(now["away"], 2), "state": state}
