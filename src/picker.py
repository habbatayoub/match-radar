"""Lists the day's matches in your leagues and manages data/picks.json.

  python -m src.picker                       -> refresh data/today.md
  python -m src.picker --ids "AbCd1234 ..."  -> add these match ids to the picks
  python -m src.picker --ids "-AbCd1234"     -> remove one
  python -m src.picker --ids clear           -> empty the picks
  python -m src.picker --date 2026-12-12     -> another day (within a few days of today)
"""
import argparse
import re
from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import api
from .common import DATA, PICKS, load_json, load_settings, parse_dt, save_json, utcnow

LIVE_PATH = "/api/flashscore/football/live"
STATUS = {"1": "⏳", "2": "🟢 live", "3": "✅"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def league_for(tournament, leagues):
    """First configured competition matching this tournamentName, or None.
    'tournament' = exact name; 'contains' = all words must appear; 'exclude' = none may appear."""
    n = norm(tournament)
    for lg in leagues:
        if "tournament" in lg:
            if n == norm(lg["tournament"]):
                return lg
        elif all(norm(t) in n for t in lg.get("contains", ["\0"])) \
                and not any(norm(x) in n for x in lg.get("exclude", [])):
            return lg
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--date", default="")
    args = ap.parse_args()

    cfg = load_settings()
    tz = ZoneInfo(cfg["timezone"])
    today = datetime.now(tz).date()
    target = date.fromisoformat(args.date.strip()) if args.date.strip() else today
    offset = (target - today).days

    data = api.get(LIVE_PATH, {"offset": offset} if offset else None)
    leagues = cfg["leagues"]
    mine = [e for e in data if league_for(e.get("tournamentName"), leagues)]
    mine.sort(key=lambda e: (league_for(e["tournamentName"], leagues)["priority"], e["startDateTimeUtc"]))

    lines = [f"# Matches on {target.isoformat()} ({cfg['timezone']})", "",
             "Run the **Pick matches** workflow with the IDs you want to monitor.", ""]
    current = None
    for e in mine:
        name = league_for(e["tournamentName"], leagues)["name"]
        if name != current:
            lines += ["", f"## {name}", "", "| ID | Kickoff | Match | Status |", "|---|---|---|---|"]
            current = name
        t = parse_dt(e["startDateTimeUtc"]).astimezone(tz).strftime("%H:%M")
        lines.append(f"| {e['eventId']} | {t} | {e['homeName']} vs {e['awayName']} | "
                     f"{STATUS.get(str(e.get('eventStageTypeId')), e.get('eventStage'))} |")
    if not mine:
        lines.append("_No matches in your leagues on this date._")

    # help check that the league names in settings.json match the feed
    regions = ("SPAIN", "ENGLAND", "ITALY", "GERMANY", "FRANCE", "MOROCCO", "EUROPE", "AFRICA", "ASIA", "WORLD")
    names = Counter(e["tournamentName"] for e in data if str(e.get("tournamentName", "")).startswith(regions))
    lines += ["", "---", "", "Competitions in the feed for these regions today (✓ = in your list). "
              "If something you want is missing, add it to settings.json:", ""]
    lines += [f"- {'✓' if league_for(n, leagues) else '✗'} {n} ({c})" for n, c in sorted(names.items())] or ["- none"]

    DATA.mkdir(exist_ok=True)
    (DATA / "today.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(mine)} matches written to data/today.md ({len(data)} in the feed)")

    picks = (load_json(PICKS, {"matches": []}) or {"matches": []})["matches"]

    # forget old picks on every run (their saved data stays in data/matches as history)
    keep = timedelta(hours=cfg.get("keep_picks_hours", 12))
    fresh = [p for p in picks if parse_dt(p["kickoff"]) > utcnow() - keep]
    removed_old = len(picks) - len(fresh)
    picks = fresh
    if removed_old:
        print(f"Removed {removed_old} old pick(s)")

    tokens = [t for t in re.split(r"[\s,]+", args.ids.strip()) if t]
    if not tokens:
        if removed_old:
            save_json(PICKS, {"matches": picks})
        return
    if tokens == ["clear"]:
        picks = []
    else:
        by_id = {e["eventId"]: e for e in data}
        for t in tokens:
            if t.startswith("-"):
                picks = [p for p in picks if p["id"] != t[1:]]
            elif re.fullmatch(r"[A-Za-z0-9]{8}", t):
                e = by_id.get(t)
                if e is None:
                    print(f"[warn] {t} is not in the feed for {target}; use the --date of that match")
                    continue
                lg = league_for(e.get("tournamentName"), leagues)
                pick = {"id": t, "label": f"{e['homeName']} vs {e['awayName']}",
                        "home": e["homeName"], "away": e["awayName"],
                        "espn": lg.get("espn") if lg else None,
                        "league": lg["name"] if lg else None,
                        "league_name": lg["name"] if lg else e.get("tournamentName", ""),
                        "kickoff": e["startDateTimeUtc"].replace(".000Z", "+00:00").replace("Z", "+00:00")}
                picks = [p for p in picks if p["id"] != t] + [pick]
            else:
                print(f"[warn] ignoring '{t}'")
    save_json(PICKS, {"matches": picks})
    print("Picks now:", [p["label"] for p in picks])


if __name__ == "__main__":
    main()
