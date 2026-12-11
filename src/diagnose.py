"""Prints a health report for the whole system (used by the Diagnose workflow).

Shows: which secrets exist (yes/no only, never the values), the picks, whether each
match has saved data, what ESPN says about each match, and optionally what SportDB's
live list says (costs 1 request, only when DIAG_API=true).
"""
import os

from . import api, espn
from .common import DATA, MATCHES, PICKS, load_json, load_settings, parse_dt, utcnow


def yn(v):
    return "yes" if v else "NO"


def main():
    cfg = load_settings()
    now = utcnow()
    print(f"Now (UTC): {now:%Y-%m-%d %H:%M}")

    print("\n== Secrets present (yes/no only) ==")
    for k in ("SPORTDB_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"):
        print(f"  {k}: {yn(os.environ.get(k))}")

    picks = (load_json(PICKS, {"matches": []}) or {"matches": []})["matches"]
    print(f"\n== Picked matches: {len(picks)} ==")
    cache = {}
    for m in picks:
        ko = parse_dt(m["kickoff"])
        mins = (now - ko).total_seconds() / 60
        print(f"- {m['label']} [{m['id']}] ({m.get('league_name')}) kickoff {ko:%H:%M} UTC, {mins:+.0f} min from kickoff")
        st = load_json(MATCHES / f"{m['id']}.json")
        if st is None:
            print("    match file: MISSING (the Monitor has not saved any data for it yet)")
        else:
            last = st["series"][-1] if st["series"] else None
            print(f"    match file: {len(st['snapshots'])} snapshots, done={st['done']}, alerts={len(st['alerts'])}, last={last}")
        slug = m.get("espn")
        if slug and cfg.get("use_espn"):
            home, away = m.get("home"), m.get("away")
            if not (home and away):
                home, _, away = m["label"].partition(" vs ")
            print(f"    ESPN ({slug}): {espn.lookup(slug, home, away, ko, cache) or 'not found'}")

    push_file = load_json(DATA / "push.json", {"subscriptions": []}) or {}
    print(f"\n== Saved phones for push: {len(push_file.get('subscriptions', []))} ==")

    if os.environ.get("DIAG_API") == "true" and picks:
        print("\n== SportDB live list (1 request) ==")
        try:
            live = {e["eventId"]: e for e in api.get("/api/flashscore/football/live")}
            for m in picks:
                e = live.get(m["id"])
                print(f"- {m['label']}: " + (f"stage={e.get('eventStage')} type={e.get('eventStageTypeId')} "
                                             f"score={e.get('homeScore')}-{e.get('awayScore')} gameTime={e.get('gameTime')!r}"
                                             if e else "NOT in the live list"))
        except Exception as ex:
            print(f"SportDB call failed: {type(ex).__name__}: {ex}")


if __name__ == "__main__":
    main()
