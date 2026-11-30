"""The two AI coaches. Both receive the identical prompt; only the command line differs.

Each call is stateless. A coach's only memory is the notebook it writes for itself.
Each runs in an empty folder with tools switched off, a configuration meant to stop it reading the
referee's code (not a proven sandbox).
"""
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import training as tr
from engine import (BOATS, BOATS_PER_CLUB, CONDITIONS, ENTRY_FEE, FACILITIES, FORECAST_ACCURACY,
                    JUNIOR_MAX_AGE, LANES, MAX_EVENTS_PER_ATHLETE, MAX_LEVEL, MAX_UPGRADES_PER_TURN, MEETS,
                    NATIONAL_GRANT, NATIONAL_PLACES, NATIONAL_POINTS, PHASE_GAIN, POINTS, PRIZES, STANDARD,
                    TURNS_PER_SEASON, week_info)

TIMEOUT = 600
NOTEBOOK_LIMIT = 1200

MEET_TEXT = "; ".join(
    f"week {w} ({week_info(1, w)[1]:%d %b}): {n}" + (f", selection in {', '.join(sel)}" if sel else "")
    for w, (n, _, sel) in MEETS.items())
BOAT_TEXT = "; ".join(f"{b} ({n}): {'/'.join(str(int(w * 100)) for w in ws)}"
                      for b, (n, ws, _) in BOATS.items())
PHASE_TEXT = "; ".join(f"{ph}: " + ", ".join(f"{k} x{v}" for k, v in g.items()) for ph, g in PHASE_GAIN.items())
ZONE_TEXT = ", ".join(f"Z{z} {tr.ZONE_NAMES[z]} {tr.ZONES[z]:.2f}" for z in tr.ZONES)
REP_TEXT = ", ".join(f"Z{z} {m}" for z, m in tr.MAX_REP_MIN.items())
DOSE_TEXT = ", ".join(f"{k} {v}" for k, v in tr.DOSE.items())

RULES = f"""You are the head coach AND manager of a sprint kayak club in a turn-based league simulation.
GOAL: finish with the most total championship points of any club after the final season
(tie-breaks: season titles, then reputation). One rival club is run by another AI coach;
the rest are run by fixed computer rules. You are not told which.

CALENDAR: one turn is one WEEK; a season is {TURNS_PER_SEASON} weeks from early October. Training phases follow the
months: winter (Oct-Feb), spring (Mar-Apr), summer (May until the last meet), then off-season.
Meets (all on Saturday): {MEET_TEXT}.
All clubs act at the same time. Each week: facility upgrades, 7 days of training, the meet (if any), then money.
SQUADS: 10 men (gender M) and 10 women (gender W). There are NO transfers: you cannot sign or release
anyone. Between seasons everyone ages a year; paddlers aged 32+ may retire and are replaced by a youth academy junior.

EVENTS: each boat class is raced by men (prefix M_) and women (prefix W_), e.g. M_K1_200.
Boat classes (crew size): skill weighting sprint/endurance/technique/strength: {BOAT_TEXT}.
Race order: {", ".join(BOATS)}; paddlers tire through the day.
You may enter up to {BOATS_PER_CLUB} boats per event and at most {MAX_EVENTS_PER_ATHLETE} events per athlete per meet.
Each seat costs an entry fee of {ENTRY_FEE}. With more than {LANES} boats there are two heats: the first 3 of each
heat go to the final, 4th-7th go to a semi-final, and the semi-final fills the remaining final lanes.
Every round adds fatigue and training load. Only boats in the final score points.
Weather ({", ".join(CONDITIONS)}) changes times and which skills matter; the forecast is right about
{int(FORECAST_ACCURACY * 100)}% of the time. Crosswind raises capsize risk for weak technique. 200 m races carry a
small false-start risk. K2 and K4 are faster the more often that exact crew has raced together.
AVAILABILITY: "unavailable_weeks" is how many more weeks an athlete misses, including this one. An athlete who
falls ill or is injured during this week's training also misses this week's meet, and that boat is not raced.

NATIONAL TEAM: selection meets choose it in the listed boat classes. In each of those events, the first
{NATIONAL_PLACES} boats in the final whose time is within {int(STANDARD["senior"] * 100)}% of the elite reference time
take the senior places, and the first {NATIONAL_PLACES} all-junior boats (every paddler aged {JUNIOR_MAX_AGE} or under)
within {int(STANDARD["junior"] * 100)}% take the junior places. Both places can be yours. A senior place gives your
club {NATIONAL_POINTS["senior"]} points and {NATIONAL_GRANT["senior"]}; a junior place {NATIONAL_POINTS["junior"]} points and
{NATIONAL_GRANT["junior"]}. Selection events give no other points or prizes; the other events at those meets score
normally. Selected paddlers gain morale and train slightly better until next season's first selection meet.
OTHER EVENTS: points for final places 1-{len(POINTS)}: {POINTS}. Prize money: {PRIZES}. The National Championships
pay DOUBLE. The season's top scorer wins a cash and reputation bonus.

TRAINING: you are the coach and must write structured workouts and a weekly plan for EACH athlete.
A workout has a mode ({", ".join(tr.MODES)}), warmup_min (0-40), cooldown_min (0-30) and up to {tr.MAX_SETS} sets.
A set is reps (1-40) x work_min at a zone, with rest_min (0-15) between reps. Zones are %heart-rate-reserve bands,
mid value used: {ZONE_TEXT}. Z6 is sprint work, counted as 0.95 for load. Longest single rep in minutes: {REP_TEXT}.
Gym is limited to Z4 and drills to Z3. A session is at most {tr.MAX_SESSION_MIN} minutes; out-of-range numbers are
clamped and an over-long session is rejected. Your library holds at most {tr.MAX_WORKOUTS} workouts.
A plan is a 7-day week (Mon-Sun; each day a workout name, "rest", or two joined with "+") and ONE load factor
({tr.LOAD_RANGE[0]}-{tr.LOAD_RANGE[1]}) that scales the whole week's volume.
LOAD AND FATIGUE:
TRIMP (Banister) = minutes x HRR x a x e^(b x HRR); men a=0.64 b=1.92, women a=0.86 b=1.67, so the same session
gives women about 14% more TRIMP (their tolerance is scaled to match). Warm-up and cool-down count at Z1, rests
between reps at {tr.REST_HRR:.2f} HRR. Racing adds load too.
Fitness CTL and fatigue ATL are exponential averages of DAILY TRIMP over about {tr.CTL_DAYS} and {tr.ATL_DAYS} days
(better physio shortens the fatigue average). Form TSB = CTL - ATL. The 0-100 fatigue score rises when ATL exceeds
CTL or exceeds the athlete's daily load tolerance (lower for juniors). Race speed improves a little with fitness and
positive form and drops with fatigue, so taper (reduce load for 1-2 weeks) before important meets.
INJURY: the base risk is per training hour (published kayak rates; higher for women). It rises when this week's
TRIMP is above 1.25x (much more above 1.5x) the average of the previous 3 weeks (an average under
{int(tr.BASELINE_FLOOR)} counts as {int(tr.BASELINE_FLOOR)}, so the first full week back after time off reads as a spike),
when mean daily TRIMP exceeds tolerance, and with very high weekly sprint (Z6) or gym minutes. Injuries last
1-8 weeks. ILLNESS is likelier in winter, when fatigued, and when MONOTONY (mean/SD of daily load) was above 2
last week: vary hard and easy days.
SKILL GAINS come from the work itself, with diminishing returns each week, slowed by overload and fatigue, and
faster for young athletes and with better facilities. Weekly minutes for one strong dose: {DOSE_TEXT}.
Water work builds endurance per minute Z1 0.5, Z2 1.0, Z3 1.2, Z4 1.5, Z5 1.6, Z6 0.1; sprint Z4 0.1, Z5 0.5,
Z6 1.6; technique 0.25-0.8 (most at Z1 and Z6); Z6 also strength 0.5. Drills: technique 1.6, endurance 0.3.
Gym builds strength 0.45 (Z1), 0.7 (Z2), 1.0 (Z3), 1.15 (Z4). Warm-up and cool-down on water add a little
endurance and technique. A skill that gets little work fades. Time of year multiplies gains: {PHASE_TEXT}.
Gains slow near an athlete's hidden potential (you only see a scouted range). From age 30 athletes lose some
sprint, strength and endurance each season.
MORALE affects race speed (up to about 7%). It rises with medals and national selection and falls with high
fatigue, monotonous training, being left out of a meet, injury and club debt.
FACILITIES (levels 1-{MAX_LEVEL}, at most {MAX_UPGRADES_PER_TURN} upgrade per week, each level adds 70 a week of upkeep):
{"; ".join(f"{k}: {v}" for k, v in FACILITIES.items())}.
MONEY: weekly sponsor and membership income grows with reputation. You pay running costs, facility upkeep
and entry fees. Debt damages morale and reputation every week.

REPLY with ONE JSON object and nothing else. Every key is optional; send only what changes:
{{"workouts": {{"name": {{"mode": "water", "warmup_min": 15, "cooldown_min": 10,
                        "sets": [{{"reps": 5, "work_min": 4, "rest_min": 2, "zone": 4}}]}}}},
 "plans": {{"<athlete_id>": {{"week": ["name","name+name","rest","name","rest","name","name"], "load": 1.0}}}},
 "entries": {{"M_K1_200": [["id"], ["id"]], "W_K2_500": [["id","id"], ["id","id"]]}},
 "upgrades": ["facility_name"],
 "reasoning": "2-3 sentences explaining this week's strategy",
 "notebook": "private notes to your future self, max {NOTEBOOK_LIMIT} characters"}}
Each event is a list of boats; each boat a list of athlete ids. Entries count only in meet weeks.
Workouts stay in your library. Athletes you leave out of "plans" repeat their last plan INCLUDING its load factor,
so remember to raise the load again after a taper. Tailor plans to each athlete.
Your only memory between weeks is the notebook. Use no tools."""


LAST_MEET_WEEKS = 2     # full results of the last meet are repeated for this many weeks
COHESION_SHOWN = 8      # the most practised current crews


def _table(rows):
    columns = list(rows[0]) if rows else []
    return {"columns": columns, "rows": [[r.get(k) for k in columns] for r in rows]}


def compact(obs):
    """Shrink the observation for the prompt without hiding anything a coach needs:
    clubs get short codes, the squad and league become tables, plans are listed once per distinct plan,
    and the last meet's full results are kept for LAST_MEET_WEEKS weeks after it."""
    obs = json.loads(json.dumps(obs))
    club = obs["your_club"]
    codes = {row["club"]: f"C{i + 1}" for i, row in enumerate(obs["league_table"])}
    obs["club_codes"] = {code: name for name, code in codes.items()}
    for row in obs["league_table"]:
        row["club"] = codes[row["club"]]
    obs["league_table"] = _table(obs["league_table"])
    squad_ids = {a["id"] for a in club["athletes"]}
    crews = sorted(((k, v) for k, v in club["crew_cohesion"].items() if set(k.split("+")) <= squad_ids),
                   key=lambda kv: -kv[1])
    club["crew_cohesion"] = dict(crews[:COHESION_SHOWN])
    rows = []
    for a in club.pop("athletes"):
        last = a.pop("last_week") or {}
        a.update({"week_trimp": last.get("weekly_trimp"), "trimp_by_day": last.get("trimp_by_day"),
                  "week_minutes": last.get("minutes"), "sessions_missed": last.get("sessions_missed"),
                  "load_vs_prior_3_weeks": last.get("load_vs_prior_3_weeks"), "monotony": last.get("monotony")})
        rows.append(a)
    club["athletes"] = _table(rows)
    groups = {}
    for aid, plan in club.pop("current_plans").items():
        groups.setdefault(json.dumps(plan, sort_keys=True), []).append(aid)
    club["current_plans"] = [{"plan": json.loads(k), "athletes": ids} for k, ids in groups.items()]
    last = obs.get("last_meet")
    if last:
        if last["season"] != obs["season"] or obs["week"] - last["week"] > LAST_MEET_WEEKS:
            obs["last_meet"] = {k: last[k] for k in ("name", "season", "week", "conditions")}
            obs["last_meet"]["note"] = "full results were shown in the weeks after the meet"
        else:
            last["finals_top_3"] = {e: [[x[0], codes.get(x[1], x[1]), x[2]] for x in lanes[:3]]
                                    for e, lanes in last.pop("finals").items()}
    for w in club["workout_library"].values():
        w.pop("trimp_men", None)
        w.pop("trimp_women", None)
    team = obs.get("national_team")
    if team:
        for squads in team["events"].values():
            for places in squads.values():
                for p in places:
                    p["club"] = codes.get(p["club"], p["club"])
                    if p["club"] != codes.get(club["name"]):
                        p.pop("crew", None)
    for w in club["workout_library"].values():
        w["sets"] = [[s["reps"], s["work_min"], s["rest_min"], s["zone"]] for s in w["sets"]]
    return obs


FORMAT_NOTE = (
    "HOW THE SITUATION IS WRITTEN: the athlete list and league table are tables (each row holds the values "
    "for the listed columns). current_plans lists each distinct plan with its athletes. Clubs appear as "
    "codes (see club_codes). In workout_library each set is [reps, work_min, rest_min, zone]; write your own "
    f"workouts in the object form shown above. crew_cohesion lists your {COHESION_SHOWN} most practised current "
    "crews. National team crews are shown only for your club. For "
    f"{LAST_MEET_WEEKS} weeks after a meet, last_meet gives each final's top 3 and all of your boats.")


def build_prompt(obs, notebook):
    return (f"{RULES}\n\n{FORMAT_NOTE}\n\n"
            f"YOUR NOTEBOOK FROM EARLIER TURNS:\n{notebook or '(empty)'}\n\n"
            f"CURRENT SITUATION (JSON):\n{json.dumps(compact(obs), separators=(',', ':'))}\n")


DECISION_KEYS = {"workouts", "plans", "entries", "upgrades", "reasoning", "notebook"}
MAX_REPLY = 200_000


def extract_json(text):
    """Return the first JSON object in the reply that has any decision key."""
    text = text[:MAX_REPLY]
    def finite(number):
        value = float(number)
        return value if math.isfinite(value) else None

    decoder = json.JSONDecoder(parse_constant=lambda _: None, parse_float=finite)
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = decoder.raw_decode(text, start)
            if isinstance(obj, dict) and DECISION_KEYS & set(obj):
                return obj
        except json.JSONDecodeError:
            pass
        start = text.find("{", start + 1)
    raise ValueError("no decision JSON in reply: " + text[:300])


def _run(cmd, prompt, cwd):
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd, timeout=TIMEOUT)
    if proc.returncode != 0:
        raise RuntimeError(f"exit {proc.returncode}: {(proc.stderr or proc.stdout)[-800:]}")
    return proc.stdout


def _exe(name):
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"'{name}' command not found on PATH")
    return path


def ask_claude(prompt, model=None):
    with tempfile.TemporaryDirectory() as box:
        cmd = [_exe("claude"), "-p", "--tools", "", "--safe-mode", "--strict-mcp-config",
               "--no-session-persistence", "--output-format", "text"]
        if model:
            cmd += ["--model", model]
        return _run(cmd, prompt, box)


# Everything that could let the Codex coach reach files, the web or the user's connected apps.
CODEX_OFF = ("shell_tool", "unified_exec", "apps", "plugins", "remote_plugin", "multi_agent", "hooks",
             "memories", "goals", "image_generation", "browser_use", "browser_use_external",
             "browser_use_full_cdp_access", "in_app_browser", "computer_use", "view_image", "sleep_tool",
             "tool_suggest", "skill_search", "skill_mcp_dependency_install", "workspace_dependencies")
CODEX_ALLOWED_ITEMS = {"agent_message", "reasoning", "error", "todo_list"}


def audit_codex(events):
    """Reject a reply if the event log shows Codex used any tool."""
    for line in events.splitlines():
        try:
            item = json.loads(line).get("item")
        except (json.JSONDecodeError, AttributeError):
            continue
        if isinstance(item, dict) and item.get("type") not in CODEX_ALLOWED_ITEMS:
            raise RuntimeError(f"Codex used a tool ({item.get('type')}); reply rejected")


def ask_codex(prompt, model=None):
    with tempfile.TemporaryDirectory() as box:
        out = Path(box) / "reply.txt"
        cmd = [_exe("codex"), "exec", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
               "--sandbox", "read-only", "-c", 'web_search="disabled"', "--json",
               "-C", box, "-o", str(out)]
        for feature in CODEX_OFF:
            cmd += ["--disable", feature]
        if model:
            cmd += ["-m", model]
        audit_codex(_run(cmd + ["-"], prompt, box))
        return out.read_text(encoding="utf-8")


AI = {"claude": ask_claude, "codex": ask_codex}


def ai_decide(kind, obs, notebook, model=None):
    """Return (decision, error). One retry; on failure run.py stops the match so the week can be retried."""
    prompt = build_prompt(obs, notebook)
    error = None
    for _ in range(2):
        try:
            return extract_json(AI[kind](prompt, model)), None
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
            error = f"{type(e).__name__}: {e}"[:900]
    return None, error
