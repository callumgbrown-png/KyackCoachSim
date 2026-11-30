"""Generate one athlete's hidden physiology and character (measurement layer, plan item A).

Not wired into engine.py yet. Standard library only. The engine is expected to call
    generate_physiology(world.rng("physio", cid, aid), gender, age, potential)
and merge the returned dict into the athlete. Every value it returns is HIDDEN from coaches except
height and sitting height (a coach can measure them; see monitoring.OBSERVABLE). Coaches see only
measurements made by monitoring.py.

Parameters come from data/athlete_norms.json (the user's lab dataset, analysed in
docs/research/athlete-data.md) when that file exists; PLACEHOLDER_NORMS below are used for any key
it lacks. Every constant is labelled 'published: <citation>', "from user's lab dataset (n=...)" or
'game assumption'.

Returned keys
-------------
Body and heart rate
- height_cm, sitting_height_cm, mass_kg
- rest_hr: true morning resting HR (bpm). The coach sees monitoring.morning_hr, a noisy reading.
- max_hr: true maximum HR (bpm). The coach sees only HR peaks reached in tests.
- hr_offset: individual %HRR offset vs the toolkit zone midpoints in aerobic zones (Z1-Z3): the
  athlete's real heart rate sits this far (fraction of HR reserve) above (+) or below (-) the
  prescribed zone midpoint. hr_offset_thr is the same in threshold zones (Z4-Z5).
  monitoring.zone_offset() blends the two by intensity.
- phv_age: true age at peak height velocity (years); drives growth. The coach can only estimate
  it with monitoring.maturity_offset (Mirwald 2002).
Capacities (physiology.Capacities fields; see capacities())
- cp (W), wprime (J), fmax (W), eff (0.85-1.0). mass_kg doubles as the Capacities mass.
Hidden traits
- trust (0-100): how much the athlete trusts the coach at the start. Low trust makes reticent
  athletes under-report problems in check-ins (monitoring.check_in) and, from Phase 4, lowers
  session compliance. The engine may move it with coaching quality.
- reticence (0-1): how strongly the athlete plays problems down in wellness check-ins when trust is
  below 60 (monitoring.check_in: hiding = max(0, (60 - trust)/60) * reticence).
- rpe_bias (RPE points): personal use of the 1-10 effort scale; added to every session RPE, so
  session-RPE load is valid within an athlete but offset between athletes.
- press_ratio (~1): personal bench press / bench pull balance; multiplies the reported bench press.
- lever (~1): limb-length leverage; multiplies both gym lifts, so gym kilograms are not a direct
  read of on-water peak power (fmax).
- k: responsiveness per capacity {cp, wprime, fmax, eff} (responders and non-responders, plan
  Phase 2). Drawn by adaptation.new_traits (adaptation.py owns the responder traits; spread fitted
  to HERITAGE, see docs/adaptation.md). Scales the rate and effective dose of training adaptation.
- adapt_traits: [tau_detrain, ceiling, floor], three dicts per capacity from adaptation.new_traits:
  detraining time constant (weeks), adult ceiling (hidden potential, always >= the starting
  capacity) and untrained floor. Stored as a list (JSON-safe) and decoded by
  adaptation.traits_from_athlete(a), which takes k from a["k"].
- recovery (~1): personal fatigue-decay speed; the engine multiplies the ATL time constant by
  1/recovery (plan Phase 2/REALISM_PROMPT area 2: individual fitness-fatigue time constants).
"""
import json
import math
import os
from dataclasses import fields

import adaptation as ad
import physiology as ph

NORMS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "athlete_norms.json")

# Used only for keys missing from data/athlete_norms.json. Values were computed by this module's
# author from data/raw/Data_Summary.xlsx (test-level, before the duplicate cleaning in
# docs/research/athlete-data.md) and are labelled PLACEHOLDER so they are never mistaken for the
# cleaned analysis.
PLACEHOLDER_NORMS = {
    "male_kayak": {
        "height_m": {"mean": 1.82, "sd": 0.053},                  # PLACEHOLDER, kayak tests (n=54)
        "mass_kg_given_height": {"intercept_at_1.81": 77.8, "slope_kg_per_m": 76.8,
                                 "resid_sd": 7.3, "clip": [60, 95]},  # PLACEHOLDER (n=659 men)
        "max_hr": {"a": 207.5, "b": 0.588, "resid_sd": 8.0},       # PLACEHOLDER (n=652 men)
        "hrr_offset_sd": {"recommended": {"threshold_zones_Z4": 0.048,
                                          "aerobic_zones_Z2_Z3": 0.048},
                          "correlation_lt_with_2mmol_offset": 0.0},  # PLACEHOLDER kayak (n=53 tests)
        "test_retest": {"cv_pct": {"max_hr": 2.3, "mass": 1.4}},
    },
    "female_over_male_ratio": {
        "recommended": {"height_m": 0.925, "mass_kg": 0.80, "max_hr": 0.99},  # PLACEHOLDER pooled
    },
    "junior_under19_vs_19plus_male_kayak": {
        "ratio_under19_over_19plus": {"mass": 0.93, "lt_power": 0.90, "peak_power": 0.88},
    },
}


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def load_norms(path=NORMS_PATH):
    """Norms from data/athlete_norms.json over PLACEHOLDER_NORMS. Returns (norms, source)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return _merge(PLACEHOLDER_NORMS, data), "data/athlete_norms.json"
    except (OSError, ValueError):
        return PLACEHOLDER_NORMS, "PLACEHOLDER_NORMS (data/athlete_norms.json missing)"


NORMS, NORMS_SOURCE = load_norms()
_MK = NORMS["male_kayak"]
_FM = NORMS["female_over_male_ratio"]["recommended"]
_JR = NORMS["junior_under19_vs_19plus_male_kayak"]["ratio_under19_over_19plus"]

# ---------------------------------------------------------------- body
HEIGHT_M = {"M": (_MK["height_m"]["mean"], _MK["height_m"]["sd"])}   # from user's lab dataset (n=28)
HEIGHT_M["W"] = (HEIGHT_M["M"][0] * _FM["height_m"], HEIGHT_M["M"][1] * _FM["height_m"])
# ^ women = men x F/M height ratio 0.934, keeping the male CV: from user's lab dataset
#   (rowing, cycling, running; 380 male and 116 female athletes; no female kayakers)
_MASS = _MK["mass_kg_given_height"]   # mass = 75.7 + 54.1 (h - 1.81) + N(0, 7.3): user's lab dataset (n=28)
MASS_CLIP_M = tuple(_MASS["clip"])    # from user's lab dataset (n=28): observed range 60-91 kg
FEMALE_MASS_RATIO = _FM["mass_kg"]    # 0.84, from user's lab dataset (pooled sports, see above)
SITTING_RATIO = {"M": (0.520, 0.012), "W": (0.528, 0.012)}  # game assumption: adult sitting height /
                                                            # stature, typical anthropometric values
PHV_AGE = {"M": (13.8, 0.9), "W": (11.8, 0.9)}   # game assumption: mean (SD) age at peak height
                                                 # velocity; typical textbook values, not verified
HEIGHT_FRAC_AT_PHV = 0.92        # game assumption: fraction of adult stature reached at PHV
PRE_PHV_FRAC_PER_YEAR = 0.035    # game assumption: stature fraction gained per year before PHV
POST_PHV_TAU = 1.5               # game assumption: years for the post-PHV gap to shrink by 1/e

# ---------------------------------------------------------------- heart rate
MAX_HR = {"M": (_MK["max_hr"]["a"], _MK["max_hr"]["b"], _MK["max_hr"]["resid_sd"])}
# ^ max_hr = 209 - 0.65 age + N(0, 8.5): from user's lab dataset (kayak n=28; slope from 401 men)
MAX_HR["W"] = (MAX_HR["M"][0] * _FM["max_hr"], MAX_HR["M"][1] * _FM["max_hr"], MAX_HR["M"][2])
# ^ women = men x F/M ratio 1.00 (recommended): from user's lab dataset (pooled sports). The
#   dataset's own female fit (209.9 - 0.70 age, n=116) differs by under 1 bpm at ages 15-30.
REST_HR = {"M": (55.0, 6.0), "W": (58.0, 6.0)}   # game assumption: the lab data has no morning
# resting HR (its 0 W baseline, 72 +/- 11 bpm, is a pre-test value; docs/research/athlete-data.md).
# 55 bpm is the value the dataset analysis assumes for %HRR; women +3 bpm is a game assumption.
REST_HR_CLIP = (40.0, 75.0)      # game assumption
_OFF = _MK["hrr_offset_sd"]
HR_OFFSET_SD_AEROBIC = _OFF["recommended"]["aerobic_zones_Z2_Z3"]   # 0.09: from user's lab dataset
HR_OFFSET_SD_THRESHOLD = _OFF["recommended"]["threshold_zones_Z4"]  # 0.03: (28 athletes, 56 tests),
                                       # between-athlete SD of %HRR at 2 mmol/L and at LT
HR_OFFSET_CORR = _OFF.get("correlation_lt_with_2mmol_offset", 0.0)  # 0.35: same source
HR_OFFSET_VO2_CORR = _OFF.get("correlation_with_vo2max", {}).get("lt", 0.0)  # 0.51: user's lab
# dataset (n=28): athletes with a higher VO2max reach LT at a higher %HRR. Applied here as the
# correlation between the aerobic offset draw and the cp shape draw (game assumption: cp stands in
# for VO2max).
HR_OFFSET_CLIP_SD = 2.5          # game assumption: no athlete beyond 2.5 SD

# ---------------------------------------------------------------- capacities
# Club level: Wang & Zhao 2023 (Front Physiol 14:1259152) club vs international men, 1000 m
# 246.8 vs 225.1 s (Dansprint ergometer, published). Time ratio 1.096; with cubic drag that is about
# 0.76 x power. CLUB_FRAC is the share of the elite profile (physiology.ELITE) that a senior club
# athlete of potential 60 holds; CLUB_FRAC and the slope are game assumptions, tuned so that such a
# man (mean body) is about 1.096 x the elite K1 1000 time (checked in test_measure).
CLUB_FRAC = 0.825                # game assumption, tuned (see above)
POTENTIAL_REF = 60.0             # game assumption: engine potential of a typical club senior
FRAC_PER_POTENTIAL = 0.0055      # game assumption: potential 95 -> about 0.99 of elite
FRAC_CLIP = (0.45, 1.02)         # game assumption
# Under-19 male kayakers vs 19+: LT power x0.89, peak power x0.865, mass x0.925 (from user's lab
# dataset, 7 vs 23 athletes, weak). Applied fully at JUNIOR_REF_AGE and phased out by ADULT_AGE.
JUNIOR_REF_AGE = 17.5            # game assumption: about the mean age of that under-19 group
ADULT_AGE = 21.0                 # game assumption
YOUTH_DROP_PER_YEAR = 0.06       # game assumption: further power loss per year below JUNIOR_REF_AGE
VETERAN_AGE, VETERAN_DROP = 30.0, 0.007   # game assumption: -0.7% power per year after 30
ALLOMETRIC = 2.0 / 3.0           # game assumption: power scales with (mass / elite mass)^(2/3)
SHAPE_SD = {"cp": 0.05, "wprime": 0.10, "fmax": 0.08}   # game assumption: individual profile shape
                                                        # (sprinter vs endurance type), lognormal
EFF_BASE, EFF_PER_POTENTIAL, EFF_SD = 0.905, 0.0012, 0.012   # game assumption: club technique
EFF_JUNIOR_DROP = 0.004          # game assumption: per year below ADULT_AGE
EFF_CLIP = (0.85, 0.975)         # game assumption (Capacities.eff range 0.85-1.0; elite 0.98)

# ---------------------------------------------------------------- hidden traits (all game assumptions)
TRUST = (55.0, 12.0, 15.0, 90.0)          # mean, sd, min, max
RETICENCE = (2.0, 3.0)                    # Beta(a, b): mean 0.4
RPE_BIAS_SD = 0.5                         # RPE points
PRESS_RATIO_SD, LEVER_SD = 0.06, 0.05
# Responsiveness k, detraining tau and ceilings are drawn by adaptation.new_traits (owned there).
RECOVERY_SD = 0.10

HIDDEN_KEYS = ("rest_hr", "max_hr", "hr_offset", "hr_offset_thr", "phv_age", "cp", "wprime", "fmax",
               "eff", "mass_kg", "trust", "reticence", "rpe_bias", "press_ratio", "lever", "k",
               "recovery", "adapt_traits")


def _clip(v, lo, hi):
    return max(lo, min(hi, v))


def _clipped_gauss(rng, mean, sd, lo, hi):
    return _clip(rng.gauss(mean, sd), lo, hi)


def stature_fraction(age, phv_age):
    """Share of adult stature reached at this age (game assumption, see constants)."""
    off = age - phv_age
    if off < 0:
        return max(0.6, HEIGHT_FRAC_AT_PHV + PRE_PHV_FRAC_PER_YEAR * off)
    return 1.0 - (1.0 - HEIGHT_FRAC_AT_PHV) * math.exp(-off / POST_PHV_TAU)


def age_power_factor(age, kind="cp"):
    """Fraction of adult power at this age (lab data anchor at 17.5, game-assumption shape)."""
    junior = {"cp": _JR["lt_power"], "wprime": _JR["peak_power"], "fmax": _JR["peak_power"]}[kind]
    if age >= ADULT_AGE:
        f = 1.0 - VETERAN_DROP * max(0.0, age - VETERAN_AGE)
    elif age >= JUNIOR_REF_AGE:
        f = junior + (1.0 - junior) * (age - JUNIOR_REF_AGE) / (ADULT_AGE - JUNIOR_REF_AGE)
    else:
        f = junior * (1.0 - YOUTH_DROP_PER_YEAR * (JUNIOR_REF_AGE - age))
    return max(0.3, f)


def age_mass_factor(age):
    """Mass at a given stature relative to adults (lab data x0.925 at 17.5, game-assumption ramp)."""
    if age >= ADULT_AGE:
        return 1.0
    j = _JR["mass"]
    return j + (1.0 - j) * max(0.0, age - JUNIOR_REF_AGE) / (ADULT_AGE - JUNIOR_REF_AGE)


def club_fraction(potential):
    return _clip(CLUB_FRAC + FRAC_PER_POTENTIAL * (potential - POTENTIAL_REF), *FRAC_CLIP)


def generate_physiology(rng, sex, age, potential):
    """Hidden physiology and traits for one athlete. sex 'M' or 'W'; age in years; potential 0-100.

    Draw order is fixed (replay depends on it): body, heart rate, capacities, traits.
    """
    if sex not in ("M", "W"):
        raise ValueError("sex must be 'M' or 'W'")
    # body
    phv_age = rng.gauss(*PHV_AGE[sex])
    adult_h = rng.gauss(*HEIGHT_M[sex]) * 100.0
    height = adult_h * stature_fraction(age, phv_age)
    sit_ratio = rng.gauss(*SITTING_RATIO[sex])
    male_h = adult_h / (_FM["height_m"] if sex == "W" else 1.0)   # male-equivalent stature
    mass_m = (_MASS["intercept_at_1.81"] + _MASS["slope_kg_per_m"] * (male_h / 100.0 - 1.81)
              + rng.gauss(0.0, _MASS["resid_sd"]))
    mass_m = _clip(mass_m, *MASS_CLIP_M)
    mass = mass_m * (FEMALE_MASS_RATIO if sex == "W" else 1.0)
    mass *= (height / adult_h) ** 2 * age_mass_factor(age)   # shorter growing athletes are lighter
    # heart rate
    a, b, sd = MAX_HR[sex]
    max_hr = a - b * age + rng.gauss(0.0, sd)
    rest_hr = _clipped_gauss(rng, *REST_HR[sex], *REST_HR_CLIP)
    z1, z2 = rng.gauss(0, 1), rng.gauss(0, 1)
    c = HR_OFFSET_CLIP_SD
    hr_offset = HR_OFFSET_SD_AEROBIC * _clip(z1, -c, c)
    z_thr = HR_OFFSET_CORR * z1 + math.sqrt(max(0.0, 1 - HR_OFFSET_CORR ** 2)) * z2
    hr_offset_thr = HR_OFFSET_SD_THRESHOLD * _clip(z_thr, -c, c)
    # capacities
    elite = ph.ELITE[sex]
    frac = club_fraction(potential)
    size = (mass / elite.mass_kg) ** ALLOMETRIC
    caps = {}
    for kind in ("cp", "wprime", "fmax"):
        z = rng.gauss(0.0, 1.0)
        if kind == "cp":
            z = HR_OFFSET_VO2_CORR * z1 + math.sqrt(1 - HR_OFFSET_VO2_CORR ** 2) * z
        shape = math.exp(SHAPE_SD[kind] * z)
        caps[kind] = getattr(elite, kind) * frac * size * age_power_factor(age, kind) * shape
    eff = (EFF_BASE + EFF_PER_POTENTIAL * (potential - POTENTIAL_REF)
           - EFF_JUNIOR_DROP * max(0.0, ADULT_AGE - age) + rng.gauss(0.0, EFF_SD))
    eff = _clip(eff, *EFF_CLIP)
    # hidden traits
    trust = _clipped_gauss(rng, *TRUST)
    reticence = rng.betavariate(*RETICENCE)
    rpe_bias = rng.gauss(0.0, RPE_BIAS_SD)
    press_ratio = rng.gauss(1.0, PRESS_RATIO_SD)
    lever = rng.gauss(1.0, LEVER_SD)
    start = ph.Capacities(caps["cp"], caps["wprime"], caps["fmax"], eff, mass)
    traits = ad.new_traits(rng, start, age, sex, potential)
    recovery = _clip(rng.gauss(1.0, RECOVERY_SD), 0.7, 1.3)
    return {
        "height_cm": round(height, 1), "sitting_height_cm": round(height * sit_ratio, 1),
        "mass_kg": mass, "rest_hr": rest_hr, "max_hr": max_hr,
        "hr_offset": hr_offset, "hr_offset_thr": hr_offset_thr, "phv_age": phv_age,
        "cp": caps["cp"], "wprime": caps["wprime"], "fmax": caps["fmax"], "eff": eff,
        "trust": trust, "reticence": reticence, "rpe_bias": rpe_bias,
        "press_ratio": press_ratio, "lever": lever, "k": dict(traits.k), "recovery": recovery,
        "adapt_traits": [dict(traits.tau), dict(traits.ceiling), dict(traits.floor)],
    }


def capacities(a):
    """physiology.Capacities from an athlete dict (flat keys cp, wprime, fmax, eff, mass_kg)."""
    return ph.Capacities(**{f.name: a[f.name] for f in fields(ph.Capacities)})
