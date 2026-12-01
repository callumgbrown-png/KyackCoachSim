"""Play a league: two AI-coached clubs (Claude and Codex) vs six rule-based clubs. One turn is one week.

  python run.py                      new match, 1 season (52 weeks), real AI coaches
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
from engine import DEFAULT_PLAN, MEETS, TURNS_PER_SEASON, World, week_info
from reports import console_lines, week_report
from viewer import write_report

HERE = Path(__file__).parent
# Neutral names, so neither coach can tell which rival club the other AI runs.
AI_CLUBS = {"claude": "Otterburn Kayak Club", "codex": "Kingfisher Paddlers", "gemini": "Carbon Blade KC"}
# Gemini took over the "engineer" rival's club; the other learning bots still play.
RIVALS = {k: p for k, p in bots.PERSONALITIES.items() if k != "engineer"}


# Each match records the exact model for each AI, so a tool's default changing mid-season cannot
# silently swap the model. Change these to change the models used for new matches.
# Small, cheap, fast models: cheap enough for 24/7 play; change with --claude-model/--codex-model.
DEFAULT_MODELS = {"claude": "claude-haiku-5-5", "codex": "gpt-6-luna", "gemini": "gemini-3.5-flash-lite"}


def set_models(record, requested, season, turn):
    """Pin the models for a match. On resume, a requested change is applied from this week on and
    logged in record["model_changes"]; matches saved before models were pinned keep "tool default"
    until a model is given. Returns lines to print."""
    record.setdefault("models", {})
    record.setdefault("model_changes", [])
    lines = []
    for cid in AI_CLUBS:
        old, new = record["models"].get(cid), requested.get(cid)
        if new and new != old:
            record["models"][cid] = new
            record["model_changes"].append({"season": season, "week": turn, "club": cid, "from": old, "to": new})
            lines.append(f"{AI_CLUBS[cid]} ({cid}) now uses {new} (was {old or 'the tool default'}) "
                         f"from season {season}, week {turn}.")
    return lines


def new_world(seed, seasons):
    clubs = list(AI_CLUBS.items()) + [(k, p["name"]) for k, p in RIVALS.items()]
    return World(seed, seasons, clubs)


def training_snapshot(club, squad, rested):
    """For the report: what each athlete really trained this week, where it left them, and the library."""
    default, _ = tr.clean_plan(DEFAULT_PLAN, club["library"])
    athletes = []
    for a in squad:
        if a["id"] in rested:
            source, plan = "out", {"week": [[]] * 7, "load": 1.0}
        elif a["id"] in club["plans"]:
            source, plan = "coach", club["plans"][a["id"]]
        else:
            source, plan = "default", default
        log = a["load_log"]
        athletes.append({"id": a["id"], "name": a["name"], "gender": a["gender"], "source": source,
                         "week": ["+".join(day) or "rest" for day in plan["week"]], "load": plan["load"],
                         "trimp_by_day": list(log["trimp_by_day"]), "weekly_trimp": log["weekly_trimp"],
                         "minutes": log["minutes"], "missed": log["sessions_missed"],
                         "ratio": log["load_vs_prior_3_weeks"], "monotony": log["monotony"],
                         "ctl": round(a["ctl"], 1), "atl": round(a["atl"], 1),
                         "tsb": round(a["ctl"] - a["atl"], 1), "fatigue": round(a["fatigue"])})
    library = {name: {**w, "minutes": round(tr.duration(w)), "trimp_men": round(tr.trimp(w, "M")),
                      "trimp_women": round(tr.trimp(w, "W"))} for name, w in club["library"].items()}
    return {"athletes": athletes, "library": library}


def bot_decide(world, obs, cid):
    """A rule-based club's decision with its learning memory (kept in the world, never shown to
    anyone) and its own seeded random stream, so replays are exact."""
    return bots.decide(obs, cid, world.bot_memory.setdefault(cid, {}), world.rng("bot", cid, world.season, world.turn))


def play_turn(world, record, demo, models):
    """Collect every club's decision, apply the turn, and return the log entry.

    If an AI seat fails, the other seat's answer is kept in record["pending"], so on resume only the
    failed seat is asked again (no free second try for the seat that answered)."""
    observations = {cid: world.observation(cid) for cid in world.clubs}
    decisions = {cid: bot_decide(world, observations[cid], cid) for cid in RIVALS}
    errors = {}
    pending = record.setdefault("pending", {})
    if pending and (pending.get("season"), pending.get("turn")) != (world.season, world.turn):
        pending.clear()
    if demo:
        for cid in AI_CLUBS:
            decisions[cid] = bots.decide(observations[cid], "balanced")
    else:
        answered = dict(pending.get("decisions", {}))
        ask = [cid for cid in AI_CLUBS if cid not in answered]
        with ThreadPoolExecutor(max_workers=len(AI_CLUBS)) as pool:
            jobs = {cid: pool.submit(coaches.ai_decide, cid, observations[cid],
                                     record["notebooks"].get(cid, ""), models.get(cid)) for cid in ask}
        for cid, job in jobs.items():
            decision, error = job.result()
            if error:
                errors[cid] = error
            else:
                answered[cid] = decision
        if errors:
            record["pending"] = {"season": world.season, "turn": world.turn, "decisions": answered}
            return {"season": world.season, "turn": world.turn, "errors": errors}
        pending.clear()
        for cid in AI_CLUBS:
            decisions[cid] = answered[cid]
            note = decisions[cid].get("notebook")
            if isinstance(note, str):
                record["notebooks"][cid] = note[:coaches.NOTEBOOK_LIMIT]
    entry = {"season": world.season, "turn": world.turn,
             "decisions": {cid: decisions[cid] for cid in AI_CLUBS}, "errors": errors,
             "dilemmas": {cid: observations[cid]["dilemma"] for cid in AI_CLUBS if observations[cid]["dilemma"]}}
    if not demo:
        entry["models"] = {cid: models.get(cid) for cid in AI_CLUBS}
    # Taken before the step: a season end swaps retirees out, and injury status decides who trains.
    squads = {cid: list(world.clubs[cid]["athletes"]) for cid in AI_CLUBS}
    rested = {a["id"] for squad in squads.values() for a in squad if a["injured"]}
    world.step(decisions)
    entry["headlines"] = list(world.headlines)
    entry["news"] = {cid: list(world.clubs[cid]["news"]) for cid in AI_CLUBS}
    entry["training"] = {cid: training_snapshot(world.clubs[cid], squads[cid], rested) for cid in AI_CLUBS}
    return entry


def replay(record):
    """Rebuild the world from the logged AI decisions. Bots are deterministic, so no AI calls needed.
    Exact only with the same code version that recorded the match."""
    world = new_world(record["seed"], record["seasons"])
    for entry in record["log"]:
        decisions = {cid: bot_decide(world, world.observation(cid), cid) for cid in RIVALS}
        decisions.update(entry["decisions"])
        world.step(decisions)
    return world


def save(path, record):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seasons", type=int, default=1)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--demo", action="store_true", help="no AI calls")
    ap.add_argument("--resume", type=Path)
    ap.add_argument("--turns", type=int, help="stop after this many weeks (resume later)")
    ap.add_argument("--claude-model", help=f"default for a new match: {DEFAULT_MODELS['claude']}")
    ap.add_argument("--codex-model", help=f"default for a new match: {DEFAULT_MODELS['codex']}")
    ap.add_argument("--gemini-model", help=f"default for a new match: {DEFAULT_MODELS['gemini']}")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.resume:
        path = args.resume
        record = json.loads(path.read_text(encoding="utf-8"))
        world = replay(record)
        for line in set_models(record, {cid: getattr(args, cid + "_model") for cid in AI_CLUBS},
                               world.season, world.turn):
            print(line)
    else:
        seed = args.seed if args.seed is not None else random.randrange(1, 10**6)
        record = {"seed": seed, "seasons": max(1, args.seasons), "demo": args.demo,
                  "models": {cid: getattr(args, cid + "_model") or DEFAULT_MODELS[cid] for cid in AI_CLUBS},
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
    weekly = path.with_name(path.stem + "-weekly.md")
    if not weekly.exists():
        demo_note = " (demo: stand-in rules in both AI seats)" if record["demo"] else ""
        models = "" if record["demo"] else "Models: " + ", ".join(
            f"{AI_CLUBS[c]} = {record['models'].get(c) or 'tool default'}" for c in AI_CLUBS) + "\n\n"
        weekly.write_text(f"# Weekly reports, seed {record['seed']}{demo_note}\n\n{models}", encoding="utf-8")
    total = record["seasons"] * TURNS_PER_SEASON
    print(f"Seed {record['seed']} | {record['seasons']} season(s) | save: {path.name}")
    if not record["demo"]:
        print("Models: " + ", ".join(f"{AI_CLUBS[c]} = {record['models'].get(c) or 'tool default'}" for c in AI_CLUBS))
    played = 0
    while not world.finished and (args.turns is None or played < args.turns):
        season, turn = world.season, world.turn
        monday = week_info(season, turn)[0]
        meet = MEETS.get(turn)
        print(f"\n--- Season {season}, week {turn}, {monday:%d %b} ({len(record['log']) + 1}/{total})"
              f"{' : ' + meet[0] if meet else ''}", flush=True)
        entry = play_turn(world, record, record["demo"], record["models"])
        for cid, name in AI_CLUBS.items():
            if cid in entry["errors"]:
                print(f"  !! {name} FAILED to answer: {entry['errors'][cid]}")
            elif not record["demo"] and "decisions" in entry:
                print(f"  {name}: {str(entry['decisions'][cid].get('reasoning', ''))[:300]}")
        # A week where a coach could not answer is not played: stop so it can be retried fairly.
        if entry["errors"]:
            save(path, record)
            print(f"\nStopped so neither coach loses a week to a technical fault. Resume with:\n"
                  f"  python run.py --resume runs/{path.name}")
            write_report(world, record, AI_CLUBS, report)
            sys.exit(1)
        record["log"].append(entry)
        save(path, record)
        write_report(world, record, AI_CLUBS, report)
        with weekly.open("a", encoding="utf-8") as f:
            f.write(week_report(world, entry, AI_CLUBS) + "\n")
        for line in console_lines(world, entry, AI_CLUBS):
            print(line)
        played += 1

    print("\nFINAL STANDINGS" if world.finished else "\nSTANDINGS SO FAR")
    for i, c in enumerate(world.standings(), 1):
        print(f"  {i}. {c['name']:<28} {c['points']:>4} pts  {c['titles']} title(s)")
    print(f"\nReport: {report}\nWeekly reports: {weekly}")


if __name__ == "__main__":
    main()
