"""Injuries, niggles, illness and the return to training. Item D of docs/realism-plan.md.
Not wired into the engine yet; training.py is only read from.

Every function is pure (states are copied, never changed in place) and deterministic given the
random.Random passed in. Standard library only. Full description: docs/health-and-life.md.

Constant labels: 'published: <citation>', 'official: <source>' or 'game assumption'.

Hazard model (one week, called after the week has been trained):
    load factors  M = (1 + 3 spike) (1 + 4 overload) (1 + extra)        same terms as training.injury_risk
    individual    I = fragility x (1.12 - 0.12 physio)                   same terms as training.injury_risk
    niggle        N = 1 (none), NIGGLE_GAIN (niggle, reduced load), 3 x NIGGLE_GAIN (niggle, full load)
    injury  lambda = rate/1000 x hours x M x I x N / INJURY_NORMALISER[g]
    niggle  lambda = NIGGLE_PER_1000H/1000 x hours x M x I / NIGGLE_NORMALISER[g]
    chance  p = 1 - exp(-lambda)
The normalisers are E[multiplier] over the reference programme, found by simulating the full model
(calibrate()), so a reference squad reproduces Gao et al. 2025 instead of drifting above it.
"""
import math
import random

import life as lf
import training as tr

# ---- published figures --------------------------------------------------------------------------

# published: Gao et al. 2025, Front Public Health 13:1608987 (kayak, injuries per 1000 training h:
# men 0.74, women 1.02, all 0.90; 53.9% of kayakers injured in a year). Chinese elite adolescents
# (about 16 y), self-reported, who trained about 28 (men) and 39 (women) h/week.
RATE_PER_1000H = dict(tr.INJURY_PER_1000H)
RATE_ALL = 0.90
INJURED_SHARE_KAYAK = 0.539
# Site shares: training.INJURY_SITES (published: Gao et al. 2025); the remainder is "other".
# Time lost: training.INJURY_WEEKS via training.injury_length (game assumption: Gao reports none).

# ---- game assumptions ---------------------------------------------------------------------------

NIGGLE_PER_1000H = 12.0      # game assumption: niggle onsets per 1000 h on the reference programme
NIGGLE_FULL = 3.0            # game assumption (training.injury_risk): training through a niggle at full load
NIGGLE_SHARE = 0.60          # game assumption: share of injuries preceded by a niggle (reference programme)
FULL_LOAD = 0.90             # game assumption: a week at >= 90% of planned volume counts as full load
# game assumption: weekly chance a niggle clears, by the week's volume factor (done / planned)
NIGGLE_RESOLVE = {"rest": 0.80, "reduced": 0.60, "full": 0.20}
REF_NIGGLE_RESPONSE = 0.5    # game assumption: a reference coach cuts load in half the niggle weeks
REF_REDUCED_LOAD = 0.6       # game assumption: ... to 60% of plan
INJURED_LOAD = 0.5           # game assumption: allowed sessions are done at 50% while injured
RETURN_STEPS = (0.5, 0.75)   # game assumption: 50% -> 75% -> 100% of planned volume
ILLNESS_RETURN = (0.75,)     # game assumption: one 75% week after an illness
RETURN_GUARD = 3             # game assumption: full weeks after a ramp still judged against the old usual week
P_CAP = 0.5                  # game assumption: no weekly chance above 50%

# Illness (game assumption on top of Foster 1998's definitions, which are published:
# Foster 1998, Med Sci Sports Exerc 30(7):1164-8: monotony = mean daily load / SD, strain = weekly load x monotony).
ILLNESS_BASE = 0.004         # game assumption: weekly chance at zero strain, no winter, no exams
ILLNESS_TWO_WEEKS = 0.2      # game assumption: share of illnesses lasting 2 weeks (else 1)

# Calibrated constants (game assumption fitted by calibrate(); test_health re-derives them).
NIGGLE_GAIN = 2.025
INJURY_NORMALISER = {"M": 4.83, "W": 4.67}
NIGGLE_NORMALISER = {"M": 1.904, "W": 1.889}
STRAIN_REF = {"M": 2449, "W": 2806}   # mean weekly strain of the reference programme, full compliance

# ---- site restrictions (game assumptions) -------------------------------------------------------

ALL_MODES = frozenset(tr.MODES)
# modes: allowed workout modes; max_zone: highest set zone allowed per mode; gym: which gym work is
# allowed ("full", "lower" = lower body and core only, "upper" = upper body only, "none").
RESTRICTIONS = {
    "shoulder": {"modes": {"gym"}, "max_zone": {"gym": 2}, "gym": "lower",
                 "note": "no paddling, no upper-body gym"},
    "lower back": {"modes": {"water", "drills"}, "max_zone": {"water": 3, "drills": 3}, "gym": "none",
                   "note": "no loaded gym, paddling up to tempo"},
    "wrist": {"modes": {"drills"}, "max_zone": {"drills": 2}, "gym": "none",
              "note": "light technique drills only"},
    "knee": {"modes": {"water", "drills", "gym"}, "max_zone": {"water": 3, "drills": 3, "gym": 3},
             "gym": "upper", "note": "paddling up to tempo, upper-body gym only"},
    "elbow": {"modes": {"drills"}, "max_zone": {"drills": 2}, "gym": "none",
              "note": "light technique drills only"},
    "neck": {"modes": {"water", "drills"}, "max_zone": {"water": 2, "drills": 2}, "gym": "none",
             "note": "easy paddling only, no gym"},
    "ribs": {"modes": {"gym"}, "max_zone": {"gym": 2}, "gym": "lower",
             "note": "no paddling (rib loading), lower-body gym only"},
    "upper back": {"modes": {"water", "drills"}, "max_zone": {"water": 2, "drills": 2}, "gym": "none",
                   "note": "easy paddling only, no loaded gym"},
    "other": {"modes": {"water", "drills"}, "max_zone": {"water": 2, "drills": 2}, "gym": "none",
              "note": "easy paddling only"},
}


def _site(injury):
    site = injury.get("site") if isinstance(injury, dict) else injury
    return site if site in RESTRICTIONS else "other"


def restriction(injury):
    """Full restriction for an injury (a dict with "site", or a site name). None -> no restriction."""
    if not injury:
        return {"modes": set(ALL_MODES), "max_zone": {m: 6 for m in ALL_MODES}, "gym": "full", "note": "none"}
    r = RESTRICTIONS[_site(injury)]
    return {"modes": set(r["modes"]), "max_zone": dict(r["max_zone"]), "gym": r["gym"], "note": r["note"]}


def allowed_modes(injury):
    """Workout modes the engine may run during an injury (all modes when injury is None)."""
    return frozenset(restriction(injury)["modes"])


def session_allowed(workout, injury):
    r = restriction(injury)
    if workout["mode"] not in r["modes"]:
        return False
    return all(s["zone"] <= r["max_zone"].get(workout["mode"], 6) for s in workout["sets"])


def restricted_done(plan_week, library, injury, done=None):
    """AND a done matrix (default: all done) with the sessions the injury allows."""
    days = plan_week["week"] if isinstance(plan_week, dict) else plan_week
    done = tr.ALL_DONE if done is None else done
    return tuple(tuple(bool(done[d][i]) and i < len(days[d]) and session_allowed(library[days[d][i]], injury)
                       for i in range(tr.SESSIONS_PER_DAY)) for d in range(7))


# ---- return to training -------------------------------------------------------------------------

def return_plan(injury):
    """Weekly volume factors after an injury ends (then 100%). Short injuries skip the 50% step;
    6-8 week injuries hold each step for 2 weeks."""
    weeks = injury.get("length", 1) if isinstance(injury, dict) else int(injury)
    if weeks <= 1:
        return [RETURN_STEPS[1]]
    hold = 1 if weeks <= 4 else 2
    return [f for f in RETURN_STEPS for _ in range(hold)]


# ---- state --------------------------------------------------------------------------------------

def new_state(gender, fragility):
    """Hidden health state of one athlete."""
    return {"gender": gender, "fragility": fragility, "niggle": None, "injury": None, "ill": 0,
            "ramp": [], "guard": [], "usual": None, "recent": []}


def copy_state(s):
    out = dict(s)
    for k in ("ramp", "guard", "recent"):
        out[k] = list(s[k])
    for k in ("niggle", "injury"):
        out[k] = dict(s[k]) if s[k] else None
    return out


def available(state):
    """Not injured and not ill (the athlete trains normally, perhaps on a return ramp)."""
    return not state["injury"] and not state["ill"]


def volume_factor_planned(state):
    """Planned volume factor this week from the return ramp (1.0 when no ramp)."""
    return state["ramp"][0] if state["ramp"] else 1.0


def coach_signals(state):
    """What the engine passes on: monitoring.check_in adds soreness when a["niggle"] is truthy."""
    return {"niggle": state["niggle"] is not None, "injured": bool(state["injury"]), "ill": state["ill"] > 0}


# ---- hazards ------------------------------------------------------------------------------------

def effective_ratio(week, state):
    """Load trend used for the spike term. During a return (ramp weeks and RETURN_GUARD full weeks
    after them) the week is judged against the pre-absence usual week x the planned factor, so a
    planned return is not read as a spike from the 150 floor (review-findings item 3)."""
    if state["guard"] and state["usual"]:
        return week["weekly_trimp"] / max(state["usual"] * state["guard"][0], tr.BASELINE_FLOOR)
    return week["ratio"]


def load_multiplier(week, tol, ratio=None):
    """M: the training.injury_risk load terms (game assumptions there)."""
    ratio = week["ratio"] if ratio is None else ratio
    spike = max(0.0, ratio - 1.25) + max(0.0, ratio - 1.5)
    overload = max(0.0, week["mean_daily"] / tol - 1.0)
    extra = max(0.0, week["sprint_minutes"] - 25) / 60 + max(0.0, week["gym_minutes"] - 240) / 400
    return (1 + 3 * spike) * (1 + 4 * overload) * (1 + extra)


def individual_factor(fragility, physio):
    return fragility * (1.12 - 0.12 * physio)


def niggle_factor(state, volume_factor):
    if not state["niggle"]:
        return 1.0
    return NIGGLE_GAIN * (NIGGLE_FULL if volume_factor >= FULL_LOAD else 1.0)


def _chance(lam):
    return min(P_CAP, 1 - math.exp(-lam))


def _raw(week, state, tol, physio):
    hours = week["minutes"] / 60
    if hours <= 0:
        return 0.0
    return hours * load_multiplier(week, tol, effective_ratio(week, state)) * individual_factor(state["fragility"], physio)


def weekly_injury_hazard(week, athlete_state, tol, physio=1, volume_factor=1.0, normaliser=None):
    """Chance of an injury this week. week: a complete training.simulate_week result.
    volume_factor: minutes done / minutes planned this week (decides 'full load' with a niggle)."""
    if not available(athlete_state):
        return 0.0
    g = athlete_state["gender"]
    norm = (normaliser or INJURY_NORMALISER)[g]
    lam = RATE_PER_1000H[g] / 1000 * _raw(week, athlete_state, tol, physio) \
        * niggle_factor(athlete_state, volume_factor) / norm
    return _chance(lam)


def weekly_niggle_hazard(week, athlete_state, tol, physio=1, normaliser=None):
    """Chance a new niggle starts this week (0 if one is already there)."""
    if not available(athlete_state) or athlete_state["niggle"]:
        return 0.0
    norm = (normaliser or NIGGLE_NORMALISER)[athlete_state["gender"]]
    return _chance(NIGGLE_PER_1000H / 1000 * _raw(week, athlete_state, tol, physio) / norm)


def niggle_resolve_chance(volume_factor):
    if volume_factor <= 0:
        return NIGGLE_RESOLVE["rest"]
    return NIGGLE_RESOLVE["full" if volume_factor >= FULL_LOAD else "reduced"]


def strain(week):
    """Foster 1998: weekly load x monotony (load here is TRIMP, not session RPE: game assumption)."""
    return (week["weekly_trimp"] or 0.0) * (week["monotony"] or 0.0)


def illness_chance(week, gender, winter=0.0, exam=False, strain_ref=None):
    """Weekly p = 0.004 (1 + strain/strain_ref) (1 + winter) (1 + exam). All rates game assumptions."""
    ref = (strain_ref or STRAIN_REF)[gender]
    return min(P_CAP, ILLNESS_BASE * (1 + strain(week) / ref) * (1 + winter) * (1 + (1 if exam else 0)))


def illness_length(rng):
    return 2 if rng.random() < ILLNESS_TWO_WEEKS else 1


# ---- one week -----------------------------------------------------------------------------------

def health_week(rng, state, week, tol, physio=1, volume_factor=1.0, winter=0.0, exam=False, constants=None):
    """Advance one athlete by one week, after the week has been trained.

    Returns (new_state, events). events are dicts: {"type": "injury", "site", "length",
    "after_niggle"}, {"type": "niggle", "site"}, {"type": "niggle_clear"}, {"type": "illness",
    "length"}. Draws a fixed 3 rng.random() per available week (plus site/length draws on events).
    """
    c = constants or {}
    s, events = copy_state(state), []
    if s["injury"]:
        s["injury"]["weeks_left"] -= 1
        if s["injury"]["weeks_left"] <= 0:
            s["ramp"] = return_plan(s["injury"])
            s["guard"] = s["ramp"] + [1.0] * RETURN_GUARD
            s["injury"] = None
        return s, events
    if s["ill"]:
        s["ill"] -= 1
        if not s["ill"]:
            s["ramp"] = list(ILLNESS_RETURN)
            s["guard"] = s["ramp"] + [1.0] * RETURN_GUARD
        return s, events

    p_inj = weekly_injury_hazard(week, s, tol, physio, volume_factor, c.get("injury"))
    p_nig = weekly_niggle_hazard(week, s, tol, physio, c.get("niggle"))
    p_ill = illness_chance(week, s["gender"], winter, exam, c.get("strain"))
    u_inj, u_nig, u_ill = rng.random(), rng.random(), rng.random()
    guarded = bool(s["guard"])
    if not guarded and week["minutes"] > 0:
        s["recent"] = (s["recent"] + [week["weekly_trimp"]])[-3:]
    if s["ramp"]:
        s["ramp"].pop(0)
    if s["guard"]:
        s["guard"].pop(0)

    def absence():
        if not guarded:
            s["usual"] = sum(s["recent"]) / len(s["recent"]) if s["recent"] else week["weekly_trimp"]
        s["ramp"], s["guard"] = [], []

    if u_inj < p_inj:
        after = s["niggle"] is not None
        site = s["niggle"]["site"] if after else tr.injury_site(rng, s["gender"])
        length = tr.injury_length(rng, physio)
        absence()
        s["injury"] = {"site": site, "length": length, "weeks_left": length, "after_niggle": after}
        s["niggle"] = None
        events.append({"type": "injury", "site": site, "length": length, "after_niggle": after})
        return s, events
    if s["niggle"]:
        if u_nig < niggle_resolve_chance(volume_factor):
            s["niggle"] = None
            events.append({"type": "niggle_clear"})
        else:
            s["niggle"]["weeks"] += 1
    elif u_nig < p_nig:
        s["niggle"] = {"site": tr.injury_site(rng, s["gender"]), "weeks": 1}
        events.append({"type": "niggle", "site": s["niggle"]["site"]})
    if u_ill < p_ill:
        absence()
        s["ill"] = illness_length(rng)
        events.append({"type": "illness", "length": s["ill"]})
    return s, events


# ---- reference programme (Matzka 2022) and season simulation ------------------------------------

def _w(mode, wu, sets, cd):
    return {"mode": mode, "warmup_min": wu, "cooldown_min": cd,
            "sets": [{"reps": r, "work_min": m, "rest_min": rest, "zone": z} for r, m, rest, z in sets]}


# game assumption: a programme shaped like Matzka et al. 2022 (published: Front Sports Act Living
# 3:788108; 12.3 +- 1.8 h/week, 5.6 / 6.9 / 8.7 water sessions per period, mostly low intensity,
# about 3 h strength). "General endurance" is folded into easy water sessions.
REFERENCE_LIBRARY = {
    "long": _w("water", 10, [(1, 65, 0, 2)], 5),
    "easy": _w("water", 10, [(1, 55, 0, 1)], 5),
    "tempo": _w("water", 15, [(3, 12, 3, 3)], 10),
    "threshold": _w("water", 15, [(4, 6, 2, 4)], 10),
    "vo2": _w("water", 15, [(6, 3, 2, 5)], 10),
    "sprint": _w("water", 15, [(8, 0.5, 2.5, 6)], 10),
    "drills": _w("drills", 10, [(6, 8, 1, 1)], 5),
    "gym": _w("gym", 10, [(5, 8, 3, 3)], 5),
}
REFERENCE_PLANS = {
    "early": ["long+gym", "easy+tempo", "drills+gym", "long", "threshold", "long+gym", "rest"],
    "late": ["long+gym", "easy+threshold", "drills+gym", "tempo+easy", "vo2", "long+gym", "rest"],
    "competition": ["easy+gym", "long+sprint", "drills+threshold", "easy+vo2", "long", "sprint+gym", "easy"],
    "transition": ["long", "rest", "drills+gym", "rest", "long", "easy+gym", "rest"],
}
PHASE_BY_MONTH = {10: "early", 11: "early", 12: "early", 1: "early", 2: "late", 3: "late", 4: "late",
                  5: "late", 6: "competition", 7: "competition", 8: "competition", 9: "transition"}
REFERENCE_AGES = (16, 17, 18, 19)          # game assumption (Matzka 16.9 +- 2.1 y; Gao about 16 y)
REFERENCE_FRAGILITY = (0.6, 1.5)           # engine._template: uniform fragility
REFERENCE_PHYSIO = 1                       # engine start level


def _plan(days, load=1.0):
    return tr.clean_plan({"week": days, "load": load}, REFERENCE_LIBRARY)[0]


def reference_plan(week, start=None):
    return _plan(REFERENCE_PLANS[PHASE_BY_MONTH[lf.week_month(week, start)]])


MAX_PLAN = _plan(["vo2+long"] * 7, 1.4)     # exploit: maximum load every day
REST_PLAN = _plan(["rest"] * 7)             # exploit: always rest

POLICIES = {
    # name: (plan function, chance of cutting load on a niggle week, follows return ramp)
    "reference": (reference_plan, REF_NIGGLE_RESPONSE, True),
    "max": (lambda week, start=None: MAX_PLAN, 0.0, False),
    "rest": (lambda week, start=None: REST_PLAN, 0.0, True),
    "ignore_ramp": (reference_plan, REF_NIGGLE_RESPONSE, False),
}


def _with_load(plan, f):
    return {"week": plan["week"], "load": round(plan["load"] * f, 4)}


def simulate_season(rng, gender, age, fragility, physio=REFERENCE_PHYSIO, policy="reference",
                    start=None, constants=None, trace=None):
    """52 weeks of the full health model: hazards, niggles, injuries, restrictions, return ramps,
    illness. Returns a summary dict. `trace` (a list) collects per-week multiplier sums for calibrate()."""
    plan_fn, cut_chance, follow_ramp = POLICIES[policy]
    tol = tr.tolerance(age, physio, gender)
    usual = tr.simulate_week(reference_plan(1, start), REFERENCE_LIBRARY, gender, 0.0, 0.0, [])["weekly_trimp"]
    ctl = atl = usual / 7
    history = [usual] * 3
    state = new_state(gender, fragility)
    out = {"hours": 0.0, "injuries": [], "niggle_weeks": 0, "illnesses": 0, "weeks": 0}
    for week_no in range(1, lf.SEASON_WEEKS + 1):
        plan = plan_fn(week_no, start)
        if state["injury"]:
            factor, done = INJURED_LOAD, restricted_done(plan, REFERENCE_LIBRARY, state["injury"])
        elif state["ill"]:
            factor, done = 1.0, tr.NONE_DONE
        else:
            factor, done = (volume_factor_planned(state) if follow_ramp else 1.0), None
            if state["niggle"] and rng.random() < cut_chance:
                factor = min(factor, REF_REDUCED_LOAD)
        week = tr.simulate_week(_with_load(plan, factor), REFERENCE_LIBRARY, gender, ctl, atl, history, done)
        planned = tr.simulate_week(plan, REFERENCE_LIBRARY, gender, ctl, atl, history)["minutes"] \
            if week["minutes"] else 0.0
        vf = week["minutes"] / planned if planned else 0.0
        ctl, atl, history = week["ctl"], week["atl"], week["history"]
        out["hours"] += week["minutes"] / 60
        out["niggle_weeks"] += 1 if state["niggle"] else 0
        if trace is not None:
            raw = _raw(week, state, tol, physio) if available(state) else 0.0
            trace.append((week["minutes"] / 60, raw, raw * niggle_factor(state, vf),
                          raw if not state["niggle"] else 0.0, bool(state["niggle"])))
        state, events = health_week(rng, state, week, tol, physio, vf, lf.winter_factor(week_no, start),
                                    False, constants)
        for e in events:
            if e["type"] == "injury":
                out["injuries"].append(e)
            elif e["type"] == "illness":
                out["illnesses"] += 1
        out["weeks"] += 1
    return out


def squad_seasons(gender, seasons, seed, policy="reference", constants=None, trace=None):
    """`seasons` reference athletes of one gender, one season each (seeded per athlete)."""
    results = []
    for i in range(seasons):
        rng = random.Random(seed * 1_000_003 + i * 2 + (gender == "W"))
        age = rng.choice(REFERENCE_AGES)
        frag = rng.uniform(*REFERENCE_FRAGILITY)
        results.append(simulate_season(rng, gender, age, frag, policy=policy, constants=constants, trace=trace))
    return results


def summarise(results, gender=None):
    hours = sum(r["hours"] for r in results)
    inj = [e for r in results for e in r["injuries"]]
    sites = {}
    for e in inj:
        key = e["site"] if gender is None or e["site"] in tr.INJURY_SITES[gender] else "other"
        sites[key] = sites.get(key, 0) + 1
    weeks = sum(r["weeks"] for r in results) or 1
    return {"athletes": len(results), "hours_per_week": hours / weeks,
            "rate_per_1000h": 1000 * len(inj) / hours if hours else 0.0, "injuries": len(inj),
            "injured_share": sum(1 for r in results if r["injuries"]) / len(results),
            "after_niggle": sum(e["after_niggle"] for e in inj) / len(inj) if inj else 0.0,
            "niggle_prevalence": sum(r["niggle_weeks"] for r in results) / weeks,
            "illness_per_season": sum(r["illnesses"] for r in results) / len(results),
            "site_shares": {k: 100 * v / len(inj) for k, v in sites.items()} if inj else {}}


def reference_strain(gender):
    """Mean weekly strain of the reference programme with every session done."""
    total, ctl, atl, history = 0.0, 0.0, 0.0, []
    for w in range(1, lf.SEASON_WEEKS + 1):
        week = tr.simulate_week(reference_plan(w), REFERENCE_LIBRARY, gender, ctl, atl, history)
        ctl, atl, history = week["ctl"], week["atl"], week["history"]
        total += strain(week)
    return total / lf.SEASON_WEEKS


def calibrate(seasons=1000, seed=1, iterations=5):
    """Fit NIGGLE_GAIN and the normalisers by simulating the reference squad with the full model.

    Each pass re-runs the same seeded seasons with the current constants and sets
        INJURY_NORMALISER = expected injuries per hour (at normaliser 1) / published rate,
    i.e. the hours-weighted E[M x I x N] over weeks at risk, so that the expected rate equals
    Gao et al. 2025; likewise for niggles; NIGGLE_GAIN is scaled so the expected share of injury
    hazard carried by niggled weeks is NIGGLE_SHARE. Returns the fitted constants.
    """
    global NIGGLE_GAIN
    gain0 = NIGGLE_GAIN
    strain_ref = {g: round(reference_strain(g)) for g in RATE_PER_1000H}
    inj = dict(INJURY_NORMALISER)
    nig = dict(NIGGLE_NORMALISER)
    gain = NIGGLE_GAIN
    try:
        for it in range(iterations):
            NIGGLE_GAIN = gain
            share_num = share_den = 0.0
            new_inj, new_nig = {}, {}
            for g in RATE_PER_1000H:
                trace = []
                squad_seasons(g, seasons, seed, constants={"injury": inj, "niggle": nig, "strain": strain_ref},
                              trace=trace)
                hours = sum(t[0] for t in trace)
                new_inj[g] = sum(t[2] for t in trace) / hours
                new_nig[g] = sum(t[3] for t in trace) / hours
                share_num += sum(t[2] for t in trace if t[4]) / new_inj[g]
                share_den += sum(t[2] for t in trace) / new_inj[g]
            share = share_num / share_den
            inj, nig = new_inj, new_nig
            if it < iterations - 1:      # the last pass only measures, so gain and normalisers match
                gain = gain * (NIGGLE_SHARE / (1 - NIGGLE_SHARE)) / (share / (1 - share))
    finally:
        NIGGLE_GAIN = gain0
    return {"niggle_gain": round(gain, 3), "injury": {g: round(v, 2) for g, v in inj.items()},
            "niggle": {g: round(v, 3) for g, v in nig.items()}, "strain": strain_ref, "share": share}


def calibration_report(seasons=1000, seed=7):
    """The calibration table in docs/health-and-life.md."""
    rows = {}
    for g in RATE_PER_1000H:
        rows[g] = summarise(squad_seasons(g, seasons, seed), g)
    both = squad_seasons("M", seasons, seed) + squad_seasons("W", seasons, seed)
    rows["all"] = summarise(both)
    for p in ("max", "rest", "ignore_ramp"):
        rows[p] = summarise(squad_seasons("M", seasons // 2, seed, p) + squad_seasons("W", seasons // 2, seed, p))
    return rows


if __name__ == "__main__":
    import json
    print(json.dumps(calibrate(), indent=1))
