"""Physiological race-time model for sprint kayak (Phase 2, item B of docs/realism-plan.md).

Not wired into engine.py yet. Standard library only, deterministic.

Model
-----
1. Race power for a maximal effort lasting t seconds (critical-power model, Monod & Scherrer 1965):
       P_cp(t) = cp + wprime / t
   capped by peak power fmax with a *smooth* minimum (see "Spec change" below):
       P(t) = (P_cp(t)**-n + fmax**-n) ** (-1/n)          n = CAP_EXPONENT
2. Boat speed from cubic drag (power = drag constant * v**3):
       v = (cohesion * sum(eff_i * P_i(t)) / (c_boat * wind * (1 + 0.01 * mass_extra))) ** (1/3)
   mass_extra = mean crew mass - REF_MASS_KG (may be negative: a lighter crew sits higher and has
   less wetted area). For K1 the cohesion factor is 1.
3. Race time: the t that solves t * v(t) = D, found by bisection. t * v(t) is strictly increasing in t
   (d ln(t v)/d ln t = 1 + (1/3) d ln P/d ln t > 2/3, because t * P(t) never decreases), so the root
   is unique and is bracketed by D / v(fmax) <= t <= D / v(P_min).

Units: power in W, wprime in J, mass in kg, distance in m, time in s. All powers are
"ergometer-equivalent" watts (game assumption): the drag constants absorb the conversion to
on-water propulsion, so only ratios between athletes matter to race results.

Spec change (smooth cap)
------------------------
With a hard cap min(P_cp, fmax), every elite 200 m effort is fmax-limited, so 200 m time depends on
fmax alone and t ~ fmax**(-1/3): +1.4% fmax gives -0.46% time, outside the Pickett et al. 2018 band
(0.15-0.45%, centre 0.3%) and with zero effect of cp and wprime on the 200 m. The smallest change that
fixes this is the smooth minimum above; CAP_EXPONENT = 2 puts the elasticity near the centre of the
band, so strength, W' and CP all matter at 200 m. `race_power(..., cap_exponent=None)` keeps the hard
cap for comparison.

Every numeric constant is labelled: 'published: <source>', 'official results: ...' or
'game assumption'. Sources actually read are listed in docs/physiology.md.
"""
import math
from dataclasses import dataclass, replace

SEXES = ("M", "W")
DISTANCES = (200, 500, 1000)                 # game rule: the race distances in engine.BOATS
CREW = {"K1": 1, "K2": 2, "K4": 4}           # game rule: crew sizes in engine.BOATS

# Elite times copied from engine.BOATS (men, women), so this module stays standalone.
# Source there: game assumption (the BOATS table carries no citation).
ELITE_TIMES = {
    ("K1", 1000): (207.0, 232.0),
    ("K4", 500): (79.5, 91.0),
    ("K1", 500): (97.0, 109.0),
    ("K2", 500): (88.0, 99.0),
    ("K1", 200): (34.5, 39.5),
}

REF_MASS_KG = 85.0      # game assumption: reference paddler mass; close to elite men's 84-86 kg
                        # (published: Mika et al. 2026, Sports 14(9):414)
MASS_DRAG_PER_KG = 0.01  # game assumption (spec): +1% drag per kg of mean crew mass above REF_MASS_KG
MIN_MASS_FACTOR = 0.5    # game assumption: floor so an absurdly light crew cannot have ~zero drag
CAP_EXPONENT = 2.0       # game assumption: smooth-min sharpness, chosen so +1.4% fmax gives about
                         # -0.3% 200 m time (published: Pickett et al. 2018, J Strength Cond Res
                         # 32(11):3186-3192; see elasticity_200)
ELITE_COHESION = 100.0   # game assumption: elite crews used for fitting are fully cohesive
CONDITION_FACTORS = {    # copied from engine.CONDITIONS time factors (game assumption there)
    "flat calm": 1.000,
    "tailwind": 0.975,
    "headwind": 1.040,
    "crosswind and chop": 1.022,
}


@dataclass(frozen=True)
class Capacities:
    cp: float        # critical (aerobic) power, W
    wprime: float    # anaerobic work capacity W', J
    fmax: float      # peak power, W (linked to 1RM strength)
    eff: float       # technique / propulsive efficiency, 0.85-1.0
    mass_kg: float   # body mass, kg


# ---------------------------------------------------------------- reference elite profiles
# Fitted by fit_all() (rerun `python3 physiology.py` to refit and print new values):
# - men's cp is anchored so the model's 30 s power is 657.9 W, the published 30 s Wingate mean
#   power of elite men on a Cyclus2 kayak ergometer (published: Mika et al. 2026, Sports 14(9):414);
# - men's wprime and fmax, and the K1 drag constant, are fitted to the three men's K1 elite times;
# - women share that K1 drag constant (same hull); their cp, wprime and fmax are fitted to the three
#   women's K1 times. The women's 30 s power that falls out (366.9 W) was NOT a fit target and
#   matches Mika et al. 2026's women (367.7 W), an independent check of the mass and hull model.
# So cp, wprime and fmax are game assumptions calibrated to the BOATS table, not measured values.
# Literature checks (docs/physiology.md): fmax vs Wingate peak power in Mika et al. 2026 (men
# 867.7 W summer / 910.3 W winter; women 467.2 / 496.4 W); no kayak CP/W' study read yet (fetch).
ELITE = {
    "M": Capacities(cp=301.13, wprime=20095.0, fmax=894.54,
                    eff=0.98,       # game assumption: elite technique near the top of 0.85-1.0
                    mass_kg=85.0),  # published: Mika et al. 2026 elite men 84.2-85.6 kg, rounded
    "W": Capacities(cp=178.07, wprime=14885.0, fmax=437.29,
                    eff=0.98,       # game assumption
                    mass_kg=67.0),  # published: Mika et al. 2026 elite women 66.3-67.5 kg, rounded
}

# Drag constants c[(boat, sex)] in W / (m/s)^3 (game assumption: fitted by fit_all to the BOATS elite
# times). K1 is one hull constant for both sexes. K2 and K4 each have only one elite time per sex,
# so they are fitted per sex and fit exactly; the K4 women's constant is 4.6% higher than the men's
# because the BOATS table makes women's K4 relatively slower (91.0/109.0 vs 79.5/97.0 of K1 500).
DRAG = {
    ("K1", "M"): 3.16221, ("K1", "W"): 3.16221,
    ("K2", "M"): 5.01490, ("K2", "W"): 5.01858,
    ("K4", "M"): 7.64314, ("K4", "W"): 7.99152,
}
# Drag multipliers per condition (game assumption: fitted by fit_condition_drag so the men's elite
# K1 500 m reproduces engine.CONDITIONS time factors; 200-1000 m and women stay within 0.002).
# A tailwind lowers relative air speed and so total resistance; a headwind raises it.
CONDITION_DRAG = {
    "flat calm": 1.0,
    "tailwind": 0.93415,
    "headwind": 1.11146,
    "crosswind and chop": 1.06036,   # chop treated as extra resistance; lane wind not modelled
}


# ---------------------------------------------------------------- core model
def race_power(cap, t, cap_exponent=CAP_EXPONENT):
    """Mean power (W) an athlete can hold for a maximal effort of t seconds."""
    p_cp = cap.cp + cap.wprime / t
    if cap_exponent is None:
        return min(p_cp, cap.fmax)
    n = cap_exponent
    return (p_cp ** -n + cap.fmax ** -n) ** (-1.0 / n)


def mass_factor(crew):
    mean_mass = sum(a.mass_kg for a in crew) / len(crew)
    return max(MIN_MASS_FACTOR, 1.0 + MASS_DRAG_PER_KG * (mean_mass - REF_MASS_KG))


def cohesion_factor(cohesion, size):
    """Same crew factor as engine._round (game assumption there); 1 for K1."""
    return 1.0 if size == 1 else 0.94 + 0.09 * cohesion / 100.0


def crew_power(crew, t, cohesion=ELITE_COHESION, cap_exponent=CAP_EXPONENT):
    """Effective propulsive power (W) of a crew for a maximal effort of t seconds."""
    total = sum(a.eff * race_power(a, t, cap_exponent) for a in crew)
    return total * cohesion_factor(cohesion, len(crew))


def boat_speed(power, c_boat, mass_mult=1.0, wind_mult=1.0):
    """Speed (m/s) from cubic drag: power = c_boat * wind_mult * mass_mult * v**3."""
    return (power / (c_boat * wind_mult * mass_mult)) ** (1.0 / 3.0)


def race_time(crew, boat, distance, sex, cohesion=ELITE_COHESION, condition="flat calm",
              drag=None, condition_drag=None, cap_exponent=CAP_EXPONENT, tol=1e-9, max_iter=200):
    """Maximal-effort race time (s). crew: list of Capacities (length must match the boat)."""
    crew = list(crew)
    if len(crew) != CREW[boat]:
        raise ValueError(f"{boat} needs {CREW[boat]} paddlers, got {len(crew)}")
    c_boat = (drag or DRAG)[(boat, sex)]
    wind = (condition_drag or CONDITION_DRAG)[condition]
    mass = mass_factor(crew)
    coh = cohesion_factor(cohesion, len(crew))

    def speed(t):
        return boat_speed(crew_power(crew, t, cohesion, cap_exponent), c_boat, mass, wind)

    # Brackets: P(t) lies between its t -> infinity and t -> 0 limits.
    p_hi = coh * sum(a.eff * a.fmax for a in crew)
    p_lo = coh * sum(a.eff * race_power(replace(a, wprime=0.0), 1.0, cap_exponent) for a in crew)
    lo = distance / boat_speed(p_hi, c_boat, mass, wind)
    hi = distance / boat_speed(p_lo, c_boat, mass, wind)
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        if mid * speed(mid) < distance:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)


def event_time(crew, event, sex, **kw):
    """Convenience wrapper: event 'K1_500' etc."""
    boat, dist = event.split("_")
    return race_time(crew, boat, int(dist), sex, **kw)


# ---------------------------------------------------------------- derived measures
def anaerobic_share(crew, boat, distance, sex, **kw):
    """Share of total work from W' in a maximal race: sum(max(0, P_i - cp_i)) / sum(P_i)."""
    t = race_time(crew, boat, distance, sex, **kw)
    cap_exponent = kw.get("cap_exponent", CAP_EXPONENT)
    powers = [race_power(a, t, cap_exponent) for a in crew]
    w_used = sum(max(0.0, p - a.cp) * t for p, a in zip(powers, crew))
    return w_used / (sum(powers) * t)


def elasticity_200(cap, sex, pct=1.4, **kw):
    """Percent change in K1 200 m time for +pct % fmax (Pickett et al. 2018 target about -0.3%)."""
    base = race_time([cap], "K1", 200, sex, **kw)
    new = race_time([replace(cap, fmax=cap.fmax * (1 + pct / 100.0))], "K1", 200, sex, **kw)
    return 100.0 * (new / base - 1.0)


# ---------------------------------------------------------------- fitting
def _golden(f, lo, hi, iters=200):
    """Deterministic golden-section minimiser of a unimodal f on [lo, hi]."""
    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(iters):
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    return 0.5 * (a + b)


def _solve3(m, r):
    """Solve a 3x3 linear system m x = r by Cramer's rule."""
    def det(a):
        return (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
                - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
                + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    d = det(m)
    out = []
    for j in range(3):
        mj = [[r[i] if k == j else m[i][k] for k in range(3)] for i in range(3)]
        out.append(det(mj) / d)
    return out


def _k1_residuals(cap, c_k1, sex, cap_exponent=CAP_EXPONENT):
    """Log residuals ln(model / target) of the three K1 elite times."""
    drag = {("K1", sex): c_k1}
    idx = SEXES.index(sex)
    return [math.log(race_time([cap], "K1", d, sex, drag=drag, condition_drag={"flat calm": 1.0},
                               cap_exponent=cap_exponent) / ELITE_TIMES[("K1", d)][idx])
            for d in DISTANCES]


def fit_elite_profile(sex, eff, mass_kg, p30=None, c_k1=None, cap_exponent=CAP_EXPONENT, iters=60):
    """Calibrate an elite profile so it reproduces the three K1 elite times exactly.

    Give exactly one of:
      p30  - pin the model's 30 s power to this value (W); the K1 drag constant is fitted;
      c_k1 - use this K1 drag constant (one hull for both sexes); cp is fitted.
    Unknowns x = [ln(wprime/cp), ln(fmax/cp), ln(c_k1) or ln(cp)], solved by damped Gauss-Newton
    with a numerical Jacobian (deterministic). Returns (Capacities, c_k1).
    """
    if (p30 is None) == (c_k1 is None):
        raise ValueError("give exactly one of p30 and c_k1")

    def build(x):
        w_ratio, f_ratio, third = (math.exp(v) for v in x)
        if p30 is not None:
            unit = Capacities(1.0, w_ratio, f_ratio, eff, mass_kg)
            cp = p30 / race_power(unit, 30.0, cap_exponent)
            c = third
        else:
            cp, c = third, c_k1
        return Capacities(cp, w_ratio * cp, f_ratio * cp, eff, mass_kg), c

    x = [math.log(50.0), math.log(3.0), math.log(3.0 if p30 is not None else 300.0)]
    h = 1e-6
    for _ in range(iters):
        r = _k1_residuals(*build(x), sex, cap_exponent)
        if max(abs(v) for v in r) < 1e-12:
            break
        jac = [[0.0] * 3 for _ in range(3)]
        for j in range(3):
            xp = list(x)
            xp[j] += h
            rp = _k1_residuals(*build(xp), sex, cap_exponent)
            for i in range(3):
                jac[i][j] = (rp[i] - r[i]) / h
        step = [max(-0.5, min(0.5, s)) for s in _solve3(jac, [-v for v in r])]
        x = [a + s for a, s in zip(x, step)]
    return build(x)


def fit_drag_constants(profiles=None, cohesion=ELITE_COHESION, cap_exponent=CAP_EXPONENT):
    """Fit c[(boat, sex)] so crews of identical elite profiles reproduce ELITE_TIMES.

    Least squares on log time over all distances of that boat (K1 has three, K2 and K4 one each).
    Returns (drag dict, residuals dict {(boat, distance, sex): fractional error}).
    """
    profiles = profiles or ELITE
    drag, resid = {}, {}
    for sex in SEXES:
        idx = SEXES.index(sex)
        for boat in CREW:
            events = [(b, d) for (b, d) in ELITE_TIMES if b == boat]
            crew = [profiles[sex]] * CREW[boat]

            def loss(log_c):
                dr = {(boat, sex): math.exp(log_c)}
                return sum(math.log(race_time(crew, boat, d, sex, cohesion=cohesion, drag=dr,
                                              condition_drag={"flat calm": 1.0},
                                              cap_exponent=cap_exponent)
                                    / ELITE_TIMES[(boat, d)][idx]) ** 2 for _, d in events)

            c = math.exp(_golden(loss, math.log(0.1), math.log(100.0)))
            drag[(boat, sex)] = c
            for _, d in events:
                t = race_time(crew, boat, d, sex, cohesion=cohesion, drag={(boat, sex): c},
                              condition_drag={"flat calm": 1.0}, cap_exponent=cap_exponent)
                resid[(boat, d, sex)] = t / ELITE_TIMES[(boat, d)][idx] - 1.0
    return drag, resid


def fit_condition_drag(profile=None, sex="M", boat="K1", distance=500, drag=None,
                       factors=CONDITION_FACTORS):
    """Fit a drag multiplier per condition so the reference race time scales by the engine factor."""
    profile = profile or ELITE[sex]
    drag = drag or DRAG
    crew = [profile] * CREW[boat]
    base = race_time(crew, boat, distance, sex, drag=drag, condition_drag={"flat calm": 1.0})
    out = {}
    for cond, factor in factors.items():
        def err(log_m):
            t = race_time(crew, boat, distance, sex, drag=drag, condition="x",
                          condition_drag={"x": math.exp(log_m)})
            return (t / base - factor) ** 2
        out[cond] = 1.0 if factor == 1.0 else math.exp(_golden(err, math.log(0.5), math.log(2.0)))
    return out


ELITE_P30_MEN = 657.9   # published: Mika et al. 2026, Sports 14(9):414, men's 30 s Wingate mean
                        # power on a Cyclus2 kayak ergometer, summer (n = 15, elite)


def fit_all(cap_exponent=CAP_EXPONENT):
    """Refit everything from scratch. Returns a dict with profiles, drag, residuals, condition_drag.

    1. Men's elite profile: model 30 s power pinned to ELITE_P30_MEN; wprime, fmax and c_K1 fitted
       to the three men's K1 times.
    2. Women's elite profile: same K1 hull constant (one hull, sex differences come from capacities
       and mass); cp, wprime and fmax fitted to the three women's K1 times.
    3. c_K2 and c_K4 per sex (one elite time each, so they fit exactly; see docs/physiology.md).
    4. Condition drag multipliers fitted on the men's elite K1 500 m.
    """
    men = ELITE["M"]
    men, c_k1 = fit_elite_profile("M", men.eff, men.mass_kg, p30=ELITE_P30_MEN,
                                  cap_exponent=cap_exponent)
    women = ELITE["W"]
    women, _ = fit_elite_profile("W", women.eff, women.mass_kg, c_k1=c_k1, cap_exponent=cap_exponent)
    profiles = {"M": men, "W": women}
    drag, resid = fit_drag_constants(profiles, cap_exponent=cap_exponent)
    cond = fit_condition_drag(men, "M", drag=drag)
    return {"profiles": profiles, "drag": drag, "residuals": resid, "condition_drag": cond,
            "c_k1": c_k1}


def report():
    """Print the fitted values, residuals, energy shares and elasticities."""
    fit = fit_all()
    for sex, cap in fit["profiles"].items():
        print(sex, cap, "P30 = %.1f W" % race_power(cap, 30.0))
    for key, c in sorted(fit["drag"].items()):
        print("DRAG", key, repr(c))
    for key, r in sorted(fit["residuals"].items()):
        print("residual", key, "%+.5f%%" % (100 * r))
    print("CONDITION_DRAG", fit["condition_drag"])
    for sex, cap in fit["profiles"].items():
        kw = {"drag": fit["drag"], "condition_drag": fit["condition_drag"]}
        shares = [anaerobic_share([cap], "K1", d, sex, **kw) for d in DISTANCES]
        print(sex, "anaerobic share 200/500/1000:", ["%.1f%%" % (100 * s) for s in shares])
        print(sex, "200 m time change for +1.4%% fmax: %.3f%%" % elasticity_200(cap, sex, **kw))
        for cond in CONDITION_FACTORS:
            ratios = [race_time([cap], "K1", d, sex, condition=cond, **kw)
                      / race_time([cap], "K1", d, sex, **kw) for d in DISTANCES]
            print(sex, cond, "time factor 200/500/1000:", ["%.4f" % x for x in ratios])


if __name__ == "__main__":
    report()
