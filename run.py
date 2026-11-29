"""Play a league: Claude's club vs Codex's club vs six rule-based clubs.

  python run.py                      new match, 2 seasons, real AI coaches
  python run.py --demo               no AI calls (stand-in rules play both AI seats)
  python run.py --resume runs/x.json continue an interrupted match
"""
import argparse
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bots
import coaches
import training as tr
from engine import CALENDAR, DEFAULT_PLAN, MEET_TURNS, TURNS_PER_SEASON, World
from viewer import write_report

HERE = Path(__file__).parent
AI_CLUBS = {"claude": "Claude's Otters", "codex": "Codex Kingfishers"}


def new_world(seed, seasons):
    clubs = list(AI_CLUBS.items()) + [(k, p["name"]) for k, p in bots.PERSONALITIES.items()]
    return World(seed, seasons, clubs)


def training_snapshot(club, squad, rested):
    """For the report: what each athlete really trained this turn, where it left them, and the library."""
    default, _ = tr.clean_plan(DEFAULT_PLAN, club["library"])
    athletes = []
    for a in squad:
        if a["id"] in rested:
            source, plan = "out", {"week": [[]] * 7, "load": [1, 1, 1, 1]}
        elif a["id"] in club["plans"]:
            source, plan = "coach", club["plans"][a["id"]]
        else:
            source, plan = "default", default
        log = a["load_log"]
        athletes.append({"id": a["id"], "name": a["name"], "gender": a["gender"], "source": source,
                         "week": ["+".join(day) or "rest" for day in plan["week"]], "load": list(plan["load"]),
                         "weekly_trimp": list(log["weekly_trimp"]), "ratio": log["peak_week_vs_prior_3"],
                         "monotony": log["monotony"], "ctl": round(a["ctl"], 1), "atl": round(a["atl"], 1),
                         "tsb": round(a["ctl"] - a["atl"], 1), "fatigue": round(a["fatigue"])})
    library = {name: {**w, "minutes": round(tr.duration(w)), "trimp_men": round(tr.trimp(w, "M")),
                      "trimp_women": round(tr.trimp(w, "W"))} for name, w in club["library"].items()}
    return {"athletes": athletes, "library": library}


def play_turn(world, record, demo, models):
    """Collect every club's decision, apply the turn, and return the log entry."""
    observations = {cid: world.observation(cid) for cid in world.clubs}
    decisions = {cid: bots.decide(observations[cid], cid) for cid in bots.PERSONALITIES}
    errors = {}
    if demo:
        for cid in AI_CLUBS:
            decisions[cid] = bots.decide(observations[cid], "balanced")
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {cid: pool.submit(coaches.ai_decide, cid, observations[cid],
                                     record["notebooks"][cid], models[cid]) for cid in AI_CLUBS}
        for cid, job in jobs.items():
            decision, error = job.result()
            decisions[cid] = decision or {}
            if error:
                errors[cid] = error
            else:
                note = decision.get("notebook")
                if isinstance(note, str):
                    record["notebooks"][cid] = note[:coaches.NOTEBOOK_LIMIT]
    entry = {"season": world.season, "turn": world.turn,
             "decisions": {cid: decisions[cid] for cid in AI_CLUBS}, "errors": errors}
    # Taken before the step: a season end swaps retirees out, and injury status decides who trains.
    squads = {cid: list(world.clubs[cid]["athletes"]) for cid in AI_CLUBS}
    rested = {a["id"] for squad in squads.values() for a in squad if a["injured"]}
    world.step(decisions)
    entry["news"] = {cid: list(world.clubs[cid]["news"]) for cid in AI_CLUBS}
    entry["training"] = {cid: training_snapshot(world.clubs[cid], squads[cid], rested) for cid in AI_CLUBS}
    return entry


def replay(record):
    """Rebuild the world from the logged AI decisions. Bots are deterministic, so no AI calls needed."""
    world = new_world(record["seed"], record["seasons"])
    for entry in record["log"]:
        decisions = {cid: bots.decide(world.observation(cid), cid) for cid in bots.PERSONALITIES}
        decisions.update(entry["decisions"])
        world.step(decisions)
    return world


def save(path, record):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seasons", type=int, default=2)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--demo", action="store_true", help="no AI calls")
    ap.add_argument("--resume", type=Path)
    ap.add_argument("--turns", type=int, help="stop after this many turns (resume later)")
    ap.add_argument("--claude-model")
    ap.add_argument("--codex-model")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.resume:
        path = args.resume
        record = json.loads(path.read_text(encoding="utf-8"))
        world = replay(record)
    else:
        seed = args.seed if args.seed is not None else random.randrange(1, 10**6)
        record = {"seed": seed, "seasons": max(1, args.seasons), "demo": args.demo,
                  "models": {"claude": args.claude_model, "codex": args.codex_model},
                  "notebooks": {cid: "" for cid in AI_CLUBS}, "log": []}
        runs = HERE / "runs"
        runs.mkdir(exist_ok=True)
        stem, n = f"{'demo' if args.demo else 'match'}-{seed}", 1
        path = runs / f"{stem}.json"
        while path.exists():
            n += 1
            path = runs / f"{stem}-{n}.json"
        world = new_world(seed, record["seasons"])

    report = path.with_suffix(".html")
    total = record["seasons"] * TURNS_PER_SEASON
    print(f"Seed {record['seed']} | {record['seasons']} season(s) | save: {path.name}")
    played = 0
    failures = {cid: 0 for cid in AI_CLUBS}
    while not world.finished and (args.turns is None or played < args.turns):
        season, turn = world.season, world.turn
        month, _, meet, _ = CALENDAR[turn]
        print(f"\n--- Season {season}, {month} ({len(record['log']) + 1}/{total})"
              f"{' : ' + meet if meet else ''}", flush=True)
        entry = play_turn(world, record, record["demo"], record["models"])
        for cid, name in AI_CLUBS.items():
            if cid in entry["errors"]:
                failures[cid] += 1
                print(f"  !! {name} FAILED to answer: {entry['errors'][cid]}")
            elif not record["demo"]:
                print(f"  {name}: {str(entry['decisions'][cid].get('reasoning', ''))[:300]}")
        # Do not save a turn where a coach could not answer at all: stop so it can be retried fairly.
        if entry["errors"]:
            print(f"\nStopped so neither coach loses a turn to a technical fault. Resume with:\n"
                  f"  python run.py --resume runs/{path.name}")
            world = replay(record)
            write_report(world, record, AI_CLUBS, report)
            sys.exit(1)
        record["log"].append(entry)
        save(path, record)
        write_report(world, record, AI_CLUBS, report)
        played += 1
        if turn in MEET_TURNS:
            for cid, name in AI_CLUBS.items():
                print(f"  {name}: {world.clubs[cid]['points']} points total")

    print("\nFINAL STANDINGS" if world.finished else "\nSTANDINGS SO FAR")
    for i, c in enumerate(world.standings(), 1):
        print(f"  {i}. {c['name']:<28} {c['points']:>4} pts  {c['titles']} title(s)")
    print(f"\nReport: {report}")


if __name__ == "__main__":
    main()
