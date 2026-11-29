"""Rule-based rival clubs. No AI: fixed if/then logic driven by a personality.

Bots only read the same observation the AI coaches get.
"""
from engine import BOATS_PER_CLUB, EVENTS, MAX_EVENTS_PER_ATHLETE, SKILLS

PERSONALITIES = {
    # volume: how much they train. ease_above: cut load over this fatigue.
    # reserve: cash kept back. facilities: upgrade priority.
    "grinder": dict(name="Ironwater Canoe Club", volume=1.15, ease_above=60, reserve=6000,
                    facilities=["gym", "physio", "coaching"]),
    "racer": dict(name="Goldcrest Paddlers", volume=1.0, ease_above=45, reserve=3000,
                  facilities=["boats", "gym", "coaching", "physio"]),
    "academy": dict(name="Heron Youth Kayak Club", volume=0.95, ease_above=42, reserve=7000,
                    facilities=["scouting", "coaching", "gym", "physio"]),
    "cautious": dict(name="Millpond Boating Society", volume=0.78, ease_above=35, reserve=15000,
                     facilities=["physio", "boats", "coaching"]),
    "engineer": dict(name="Carbon Blade KC", volume=1.0, ease_above=40, reserve=5000,
                     facilities=["boats", "coaching", "physio", "gym"]),
    "balanced": dict(name="Riverside Kayak Club", volume=1.05, ease_above=42, reserve=8000,
                     facilities=["coaching", "gym", "physio", "boats", "scouting"]),
}


def _w(mode, warm, cool, *sets):
    return {"mode": mode, "warmup_min": warm, "cooldown_min": cool,
            "sets": [{"reps": r, "work_min": w, "rest_min": rest, "zone": z} for r, w, rest, z in sets]}


LIBRARY = {
    "recovery": _w("water", 5, 5, (1, 25, 0, 1)),
    "aerobic": _w("water", 10, 5, (1, 50, 0, 2)),
    "tempo": _w("water", 15, 10, (3, 12, 3, 3)),
    "threshold": _w("water", 15, 10, (4, 6, 2, 4)),
    "vo2": _w("water", 15, 10, (6, 3, 2, 5)),
    "sprint": _w("water", 20, 10, (10, 0.25, 2.5, 6), (4, 0.75, 4, 6)),
    "drills": _w("drills", 10, 5, (6, 6, 1, 1)),
    "gym": _w("gym", 10, 5, (6, 6, 3, 3)),
}

PHASE_WEEKS = {
    "winter": ["gym", "aerobic+drills", "tempo", "gym", "rest", "aerobic+gym", "aerobic"],
    "spring": ["gym", "threshold", "aerobic+drills", "vo2", "rest", "gym+sprint", "aerobic"],
    "summer": ["gym", "vo2", "aerobic+drills", "sprint", "rest", "threshold+sprint", "aerobic"],
    "off-season": ["rest", "drills", "gym", "recovery", "rest", "aerobic", "rest"],
}


def decide(obs, personality):
    p = PERSONALITIES[personality]
    club = obs["your_club"]
    squad = club["athletes"]
    meet = obs["meet_this_turn"]
    big = bool(meet) and meet["type"] in ("trials", "championships")

    plans = {}
    for a in squad:
        # Juniors get less than seniors.
        scale = p["volume"] * min(1.0, a["load_tolerance_per_day"] / 100)
        if a["fatigue"] > p["ease_above"]:
            scale *= 0.7
        if meet:
            shape = [1.0, 1.05, 0.8, 0.5] if big else [1.0, 1.05, 0.9, 0.7]
        else:
            shape = [0.95, 1.05, 1.15, 0.75]
        plans[a["id"]] = {"week": PHASE_WEEKS[obs["training_phase"]],
                          "load": [round(f * scale, 2) for f in shape]}

    # Meet entries: fill every first boat, then every second boat, with the best available paddlers.
    used, entries = {}, {}
    if meet:
        for number in range(BOATS_PER_CLUB):
            for event, (size, weights, _) in EVENTS.items():
                taken = {i for boat in entries.get(event, []) for i in boat}

                def score(a):
                    fit = sum(a[s] * w for s, w in zip(SKILLS, weights))
                    return fit * (1 - a["fatigue"] / 450) - 4 * used.get(a["id"], 0)

                pool = sorted((a for a in squad if a["gender"] == event[0] and not a["unavailable_turns"]
                               and a["id"] not in taken and used.get(a["id"], 0) < MAX_EVENTS_PER_ATHLETE),
                              key=score, reverse=True)
                if len(pool) >= size:
                    entries.setdefault(event, []).append([a["id"] for a in pool[:size]])
                    for a in pool[:size]:
                        used[a["id"]] = used.get(a["id"], 0) + 1

    upgrades = []
    net = club["sponsor_and_membership_income_per_turn"] - club["running_costs_per_turn"]
    options = [(club["facilities"][f], i, f) for i, f in enumerate(p["facilities"]) if f in club["upgrade_costs"]]
    if options and net > 0:
        _, _, f = min(options)
        if club["money"] - club["upgrade_costs"][f] > p["reserve"]:
            upgrades = [f]

    return {"workouts": LIBRARY, "plans": plans, "entries": entries, "upgrades": upgrades}
