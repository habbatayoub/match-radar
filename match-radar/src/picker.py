"""Lists today's matches in your leagues and manages data/picks.json.

  python -m src.picker                       -> refresh data/today.md
  python -m src.picker --ids "123 456"       -> add these fixtures to the picks
  python -m src.picker --ids "-123"          -> remove one
  python -m src.picker --ids clear           -> empty the picks
"""
import argparse
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import api
from .common import DATA, PICKS, load_json, load_settings, parse_dt, save_json, utcnow


def to_pick(fx, leagues):
    lg = fx["league"]["id"]
    return {
        "id": fx["fixture"]["id"],
        "label": f"{fx['teams']['home']['name']} vs {fx['teams']['away']['name']}",
        "league": lg,
        "league_name": leagues.get(lg, {}).get("name", fx["league"]["name"]),
        "kickoff": parse_dt(fx["fixture"]["date"]).astimezone(timezone.utc).isoformat(timespec="seconds"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--date", default="")
    args = ap.parse_args()

    cfg = load_settings()
    tz = ZoneInfo(cfg["timezone"])
    date = args.date.strip() or datetime.now(tz).date().isoformat()
    leagues = {int(l["id"]): l for l in cfg["leagues"]}

    fixtures = api.get("fixtures", {"date": date, "timezone": cfg["timezone"]})
    mine = [fx for fx in fixtures if fx["league"]["id"] in leagues]
    mine.sort(key=lambda fx: (leagues[fx["league"]["id"]]["priority"], fx["fixture"]["date"]))

    lines = [f"# Matches on {date} ({cfg['timezone']})", "",
             "Run the **Pick matches** workflow with the IDs you want to monitor.", ""]
    current = None
    for fx in mine:
        name = leagues[fx["league"]["id"]]["name"]
        if name != current:
            lines += ["", f"## {name}", "", "| ID | Kickoff | Match |", "|---|---|---|"]
            current = name
        t = parse_dt(fx["fixture"]["date"]).astimezone(tz).strftime("%H:%M")
        lines.append(f"| {fx['fixture']['id']} | {t} | {fx['teams']['home']['name']} vs {fx['teams']['away']['name']} |")
    if not mine:
        lines.append("_No matches in your leagues on this date._")
    (DATA).mkdir(exist_ok=True)
    (DATA / "today.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(mine)} matches written to data/today.md")

    tokens = [t for t in re.split(r"[\s,]+", args.ids.strip()) if t]
    if not tokens:
        return
    picks = (load_json(PICKS, {"matches": []}) or {"matches": []})["matches"]
    if tokens == ["clear"]:
        picks = []
    else:
        by_id = {fx["fixture"]["id"]: fx for fx in fixtures}
        for t in tokens:
            if t.startswith("-") and t[1:].isdigit():
                picks = [p for p in picks if p["id"] != int(t[1:])]
            elif t.isdigit():
                fid = int(t)
                fx = by_id.get(fid)
                if fx is None:  # not on that date: look it up directly
                    found = api.get("fixtures", {"id": fid})
                    fx = found[0] if found else None
                if fx is None:
                    print(f"[warn] fixture {fid} not found")
                    continue
                picks = [p for p in picks if p["id"] != fid] + [to_pick(fx, leagues)]
            else:
                print(f"[warn] ignoring '{t}'")
    cutoff = utcnow() - timedelta(days=2)  # forget old picks
    picks = [p for p in picks if parse_dt(p["kickoff"]) > cutoff]
    save_json(PICKS, {"matches": picks})
    print("Picks now:", [p["label"] for p in picks])


if __name__ == "__main__":
    main()
