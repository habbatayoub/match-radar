"""Builds a fake match (calm start, hot spell 55-75') so you can try the replay offline.

  python tests/simulate.py [seed]          -> writes examples/demo_match.json
  python -m src.replay examples/demo_match.json
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.common import save_json  # noqa: E402

random.seed(int(sys.argv[1]) if len(sys.argv) > 1 else 3)


def poisson(lam):
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= random.random()
        if p <= L:
            return k
        k += 1


tot = {s: {"goals": 0, "xg": 0.0, "sot": 0, "shots": 0, "corners": 0, "fouls": 0, "big": 0, "box": 0}
       for s in ("home", "away")}
snaps = []
for minute in range(10, 91, 5):
    hot = 55 < minute <= 75
    k = 2.8 if hot else 1.0
    for s in ("home", "away"):
        t = tot[s]
        shots = poisson(0.7 * k)
        sot = min(shots, poisson(0.3 * k))
        t["shots"] += shots
        t["sot"] += sot
        t["corners"] += poisson(0.28 * k)
        t["fouls"] += poisson(0.6 / k)
        t["big"] += poisson(0.08 * k)
        t["box"] += poisson(0.7 * k)
        t["xg"] = round(t["xg"] + shots * 0.1 + 0.0, 2)
        t["goals"] += 1 if (sot and random.random() < 0.28) else 0
    snaps.append({"minute": minute, **{s: dict(tot[s]) for s in tot}})

save_json(Path(__file__).resolve().parent.parent / "examples" / "demo_match.json",
          {"label": "Demo FC vs Sample United", "league": "La Liga", "snapshots": snaps})
print("wrote examples/demo_match.json")
