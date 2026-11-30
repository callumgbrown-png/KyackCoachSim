# physiology.py: physiological race-time model

Phase 2, item B of [realism-plan.md](realism-plan.md). **Wired into `engine.py`**: `World._round` times every race with
`race_time` (see [engine.md](engine.md)).
Run `python3 physiology.py` to refit and print everything below; `python3 -m unittest -q test_physiology`.

## Model

- Capacities (`Capacities` dataclass): `cp` (W), `wprime` (J), `fmax` (W), `eff` (0.85-1.0), `mass_kg`.
- Race power: `P_cp(t) = cp + wprime/t` (critical-power model, Monod & Scherrer 1965), capped by
  `fmax` with a smooth minimum `P = (P_cp^-2 + fmax^-2)^(-1/2)`.
- Speed: `v = (cohesion * sum(eff_i * P_i) / (c_boat * condition * (1 + 0.01 * (mean mass - 85))))^(1/3)`.
  Cohesion factor `0.94 + 0.09 * cohesion/100` as in the engine (1 for K1). Reference mass 85 kg is a
  game assumption.
- Time: bisection on `t * v(t) = D`. `t * v(t)` strictly increases with `t`, so the root is unique;
  bracketed by the speeds at `fmax` and at `cp`.

## Fit

| Value | Men | Women | Label |
|---|---|---|---|
| 30 s power | 657.9 W (target) | 366.9 W (not a target) | published: Mika et al. 2026 Wingate mean 657.9 / 367.7 W |
| cp | 301.1 W | 178.1 W | game assumption, fitted |
| W′ | 20.1 kJ | 14.9 kJ | game assumption, fitted |
| fmax | 894.5 W | 437.3 W | game assumption, fitted; Mika et al. 2026 Wingate peak 867.7-910.3 / 467.2-496.4 W |
| eff | 0.98 | 0.98 | game assumption |
| mass | 85 kg | 67 kg | published: Mika et al. 2026 means, rounded |

Drag constants (W per (m/s)^3): K1 3.1622 for both sexes (one hull); K2 5.0149 / 5.0186; K4 7.6431 /
7.9915 (men / women). All ten elite times in `engine.BOATS` are reproduced to within 0.001%. K2 and K4
fit exactly by construction (one time per sex each). The women's K4 constant is 4.6% higher because
the BOATS table makes women's K4 relatively slower than men's; it is a property of that table.

Condition drag multipliers (fitted on men's K1 500): tailwind 0.934, headwind 1.111, chop 1.060.
They reproduce the engine factors within 0.002 at every distance for both sexes.

## Checks

| Check | Men | Women | Reference |
|---|---|---|---|
| Anaerobic share 200 / 500 / 1000 m | 52 / 32 / 17% | 48 / 30 / 16% | Byrnes & Kearney 1997: men 63 / 38 / 18%, women 60 / 31 / 14%; Nakagaki 2008: 71 / 43 / 26%; PMID 22297414: 500 m 22%, 1000 m 13% |
| 200 m time for +1.4% fmax | -0.26% | -0.31% | Pickett et al. 2018: about -0.3% |

Anaerobic share = `max(0, P - cp) * t / (P * t)`. The 200 m share sits at the low end of the
published range.

## Spec change: smooth cap

The hard cap `min(cp + W'/t, fmax)` fits the times too (cp 309 W, W′ 14.9 kJ, fmax 658 W), but every
elite 200 m is then fmax-limited. 200 m time then depends only on fmax, giving -0.46% for +1.4%
(outside the 0.15-0.45% band). It also forces fmax down to the 30 s mean power, about 210 W below the
measured Wingate peak. The smooth minimum (exponent 2) fixes both, and cp and W′ also matter at 200 m.
Changing the exponent from 1.5 to 6 moves the refitted elasticity only from -0.26 to -0.29% (men),
because the fit re-adjusts fmax.

## Sources actually read (abstracts or summaries, via web fetch)

- Mika T, Čunát M, Malá M, Nováková M (2026). Seasonal changes in the peak-to-sustained power profile of
  elite sprint kayakers. *Sports* 14(9):414. 15 men, 10 women, Cyclus2 kayak ergometer 30 s Wingate.
- Pickett CW, Nosaka K, Zois J, Hopkins WG, Blazevich AJ (2018). *J Strength Cond Res* 32(11):3186-3192.
  1.4% (±0.5%) bench press strength or 0.9% VO2max matches the smallest important change of 0.3% at 200 m.
- Byrnes WC, Kearney JT (1997). Aerobic and anaerobic contributions during simulated canoe/kayak sprint
  events. *Med Sci Sports Exerc* 29(5) Suppl, abstract 1256 (summary on coachsci.sdsu.edu).
- PubMed PMID 22297414: 7 international kayakers, aerobic share 78.3% (500 m) and 86.6% (1000 m),
  accumulated oxygen deficit method. Authors were not shown on the fetched page.
- Nakagaki et al. 2008, as recorded in [research.md](research.md).
- Clingeleffer, McNaughton & Davoren 1994, *Eur J Appl Physiol* 68:36-41: CP can be found from two tests
  in elite kayakers. **CP and W′ values were not shown in the abstract.** Fetch them to check cp and W′.

Not cited because it was not read: Monod & Scherrer 1965 is named only for the model's form.
