"""One poll. Run every 5 minutes by GitHub Actions.

Per tick: ONE call for the day's live list (scores + status of every match),
plus ONE stats call per picked match that is in play.
"""
import re
from datetime import timedelta

from . import api, espn, heat, notify, push
from .common import (DAY_STATE, MATCHES, PICKS, load_json, load_settings,
                     parse_dt, save_json, utcnow)

LIVE_PATH = "/api/flashscore/football/live"
STATS_PATH = "/api/flashscore/match/{id}/stats"

# stat name in the API -> key in our snapshots
WANTED = {
    "Expected goals (xG)": "xg",
    "Total shots": "shots",
    "Shots on target": "sot",
    "Corner kicks": "corners",
    "Fouls": "fouls",
    "Big chances": "big",
    "Touches in opposition box": "box",
}


def num(v):
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(v)) if v is not None else None
    return float(m.group(1)) if m else 0.0


def parse_stats(resp):
    """-> (home dict, away dict) from the 'Match' block. Names repeat, first one wins."""
    home = {k: 0 for k in WANTED.values()}
    away = dict(home)
    block = next((b for b in resp if b.get("period") == "Match"), resp[0] if resp else None)
    seen = set()
    for s in (block or {}).get("stats", []):
        key = WANTED.get(s.get("statName"))
        if key is None or key in seen:
            continue
        seen.add(key)
        home[key] = num(s.get("homeValue"))
        away[key] = num(s.get("awayValue"))
    for d in (home, away):
        for k in d:
            d[k] = round(d[k], 2) if k == "xg" else int(d[k])
    return home, away


def estimate_minute(entry, kickoff, now):
    """The details endpoint has no minute, so use gameTime if present, else the clock."""
    m = re.match(r"\s*(\d+)", str(entry.get("gameTime", "")))
    if m and int(m.group(1)) > 0:
        return int(m.group(1))
    e = (now - kickoff).total_seconds() / 60
    if e <= 45:
        minute = e
    elif e <= 60:   # half-time window
        minute = 45
    else:
        minute = e - 15
    return int(max(0, min(minute, 120)))


def stage_kind(entry):
    """'scheduled' | 'live' | 'break' | 'finished'"""
    t = str(entry.get("eventStageTypeId", ""))
    name = str(entry.get("eventStage", "")).upper()
    if t == "3":
        return "finished"
    if t == "2":
        return "break" if ("HALF" in name or "BREAK" in name or "PAUSE" in name) else "live"
    return "scheduled"


def build_snapshot(match_id, entry, st, kickoff, now, info):
    stats = api.get(STATS_PATH.format(id=match_id))
    home, away = parse_stats(stats)
    hs, as_ = entry.get("homeScore"), entry.get("awayScore")
    if not hs and not as_ and info:  # no SportDB score: use ESPN's
        hs, as_ = info.get("home_score"), info.get("away_score")
    home["goals"] = int(num(hs))
    away["goals"] = int(num(as_))
    if info and info.get("minute") is not None and info["state"] == "in":
        minute = info["minute"]
        source = "espn"
    else:
        minute = estimate_minute(entry, kickoff, now)
        source = "clock"
    last = st["snapshots"][-1]["minute"] if st["snapshots"] else 0
    return {"minute": max(minute, last), "minute_source": source,
            "stage": entry.get("eventStage") or (info or {}).get("stage"),
            "at": now.isoformat(timespec="seconds"),
            "home": home, "away": away}


def message(st, snap, ev, cfg):
    r = heat.recent(st["snapshots"], cfg["recent_window_minutes"])
    h, a = r["home"], r["away"]
    head = "🔥 Heating up, tune in" if ev["state"] == "hot" else "🌤 Warming up, keep an eye on it"
    return (f"{head}\n{st['label']}  {snap['home']['goals']}-{snap['away']['goals']}  ({snap['minute']}')\n"
            f"{st.get('league_name', '')}\n"
            f"Last {cfg['recent_window_minutes']} min: shots {h['shots']}-{a['shots']}, "
            f"on target {h['sot']}-{a['sot']}, corners {h['corners']}-{a['corners']}, "
            f"xG {h['xg']:.2f}-{a['xg']:.2f}\n"
            f"Heat {ev['score']}/100 (trend {ev['trend']:+.1f})")


def push_text(st, snap, ev, cfg):
    r = heat.recent(st["snapshots"], cfg["recent_window_minutes"])
    h, a = r["home"], r["away"]
    icon, word = ("🔥", "heating up") if ev["state"] == "hot" else ("🌤", "warming up")
    title = f"{icon} {st['label']} is {word}"
    body = (f"{snap['home']['goals']}-{snap['away']['goals']} ({snap['minute']}') · shots {h['shots']}-{a['shots']}, "
            f"on target {h['sot']}-{a['sot']}, xG {h['xg']:.1f}-{a['xg']:.1f}")
    return title, body


def maybe_alert(st, snap, ev, cfg, day):
    rank = heat.RANK[ev["state"]]
    prev = st["last_rank"]
    st["last_rank"] = rank
    if rank == 0 or rank <= prev:  # only alert on an upgrade
        return
    la = st["last_alert"]
    now = utcnow()
    cooled = la["at"] is None or (now - parse_dt(la["at"])).total_seconds() >= cfg["alert_cooldown_minutes"] * 60
    if not (rank > la["rank"] or cooled):
        return
    if day["alerts"] >= cfg["daily_alert_cap"]:
        print("[alert] daily cap reached, skipping")
        return
    notify.send(message(st, snap, ev, cfg), silent=(ev["state"] == "warming"))
    if cfg.get("push", True):
        title, body = push_text(st, snap, ev, cfg)
        push.send_all(title, body, st["id"], f"{st['id']}-{ev['state']}")
    st["last_alert"] = {"rank": rank, "at": now.isoformat(timespec="seconds")}
    st["alerts"].append({"minute": snap["minute"], "state": ev["state"], "heat": ev["heat"], "score": ev["score"]})
    day["alerts"] += 1


def new_state(m):
    return {"id": m["id"], "label": m["label"], "league": m.get("league"),
            "league_name": m.get("league_name", ""), "kickoff": m["kickoff"],
            "home": m.get("home"), "away": m.get("away"), "espn": m.get("espn"),
            "done": False, "snapshots": [], "series": [], "alerts": [],
            "last_rank": 0, "last_alert": {"rank": 0, "at": None}}


def espn_info(m, st, ko, cfg, cache):
    slug = m.get("espn")
    if not (cfg.get("use_espn") and slug):
        return None
    home, away = m.get("home"), m.get("away")
    if not (home and away):
        home, _, away = st["label"].partition(" vs ")
    return espn.lookup(slug, home, away, ko, cache)


def main():
    cfg = load_settings()
    picks = (load_json(PICKS, {"matches": []}) or {"matches": []})["matches"]
    now = utcnow()

    active = []
    for m in picks:
        path = MATCHES / f"{m['id']}.json"
        st = load_json(path) or new_state(m)
        ko = parse_dt(m["kickoff"])
        if st["done"] or now < ko + timedelta(minutes=cfg["start_after_minutes"]):
            continue
        if now > ko + timedelta(hours=cfg["max_match_hours"]):
            st["done"] = True
            save_json(path, st)
            continue
        active.append((m, st, path, ko))

    if not active:
        print("No picked match to poll right now. Nothing to do.")
        return

    # 1) free check with ESPN: skip half-time / not-started matches, finish ended ones
    cache, todo = {}, []
    for m, st, path, ko in active:
        info = espn_info(m, st, ko, cfg, cache)
        if info and info["state"] == "post":
            st["done"] = True
            save_json(path, st)
            print(f"[{st['label']}] finished (ESPN)")
        elif info and (info["state"] == "break" or (info["state"] == "pre" and now - ko < timedelta(minutes=30))):
            print(f"[{st['label']}] {info['state']} (ESPN), skipping SportDB")
        else:
            todo.append((m, st, path, ko, info))
    if not todo:
        print("Nothing in play right now.")
        return

    # 2) SportDB: one live list for everything, then stats per match in play
    live = api.get(LIVE_PATH)
    by_id = {e["eventId"]: e for e in live}

    day = load_json(DAY_STATE, {}) or {}
    today = now.date().isoformat()
    if day.get("date") != today:
        day = {"date": today, "alerts": 0}

    for m, st, path, ko, info in todo:
        entry = by_id.get(m["id"], {})
        kind = stage_kind(entry) if entry else "scheduled"
        if info and info["state"] == "in" and kind == "scheduled":
            kind = "live"  # ESPN says it is on, SportDB's list lags behind
        if kind == "finished":
            st["done"] = True
        elif kind == "live":
            snap = build_snapshot(m["id"], entry, st, ko, now, info)
            st["snapshots"].append(snap)
            ev = heat.evaluate(st["snapshots"], cfg, st.get("league_name"))
            st["series"].append({k: ev[k] for k in ("minute", "heat", "score", "trend", "state")})
            print(f"[{st['label']}] {snap['minute']}' ({snap['minute_source']}) "
                  f"{snap['home']['goals']}-{snap['away']['goals']} "
                  f"heat {ev['heat']} (score {ev['score']}/100) trend {ev['trend']} -> {ev['state']}")
            maybe_alert(st, snap, ev, cfg, day)
        else:
            print(f"[{st['label']}] {entry.get('eventStage', 'not in the live list')}, not polling")
        save_json(path, st)

    save_json(DAY_STATE, day)


if __name__ == "__main__":
    main()
