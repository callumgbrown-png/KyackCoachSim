"""The two AI coaches. Both receive the identical prompt; only the command line differs.

Each call is stateless. A coach's only memory is the notebook it writes for itself.
Each runs in an empty folder with tools switched off so it cannot read the referee's code.
"""
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import training as tr
from engine import (BOATS, BOATS_PER_CLUB, CALENDAR, CONDITIONS, ENTRY_FEE, FACILITIES, LANES,
                    MAX_EVENTS_PER_ATHLETE, MAX_LEVEL, MAX_UPGRADES_PER_TURN, NATIONAL_GRANT,
                    NATIONAL_PLACES, NATIONAL_POINTS, PHASE_GAIN, POINTS, PRIZES)

TIMEOUT = 600
NOTEBOOK_LIMIT = 1500

CALENDAR_TEXT = "; ".join(f"turn {t} {m} ({ph}){': ' + n if n else ''}" for t, (m, ph, n, _) in CALENDAR.items())
BOAT_TEXT = "; ".join(f"{b}: {n} paddler(s), {'/'.join(str(int(w * 100)) for w in ws)}"
                      for b, (n, ws, _) in BOATS.items())
PHASE_TEXT = "; ".join(f"{ph}: " + ", ".join(f"{k} x{v}" for k, v in g.items()) for ph, g in PHASE_GAIN.items())

RULES = f"""You are the head coach AND manager of a sprint kayak club in a turn-based league simulation.
GOAL: finish with the most total championship points of any club after the final season
(tie-breaks: season titles, then reputation). One rival club is run by another AI coach;
the rest are run by fixed computer rules.

CALENDAR: one turn is one month. {CALENDAR_TEXT}.
All clubs act at the same time. Each turn: facility upgrades, training, the meet (if any), then money.
SQUADS: 10 men (gender M) and 10 women (gender W). There are NO transfers: you cannot sign or release
anyone. Between seasons, older paddlers may retire and are replaced by a youth academy junior.

EVENTS: each boat class is raced by men (prefix M_) and women (prefix W_), e.g. M_K1_200.
Boat classes, with skill weighting sprint/endurance/technique/strength: {BOAT_TEXT}.
A day's races run in this order: {", ".join(BOATS)}, so paddlers tire as the day goes on.
You may enter up to {BOATS_PER_CLUB} boats per event and at most {MAX_EVENTS_PER_ATHLETE} events per athlete per meet.
Each seat costs an entry fee of {ENTRY_FEE}. With more than {LANES} boats there are two heats (top 3 go to the
final), a semi-final (places 4-7 of each heat; top 3 go to the final) and the final. Every round adds fatigue.
Weather ({", ".join(CONDITIONS)}) changes times and which skills matter; you get an imperfect forecast.
Crosswind raises capsize risk for weak technique. 200 m races carry a small false-start risk.
K2 and K4 are faster the more often that exact crew has raced together.

NATIONAL TEAM TRIALS (April): a separate selection meet, enter it like any other. Each event has
{NATIONAL_PLACES} national team places, won by the first {NATIONAL_PLACES} boats in its final (both can be yours).
Each place gives your club {NATIONAL_POINTS} championship points, a {NATIONAL_GRANT} grant and reputation.
Selected paddlers gain morale and train a little better until the next trials. Trials give no other points or prizes.
OTHER MEETS: points for places 1-{len(POINTS)}: {POINTS}. Prize money: {PRIZES}. The August National
Championships pay DOUBLE. The season's top scorer wins a cash and reputation bonus.

TRAINING: you are the coach and must write structured workouts and a weekly plan for EACH athlete.
A workout has a mode ({", ".join(tr.MODES)}), warmup_min, cooldown_min and up to 8 sets. A set is
reps x work_min at a zone, with rest_min between reps. Zones are %heart-rate-reserve bands (mid value used):
{", ".join(f"Z{z} {tr.ZONE_NAMES[z]} {tr.ZONES[z]:.2f}" for z in tr.ZONES)}. Z6 is sprint work (counted as 0.95 HRR).
Longest single rep in minutes by zone: {tr.MAX_REP_MIN}. Gym is limited to Z4, drills to Z3.
A session is at most {tr.MAX_SESSION_MIN} minutes and your library holds at most {tr.MAX_WORKOUTS} workouts.
Each athlete plan is a 7-day week (each day a workout name, "rest", or two joined with "+") and 4 weekly
load factors ({tr.WEEK_FACTOR_RANGE[0]}-{tr.WEEK_FACTOR_RANGE[1]}) that scale that week. One turn = those 4 weeks, and any meet comes after week 4.
LOAD AND FATIGUE:
TRIMP (Banister) per block of work = minutes x HRR x a x e^(b x HRR); men a=0.64 b=1.92, women a=0.86 b=1.67.
Warm-up and cool-down count at Z1, rests between reps at {tr.REST_HRR:.2f} HRR. Racing adds TRIMP too.
Fitness CTL and fatigue ATL are exponential averages of DAILY TRIMP over about {tr.CTL_DAYS} and {tr.ATL_DAYS} days.
Form TSB = CTL - ATL. The 0-100 fatigue score rises when ATL exceeds CTL or exceeds the athlete's daily load
tolerance (given per athlete; lower for juniors). Race speed improves with fitness and positive form and drops
with fatigue, so taper (reduce load in the last 1-2 weeks) before important meets without detraining too long.
INJURY risk rises when a week is more than 1.25x (much more above 1.5x) the average of the 3 weeks before it,
when mean daily TRIMP exceeds tolerance, and with very high gym or sprint minutes (which TRIMP understates).
MONOTONY (mean/SD of daily load in a week) above 2 raises illness risk: vary hard and easy days.
SKILL GAINS come from the work itself, with diminishing returns each month, and slowed by overload and fatigue:
easy to threshold water work builds endurance; Z5-Z6 builds sprint; drills build technique; gym builds strength.
A skill that gets very little work fades. Rough monthly work minutes for one strong dose: {tr.DOSE}
(zones and modes are weighted, e.g. a Z6 minute counts 1.6 toward sprint, a drills minute 1.6 toward technique).
How well each skill responds by time of year: {PHASE_TEXT}.
Winter brings some illness. Young athletes improve fastest. Gains slow near an athlete's hidden potential
(you only see a scouted range). From age 30 athletes decline each season.
FACILITIES (levels 1-{MAX_LEVEL}, at most {MAX_UPGRADES_PER_TURN} upgrades per turn, higher levels cost upkeep):
{"; ".join(f"{k}: {v}" for k, v in FACILITIES.items())}.
MONEY: monthly sponsor and membership income grows with reputation. You pay running costs, facility
upkeep and entry fees. Debt damages morale and reputation.

REPLY with ONE JSON object and nothing else:
{{"workouts": {{"name": {{"mode": "water", "warmup_min": 15, "cooldown_min": 10,
                        "sets": [{{"reps": 5, "work_min": 4, "rest_min": 2, "zone": 4}}]}}}},
 "plans": {{"<athlete_id>": {{"week": ["name","name+name","rest","name","rest","name","name"],
                            "load": [1.0, 1.1, 1.2, 0.7]}}}},
 "entries": {{"M_K1_200": [["id"], ["id"]], "W_K2_500": [["id","id"], ["id","id"]]}},
 "upgrades": ["facility_name"],
 "reasoning": "2-3 sentences explaining this turn's strategy",
 "notebook": "private notes to your future self, max {NOTEBOOK_LIMIT} characters"}}
Each event holds a list of boats and each boat is a list of athlete ids. Entries only count on meet turns.
Workouts stay in your library, so only send new or changed ones. Athletes you leave out of "plans" repeat their
last plan INCLUDING its load factors, so remember to change plans after a taper. Tailor plans to each athlete.
You have no memory between turns except the notebook. Use no tools; decide from the information given."""


def build_prompt(obs, notebook):
    return (f"{RULES}\n\nYOUR NOTEBOOK FROM EARLIER TURNS:\n{notebook or '(empty)'}\n\n"
            f"CURRENT SITUATION (JSON):\n{json.dumps(obs, separators=(',', ':'))}\n")


def extract_json(text):
    """Return the first JSON object in the reply that looks like a decision."""
    def finite(number):
        value = float(number)
        return value if math.isfinite(value) else None

    decoder = json.JSONDecoder(parse_constant=lambda _: None, parse_float=finite)
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = decoder.raw_decode(text, start)
            if isinstance(obj, dict) and ("plans" in obj or "workouts" in obj):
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
    """Return (decision, error). One retry; on failure the club keeps its previous training plan."""
    prompt = build_prompt(obs, notebook)
    error = None
    for _ in range(2):
        try:
            return extract_json(AI[kind](prompt, model)), None
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
            error = f"{type(e).__name__}: {e}"[:900]
    return None, error
