"""Weekly dilemma cards: real coaching decisions with trade-offs and hidden consequences.

Cards come in the same weeks for everyone, but that week three DIFFERENT cards are dealt: no two AI
coaches get the same one. The order of dealing rotates, so no seat always chooses first; the five
rivals share the same three cards. Clubs dealt the same kind get the athlete in the same squad slot.
The card is in the observation as "dilemma"; the coach answers
with "dilemma": "<option>" in the same week's decision. No answer, or an unknown option, means the
card's default. Effects use only engine state: hidden trust (life.compliance), morale, money,
reputation, load for a few weeks, niggles (health.py) and timetables (life.py).

All numbers here are game assumptions, chosen to make each option a real trade-off. The ideas are
common club situations: athletes asking for rest, exam pressure, sponsors with strings attached,
media days, warm-weather camps (British clubs often go to southern Europe in spring), juniors asking
to train with seniors, and a sore shoulder before a race.
"""

CHANCE = 0.55                 # chance of a card in a week without a meet
COOLDOWN = 7                  # a club cannot get a kind again until it has had this many other cards
HANDS = 3                     # different cards dealt in a card week, one for each AI coach
PRECEDENT_WEEKS = 8           # a second week off granted this soon after another upsets the rest
TRUST_RANGE = (15.0, 95.0)    # same bounds as athletes.TRUST
CAMP_COST = 350               # per athlete, for a 2-week camp
CAMP_DOSE = 1.10              # camp weeks: training dose x1.10 (full-time training, coaching on hand)
CAMP_WEEKS = (14, 30)         # camps are offered from January to April
SCAN_COST = 300
SPONSOR_MONEY, SPONSOR_PENALTY, SPONSOR_BOATS = 2500, 3000, 14
MEDIA_REPUTATION, MEDIA_MONEY = 4.0, 600
NIGGLE_IS_REAL = 0.6          # the sore shoulder is a real niggle 60% of the time

CARDS = {
    "rest_request": {
        "text": "{name} ({id}) says they feel flat and asks for this week off.",
        "options": {"grant": f"rest this week (trust +8, morale +5; a hidden niggle would clear; if you also gave "
                             f"time off in the last {PRECEDENT_WEEKS} weeks, everyone else loses 3 morale)",
                    "easy": "half volume this week (trust +3)",
                    "refuse": "train as planned (trust -6, morale -4)"},
        "default": "easy"},
    "exam_stress": {
        "text": "{name} ({id})'s school or university asks you to cut their training for the next 3 weeks "
                "so they can study.",
        "options": {"agree": "60% volume for 3 weeks (trust +6, morale +3)",
                    "refuse": "no change (trust -8, they skip more sessions anyway)"},
        "default": "agree"},
    "sponsor_deal": {
        "text": "A local sponsor offers {money} now if your club enters at least {boats} boats at the next meet. "
                "Enter fewer and you repay {penalty} and lose reputation.",
        "options": {"accept": "take the money and the obligation", "decline": "no deal"},
        "default": "decline"},
    "media_day": {
        "text": "Regional TV wants a feature on your club this Saturday: no Saturday training for anyone this week.",
        "options": {"accept": f"reputation +{MEDIA_REPUTATION:g} and {MEDIA_MONEY} fee, Saturday sessions lost",
                    "decline": "train as normal"},
        "default": "decline"},
    "camp_offer": {
        "text": "A 2-week warm-weather training camp in Spain is available from this week, {cost} per athlete. "
                "At camp there is no school or work, exams are ignored and training counts x{dose}.",
        "options": {"all": "take the whole available squad", "seniors": "only athletes aged 19 and over",
                    "juniors": "only athletes aged 18 and under", "none": "stay home"},
        "default": "none"},
    "race_up": {
        "text": "Junior {name} ({id}) asks to train with the senior group for the next 4 weeks.",
        "options": {"yes": "volume x1.15 for 4 weeks (morale +6, trust +5; more load, more risk)",
                    "no": "keep them with the juniors (morale -5, trust -3)"},
        "default": "no"},
    "sore_shoulder": {
        "text": "{name} ({id}) mentions a sore shoulder. It may be nothing, or the start of an injury.",
        "options": {"scan": f"pay {SCAN_COST} for a physio assessment (you learn the truth; no training change)",
                    "rest": "rest this week (a real problem would clear; trust +2)",
                    "push_on": "carry on as planned (trust -2)"},
        "default": "push_on"},
    "boat_damage": {
        "text": "Two of your racing boats were damaged on the trailer. A quick repair costs 900.",
        "options": {"repair": "pay 900; training carries on as planned",
                    "share": "share boats: everyone trains at 80% volume for 2 weeks (morale -2)"},
        "default": "share"},
    "lake_closed": {
        "text": "Blue-green algae has closed your water for a week.",
        "options": {"hire": "pay 700 to train elsewhere; no change",
                    "gym": "stay home: 75% volume this week, nothing to pay",
                    "push": "drive to a distant river: full volume, but everyone is tired of it (morale -5, trust -2)"},
        "default": "gym"},
    "extra_sessions": {
        "text": "{name} ({id}) wants to add extra sessions to make the next team.",
        "options": {"all_in": "volume x1.2 for 3 weeks (morale +6, trust +4; much more injury risk)",
                    "measured": "volume x1.08 for 3 weeks (morale +2, trust +2)",
                    "no": "hold them to the plan (morale -4)"},
        "default": "no"},
    "parents_worry": {
        "text": "Parents of your juniors say they are doing too much and want Saturdays off.",
        "options": {"agree": "juniors lose Saturday sessions for 3 weeks (junior trust +6)",
                    "meet": "pay 300 for a parents' evening with a physio (junior trust +2, reputation +1)",
                    "refuse": "no change (junior trust -6, reputation -2)"},
        "default": "refuse"},
    "squad_fund": {
        "text": "The squad asks the club to help with 1000 of travel costs.",
        "options": {"pay": "pay 1000 (everyone: morale +6, trust +3)",
                    "half": "pay 500 (everyone: morale +2)",
                    "refuse": "pay nothing (everyone: morale -4, trust -2)"},
        "default": "refuse"},
    "coach_course": {
        "text": "Your assistant coach can attend a high-performance course this week for 800.",
        "options": {"send": "pay 800; 85% volume this week while they are away, then training counts x1.06 for 6 weeks",
                    "skip": "stay as you are"},
        "default": "skip"},
    "open_day": {
        "text": "The council offers a grant if your athletes run a public open day this Saturday.",
        "options": {"whole_squad": "700 and reputation +4; nobody trains on Saturday (morale -2)",
                    "juniors_only": "300 and reputation +2; only juniors lose Saturday",
                    "decline": "train as normal (reputation -1)"},
        "default": "decline"},
    "squad_row": {
        "text": "{name} ({id}) has fallen out with the rest of the squad.",
        "options": {"back_athlete": "back them (their trust +8, morale +5; everyone else morale -3)",
                    "back_squad": "back the squad (their trust -10, morale -8; everyone else morale +3)",
                    "mediate": "hold team talks: everyone trains at 90% volume this week (everyone's trust +1)"},
        "default": "mediate"},
    "virus_scare": {
        "text": "A stomach bug is going round and {name} ({id}) has symptoms.",
        "options": {"isolate": "{name} rests this week",
                    "cancel": "cancel group sessions: everyone trains at 70% volume this week",
                    "test_all": "pay 400 for tests; {name} rests, nobody else changes",
                    "ignore": "carry on; it may spread and cost others next week"},
        "default": "isolate"},
}


def _slot(rng, squad, test):
    """A squad slot whose athlete passes test. Tests use only age and timetable role, which are the same in
    every club for the original squad, so every club gets the same slot (one rng draw either way)."""
    slots = [i for i, a in enumerate(squad) if test(a)]
    if not slots:
        return None
    return slots[int(rng.random() * len(slots))]


EVERYDAY = ["rest_request", "exam_stress", "media_day", "race_up", "boat_damage", "lake_closed", "extra_sessions",
            "parents_worry", "squad_fund", "coach_course", "open_day", "squad_row", "virus_scare"]


def _schedule(world, turn):
    """(the week's HANDS kinds, next meets), or None. Replays the season's earlier deals, so no hand gets a
    kind again within COOLDOWN cards and the answer depends only on (seed, season, week)."""
    from engine import MEETS, TURNS_PER_SEASON
    if turn in MEETS or turn > TURNS_PER_SEASON:
        return None
    recent, found, dealt = [[] for _ in range(HANDS)], None, 0
    for week in range(1, turn + 1):
        if week in MEETS:
            continue
        rng = world.rng("dilemma", world.season, week)
        if rng.random() >= CHANCE:
            continue
        upcoming = [t for t in MEETS if t > week]
        kinds = list(EVERYDAY)
        if upcoming and upcoming[0] - week <= 3:
            kinds += ["sponsor_deal", "sore_shoulder", "sore_shoulder"]
        if CAMP_WEEKS[0] <= week <= CAMP_WEEKS[1]:
            kinds += ["camp_offer", "camp_offer"]
        hands = [None] * HANDS
        for step in range(HANDS):
            hand = (dealt + step) % HANDS
            fresh = [k for k in kinds if k not in hands and k not in recent[hand][-COOLDOWN:]]
            hands[hand] = fresh[int(rng.random() * len(fresh))]
            recent[hand].append(hands[hand])
        dealt += 1
        if week == turn:
            found = (hands, upcoming)
    return found


def draw(world, club):
    """This week's card for a club, or None. Uses only (seed, season, week), the club's seat and squad
    slots."""
    found = _schedule(world, world.turn)
    if not found:
        return None
    hands, upcoming = found
    kind = hands[list(world.clubs).index(club["id"]) % HANDS]      # the AI coaches are the first seats
    rng = world.rng("dilemma-card", world.season, world.turn, kind)
    squad = club["athletes"]
    card = {"kind": kind, "athlete": None}
    if kind in ("rest_request", "sore_shoulder", "extra_sessions", "squad_row", "virus_scare"):
        slot = _slot(rng, squad, lambda a: True)
    elif kind == "exam_stress":
        slot = _slot(rng, squad, lambda a: a["life"]["role"] != "work")
    elif kind == "race_up":
        slot = _slot(rng, squad, lambda a: a["age"] <= 17)
    else:
        slot = -1
    if slot is None:
        return None
    if slot >= 0:
        card["athlete"] = squad[slot]["id"]
        card["name"] = squad[slot]["name"]
    if kind == "sore_shoulder":
        card["real"] = rng.random() < NIGGLE_IS_REAL
    if kind == "virus_scare":
        card["spreads"] = rng.random() < 0.5
        card["also"] = [squad[int(rng.random() * len(squad))]["id"] for _ in range(2)]
    if kind == "sponsor_deal":
        card["meet"] = upcoming[0]
    return card


def view(card):
    """What the coach sees (never the hidden 'real' flag)."""
    spec = CARDS[card["kind"]]
    text = spec["text"].format(name=card.get("name"), id=card.get("athlete"), money=SPONSOR_MONEY,
                               boats=SPONSOR_BOATS, penalty=SPONSOR_PENALTY, cost=CAMP_COST, dose=CAMP_DOSE)
    options = {k: v.replace("{name}", str(card.get("name"))) for k, v in spec["options"].items()}
    return {"card": card["kind"], "text": text, "options": options, "default": spec["default"]}


def _trust(a, change):
    a["trust"] = max(TRUST_RANGE[0], min(TRUST_RANGE[1], a["trust"] + change))


def _morale(a, change):
    a["morale"] = max(0.0, min(100.0, a["morale"] + change))


def _effect(a, kind, start, weeks, value=None):
    a.setdefault("effects", []).append({"kind": kind, "from": start, "to": start + weeks - 1, "value": value})


# what each paid option costs; a club that cannot pay gets the card's free default instead
COSTS = {("boat_damage", "repair"): 900, ("lake_closed", "hire"): 700, ("parents_worry", "meet"): 300,
         ("squad_fund", "pay"): 1000, ("squad_fund", "half"): 500, ("coach_course", "send"): 800,
         ("virus_scare", "test_all"): 400}


def _apply_new(world, club, card, choice, a, now):
    """The effects of the newer cards."""
    everyone = club["athletes"]
    others = [x for x in everyone if x is not a]
    juniors = [x for x in everyone if x["age"] <= 18]
    kind = card["kind"]
    if kind == "boat_damage" and choice == "share":
        for x in everyone:
            _effect(x, "load", now, 2, 0.8)
            _morale(x, -2)
    elif kind == "lake_closed":
        for x in everyone:
            if choice == "gym":
                _effect(x, "load", now, 1, 0.75)
            elif choice == "push":
                _morale(x, -5), _trust(x, -2)
    elif kind == "extra_sessions":
        if choice == "no":
            _morale(a, -4)
        else:
            big = choice == "all_in"
            _effect(a, "load", now, 3, 1.2 if big else 1.08)
            _morale(a, 6 if big else 2), _trust(a, 4 if big else 2)
    elif kind == "parents_worry":
        for x in juniors:
            if choice == "agree":
                _effect(x, "no_saturday", now, 3)
            _trust(x, {"agree": 6, "meet": 2, "refuse": -6}[choice])
        club["reputation"] = max(0.0, min(100.0, club["reputation"] + {"agree": 0, "meet": 1, "refuse": -2}[choice]))
    elif kind == "squad_fund":
        morale, trust = {"pay": (6, 3), "half": (2, 0), "refuse": (-4, -2)}[choice]
        for x in everyone:
            _morale(x, morale), _trust(x, trust)
    elif kind == "coach_course" and choice == "send":
        for x in everyone:
            _effect(x, "load", now, 1, 0.85)
            _effect(x, "load", now + 1, 6, 1.06)
    elif kind == "open_day":
        helpers = everyone if choice == "whole_squad" else juniors if choice == "juniors_only" else []
        for x in helpers:
            _effect(x, "no_saturday", now, 1)
            if choice == "whole_squad":
                _morale(x, -2)
        money, rep = {"whole_squad": (700, 4), "juniors_only": (300, 2), "decline": (0, -1)}[choice]
        club["money"] += money
        club["reputation"] = max(0.0, min(100.0, club["reputation"] + rep))
    elif kind == "squad_row":
        if choice == "back_athlete":
            _trust(a, 8), _morale(a, 5)
        elif choice == "back_squad":
            _trust(a, -10), _morale(a, -8)
        for x in others:
            if choice == "mediate":
                _trust(x, 1)
            else:
                _morale(x, -3 if choice == "back_athlete" else 3)
        if choice == "mediate":
            _trust(a, 1)
            for x in everyone:
                _effect(x, "load", now, 1, 0.9)
    elif kind == "virus_scare":
        if choice in ("isolate", "test_all"):
            _effect(a, "rest", now, 1)
        elif choice == "cancel":
            for x in everyone:
                _effect(x, "load", now, 1, 0.7)
        elif card["spreads"]:
            for x in everyone:
                if x["id"] in card["also"]:
                    _effect(x, "rest", now + 1, 1)
            club["news"].append("The stomach bug spread: others will miss next week.")
    who = f" ({a['name']})" if a else ""
    club["news"].append(f"Decision: {kind.replace('_', ' ')}{who} - {choice.replace('_', ' ')}.")


def apply(world, club, card, choice):
    """Apply the coach's answer before this week's training. Returns the chosen option."""
    spec = CARDS[card["kind"]]
    if choice not in spec["options"]:
        choice = spec["default"]
    now = world.week_index()
    by_id = {a["id"]: a for a in club["athletes"]}
    a = by_id.get(card["athlete"]) if card["athlete"] else None
    kind, news = card["kind"], club["news"]
    cost = COSTS.get((kind, choice), 0)
    if cost and club["money"] < cost:
        news.append(f"Not enough money for that: it costs {cost} and you have {club['money']}.")
        choice, cost = spec["default"], 0
    if kind not in ("rest_request", "exam_stress", "sponsor_deal", "media_day", "camp_offer", "race_up", "sore_shoulder"):
        club["money"] -= cost
        _apply_new(world, club, card, choice, a, now)
        return choice
    if kind == "rest_request":
        if choice == "grant":
            _effect(a, "rest", now, 1)
            _trust(a, 8), _morale(a, 5)
            a["health"]["niggle"] = None
            last = club.get("last_week_off")
            if last is not None and now - last <= PRECEDENT_WEEKS:
                for x in club["athletes"]:
                    if x is not a:
                        _morale(x, -3)
                news.append("Others in the squad noticed another week off being given.")
            club["last_week_off"] = now
        elif choice == "easy":
            _effect(a, "load", now, 1, 0.5)
            _trust(a, 3)
        else:
            _trust(a, -6), _morale(a, -4)
        news.append(f"Decision: {a['name']}'s request for a week off - {choice}.")
    elif kind == "exam_stress":
        if choice == "agree":
            _effect(a, "load", now, 3, 0.6)
            _trust(a, 6), _morale(a, 3)
        else:
            _trust(a, -8)
        news.append(f"Decision: study time for {a['name']} - {choice}.")
    elif kind == "sponsor_deal":
        if choice == "accept":
            club["money"] += SPONSOR_MONEY
            club["obligation"] = {"meet": card["meet"], "season": world.season, "boats": SPONSOR_BOATS}
        news.append(f"Decision: sponsor deal - {choice}.")
    elif kind == "media_day":
        if choice == "accept":
            club["reputation"] = min(100.0, club["reputation"] + MEDIA_REPUTATION)
            club["money"] += MEDIA_MONEY
            for x in club["athletes"]:
                _effect(x, "no_saturday", now, 1)
        news.append(f"Decision: TV feature - {choice}.")
    elif kind == "camp_offer":
        going = [x for x in club["athletes"] if not x["injured"] and (
            choice == "all" or (choice == "seniors" and x["age"] >= 19) or (choice == "juniors" and x["age"] <= 18))]
        cost = CAMP_COST * len(going)
        if going and club["money"] < cost:
            news.append(f"Camp refused: it costs {cost} and you have {club['money']}.")
            going = []
        club["money"] -= CAMP_COST * len(going)
        for x in going:
            _effect(x, "camp", now, 2, CAMP_DOSE)
            _trust(x, 2), _morale(x, 4)
        news.append(f"Decision: training camp - {choice} ({len(going)} athletes, cost {CAMP_COST * len(going)}).")
    elif kind == "race_up":
        if choice == "yes":
            _effect(a, "load", now, 4, 1.15)
            _trust(a, 5), _morale(a, 6)
        else:
            _trust(a, -3), _morale(a, -5)
        news.append(f"Decision: {a['name']} training with the seniors - {choice}.")
    elif kind == "sore_shoulder":
        h = a["health"]
        if card["real"] and not h["niggle"] and not h["injury"]:
            h["niggle"] = {"site": "shoulder", "weeks": 1}
        if choice == "scan":
            club["money"] -= SCAN_COST
            news.append(f"Physio: {a['name']}'s shoulder is "
                        + ("an early strain: rest or lighter work is advised." if h["niggle"] else "fine."))
        elif choice == "rest":
            _effect(a, "rest", now, 1)
            h["niggle"] = None
            _trust(a, 2)
            news.append(f"Decision: {a['name']} rests the sore shoulder this week.")
        else:
            _trust(a, -2)
            news.append(f"Decision: {a['name']} carries on with the sore shoulder.")
    return choice


def active(a, kind, week_index):
    """The effects of this kind active this week."""
    return [e for e in a.get("effects", []) if e["kind"] == kind and e["from"] <= week_index <= e["to"]]


def prune(a, week_index):
    a["effects"] = [e for e in a.get("effects", []) if e["to"] >= week_index]


def check_obligation(world, club, entered_boats):
    """After a meet: a sponsor deal that asked for more boats than were entered costs money and reputation."""
    ob = club.get("obligation")
    if not ob or (ob["season"], ob["meet"]) != (world.season, world.turn):
        return
    club["obligation"] = None
    if entered_boats >= ob["boats"]:
        club["news"].append(f"Sponsor deal kept: {entered_boats} boats entered.")
    else:
        club["money"] -= SPONSOR_PENALTY
        club["reputation"] = max(0.0, club["reputation"] - 3)
        club["news"].append(f"Sponsor deal broken: {entered_boats} of {ob['boats']} boats. Repaid {SPONSOR_PENALTY}.")
