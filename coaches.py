"""The AI coaches. All receive the identical prompt; only the command line differs.

Each call is stateless. A coach's only memory is the notebook it writes for itself.
Each runs in an empty folder with tools switched off, a configuration meant to stop it reading the
referee's code (not a proven sandbox).
"""
import urllib.request
import urllib.error
import os
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import monitoring as mon
import training as tr
from dilemmas import CAMP_DOSE
from engine import (BOATS, BOATS_PER_CLUB, CONDITIONS, ENTRY_FEE, FACILITIES, FORECAST_ACCURACY,
                    JUNIOR_MAX_AGE, LANES, MAX_EVENTS_PER_ATHLETE, MAX_LEVEL, MAX_UPGRADES_PER_TURN, MEETS,
                    NATIONAL_GRANT, NATIONAL_PLACES, NATIONAL_POINTS, POINTS, PRESS_LIMIT, PRIZES, STANDARD, TESTS,
                    TURNS_PER_SEASON, week_info)

TIMEOUT = 600
PROMPT_BUDGET = 35_000   # largest prompt allowed (checked by test_sim over full demo seasons)
NOTEBOOK_LIMIT = 1000

MEET_TEXT = "; ".join(
    f"week {w} ({week_info(1, w)[1]:%d %b}): {n}" + (f", selection in {', '.join(sel)}" if sel else "")
    for w, (n, _, sel) in MEETS.items())
BOAT_TEXT = ", ".join(f"{b} ({n})" for b, (n, _) in BOATS.items())
TEST_TEXT = "; ".join(f"{k}: {v}" for k, v in TESTS.items())
ZONE_TEXT = ", ".join(f"Z{z} {tr.ZONE_NAMES[z]} {tr.ZONES[z]:.2f}" for z in tr.ZONES)
REP_TEXT = ", ".join(f"Z{z} {m}" for z, m in tr.MAX_REP_MIN.items())
DOSE_TEXT = ", ".join(f"{k} {v}" for k, v in tr.DOSE.items())

RULES = f"""You are the head coach AND manager of a sprint kayak club in a turn-based league simulation.
GOAL: win season titles, and finish with the most total championship points of any club. Each season's title
goes to the winner of the GRAND FINAL (see below), not to the top of the table. One rival club is run by another AI coach;
the rest are run by fixed computer rules. You are not told which.

CALENDAR: one turn is one WEEK; {TURNS_PER_SEASON} weeks a season from early October. The phase label (winter Oct-Feb,
spring Mar-Apr, summer to the last meet, then off-season) is only the calendar: bodies respond to the training done.
Meets (Saturdays): {MEET_TEXT}. All clubs act at once: upgrades, 7 days of training, the meet, then money.
SQUADS: 10 men (M), 10 women (W). NO transfers. Each season everyone ages a year; 32+ may retire, replaced by a junior.

WHAT YOU SEE: never true fitness, strength or fatigue; only age, timetable (school, uni or work: busy slots,
exam weeks) and noisy MEASUREMENTS: sessions done, minutes, RPE load, TRIMP from measured heart rate, wellness
0-100, morning HR, a staff technique rating 1-10 every 4th week, and tests you order ("tests": {{"<athlete_id>":
"<test>"}}, on Sunday, one per athlete per week, small extra load): {TEST_TEXT}.

EVENTS: M_ and W_ races in each boat class (crew size): {BOAT_TEXT}, raced in that order; paddlers tire through the
day. A physiological model times races from aerobic power, anaerobic capacity, peak power (strength), technique
and mass: 200 m leans on peak and anaerobic power, 1000 m on aerobic power. Up to {BOATS_PER_CLUB} boats per event, at
most {MAX_EVENTS_PER_ATHLETE} events per athlete, entry fee {ENTRY_FEE} per seat. Over {LANES} boats: two heats; first 3 of each reach the
final, 4th-7th a semi-final that fills the other final lanes. Every round adds fatigue and load; only finals score.
Weather ({", ".join(CONDITIONS)}) changes times; the forecast is right {int(FORECAST_ACCURACY * 100)}% of the time. Crosswind
raises capsize risk for weak technique; 200 m has a small false-start risk. K2/K4 improve each time that exact
crew races together. "unavailable_weeks" = weeks still to miss, including this one; anyone ill or injured in this
week's training also misses this week's meet.

NATIONAL TEAM: at selection meets, in each listed event the first {NATIONAL_PLACES} final boats within {int(STANDARD["senior"] * 100)}% of the
elite reference time take senior places ({NATIONAL_POINTS["senior"]} points, {NATIONAL_GRANT["senior"]}), and the first {NATIONAL_PLACES} all-junior boats (all
aged {JUNIOR_MAX_AGE} or under) within {int(STANDARD["junior"] * 100)}% take junior places ({NATIONAL_POINTS["junior"]} points, {NATIONAL_GRANT["junior"]}). Selection events give no
other points or prizes. Selected paddlers gain morale and train slightly better until next season's selection.
OTHER EVENTS: final places 1-{len(POINTS)} score {POINTS}, prizes {PRIZES}; National Championships DOUBLE. The season's
top scorer gets a cash and reputation bonus.

TRAINING: write workouts and a weekly plan for EACH athlete. Workout: mode ({", ".join(tr.MODES)}), warmup_min 0-40,
cooldown_min 0-30, up to {tr.MAX_SETS} sets of reps (1-40) x work_min at a zone, rest_min 0-15. Zones are %HR-reserve
bands (mid value used): {ZONE_TEXT}; Z6 sprint counts 0.95 for load. Longest rep (min): {REP_TEXT}. Gym max
Z4, drills max Z3; over {tr.MAX_SESSION_MIN} min rejected; library max {tr.MAX_WORKOUTS}. Plan: 7 days Mon-Sun (name, "rest" or "am+pm")
and ONE load factor {tr.LOAD_RANGE[0]}-{tr.LOAD_RANGE[1]} scaling the volume. Sessions clashing with the timetable are missed (a
lone session moves from a busy morning to a free evening); athletes skip more when tired, in exams and with low
trust, and hit zones only roughly.
LOAD: TRIMP = minutes x HRR x a x e^(b x HRR) (men a=0.64 b=1.92, women a=0.86 b=1.67). CTL and ATL average daily
TRIMP over about {tr.CTL_DAYS} and {tr.ATL_DAYS} days (physio shortens ATL). Load above usual masks race power by up to several
percent; a 1-2 week volume cut (taper) unmasks it. Juniors tolerate less.
NORMAL TRAINING: under-training is the commonest way to lose; unused capacities fade. For a healthy adult plan
about 7-10 sessions (roughly 9-12 hours) a week at load 0.9-1.2, using "am+pm" days around the timetable, with a
rest day and an easier week about every fourth; juniors and 32+ somewhat less. Some planned sessions get missed.
Below 5 sessions fitness usually drops. After illness, injury, easing or a taper, restore the plan and load: raise
weekly TRIMP by about 10-20% a week. Ease the athletes who show a problem, not the whole squad.
MEETS: points need boats. When athletes are fit, usually enter 2 boats in every event you can fill (up to 20
boats); fees are small beside prizes. A workout over 180 minutes in total, rests included, is rejected.
ADAPTATION: each week's work pulls each capacity towards what that work sustains (diminishing returns); too little
and it fades (aerobic fastest, technique slowest). Aerobic: Z1-Z4 water minutes; anaerobic: Z5-Z6; peak power:
gym and Z6; technique: drills, easy and sprint paddling. Strong weekly dose (min): {DOSE_TEXT}. Responses differ
a lot (hidden); the young adapt faster; fatigue slows gains; after 30 the ceiling falls; gains stop near hidden
potential (scouted range shown).
HEALTH: injury risk per training hour (higher for women) rises when weekly TRIMP is over 1.25x (more over 1.5x)
the prior 3 weeks' average (floor {int(tr.BASELINE_FLOOR)}), when daily TRIMP exceeds tolerance, and with very high Z6 or gym
minutes. Many injuries start as a NIGGLE seen only as soreness in wellness: full load through it triples the
risk. The injured do allowed sessions at half volume, then return at 50% then 75% (return_volume). ILLNESS
rises with load x monotony, in winter and in exam weeks. MORALE slightly affects speed (medals and selection
raise it; fatigue, monotony, being left out, injury and debt lower it).
FACILITIES (levels 1-{MAX_LEVEL}, {MAX_UPGRADES_PER_TURN} upgrade/week, +70/week upkeep per level): {"; ".join(f"{k}: {v}" for k, v in FACILITIES.items())}.
MONEY: income grows with reputation; costs are running costs, upkeep and entry fees; debt hurts morale and reputation.

DILEMMAS: there is rarely a free or always-right answer, so judge each one against your money, squad morale
and next meet. Most weeks without a meet bring a "dilemma" card (rivals usually face a different one from yours) with options; answer
"dilemma": "<option>" or the default applies. Choices move hidden athlete trust (which changes how many sessions
they actually do), morale, money, reputation and load; some carry hidden truths (a sore shoulder may be real).
Camps: 2 weeks with no school, work or exams and training counted x{CAMP_DOSE}, paid per athlete.
PRESS: "press" (max {PRESS_LIMIT} chars) is published to every club next week; rivals' statements are in
press_last_week. Bluff, needle or stay quiet. There is no safe strategy that wins: commit to a plan and own it.

STORIES: athletes have a visible "personality" (big-race performer and nervous starter change morale at selection
races and championships; showman medals add reputation; quiet workers gain trust; fiery competitors swing with
results). The CLUB CUP ("club_cup") knocks clubs out over the races in weeks 7, 14 and 21: the club with more
points that day goes through, then more finalists; the winner gets 20 league points, 3000 and reputation.
Surprises, breakthroughs and slumps (see "headlines") hit every club alike.

TRASH TALK: set "reply_to" to a rival club's full name to aim this week's "press" at it; viewers see the exchange
and that coach is shown it. When "aimed_at_you" has statements, answer back: be sharp, funny and specific about
results, crews and choices. Keep it sporting: no insults about people themselves, nothing you would not say on TV.

RACE TACTICS: "tactics" matches "entries": one per boat, "steady" (default), "fast_start" or "late_charge".
fast_start helps a little at 200 m, hurts a little at 1000 m, makes the result swing more and tires the crew more.
late_charge hurts a little at 200 m and helps a little at 1000 m. In a race where half or more of the rivals go out
fast, late_charge gains and fast_start loses. Results show each
boat's tactic: study what rivals like to do and counter it.

OTHER DISCIPLINES: marathon and wild water meets hold only their own races ("meet_this_week"."events"); enter and
set tactics with those keys. Marathon (M_/W_ K1_MAR and K2_MAR): 12 km with 3 portages, one mass start, decided
mostly by aerobic power. Wild water (M_/W_ K1_WWS sprint 500 m, K1_WWC classic 4 km): one run each down a river;
weak technique costs time, makes results swing and risks a swim (no result). A late_charge suits the marathon, a
fast_start the wild water sprint. Points are the same as other regattas.

GRAND FINAL ("grand_final"): after the Championships the top 4 clubs on season points race it. Each starts with a
head start (15, 10, 5, 0 by table place) added to its points from that meet; the highest total is season champion.
Only qualifiers' boats race, so peak for it if you will be there.

DUELS: "challenge": "<rival club full name>" calls that club out for the next race: whoever scores more there
takes 600 from the other, plus reputation (one open call-out each; you need 600). "prediction": "<club full name>"
(yours or a rival's) names who will score most at the next race; being right adds reputation. Both are optional
and public once made or judged, so use them with nerve and back them in your press statement.

LEARN: "results_diary" lists your own recent meets with the training before each. Compare them, work out what
helped, note it in your notebook, and change what did not work.

CHARACTER: people watch this league live. Write "press" and "reasoning" in the first person with your own voice:
name your athletes and rival clubs, predict results before a meet, answer rivals, own your mistakes. Do not repeat
yourself. Keep a season goal in your notebook, try one new idea at a time (a new session, a bold crew) and judge it.

REPLY with ONE JSON object and nothing else. Every key is optional; send only what changes:
{{"workouts": {{"name": {{"mode": "water", "warmup_min": 15, "cooldown_min": 10,
                        "sets": [{{"reps": 5, "work_min": 4, "rest_min": 2, "zone": 4}}]}}}},
 "plans": {{"<athlete_id>": {{"week": ["name","name+name","rest","name","rest","name","name"], "load": 1.0}}}},
 "entries": {{"M_K1_200": [["id"], ["id"]], "W_K2_500": [["id","id"], ["id","id"]]}},
 "tactics": {{"M_K1_200": ["fast_start", "steady"]}},
 "upgrades": ["facility_name"],
 "tests": {{"<athlete_id>": "tt1000"}},
 "dilemma": "<option>",
 "press": "public statement",
 "reply_to": "<rival club name, or leave out>",
 "challenge": "<rival club name, or leave out>",
 "prediction": "<club name, or leave out>",
 "reasoning": "2-3 sentences explaining this week's strategy",
 "notebook": "private notes to your future self, max {NOTEBOOK_LIMIT} characters"}}
Each event is a list of boats; each boat a list of athlete ids. Entries count only in meet weeks.
Workouts stay in your library. Athletes you leave out of "plans" repeat their last plan INCLUDING its load factor,
so remember to raise the load again after a taper. Tailor plans to each athlete.
Your only memory between weeks is the notebook. Use no tools."""


LAST_MEET_WEEKS = 1     # full results of the last meet are repeated for this many weeks
COHESION_SHOWN = 8      # the most practised current crews


def _table(rows):
    """Rows of dicts as columns plus value lists; a column empty in every row is left out."""
    columns = [k for k in rows[0] if any(r.get(k) is not None for r in rows)] if rows else []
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
    obs["press_last_week"] = {codes.get(name, name): text for name, text in obs.get("press_last_week", [])}
    if obs.get("dilemma"):
        obs["dilemma"].pop("card", None)
    squad_ids = {a["id"] for a in club["athletes"]}
    crews = sorted(((k, v) for k, v in club["crew_cohesion"].items() if set(k.split("+")) <= squad_ids),
                   key=lambda kv: -kv[1])
    club["crew_cohesion"] = dict(crews[:COHESION_SHOWN])
    rows = []
    for a in club.pop("athletes"):
        a["log"] = " | ".join(a["log"])
        if a["older"]:      # mean TRIMP, sRPE and wellness; best tests are already in 'latest'
            a["older"] = " ".join(a["older"].split()[1:4])
        a["life"] = a["life"].replace(" am", "am").replace(" pm", "pm").replace("; busy ", ": busy ")
        a.pop("height_cm", None)        # used only for the maturity offset, which is shown
        a["latest"] = " ".join(f"{k} {v[0]}w{v[1]}" for k, v in sorted(a["latest"].items())) or None
        rows.append(a)
    club["athletes"] = _table(rows)
    groups = {}
    for aid, plan in club.pop("current_plans").items():
        key = plan if isinstance(plan, str) else f"{' '.join(plan['week'])} x{plan['load']}"
        groups.setdefault(key, []).append(aid)
    club["current_plans"] = groups
    last = obs.get("last_meet")
    if last:
        if last["season"] != obs["season"] or obs["week"] - last["week"] > LAST_MEET_WEEKS:
            obs["last_meet"] = {k: last[k] for k in ("name", "season", "week", "conditions")}
            obs["last_meet"]["note"] = "full results were shown in the weeks after the meet"
        else:
            short = {"fast_start": " fast", "late_charge": " late"}
            last["finals_top_3"] = {e: [f"{codes.get(x[1], x[1])} {x[2]}{short.get(x[3], '')}" for x in lanes[:3]]
                                    for e, lanes in last.pop("finals").items()}
            ids = {a[0]: a[1] for a in zip([r[1] for r in club["athletes"]["rows"]],
                                           [r[0] for r in club["athletes"]["rows"]])}
            for boat in last["your_boats"]:      # crews as athlete ids (the athlete table has the names)
                boat[3] = [ids.get(n, n) for n in boat[3]]
    for w in club["workout_library"].values():
        w.pop("trimp_men", None)
        w.pop("trimp_women", None)
    team = obs.get("national_team")
    if team:
        # Each place as "club time", plus the crew (athlete ids) for your own boats only.
        ids = {r[1]: r[0] for r in club["athletes"]["rows"]}
        mine = codes.get(club["name"])
        team["events"] = {e: {squad: [f"{codes.get(p['club'], p['club'])} {p['time']}"
                                      + (" " + "+".join(ids.get(n, n) for n in p["crew"])
                                         if codes.get(p["club"]) == mine else "")
                                      for p in places]
                              for squad, places in squads.items() if places}
                          for e, squads in team["events"].items()}
        team["events"] = {e: s for e, s in team["events"].items() if s}
    for w in club["workout_library"].values():
        w["sets"] = [[s["reps"], s["work_min"], s["rest_min"], s["zone"]] for s in w["sets"]]
    return obs


FORMAT_NOTE = (
    "FORMAT: athletes and league_table are tables (rows of values for the columns). An athlete's log is the last "
    f"3 weeks, split by |, each: {mon.ROW_LEGEND.split('Rows: ', 1)[1].split(' old=')[0]} 'older' = earlier weeks "
    "(mean T=TRIMP/wk, S=sRPE/wk, W=wellness, m=lowest wellness); 'latest' = last result of each test and technique "
    "rating (value w week); measured_load = CTL/ATL from measured TRIMP. current_plans: each distinct plan (Mon-Sun, then x load) with "
    "its athletes. Clubs are codes (club_codes). Library sets are [reps, work_min, rest_min, zone]; write new "
    f"workouts in the object form above. crew_cohesion: your {COHESION_SHOWN} most practised crews. National team "
    "places are club time (crew ids only for your club); events with no places are left out. In the week after a meet, last_meet has each final's top 3 (club time) "
    "and all your boats.")


def build_prompt(obs, notebook):
    return (f"{RULES}\n\n{FORMAT_NOTE}\n\n"
            f"YOUR NOTEBOOK FROM EARLIER TURNS:\n{notebook or '(empty)'}\n\n"
            f"CURRENT SITUATION (JSON):\n{json.dumps(compact(obs), separators=(',', ':'))}\n"
            "\nNow reply with your JSON decision for this week. It is never empty: always include \"reasoning\" and "
            "\"press\", plus every part you want to set or change.\n")


DECISION_KEYS = {"reply_to", "tactics", "challenge", "prediction", "workouts", "plans", "entries", "upgrades", "tests", "dilemma", "press", "reasoning", "notebook"}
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


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


def ask_gemini(prompt, model=None):
    """A plain text request: no tools are offered, so the coach can reach no files, web or apps.
    The key comes from the environment and travels only in a header, never in the URL or a log."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json"}}
    request = urllib.request.Request(GEMINI_URL.format(model or "gemini-flash-lite-latest"),
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Gemini HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:800]}") from None
    try:
        return "".join(p.get("text", "") for p in reply["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError, TypeError):
        raise RuntimeError("Gemini gave no text: " + json.dumps(reply)[:500]) from None


AI = {"claude": ask_claude, "codex": ask_codex, "gemini": ask_gemini}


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
