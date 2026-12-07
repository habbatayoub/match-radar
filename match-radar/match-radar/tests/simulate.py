"""Builds a fake match (calm start, hot spell 55-75') so you can try the replay offline.

  python tests/simulate.py                 -> writes examples/demo_match.json
  python -m src.replay examples/demo_match.json
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.common import save_json  # noqa: E402

random.seed(3)


def poisson(lam):
    import math
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= random.random()
        if p <= L:
            return k
        k += 1


tot = {s: {"goals": 0, "sot": 0, "shots": 0, "corners": 0, "fouls": 0} for s in ("home", "away")}
snaps = []
for minute in range(5, 91, 5):
    hot = 55 < minute <= 75
    for s in ("home", "away"):
        k = 2.8 if hot else 1.0  # intensity multiplier
        shots = poisson(0.7 * k)
        sot = min(shots, poisson(0.35 * k))
        tot[s]["shots"] += shots
        tot[s]["sot"] += sot
        tot[s]["corners"] += poisson(0.28 * k)
        tot[s]["fouls"] += poisson(0.6 / k)
        tot[s]["goals"] += 1 if (sot and random.random() < 0.28) else 0
    snaps.append({"minute": minute, **{s: dict(tot[s]) for s in tot}})

save_json(Path(__file__).resolve().parent.parent / "examples" / "demo_match.json",
          {"label": "Demo FC vs Sample United", "league": 140, "snapshots": snaps})
print("wrote examples/demo_match.json")
