"""Run the league 24/7 for a live stream.

  python live.py                          new long match (99 seasons), real AI coaches
  python live.py --resume runs/x.json     carry on an existing match, then keep going
  python live.py --demo --week-seconds 5  no AI calls, fast (for testing the stream page)

Unlike run.py it never stops on a coach failure: a week a coach could not answer (usage limit,
time-out, bad reply) is retried later, so neither coach loses a week. When a reply says "try again at
1:30 PM" it waits until then; otherwise it backs off (5, 10, 20 ... up to 60 minutes). When a match
ends it starts a new one. Everything the stream page shows is written to runs/live/state.json
after each week (see dashboard.py). The page is for viewers, never for the coaches.
"""
import argparse
import json
import random
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import commentary
import drama
import narrator
import run
from engine import MEETS, TURNS_PER_SEASON, week_info
from reports import console_lines, decision_choice, place_text, week_report
from viewer import write_report

HERE = Path(__file__).parent
LIVE = HERE / "runs" / "live"
BACKOFF = [300, 600, 1200, 2400, 3600]     # seconds to wait after repeated failures
LIMIT_MARGIN = 120                         # wait this long past a "try again at" time
HISTORY_WEEKS = 104                        # points history shown on the chart
SEASON_BREAK = 600                         # seconds the final table stays up between matches


def retry_at(error, now=None):
    """The time a usage-limit message asks us to try again ("try again at 1:30 PM"), or None."""
    now = now or datetime.now()
    m = re.search(r"try again at (\d{1,2}):(\d{2})\s*([AP]M)?", error or "", re.I)
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2))
    if m.group(3):
        hour = hour % 12 + (12 if m.group(3).upper() == "PM" else 0)
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if at <= now:
        at += timedelta(days=1)
    return at


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def status(state, message, until=None):
    write_json(LIVE / "status.json", {"state": state, "message": message, "time": datetime.now().isoformat(),
                                      "until": until.isoformat() if until else None})


def replay_rows(event, lanes):
    """The finals rows the replay draws: nine at most, plus one wild water swimmer if the top nine has none."""
    final = [x for x in lanes if x["reached"] == "final"]
    top = final[:9]
    if "_WW" in event and not any(x["status"] == "swam" for x in top):
        top += [x for x in final[9:] if x["status"] == "swam"][:1]
    return top


def stream_state(world, record, path):
    """Everything the stream page shows, as plain data."""
    ai = run.AI_CLUBS
    turn = min(world.turn, TURNS_PER_SEASON)
    monday, race_day, phase = week_info(world.season, turn)
    names = {cid: c["name"] for cid, c in world.clubs.items()}
    standings = [{"club": c["name"], "id": c["id"], "coach": commentary.COACH.get(c["id"]),
                  "points": c["points"], "season_points": c["season_points"], "titles": c["titles"],
                  "medals": c["medals"], "money": c["money"], "reputation": round(c["reputation"]),
                  "national_places": c["national_places"]} for c in world.standings()]
    history = world.history[-HISTORY_WEEKS:]
    chart = {"weeks": [f"S{h['season']} W{h['turn']}" for h in history],
             "clubs": {names[cid]: [h["clubs"][cid]["points"] for h in history] for cid in world.clubs}}
    last = record["log"][-1] if record["log"] else None
    coaches = {}
    for cid, name in ai.items():
        c = {"club": name, "model": (record.get("models") or {}).get(cid) or ("stand-in rules" if record["demo"] else "")}
        if last:
            d = (last.get("decisions") or {}).get(cid) or {}
            c["reasoning"] = str(d.get("reasoning") or "")[:600]
            c["press"] = str(d.get("press") or "")[:160]
            card = (last.get("dilemmas") or {}).get(cid)
            if card:
                choice = decision_choice(last, cid, card)
                c["dilemma"] = {"text": card["text"], "choice": choice, "effect": card["options"][choice]}
            c["place"] = place_text(world, cid) if world.history else ""
            snap = (last.get("training") or {}).get(cid, {"athletes": []})["athletes"]
            c["hours"] = round(sum(a["minutes"] for a in snap if a["source"] != "out") / 60, 1)
            c["out"] = sum(1 for a in world.clubs[cid]["athletes"] if a["injured"])
            c["news"] = list((last.get("news") or {}).get(cid, []))[:8]
        coaches[cid] = c
    meet = None
    if world.results:
        r = world.results[-1]
        meet = {"name": r["name"], "season": r["season"], "week": r["turn"], "conditions": r["conditions"],
                "finals": {e: [{"place": x["place"], "club": x["club"], "crew": x["crew"], "time": x["time"],
                                "status": x["status"], "tactic": x.get("tactic", "steady")}
                               for x in replay_rows(e, lanes)]
                           for e, lanes in r["events"].items() if lanes}}
    rivals = [{"club": world.clubs[cid]["name"], "text": text}
              for cid, mem in sorted(world.bot_memory.items()) for s, w, text in mem.get("story", [])
              if (s, w) == ((last or {}).get("season"), (last or {}).get("turn"))]
    upcoming = [t for t in sorted(MEETS) if t >= turn][:1]
    return {"match": path.stem, "season": world.season, "of_seasons": world.seasons, "week": turn,
            "date": monday.isoformat(), "phase": phase, "finished": world.finished,
            "meet_this_week": MEETS[turn][0] if turn in MEETS and not world.finished else None,
            "next_meet": {"name": MEETS[upcoming[0]][0], "weeks_away": upcoming[0] - turn} if upcoming else None,
            "standings": standings, "chart": chart, "coaches": coaches, "last_meet": meet, "rivals": rivals,
            "champions": world.champions[-5:], "demo": record["demo"],
            "headlines": list(world.headlines), "cup": drama.cup_view(world), "playoffs": drama.playoff_view(world), "exchanges": world.exchanges[-6:], "duels": drama.duel_view(world),
            "updated": datetime.now().isoformat(timespec="seconds")}


def make_voice(world, entry, voice, previous):
    """Commentary for the week just played, spoken to clips in runs/live/audio (narrator.py: natural
    Edge neural voice, else a Windows voice, else captions only) and listed in runs/live/voice.json
    for the page. Race clips stay until the next meet; week clips older than the last 3 weeks are
    deleted."""
    audio = LIVE / "audio"
    audio.mkdir(parents=True, exist_ok=True)
    key = f"{entry['season']}-{entry['turn']}"
    week = [{"text": t, "stem": f"w{entry['season']}_{entry['turn']}_{i}"}
            for i, t in enumerate(commentary.week_lines(world, entry, run.AI_CLUBS))]
    items = list(week)
    race = previous.get("race") or {"key": None, "events": {}}
    result = world.results[-1] if world.results else None
    if result and (result["season"], result["turn"]) == (entry["season"], entry["turn"]):
        names = {run.AI_CLUBS[cid]: commentary.COACH[cid] for cid in run.AI_CLUBS}
        race = {"key": key, "events": {}}
        # league places before this meet, so the commentary can call an upset
        before = world.history[-2]["clubs"] if len(world.history) > 1 else None
        places = ({cid: 1 + sum(1 for o in before.values() if o["points"] > c["points"])
                   for cid, c in before.items()} if before else None)
        for event, parts in commentary.race_lines(result, names, seed=world.seed, places=places).items():
            race["events"][event] = {p: {"text": t, "stem": f"r{entry['season']}_{entry['turn']}_{event}_{p}"}
                                     for p, t in parts.items()}
            items += list(race["events"][event].values())
    files = narrator.synthesize([{"text": i["text"], "stem": str(audio / i["stem"])} for i in items], voice) \
        if voice and voice != "off" else None
    for item, f in zip(items, files or []):
        item["file"] = Path(f).name
    weeks = ((previous.get("recent_weeks") or []) + [key])[-3:]
    keep = {i.get("file") for i in items} | {p.get("file") for e in race["events"].values() for p in e.values()}
    keep |= {f.name for f in audio.iterdir() if any(f.name.startswith(f"w{k.replace('-', '_')}_") for k in weeks)}
    for f in audio.iterdir():
        if f.suffix in (".wav", ".mp3") and f.name not in keep and not f.name.startswith("test"):
            try:
                f.unlink()
            except OSError:
                pass
    state = {"week": {"key": key, "clips": week}, "race": race, "audio": bool(files), "recent_weeks": weeks}
    write_json(LIVE / "voice.json", state)
    return state


def new_match(args):
    seed = args.seed if args.seed is not None else random.randrange(1, 10**6)
    record = {"seed": seed, "seasons": args.seasons, "demo": args.demo, "live": True,
              "models": {cid: getattr(args, cid + "_model") or run.DEFAULT_MODELS[cid] for cid in run.AI_CLUBS},
              "notebooks": {cid: "" for cid in run.AI_CLUBS}, "log": []}
    runs = HERE / "runs"
    runs.mkdir(exist_ok=True)
    stem, n = f"{'demo' if args.demo else 'live'}-{seed}", 1
    path = runs / f"{stem}.json"
    while path.exists():
        n += 1
        path = runs / f"{stem}-{n}.json"
    return record, run.new_world(seed, record["seasons"]), path


def play_match(record, world, path, args):
    report = path.with_suffix(".html")
    weekly = path.with_name(path.stem + "-weekly.md")
    if not weekly.exists():
        weekly.write_text(f"# Weekly reports, {path.stem}\n\n", encoding="utf-8")
    failures = 0
    write_json(LIVE / "state.json", stream_state(world, record, path))
    while not world.finished:
        started = time.monotonic()
        meet = MEETS.get(world.turn)
        status("thinking", f"Season {world.season}, week {world.turn}: the coaches are planning"
               + (f" for the {meet[0]}" if meet else ""))
        print(f"\n--- Season {world.season}, week {world.turn}" + (f" : {meet[0]}" if meet else ""), flush=True)
        entry = run.play_turn(world, record, record["demo"], record["models"])
        if entry["errors"]:
            run.save(path, record)                    # keeps the answer of the coach that did reply
            failures += 1
            errors = " | ".join(f"{run.AI_CLUBS[c]}: {e}" for c, e in entry["errors"].items())
            print("  !! " + errors[:600], flush=True)
            at = max(filter(None, (retry_at(e) for e in entry["errors"].values())), default=None)
            if at:
                at += timedelta(seconds=LIMIT_MARGIN)
                status("waiting", "A coach hit its usage limit. The league resumes at " + at.strftime("%H:%M") + ".", at)
                time.sleep(max(60.0, (at - datetime.now()).total_seconds()))
            else:
                wait = BACKOFF[min(failures, len(BACKOFF)) - 1]
                until = datetime.now() + timedelta(seconds=wait)
                status("waiting", "A coach could not answer. Trying again at " + until.strftime("%H:%M") + ".", until)
                time.sleep(wait)
            continue
        failures = 0
        record["log"].append(entry)
        run.save(path, record)
        write_report(world, record, run.AI_CLUBS, report)
        with weekly.open("a", encoding="utf-8") as f:
            f.write(week_report(world, entry, run.AI_CLUBS) + "\n")
        for line in console_lines(world, entry, run.AI_CLUBS):
            print(line, flush=True)
        if args.voice != "off":
            args.voice_state = make_voice(world, entry, args.voice, getattr(args, "voice_state", {}))
        write_json(LIVE / "state.json", stream_state(world, record, path))
        status("playing", f"Season {world.season}, week {min(world.turn, TURNS_PER_SEASON)} is next.")
        rest = args.week_seconds - (time.monotonic() - started)
        if rest > 0:
            time.sleep(rest)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--resume", type=Path, help="carry on this match first")
    ap.add_argument("--seed", type=int, help="seed for the first new match")
    ap.add_argument("--seasons", type=int, default=99, help="seasons per new match (default 99)")
    ap.add_argument("--demo", action="store_true", help="no AI calls")
    ap.add_argument("--week-seconds", type=float, default=180, help="minimum seconds per week (default 180)")
    ap.add_argument("--matches", type=int, help="stop after this many matches (default: never)")
    ap.add_argument("--voice", default=narrator.DEFAULT_VOICE,
                    help=f"commentary voice (default {narrator.DEFAULT_VOICE!r}, a natural neural voice; "
                         "'python narrator.py --list' shows them; a Windows voice name works offline; 'off' for none)")
    ap.add_argument("--claude-model")
    ap.add_argument("--codex-model")
    ap.add_argument("--gemini-model")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    played = 0
    if args.resume:
        record = json.loads(args.resume.read_text(encoding="utf-8"))
        world = run.replay(record)
        run.set_models(record, {cid: getattr(args, cid + "_model") for cid in run.AI_CLUBS}, world.season, world.turn)
        path = args.resume
    else:
        record, world, path = new_match(args)
    while True:
        print(f"Match {path.name}: seed {record['seed']}, {record['seasons']} season(s)", flush=True)
        play_match(record, world, path, args)
        played += 1
        write_json(LIVE / "state.json", stream_state(world, record, path))
        if args.matches and played >= args.matches:
            status("finished", "The match is over.")
            return
        until = datetime.now() + timedelta(seconds=SEASON_BREAK if not args.demo else 5)
        status("break", "Final standings. A new league starts at " + until.strftime("%H:%M") + ".", until)
        time.sleep(max(0.0, (until - datetime.now()).total_seconds()))
        args.seed = None
        record, world, path = new_match(args)


if __name__ == "__main__":
    main()
