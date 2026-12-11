"""Replay a saved match through the heat calculator with the CURRENT settings.

  python -m src.replay data/matches/12345.json
  python -m src.replay examples/demo_match.json --settings settings.json
"""
import argparse

from . import heat
from .common import load_json, load_settings


def main():
    p = argparse.ArgumentParser()
    p.add_argument("match_file")
    p.add_argument("--settings", default=None)
    args = p.parse_args()

    cfg = load_settings(args.settings)
    st = load_json(args.match_file)
    snaps = st["snapshots"]
    print(f"{st['label']}  (league {st.get('league')})\n")
    print(" min  score   heat  /100  trend  state    ")
    prev = 0
    for i in range(1, len(snaps) + 1):
        ev = heat.evaluate(snaps[:i], cfg, st.get("league"))
        s = snaps[i - 1]
        rank = heat.RANK[ev["state"]]
        mark = "  <-- ALERT" if rank > prev and rank > 0 else ""
        prev = rank
        bar = "#" * int(ev["heat"])
        print(f"{ev['minute']:>4}  {s['home']['goals']}-{s['away']['goals']}   {ev['heat']:>5.1f} {ev['score']:>5}  {ev['trend']:>+5.1f}  {ev['state']:<8} {bar}{mark}")


if __name__ == "__main__":
    main()
