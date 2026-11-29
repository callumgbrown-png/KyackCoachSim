"""What a real coach can observe. Skill values, fatigue and injury risk stay hidden;
the coach gets measurements of them, with error.

The wellness score and its two warning levels come from the user's Kayak Coaching Toolkit.
Everything else about how the numbers are produced is a game assumption.
"""
from training import clamp

HR_BANDS = {1: (.50, .60), 2: (.60, .70), 3: (.70, .80), 4: (.80, .90), 5: (.90, 1.00)}   # %HR reserve
TESTS = {
    "tt200": "200 m K1 time trial (seconds)",
    "tt1000": "1000 m K1 time trial (seconds)",
    "strength": "bench pull and bench press, estimated one-rep max (kg)",
}
TEST_TRIMP = {"tt200": 12.0, "tt1000": 22.0, "strength": 20.0}
TEST_HISTORY = 4


def wellness_score(sleep, fatigue, soreness, stress, mood):
    """Toolkit formula: each item is 1-5; sleep and mood are positive, the rest inverted."""
    return round(((sleep - 1) * 25 + (5 - fatigue) * 25 + (5 - soreness) * 25
                  + (5 - stress) * 25 + (mood - 1) * 25) / 5)


def wellness_status(score):
    if score <= 40:
        return "Coach check-in recommended"
    if score <= 60:
        return "Review before key intensity"
    return "OK"


def _rating(value):
    return int(clamp(round(value), 1, 5))


def check_in(rng, a, exam_week):
    """A weekly self-report. Athletes who do not trust the coach play problems down."""
    hiding = max(0.0, (60 - a["trust"]) / 60) * a["reticence"]
    fatigue = 1.6 + a["fatigue"] / 20
    soreness = 1.5 + max(0.0, a["atl"] - 60) / 35 + (1.4 if a["niggle"] else 0) + (1.8 if a["injured"] else 0)
    stress = 2.0 + (1.6 if exam_week else 0) + max(0.0, 55 - a["morale"]) / 18
    sleep = 4.1 - a["fatigue"] / 40 - (0.8 if exam_week else 0)
    mood = 1.2 + a["morale"] / 23 - a["fatigue"] / 60
    items = {
        "sleep": _rating(sleep + rng.gauss(0, .5)),
        "fatigue": _rating(fatigue - hiding + rng.gauss(0, .5)),
        "soreness": _rating(soreness - hiding * 1.3 + rng.gauss(0, .5)),
        "stress": _rating(stress + rng.gauss(0, .5)),
        "mood": _rating(mood + hiding * .5 + rng.gauss(0, .5)),
    }
    score = wellness_score(**items)
    return {**items, "score": score, "status": wellness_status(score)}


def morning_hr(rng, a):
    """Waking heart rate. It drifts up with heavy fatigue or illness, with a lot of day-to-day noise."""
    return round(a["rest_hr"] + max(0.0, a["fatigue"] - 35) / 9 + (5 if a["ill"] else 0) + rng.gauss(0, 1.8))


def zone_bpm(a):
    reserve = a["max_hr"] - a["rest_hr"]
    return {f"Z{z}": [round(a["rest_hr"] + lo * reserve), round(a["rest_hr"] + hi * reserve)]
            for z, (lo, hi) in HR_BANDS.items()}


def session_rpe(rng, mean_hrr, minutes, fatigue):
    """Rated effort 1-10: harder, longer and more tired sessions feel harder."""
    return round(clamp(10 * mean_hrr - 3.6 + minutes / 60 + fatigue / 30 + rng.gauss(0, .6), 1, 10), 1)


def bench_numbers(rng, a):
    """Gym test results from true strength. Typical-looking club values, not a published norm."""
    male = a["gender"] == "M"
    growth = clamp(0.8 + (a["age"] - 16) * 0.05, 0.8, 1.0)
    pull = ((35 if male else 22) + a["strength"] * (1.0 if male else 0.68)) * growth * a["lever"]
    press = pull * (0.97 if male else 0.82) * a["press_ratio"]
    return {"bench_pull_kg": round(pull * rng.gauss(1, .025) / 2.5) * 2.5,
            "bench_press_kg": round(press * rng.gauss(1, .025) / 2.5) * 2.5}


def technique_view(rng, a, coaching_level):
    """The coach's own 1-10 judgement of technique. Better coaching staff judge more consistently."""
    return int(clamp(round(a["technique"] / 10 + rng.gauss(0, 1.2 - 0.18 * coaching_level)), 1, 10))
