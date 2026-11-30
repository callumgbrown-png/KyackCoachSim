"""Kayak Club Manager: the referee. Deterministic for a given seed and decision log.

One turn is one week. A season runs from the first week of October for 52 weeks, with a
British-style racing season (see CALENDAR_SOURCES). It is a game model, not validated
against real performance data; docs/research.md lists what the numbers are based on.
"""
import json
import math
import random
from datetime import date, timedelta

import training as tr

TURNS_PER_SEASON = 52
SEASON_START = date(2026, 10, 5)          # first Monday of October; later seasons start on their own first Monday

# week: (meet name, meet type, boat classes whose results choose the national team)
MEETS = {
    27: ("National Regatta and K1 selection", "selection", ("K1_200", "K1_500", "K1_1000")),
    31: ("Regional Regatta", "regatta", ()),
    34: ("National Regatta and crew selection", "selection", ("K2_500", "K4_500")),
    39: ("Inter-Club Regatta", "regatta", ()),
    44: ("Regional Regatta", "regatta", ()),
    48: ("National Championships", "championships", ()),
}
CALENDAR_SOURCES = (
    "Selection pattern (K1 boats in April, crew boats at the end of May) follows the Paddle UK "
    "2025 junior selection policy. April, late-May and early-July Nottingham regatta dates were "
    "seen in a web search of the Paddle UK timetable but not confirmed. The other regattas, the "
    "championship date, points and prizes are game assumptions."
)
MEET_TURNS = sorted(MEETS)
RACE_WEEKDAY = 5                            # meets are on Saturday


def week_info(season, week):
    """(Monday date, race-day date, training phase) for a week of a season."""
    first = date(SEASON_START.year + season - 1, 10, 1)
    start = first + timedelta(days=(7 - first.weekday()) % 7)      # first Monday of October
    monday = start + timedelta(days=7 * (week - 1))
    # By week number, so every season has the same shape: about October-February winter,
    # March-April spring, May until the championships summer, then off-season.
    phase = ("winter" if week <= 21 else "spring" if week <= 30 else
             "summer" if week <= max(MEET_TURNS) else "off-season")
    return monday, monday + timedelta(days=RACE_WEEKDAY), phase


# Label, phase, meet name and meet type per week of the first season (used by the report).
CALENDAR = {w: (f"week {w} ({week_info(1, w)[0]:%d %b})", week_info(1, w)[2],
                MEETS[w][0] if w in MEETS else None, MEETS[w][1] if w in MEETS else None)
            for w in range(1, TURNS_PER_SEASON + 1)}

SKILLS = ("sprint", "endurance", "technique", "strength")
PHASE_GAIN = {  # how well each skill responds at that time of year (game assumption; plan phase 2 removes it)
    "winter": {"sprint": 0.7, "endurance": 1.25, "technique": 1.0, "strength": 1.3},
    "spring": {"sprint": 1.05, "endurance": 1.05, "technique": 1.15, "strength": 0.95},
    "summer": {"sprint": 1.25, "endurance": 0.85, "technique": 1.05, "strength": 0.75},
    "off-season": {"sprint": 0.75, "endurance": 0.85, "technique": 0.9, "strength": 0.85},
}
WEEK_GAIN = 0.5                                   # largest weekly gain in skill points
DETRAIN = {"sprint": 0.25, "endurance": 0.25, "technique": 0.05, "strength": 0.2}  # per week with no stimulus
# Race load per round, including warm-up and cool-down (game assumption).
RACE_TRIMP = {"K1_1000": 45.0, "K4_500": 35.0, "K1_500": 35.0, "K2_500": 35.0, "K1_200": 28.0}
START_LOAD = 100.0                                # starting daily-load fitness and fatigue
# Everyone starts with this simple week until their coach writes a better one.
DEFAULT_LIBRARY = {
    "steady": {"mode": "water", "warmup_min": 10, "cooldown_min": 5,
               "sets": [{"reps": 1, "work_min": 45, "rest_min": 0, "zone": 2}]},
    "drills": {"mode": "drills", "warmup_min": 10, "cooldown_min": 5,
               "sets": [{"reps": 6, "work_min": 5, "rest_min": 1, "zone": 1}]},
    "gym": {"mode": "gym", "warmup_min": 10, "cooldown_min": 5,
            "sets": [{"reps": 5, "work_min": 6, "rest_min": 3, "zone": 3}]},
}
DEFAULT_PLAN = {"week": ["gym", "steady", "rest", "drills", "gym", "steady", "rest"], "load": 1.0}
GENDERS = {"M": "Men's", "W": "Women's"}
# boat class: crew size, weights (sprint, endurance, technique, strength), elite time in seconds (men, women)
BOATS = {
    "K1_1000": (1, (0.10, 0.50, 0.25, 0.15), (207.0, 232.0)),
    "K4_500": (4, (0.25, 0.25, 0.35, 0.15), (79.5, 91.0)),
    "K1_500": (1, (0.25, 0.30, 0.25, 0.20), (97.0, 109.0)),
    "K2_500": (2, (0.25, 0.25, 0.35, 0.15), (88.0, 99.0)),
    "K1_200": (1, (0.45, 0.05, 0.20, 0.30), (34.5, 39.5)),
}
# Time spread per boat class: a skill-60 man's K1 500 and K1 1000 match the club-level means in
# Wang & Zhao 2023 (123.3 s and 246.8 s). The other classes are game assumptions.
SPREAD = {"K1_1000": 0.0051, "K4_500": 0.0058, "K1_500": 0.0071, "K2_500": 0.0062, "K1_200": 0.0060}
# Listed in race-day order: paddlers get more tired as the day goes on.
EVENTS = {f"{g}_{b}": spec for b, spec in BOATS.items() for g in GENDERS}
CONDITIONS = {  # time factor, extra skill weighting, capsize multiplier
    "flat calm": (1.000, {}, 0.3),
    "tailwind": (0.975, {"sprint": 0.08}, 0.6),
    "headwind": (1.040, {"strength": 0.10, "endurance": 0.05}, 1.0),
    "crosswind and chop": (1.022, {"technique": 0.15}, 3.0),
}
FORECAST_ACCURACY = 0.7
LANES = 9

POINTS = [12, 10, 8, 7, 5, 4, 3, 2, 1]
PRIZES = [500, 350, 250, 180, 130, 100, 70, 50, 30]
ENTRY_FEE = 30              # per seat per event
BOATS_PER_CLUB = 2          # boats one club may enter in each event
MAX_EVENTS_PER_ATHLETE = 3
# National team: 2 places per event for seniors and 2 for juniors (U18), if fast enough.
NATIONAL_PLACES = 2
JUNIOR_MAX_AGE = 18
# Performance standard: time within this share of the elite reference (game assumption; the real
# standard is set per event by Paddle UK's panel as a % of world-leading time).
STANDARD = {"senior": 0.24, "junior": 0.32}
NATIONAL_POINTS = {"senior": 8, "junior": 5}
NATIONAL_GRANT = {"senior": 900, "junior": 500}

SQUAD_AGES = (16, 17, 18, 19, 20, 21, 23, 24, 26, 30)   # one such squad of men and one of women
FACILITIES = {"gym": "better strength and sprint training", "boats": "slightly faster boats and paddles",
              "physio": "fewer injuries and illnesses, faster recovery",
              "coaching": "better technique, endurance and crew training",
              "scouting": "stronger youth academy juniors and more accurate talent reports"}
MAX_LEVEL = 5
MAX_UPGRADES_PER_TURN = 1
START_MONEY = 25000
MAX_NEWS = 30

FIRST = {"M": "Ben Dai Finn Hamish Jonas Kai Mads Oskar Rory Tomas Viktor Yusuf Anders Dmitri Femi Hugo".split(),
         "W": "Aoife Cara Eilidh Gwen Isla Lena Nia Petra Saoirse Una Wren Zofia Celia Elin Greta Ines".split()}
LAST = ("Archer Brook Calloway Dunmore Ellis Ford Garvey Holm Ivers Jensen Kovac Lund Marsh Novak Orr Pike "
        "Quill Rhodes Sato Thorne Ueda Vance Weir Yates Zeller Moreau Okafor Silva Varga Keane").split()


def upgrade_cost(level):
    return 6000 * (level + 1)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class World:
    def __init__(self, seed, seasons, clubs):
        """clubs: list of (club_id, name). Every club starts with an identical copy of the same squad."""
        self.seed = seed
        self.seasons = seasons
        self.season = 1
        self.turn = 1
        self.next_id = 1
        rng = self.rng("setup")
        templates = [(g, self._template(rng, age, g)) for g in GENDERS for age in SQUAD_AGES]
        self.clubs = {}
        names = set()
        for cid, name in clubs:
            squad = []
            for i, (gender, t) in enumerate(templates):
                squad.append(self._athlete(dict(t), gender, self.rng("name", cid, i), names))
            self.clubs[cid] = {"id": cid, "name": name, "money": START_MONEY, "reputation": 20.0,
                               "facilities": {f: 1 for f in FACILITIES}, "athletes": squad,
                               "points": 0, "season_points": 0, "titles": 0, "medals": [0, 0, 0],
                               "national_places": 0, "cohesion": {}, "news": [], "plans": {},
                               "library": {k: tr.clean_workout(w) for k, w in DEFAULT_LIBRARY.items()}}
        self.results = []
        self.national_teams = []
        self.history = []
        self.champions = []
        self.finished = False

    # Every random draw has its own named stream, so a club's training choices never change another
    # club's training luck. Race draws do depend on who entered.
    def rng(self, *key):
        return random.Random("|".join(str(k) for k in (self.seed,) + key))

    def _template(self, rng, age, gender):
        base = 36 + min(age - 16, 9) * 2.3
        t = {"age": age}
        for s in SKILLS:
            t[s] = clamp(base + rng.gauss(0, 6), 20, 75)
        t["potential"] = clamp(max(t[s] for s in SKILLS) + rng.uniform(6, 36) - max(0, age - 22) * 2, 40, 97)
        t["fragility"] = rng.uniform(0.6, 1.5)
        # Max heart rate: Tanaka et al. 2001 age formula, spread from the Zenodo kayak data (SD 8.5).
        t["max_hr"] = round(208 - 0.7 * age + rng.gauss(0, 8.5))
        t["rest_hr"] = round(rng.uniform(48, 62) + (4 if gender == "W" else 0))   # game assumption
        return t

    def _athlete(self, t, gender, rng, taken):
        t["id"] = f"A{self.next_id}"
        self.next_id += 1
        name = f"{rng.choice(FIRST[gender])} {rng.choice(LAST)}"
        while name in taken:
            name = f"{rng.choice(FIRST[gender])} {rng.choice(LAST)}"
        taken.add(name)
        t.update(name=name, gender=gender, fatigue=18.0, morale=70.0, injured=0, injury=None,
                 national=None, ctl=START_LOAD, atl=START_LOAD, weeks=[START_LOAD * 7] * 3, load_log=None)
        return t

    # ---------------------------------------------------------------- what a club can see
    def scouted_potential(self, club, a):
        """Potential is hidden; better scouting narrows the reported range. Each level has its own
        independent reading, so comparing levels only narrows the range, never reveals the value."""
        level = club["facilities"]["scouting"]
        width = 30 - level * 5
        offset = self.rng("scout", club["id"], a["id"], level).uniform(0, width)
        lo = clamp(a["potential"] - offset, 20, 99)
        return [round(lo), round(clamp(lo + width, 20, 99))]

    def _view_athlete(self, club, a):
        return {"id": a["id"], "name": a["name"], "gender": a["gender"], "age": a["age"],
                **{s: round(a[s], 1) for s in SKILLS}, "potential_range": self.scouted_potential(club, a),
                "fatigue": round(a["fatigue"]), "morale": round(a["morale"]),
                "unavailable_weeks": a["injured"], "injury": a["injury"] if a["injured"] else None,
                "national_team": a["national"], "max_hr": a["max_hr"], "rest_hr": a["rest_hr"],
                "fitness_ctl": round(a["ctl"]), "fatigue_atl": round(a["atl"]), "form_tsb": round(a["ctl"] - a["atl"]),
                "load_tolerance_per_day": round(tr.tolerance(a["age"], club["facilities"]["physio"], a["gender"])),
                "last_week": a["load_log"]}

    @staticmethod
    def _plan_view(club, aid):
        plan = club["plans"].get(aid)
        if not plan:
            return "default"
        return {"week": ["+".join(day) or "rest" for day in plan["week"]], "load": plan["load"]}

    def conditions(self, turn=None):
        return self.rng("weather", self.season, turn or self.turn).choice(list(CONDITIONS))

    def forecast(self):
        """Right FORECAST_ACCURACY of the time; otherwise one of the other conditions."""
        rng = self.rng("forecast", self.season, self.turn)
        actual = self.conditions()
        if rng.random() < FORECAST_ACCURACY:
            return actual
        return rng.choice([c for c in CONDITIONS if c != actual])

    def sponsor_income(self, club):
        return int(580 + club["reputation"] * 18.5)

    def running_costs(self, club):
        return 140 + 21 * len(club["athletes"]) + sum(70 * (l - 1) for l in club["facilities"].values())

    def observation(self, cid):
        """Everything one club is allowed to know, as plain data (a copy, never live world objects)."""
        club = self.clubs[cid]
        turn = min(self.turn, TURNS_PER_SEASON)
        monday, race_day, phase = week_info(self.season, turn)
        meet = MEETS.get(turn)
        table = sorted(self.clubs.values(), key=lambda c: (-c["points"], c["name"]))
        last = None
        if self.results:
            r = self.results[-1]
            # Everyone's finals as [place, club, time]; crews and every round only for this club's boats.
            last = {"name": r["name"], "season": r["season"], "week": r["turn"], "conditions": r["conditions"],
                    "finals": {e: [[x["place"], x["club"], x["time"] if x["time"] is not None else x["status"]]
                                   for x in lanes if x["reached"] == "final"] for e, lanes in r["events"].items()},
                    "your_boats": [[e, x["place"], x["reached"], x["crew"],
                                    x["time"] if x["time"] is not None else x["status"]]
                                   for e, lanes in r["events"].items() for x in lanes if x["club_id"] == cid]}
        team = None
        if self.national_teams:
            t = self.national_teams[-1]
            team = {"season": t["season"], "events": {e: {squad: [{"club": p["club"], "crew": p["crew"], "time": p["time"]}
                                                                 for p in places]
                                                          for squad, places in squads.items()}
                                                      for e, squads in t["events"].items()}}
        upcoming = [t for t in MEET_TURNS if t >= turn][:3]
        obs = {
            "season": self.season, "of_seasons": self.seasons, "week": turn, "weeks_per_season": TURNS_PER_SEASON,
            "week_starting": monday.isoformat(), "training_phase": phase,
            "meet_this_week": {"name": meet[0], "type": meet[1], "date": race_day.isoformat(),
                               "selects_national_team_in": list(meet[2]),
                               "weather_forecast": self.forecast()} if meet else None,
            "next_meets": [{"week": t, "name": MEETS[t][0], "weeks_away": t - turn} for t in upcoming],
            "your_club": {
                "name": club["name"], "money": club["money"], "reputation": round(club["reputation"], 1),
                "sponsor_and_membership_income_per_week": self.sponsor_income(club),
                "running_costs_per_week": self.running_costs(club),
                "facilities": dict(club["facilities"]),
                "upgrade_costs": {f: upgrade_cost(l) for f, l in club["facilities"].items() if l < MAX_LEVEL},
                "athletes": [self._view_athlete(club, a) for a in club["athletes"]],
                "crew_cohesion": dict(club["cohesion"]),
                "workout_library": {n: {**w, "minutes": round(tr.duration(w)),
                                        "trimp_men": round(tr.trimp(w, "M")), "trimp_women": round(tr.trimp(w, "W"))}
                                    for n, w in club["library"].items()},
                "current_plans": {a["id"]: self._plan_view(club, a["id"]) for a in club["athletes"]},
                "news": list(club["news"]),
            },
            "league_table": [{"club": c["name"], "total_points": c["points"], "season_points": c["season_points"],
                              "season_titles": c["titles"], "national_team_places_ever": c["national_places"],
                              "reputation": round(c["reputation"])} for c in table],
            "national_team": team,
            "last_meet": last,
        }
        return json.loads(json.dumps(obs))

    # ---------------------------------------------------------------- one turn
    def step(self, decisions):
        """decisions: {club_id: decision dict}. All clubs act simultaneously."""
        assert not self.finished
        for c in self.clubs.values():
            c["news"] = []
            for a in c["athletes"]:
                a["out"] = a["injured"] > 0      # out for this whole week, as the coach was told
                a["hurt"] = None                 # set if something happens during this week
        clean = {cid: self._sanitise(decisions.get(cid) or {}) for cid in self.clubs}
        self._upgrades(clean)
        self._training(clean)
        if self.turn in MEETS:
            entries = {cid: self._entries(self.clubs[cid], clean[cid]) for cid in self.clubs}
            self._meet(entries)
        self._finances()
        for c in self.clubs.values():
            for a in c["athletes"]:
                if a["out"]:
                    a["injured"] = max(0, a["injured"] - 1)
        self._snapshot()
        self._advance()
        for c in self.clubs.values():
            del c["news"][MAX_NEWS:]          # after the season end, which can add news too

    @staticmethod
    def _sanitise(d):
        """Coerce untrusted agent output into the expected shapes."""
        if not isinstance(d, dict):
            d = {}

        def strs(v):
            return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []

        workouts = d.get("workouts") if isinstance(d.get("workouts"), dict) else {}
        plans = d.get("plans") if isinstance(d.get("plans"), dict) else {}
        entries = d.get("entries") if isinstance(d.get("entries"), dict) else {}
        boats = {e: [strs(b) for b in entries[e]] if isinstance(entries.get(e), list) else [] for e in EVENTS}
        return {"workouts": workouts, "plans": plans, "entries": boats, "upgrades": strs(d.get("upgrades"))}

    def _upgrades(self, clean):
        for cid, club in self.clubs.items():
            done = 0
            for f in clean[cid]["upgrades"][:5]:
                if f not in FACILITIES:
                    club["news"].append(f"Unknown facility '{f[:30]}'.")
                    continue
                level = club["facilities"][f]
                if done >= MAX_UPGRADES_PER_TURN or level >= MAX_LEVEL or club["money"] < upgrade_cost(level):
                    club["news"].append(f"Upgrade of {f} refused (limit, max level or not enough money).")
                    continue
                club["money"] -= upgrade_cost(level)
                club["facilities"][f] += 1
                done += 1
                club["news"].append(f"Upgraded {f} to level {level + 1}.")

    def _programme(self, club, decision):
        """Apply a coach's new workout definitions and weekly plans."""
        defined = {}
        for name, raw in list(decision["workouts"].items())[:tr.MAX_WORKOUTS]:
            name = str(name)[:30].strip()
            workout = tr.clean_workout(raw)
            if not workout or not name or name == "rest" or "+" in name:
                club["news"].append(f"Workout '{name}' rejected (bad format or over {tr.MAX_SESSION_MIN} minutes).")
                continue
            defined[name] = workout
        library = {**club["library"], **defined}
        problems = set()
        for a in club["athletes"]:
            if a["id"] in decision["plans"]:
                plan, issues = tr.clean_plan(decision["plans"][a["id"]], library)
                problems.update(f"{a['name']}: {i}" for i in issues)
                if plan:
                    club["plans"][a["id"]] = plan
        for issue in sorted(problems)[:8]:
            club["news"].append(f"Plan problem - {issue}.")
        # When the library is full, workouts still in use are kept first, then new ones.
        plans = [club["plans"].get(a["id"]) for a in club["athletes"]]
        in_use = {n for p in plans if p for day in p["week"] for n in day}
        if not all(plans):
            in_use |= {n for day in DEFAULT_PLAN["week"] for n in day.split("+") if n in library}
        keep = sorted(library, key=lambda n: (n not in in_use, n not in defined, n))[:tr.MAX_WORKOUTS]
        club["library"] = {n: library[n] for n in keep}
        dropped = sorted(in_use - set(keep))
        if dropped:
            for plan in club["plans"].values():
                plan["week"] = [[n for n in day if n in club["library"]] for day in plan["week"]]
            club["news"].append(f"Library full: removed workouts still in use ({', '.join(dropped[:6])}). "
                                "Those sessions are now rest.")

    def _training(self, clean):
        phase = week_info(self.season, self.turn)[2]
        for cid, club in self.clubs.items():
            fac = club["facilities"]
            self._programme(club, clean[cid])
            default, _ = tr.clean_plan(DEFAULT_PLAN, club["library"])
            atl_days = tr.ATL_DAYS - 0.25 * (fac["physio"] - 1)
            for a in club["athletes"]:
                rng = self.rng("train", self.season, self.turn, cid, a["id"])
                plan = club["plans"].get(a["id"]) or default
                done = [[not a["out"]] * len(day) for day in plan["week"]]
                tol = tr.tolerance(a["age"], fac["physio"], a["gender"])
                guard = 1.12 - 0.12 * fac["physio"]
                # Illness, rolled from last week's state; the athlete misses the rest of the week.
                if not a["out"]:
                    last = a["load_log"] or {}
                    mono = last.get("monotony", 1.5)
                    chance = (0.004 * (1.6 if phase == "winter" else 1.0) * (1 + max(0.0, mono - 2.0))
                              * (1 + a["fatigue"] / 50) * guard)
                    if rng.random() < chance:
                        first = rng.randint(0, 6)
                        for d in range(first, 7):
                            done[d] = [False] * len(done[d])
                        a["hurt"] = "ill"
                        club["news"].append(f"{a['name']} fell ill on {tr.DAYS[first]} and missed the rest of the week.")
                week = tr.simulate_week(plan, club["library"], a["gender"], a["ctl"], a["atl"], a["weeks"],
                                        done, atl_days=atl_days)
                a["ctl"], a["atl"], a["weeks"] = week["ctl"], week["atl"], week["history"]
                a["fatigue"] = tr.fatigue_index(a["ctl"], a["atl"], tol)
                a["load_log"] = {"trimp_by_day": [round(x) for x in week["days"]],
                                 "weekly_trimp": round(week["weekly_trimp"]),
                                 "minutes": round(week["minutes"]),
                                 "sessions_missed": sum(1 for s in week["sessions"] if not s["done"]),
                                 "load_vs_prior_3_weeks": round(week["ratio"], 2),
                                 "monotony": round(week["monotony"], 1)}
                self._adapt(a, week, phase, fac, tol)
                if a["out"]:
                    a["morale"] = clamp(a["morale"] - 1, 0, 100)
                    continue
                if a["hurt"] is None and rng.random() < tr.injury_risk(week, tol, a["fragility"], fac["physio"],
                                                                      a["gender"], False):
                    a["injured"] = tr.injury_length(rng, fac["physio"])
                    a["injury"] = tr.injury_site(rng, a["gender"])
                    a["hurt"] = "injured"
                    club["news"].append(f"{a['name']}: {a['injury']} injury in training, "
                                        f"out for {a['injured']} week(s) from next week.")
                if a["fatigue"] > 65:
                    a["morale"] = clamp(a["morale"] - 1.5, 0, 100)
                elif week["monotony"] > 2.5:
                    a["morale"] = clamp(a["morale"] - 0.5, 0, 100)
                else:
                    a["morale"] = clamp(a["morale"] + (65 - a["morale"]) * 0.05, 0, 100)

    @staticmethod
    def _adapt(a, week, phase, fac, tol):
        """Skill gains from the week's work, with diminishing returns; unused skills fade."""
        youth = clamp(1.6 - (a["age"] - 16) * 0.085, 0.2, 1.6)
        freshness = clamp(1.2 - a["fatigue"] / 120, 0.4, 1.1)
        overload = 1 / (1 + 2.5 * max(0.0, week["mean_daily"] / tol - 1.1))
        camp = 1.08 if a["national"] else 1.0
        for skill in SKILLS:
            dose = week["stimulus"][skill] / tr.DOSE[skill]
            facility = fac["gym"] if skill in ("strength", "sprint") else fac["coaching"]
            room = clamp((a["potential"] - a[skill]) / 30, 0.04, 1.0)
            gain = (WEEK_GAIN * (1 - math.exp(-dose)) * (0.82 + 0.18 * facility) * PHASE_GAIN[phase][skill]
                    * youth * room * freshness * overload * camp)
            fade = DETRAIN[skill] * max(0.0, 1 - dose / 0.35)
            a[skill] = clamp(a[skill] + gain - fade, 10, 99)

    def _entries(self, club, decision):
        """Validate meet entries: {event: [boat, boat]}."""
        by_id = {a["id"]: a for a in club["athletes"]}
        used, valid = {}, {}
        # All first boats are checked before second boats, so a clash costs the second boat.
        for number in range(BOATS_PER_CLUB):
            for event, (size, *_) in EVENTS.items():
                boats = decision["entries"][event]
                if number >= len(boats) or not boats[number]:
                    continue
                crew = boats[number]
                already = {i for boat in valid.get(event, []) for i in boat}
                problem = None
                if len(crew) != size or len(set(crew)) != size:
                    problem = f"needs {size} different athletes"
                elif any(i not in by_id for i in crew):
                    problem = "includes someone not in your club"
                elif any(by_id[i]["gender"] != event[0] for i in crew):
                    problem = f"is a {GENDERS[event[0]]} race"
                elif already & set(crew):
                    problem = "puts the same athlete in both boats"
                elif any(by_id[i]["out"] for i in crew):
                    problem = "includes an athlete who was already unavailable this week"
                elif any(by_id[i]["hurt"] for i in crew):
                    problem = "includes an athlete who fell ill or was injured this week"
                elif any(used.get(i, 0) >= MAX_EVENTS_PER_ATHLETE for i in crew):
                    problem = f"puts an athlete in more than {MAX_EVENTS_PER_ATHLETE} events"
                if problem:
                    club["news"].append(f"{event} boat {number + 1} not raced: {problem}.")
                    continue
                for i in crew:
                    used[i] = used.get(i, 0) + 1
                valid.setdefault(event, []).append(crew)
        return valid

    # ---------------------------------------------------------------- racing
    def _meet(self, entries):
        name, kind, selection = MEETS[self.turn]
        weather = self.conditions()
        weight = 2 if kind == "championships" else 1
        report = {"season": self.season, "turn": self.turn, "name": name, "type": kind,
                  "date": week_info(self.season, self.turn)[1].isoformat(),
                  "conditions": weather, "points_multiplier": weight, "events": {}}
        earned = {cid: 0 for cid in self.clubs}
        raced = set()
        for event, (size, *_) in EVENTS.items():
            selecting = event[2:] in selection
            field = []
            for cid, club in self.clubs.items():
                by_id = {a["id"]: a for a in club["athletes"]}
                for number, ids in enumerate(entries[cid].get(event, [])):
                    crew = [by_id[i] for i in ids]
                    club["money"] -= ENTRY_FEE * size
                    boat = {"cid": cid, "number": number, "crew": crew, "cohesion": 0}
                    if size > 1:
                        key = "+".join(sorted(ids))
                        boat["cohesion"] = club["cohesion"].get(key, 0)
                        club["cohesion"][key] = min(100, boat["cohesion"] + 16 + 5 * club["facilities"]["coaching"])
                    field.append(boat)
                    raced.update(ids)
            if not field:
                report["events"][event] = []
                continue
            ranking = self._race_event(event, weather, field)
            lanes = []
            for place, boat in enumerate(ranking, 1):
                club = self.clubs[boat["cid"]]
                finished = boat["status"] is None
                pts = prize = 0
                if not selecting and finished and boat["reached"] == "final" and place <= len(POINTS):
                    pts = POINTS[place - 1] * weight
                    prize = PRIZES[place - 1] * weight
                    club["points"] += pts
                    club["season_points"] += pts
                    club["money"] += prize
                    earned[boat["cid"]] += pts
                    if place <= 3:
                        club["medals"][place - 1] += 1
                        for a in boat["crew"]:
                            a["morale"] = clamp(a["morale"] + 5 - place, 0, 100)
                lanes.append({"place": place, "club": club["name"], "club_id": boat["cid"],
                              "crew": [a["name"] for a in boat["crew"]],
                              "crew_ids": [a["id"] for a in boat["crew"]],
                              "ages": [a["age"] for a in boat["crew"]],
                              "time": boat["time"] if finished else None, "status": boat["status"],
                              "reached": boat["reached"], "points": pts})
            report["events"][event] = lanes
        if selection:
            self._select_national_team(report, selection, weather)
        share = sum(earned.values()) / len(self.clubs)
        for cid, club in self.clubs.items():
            club["reputation"] = clamp(club["reputation"] + (earned[cid] - share) * 0.06, 0, 100)
        for club in self.clubs.values():
            for a in club["athletes"]:
                if a["id"] not in raced and not a["out"] and not a["hurt"]:
                    a["morale"] = clamp(a["morale"] - 3, 0, 100)
        self.results.append(report)

    def _race_event(self, event, weather, field):
        """Straight final if the boats fit the lanes, otherwise two heats, a semi-final and a final.
        Heats: first 3 go to the final, 4th-7th to the semi; the semi fills the remaining final lanes."""
        if len(field) <= LANES:
            return self._round(event, weather, "final", field)
        draw = list(field)
        self.rng("draw", self.season, self.turn, event).shuffle(draw)
        heats = [self._round(event, weather, f"heat {i + 1}", draw[i::2]) for i in range(2)]
        direct = [b for heat in heats for b in heat[:3] if not b["status"]]
        semi_field = [b for heat in heats for b in heat[3:7] if not b["status"]]
        out = [b for heat in heats for b in heat if b not in direct and b not in semi_field]
        semi = self._round(event, weather, "semi-final", semi_field) if semi_field else []
        through = [b for b in semi if not b["status"]][:LANES - len(direct)]
        final = self._round(event, weather, "final", direct + through)

        def order(b):
            return (b["status"] is not None, b["time"] or 0, b["tie"])

        return final + sorted((b for b in semi if b not in through), key=order) + sorted(out, key=order)

    def _round(self, event, weather, stage, boats):
        _, weights, elite = EVENTS[event]
        factor, extra, capsize_mult = CONDITIONS[weather]
        mix = {s: w + extra.get(s, 0) for s, w in zip(SKILLS, weights)}
        total = sum(mix.values())
        base_time = elite[0 if event[0] == "M" else 1]
        spread = SPREAD[event[2:]]
        k_ctl, k_atl = 1 - math.exp(-1 / tr.CTL_DAYS), 1 - math.exp(-1 / tr.ATL_DAYS)
        for boat in boats:
            club = self.clubs[boat["cid"]]
            crew = boat["crew"]
            size = len(crew)
            score = 0
            for a in crew:
                day = self.rng("dayform", self.season, self.turn, a["id"]).gauss(0, 1.3)
                skill = sum(a[s] * mix[s] for s in SKILLS) / total + day
                fitness = 1 + 0.0006 * (clamp(a["ctl"], 20, 160) - 90)
                form = 1 + 0.0011 * clamp(a["ctl"] - a["atl"], -30, 25)
                tired = 1 - max(0.0, a["fatigue"] - 18) / 450
                score += skill * fitness * form * tired * (0.93 + a["morale"] / 1000)
            score /= size
            if size > 1:
                score *= 0.94 + 0.09 * boat["cohesion"] / 100
            score *= 1 + 0.004 * (club["facilities"]["boats"] - 1)
            rng = self.rng("race", self.season, self.turn, event, stage, boat["cid"], boat["number"])
            score += rng.gauss(0, 1.6)
            boat["time"] = round(base_time * factor * (1 + (98 - score) * spread), 2)
            boat["tie"] = rng.random()           # seeded tie-break: equal times never favour a club
            boat["status"] = None
            boat["reached"] = stage
            wobble = max(0, 70 - sum(a["technique"] for a in crew) / size) / 70
            if rng.random() < 0.006 * capsize_mult * wobble * (1.0 if size == 1 else 0.4):
                boat["status"] = "capsized"
            elif event.endswith("200") and rng.random() < 0.004:
                boat["status"] = "disqualified (false start)"
            effort = {"K1_1000": 3.2, "K1_200": 1.6}.get(event[2:], 2.4)
            for a in crew:
                a["fatigue"] = clamp(a["fatigue"] + effort, 0, 100)
                a["ctl"] += RACE_TRIMP[event[2:]] * k_ctl        # racing is training load too
                a["atl"] += RACE_TRIMP[event[2:]] * k_atl
        return sorted(boats, key=lambda b: (b["status"] is not None, b["time"], b["tie"]))

    def _select_national_team(self, report, selection, weather):
        """In each selecting event, the first 2 finals boats inside the performance standard take the
        senior places; the first 2 all-junior boats inside the junior standard take the junior places."""
        factor = CONDITIONS[weather][0]
        team = (self.national_teams[-1] if self.national_teams and self.national_teams[-1]["season"] == self.season
                else None)
        if team is None:
            team = {"season": self.season, "events": {}}
            self.national_teams.append(team)
            for club in self.clubs.values():
                for a in club["athletes"]:
                    a["national"] = None
        for event, lanes in report["events"].items():
            if event[2:] not in selection:
                continue
            elite = EVENTS[event][2][0 if event[0] == "M" else 1] * factor
            places = {"senior": [], "junior": []}
            finals = [x for x in lanes if x["status"] is None and x["reached"] == "final"]
            for squad in ("senior", "junior"):
                for lane in finals:
                    if len(places[squad]) >= NATIONAL_PLACES:
                        break
                    if squad == "junior" and max(lane["ages"]) > JUNIOR_MAX_AGE:
                        continue
                    if lane["time"] > elite * (1 + STANDARD[squad]):
                        continue
                    if any(lane["crew_ids"] == p["crew_ids"] for p in places["senior"]):
                        continue            # already in the senior team
                    club = self.clubs[lane["club_id"]]
                    club["points"] += NATIONAL_POINTS[squad]
                    club["season_points"] += NATIONAL_POINTS[squad]
                    club["money"] += NATIONAL_GRANT[squad]
                    club["reputation"] = clamp(club["reputation"] + 0.8, 0, 100)
                    club["national_places"] += 1
                    lane["points"] += NATIONAL_POINTS[squad]
                    for a in club["athletes"]:
                        if a["id"] in lane["crew_ids"]:
                            a["national"] = squad
                            a["morale"] = clamp(a["morale"] + 8, 0, 100)
                    club["news"].append(f"{squad.title()} national team place in {event}: {', '.join(lane['crew'])}.")
                    places[squad].append({"club": club["name"], "club_id": club["id"], "crew": lane["crew"],
                                          "crew_ids": lane["crew_ids"], "time": lane["time"]})
            team["events"][event] = places

    # ---------------------------------------------------------------- calendar
    def _finances(self):
        for club in self.clubs.values():
            club["money"] += self.sponsor_income(club) - self.running_costs(club)
            if club["money"] < 0:
                for a in club["athletes"]:
                    a["morale"] = clamp(a["morale"] - 3, 0, 100)
                club["reputation"] = clamp(club["reputation"] - 0.5, 0, 100)
                club["news"].append("You are in debt: morale and reputation are falling.")

    def _snapshot(self):
        self.history.append({"season": self.season, "turn": self.turn, "clubs": {
            cid: {"points": c["points"], "money": c["money"], "reputation": round(c["reputation"], 1)}
            for cid, c in self.clubs.items()}})

    def _advance(self):
        self.turn += 1
        if self.turn > TURNS_PER_SEASON:
            self._end_season()

    def _end_season(self):
        tie = self.rng("champion", self.season)
        keys = {cid: tie.random() for cid in sorted(self.clubs)}
        champ = max(self.clubs.values(), key=lambda c: (c["season_points"], c["reputation"], keys[c["id"]]))
        champ["titles"] += 1
        champ["money"] += 6000
        champ["reputation"] = clamp(champ["reputation"] + 6, 0, 100)
        self.champions.append({"season": self.season, "club": champ["name"], "points": champ["season_points"]})
        for c in self.clubs.values():
            c["news"].append(f"Season {self.season} champion: {champ['name']}.")
        if self.season >= self.seasons:
            self.finished = True
            return
        self.season += 1
        self.turn = 1
        for cid, club in self.clubs.items():
            club["season_points"] = 0
            for slot, a in enumerate(club["athletes"]):
                self._age(a)
                chance = {32: 0.2, 33: 0.4, 34: 0.65}.get(a["age"], 1.0 if a["age"] >= 35 else 0.0)
                if self.rng("retire", self.season, cid, slot).random() < chance:
                    junior = self._junior(club, a["gender"], slot)
                    club["athletes"][slot] = junior
                    club["plans"].pop(a["id"], None)
                    club["news"].append(f"{a['name']} retired. {junior['name']} joins from the youth academy.")

    def _junior(self, club, gender, slot):
        rng = self.rng("junior", self.season, club["id"], slot)
        t = self._template(rng, rng.choice([16, 16, 17]), gender)
        t["potential"] = clamp(t["potential"] + (club["facilities"]["scouting"] - 1) * 3, 40, 97)
        taken = {a["name"] for c in self.clubs.values() for a in c["athletes"]}
        return self._athlete(t, gender, rng, taken)

    @staticmethod
    def _age(a):
        a["age"] += 1
        if a["age"] >= 30:
            loss = (a["age"] - 29) * 0.8
            for skill, scale in (("sprint", 1.4), ("strength", 1.0), ("endurance", 0.6)):
                a[skill] = clamp(a[skill] - loss * scale, 10, 99)

    def standings(self):
        return sorted(self.clubs.values(),
                      key=lambda c: (-c["points"], -c["titles"], -c["reputation"], c["name"]))
