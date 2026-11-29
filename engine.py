"""Kayak Club Manager: the referee. Deterministic for a given seed and decision log.

A sprint-kayak model: monthly turns, periodised training, heats/semi/final racing,
national team trials. It is a game model, not validated against real performance data.
"""
import math
import random

import training as tr

# turn: (month, training phase, meet name, meet type)
CALENDAR = {
    1: ("October", "winter", None, None),
    2: ("November", "winter", None, None),
    3: ("December", "winter", None, None),
    4: ("January", "winter", None, None),
    5: ("February", "winter", None, None),
    6: ("March", "spring", None, None),
    7: ("April", "spring", "National Team Trials", "trials"),
    8: ("May", "summer", "Spring Regatta", "regatta"),
    9: ("June", "summer", "Summer Sprint Regatta", "regatta"),
    10: ("July", "summer", "Inter-Club Regatta", "regatta"),
    11: ("August", "summer", "National Championships", "championships"),
    12: ("September", "off-season", None, None),
}
TURNS_PER_SEASON = len(CALENDAR)
MEET_TURNS = [t for t, c in CALENDAR.items() if c[2]]

SKILLS = ("sprint", "endurance", "technique", "strength")
PHASE_GAIN = {  # how well each skill responds at that time of year
    "winter": {"sprint": 0.7, "endurance": 1.25, "technique": 1.0, "strength": 1.3},
    "spring": {"sprint": 1.05, "endurance": 1.05, "technique": 1.15, "strength": 0.95},
    "summer": {"sprint": 1.25, "endurance": 0.85, "technique": 1.05, "strength": 0.75},
    "off-season": {"sprint": 0.75, "endurance": 0.85, "technique": 0.9, "strength": 0.85},
}
DETRAIN = {"sprint": 0.8, "endurance": 0.8, "technique": 0.2, "strength": 0.65}  # per month with no stimulus
GAIN_RATE = 1.15
INJURIES = ("shoulder strain", "lower back strain", "wrist tendonitis", "rib stress injury")
RACE_TRIMP = {"K1_1000": 16.0, "K4_500": 10.0, "K1_500": 10.0, "K2_500": 10.0, "K1_200": 6.0}  # per round
START_LOAD = 55.0           # starting daily-load fitness and fatigue
# Everyone starts with this simple week until their coach writes a better one.
DEFAULT_LIBRARY = {
    "steady": {"mode": "water", "warmup_min": 10, "cooldown_min": 5,
               "sets": [{"reps": 1, "work_min": 45, "rest_min": 0, "zone": 2}]},
    "drills": {"mode": "drills", "warmup_min": 10, "cooldown_min": 5,
               "sets": [{"reps": 6, "work_min": 5, "rest_min": 1, "zone": 1}]},
    "gym": {"mode": "gym", "warmup_min": 10, "cooldown_min": 5,
            "sets": [{"reps": 5, "work_min": 6, "rest_min": 3, "zone": 3}]},
}
DEFAULT_PLAN = {"week": ["gym", "steady", "rest", "drills", "gym", "steady", "rest"], "load": [1, 1, 1, 0.8]}
GENDERS = {"M": "Men's", "W": "Women's"}
# boat class: crew size, weights (sprint, endurance, technique, strength), elite time in seconds (men, women)
BOATS = {
    "K1_1000": (1, (0.10, 0.50, 0.25, 0.15), (207.0, 232.0)),
    "K4_500": (4, (0.25, 0.25, 0.35, 0.15), (79.5, 91.0)),
    "K1_500": (1, (0.25, 0.30, 0.25, 0.20), (97.0, 109.0)),
    "K2_500": (2, (0.25, 0.25, 0.35, 0.15), (88.0, 99.0)),
    "K1_200": (1, (0.45, 0.05, 0.20, 0.30), (34.5, 39.5)),
}
# Listed in race-day order: paddlers get more tired as the day goes on.
EVENTS = {f"{g}_{b}": spec for b, spec in BOATS.items() for g in GENDERS}
CONDITIONS = {  # time factor, extra skill weighting, capsize multiplier
    "flat calm": (1.000, {}, 0.3),
    "tailwind": (0.975, {"sprint": 0.08}, 0.6),
    "headwind": (1.040, {"strength": 0.10, "endurance": 0.05}, 1.0),
    "crosswind and chop": (1.022, {"technique": 0.15}, 3.0),
}
LANES = 9

POINTS = [12, 10, 8, 7, 5, 4, 3, 2, 1]
PRIZES = [500, 350, 250, 180, 130, 100, 70, 50, 30]
ENTRY_FEE = 30              # per seat per event
BOATS_PER_CLUB = 2          # boats one club may enter in each event
NATIONAL_PLACES = 2         # national team boats per event
NATIONAL_POINTS = 8
NATIONAL_GRANT = 900
MAX_EVENTS_PER_ATHLETE = 3

SQUAD_AGES = (16, 17, 18, 19, 20, 21, 23, 24, 26, 30)   # one such squad of men and one of women
FACILITIES = {"gym": "better strength and sprint training", "boats": "faster boats and paddles",
              "physio": "fewer injuries and illnesses, faster recovery",
              "coaching": "better technique, endurance and crew training",
              "scouting": "stronger youth academy juniors and more accurate talent reports"}
MAX_LEVEL = 5
MAX_UPGRADES_PER_TURN = 2
START_MONEY = 25000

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
        """clubs: list of (club_id, name). All clubs start with statistically identical squads."""
        self.seed = seed
        self.seasons = seasons
        self.season = 1
        self.turn = 1
        self.next_id = 1
        rng = self.rng("setup")
        templates = [(g, self._template(rng, age)) for g in GENDERS for age in SQUAD_AGES]
        self.clubs = {}
        for cid, name in clubs:
            taken, squad = set(), []
            for i, (gender, t) in enumerate(templates):
                squad.append(self._athlete(dict(t), gender, self.rng("name", cid, i), taken))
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

    # Every random draw has its own named stream, so one club's choices never shift another's luck.
    def rng(self, *key):
        return random.Random("|".join(str(k) for k in (self.seed,) + key))

    def _template(self, rng, age):
        base = 36 + min(age - 16, 9) * 2.3
        t = {"age": age}
        for s in SKILLS:
            t[s] = clamp(base + rng.gauss(0, 6), 20, 75)
        t["potential"] = clamp(max(t[s] for s in SKILLS) + rng.uniform(6, 36) - max(0, age - 22) * 2, 40, 97)
        t["fragility"] = rng.uniform(0.6, 1.5)
        return t

    def _athlete(self, t, gender, rng, taken):
        t["id"] = f"A{self.next_id}"
        self.next_id += 1
        name = f"{rng.choice(FIRST[gender])} {rng.choice(LAST)}"
        while name in taken:
            name = f"{rng.choice(FIRST[gender])} {rng.choice(LAST)}"
        taken.add(name)
        t.update(name=name, gender=gender, fatigue=18.0, morale=70.0, injured=0, national=False,
                 ctl=START_LOAD, atl=START_LOAD, weeks=[START_LOAD * 7] * 3, load_log=None)
        return t

    @staticmethod
    def overall(a):
        return sum(a[s] for s in SKILLS) / len(SKILLS)

    # ---------------------------------------------------------------- what a club can see
    def scouted_potential(self, club, a):
        """Potential is hidden; better scouting narrows the reported range."""
        width = 30 - club["facilities"]["scouting"] * 5
        offset = self.rng("scout", club["id"], a["id"]).uniform(0, width)
        lo = clamp(a["potential"] - offset, 20, 99)
        return [round(lo), round(clamp(lo + width, 20, 99))]

    def _view_athlete(self, club, a):
        return {"id": a["id"], "name": a["name"], "gender": a["gender"], "age": a["age"],
                **{s: round(a[s], 1) for s in SKILLS}, "potential_range": self.scouted_potential(club, a),
                "fatigue": round(a["fatigue"]), "morale": round(a["morale"]),
                "unavailable_turns": a["injured"], "in_national_team": a["national"],
                "fitness_ctl": round(a["ctl"]), "fatigue_atl": round(a["atl"]), "form_tsb": round(a["ctl"] - a["atl"]),
                "load_tolerance_per_day": round(tr.tolerance(a["age"], club["facilities"]["physio"])),
                "last_block": a["load_log"]}

    @staticmethod
    def _plan_view(club, aid):
        plan = club["plans"].get(aid)
        if not plan:
            return "default"
        return {"week": ["+".join(day) or "rest" for day in plan["week"]], "load": plan["load"]}

    def conditions(self):
        return self.rng("weather", self.season, self.turn).choice(list(CONDITIONS))

    def forecast(self):
        """Right about 70% of the time."""
        rng = self.rng("forecast", self.season, self.turn)
        return self.conditions() if rng.random() < 0.7 else rng.choice(list(CONDITIONS))

    def sponsor_income(self, club):
        return int(2500 + club["reputation"] * 80)

    def running_costs(self, club):
        return 600 + 90 * len(club["athletes"]) + sum(300 * (l - 1) for l in club["facilities"].values())

    def observation(self, cid):
        """Everything one club is allowed to know."""
        club = self.clubs[cid]
        month, phase, meet, kind = CALENDAR[self.turn]
        table = sorted(self.clubs.values(), key=lambda c: (-c["points"], c["name"]))
        last = None
        if self.results:
            r = self.results[-1]
            last = {"name": r["name"], "season": r["season"], "conditions": r["conditions"],
                    "finals": {e: [[x["place"], x["club"], x["crew"], x["time"]] for x in lanes[:LANES]]
                               for e, lanes in r["events"].items()}}
        upcoming = next((t for t in MEET_TURNS if t >= self.turn), None)
        return {
            "season": self.season, "of_seasons": self.seasons, "turn": self.turn,
            "turns_per_season": TURNS_PER_SEASON, "month": month, "training_phase": phase,
            "meet_this_turn": {"name": meet, "type": kind, "weather_forecast": self.forecast()} if meet else None,
            "next_meet": {"turn": upcoming, "name": CALENDAR[upcoming][2]} if upcoming else None,
            "your_club": {
                "name": club["name"], "money": club["money"], "reputation": round(club["reputation"], 1),
                "sponsor_and_membership_income_per_turn": self.sponsor_income(club),
                "running_costs_per_turn": self.running_costs(club),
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
            "national_team": self.national_teams[-1] if self.national_teams else None,
            "last_meet": last,
        }

    # ---------------------------------------------------------------- one turn
    def step(self, decisions):
        """decisions: {club_id: decision dict}. All clubs act simultaneously."""
        assert not self.finished
        for c in self.clubs.values():
            c["news"] = []
        clean = {cid: self._sanitise(decisions.get(cid) or {}) for cid in self.clubs}
        self._upgrades(clean)
        self._training(clean)
        kind = CALENDAR[self.turn][3]
        if kind:
            entries = {cid: self._entries(self.clubs[cid], clean[cid]) for cid in self.clubs}
            self._meet(entries)
        self._finances()
        self._snapshot()
        self._advance()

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
            for f in clean[cid]["upgrades"]:
                if f not in FACILITIES:
                    club["news"].append(f"Unknown facility '{f}'.")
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
            name = str(name).strip()[:30]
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
        phase = CALENDAR[self.turn][1]
        for cid, club in self.clubs.items():
            fac = club["facilities"]
            self._programme(club, clean[cid])
            default, _ = tr.clean_plan(DEFAULT_PLAN, club["library"])
            for a in club["athletes"]:
                rng = self.rng("train", self.season, self.turn, cid, a["id"])
                plan = club["plans"].get(a["id"]) or default
                if a["injured"]:
                    plan = {"week": [[]] * 7, "load": [1, 1, 1, 1]}
                block = tr.simulate_block(plan, club["library"], a["gender"], a["ctl"], a["atl"], a["weeks"],
                                          atl_days=tr.ATL_DAYS - 0.25 * (fac["physio"] - 1))
                a["ctl"], a["atl"], a["weeks"] = block["ctl"], block["atl"], block["history"]
                tol = tr.tolerance(a["age"], fac["physio"])
                a["fatigue"] = tr.fatigue_index(a["ctl"], a["atl"], tol)
                a["load_log"] = {"weekly_trimp": [round(w) for w in block["weekly_trimp"]],
                                 "peak_week_vs_prior_3": round(block["peak_ratio"], 2),
                                 "monotony": round(block["monotony"], 1)}
                self._adapt(a, block, phase, fac, tol)
                if a["injured"]:
                    a["injured"] -= 1
                    a["morale"] = clamp(a["morale"] - 3, 0, 100)
                    continue
                guard = 1.12 - 0.12 * fac["physio"]
                illness = 0.0
                if phase == "winter" or block["monotony"] > 2.0:
                    illness = 0.012 * (1 + max(0.0, block["monotony"] - 2.0)) * (1 + a["fatigue"] / 50) * guard
                if rng.random() < tr.injury_risk(block, tol, a["fragility"], fac["physio"]):
                    a["injured"] = max(1, rng.randint(1, 4) - (fac["physio"] >= 3))
                    club["news"].append(f"{a['name']}: {rng.choice(INJURIES)}, out for {a['injured']} month(s).")
                elif rng.random() < illness:
                    a["injured"] = 1
                    club["news"].append(f"{a['name']} is ill and will miss next month.")
                if a["fatigue"] > 65:
                    a["morale"] = clamp(a["morale"] - 5, 0, 100)
                elif block["monotony"] > 2.5:
                    a["morale"] = clamp(a["morale"] - 2, 0, 100)
                else:
                    a["morale"] = clamp(a["morale"] + (65 - a["morale"]) * 0.1, 0, 100)

    @staticmethod
    def _adapt(a, block, phase, fac, tol):
        """Skill gains from the work done, with diminishing returns; unused skills fade."""
        youth = clamp(1.6 - (a["age"] - 16) * 0.085, 0.2, 1.6)
        freshness = clamp(1.2 - a["fatigue"] / 120, 0.4, 1.1)
        overload = 1 / (1 + 2.5 * max(0.0, block["mean_daily"] / tol - 1.1))
        camp = 1.08 if a["national"] else 1.0
        for skill in SKILLS:
            dose = block["stimulus"][skill] / tr.DOSE[skill]
            facility = fac["gym"] if skill in ("strength", "sprint") else fac["coaching"]
            room = clamp((a["potential"] - a[skill]) / 30, 0.04, 1.0)
            gain = (GAIN_RATE * 1.7 * (1 - math.exp(-dose)) * (0.82 + 0.18 * facility) * PHASE_GAIN[phase][skill]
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
                elif any(by_id[i]["injured"] for i in crew):
                    problem = "includes an injured or ill athlete"
                elif any(used.get(i, 0) >= MAX_EVENTS_PER_ATHLETE for i in crew):
                    problem = f"puts an athlete in more than {MAX_EVENTS_PER_ATHLETE} events"
                if problem:
                    club["news"].append(f"{event} boat {number + 1} rejected: {problem}.")
                    continue
                for i in crew:
                    used[i] = used.get(i, 0) + 1
                valid.setdefault(event, []).append(crew)
        return valid

    # ---------------------------------------------------------------- racing
    def _meet(self, entries):
        _, _, name, kind = CALENDAR[self.turn]
        weather = self.conditions()
        weight = 2 if kind == "championships" else 1
        report = {"season": self.season, "turn": self.turn, "name": name, "type": kind,
                  "conditions": weather, "points_multiplier": weight, "events": {}}
        earned = {cid: 0 for cid in self.clubs}
        raced = set()
        for event, (size, *_) in EVENTS.items():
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
                if kind != "trials" and finished and place <= len(POINTS):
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
                              "time": boat["time"] if finished else None, "status": boat["status"],
                              "reached": boat["reached"], "points": pts})
            report["events"][event] = lanes
        if kind == "trials":
            self._select_national_team(report)
        else:
            # Reputation moves on how a club did compared with an equal share of the day's points.
            share = sum(earned.values()) / len(self.clubs)
            for cid, club in self.clubs.items():
                club["reputation"] = clamp(club["reputation"] + (earned[cid] - share) * 0.06, 0, 100)
            for club in self.clubs.values():
                for a in club["athletes"]:
                    if a["id"] not in raced and not a["injured"]:
                        a["morale"] = clamp(a["morale"] - 3, 0, 100)
        self.results.append(report)

    def _race_event(self, event, weather, field):
        """Straight final if the boats fit the lanes, otherwise two heats, a semi-final and a final."""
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
            return (b["status"] is not None, b["time"] or 0)

        return final + sorted((b for b in semi if b not in through), key=order) + sorted(out, key=order)

    def _round(self, event, weather, stage, boats):
        _, weights, elite = EVENTS[event]
        factor, extra, capsize_mult = CONDITIONS[weather]
        mix = {s: w + extra.get(s, 0) for s, w in zip(SKILLS, weights)}
        total = sum(mix.values())
        base_time = elite[0 if event[0] == "M" else 1]
        for boat in boats:
            club = self.clubs[boat["cid"]]
            crew = boat["crew"]
            size = len(crew)
            score = 0
            for a in crew:
                day = self.rng("dayform", self.season, self.turn, a["id"]).gauss(0, 1.3)
                skill = sum(a[s] * mix[s] for s in SKILLS) / total + day
                fitness = 1 + 0.0006 * (clamp(a["ctl"], 20, 130) - 65)
                form = 1 + 0.0011 * clamp(a["ctl"] - a["atl"], -30, 25)
                tired = 1 - max(0.0, a["fatigue"] - 18) / 450
                score += skill * fitness * form * tired * (0.93 + a["morale"] / 1000)
            score /= size
            if size > 1:
                score *= 0.94 + 0.09 * boat["cohesion"] / 100
            score *= 1 + 0.01 * (club["facilities"]["boats"] - 1)
            rng = self.rng("race", self.season, self.turn, event, stage, boat["cid"], boat["number"])
            score += rng.gauss(0, 1.6)
            boat["time"] = round(base_time * factor * (1 + (98 - score) * 0.0042), 2)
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
                # Racing is training load too.
                a["atl"] += RACE_TRIMP[event[2:]] * (1 - math.exp(-1 / tr.ATL_DAYS))
                a["ctl"] += RACE_TRIMP[event[2:]] * (1 - math.exp(-1 / tr.CTL_DAYS))
        return sorted(boats, key=lambda b: (b["status"] is not None, b["time"]))

    def _select_national_team(self, report):
        """The first two boats in each trials final take that event's national team places."""
        for club in self.clubs.values():
            for a in club["athletes"]:
                a["national"] = False
        team = {"season": self.season, "events": {}}
        for event, lanes in report["events"].items():
            places = []
            for lane in [x for x in lanes if x["status"] is None and x["reached"] == "final"][:NATIONAL_PLACES]:
                club = self.clubs[lane["club_id"]]
                club["points"] += NATIONAL_POINTS
                club["season_points"] += NATIONAL_POINTS
                club["money"] += NATIONAL_GRANT
                club["reputation"] = clamp(club["reputation"] + 0.8, 0, 100)
                club["national_places"] += 1
                lane["points"] = NATIONAL_POINTS
                for a in club["athletes"]:
                    if a["id"] in lane["crew_ids"]:
                        a["national"] = True
                        a["morale"] = clamp(a["morale"] + 8, 0, 100)
                club["news"].append(f"National team place won in {event}: {', '.join(lane['crew'])}.")
                places.append({"club": club["name"], "club_id": club["id"], "crew": lane["crew"]})
            team["events"][event] = places
        self.national_teams.append(team)

    # ---------------------------------------------------------------- calendar
    def _finances(self):
        for club in self.clubs.values():
            club["money"] += self.sponsor_income(club) - self.running_costs(club)
            if club["money"] < 0:
                for a in club["athletes"]:
                    a["morale"] = clamp(a["morale"] - 10, 0, 100)
                club["reputation"] = clamp(club["reputation"] - 2, 0, 100)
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
        champ = max(self.clubs.values(), key=lambda c: (c["season_points"], c["reputation"]))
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
                    club["news"].append(f"{a['name']} retired. {junior['name']} joins from the youth academy.")

    def _junior(self, club, gender, slot):
        rng = self.rng("junior", self.season, club["id"], slot)
        t = self._template(rng, rng.choice([16, 16, 17]))
        t["potential"] = clamp(t["potential"] + (club["facilities"]["scouting"] - 1) * 3, 40, 97)
        return self._athlete(t, gender, rng, {a["name"] for a in club["athletes"]})

    @staticmethod
    def _age(a):
        a["age"] += 1
        a["injured"] = max(0, a["injured"] - 1)
        if a["age"] >= 30:
            loss = (a["age"] - 29) * 0.8
            for skill, scale in (("sprint", 1.4), ("strength", 1.0), ("endurance", 0.6)):
                a[skill] = clamp(a[skill] - loss * scale, 10, 99)

    def standings(self):
        return sorted(self.clubs.values(),
                      key=lambda c: (-c["points"], -c["titles"], -c["reputation"], c["name"]))
