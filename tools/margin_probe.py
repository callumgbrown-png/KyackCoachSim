"""Offline margin probe: demo matches only (no AI calls). Prints how the AI seats' league points
compare with the rival bots, averaged over seeds. Usage: python tools/margin_probe.py [seeds]"""
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import run  # noqa: E402

AI = set(run.AI_CLUBS)
n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
ai_pts, rival_pts, ai_wins, first = [], [], 0, 0
for seed in range(1, n + 1):
    world = run.new_world(seed, 1)
    record = {"seed": seed, "seasons": 1, "demo": True, "models": dict(run.DEFAULT_MODELS),
              "notebooks": {cid: "" for cid in run.AI_CLUBS}, "log": []}
    while not world.finished:
        entry = run.play_turn(world, record, True, record["models"])
        record["log"].append(entry)
    table = world.standings()
    ai_rows = [c for c in table if c["id"] in AI]
    rv = [c for c in table if c["id"] not in AI]
    ai_pts += [c["points"] for c in ai_rows]
    rival_pts += [c["points"] for c in rv]
    if table[0]["id"] in AI:
        first += 1
    ai_wins += sum(c["titles"] for c in ai_rows)
print(f"seeds={n}")
print(f"AI seats mean points  {st.fmean(ai_pts):.1f}  (per club, n={len(ai_pts)})")
print(f"rival bots mean points {st.fmean(rival_pts):.1f}  (n={len(rival_pts)})")
print(f"league leader is an AI seat: {first}/{n}")
print(f"AI titles total: {ai_wins}")
