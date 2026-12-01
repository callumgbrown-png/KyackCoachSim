"""Kayak Club Manager: the referee. Deterministic for a given seed and decision log.

One turn is one week. A season runs from the first week of October for 52 weeks, with a
British-style racing season (see CALENDAR_SOURCES). It is a game model, not validated
against real performance data; docs/research.md lists what the numbers are based on.
"""
import json
import math
import random
from datetime import date, timedelta

import adaptation as ad
import dilemmas as dl
import drama as dr
import athletes as ath
import health
import life as lf
import monitoring as mon
import physiology as ph
import training as tr

TURNS_PER_SEASON = 52
SEASON_START = date(2026, 10, 5)          # first Monday of October; later seasons start on their own first Monday

# week: (meet name, meet type, boat classes whose results choose the national team)
MEETS = {
    4: ("First Strokes Regatta", "regatta", ()),
    7: ("Autumn Opener", "regatta", ()),
    9: ("Winter Marathon", "marathon", ()),
    11: ("Frostbite Dash", "regatta", ()),
    14: ("Midwinter Sprints", "regatta", ()),
    16: ("Winter Wild Water Race", "wildwater", ()),
    18: ("Lantern Cup Sprints", "regatta", ()),
    21: ("New Year Challenge", "regatta", ()),
    24: ("Spring Thaw Regatta", "regatta", ()),
    27: ("National Regatta and K1 selection", "selection", ("K1_200", "K1_500", "K1_1000")),
    31: ("Regional Regatta", "regatta", ()),
    29: ("Spring River Marathon", "marathon", ()),
    34: ("National Regatta and crew selection", "selection", ("K2_500", "K4_500")),
    37: ("Midsummer Madness", "regatta", ()),
    39: ("Inter-Club Regatta", "regatta", ()),
    40: ("Summer Wild Water Classic", "wildwater", ()),
    42: ("High Summer Sprints", "regatta", ()),
    44: ("Regional Regatta", "regatta", ()),
    48: ("National Championships", "championships", ()),
    50: ("Grand Final", "grand_final", ()),
}
CALENDAR_SOURCES = (
    "Selection pattern (K1 boats in April, crew boats at the end of May) follows the Paddle UK "
    "2025 junior selection policy. April, late-May and early-July Nottingham regatta dates were "
    "seen in a web search of the Paddle UK timetable but not confirmed. The winter races, the other regattas, the "
    "championship date, the Grand Final, the marathon and wild water races, points and prizes are game assumptions."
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

# The old 0-100 skills (sprint, endurance, technique, strength) are gone. Each athlete now has hidden
# physiological capacities (physiology.Capacities: cp, wprime, fmax, eff, mass_kg) that change with the
# training actually done (adaptation.py), and races are timed by the race model (physiology.race_time).
# Training phases below are calendar labels only: they no longer change how the body adapts.
# Race load per round, including warm-up and cool-down (game assumption).
RACE_TRIMP = {"K1_1000": 45.0, "K4_500": 35.0, "K1_500": 35.0, "K2_500": 35.0, "K1_200": 28.0,
              "K1_MAR": 110.0, "K2_MAR": 100.0, "K1_WWS": 30.0, "K1_WWC": 60.0}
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
# boat class: crew size, elite reference time in seconds (men, women). The race model's drag constants
# are fitted to these times (physiology.DRAG); they are also the base of the national-team standard.
BOATS = {
    "K1_1000": (1, (207.0, 232.0)),
    "K4_500": (4, (79.5, 91.0)),
    "K1_500": (1, (97.0, 109.0)),
    "K2_500": (2, (88.0, 99.0)),
    "K1_200": (1, (34.5, 39.5)),
}
# Listed in race-day order: paddlers get more tired as the day goes on.
EVENTS = {f"{g}_{b}": spec for b, spec in BOATS.items() for g in GENDERS}
# Marathon and wild water races (game assumptions, not calibrated to real results). They are raced only at their
# own meets, all boats on one course in a single final. The race model times the distance from the same physiology,
# then adds portages (marathon) or river skill: slower lines, bigger swings and swims for weaker technique.
DISCIPLINES = {"MAR": {"kind": "marathon", "distance": 12000}, "WWS": {"kind": "wildwater", "distance": 500},
               "WWC": {"kind": "wildwater", "distance": 4000}}
EXTRA_BOATS = {"K1_MAR": (1, None), "K2_MAR": (2, None), "K1_WWS": (1, None), "K1_WWC": (1, None)}
ALL_EVENTS = {**EVENTS, **{f"{g}_{b}": spec for b, spec in EXTRA_BOATS.items() for g in GENDERS}}
PORTAGES, PORTAGE_S, PORTAGE_SD = 3, 24.0, 3.5
RIVER_SKILL = 0.16                 # extra time for the least skilled paddler on wild water
SWIM_BASE, SWIM_SKILL = 0.01, 0.12  # chance of a swim: base, plus up to this much for weak technique


def meet_events(meet_type):
    """The races held at this kind of meet, in race-day order."""
    if meet_type in ("marathon", "wildwater"):
        return {e: spec for e, spec in ALL_EVENTS.items()
                if DISCIPLINES.get(e.rsplit("_", 1)[1], {}).get("kind") == meet_type}
    return EVENTS


# Weather: the time effect comes from physiology.CONDITION_DRAG (fitted to these old time factors,
# physiology.CONDITION_FACTORS). Here only the capsize multiplier (game assumption).
CONDITIONS = {"flat calm": 0.3, "tailwind": 0.6, "headwind": 1.0, "crosswind and chop": 3.0}
# Race day (game assumptions): each paddler's day form scales power by exp(N(0, DAY_FORM_SD)); each boat's
# time then gets N(0, BOAT_TIME_SD) noise. Together about 1% time CV, inside the 1-2% race-to-race
# variability of Bonetti & Hopkins 2010 (published, abstract).
DAY_FORM_SD = 0.02
BOAT_TIME_SD = 0.006
# Race tactics (game assumptions). Each changes a boat's time by a small fraction, by distance, and depends on
# how many rivals in the same race go out fast, so no tactic is best every time. "steady" changes nothing.
TACTICS = ("steady", "fast_start", "late_charge")
TACTIC_TIME = {"fast_start": {"200": -0.003, "500": 0.0, "1000": 0.002, "MAR": 0.004, "WWS": -0.003, "WWC": 0.002},
               "late_charge": {"200": 0.002, "500": 0.0, "1000": -0.002, "MAR": -0.003, "WWS": 0.002, "WWC": -0.001}}
CROWDED, CLEAR = 0.5, 0.2       # share of rival boats going out fast
CROWDED_TIME = {"fast_start": 0.002, "late_charge": -0.003}  # a fast pack tires itself; late chargers pick it off
CLEAR_TIME = {}               # no bonus for a lone fast start: it made fast starts too strong at 500 m
TACTIC_NOISE = {"fast_start": 1.7}                           # going out hard is a gamble
TACTIC_EFFORT = {"fast_start": 1.25}                         # and tires the crew more
MORALE_POWER = 0.02          # game assumption: power x (1 +/- 2%) from morale 40 to 100 (70 is neutral)
BOATS_FACILITY = 0.00125     # game assumption: each boats level above 1 cuts race time 0.125% (max 0.5%)
TRAINING_FACILITY = 0.05     # game assumption: each gym/coaching level above 1 adds 5% to the matching dose
NATIONAL_CAMP = 1.05         # game assumption: selected paddlers' doses x1.05 until the next selection
TECH_RANGE = (0.80, 0.20)    # eff 0.80-1.00 shown as technique 0-100 (same mapping as monitoring)
HABITUAL_START = ad.PREV_HABITUAL   # game assumption (adaptation.py): new athletes start at equilibrium
                                    # with 60% of the reference week, their previous year's training
# Engine potential (40-97) -> the 0-100 potential scale of athletes.py and adaptation.py (game
# assumption). adaptation.potential_fraction puts 90 at the elite ceiling; club paddlers should mostly
# sit well below it: engine 40 -> 22, 97 -> 82.
PHYSIO_POTENTIAL = (22.0, 60.0 / 57.0)
TESTS = mon.TESTS
LOG_WEEKS = 3                # weeks of measurement rows shown to the coach (older weeks are summarised)
MEASURE_KEEP = 16           # weekly measurement records kept per athlete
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
# standard is set per event by Paddle UK's panel as a % of world-leading time). Set with the race model
# so the best seniors in the league meet it in a good race and most juniors do not.
STANDARD = {"senior": 0.10, "junior": 0.18}
NATIONAL_POINTS = {"senior": 8, "junior": 5}
NATIONAL_GRANT = {"senior": 900, "junior": 500}

SQUAD_AGES = (16, 17, 18, 19, 20, 21, 23, 24, 26, 30)   # one such squad of men and one of women
FACILITIES = {"gym": "better strength and sprint training", "boats": "slightly faster boats and paddles (at most 0.5%)",
              "physio": "fewer injuries, shorter injuries and faster recovery from fatigue",
              "coaching": "better technique, endurance and crew training, more reliable technique ratings",
              "scouting": "stronger youth academy juniors and more accurate talent reports"}
MAX_LEVEL = 5
MAX_UPGRADES_PER_TURN = 1
START_MONEY = 25000
MAX_NEWS = 30
PRESS_LIMIT = 160            # characters in a club's weekly press statement
DIARY_MEETS = 9              # meets kept in each club's results diary (about one season)

# All athlete names are invented: made-up surnames built from two halves, so none is meant to be a real person.
FIRST = {"M": "Bram Corin Dax Ellory Fenn Garrick Hollis Ivo Jory Kip Lorcan Merrit Nico Orrin Perrin Quade Ruan Soren Tavi Ulric Vance Wilf Yorick Zeb".split(),
         "W": "Ada Briony Calla Delphi Ember Fern Greer Hazel Isolde Juno Kestrel Liv Maren Nell Ottilie Pippa Quilla Rosalind Sable Tamsin Una Vesper Wren Zuri".split()}
LAST = [front + back for front in "Reed Oar Mist Brack Silver Moss Tide Ripple Fen Quill Marl Copper Heron Willow Gale Pebble".split()
        for back in "wake by mere foot dyke well stone whistle crest ford".split()]


def physio_potential(potential):
    return PHYSIO_POTENTIAL[0] + PHYSIO_POTENTIAL[1] * (potential - 40)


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
        templates = [(g, self._template(rng, age, g, self.rng("physio", g, i)))
                     for g in GENDERS for i, age in enumerate(SQUAD_AGES)]
        self.clubs = {}
        names = set()
        for cid, name in clubs:
            squad = []
            for i, (gender, t) in enumerate(templates):
                a = self._athlete(json.loads(json.dumps(t)), gender, self.rng("name", cid, i), names)
                a["life"] = self._life(self.rng("life", 1, "template", i), a["age"], 1)   # same for every club
                squad.append(a)
            self.clubs[cid] = {"id": cid, "name": name, "money": START_MONEY, "reputation": 20.0,
                               "facilities": {f: 1 for f in FACILITIES}, "athletes": squad,
                               "points": 0, "season_points": 0, "titles": 0, "medals": [0, 0, 0],
                               "national_places": 0, "cohesion": {}, "news": [], "plans": {},
                               "obligation": None,
                               "library": {k: tr.clean_workout(w) for k, w in DEFAULT_LIBRARY.items()}}
        self.results = []
        self.national_teams = []
        self.history = []
        self.champions = []
        self.press = {}            # club name -> last week's press statement
        self.headlines = []        # last week's league news (drama.py), seen by everyone
        self.cup = None            # this season's Club Cup
        self.rivalries = {}        # "name | name" -> wins in close finishes
        self.challenges = {}       # club id -> club id it has called out for the next meet
        self.picks = {}            # club id -> club id it predicts will score most at the next meet
        self.pick_record = {}      # club id -> [right, made]
        self.playoff = None        # this season's Grand Final: qualifiers, bonus, scores, winner
        self.exchanges = []        # recent press statements aimed at a rival, oldest first
        self.bot_memory = {}       # rule-based clubs' learning memory (bots.decide), never observed
        self.finished = False

    def week_index(self):
        """Weeks since the start of the match (1 = season 1 week 1)."""
        return (self.season - 1) * TURNS_PER_SEASON + self.turn

    # Every random draw has its own named stream, so a club's training choices never change another
    # club's training luck. Race draws do depend on who entered.
    def rng(self, *key):
        return random.Random("|".join(str(k) for k in (self.seed,) + key))

    @staticmethod
    def _template(rng, age, gender, physio_rng, bonus=0):
        """A new athlete's hidden values. rng draws potential and fragility (game assumptions, same draw
        count as before); physio_rng draws body, heart rate, capacities and adaptation traits
        (athletes.generate_physiology). The capacities then start at equilibrium with the athlete's
        previous training (HABITUAL_START), so the first weeks show no artificial jump or slump."""
        base = 36 + min(age - 16, 9) * 2.3
        t = {"age": age}
        best = max(clamp(base + rng.gauss(0, 6), 20, 75) for _ in range(4))
        t["potential"] = clamp(best + rng.uniform(6, 36) - max(0, age - 22) * 2, 40, 97)
        t["potential"] = clamp(t["potential"] + bonus, 40, 97)   # youth academy scouting
        t["fragility"] = rng.uniform(0.6, 1.5)
        t.update(ath.generate_physiology(physio_rng, gender, age, physio_potential(t["potential"])))
        caps = ad.initial_capacities(ad.traits_from_athlete({**t, "gender": gender}), age, HABITUAL_START,
                                     t["mass_kg"])
        t.update(cp=caps.cp, wprime=caps.wprime, fmax=caps.fmax, eff=caps.eff)
        return t

    def _life(self, rng, age, season):
        life = lf.make_life(rng, age, week_info(season, 1)[0])
        life["exam_weeks"] = sorted(life["exam_weeks"])
        return life

    def _athlete(self, t, gender, rng, taken):
        t["id"] = f"A{self.next_id}"
        self.next_id += 1
        used = {n.split(" ", 1)[1] for n in taken}
        spare = [last for last in LAST if last not in used] or LAST
        name = f"{rng.choice(FIRST[gender])} {rng.choice(spare)}"
        while name in taken:
            name = f"{rng.choice(FIRST[gender])} {rng.choice(LAST)}"
        taken.add(name)
        t.update(name=name, gender=gender, fatigue=18.0, morale=70.0, injured=0, injury=None, niggle=False,
                 ill=0, national=None, ctl=START_LOAD, atl=START_LOAD, weeks=[START_LOAD * 7] * 3,
                 load_log=None, health=health.new_state(gender, t["fragility"]), measured=[], race_trimp=0.0,
                 tests=[], effects=[])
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

    @staticmethod
    def _life_text(life, week):
        """The athlete's timetable as a coach knows it: role, closed weekly slots, exam weeks ahead."""
        closed = [f"{tr.DAYS[d]} {'am' if s == 0 else 'pm'}" for d in range(7) for s in range(2)
                  if not life["slots"][d][s]]
        weekday_am = [f"{tr.DAYS[d]} am" for d in range(5)]
        if all(x in closed for x in weekday_am):
            closed = ["Mon-Fri am"] + [x for x in closed if x not in weekday_am]
        exams = [w for w in life["exam_weeks"] if w >= week]
        text = life["role"] + (f"; busy {', '.join(closed)}" if closed else "")
        blocks = []                          # consecutive exam weeks as ranges, e.g. 14-15, 32-34
        for w in exams:
            if blocks and w == blocks[-1][1] + 1:
                blocks[-1][1] = w
            else:
                blocks.append([w, w])
        if blocks:
            text += "; exams " + ", ".join(f"{a}-{b}" if b > a else str(a) for a, b in blocks)
        return text

    @staticmethod
    def _latest(history):
        """Most recent result of each test and technique rating: [value, week]."""
        out = {}
        for rec in history:
            for t in rec["tests"]:
                if t["test"] == "strength":
                    out["bench_pull_kg"] = [t["bench_pull_kg"], rec["wk"]]
                else:
                    out[t["test"]] = [t["time_s"], rec["wk"]]
            if rec["tech"] is not None:
                out["tech"] = [rec["tech"], rec["wk"]]
        return out

    def _view_athlete(self, club, a):
        """What a real coach knows: identity, body size, timetable, availability and MEASUREMENTS only
        (session logs, RPE, measured-HR TRIMP, wellness, morning HR, tests). True capacities, fatigue,
        morale, heart-rate limits, niggles and traits stay hidden (monitoring.HIDDEN_KEYS)."""
        v = mon.observation_view(a, a["measured"], weeks=LOG_WEEKS)
        h = a["health"]
        return {"id": a["id"], "name": a["name"], "gender": a["gender"], "age": a["age"],
                "personality": dr.personality(self, club, a),
                "height_cm": a["height_cm"], "potential_range": self.scouted_potential(club, a),
                "unavailable_weeks": a["injured"],
                "injury": h["injury"]["site"] if h["injury"] else ("illness" if h["ill"] else None),
                "return_volume": health.volume_factor_planned(h) if h["ramp"] and not a["injured"] else None,
                "national_team": a["national"], "life": self._life_text(a["life"], min(self.turn, TURNS_PER_SEASON)),
                "load_tolerance_per_day": round(tr.tolerance(a["age"], club["facilities"]["physio"], a["gender"])),
                "measured_load": v.get("load"), "maturity_offset": v.get("mo"),
                "log": v["rows"], "older": v.get("old"), "latest": self._latest(a["measured"])}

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
                    "finals": {e: [[x["place"], x["club"], x["time"] if x["time"] is not None else x["status"],
                                    x.get("tactic", "steady")]
                                   for x in lanes if x["reached"] == "final"] for e, lanes in r["events"].items()},
                    "your_boats": [[e, x["place"], x["reached"], x["crew"],
                                    x["time"] if x["time"] is not None else x["status"], x.get("tactic", "steady")]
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
                               "events": list(meet_events(meet[1])),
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
                "results_diary": list(club.get("diary", [])),
            },
            "league_table": [{"club": c["name"], "total_points": c["points"], "season_points": c["season_points"],
                              "season_titles": c["titles"], "national_team_places_ever": c["national_places"],
                              "reputation": round(c["reputation"])} for c in table],
            "national_team": team,
            "last_meet": last,
            "dilemma": self._dilemma_view(club),
            "press_last_week": [[name, text] for name, text in sorted(self.press.items())],
            "headlines": list(self.headlines),
            "grand_final": dr.playoff_view(self),
            "aimed_at_you": dr.aimed_at(self, cid),
            "club_cup": dr.cup_view(self),
            "duels": dr.duel_view(self),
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
        self.headlines = []
        clean = {cid: self._sanitise(decisions.get(cid) or {}) for cid in self.clubs}
        cards = {cid: dl.draw(self, club) for cid, club in self.clubs.items()}
        self._upgrades(clean)
        for cid, card in cards.items():
            if card:
                clean[cid]["dilemma_choice"] = dl.apply(self, self.clubs[cid], card, clean[cid]["dilemma"])
        self.press = {self.clubs[cid]["name"]: clean[cid]["press"] for cid in self.clubs if clean[cid]["press"]}
        dr.weekly(self)
        dr.banter(self, clean)
        dr.declare(self, clean)
        self._training(clean)
        dr.note_absences(self)
        if self.turn in MEETS:
            dr.before_meet(self, MEETS[self.turn][1])
            if MEETS[self.turn][1] == "grand_final":
                self._grand_final_field(clean)
            entries = {cid: self._entries(self.clubs[cid], clean[cid]) for cid in self.clubs}
            # a tactic belongs to the crew it was written beside, even if the other boat is not raced
            tactics = {(cid, event, tuple(crew)): plan
                       for cid in self.clubs for event, plans in clean[cid]["tactics"].items()
                       for crew, plan in zip(clean[cid]["entries"][event], plans)}
            self._meet(entries, tactics)
        self._measure()
        for c in self.clubs.values():
            for a in c["athletes"]:
                dl.prune(a, self.week_index() + 1)
        self._finances()
        self._record_week()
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
        boats = {e: [strs(b) for b in entries[e]] if isinstance(entries.get(e), list) else [] for e in ALL_EVENTS}
        tests = d.get("tests") if isinstance(d.get("tests"), dict) else {}
        tests = {str(k): v for k, v in list(tests.items())[:200] if isinstance(v, str) and v in TESTS}
        dilemma = d.get("dilemma") if isinstance(d.get("dilemma"), str) else None
        press = d.get("press") if isinstance(d.get("press"), str) else ""
        press = " ".join("".join(ch if ch.isprintable() else " " for ch in press).split())[:PRESS_LIMIT]
        callout = d.get("challenge")[:60] if isinstance(d.get("challenge"), str) else None
        pick = d.get("prediction")[:60] if isinstance(d.get("prediction"), str) else None
        reply_to = d.get("reply_to")[:60] if isinstance(d.get("reply_to"), str) else None
        tactics = d.get("tactics") if isinstance(d.get("tactics"), dict) else {}
        tactics = {e: [t if t in TACTICS else "steady" for t in strs(tactics[e])]
                   for e in ALL_EVENTS if isinstance(tactics.get(e), list)}
        return {"reply_to": reply_to, "challenge": callout, "prediction": pick, "tactics": tactics, "workouts": workouts, "plans": plans, "entries": boats, "upgrades": strs(d.get("upgrades")),
                "tests": tests, "dilemma": dilemma, "press": press}

    def _dilemma_view(self, club):
        if self.turn > TURNS_PER_SEASON:
            return None
        card = dl.draw(self, club)
        return dl.view(card) if card else None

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
        """One week of training for every athlete:
        1. which sessions happen: illness (none), injury (only sessions the site allows, at
           health.INJURED_LOAD), a return ramp (volume x 50/75%), otherwise the athlete's timetable,
           exams, trust and fatigue (life.done_matrix);
        2. training.simulate_week for load (CTL, ATL) and stimulus;
        3. adaptation.adapt_week moves the hidden capacities towards the level this dose supports;
        4. health.health_week rolls niggles, injuries and illness for the coming weeks."""
        monday = week_info(self.season, self.turn)[0]
        winter = lf.winter_factor(self.turn, monday - timedelta(days=7 * (self.turn - 1)))
        for cid, club in self.clubs.items():
            fac = club["facilities"]
            self._programme(club, clean[cid])
            lib = club["library"]
            default, _ = tr.clean_plan(DEFAULT_PLAN, lib)
            atl_base = tr.ATL_DAYS - 0.25 * (fac["physio"] - 1)
            for a in club["athletes"]:
                h = a["health"]
                plan = club["plans"].get(a["id"]) or default
                planned_min = sum(tr.duration(lib[n]) for day in plan["week"] for n in day) * plan["load"]
                exam = self.turn in a["life"]["exam_weeks"]
                if h["ill"]:
                    done, run = tr.NONE_DONE, plan
                elif h["injury"]:
                    done = health.restricted_done(plan, lib, h["injury"])
                    run = {"week": plan["week"], "load": plan["load"] * health.INJURED_LOAD}
                else:
                    now = self.week_index()
                    camp = dl.active(a, "camp", now)
                    life = a["life"]
                    if camp:     # at camp: no school, work or exams
                        life = {**life, "slots": [[True, True] for _ in range(7)], "exam_weeks": []}
                        exam = False
                    done = lf.done_matrix(self.rng("attend", self.season, self.turn, cid, a["id"]), life,
                                          self.turn, plan, a["trust"], a["fatigue"])
                    factor = health.volume_factor_planned(h)
                    for e in dl.active(a, "load", now):
                        factor *= e["value"]
                    if dl.active(a, "rest", now):
                        done = tr.NONE_DONE
                    if dl.active(a, "no_saturday", now):
                        done = tuple(row if d != RACE_WEEKDAY else (False,) * len(row) for d, row in enumerate(done))
                    run = {"week": plan["week"], "load": plan["load"] * factor}
                tol = tr.tolerance(a["age"], fac["physio"], a["gender"])
                week = tr.simulate_week(run, lib, a["gender"], a["ctl"], a["atl"], a["weeks"], done,
                                        atl_days=atl_base / a["recovery"])
                a["ctl"], a["atl"], a["weeks"] = week["ctl"], week["atl"], week["history"]
                a["fatigue"] = tr.fatigue_index(a["ctl"], a["atl"], tol)
                a["week_result"], a["week_load"] = week, run["load"]
                a["load_log"] = {"trimp_by_day": [round(x) for x in week["days"]],
                                 "weekly_trimp": round(week["weekly_trimp"]),
                                 "minutes": round(week["minutes"]),
                                 "sessions_missed": sum(1 for s in week["sessions"] if not s["done"]),
                                 "load_vs_prior_3_weeks": round(week["ratio"], 2),
                                 "monotony": round(week["monotony"], 1)}
                a["tests"] = []
                kind = clean[cid]["tests"].get(a["id"])
                if kind and health.available(h):
                    a["tests"] = [(6, kind)]
                    self._add_load(a, mon.TEST_TRIMP[kind])
                self._adapt(a, week, fac, tol, camp=dl.active(a, "camp", self.week_index()))
                volume = week["minutes"] / planned_min if planned_min > 0 else 0.0
                a["health"], events = health.health_week(self.rng("health", self.season, self.turn, cid, a["id"]),
                                                         h, week, tol, fac["physio"], volume, winter, exam)
                self._health_news(club, a, events)
                if a["out"]:
                    a["morale"] = clamp(a["morale"] - 1, 0, 100)
                elif a["fatigue"] > 65:
                    a["morale"] = clamp(a["morale"] - 1.5, 0, 100)
                elif week["monotony"] > 2.5:
                    a["morale"] = clamp(a["morale"] - 0.5, 0, 100)
                else:
                    a["morale"] = clamp(a["morale"] + (65 - a["morale"]) * 0.05, 0, 100)

    @staticmethod
    def _health_news(club, a, events):
        """Copy the health state to the athlete's public fields and tell the coach what a coach would hear.
        A niggle is not announced: it shows only as soreness in the wellness check-in."""
        h = a["health"]
        a["injured"] = h["injury"]["weeks_left"] if h["injury"] else h["ill"]
        a["injury"] = h["injury"]["site"] if h["injury"] else ("illness" if h["ill"] else None)
        a["niggle"], a["ill"] = h["niggle"] is not None, h["ill"]
        for e in events:
            if e["type"] == "injury":
                a["hurt"] = "injured"
                club["news"].append(f"{a['name']}: {e['site']} injury in training, out for {e['length']} week(s) "
                                    "from next week, then a gradual return.")
            elif e["type"] == "illness":
                a["hurt"] = "ill"
                club["news"].append(f"{a['name']} is ill and will miss {e['length']} week(s) from next week.")

    @staticmethod
    def _add_load(a, trimp):
        """One-off load (a test or a race) on top of the week, through the same CTL/ATL averages."""
        k_ctl, k_atl = 1 - math.exp(-1 / tr.CTL_DAYS), 1 - math.exp(-1 / tr.ATL_DAYS)
        a["ctl"] += trimp * k_ctl
        a["atl"] += trimp * k_atl

    @staticmethod
    def _adapt(a, week, fac, tol, camp=()):
        """Move the hidden capacities with adaptation.adapt_week. Facilities, a national-team place and
        a training camp raise the matching dose (game assumptions TRAINING_FACILITY, NATIONAL_CAMP,
        dilemmas.CAMP_DOSE)."""
        dose = ad.dose_from_week(week)
        gym = 1 + TRAINING_FACILITY * (fac["gym"] - 1)
        coach = 1 + TRAINING_FACILITY * (fac["coaching"] - 1)
        camp = (NATIONAL_CAMP if a["national"] else 1.0) * (camp[0]["value"] if camp else 1.0)
        dose = {"cp": dose["cp"] * coach * camp, "wprime": dose["wprime"] * gym * camp,
                "fmax": dose["fmax"] * gym * camp, "eff": dose["eff"] * coach * camp}
        fresh = ad.freshness_from_load(a["ctl"], a["atl"], tol)
        new = ad.adapt_week(ath.capacities(a), ad.traits_from_athlete(a), dose, fresh, a["age"])
        a.update(cp=new.cp, wprime=new.wprime, fmax=new.fmax, eff=new.eff)

    def _measure(self):
        """The week's measurements (monitoring.weekly_observation): session log with RPE and
        measured-HR TRIMP, wellness, morning HR, any test ordered, and every 4th week a technique
        rating. Race load is added to the measured load as recorded."""
        for cid, club in self.clubs.items():
            for a in club["athletes"]:
                prev = a["measured"][-1] if a["measured"] else None
                rec = mon.weekly_observation(
                    self.rng("measure", self.season, self.turn, cid, a["id"]), a, self.turn, a["week_result"],
                    prev=prev, exam_week=self.turn in a["life"]["exam_weeks"], tests=a["tests"],
                    coaching_level=club["facilities"]["coaching"], rate_technique=self.turn % 4 == 0,
                    library=club["library"], load=a["week_load"], start_load=START_LOAD,
                    extra_load={RACE_WEEKDAY: a["race_trimp"]} if a["race_trimp"] else None)
                a["measured"] = (a["measured"] + [rec])[-MEASURE_KEEP:]
                a["race_trimp"] = 0.0
                a.pop("week_result", None)

    def _entries(self, club, decision):
        """Validate meet entries: {event: [boat, boat]}."""
        by_id = {a["id"]: a for a in club["athletes"]}
        used, valid = {}, {}
        # All first boats are checked before second boats, so a clash costs the second boat.
        programme = meet_events(MEETS[self.turn][1] if self.turn in MEETS else None)
        for number in range(BOATS_PER_CLUB):
            for event, (size, *_) in programme.items():
                boats = decision["entries"].get(event) or []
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
    def _meet(self, entries, tactics=None):
        name, kind, selection = MEETS[self.turn]
        weather = self.conditions()
        weight = 2 if kind == "championships" else 1
        report = {"season": self.season, "turn": self.turn, "name": name, "type": kind,
                  "date": week_info(self.season, self.turn)[1].isoformat(),
                  "conditions": weather, "points_multiplier": weight, "events": {}}
        earned = {cid: 0 for cid in self.clubs}
        raced = set()
        for event, (size, *_) in meet_events(kind).items():
            selecting = event[2:] in selection
            field = []
            for cid, club in self.clubs.items():
                by_id = {a["id"]: a for a in club["athletes"]}
                for number, ids in enumerate(entries[cid].get(event, [])):
                    crew = [by_id[i] for i in ids]
                    club["money"] -= ENTRY_FEE * size
                    boat = {"cid": cid, "number": number, "crew": crew, "cohesion": 0,
                            "tactic": (tactics or {}).get((cid, event, tuple(ids)), "steady")}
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
                              "reached": boat["reached"], "points": pts, "tactic": boat.get("tactic", "steady")})
            report["events"][event] = lanes
        if selection:
            self._select_national_team(report, selection, weather)
        taking_part = self.playoff["seeds"] if kind == "grand_final" else list(self.clubs)
        share = sum(earned.values()) / len(taking_part)
        for cid in taking_part:
            club = self.clubs[cid]
            club["reputation"] = clamp(club["reputation"] + (earned[cid] - share) * 0.06, 0, 100)
        for club in (self.clubs[cid] for cid in taking_part):
            for a in club["athletes"]:
                if a["id"] not in raced and not a["out"] and not a["hurt"]:
                    a["morale"] = clamp(a["morale"] - 3, 0, 100)
        self.results.append(report)
        dr.after_meet(self, report, earned)
        for cid in taking_part:
            self._diary(cid, report, sum(x["points"] for lanes in report["events"].values() for x in lanes if x["club_id"] == cid))
        for cid in taking_part:
            dl.check_obligation(self, self.clubs[cid], sum(len(boats) for boats in entries[cid].values()))

    def _race_event(self, event, weather, field):
        """Straight final if the boats fit the lanes, otherwise two heats, a semi-final and a final.
        Heats: first 3 go to the final, 4th-7th to the semi; the semi fills the remaining final lanes."""
        if len(field) <= LANES or event.rsplit("_", 1)[1] in DISCIPLINES:      # a mass start or time trial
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

    def _special_conditions(self, kind, event, boat, size):
        """Portages for a marathon; river skill and swims for wild water."""
        rng = self.rng(kind, self.season, self.turn, event, boat["cid"], boat["number"])
        if kind == "marathon":
            carry = sum(max(18.0, rng.gauss(PORTAGE_S + 1.5 * (size - 1), PORTAGE_SD)) for _ in range(PORTAGES))
            boat["time"] = round(boat["time"] + carry, 2)
            return
        weak = 1 - sum(self.technique(a) for a in boat["crew"]) / size / 100
        line = rng.gauss(0, 0.006 + 0.025 * weak)            # picking a line down the river
        boat["time"] = round(boat["time"] * (1 + RIVER_SKILL * weak + line), 2)
        if rng.random() < SWIM_BASE + SWIM_SKILL * weak:
            boat["status"] = "swam"

    @staticmethod
    def technique(a):
        """True technique on a 0-100 scale from propulsive efficiency eff (hidden; same mapping as
        monitoring.technique_view)."""
        return clamp((a["eff"] - TECH_RANGE[0]) / TECH_RANGE[1] * 100, 0, 100)

    def race_caps(self, a):
        """An athlete's capacities on race day: the fitness-fatigue offset (adaptation.performance_
        multiplier, so a taper helps and accumulated fatigue, including earlier rounds, hurts), day form
        and morale scale cp, wprime and fmax."""
        day = math.exp(self.rng("dayform", self.season, self.turn, a["id"]).gauss(0, DAY_FORM_SD))
        morale = 1 + MORALE_POWER * clamp((a["morale"] - 70) / 30, -1, 1)
        return ad.race_day_capacities(ath.capacities(a), ad.performance_multiplier(a["ctl"], a["atl"]) * day * morale)

    @staticmethod
    def tactic_effect(tactic, distance, rivals):
        """Fraction added to a boat's time; rivals is the list of the other boats' tactics."""
        effect = TACTIC_TIME.get(tactic, {}).get(distance, 0.0)
        if rivals:
            share = sum(t == "fast_start" for t in rivals) / len(rivals)
            if share >= CROWDED:
                effect += CROWDED_TIME.get(tactic, 0.0)
            elif share <= CLEAR:
                effect += CLEAR_TIME.get(tactic, 0.0)
        return effect

    def _round(self, event, weather, stage, boats):
        boat_class, distance = event[2:].split("_")
        special = DISCIPLINES.get(distance)
        capsize_mult = CONDITIONS[weather]
        for boat in boats:
            club = self.clubs[boat["cid"]]
            crew = boat["crew"]
            size = len(crew)
            t = ph.race_time([self.race_caps(a) for a in crew], boat_class,
                             special["distance"] if special else int(distance), event[0],
                             cohesion=boat["cohesion"], condition=weather)
            t /= 1 + BOATS_FACILITY * (club["facilities"]["boats"] - 1)
            rng = self.rng("race", self.season, self.turn, event, stage, boat["cid"], boat["number"])
            plan = boat.get("tactic", "steady")
            t *= 1 + self.tactic_effect(plan, distance, [b.get("tactic", "steady") for b in boats if b is not boat])
            boat["time"] = round(t * (1 + rng.gauss(0, BOAT_TIME_SD * TACTIC_NOISE.get(plan, 1.0))), 2)
            boat["tie"] = rng.random()           # seeded tie-break: equal times never favour a club
            boat["status"] = None
            boat["reached"] = stage
            if special:
                self._special_conditions(special["kind"], event, boat, size)
            wobble = max(0, 70 - sum(self.technique(a) for a in crew) / size) / 70
            if not special and rng.random() < 0.006 * capsize_mult * wobble * (1.0 if size == 1 else 0.4):
                boat["status"] = "capsized"
            elif event.endswith("200") and rng.random() < 0.004:
                boat["status"] = "disqualified (false start)"
            effort = {"K1_1000": 3.2, "K1_200": 1.6, "K1_MAR": 6.0, "K2_MAR": 5.5, "K1_WWS": 1.6,
                      "K1_WWC": 3.5}.get(event[2:], 2.4) * TACTIC_EFFORT.get(plan, 1.0)
            for a in crew:
                a["fatigue"] = clamp(a["fatigue"] + effort, 0, 100)
                self._add_load(a, RACE_TRIMP[event[2:]])        # racing is training load too
                a["race_trimp"] += RACE_TRIMP[event[2:]]
        return sorted(boats, key=lambda b: (b["status"] is not None, b["time"], b["tie"]))

    def _select_national_team(self, report, selection, weather):
        """In each selecting event, the first 2 finals boats inside the performance standard take the
        senior places; the first 2 all-junior boats inside the junior standard take the junior places."""
        factor = ph.CONDITION_FACTORS[weather]
        team =(self.national_teams[-1] if self.national_teams and self.national_teams[-1]["season"] == self.season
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
            elite = EVENTS[event][1][0 if event[0] == "M" else 1] * factor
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

    def _record_week(self):
        for club in self.clubs.values():
            logs = [a["load_log"] for a in club["athletes"] if a.get("load_log")]
            if logs:
                week = (sum(x["minutes"] for x in logs) / len(logs) / 60, sum(x["weekly_trimp"] for x in logs) / len(logs))
                club["recent_training"] = (club.get("recent_training", []) + [week])[-4:]

    def _diary(self, cid, report, points):
        """One line per meet for this club only: what it did before, and what came of it."""
        club = self.clubs[cid]
        boats = [x for lanes in report["events"].values() for x in lanes if x["club_id"] == cid]
        weeks = club.get("recent_training") or []
        hours = sum(w[0] for w in weeks) / len(weeks) if weeks else 0.0
        trimp = sum(w[1] for w in weeks) / len(weeks) if weeks else 0.0
        line = (f"S{report['season']}w{report['turn']} {report['name']}: {len(boats)} boats, "
                f"{sum(x['reached'] == 'final' for x in boats)} in finals, {points} pts; {len(weeks)} wk before: "
                f"{hours:.1f} h and {trimp:.0f} TRIMP per athlete a week; {sum(bool(a['injured']) for a in club['athletes'])} out")
        club["diary"] = (club.get("diary", []) + [line])[-DIARY_MEETS:]

    def _snapshot(self):
        self.history.append({"season": self.season, "turn": self.turn, "clubs": {
            cid: {"points": c["points"], "money": c["money"], "reputation": round(c["reputation"], 1)}
            for cid, c in self.clubs.items()}})

    def _grand_final_field(self, clean):
        """Only the qualified clubs' boats race the Grand Final."""
        dr.seed_playoff(self)
        for cid, club in self.clubs.items():
            if cid not in self.playoff["seeds"]:
                if any(clean[cid]["entries"].values()):
                    club["news"].append("Grand Final entries not raced: the club did not qualify.")
                clean[cid]["entries"] = {e: [] for e in ALL_EVENTS}

    def _advance(self):
        self.turn += 1
        if self.turn > TURNS_PER_SEASON:
            self._end_season()

    def _end_season(self):
        tie = self.rng("champion", self.season)
        keys = {cid: tie.random() for cid in sorted(self.clubs)}
        final = self.playoff if self.playoff and self.playoff["season"] == self.season else None
        if final and final["winner"]:
            champ = self.clubs[final["winner"]]
        else:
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
                else:
                    # A new school, university or work year. Original squad members draw the same
                    # timetable in every club (keyed by slot), so no club gets an easier one by luck.
                    a["life"] = self._life(self.rng("life", self.season, "template", slot), a["age"], self.season)

    def _junior(self, club, gender, slot):
        rng = self.rng("junior", self.season, club["id"], slot)
        scouting = (club["facilities"]["scouting"] - 1) * 3
        age = rng.choice([16, 16, 17])
        t = self._template(rng, age, gender, self.rng("junior-physio", self.season, club["id"], slot),
                           bonus=scouting)
        taken = {a["name"] for c in self.clubs.values() for a in c["athletes"]}
        a = self._athlete(t, gender, rng, taken)
        a["life"] = self._life(self.rng("life", self.season, club["id"], slot), a["age"], self.season)
        return a

    @staticmethod
    def _age(a):
        """A year older. Capacities follow on their own: adaptation.ceiling_at rises with maturation
        below 21 and falls above 30 (adaptation.AGEING), and the weekly update clamps to it."""
        a["age"] += 1

    def standings(self):
        return sorted(self.clubs.values(),
                      key=lambda c: (-c["points"], -c["titles"], -c["reputation"], c["name"]))
