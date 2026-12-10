"""Optional second source: ESPN's public (undocumented) scoreboard JSON.

It gives what SportDB's feed lacks: the match minute, the period (first half,
half-time, second half) and a second opinion on the score. It is free, needs
no key, and does not use up your SportDB requests. If anything fails here we
just return None and the poller falls back to its clock estimate.
"""
import difflib
import json
import re
import urllib.request
from datetime import timedelta

BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def fetch_scoreboard(slug, day):
    """day: a date. Returns a list of ESPN events, or None on any failure."""
    url = f"{BASE}/{slug}/scoreboard?dates={day.strftime('%Y%m%d')}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "match-radar/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.load(r)
        print(f"[espn] {slug} {day} ok ({len(body.get('events', []))} events)")
        return body.get("events", [])
    except Exception as e:
        print(f"[espn] {slug} {day} failed: {type(e).__name__}")
        return None


def _competition(ev):
    comps = ev.get("competitions") or [{}]
    return comps[0]


def _names(team):
    return [norm(team.get(k)) for k in ("displayName", "shortDisplayName", "name", "location", "abbreviation") if team.get(k)]


def _similar(name, variants):
    n = norm(name)
    return max([difflib.SequenceMatcher(None, n, v).ratio() for v in variants] + [0.0])


def _parse_dt(s):
    from datetime import datetime, timezone
    s = s.replace("Z", "+00:00")
    if re.search(r"T\d\d:\d\d[+-]", s):  # '2026-12-09T20:00+00:00' (no seconds)
        s = re.sub(r"T(\d\d:\d\d)", r"T\1:00", s, count=1)
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def find_event(events, home, away, kickoff):
    best, best_score = None, 0.0
    for ev in events or []:
        try:
            if abs(_parse_dt(ev["date"]) - kickoff) > timedelta(minutes=45):
                continue
        except Exception:
            continue
        comp = _competition(ev)
        sides = {c.get("homeAway"): c.get("team", {}) for c in comp.get("competitors", [])}
        if "home" not in sides or "away" not in sides:
            continue
        score = _similar(home, _names(sides["home"])) + _similar(away, _names(sides["away"]))
        if score > best_score:
            best, best_score = ev, score
    return best if best_score >= 1.2 else None  # both names fairly similar


def parse_event(ev):
    comp = _competition(ev)
    status = ev.get("status") or comp.get("status") or {}
    stype = status.get("type", {})
    name = str(stype.get("name", "")).upper()
    state = stype.get("state", "pre")  # pre | in | post
    if state == "in" and ("HALFTIME" in name or "DELAY" in name or "SUSPEND" in name):
        state = "break"
    minute = None
    m = re.match(r"\s*(\d+)", str(status.get("displayClock", "")))
    if m:
        minute = int(m.group(1))
    elif status.get("clock"):
        minute = int(float(status["clock"]) // 60)
    scores = {c.get("homeAway"): c.get("score") for c in comp.get("competitors", [])}
    return {"state": state, "minute": minute, "stage": stype.get("description") or name,
            "home_score": scores.get("home"), "away_score": scores.get("away")}


def lookup(slug, home, away, kickoff, cache):
    """-> dict (see parse_event) or None. `cache` is a dict shared within one tick."""
    for day in (kickoff.date(), kickoff.date() - timedelta(days=1)):
        key = (slug, day)
        if key not in cache:
            cache[key] = fetch_scoreboard(slug, day)
        ev = find_event(cache[key], home, away, kickoff)
        if ev:
            return parse_event(ev)
    return None
