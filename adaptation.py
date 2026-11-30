"""Dose-response adaptation of physiological capacities (Phase 2, item C of docs/realism-plan.md).

Replaces the old skill-gain rule (PHASE_GAIN by calendar phase plus a flat DETRAIN): the body follows
the training, not the calendar. Standalone: not wired into engine.py yet. Standard library only,
deterministic (all randomness comes from a random.Random passed in).

Model (one call of adapt_week = one week), for each capacity c in cp, wprime, fmax, eff:

    dose      d   = weekly stimulus mapped to c, in "reference weeks" (1.0 = the Matzka reference week)
    target    T(d) = floor + (ceiling - floor) * (1 - exp(-d / D0_c))     dose-dependent equilibrium
    if T > x:  x += k_i * RATE_c * youth(age) * freshness * (T - x)       gain, closes part of the gap
    else:      x -= (1 - exp(-1 / tau_i)) * (x - T)                        fade, towards the target

Why this differs from the spec (gain = k (1 - e^-dose) (ceiling - x)/ceiling, fade = x (1 - e^-1/tau)
below a maintenance dose): with that form any dose above maintenance drives every athlete to the
ceiling, so 2 and 3 gym sessions a week end at the same strength, and a maintenance programme could
not "roughly hold" strength while a heavier block still adds +7.6% (Kristiansen et al. 2023). Here the
maintenance dose is state-dependent: the dose whose target equals the current level. An athlete near
the ceiling needs more work to hold it; a partial dose gives a partial fade (fade towards a higher
target); full rest decays towards the untrained floor, not towards zero. The diminishing return is the
(1 - exp(-d/D0)) term, as in the spec. Fade uses tau, gain uses RATE, so losing is faster than gaining.

Race-day performance: a fitness-fatigue offset (performance_multiplier) multiplies cp, wprime and
fmax on race day. Fatigue (ATL relative to CTL) masks power; reduced load unmasks it (taper).

Every constant is labelled 'published: <source>', 'fitted to <target>' or 'game assumption'.
Fitted values below were produced by fit_constants(); rerun `python3 adaptation.py --fit` to refit.
Sources actually read are listed in docs/adaptation.md and docs/research/evidence.md.
"""
import math
import random
import statistics
import sys
from dataclasses import dataclass, replace

import physiology as ph
import training as tr

CAPS = ("cp", "wprime", "fmax", "eff")
POWER_CAPS = ("cp", "wprime", "fmax")

# ---------------------------------------------------------------- published figures used as targets
HERITAGE_MEAN_ML, HERITAGE_SD_ML = 384.0, 202.0   # published: Bouchard & Rankinen 2001, MSSE 33(6 Suppl)
HERITAGE_CV = HERITAGE_SD_ML / HERITAGE_MEAN_ML   # S446-S451: HERITAGE VO2max gain 384 +- 202 mL, n = 720
TARGETS = {
    # published: Garcia-Pallares et al. 2009, J Sports Sci Med 8(4):622-628, results section: power at
    # VO2max after 5 weeks of training cessation / reduced training (about 20% volume). Mapped to cp.
    "detrain_rest_cp": -7.9, "detrain_reduced_cp": -3.9,
    # published (same paper): VO2max -11.3 / -5.6%. Not a fit target: the model has no VO2 state.
    # published: Kristiansen et al. 2023, J Strength Cond Res 37(4):e305-e312, TRAIN group (n = 14):
    # bench press 1RM 87.3 -> 93.9 kg (+7.6%), 200 m ergometer 44.8 -> 44.3 s (-1.1%). Maintenance group
    # (2 sessions/wk) +1.4% / -0.2%; no significant between-group difference.
    "strength_1rm": 7.6, "strength_200m": -1.1, "strength_main_1rm": 1.4,
    # published: Mujika & Padilla 2003, MSSE 35(7):1182-1187: taper gain "about 3% (usual range 0.5-6%)";
    # taper design from Bosquet et al. 2007, MSSE 39(8):1358-1365: 2 weeks, volume -41-60%
    # (exponential), intensity and frequency kept. Bosquet reports effect sizes, not percentages.
    "taper": 2.5,
    # published: Matzka et al. 2022, Front Sports Act Living 3:788108: 1500 m 419 -> 394 s over the season,
    # but n fell 11 -> 8; paired period changes add up to about -4% (p = 0.35). Central target -4%.
    "season_tt": -4.0,
}
PASS = {  # pass bands (from docs/realism-plan.md section 3 and the coordinator's evidence update)
    "detrain_rest_cp": (-9.9, -5.9), "detrain_reduced_cp": (-5.9, -1.9),
    "strength_1rm": (5.0, 10.0), "elasticity_200": (0.15, 0.45), "taper": (1.0, 4.0),
    "season_tt": (-7.0, -2.0), "aerobic_cv": (0.40, 0.60),
}

# ---------------------------------------------------------------- dose mapping (game assumption)
# Weekly stimulus minutes from training.stimulus / simulate_week, divided by training.DOSE, then mixed:
#   cp     <- endurance + 0.25 * sprint     (aerobic minutes, plus some from Z5/Z6 work)
#   wprime <- sprint + 0.15 * endurance     (Z5/Z6 work; a little from aerobic base)
#   fmax   <- strength                      (gym minutes weighted by training.GYM_ZONE, plus Z6 x 0.5)
#   eff    <- technique                     (drills, easy and Z6 paddling)
# Each is then divided by the same number for the reference week, so a dose of 1.0 = the Matzka week.
DOSE_MIX = {
    "cp": {"endurance": 1.0, "sprint": 0.25},     # game assumption
    "wprime": {"sprint": 1.0, "endurance": 0.15},  # game assumption
    "fmax": {"strength": 1.0},                     # game assumption
    "eff": {"technique": 1.0},                     # game assumption
}

# ---------------------------------------------------------------- per-athlete traits
RESPONDER_SIGMA = 0.4635  # fitted to HERITAGE_CV: CV of the cp gain in heritage_protocol = 0.53, 200 seeds
RESPONDER_RHO = 0.5      # game assumption: share of a general trainability factor across capacities
                         # (HERITAGE shows familial aggregation, 47% heritability; correlation not given)
TAU_SIGMA = 0.20         # game assumption: lognormal spread of individual detraining time constants
CEILING_JITTER = 0.05    # game assumption: lognormal spread of each capacity's ceiling (athlete profile)
K_RANGE = (0.05, 4.0)    # game assumption: responder factor clipped to avoid absurd outliers
# Untrained floor as a share of the adult ceiling (game assumption; no kayak data on untrained levels).
FLOOR_FRAC = {"cp": 0.55, "wprime": 0.55, "fmax": 0.50}
EFF_FLOOR = 0.85         # game assumption: lower end of the physiology.py eff range 0.85-1.0
EFF_MAX = 1.0            # game assumption: upper end of the eff range

# ---------------------------------------------------------------- age (all game assumptions)
PEAK_AGE = 21.0          # game assumption: youth factor 1 and maturation complete at 21
YOUTH_SLOPE_JUNIOR = 0.06   # game assumption: +6% gain rate per year below 21 (juniors adapt faster)
YOUTH_SLOPE_SENIOR = 0.04   # game assumption: -4% per year above 21
YOUTH_RANGE = (0.5, 1.4)
# Ceiling still rising with maturation: share of the adult ceiling missing per year below PEAK_AGE.
MATURATION = {"cp": 0.02, "wprime": 0.03, "fmax": 0.04, "eff": 0.0}   # game assumption
AGEING_START = 30.0
# Ceiling loss per year above 30. Keeps the old _age ordering (sprint 1.4, strength 1.0, endurance 0.6
# x 0.7%): fmax and wprime fall first, cp later (game assumption).
AGEING = {"wprime": 0.0098, "fmax": 0.0070, "cp": 0.0042, "eff": 0.0}

# ---------------------------------------------------------------- fitted constants (fit_constants)
PARAMS = {
    # Fade time constants (weeks).
    "tau": {"cp": 25.5784,         # fitted to detrain_rest_cp (Garcia-Pallares 2009, -7.9%)
            "wprime": 25.5784,     # game assumption: = tau cp (no W' detraining data found)
            "fmax": 38.3675,       # game assumption: 1.5 x tau cp (strength kept longer than aerobic power)
            "eff": 76.7351},       # game assumption: 3 x tau cp (technique fades slowly; old engine 4x)
    # Dose (reference weeks) that reaches 63% of the floor-to-ceiling range.
    "d0": {"cp": 0.2567,           # fitted to the reduced/rest loss ratio 3.9/7.9 (Garcia-Pallares 2009)
           "wprime": 0.2567,       # game assumption: = d0 cp
           "fmax": 0.5856,         # fitted so reduced training halves the rest loss for fmax as well
                                   # (game assumption by analogy with cp: ratio 3.9 / 7.9)
           "eff": 0.2567},         # game assumption: = d0 cp
    # Weekly share of the gap to the target closed by a median responder (k = 1) at youth 1, fresh 1.
    "rate": {"cp": 0.0711,         # fitted to season_tt (Matzka 2022, -4%)
             "wprime": 0.0711,     # game assumption: = rate cp (only one season target)
             "fmax": 0.2293,       # fitted to strength_1rm (Kristiansen 2023, +7.6%)
             "eff": 0.0711},       # game assumption: = rate cp
    "mask": 0.0854,                # fitted to taper (+2.5% K1 1000 m time)
}
TAPER_R0 = 0.6       # game assumption: ATL/CTL at or below this unmasks all fatigue (Bosquet: >60% volume
                     # cuts are not better than 41-60%, so further unloading should not add speed)
MASK_FRAC_MAX = 2.0  # game assumption: cap on the fatigue mask (2 x the steady-training mask)
CTL_MIN = 10.0       # game assumption: TRIMP/day floor so the ATL/CTL ratio cannot blow up
FRESH_BASE, FRESH_SLOPE, FRESH_RANGE = 1.15, 1 / 120.0, (0.4, 1.0)   # game assumption (engine slope)


# ---------------------------------------------------------------- traits
@dataclass(frozen=True)
class Traits:
    sex: str
    k: dict          # responder factor per capacity (median 1)
    tau: dict        # detraining time constant per capacity (weeks)
    ceiling: dict    # adult ceiling (hidden potential) per capacity
    floor: dict      # adult untrained floor per capacity


def potential_fraction(potential):
    """Adult ceiling as a share of the elite ceiling for a 0-100 potential (game assumption):
    potential 90 is about the elite reference, 100 is 5% better, 40 is 77%."""
    return 0.6 + 0.45 * max(0.0, min(100.0, potential)) / 100.0


def elite_ceiling(sex, params=None):
    """Adult ceiling whose equilibrium under the reference week is physiology.ELITE[sex]."""
    params = params or PARAMS
    e = ph.ELITE[sex]
    out = {}
    for c in CAPS:
        h = 1 - math.exp(-1.0 / params["d0"][c])
        x = getattr(e, c)
        if c == "eff":
            out[c] = min(EFF_MAX, EFF_FLOOR + (x - EFF_FLOOR) / h)
        else:
            f = FLOOR_FRAC[c]
            out[c] = x / (f + (1 - f) * h)     # x = C (f + (1 - f) h)
    return out


HEADROOM_MIN = 0.03   # game assumption: every adult ceiling is at least 3% above the starting level
FLOOR_OF_START = 0.9  # game assumption: the untrained floor is at most 90% of the starting level


def new_traits(rng, caps, age, sex, potential, params=None):
    """Hidden adaptation traits of a new athlete. adaptation.py owns these (athletes.py calls this).

    rng: random.Random; caps: the athlete's starting physiology.Capacities (e.g. from
    athletes.generate_physiology); potential: 0-100 (engine scale).
    - k: responder factor per capacity, lognormal with RESPONDER_SIGMA (fitted to HERITAGE) and a shared
      component (RESPONDER_RHO), clipped to K_RANGE.
    - tau: detraining time constant per capacity (weeks).
    - ceiling: adult ceiling. From potential: elite_ceiling x potential_fraction x (mass / elite
      mass)^(2/3) x jitter (allometry as athletes.ALLOMETRIC, game assumption), but never below the
      starting level (converted to its adult equivalent with age_factor) x (1 + HEADROOM_MIN), so
      ceiling_at(traits, c, age) >= the starting capacity.
    - floor: FLOOR_FRAC x ceiling, but at most FLOOR_OF_START x the adult-equivalent starting level.
    Draw order is fixed (replay depends on it): shared z, then per capacity in CAPS order: z, tau, jitter.
    """
    params = params or PARAMS
    frac = potential_fraction(potential)
    base = elite_ceiling(sex, params)
    size = (caps.mass_kg / ph.ELITE[sex].mass_kg) ** (2.0 / 3.0)
    shared = rng.gauss(0, 1)
    k, tau, ceiling, floor = {}, {}, {}, {}
    for c in CAPS:
        z = RESPONDER_RHO ** 0.5 * shared + (1 - RESPONDER_RHO) ** 0.5 * rng.gauss(0, 1)
        k[c] = min(K_RANGE[1], max(K_RANGE[0], math.exp(RESPONDER_SIGMA * z)))
        tau[c] = params["tau"][c] * math.exp(TAU_SIGMA * rng.gauss(0, 1))
        jitter = math.exp(CEILING_JITTER * rng.gauss(0, 1))
        start = getattr(caps, c)
        if c == "eff":
            from_pot = EFF_FLOOR + (base[c] - EFF_FLOOR) * frac * jitter
            ceiling[c] = min(EFF_MAX, max(from_pot, start + HEADROOM_MIN * (EFF_MAX - EFF_FLOOR)))
            ceiling[c] = max(ceiling[c], start)
            floor[c] = min(EFF_FLOOR, start)
        else:
            adult = start / age_factor(c, age)
            ceiling[c] = max(base[c] * frac * size * jitter, adult * (1 + HEADROOM_MIN))
            floor[c] = min(FLOOR_FRAC[c] * ceiling[c], FLOOR_OF_START * adult)
    return Traits(sex, k, tau, ceiling, floor)


def traits_from_athlete(a):
    """Rebuild Traits from an athlete dict made by athletes.generate_physiology:
    k from a["k"], and a["adapt_traits"] = [tau, ceiling, floor] (a list, so it stays JSON-safe)."""
    tau, ceiling, floor = a["adapt_traits"]
    return Traits(a.get("gender", a.get("sex")), dict(a["k"]), dict(tau), dict(ceiling), dict(floor))


def median_traits(sex, ceiling=None, age=None, params=None):
    """A median responder (k = 1, tau = fitted value) with the elite ceiling: used for fitting."""
    params = params or PARAMS
    ceiling = dict(ceiling or elite_ceiling(sex, params))
    floor = {c: (EFF_FLOOR if c == "eff" else FLOOR_FRAC[c] * ceiling[c]) for c in CAPS}
    return Traits(sex, {c: 1.0 for c in CAPS}, dict(params["tau"]), ceiling, floor)


# ---------------------------------------------------------------- age
def youth_factor(age):
    """Gain-rate multiplier: juniors adapt faster, masters slower (game assumption)."""
    if age < PEAK_AGE:
        v = 1 + YOUTH_SLOPE_JUNIOR * (PEAK_AGE - age)
    else:
        v = 1 - YOUTH_SLOPE_SENIOR * (age - PEAK_AGE)
    return max(YOUTH_RANGE[0], min(YOUTH_RANGE[1], v))


def age_factor(c, age):
    """Share of the adult ceiling available at this age (maturation below 21, ageing above 30)."""
    m = 1 - MATURATION[c] * max(0.0, PEAK_AGE - age)
    a = 1 - AGEING[c] * max(0.0, age - AGEING_START)
    return max(0.3, m * a)


def ceiling_at(traits, c, age):
    if c == "eff":
        return traits.ceiling[c]
    return traits.ceiling[c] * age_factor(c, age)


def floor_at(traits, c, age):
    if c == "eff":
        return traits.floor[c]
    return traits.floor[c] * age_factor(c, age)


# ---------------------------------------------------------------- dose
def raw_dose(stimulus):
    """Weekly stimulus (minutes per skill) -> raw dose per capacity in training.DOSE units."""
    s = {k: stimulus.get(k, 0.0) / tr.DOSE[k] for k in tr.DOSE}
    return {c: sum(w * s[k] for k, w in DOSE_MIX[c].items()) for c in CAPS}


_REF = {}


def reference_raw_dose():
    if "raw" not in _REF:
        _REF["raw"] = raw_dose(reference_programme_week()["stimulus"])
    return _REF["raw"]


def dose_from_stimulus(stimulus, minutes=None):
    """Weekly stimulus dict (simulate_week()["stimulus"]) -> dose per capacity, 1.0 = reference week.
    minutes is accepted for API symmetry with the week log; volume enters through the stimulus."""
    del minutes
    raw, ref = raw_dose(stimulus), reference_raw_dose()
    return {c: raw[c] / ref[c] for c in CAPS}


def dose_from_week(week):
    return dose_from_stimulus(week["stimulus"], week.get("minutes"))


def freshness_from_load(ctl, atl, tol):
    """Adaptation multiplier from the engine's fatigue index (0-100). Game assumption: same slope as
    the old engine rule, shifted so a rested athlete (fatigue 18) gets 1.0; never above 1."""
    fi = tr.fatigue_index(ctl, atl, tol)
    return max(FRESH_RANGE[0], min(FRESH_RANGE[1], FRESH_BASE - FRESH_SLOPE * fi))


# ---------------------------------------------------------------- the weekly update
def target_level(traits, c, dose, age, params=None):
    """Equilibrium level of capacity c under a steady weekly dose. The responder factor k scales the
    effective dose: a high responder unlocks more of the floor-to-ceiling range from the same work,
    a low responder less (everyone still approaches the ceiling at very high doses)."""
    params = params or PARAMS
    lo, hi = floor_at(traits, c, age), ceiling_at(traits, c, age)
    eff_dose = traits.k[c] * max(0.0, dose)
    return lo + (hi - lo) * (1 - math.exp(-eff_dose / params["d0"][c]))


def adapt_week(caps, traits, dose, freshness, age, params=None):
    """One week of adaptation. Pure: returns new Capacities (mass_kg unchanged)."""
    params = params or PARAMS
    youth = youth_factor(age)
    fresh = max(0.0, min(1.0, freshness))
    new = {}
    for c in CAPS:
        x = getattr(caps, c)
        lo, hi = floor_at(traits, c, age), ceiling_at(traits, c, age)
        t = target_level(traits, c, dose.get(c, 0.0), age, params)
        if t > x:
            step = min(1.0, traits.k[c] * params["rate"][c] * youth * fresh)
            x += step * (t - x)
        else:
            x -= (1 - math.exp(-1.0 / traits.tau[c])) * (x - t)
        new[c] = max(lo, min(hi, x))
    return replace(caps, **new)


def initial_capacities(traits, age, habitual=1.0, mass_kg=None, params=None):
    """Capacities at equilibrium with a habitual training dose (1.0 = reference week)."""
    vals = {c: target_level(traits, c, habitual, age, params) for c in CAPS}
    return ph.Capacities(mass_kg=mass_kg or ph.ELITE[traits.sex].mass_kg, **vals)


# ---------------------------------------------------------------- race-day fitness-fatigue offset
def performance_multiplier(ctl, atl, mask=None, r0=TAPER_R0):
    """Race-day power multiplier from the ATL/CTL balance (fitness-fatigue model).

    frac = (ATL/CTL - r0) / (1 - r0), clipped to [0, MASK_FRAC_MAX]; multiplier = 1 - mask * frac.
    Steady training (ATL = CTL) gives 1 - mask; a taper that brings ATL/CTL down to r0 unmasks it all.
    """
    mask = PARAMS["mask"] if mask is None else mask
    ratio = atl / max(ctl, CTL_MIN)
    frac = max(0.0, min(MASK_FRAC_MAX, (ratio - r0) / (1 - r0)))
    return 1 - mask * frac


def race_day_capacities(caps, multiplier):
    """Scale cp, wprime and fmax by the race-day multiplier (eff and mass unchanged)."""
    return replace(caps, **{c: getattr(caps, c) * multiplier for c in POWER_CAPS})


# ---------------------------------------------------------------- reference programme (Matzka 2022)
# published: Matzka et al. 2022 (Front Sports Act Living 3:788108): 12.3 +- 1.8 h/wk (water 6.5, strength
# 3.0, general endurance 2.1, other 0.6); 5.6 / 6.9 / 8.7 water sessions/wk; intensity 85/10/5 by heart
# rate. The sessions below are a game assumption built to match those numbers. training.py has no
# cross-training mode, so general endurance is modelled as easy zone 1 water work.
REF_LIBRARY = {
    "easy": {"mode": "water", "warmup_min": 10, "cooldown_min": 5,
             "sets": [{"reps": 1, "work_min": 35, "rest_min": 0, "zone": 2}]},
    "threshold": {"mode": "water", "warmup_min": 15, "cooldown_min": 10,
                  "sets": [{"reps": 4, "work_min": 12, "rest_min": 2, "zone": 4}]},
    "vo2": {"mode": "water", "warmup_min": 15, "cooldown_min": 10,
            "sets": [{"reps": 6, "work_min": 3, "rest_min": 2, "zone": 5},
                     {"reps": 8, "work_min": 0.5, "rest_min": 1.5, "zone": 6}]},
    "cross": {"mode": "water", "warmup_min": 0, "cooldown_min": 0,
              "sets": [{"reps": 1, "work_min": 63, "rest_min": 0, "zone": 1}]},
    "gym": {"mode": "gym", "warmup_min": 10, "cooldown_min": 5,
            "sets": [{"reps": 5, "work_min": 8, "rest_min": 2, "zone": 3}]},
    # Kristiansen 2023 TRAIN block: 3 heavy sessions/wk (24.5 bench-press sets/wk); game assumption.
    "gym_heavy": {"mode": "gym", "warmup_min": 10, "cooldown_min": 5,
                  "sets": [{"reps": 8, "work_min": 6, "rest_min": 3, "zone": 4}]},
    # Garcia-Pallares 2009 reduced training: 2 x 40 min endurance + 1 resistance session per week.
    "endurance40": {"mode": "water", "warmup_min": 0, "cooldown_min": 0,
                    "sets": [{"reps": 1, "work_min": 40, "rest_min": 0, "zone": 2}]},
}
WATER = ("easy", "threshold", "vo2")
REF_PLAN = {"week": [["easy", "gym"], ["threshold", "cross"], ["easy", "gym"], ["vo2"],
                     ["easy", "gym"], ["easy", "cross"], ["easy"]], "load": 1.0}
PLANS = {
    "reference": REF_PLAN,
    "rest": {"week": [[] for _ in range(7)], "load": 1.0},
    "reduced": {"week": [["endurance40"], [], ["gym"], [], ["endurance40"], [], []], "load": 1.0},
    "strength_train": {"week": [["easy", "gym_heavy"], ["threshold", "cross"], ["easy", "gym_heavy"], ["vo2"],
                                ["easy", "gym_heavy"], ["easy", "cross"], ["easy"]], "load": 1.0},
    "strength_main": {"week": [["easy", "gym"], ["threshold", "cross"], ["easy"], ["vo2"],
                               ["easy", "gym"], ["easy", "cross"], ["easy"]], "load": 1.0},
}
START_LOAD = 140.0   # game assumption: CTL = ATL (TRIMP/day) before a protocol, near the reference load


def reference_library():
    return {k: tr.clean_workout(w) for k, w in REF_LIBRARY.items()}


def plan(name, load=1.0):
    p = PLANS[name]
    return {"week": [list(d) for d in p["week"]], "load": load}


def reference_programme_week(gender="M", warmup_weeks=12):
    """simulate_week output for the Matzka reference week after warmup_weeks of the same week
    (steady CTL/ATL). week["stimulus"] is the stimulus dict; also minutes, weekly_trimp, mean_daily."""
    lib = reference_library()
    ctl = atl = START_LOAD
    hist = [START_LOAD * 7] * 3
    week = None
    for _ in range(warmup_weeks + 1):
        week = tr.simulate_week(REF_PLAN, lib, gender, ctl, atl, hist)
        ctl, atl, hist = week["ctl"], week["atl"], week["history"]
    return week


def zone_split(plan_dict=REF_PLAN, library=None):
    """Heart-rate time in the 3-zone model (Matzka: Z1 < LT1, Z2 between, Z3 > LT2) for non-gym sessions.
    Toolkit zones 1-3, rests, warm-ups -> Z1; zone 4 -> Z2; zones 5-6 -> Z3 (game assumption, based on
    research.md: 2 mmol/L at about 88% and 4 mmol/L at about 95% of max heart rate). Also returns hours
    and water sessions."""
    lib = library or reference_library()
    z = [0.0, 0.0, 0.0]
    total = 0.0
    water = 0
    for day in plan_dict["week"]:
        for name in day:
            w = lib[name]
            total += tr.duration(w)
            if w["mode"] == "gym":
                continue
            water += name in WATER
            z[0] += w["warmup_min"] + w["cooldown_min"]
            for s in w["sets"]:
                work, rest = s["reps"] * s["work_min"], (s["reps"] - 1) * s["rest_min"]
                z[0] += rest
                z[0 if s["zone"] <= 3 else 1 if s["zone"] == 4 else 2] += work
    n = sum(z)
    return {"split": [100 * v / n for v in z], "hours": total / 60.0, "water_sessions": water}


# ---------------------------------------------------------------- protocols
@dataclass
class State:
    caps: ph.Capacities
    age: float
    ctl: float = START_LOAD
    atl: float = START_LOAD
    history: tuple = (START_LOAD * 7,) * 3


def run_weeks(state, traits, plans, params=None, physio=1):
    """Run a list of plans (one per week) through training.simulate_week and adapt_week."""
    params = params or PARAMS
    lib = reference_library()
    for p in plans:
        week = tr.simulate_week(p, lib, traits.sex, state.ctl, state.atl, list(state.history))
        ctl, atl = week["ctl"], week["atl"]
        tol = tr.tolerance(int(state.age), physio, traits.sex)
        fresh = freshness_from_load(ctl, atl, tol)
        caps = adapt_week(state.caps, traits, dose_from_week(week), fresh, state.age, params)
        state = State(caps, state.age + 1 / 52.0, ctl, atl, tuple(week["history"]))
    return state


def _pct(a, b):
    return 100.0 * (b / a - 1.0)


def steady_state(traits, age, habitual_plan, params=None, weeks=16):
    """Start at the equilibrium of the plan's dose, then run weeks of it so CTL/ATL settle too."""
    params = params or PARAMS
    week = tr.simulate_week(habitual_plan, reference_library(), traits.sex, START_LOAD, START_LOAD,
                            [START_LOAD * 7] * 3)
    d = dose_from_week(week)
    vals = {c: target_level(traits, c, d[c], age, params) for c in CAPS}
    caps = ph.Capacities(mass_kg=ph.ELITE[traits.sex].mass_kg, **vals)
    return run_weeks(State(caps, age), traits, [habitual_plan] * weeks, params)


def detraining_protocol(params=None, traits=None):
    """Garcia-Pallares 2009: world-class men aged 25 in normal (reference) training, then 5 weeks of
    rest or of reduced training. Returns % changes of cp and fmax."""
    params = params or PARAMS
    traits = traits or median_traits("M", params=params)
    s0 = steady_state(traits, 25.2, plan("reference"), params)
    out = {}
    for name in ("rest", "reduced"):
        s1 = run_weeks(s0, traits, [plan(name)] * 5, params)
        for c in CAPS:
            out[f"{name}_{c}"] = _pct(getattr(s0.caps, c), getattr(s1.caps, c))
    return out


def strength_protocol(params=None, traits=None):
    """Kristiansen 2023: national paddlers (men 18.6 y) on normal paddling plus 2 gym sessions/wk
    (equilibrium), then 6 weeks with 3 heavy sessions (TRAIN) or the same 2 sessions (MAIN)."""
    params = params or PARAMS
    traits = traits or median_traits("M", params=params)
    s0 = steady_state(traits, 18.6, plan("strength_main"), params)
    out = {}
    for name, key in (("strength_train", "train"), ("strength_main", "main")):
        s1 = run_weeks(s0, traits, [plan(name)] * 6, params)
        t0 = ph.race_time([s0.caps], "K1", 200, "M")
        t1 = ph.race_time([s1.caps], "K1", 200, "M")
        d_f = _pct(s0.caps.fmax, s1.caps.fmax)
        d_t = _pct(t0, t1)
        out[f"{key}_fmax"] = d_f
        out[f"{key}_200m"] = d_t
        if key == "train":
            out["elasticity_200"] = -d_t / d_f * 1.4 if d_f else 0.0
    return out


def taper_protocol(params=None, traits=None):
    """2-week taper (Bosquet 2007 design): reference training, then volume x0.6 and x0.4 (mean -50%,
    exponential-like) with the same sessions, so intensity and frequency are kept. Performance = K1 1000 m
    time with race-day capacities. Also returns a 2-week full-rest comparison."""
    params = params or PARAMS
    traits = traits or median_traits("M", params=params)
    s0 = steady_state(traits, 25.0, plan("reference"), params)

    def perf(s):
        m = performance_multiplier(s.ctl, s.atl, params["mask"])
        return ph.race_time([race_day_capacities(s.caps, m)], "K1", 1000, "M")

    t0 = perf(s0)
    taper = run_weeks(s0, traits, [plan("reference", 0.6), plan("reference", 0.4)], params)
    rest = run_weeks(s0, traits, [plan("rest")] * 2, params)
    return {"taper": -_pct(t0, perf(taper)), "rest2": -_pct(t0, perf(rest)),
            "multiplier_before": performance_multiplier(s0.ctl, s0.atl, params["mask"]),
            "multiplier_after": performance_multiplier(taper.ctl, taper.atl, params["mask"])}


SEASON_WEEKS = 36        # published: Matzka 2022 monitored 34-37 weeks (Dec 2019 - Aug 2020)
PREV_HABITUAL = 0.6      # game assumption: the juniors' previous year was 60% of the reference load
TRANSITION_WEEKS = 3     # game assumption: 3 weeks of rest between seasons
JUNIOR_AGE = 16.9        # published: Matzka 2022, age 16.9 +- 2.1


def season_protocol(params=None, traits=None, sex="M"):
    """Matzka 2022: juniors at equilibrium with a lighter previous year, 3 weeks off, then 36 weeks of
    the reference week. Returns % change of the 1500 m time trial (CP-based K1 race_time over 1500 m)
    and of each capacity."""
    params = params or PARAMS
    traits = traits or median_traits(sex, params=params)
    age0 = JUNIOR_AGE - (SEASON_WEEKS + TRANSITION_WEEKS) / 52.0
    s = steady_state(traits, age0, plan("reference", PREV_HABITUAL), params)
    s = run_weeks(s, traits, [plan("rest")] * TRANSITION_WEEKS, params)
    s1 = run_weeks(s, traits, [plan("reference")] * SEASON_WEEKS, params)
    t0 = ph.race_time([s.caps], "K1", 1500, traits.sex)
    t1 = ph.race_time([s1.caps], "K1", 1500, traits.sex)
    out = {"season_tt": _pct(t0, t1), "t0": t0, "t1": t1}
    for c in CAPS:
        out[c] = _pct(getattr(s.caps, c), getattr(s1.caps, c))
    return out


HERITAGE_WEEKS = 20      # published: Bouchard et al. 1999, 20 weeks of endurance training
HERITAGE_AGE = 35.0      # game assumption: middle of HERITAGE's adult age range (sedentary adults)
PLANS["heritage"] = {"week": [["easy"], [], ["easy"], [], ["easy"], [], []], "load": 1.0}
# game assumption: 3 x 50 min aerobic sessions/wk, similar to HERITAGE's 3 sessions/wk of up to 50 min


def heritage_protocol(params=None, traits=None, sex="M"):
    """Sedentary adult (at the untrained floor) doing 3 aerobic sessions/wk for 20 weeks. % changes."""
    params = params or PARAMS
    traits = traits or median_traits(sex, params=params)
    s = steady_state(traits, HERITAGE_AGE, plan("rest"), params, weeks=4)
    s1 = run_weeks(s, traits, [plan("heritage")] * HERITAGE_WEEKS, params)
    return {c: _pct(getattr(s.caps, c), getattr(s1.caps, c)) for c in CAPS}


def _cv(v):
    return statistics.pstdev(v) / statistics.fmean(v)


def responder_spread(n=200, sex="M", params=None, potential=85, season=True):
    """n seeded athletes (random traits). heritage_cp_cv: CV of the cp gain in the HERITAGE-like
    protocol (fitted to HERITAGE_CV). With season=True also the Matzka season: CV of the cp gain and of
    the 1500 m time-trial improvement."""
    params = params or PARAMS
    her, cp, tt = [], [], []
    for seed in range(n):
        start = initial_capacities(median_traits(sex, params=params), JUNIOR_AGE, PREV_HABITUAL)
        traits = new_traits(random.Random(f"adapt|{seed}"), start, JUNIOR_AGE, sex, potential, params)
        her.append(heritage_protocol(params, traits, sex)["cp"])
        if season:
            r = season_protocol(params, traits, sex)
            cp.append(r["cp"])
            tt.append(-r["season_tt"])
    out = {"heritage_cp_cv": _cv(her), "heritage_cp_mean": statistics.fmean(her),
           "heritage_cp_min": min(her), "heritage_cp_max": max(her)}
    if season:
        out.update(season_cp_cv=_cv(cp), season_tt_cv=_cv(tt), season_tt_mean=-statistics.fmean(tt),
                   season_tt_fastest=-max(tt), season_tt_slowest=-min(tt))
    return out


# ---------------------------------------------------------------- fitting (deterministic)
def _golden(f, lo, hi, iters=60):
    return ph._golden(f, lo, hi, iters)


def _with(params, group, cap, value):
    p = {k: (dict(v) if isinstance(v, dict) else v) for k, v in params.items()}
    if cap is None:
        p[group] = value
    else:
        p[group][cap] = value
    return p


def fit_constants(passes=3, fit_sigma=True, verbose=False):
    """Refit PARAMS (and RESPONDER_SIGMA) to the targets by coordinate-wise golden-section search.

    Order per pass: tau cp (rest), d0 cp (reduced), d0 fmax (same rest/reduced ratio as cp), rate fmax
    (Kristiansen TRAIN), rate cp (Matzka season, median responder), mask (taper). Tied constants
    (wprime, eff, tau fmax/eff) follow their game-assumption rules. Then the responder sigma is fitted
    so the season cp-gain CV over 200 seeds equals HERITAGE_CV. Returns (params, sigma).
    """
    global RESPONDER_SIGMA
    p = {k: (dict(v) if isinstance(v, dict) else v) for k, v in PARAMS.items()}

    def tie(p):
        p["tau"]["wprime"] = p["tau"]["cp"]
        p["tau"]["fmax"] = 1.5 * p["tau"]["cp"]
        p["tau"]["eff"] = 3.0 * p["tau"]["cp"]
        p["d0"]["wprime"] = p["d0"]["eff"] = p["d0"]["cp"]
        p["rate"]["wprime"] = p["rate"]["eff"] = p["rate"]["cp"]
        return p

    def sq(v):
        return v * v

    ratio = TARGETS["detrain_reduced_cp"] / TARGETS["detrain_rest_cp"]
    for i in range(passes):
        p = tie(p)

        # The rest loss is not monotone in d0 (d0 also moves the elite ceiling), but the
        # reduced/rest loss ratio is, so d0 is fitted to the ratio and tau to the rest loss.
        def loss_ratio(v, cap):
            q = tie(_with(p, "d0", cap, v)) if cap == "cp" else _with(p, "d0", cap, v)
            r = detraining_protocol(q)
            return sq(r[f"reduced_{cap}"] / r[f"rest_{cap}"] - ratio)
        p = tie(_with(p, "d0", "cp", _golden(lambda v: loss_ratio(v, "cp"), 0.05, 2.0)))
        p = tie(_with(p, "tau", "cp", _golden(
            lambda v: sq(detraining_protocol(tie(_with(p, "tau", "cp", v)))["rest_cp"]
                         - TARGETS["detrain_rest_cp"]), 3.0, 150.0)))
        p = _with(p, "d0", "fmax", _golden(lambda v: loss_ratio(v, "fmax"), 0.05, 2.0))
        p = _with(p, "rate", "fmax", _golden(
            lambda v: sq(strength_protocol(_with(p, "rate", "fmax", v))["train_fmax"]
                         - TARGETS["strength_1rm"]), 0.005, 0.6))
        p = tie(_with(p, "rate", "cp", _golden(
            lambda v: sq(season_protocol(tie(_with(p, "rate", "cp", v)))["season_tt"]
                         - TARGETS["season_tt"]), 0.002, 0.5)))
        p = _with(p, "mask", None, _golden(
            lambda v: sq(taper_protocol(_with(p, "mask", None, v))["taper"] - TARGETS["taper"]), 0.0, 0.3))
        if verbose:
            print("pass", i + 1, p)
    sigma = RESPONDER_SIGMA
    if fit_sigma:
        old = RESPONDER_SIGMA

        def cv_err(s):
            global RESPONDER_SIGMA
            RESPONDER_SIGMA = s
            return sq(responder_spread(200, params=p, season=False)["heritage_cp_cv"] - HERITAGE_CV)
        try:
            sigma = _golden(cv_err, 0.1, 1.5, iters=30)
        finally:
            RESPONDER_SIGMA = old
    return p, sigma


def calibration_table(params=None):
    params = params or PARAMS
    d = detraining_protocol(params)
    s = strength_protocol(params)
    t = taper_protocol(params)
    m = season_protocol(params)
    rows = [
        ("Detraining 5 wk rest: cp (power at VO2max)", TARGETS["detrain_rest_cp"], d["rest_cp"], PASS["detrain_rest_cp"]),
        ("Detraining 5 wk reduced: cp", TARGETS["detrain_reduced_cp"], d["reduced_cp"], PASS["detrain_reduced_cp"]),
        ("Detraining 5 wk rest: fmax (assumed tau)", None, d["rest_fmax"], None),
        ("Detraining 5 wk reduced: fmax", None, d["reduced_fmax"], None),
        ("Strength 6 wk TRAIN: fmax (1RM)", TARGETS["strength_1rm"], s["train_fmax"], PASS["strength_1rm"]),
        ("Strength 6 wk TRAIN: 200 m time", TARGETS["strength_200m"], s["train_200m"], None),
        ("Strength elasticity (% per 1.4% 1RM)", 0.3, s["elasticity_200"], PASS["elasticity_200"]),
        ("Strength 6 wk MAIN: fmax", TARGETS["strength_main_1rm"], s["main_fmax"], None),
        ("Taper 2 wk: K1 1000 m faster by", TARGETS["taper"], t["taper"], PASS["taper"]),
        ("Rest 2 wk instead: faster by", None, t["rest2"], None),
        ("Season 1500 m TT", TARGETS["season_tt"], m["season_tt"], PASS["season_tt"]),
    ]
    return rows


def report(params=None):
    for name, target, sim, band in calibration_table(params):
        tgt = "-" if target is None else f"{target:+.2f}"
        b = "-" if band is None else f"{band[0]:+.2f} to {band[1]:+.2f}"
        ok = "" if band is None else ("PASS" if band[0] <= sim <= band[1] else "FAIL")
        print(f"{name:45s} target {tgt:>7s}  sim {sim:+7.2f}  band {b:18s} {ok}")
    r = responder_spread()
    print("responder spread over 200 seeds:", {k: round(v, 3) for k, v in r.items()})
    z = zone_split()
    print("reference week:", {k: (round(v, 2) if not isinstance(v, list) else [round(x, 1) for x in v])
                               for k, v in z.items()})


if __name__ == "__main__":
    if "--fit" in sys.argv:
        fitted, sig = fit_constants(verbose=True)
        print("PARAMS =", fitted)
        print("RESPONDER_SIGMA =", round(sig, 4))
        report(fitted)
    else:
        report()
