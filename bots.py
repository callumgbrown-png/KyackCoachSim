"""Rule-based rival clubs. No AI: fixed if/then logic driven by a personality.

Bots only read the same observation the AI coaches get, so they see measurements, not true values:
wellness check-ins, session logs and the time trials they order. Their weekly volume is set near the
published range for national-level sprint kayakers (about 10-13 hours a week, mostly low
intensity; Matzka et al. 2022), scaled down for juniors.
"""
from engine import ALL_EVENTS, BOATS_PER_CLUB, EVENTS, MAX_EVENTS_PER_ATHLETE

# Game assumptions: every 4th week (not a meet week) each available athlete does a time trial,
# alternating 1000 m and 200 m; selection uses the latest of each. Load is cut when last week's
# wellness is at or below the personality's threshold.
TEST_EVERY = 4
V200_OVER_V1000 = 1.18      # game assumption: 200 m pace about 18% above 1000 m pace (fallback only)

PERSONALITIES = {
    # volume: training load factor. ease_below: cut load when wellness is at or below this.
    # reserve: cash kept back. facilities: upgrade priority.
    "grinder": dict(name="Ironwater Canoe Club", volume=1.35, ease_below=45, reserve=6000,
                    facilities=["gym", "physio", "coaching"]),
    "racer": dict(name="Goldcrest Paddlers", volume=1.15, ease_below=55, reserve=3000,
                  facilities=["boats", "gym", "coaching", "physio"]),
    "academy": dict(name="Heron Youth Kayak Club", volume=1.1, ease_below=57, reserve=7000,
                    facilities=["scouting", "coaching", "gym", "physio"]),
    "cautious": dict(name="Millpond Boating Society", volume=0.95, ease_below=62, reserve=15000,
                     facilities=["physio", "boats", "coaching"]),
    "engineer": dict(name="Carbon Blade KC", volume=1.15, ease_below=58, reserve=5000,
                     facilities=["boats", "coaching", "physio", "gym"]),
    "balanced": dict(name="Riverside Kayak Club", volume=1.2, ease_below=57, reserve=8000,
                     facilities=["coaching", "gym", "physio", "boats", "scouting"]),
}


def _w(mode, warm, cool, *sets):
    return {"mode": mode, "warmup_min": warm, "cooldown_min": cool,
            "sets": [{"reps": r, "work_min": w, "rest_min": rest, "zone": z} for r, w, rest, z in sets]}


LIBRARY = {
    "recovery": _w("water", 5, 5, (1, 25, 0, 1)),
    "aerobic": _w("water", 10, 5, (1, 60, 0, 2)),
    "long": _w("water", 10, 5, (1, 100, 0, 2)),
    "tempo": _w("water", 15, 10, (3, 12, 3, 3)),
    "threshold": _w("water", 15, 10, (4, 6, 2, 4)),
    "vo2": _w("water", 15, 10, (6, 3, 2, 5)),
    "sprint": _w("water", 20, 10, (10, 0.25, 2.5, 6), (4, 0.75, 4, 6)),
    "drills": _w("drills", 10, 5, (6, 6, 1, 1)),
    "gym": _w("gym", 10, 5, (6, 6, 3, 3)),
    # One-slot evening sessions (game assumption): the main set of a two-session day plus 30-35 min
    # of steady paddling, for athletes whose school or work closes one slot on weekdays.
    "tempo_long": _w("water", 15, 10, (3, 12, 3, 3), (1, 30, 0, 2)),
    "threshold_long": _w("water", 15, 10, (4, 6, 2, 4), (1, 35, 0, 2)),
    "vo2_long": _w("water", 15, 10, (6, 3, 2, 5), (1, 35, 0, 2)),
    "sprint_long": _w("water", 20, 10, (10, 0.25, 2.5, 6), (4, 0.75, 4, 6), (1, 30, 0, 2)),
}

# About 14 hours planned at load 1.0. After juniors' scaling, missed sessions (timetables, exams) and
# the 4-week cycle, seniors train about 10-12 hours (Matzka et al. 2022: 12.3 +- 1.8 h a week).
PHASE_WEEKS = {
    "winter": ["aerobic+gym", "tempo+aerobic", "long+drills", "drills+gym", "recovery+aerobic", "long",
               "aerobic+drills"],
    "spring": ["aerobic+gym", "threshold+aerobic", "long+drills", "drills+gym", "recovery+aerobic", "vo2+aerobic",
               "long"],
    "summer": ["aerobic+gym", "vo2+aerobic", "aerobic+drills", "sprint+gym", "recovery+aerobic", "threshold+aerobic",
               "long"],
    "off-season": ["rest", "drills", "gym", "recovery", "rest", "aerobic", "rest"],
}
# Game assumption: the week for athletes whose timetable closes one slot on most weekdays (school, work,
# most university students): one longer evening session on weekdays (gym on the same days as above) and
# two sessions on each weekend day, about 12 hours at load 1.0. Before this week existed the bots simply
# dropped the second session of every weekday, which cut most athletes to about 9 planned hours and lost
# nearly all gym work (Matzka et al. 2022 national juniors: 12.3 h, about 3 h of it strength).
ONE_SLOT_WEEKS = {
    "winter": ["long", "tempo_long", "gym", "long", "tempo_long", "long+gym", "long+drills"],
    "spring": ["long", "threshold_long", "gym", "long", "vo2_long", "long+gym", "long+drills"],
    "summer": ["long", "vo2_long", "gym", "sprint_long", "threshold_long", "long+gym", "long+drills"],
}
ONE_SLOT_DAYS = 3            # game assumption: use ONE_SLOT_WEEKS when 3+ weekdays have a closed slot
CYCLE = [0.95, 1.05, 1.15, 0.75]    # three building weeks and one easier week

# Each personality's answer to the weekly dilemma card (dilemmas.CARDS); missing = the card's default.
DILEMMA_CHOICES = {
    "grinder": {"boat_damage": "repair", "lake_closed": "push", "extra_sessions": "all_in", "squad_row": "back_squad", "virus_scare": "ignore", 
                "rest_request": "refuse", "exam_stress": "refuse", "race_up": "yes", "camp_offer": "all"},
    "racer": {"boat_damage": "repair", "lake_closed": "hire", "coach_course": "send", "extra_sessions": "measured", 
                "sponsor_deal": "accept", "camp_offer": "seniors", "sore_shoulder": "push_on"},
    "academy": {"parents_worry": "agree", "open_day": "juniors_only", "squad_fund": "half", "squad_row": "back_athlete", 
                "rest_request": "grant", "race_up": "yes", "camp_offer": "juniors", "media_day": "accept",
                "sore_shoulder": "rest"},
    "cautious": {"parents_worry": "meet", "virus_scare": "cancel", "extra_sessions": "no", "lake_closed": "gym", 
                "rest_request": "grant", "sore_shoulder": "scan"},
    "engineer": {"boat_damage": "repair", "coach_course": "send", "virus_scare": "test_all", 
                "sponsor_deal": "accept", "camp_offer": "seniors", "sore_shoulder": "scan"},
    "balanced": {"squad_fund": "half", "open_day": "whole_squad", "parents_worry": "meet", "extra_sessions": "measured", 
                "camp_offer": "all", "media_day": "accept", "sore_shoulder": "scan"},
}


DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def busy_slots(life):
    """(day, slot) pairs the athlete cannot train in, from the timetable text, e.g.
    "school; busy Mon-Fri am, Sat pm; exams weeks 32-38" -> {(0, 0) ... (4, 0), (5, 1)}."""
    out = set()
    if "busy " not in life:
        return out
    for part in life.split("busy ", 1)[1].split(";")[0].split(","):
        part = part.strip()
        if " " not in part:
            continue
        days, slot = part.rsplit(" ", 1)
        slot = 0 if slot == "am" else 1
        if "-" in days:
            first, last = (DAY_NAMES.index(d) for d in days.split("-"))
            out |= {(d, slot) for d in range(first, last + 1)}
        elif days in DAY_NAMES:
            out.add((DAY_NAMES.index(days), slot))
    return out


def fit_timetable(week, busy):
    """Drop the session that would be missed: on a day with two sessions and one busy slot, keep the
    first (main) session alone so it moves to the free slot."""
    out = []
    for d, day in enumerate(week):
        names = day.split("+")
        if len(names) == 2 and ((d, 0) in busy or (d, 1) in busy):
            day = names[0]
        out.append(day)
    return out


def week_for(phase, busy):
    """The phase week fitted to one athlete's timetable: ONE_SLOT_WEEKS when most weekdays have only
    one free slot, otherwise PHASE_WEEKS; then fit_timetable for any remaining clash."""
    one_slot = sum(1 for d in range(5) if (d, 0) in busy or (d, 1) in busy) >= ONE_SLOT_DAYS
    week = ONE_SLOT_WEEKS.get(phase, PHASE_WEEKS[phase]) if one_slot else PHASE_WEEKS[phase]
    return fit_timetable(week, busy)


def wellness(a):
    """Last week's wellness score from the athlete's log (6th column), or None before any record."""
    if not a["log"]:
        return None
    return int(a["log"][-1].split(",")[5])


def speed(a, event):
    """Estimated speed (m/s) for an event from the latest time trials: 200 m trial for 200 m races,
    1000 m for 1000 m, their mean for 500 m. With no trial yet, a guess from age."""
    t200, t1000 = a["latest"].get("tt200"), a["latest"].get("tt1000")
    v200 = 200 / t200[0] if t200 else None
    v1000 = 1000 / t1000[0] if t1000 else None
    if v200 is None and v1000 is None:
        return 3.0 + 0.03 * min(a["age"], 24)
    v200 = v200 or v1000 * V200_OVER_V1000
    v1000 = v1000 or v200 / V200_OVER_V1000
    code = event.split("_")[-1]
    distance = int(code) if code.isdigit() else {"MAR": 1000, "WWS": 500, "WWC": 1000}[code]
    return v200 if distance == 200 else v1000 if distance == 1000 else (v200 + v1000) / 2


# How each rule-based club likes to race (by distance). A habit, so a watchful coach can counter it.
BOT_TACTICS = {"racer": {"200": "fast_start", "500": "fast_start"},
               "grinder": {"500": "late_charge", "1000": "late_charge"},
               "balanced": {"200": "fast_start", "1000": "late_charge"},
               "academy": {"200": "fast_start"}}


def decide(obs, personality, memory=None, rng=None):
    """A rule-based club's decision. With memory (a dict kept between weeks) and rng (a seeded
    random.Random), the club also learns and makes mistakes (see "learning" below); without them it
    plays the fixed rules."""
    p = PERSONALITIES[personality]
    learning = memory is not None and rng is not None
    if learning:
        if not memory:
            memory.update(_new_memory(personality))
        _learn(obs, personality, memory, rng)
        volume = float(memory["volume"]["arm"]) * BOT_FORM
        taper = TAPER_ARMS[memory["taper"]["arm"]]
    else:
        volume, taper = 1.0, None
    club = obs["your_club"]
    squad = club["athletes"]
    meet = obs["meet_this_week"]
    coming = obs["next_meets"][0] if obs["next_meets"] else None
    soon = coming["weeks_away"] if coming else 99
    big = bool(coming) and coming["name"].startswith("National")

    skip_easy = learning and CYCLE[obs["week"] % 4] < 1 and rng.random() < BLUNDER_SKIP_EASY
    if skip_easy:
        _say(memory, obs, "forgot the easy week")
    plans = {}
    for a in squad:
        # Juniors get less than seniors.
        scale = p["volume"] * volume * min(1.0, a["load_tolerance_per_day"] / 130)
        well = wellness(a)
        if well is not None and well <= p["ease_below"]:
            scale *= 0.75
        if meet:
            shape = taper if taper is not None else 0.55 if big else 0.75
        elif soon == 1:
            shape = 0.8 if big else 0.9
        else:
            shape = CYCLE[obs["week"] % 4]
            if learning and shape < 1 and skip_easy:
                shape = 1.05              # blunder: forgot the easy week
        plans[a["id"]] = {"week": week_for(obs["training_phase"], busy_slots(a["life"])),
                          "load": round(min(1.4, max(0.3, shape * scale)), 2)}

    # Meet entries: fill every first boat, then every second boat, with the fastest tested paddlers.
    used, entries = {}, {}
    judged = {a["id"]: 1 + rng.gauss(0, MISJUDGE_SD) for a in squad} if learning and meet else {}
    if meet:
        for number in range(BOATS_PER_CLUB):
            for event in meet.get("events") or EVENTS:
                size = ALL_EVENTS[event][0]
                taken = {i for boat in entries.get(event, []) for i in boat}
                pool = sorted((a for a in squad if a["gender"] == event[0] and not a["unavailable_weeks"]
                               and a["id"] not in taken and used.get(a["id"], 0) < MAX_EVENTS_PER_ATHLETE),
                              key=lambda a: (speed(a, event) * judged.get(a["id"], 1.0) - 0.04 * used.get(a["id"], 0),
                                             a["id"]), reverse=True)
                if len(pool) >= size:
                    entries.setdefault(event, []).append([a["id"] for a in pool[:size]])
                    for a in pool[:size]:
                        used[a["id"]] = used.get(a["id"], 0) + 1

    if learning and meet and rng.random() < BLUNDER_ENTRY:
        _blunder_entries(entries, squad, rng, memory, obs)

    tests = {}
    if obs["week"] % TEST_EVERY == 1 and not meet:
        kind = "tt1000" if obs["week"] % (2 * TEST_EVERY) == 1 else "tt200"
        tests = {a["id"]: kind for a in squad if not a["unavailable_weeks"]}

    upgrades = []
    net = club["sponsor_and_membership_income_per_week"] - club["running_costs_per_week"]
    options = [(club["facilities"][f], i, f) for i, f in enumerate(p["facilities"]) if f in club["upgrade_costs"]]
    if options and net > 70:      # an upgrade adds 70 a week of upkeep
        _, _, f = min(options)
        if club["money"] - club["upgrade_costs"][f] > p["reserve"]:
            upgrades = [f]

    habits = BOT_TACTICS.get(personality, {})
    tactics = {event: [habits.get(event.rsplit("_", 1)[1], "steady")] * len(boats)
               for event, boats in entries.items()}
    decision = {"workouts": LIBRARY, "plans": plans, "entries": entries, "upgrades": upgrades, "tests": tests,
                "tactics": tactics}
    card = obs.get("dilemma")
    if card:
        choice = DILEMMA_CHOICES[personality].get(card["card"], card["default"])
        if card["card"] == "camp_offer" and club["money"] - 7000 < p["reserve"]:
            choice = "none"           # a camp costs up to 7,000 for the whole squad
        if learning and rng.random() < BLUNDER_DILEMMA:
            options = sorted(card["options"])
            choice = options[int(rng.random() * len(options))]
        decision["dilemma"] = choice
    return decision


# ---------------------------------------------------------------- learning (simple machine learning)
# With a memory dict (run.play_turn keeps one per rule-based club in World.bot_memory), each rival club
# is a small learning agent: two epsilon-greedy multi-armed bandits, one for its training volume and one
# for how deeply it tapers before meets. It learns from its own measurements only: the change in squad
# time-trial speed since the last trial of the same distance (minus a penalty for athletes out), and the
# points scored at each meet. Like a naive learner it makes mistakes: it explores at random (epsilon),
# credits a speed change to whichever volume it used most recently (although adaptation takes weeks),
# misjudges times a little, and now and then blunders (a wrong crew entry, a skipped easy week, an odd
# dilemma answer). All of this is a game assumption.
VOLUME_ARMS = (0.9, 1.0, 1.1, 1.2, 1.3)          # multiplies the personality's volume
TAPER_ARMS = {"none": 0.95, "light": 0.75, "deep": 0.55}   # meet-week load shape
EPSILON = {"grinder": 0.10, "racer": 0.15, "academy": 0.25, "cautious": 0.08, "engineer": 0.20, "balanced": 0.15}
FIRST_TAPER = {"grinder": "none", "racer": "light", "academy": "light", "cautious": "deep", "engineer": "light",
               "balanced": "light"}
INJURY_PENALTY = 0.15        # reward points lost per athlete currently out
MISJUDGE_SD = 0.03           # perceived speed error (fraction)
BLUNDER_ENTRY = 0.30         # chance per meet of one muddled crew entry
BLUNDER_SKIP_EASY = 0.25     # chance of forgetting the easy week of the 4-week cycle
BLUNDER_DILEMMA = 0.35       # chance of answering a dilemma at random
BOT_FORM = 0.6               # game assumption (to give the AI coaches a contest): rivals train at 60% volume
STORY_KEEP = 40


def _new_memory(personality):
    return {"volume": {"arm": "1.0", "stats": {}}, "taper": {"arm": FIRST_TAPER[personality], "stats": {}},
            "speed": {}, "points_before": None, "story": []}


def _update(bandit, reward):
    n, mean = bandit["stats"].get(bandit["arm"], [0, 0.0])
    bandit["stats"][bandit["arm"]] = [n + 1, mean + (reward - mean) / (n + 1)]


def _choose(bandit, arms, epsilon, rng):
    """Epsilon-greedy: usually the arm with the best average reward so far, sometimes a random one.
    Returns (arm, explored)."""
    if rng.random() < epsilon:
        return arms[int(rng.random() * len(arms))], True
    tried = {a: s[1] for a, s in bandit["stats"].items()}
    if not tried:
        return bandit["arm"], False
    best = max(tried.values())
    untried = [a for a in arms if a not in tried]
    if best < 0 and untried:                         # everything tried so far looks bad: try something new
        return untried[int(rng.random() * len(untried))], False
    return sorted(a for a, v in tried.items() if v == best)[0], False


def _say(memory, obs, text):
    memory["story"] = (memory["story"] + [[obs["season"], obs["week"], text]])[-STORY_KEEP:]


def _learn(obs, personality, memory, rng):
    squad = obs["your_club"]["athletes"]
    eps = EPSILON[personality]
    vol = memory["volume"]
    for kind in ("tt200", "tt1000"):
        weeks = [a["latest"][kind][1] for a in squad if kind in a["latest"]]
        if not weeks:
            continue
        wk = max(weeks)
        dist = 200 if kind == "tt200" else 1000
        speeds = [dist / a["latest"][kind][0] for a in squad if kind in a["latest"] and a["latest"][kind][1] == wk]
        raw = round(sum(speeds) / len(speeds), 6)
        seen = memory["speed"].get(kind)
        if seen and seen[0] == wk and seen[1] == raw:       # no new trial of this distance yet
            continue
        perceived = raw * (1 + rng.gauss(0, MISJUDGE_SD))
        if seen:
            out = sum(1 for a in squad if a["unavailable_weeks"])
            reward = 100 * (perceived / seen[2] - 1) - INJURY_PENALTY * out
            _update(vol, reward)
            arm, explored = _choose(vol, [str(v) for v in VOLUME_ARMS], eps, rng)
            _say(memory, obs, f"{dist} m trial {100 * (perceived / seen[2] - 1):+.1f}% with volume x{vol['arm']}"
                              f" ({out} out): " + (f"trying x{arm} at random" if explored and arm != vol["arm"]
                                                   else f"switching to x{arm}" if arm != vol["arm"]
                                                   else f"sticking with x{arm}"))
            vol["arm"] = arm
        memory["speed"][kind] = [wk, raw, perceived]
    last, me = obs.get("last_meet"), obs["your_club"]["name"]
    points = next(x["total_points"] for x in obs["league_table"] if x["club"] == me)
    if memory["points_before"] is not None and last and last["season"] == obs["season"] and \
            last["week"] == obs["week"] - 1:
        tap = memory["taper"]
        gained = points - memory["points_before"]
        _update(tap, gained / 10)
        arm, explored = _choose(tap, list(TAPER_ARMS), eps, rng)
        _say(memory, obs, f"{gained} points after a {tap['arm']} taper: next taper {arm}"
                          + (" (exploring)" if explored and arm != tap["arm"] else ""))
        tap["arm"] = arm
        memory["points_before"] = None
    if obs["meet_this_week"]:
        memory["points_before"] = points


def _blunder_entries(entries, squad, rng, memory, obs):
    """Swap one paddler in one boat for a random teammate of the same sex (who may be out, or already
    in the other boat, so the boat can be rejected)."""
    events = sorted(e for e, boats in entries.items() if boats)
    if not events:
        return
    event = events[int(rng.random() * len(events))]
    boat = entries[event][0]
    pool = [a for a in squad if a["gender"] == event[0]]
    seat = int(rng.random() * len(boat))
    new = pool[int(rng.random() * len(pool))]["id"]
    if new != boat[seat]:
        boat[seat] = new
        _say(memory, obs, f"entry mix-up in {event}")
