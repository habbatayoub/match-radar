"""Exit code 0 = there is still a picked match to watch, 1 = nothing left (the monitor can stop)."""
from datetime import timedelta

from .common import MATCHES, PICKS, load_json, load_settings, parse_dt, utcnow


def main():
    cfg = load_settings()
    picks = (load_json(PICKS, {"matches": []}) or {"matches": []})["matches"]
    now = utcnow()
    for m in picks:
        st = load_json(MATCHES / f"{m['id']}.json") or {}
        if st.get("done"):
            continue
        if now <= parse_dt(m["kickoff"]) + timedelta(hours=cfg["max_match_hours"]):
            print(f"pending: {m['label']}")
            return 0
    print("nothing pending")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
