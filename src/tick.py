"""One poll. Run every 5 minutes by GitHub Actions."""
from datetime import timedelta

from . import api, heat, notify
from .common import (DAY_STATE, MATCHES, PICKS, load_json, load_settings,
                     parse_dt, save_json, utcnow)

LIVE = {"1H", "2H", "ET"}
FINISHED = {"FT", "AET", "PEN", "PST", "CANC", "ABD", "AWD", "WO"}


def num(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return v
    try:
        return float(str(v).strip().rstrip("%"))
    except ValueError:
        return 0


def side(goals, stat_blocks, team_id):
    stats = {}
    for b in stat_blocks:
        if b["team"]["id"] == team_id:
            stats = {s["type"]: s["value"] for s in b["statistics"]}
    return {
        "goals": int(goals or 0),
        "sot": int(num(stats.get("Shots on Goal"))),
        "shots": int(num(stats.get("Total Shots"))),
        "corners": int(num(stats.get("Corner Kicks"))),
        "fouls": int(num(stats.get("Fouls"))),
    }


def build_snapshot(fx, last_minute):
    blocks = fx.get("statistics") or []
    if not blocks:  # fallback if the multi-fixture call carries no statistics
        print(f"[warn] no statistics in fixtures?ids for {fx['fixture']['id']}, using fixtures/statistics")
        blocks = api.get("fixtures/statistics", {"fixture": fx["fixture"]["id"]})
    seen = sorted({s["type"] for b in blocks for s in b["statistics"]})
    print(f"[info] stat types available: {seen}")
    elapsed = fx["fixture"]["status"].get("elapsed") or 0
    return {
        "minute": max(elapsed, last_minute),
        "status": fx["fixture"]["status"]["short"],
        "at": utcnow().isoformat(timespec="seconds"),
        "home": side(fx["goals"]["home"], blocks, fx["teams"]["home"]["id"]),
        "away": side(fx["goals"]["away"], blocks, fx["teams"]["away"]["id"]),
    }


def message(st, snap, ev, cfg):
    r = heat.recent(st["snapshots"], cfg["recent_window_minutes"])
    h, a = r["home"], r["away"]
    if ev["state"] == "hot":
        head = "🔥 Heating up, tune in"
    else:
        head = "🌤 Warming up, keep an eye on it"
    return (f"{head}\n{st['label']}  {snap['home']['goals']}-{snap['away']['goals']}  ({snap['minute']}')\n"
            f"{st.get('league_name', '')}\n"
            f"Last {cfg['recent_window_minutes']} min: shots {h['shots']}-{a['shots']}, "
            f"on target {h['sot']}-{a['sot']}, corners {h['corners']}-{a['corners']}\n"
            f"Heat {ev['heat']:.1f} (trend {ev['trend']:+.1f})")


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
    st["last_alert"] = {"rank": rank, "at": now.isoformat(timespec="seconds")}
    st["alerts"].append({"minute": snap["minute"], "state": ev["state"], "heat": ev["heat"]})
    day["alerts"] += 1


def new_state(m):
    return {"id": m["id"], "label": m["label"], "league": m.get("league"),
            "league_name": m.get("league_name", ""), "kickoff": m["kickoff"],
            "done": False, "snapshots": [], "series": [], "alerts": [],
            "last_rank": 0, "last_alert": {"rank": 0, "at": None}}


def main():
    cfg = load_settings()
    picks = (load_json(PICKS, {"matches": []}) or {"matches": []})["matches"]
    now = utcnow()

    active = []
    for m in picks:
        path = MATCHES / f"{m['id']}.json"
        st = load_json(path) or new_state(m)
        ko = parse_dt(m["kickoff"])
        if st["done"] or now < ko:
            continue
        if now > ko + timedelta(hours=cfg["max_match_hours"]):
            st["done"] = True
            save_json(path, st)
            continue
        active.append((m, st, path))

    if not active:
        print("No picked match is live right now. Nothing to do.")
        return

    ids = "-".join(str(m["id"]) for m, _, _ in active)
    by_id = {fx["fixture"]["id"]: fx for fx in api.get("fixtures", {"ids": ids})}

    day = load_json(DAY_STATE, {}) or {}
    today = now.date().isoformat()
    if day.get("date") != today:
        day = {"date": today, "alerts": 0}

    for m, st, path in active:
        fx = by_id.get(m["id"])
        if not fx:
            print(f"[warn] fixture {m['id']} missing from API response")
            continue
        status = fx["fixture"]["status"]["short"]
        if status in FINISHED:
            st["done"] = True
        elif status in LIVE:  # skips NS and half-time
            last_min = st["snapshots"][-1]["minute"] if st["snapshots"] else 0
            snap = build_snapshot(fx, last_min)
            st["snapshots"].append(snap)
            ev = heat.evaluate(st["snapshots"], cfg, st.get("league"))
            st["series"].append({k: ev[k] for k in ("minute", "heat", "trend", "state")})
            print(f"[{st['label']}] {snap['minute']}' heat {ev['heat']} trend {ev['trend']} -> {ev['state']}")
            maybe_alert(st, snap, ev, cfg, day)
        else:
            print(f"[{st['label']}] status {status}, not polling")
        save_json(path, st)

    save_json(DAY_STATE, day)


if __name__ == "__main__":
    main()
