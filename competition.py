"""British sprint-kayak competition structure (realism plan item F / Phase 5). Standard library only.

Every constant is labelled: OFFICIAL (a rule from a source below), DERIVED (a date pattern read from
real calendars) or GAME (a game assumption). Sources and the full reasoning are in docs/competition.md.

  ICF  = ICF Canoe Sprint Competition Rules 2025 (in force 1 Jan 2025)
         https://www.canoeicf.com/sites/default/files/2025_icf_canoe_sprint_competition_rules_final.pdf
  YB25 = Paddle UK Canoe Racing Year Book 2025 (sprint handbook, competition rules, T&Cs)
         https://canoeingresults.com/wp-content/uploads/2026/05/2025-Canoe-Racing-Year-Book.pdf
  SEN25 / U23_25 / JUN25 = Paddle UK Canoe Sprint 2025 Senior / U23 / Junior Selection Policies (16 Dec 2024)
  DRAFT26 = Paddle UK 2026 DRAFT Canoe Sprint U23 & Junior Selection Policy (consultation, Sep 2025)

Public API (what the engine calls):
  build_calendar(season_year)            -> list of 52 week dicts
  progression(n_boats, lanes=9)          -> the ICF round plan for one event
  run_progression(boats, race_fn, rng)   -> races every round, returns rounds, rest gaps and a full ranking
  category_for(age, sex, date)           -> Category (domestic age group, selection category, masters band)
  select_team(results, policy)           -> selected crews per (category, event)
  game_points(place, multiplier), macgregor_points(place, n_crews), macgregor_club_scores(...)
"""
import datetime as _dt
import inspect
import math
import random
from collections import namedtuple

# ============================================================================ calendar
# GAME: training phase by month, copied from engine.MONTHS (the old engine's mapping is the default).
PHASE_BY_MONTH = {
    "October": "winter", "November": "winter", "December": "winter", "January": "winter",
    "February": "winter", "March": "spring", "April": "summer", "May": "summer", "June": "summer",
    "July": "summer", "August": "summer", "September": "off-season",
}
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")
WEEKS_PER_SEASON = 52
SATURDAY, SUNDAY = 5, 6

# The game's boat classes (engine.BOATS keys). Real national regattas also race K2/K4 1000 m and C boats.
GAME_EVENTS = ("K1_200", "K1_500", "K1_1000", "K2_500", "K4_500")
K1_EVENTS = ("K1_200", "K1_500", "K1_1000")
CREW_EVENTS = ("K2_500", "K4_500")
GAME_CATEGORIES = ("U18", "U23", "Senior")     # the categories the game's squads (age 16+) race in

# Points multipliers by meet type (GAME). Trials and time trials score no club points.
POINTS_MULTIPLIER = {"regatta": 1, "national_championships": 2, "trials": 0, "time_trial": 0}


def _nth_weekday(year, month, weekday, n):
    """n-th (1-based) weekday of a month; n = -1 means the last one."""
    if n > 0:
        d = _dt.date(year, month, 1)
        d += _dt.timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
        return d
    nxt = _dt.date(year + (month == 12), month % 12 + 1, 1)
    d = nxt - _dt.timedelta(days=1)
    return d - _dt.timedelta(days=(d.weekday() - weekday) % 7)


def _meet(name, kind, year, month, weekday, n, days, events, represents, assumption, programme=None,
          categories=GAME_CATEGORIES, distances=None, scoring=None, rounds=None):
    first = _nth_weekday(year, month, weekday, n)
    dates = [first + _dt.timedelta(days=i) for i in range(days)]
    if programme is None:
        programme = {d + 1: list(events) for d in range(days)} if kind == "trials" else \
            {1: list(events)} if days == 1 else \
            {1: [e for e in events if e in K1_EVENTS], 2: [e for e in events if e not in K1_EVENTS]}
    return {
        "name": name, "type": kind, "days": days, "dates": [d.isoformat() for d in dates],
        "categories": list(categories), "events": list(events),
        "distances_m": sorted({int(e.split("_")[1]) for e in events}) if distances is None else distances,
        "programme": programme,             # race day (1 or 2) -> events raced that day
        "rounds": rounds,                   # trials: number of selection rounds (one per day)
        "points_multiplier": POINTS_MULTIPLIER[kind],
        "scoring": scoring or ("none" if POINTS_MULTIPLIER[kind] == 0 else "game"),
        "represents": represents,           # which real event(s) this meet stands for
        "assumption": assumption,           # what about its date/format is guessed (None = verified pattern)
        "_first_date": first,
    }


def _meets(season_year):
    """The season's meets (8). Winter = Oct-Mar of season_year/season_year+1; racing = Apr-Sep of season_year+1."""
    y0, y1 = season_year, season_year + 1
    tt = ("K1_1000",)
    tt_note = ("GAME: real winter time-trial distances (often long, e.g. 2-5 km) were not verified; raced here "
               "as a K1 1000 m time trial, all categories, single day; Saturday date assumed.")
    return [
        _meet("Winter Time Trial 1", "time_trial", y0, 11, SATURDAY, 2, 1, tt,
              "Club/regional winter time-trial series (e.g. Paddle Scotland Linlithgow Winter Time Trials) "
              "and the Paddle UK JDS Winter Series at Holme Pierrepont", tt_note),
        _meet("Winter Time Trial 2", "time_trial", y1, 1, SATURDAY, -1, 1, tt,
              "Paddle UK JDS Winter Series event 3, Holme Pierrepont, Sat 31 Jan 2026", tt_note),
        _meet("Winter Time Trial 3", "time_trial", y1, 3, SATURDAY, 2, 1, tt,
              "Linlithgow Winter Time Trial #5 (19 Mar 2023, 'last chance to see how your winter training is going')",
              tt_note),
        _meet("Paddle UK Selection Regatta", "trials", y1, 4, SATURDAY, 2, 2, GAME_EVENTS,
              "Paddle UK National Regatta with Senior, U23 and Junior selection, Holme Pierrepont "
              "(12-13 Apr 2025; 11-12 Apr 2026): 2nd weekend of April",
              "GAME: all five events raced twice (round 1 Sat, round 2 Sun). Real 2025: singles only in April "
              "(crews later, by panel/May regatta).", rounds=2),
        _meet("British National Sprint Regatta", "regatta", y1, 5, SATURDAY, -1, 2, GAME_EVENTS,
              "Open & British Masters National Sprint Championships (31 May-1 Jun 2025) / British National "
              "Sprint Regatta (30-31 May 2026): last weekend of May; real junior/U23 crew selection and the "
              "2026-draft K1 race-off happen here", None),
        _meet("Regional Sprint Regatta", "regatta", y1, 6, SUNDAY, 2, 1, GAME_EVENTS,
              "Club-hosted regional regattas (Year Book invites clubs to host them; e.g. Worcester regional "
              "sprint regatta, Sun 11 June)",
              "DERIVED/GAME: one representative regional regatta on the 2nd Sunday of June; real ones vary and "
              "race mixed ability bands over non-standard distances (e.g. 300 m, 800 m)."),
        _meet("British National Championships", "national_championships", y1, 7, SATURDAY, 2, 2, GAME_EVENTS,
              "Open & British National Sprint Championships, Holme Pierrepont (12-13 Jul 2025): 2nd weekend of July",
              "In 2026 the July weekend (4-5 Jul) held the Inter-Club MacGregor instead; the 2025 pattern is used."),
        _meet("Inter-Club MacGregor Paddle Challenge", "regatta", y1, 9, SATURDAY, 1, 2, GAME_EVENTS,
              "Inter-Club MacGregor Paddle Challenge, Holme Pierrepont (5-7 Sep 2025): 1st weekend of September",
              "Scored with the real MacGregor club points (macgregor_points); 2026 held it on 4-5 Jul.",
              scoring="macgregor"),
    ]


def season_start(season_year):
    """Monday of week 1: the Monday whose week (Mon-Sun) has its Thursday in October (ISO-style first week)."""
    oct1 = _dt.date(season_year, 10, 1)
    thursday = oct1 + _dt.timedelta(days=(3 - oct1.weekday()) % 7)
    return thursday - _dt.timedelta(days=3)


def build_calendar(season_year):
    """52 weeks from the first week of October of season_year.

    Each week: {"week": 1-52, "start": ISO date of its Monday, "month": month holding its Thursday
    (same rule as engine.build_calendar), "phase": training phase, "events": [meet dicts]}.
    A real year has 52 or 53 weeks; a 53rd week (if any) falls between seasons and is not simulated.
    """
    start = season_start(season_year)
    weeks = []
    for w in range(1, WEEKS_PER_SEASON + 1):
        monday = start + _dt.timedelta(weeks=w - 1)
        month = MONTH_NAMES[(monday + _dt.timedelta(days=3)).month - 1]
        weeks.append({"week": w, "start": monday.isoformat(), "month": month,
                      "phase": PHASE_BY_MONTH[month], "events": []})
    for meet in _meets(season_year):
        w = (meet.pop("_first_date") - start).days // 7 + 1
        if not 1 <= w <= WEEKS_PER_SEASON:
            raise ValueError(f"{meet['name']} falls outside the season")
        meet["week"] = w
        weeks[w - 1]["events"].append(meet)
    return weeks


def meet_weeks(calendar):
    """{week: [meet, ...]} for weeks with meets."""
    return {wk["week"]: wk["events"] for wk in calendar if wk["events"]}


# ============================================================================ ICF progression
LANES = 9                    # OFFICIAL: ICF 8.2.3 "up to nine (9) lanes"
ICF_MIN_BOATS = 3            # OFFICIAL: ICF 5.1.1 at least three boats must be entered for a race to be held
MIN_GAP_MIN = 30             # OFFICIAL: ICF ch. 13 "Races and intervals": 500/1000 m rounds >= 30 min apart
MAX_BOATS = 72               # the published 9-lane systems end at 72 boats (system G)

# OFFICIAL: ICF Appendix 1, 9-lane systems. A destination spec is a list of (place, count) taken in order;
# count None = every (remaining) boat with that place, a number = that many best-by-time ("BT") boats.
def _places(lo, hi):
    return [(p, None) for p in range(lo, hi + 1)]


_SEMI_ABC = {"A": _places(1, 3), "B": _places(4, 6), "C": _places(7, 9)}
_SEMI_FG = {"A": [(1, None), (2, None), (3, 1)], "B": [(3, None), (4, None), (5, 2)],
            "C": [(5, None), (6, None), (7, 3)]}
SYSTEMS = {
    # name: (min boats, max boats, heats, heat rules, semis, semi rules)
    "A": (10, 18, 2, {"final A": _places(1, 3), "semi": _places(4, 7) + [(8, 1)]}, 1, {"A": _places(1, 3)}),
    "B": (19, 27, 3, {"final A": [(1, None)], "semi": _places(2, 7)}, 2,
          {"A": _places(1, 3), "B": _places(4, 7) + [(8, 1)]}),
    "C": (28, 36, 4, {"semi": _places(1, 6) + [(7, 3)]}, 3, {"A": _places(1, 3), "B": _places(4, 6)}),
    "D": (37, 45, 5, {"semi": _places(1, 5) + [(6, 2)]}, 3, _SEMI_ABC),
    "E": (46, 54, 6, {"semi": _places(1, 4) + [(5, 3)]}, 3, _SEMI_ABC),
    "F": (55, 63, 7, {"semi": _places(1, 5) + [(6, 1)]}, 4, _SEMI_FG),
    "G": (64, 72, 8, {"semi": _places(1, 4) + [(5, 4)]}, 4, _SEMI_FG),
}

# GAME: default timetable for one event (minutes from the first heat's start). Each value respects the
# ICF 30-minute minimum. Races within one round go off RACE_SPACING_MIN apart. Use FINALS_NEXT_DAY for a
# two-day meet with finals on day 2.
RACE_SPACING_MIN = 6
DEFAULT_SCHEDULE = {"heat": 0, "semi": 120, "final": 240}
FINALS_NEXT_DAY = {"heat": 0, "semi": 120, "final": 24 * 60}


def _split(n, k):
    """Sizes of k races holding n boats, as equal as possible (ICF 5.1.3: at most one boat difference)."""
    return [n // k + (1 if i < n % k else 0) for i in range(k)]


def progression(n_boats, lanes=LANES):
    """The ICF 9-lane round structure for n boats.

    Returns {"n", "system", "heats": [sizes], "heat_rules", "semis": [sizes or None], "semi_rules",
    "finals": ["A", ...], "held": n >= ICF_MIN_BOATS}. Semi sizes are maxima: DNFs can shrink them.
    """
    if lanes != LANES:
        raise NotImplementedError("only the ICF 9-lane systems are implemented (Appendix 2 covers 8 lanes)")
    if n_boats < 1:
        raise ValueError("need at least one boat")
    plan = {"n": n_boats, "held": n_boats >= ICF_MIN_BOATS}
    if n_boats <= lanes:   # OFFICIAL 5.1.1: heats only when entries exceed the lanes
        plan.update(system="straight final", heats=[], heat_rules={}, semis=[], semi_rules={}, finals=["A"])
        return plan
    for name, (lo, hi, heats, heat_rules, semis, semi_rules) in SYSTEMS.items():
        if lo <= n_boats <= hi:
            heat_sizes = _split(n_boats, heats)
            to_semi = sum(_count_spec(heat_rules.get("semi", []), heat_sizes))
            semi_sizes = _split(to_semi, semis)
            finals = sorted(semi_rules)       # B final only above 18 boats, C only above 36 (5.1.4)
            plan.update(system=name, heats=heat_sizes, heat_rules=heat_rules, semis=semi_sizes,
                        semi_rules=semi_rules, finals=finals)
            return plan
    raise ValueError(f"{n_boats} boats: the ICF 9-lane systems stop at {MAX_BOATS}")


def _count_spec(spec, sizes):
    """How many boats a destination spec takes from races of these sizes (all finishing)."""
    taken = []
    for place, count in spec:
        have = sum(1 for s in sizes if s >= place)
        already = sum(t for (p, _), t in zip(spec, taken) if p == place)
        taken.append(have - already if count is None else min(count, have - already))
    return taken


def _normalise(result, entered):
    """race_fn output -> [(boat, time_or_None)] in finishing order. Items: boat or (boat, time); an item is
    read as a pair only if its first element is one of the entered boats (so tuple-valued boats work)."""
    ids = {id(b) for b in entered}
    out = []
    for x in result:
        if isinstance(x, tuple) and len(x) == 2 and id(x[0]) in ids and id(x) not in ids:
            out.append((x[0], x[1]))
        else:
            out.append((x, 0.0))
    return out


def run_progression(boats, race_fn, rng=None, schedule=None, min_boats=1, distance_m=None):
    """Race one event through heats, semi-finals and finals.

    boats: any objects (crews). race_fn(round_name, boats) -> those boats in finishing order; items may be
    (boat, time_s) pairs, with time None for a non-finisher (capsize/DSQ), which cannot qualify. If race_fn
    takes a third argument it also gets rest_min: for each boat, minutes since the START of its previous race
    (None for its first race); subtract the race's own duration to get recovery time (for partial W' recovery).
    rng: random.Random for the heat draw (ICF 5.1.2 draw by lot) and ties without times.
    schedule: start minute of each stage (default DEFAULT_SCHEDULE); every gap must be >= MIN_GAP_MIN for
    500/1000 m (checked when distance_m is given or unknown). min_boats: GAME default 1 (the ICF needs 3).

    Returns {"plan", "rounds": [{"name", "stage", "start_min", "boats", "result", "rest_min"}],
             "ranking": [{"rank", "boat", "reached", "time"}]}  (every boat exactly once).
    """
    rng = rng or random.Random(0)
    schedule = dict(DEFAULT_SCHEDULE if schedule is None else schedule)
    if distance_m is None or distance_m >= 500:
        gaps = [schedule["semi"] - schedule["heat"], schedule["final"] - schedule["semi"]]
        if min(gaps) < MIN_GAP_MIN:
            raise ValueError(f"ICF: 500/1000 m rounds must be at least {MIN_GAP_MIN} min apart")
    n = len(boats)
    if n == 0:
        return {"plan": None, "rounds": [], "ranking": []}
    plan = progression(n)
    pass_rest = len(inspect.signature(race_fn).parameters) >= 3
    last_start = {}
    rounds = []
    if n < min_boats:
        return {"plan": plan, "rounds": [], "ranking": [
            {"rank": None, "boat": b, "reached": "not held", "time": None} for b in boats]}

    def race(name, stage, idxs, slot):
        start = schedule[stage] + slot * RACE_SPACING_MIN
        rest = [None if i not in last_start else start - last_start[i] for i in idxs]
        crews = [boats[i] for i in idxs]
        out = race_fn(name, crews, rest) if pass_rest else race_fn(name, crews)
        pos = {id(b): i for i, b in zip(idxs, crews)}
        res = [(pos[id(b)], t) for b, t in _normalise(out, crews)]
        res = [e for e in res if e[1] is not None] + [e for e in res if e[1] is None]   # non-finishers last
        if sorted(i for i, _ in res) != sorted(idxs):
            raise ValueError(f"race_fn result for {name} must contain each entered boat exactly once")
        for i in idxs:
            last_start[i] = start
        rounds.append({"name": name, "stage": stage, "start_min": start, "boats": crews,
                       "result": [(boats[i], t) for i, t in res], "rest_min": rest})
        return res

    ranking_blocks = []          # lists of (idx, time, reached), in final ranking order
    if plan["system"] == "straight final":
        res = race("final A", "final", list(range(n)), 0)
        ranking_blocks.append([(i, t, "final A") for i, t in res])
        return _finish(plan, rounds, ranking_blocks, boats)

    draw = list(range(n))
    rng.shuffle(draw)
    heats, start = [], 0
    for size in plan["heats"]:
        heats.append(draw[start:start + size])
        start += size
    heat_res = [race(f"heat {h + 1}", "heat", idxs, h) for h, idxs in enumerate(heats)]
    dest_heat = _apply(plan["heat_rules"], heat_res, rng)
    direct_a = dest_heat.get("final A", [])
    to_semi = dest_heat.get("semi", [])
    semis = [[] for _ in plan["semis"]]
    # GAME: semi lanes/allocation by serpentine over (heat place, time); ICF uses fixed allocation tables.
    order = sorted(to_semi, key=lambda e: (e[1], e[2]))
    for k, e in enumerate(order):
        lap, pos = divmod(k, len(semis))
        semis[pos if lap % 2 == 0 else len(semis) - 1 - pos].append(e[0])
    semi_res = [race(f"semi-final {s + 1}" if len(semis) > 1 else "semi-final", "semi", idxs, s)
                for s, idxs in enumerate(semis) if idxs]
    dest_semi = _apply(plan["semi_rules"], semi_res, rng)
    finals = {"A": [e[0] for e in direct_a]}
    for f in plan["finals"]:
        finals.setdefault(f, []).extend(e[0] for e in dest_semi.get(f, []))
    final_res = {}
    for slot, f in enumerate(sorted(finals, reverse=True)):     # C, then B, then A (A last)
        if finals[f]:
            final_res[f] = race(f"final {f}", "final", finals[f], slot)
    for f in sorted(final_res):
        ranking_blocks.append([(i, t, f"final {f}") for i, t in final_res[f]])
    # OFFICIAL 10.6.6: eliminated boats ranked by time in the last completed phase (semi, then heat).
    placed = {i for block in ranking_blocks for i, _, _ in block}
    semi_out = [(i, t) for res in semi_res for i, t in res if i not in placed]
    ranking_blocks.append([(i, t, "semi-final") for i, t in _by_time(semi_out, rng)])
    placed |= {i for i, _ in semi_out}
    heat_out = [(i, t) for res in heat_res for i, t in res if i not in placed]
    ranking_blocks.append([(i, t, "heat") for i, t in _by_time(heat_out, rng)])
    return _finish(plan, rounds, ranking_blocks, boats)


def _by_time(entries, rng):
    """Finishers by time (ties by a seeded draw), then non-finishers."""
    keyed = [(t is None, t or 0.0, rng.random(), i, t) for i, t in entries]
    return [(i, t) for *_, i, t in sorted(keyed)]


def _apply(rules, results, rng):
    """Apply destination specs to race results. Returns {destination: [(idx, place, time)]}."""
    by_place = {}
    for res in results:
        for place, (i, t) in enumerate(res, 1):
            if t is not None:                       # non-finishers never qualify
                by_place.setdefault(place, []).append((i, place, t))
    for lst in by_place.values():
        lst.sort(key=lambda e: (e[2], rng.random()))   # "BT": best by time
    used, out = set(), {}
    for dest, spec in rules.items():
        for place, count in spec:
            pool = [e for e in by_place.get(place, []) if e[0] not in used]
            take = pool if count is None else pool[:count]
            out.setdefault(dest, []).extend(take)
            used.update(e[0] for e in take)
    return out


def _finish(plan, rounds, blocks, boats):
    ranking, rank = [], 1
    for block in blocks:
        for i, t, reached in block:
            ranking.append({"rank": rank, "boat": boats[i], "reached": reached, "time": t})
            rank += 1
    return {"plan": plan, "rounds": rounds, "ranking": ranking}


# ============================================================================ age categories
# OFFICIAL (YB25 T&Cs s.7): domestic categories by birth year, i.e. by the age reached on 31 December of the
# competition (calendar) year. 2025: U14 born 2011+, U16 2009-10, U18 2007-08, Senior 2001 or earlier,
# Over 34 born 1981-90, Over 44 1971-80, Over 54 1961-70, Over 64 1960 or earlier.
# The Year Book prints U23 as born 2002-2004, which leaves 19-20-year-olds (born 2005-06) without a category;
# this is treated as a misprint and U23 = racing age 19-23, matching ICF 1.4.6 and SEN25/U23_25 s.4 (last U23
# year = year of 23rd birthday). Mini Sprint (U12): under 12 on 1 January of the year (YB25).
# International: first eligible year = year of 15th birthday (ICF 1.4.1); Junior up to the year of the 18th
# birthday (ICF 1.4.4); U23 up to the year of the 23rd (ICF 1.4.6).
DOMESTIC_BANDS = ((14, "U14"), (16, "U16"), (18, "U18"), (23, "U23"))
MASTERS_BANDS = ((65, "O64"), (55, "O54"), (45, "O44"), (35, "O34"))
JUNIOR_MAX, U23_MAX, INTERNATIONAL_MIN = 18, 23, 15

Category = namedtuple("Category", "age_group code selection eligible masters racing_age")


def racing_age(birth, date):
    """Age reached on 31 December of the calendar year of `date`. birth: date or birth year."""
    year = birth.year if isinstance(birth, _dt.date) else int(birth)
    return date.year - year


def category_for(age, sex, date=None):
    """Category for an athlete.

    age: either a birth date (datetime.date; exact) or an int racing age = the age the athlete reaches on
    31 December of the competition year (the game stores one integer age; pass the age they turn that
    calendar year). sex: "M" or "W". date: race date (needed with a birth date; default today).
    Returns Category(age_group "U12"/"U14"/"U16"/"U18"/"U23"/"Senior", code e.g. "BU18"/"WU23"/"MOK",
    selection = youngest international selection category ("Junior"/"U23"/"Senior", or None under 15),
    eligible = all selection categories open to them, masters band or None, racing_age).
    """
    date = date or _dt.date.today()
    if sex not in ("M", "W"):
        raise ValueError("sex must be 'M' or 'W'")
    if isinstance(age, _dt.date):
        ra = racing_age(age, date)
        mini = _years_on(age, _dt.date(date.year, 1, 1)) < 12
    else:
        ra = int(age)
        mini = ra <= 11       # without a birthday, a racing age of 12 is ambiguous; treated as U14
    group = next((g for top, g in DOMESTIC_BANDS if ra <= top), "Senior")
    if group == "U14" and mini:
        group = "U12"
    youth = {"U12", "U14", "U16", "U18"}
    if group in youth:
        code = ("B" if sex == "M" else "G") + group
    elif group == "U23":
        code = sex + "U23"
    else:
        code = sex + "OK"
    masters = next((m for low, m in MASTERS_BANDS if ra >= low), None)
    eligible = []
    if ra >= INTERNATIONAL_MIN:
        if ra <= JUNIOR_MAX:
            eligible.append("Junior")
        if ra <= U23_MAX:
            eligible.append("U23")
        eligible.append("Senior")
    return Category(group, code, eligible[0] if eligible else None, tuple(eligible), masters, ra)


def _years_on(birth, day):
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


# ============================================================================ trials and selection
# GAME default: two rounds over the weekend, 2 boats per event per category, sum of placings (low points),
# ties to the better final-round place. The verified policies differ (see REAL_* below and the docs).
GAME_POLICY = {"places": 2, "reserves": 0, "scoring": "low_points", "count_best": None,
               "require_all_rounds": True, "standard_s": None, "categories": ("Junior", "U23", "Senior")}
# OFFICIAL-ish presets (only the parts a simulator can execute; discretion is dropped):
REAL_SENIOR_WORLDS_2025 = dict(GAME_POLICY, places=1, reserves=1, scoring="last_round",
                               require_all_rounds=False)   # SEN25 9.1 July "first past the post"; 10.5 reserve
REAL_JUNIOR_2025 = dict(GAME_POLICY, places=1, reserves=2, scoring="best_place",
                        require_all_rounds=False)          # JUN25 8.1 highest ranked at April; up to 2 reserves
REAL_JUNIOR_U23_2026_DRAFT = dict(GAME_POLICY, places=3, reserves=0, scoring="best_place",
                                  require_all_rounds=False)  # DRAFT26: April top 3 -> race-off end of May
ICF_BOATS_PER_NATION = 1     # OFFICIAL: ICF 13.1.3 "Entries for all events must be limited to one (1) per NF"


def _entries(round_result):
    return [(x[0], x[1]) if isinstance(x, tuple) else (x, None) for x in round_result]


def select_team(results, policy=None):
    """Pick national-team crews from trials results.

    results: {(category, event): [round_1, round_2, ...]}, each round an ordered list (winner first) of crew
    keys (hashable, e.g. (club_id, tuple(athlete_ids))) or (key, time_s) pairs; time None = did not finish.
    policy: dict like GAME_POLICY. scoring: "low_points" (sum of placings over the counted rounds, 1st = 1),
    "best_place" (best single placing, then sum), "last_round" (first past the post in the final round).
    standard_s: optional {event: max time in s} a crew's best time must beat (real standards are % of world-
    leading time set by the panel). Non-finishers in a round score (field size + 1) for that round.

    Returns {(category, event): {"selected": [keys], "reserves": [keys], "table": [(key, score, ...)]}}.
    """
    policy = dict(GAME_POLICY, **(policy or {}))
    out = {}
    for (category, event), rounds in results.items():
        if policy["categories"] and category not in policy["categories"]:
            continue
        rounds = [_entries(r) for r in rounds if r]
        scores, best_time, raced = {}, {}, {}
        for r in rounds:
            dnf = len(r) + 1
            for place, (key, t) in enumerate(r, 1):
                scores.setdefault(key, []).append(place if t is not None or _all_untimed(r) else dnf)
                raced[key] = raced.get(key, 0) + 1
                if t is not None:
                    best_time[key] = min(best_time.get(key, t), t)
        last = {key: place for place, (key, _) in enumerate(rounds[-1], 1)} if rounds else {}
        table = []
        for key, pl in scores.items():
            if policy["require_all_rounds"] and raced[key] < len(rounds):
                continue
            std = (policy["standard_s"] or {}).get(event)
            if std is not None and best_time.get(key, math.inf) > std:
                continue
            counted = sorted(pl)[:policy["count_best"]] if policy["count_best"] else pl
            last_place = last.get(key, math.inf)
            if policy["scoring"] == "last_round":
                rank_key = (last_place, sum(counted))
            elif policy["scoring"] == "best_place":
                rank_key = (min(counted), sum(counted), last_place)
            else:
                rank_key = (sum(counted), last_place)
            table.append((rank_key, best_time.get(key, math.inf), repr(key), key, sum(counted)))
        table.sort()
        keys = [row[3] for row in table]
        out[(category, event)] = {
            "selected": keys[:policy["places"]],
            "reserves": keys[policy["places"]:policy["places"] + policy["reserves"]],
            "table": [(row[3], row[4], row[0]) for row in table],
        }
    return out


def _all_untimed(r):
    return all(t is None for _, t in r)


# ============================================================================ points and prizes
POINTS = [12, 10, 8, 7, 5, 4, 3, 2, 1]                 # GAME assumption (old engine)
PRIZES = [500, 350, 250, 180, 130, 100, 70, 50, 30]    # GAME assumption (old engine)


def game_points(place, multiplier=1):
    """GAME: club points for a final place (1-based); 0 outside the top 9."""
    return POINTS[place - 1] * multiplier if 1 <= place <= len(POINTS) else 0


# OFFICIAL (YB25, MacGregor Paddle Challenge rules): "First 20 points, second 19 points, third 18 points and
# so on", only if at least three crews race; a club counts its best 12 K1, 6 K2 and 3 K4 final results;
# +5 per promotion of a club paddler since the previous MacGregor; penalty points are deducted; composite
# (multi-club) crews score nothing.
MACGREGOR_COUNT = {1: 12, 2: 6, 4: 3}
MACGREGOR_PROMOTION = 5


def macgregor_points(place, n_crews):
    if n_crews < 3 or place < 1:
        return 0
    return max(0, 21 - place)


def macgregor_club_scores(finals, promotions=None, penalties=None):
    """finals: [(crew_size, [club_id or None per place, winner first])]; None = composite crew.

    Each list is one final (in the real event each ability-class final counts separately).
    Returns {club_id: score}.
    """
    earned = {}
    for size, order in finals:
        for place, club in enumerate(order, 1):
            if club is not None:
                earned.setdefault(club, {}).setdefault(size, []).append(macgregor_points(place, len(order)))
    clubs = set(earned) | set(promotions or {}) | set(penalties or {})
    scores = {}
    for c in clubs:
        total = sum(sum(sorted(pts, reverse=True)[:MACGREGOR_COUNT.get(size, 0)])
                    for size, pts in earned.get(c, {}).items())
        total += MACGREGOR_PROMOTION * (promotions or {}).get(c, 0) - (penalties or {}).get(c, 0)
        scores[c] = total
    return scores


# ============================================================================ prompt text
RULES_TEXT = (
    "Competition (British pattern, 52 weekly turns from early October). Winter: three K1 1000 m time trials "
    "(Nov, Jan, Mar), no points. 2nd weekend of April: Paddle UK Selection Regatta, two rounds (Sat, Sun) in "
    "every event; per event and category (Junior U18, U23, Senior) the 2 crews with the lowest sum of placings "
    "make the national team. Then: British National Sprint Regatta (end of May, 2 days), a regional regatta "
    "(June, 1 day), British National Championships (2nd weekend of July, points x2) and the Inter-Club "
    "MacGregor Paddle Challenge (early September; club points 20-19-18..., best 12 K1, 6 K2, 3 K4 results). "
    "Racing follows ICF 9-lane rules: up to 9 boats a straight final; 10-18 two heats (1st-3rd to final, "
    "4th-7th + fastest 8th to a semi, its top 3 to the final); 19-27 three heats, two semis, A and B finals. "
    "Rounds are 2 h apart, finals 4 h after heats. Regatta points 12-10-8-7-5-4-3-2-1. Category = age on 31 Dec."
)
