"""Spoken commentary for the live stream, written from the week's events (no AI calls, no cost).

week_lines() gives a few sentences per week (at most MAX_SENTENCES, so it fits a 3-minute week): the
week and what is next, each AI club's position, the Claude-versus-Codex race, and the most
newsworthy extras (season end, an upset, a milestone week, injuries, press statements, dilemma
choices, a learning rival club's blunder). race_lines() gives, per final of the last meet, an intro
(said when the 3D replay starts) and a result (said when the boats finish).

Every kind of line has several phrasings. The choice comes from a random.Random seeded by the match
seed, season, week and line kind, so a replay of the same match says the same words. All text is
meant for a text-to-speech voice: no symbols, no abbreviations, times through time_words().
Viewer-facing only: never part of a coach's prompt.
"""
import random
import re

from engine import MEETS, TURNS_PER_SEASON, week_info
from reports import place_text

COACH = {"claude": "Claude", "codex": "Codex", "gemini": "Gemini"}
MAX_REASON = 170       # characters of a coach's reasoning or press statement read out
MAX_SENTENCES = 8      # per week, so the commentary fits a 3-minute week
PHOTO_FINISH = 0.3     # seconds between first and second in a final
CLOSE_FINISH = 1.0

# Phrasings. Fields are filled with str.format; every template of a kind uses the same fields.
WEEK_INTRO = (          # one sentence: the race-day or countdown clause is added before the full stop
    "Season {season}, week {turn}, the week of {date}{tail}.",
    "Welcome to week {turn} of season {season}, the week of {date}{tail}.",
    "Here we go with week {turn}, season {season}, the week of {date}{tail}.",
    "It's the week of {date}, season {season}, week {turn}{tail}.",
    "Week {turn} of season {season} is done, the week of {date}{tail}.",
    "Hello again, and welcome to week {turn} of season {season}, the week of {date}{tail}.",
)
RACE_DAY = (
    ", and it's race day at the {meet}",
    ": race day, the {meet}",
    ", with the boats on the water for the {meet}",
    ", the week they've trained for: the {meet}",
)
COUNTDOWN = (
    ", with the {meet} {away} away",
    ", {away} to go until the {meet}",
    ", and the countdown is on: the {meet} is {away} away",
    ", with the {meet} next up, {away} away",
)
STANDING = (
    "{who}'s {club} are {place} on {points} points.",
    "{who}'s {club} sit {place} with {points} points.",
    "For {who}, {club} are {place}, on {points} points.",
    "{club}, coached by {who}, are {place} on {points} points.",
    "{who}'s {club}: {place}, with {points} points.",
)
H2H_LEAD = (
    "In the battle of the AI coaches, {leader} leads {trailer} by {gap} points.",
    "Head to head, {leader} is {gap} points clear of {trailer}.",
    "{leader} has the upper hand over {trailer}, {gap} points to the good.",
    "The AI rivalry: {leader} ahead of {trailer} by {gap} points.",
    "{trailer} is chasing {leader}, {gap} points behind.",
)
H2H_LEVEL = (
    "Claude and Codex are dead level on {points} points.",
    "Nothing to separate the two AI coaches: both on {points} points.",
    "It's all square between Claude and Codex, {points} points each.",
)
H2H_CHANGE = (
    "And a lead change! {leader} has overtaken {trailer} and is now {gap} points ahead.",
    "The lead has changed hands: {leader} jumps past {trailer} and leads by {gap} points.",
    "Big swing this week: {leader} goes top of the AI rivalry, {gap} points up on {trailer}.",
)
DILEMMA = (
    "Dilemma of the week for {who}: {text}, and {who} chose {choice}.",
    "{who} had a call to make, {text}, and the answer was {choice}.",
    "A tricky one for {who}: {text}, and {who} went with {choice}.",
    "Decision time for {who}, {text}, and the choice was {choice}.",
)
PRESS = (
    "{who} told the press: {press}",
    "From {who}'s press conference: {press}",
    "{who}, speaking to reporters: {press}",
    "In the press room, {who} said: {press}",
)
REASONING = (
    "{who}'s thinking: {text}",
    "Inside {who}'s head this week: {text}",
    "{who}'s plan, in their own words: {text}",
    "The reasoning from {who}: {text}",
)
INJURY = (
    "Bad news for {who}: {athlete} is injured.",
    "A blow for {who}: {athlete} has picked up {injury} injury, out for {weeks}.",
    "Injury worry at {who}'s club: {athlete} will miss {weeks} with {injury} injury.",
    "{who} lose {athlete} to {injury} injury for {weeks}.",
)
BLUNDER_EASY = (
    "Meanwhile the learning machine at {club} forgot to give its paddlers an easy week.",
    "Over at {club}, the learning machine skipped the easy week. Tired arms ahead.",
    "A slip at {club}: their learning machine forgot the recovery week.",
)
BLUNDER_ENTRY = (
    "Meanwhile the learning machine at {club} made an entry mix-up in the {event}.",
    "Paperwork trouble at {club}: their learning machine mixed up the {event} entries.",
    "Oops at {club}: an entry mix-up in the {event}.",
)
BLUNDER_RANDOM = (
    "Meanwhile the learning machine at {club} is trying a random training load, just to see.",
    "The learning machine at {club} is rolling the dice on its training this week.",
    "At {club}, the learning machine is experimenting at random again.",
)
UPSET = (
    "Upset of the day: {club}, {place} in the league, won the {event} final!",
    "Nobody saw that coming: {club}, down in {place}, took the {event}.",
    "A giant-killing in the {event}: {club}, from {place} in the table, take the win.",
    "The {event} goes to {club}, who started the day {place} in the league. What an upset!",
)
HALFWAY = (
    "We're halfway through season {season}, and {leader} lead the league on {points} points.",
    "Halfway mark of the season: {leader} top the table with {points} points.",
    "Half the season gone, and {leader} are the team to catch on {points} points.",
)
HALFWAY_OPEN = (
    "We're halfway through season {season}, and the table is wide open with the regattas still to come.",
    "Halfway mark of season {season}, and nobody has pulled clear yet.",
)
FINAL_WEEKS = (
    "Just {left} left in the season, and {leader} lead on {points} points.",
    "The run-in: {left} to go, with {leader} on top at {points} points.",
    "{left_cap} remaining. {leader} lead the way on {points} points.",
)
LAST_WEEK = (
    "That was the last week of the season.",
    "And that's the final week of the season done.",
)
CHAMPION = (
    "The season is over. {club} are champions with {points} points!",
    "That's the season! {club} are crowned champions on {points} points!",
    "Champions! {club} take the title with {points} points!",
)
RACE_INTRO = (
    "The {event} final at the {meet}, {conditions}.",
    "Next up, the {event} final at the {meet}. Conditions: {conditions}.",
    "To the start for the {event} final, the {meet}, {conditions}.",
    "The {event} final now, here at the {meet}, {conditions}.",
)
AI_IN = (
    " {names} {are} in this one.",
    " Watch for {names} in this final.",
    " {names} {have} a boat on the start line.",
)
GO = (
    " And they're away!",
    " And they're away! Go, go, go!",
    " And they're away, a clean start!",
)
WIN = (
    "{club} win it in {time}!",
    "It's {club}! {time}!",
    "{club} take the {event} in {time}!",
    "Victory for {club}, in {time}!",
)
AI_WIN = (
    "{club} win it in {time}! A gold for {who}!",
    "It's {club}, {time}! {who}'s crew take the gold!",
    "{who} strike gold! {club} win in {time}!",
)
PHOTO = (
    " Photo finish! Just {margin} seconds in it.",
    " What a finish! Only {margin} seconds between first and second.",
    " A photo finish, decided by {margin} seconds!",
)
CLOSE = (
    " Close at the line, {margin} seconds the gap.",
    " A tight one: {margin} seconds in it.",
)
RACE_UPSET = (
    " And that's an upset: {club} were {place} in the league!",
    " A shock win for {club}, {place} in the league.",
)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def event_words(event):
    gender, boat, distance = event.split("_")
    crew = {"K1": "K one", "K2": "K two", "K4": "K four"}[boat]
    race = {"MAR": "marathon", "WWS": "wild water sprint", "WWC": "wild water classic"}.get(distance, f"{distance} metres")
    return f"{'men' if gender == 'M' else 'women'}'s {crew} {race}"


def time_words(seconds):
    """101.23 -> '1 minute 41.2'; 38.5 -> '38.5 seconds'."""
    if seconds is None:
        return "no time"
    minutes, rest = divmod(seconds, 60)
    if minutes:
        return f"{int(minutes)} minute{'s' if minutes >= 2 else ''} {rest:.1f}"
    return f"{rest:.1f} seconds"


def weeks_words(n):
    return f"{n} week{'s' if n != 1 else ''}"


def speakable(text):
    """Make game text safe for a speech voice: no athlete ids, symbols or 'x1.1' multipliers."""
    text = re.sub(r"\s*\(A\d+\)", "", str(text))
    text = re.sub(r"\b[MW]_K[124]_(?:\d+|MAR|WWS|WWC)\b", lambda m: event_words(m.group(0)), text)
    text = re.sub(r"\bK([124])\b", lambda m: "K " + {"1": "one", "2": "two", "4": "four"}[m.group(1)], text)
    text = re.sub(r"\+(\d)", r"plus \1", text)
    text = re.sub(r"(?<![\w.])-(\d)", r"minus \1", text)
    text = re.sub(r"\bx(\d+(?:\.\d+)?)\b", r"\1 times", text)
    text = re.sub(r"(\d)\s*m\b", r"\1 metres", text)
    text = text.replace("%", " per cent").replace("&", " and ").replace("+", " plus ")
    return " ".join(text.replace("_", " ").split())


def sentence_count(text):
    return len([s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s])


def _first_sentence(text, limit=MAX_REASON):
    text = " ".join(str(text or "").split())
    for end in (". ", "! ", "? "):
        if end in text[:limit]:
            return text[:text.index(end, 0) + 1]
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "..."


def _ended(text):
    return text if text[-1:] in ".!?" else text + "."


def _pick(rng, templates, **fields):
    return rng.choice(templates).format(**fields)


def _week_rng(world, season, turn, *kind):
    return world.rng("commentary", season, turn, *kind)


def _race_rng(seed, season, turn, event, kind):
    return random.Random("|".join(str(k) for k in (seed, "commentary", season, turn, event, kind)))


def _places_before(world, season, turn):
    """League places as they stood before this week (the snapshot before this week's), else now."""
    snaps = [h for h in world.history if (h["season"], h["turn"]) < (season, turn)]
    clubs = (snaps[-1] if snaps else world.history[-1])["clubs"]
    return {cid: 1 + sum(1 for o in clubs.values() if o["points"] > c["points"]) for cid, c in clubs.items()}


def _head_to_head(world, season, turn, ai_clubs):
    """The Claude-versus-Codex sentence, with a lead change when the leader differs from last week."""
    if not {"claude", "codex"} <= set(ai_clubs) or not world.history:
        return None
    now = world.history[-1]["clubs"]
    diff = now["claude"]["points"] - now["codex"]["points"]
    rng = _week_rng(world, season, turn, "head_to_head")
    if diff == 0:
        return _pick(rng, H2H_LEVEL, points=now["claude"]["points"])
    leader, trailer = ("Claude", "Codex") if diff > 0 else ("Codex", "Claude")
    fields = {"leader": leader, "trailer": trailer, "gap": abs(diff)}
    if len(world.history) > 1:
        before = world.history[-2]["clubs"]
        old = before["claude"]["points"] - before["codex"]["points"]
        if old and (old > 0) != (diff > 0):
            return _pick(rng, H2H_CHANGE, **fields)
    return _pick(rng, H2H_LEAD, **fields)


def _upset(world, season, turn):
    """An upset sentence when a club from the bottom half of the league (before the meet) won a final."""
    result = world.results[-1] if world.results else None
    if not result or (result["season"], result["turn"]) != (season, turn):
        return None
    places = _places_before(world, season, turn)
    half = len(places) / 2
    wins = []
    for event, lanes in sorted(result["events"].items()):
        final = [x for x in lanes if x["reached"] == "final" and x["time"] is not None]
        if final and places.get(final[0]["club_id"], 0) > half:
            wins.append((event, final[0]))
    if not wins:
        return None
    rng = _week_rng(world, season, turn, "upset")
    event, win = rng.choice(wins)
    return _pick(rng, UPSET, club=win["club"], place=ordinal(places[win["club_id"]]), event=event_words(event))


def _milestone(world, season, turn):
    clubs = world.history[-1]["clubs"] if world.history else {}
    if not clubs:
        return None
    top = max(c["points"] for c in clubs.values())
    leaders = sorted(world.clubs[cid]["name"] for cid, c in clubs.items() if c["points"] == top)
    leader = " and ".join(leaders) if len(leaders) <= 2 else None
    rng = _week_rng(world, season, turn, "milestone")
    left = TURNS_PER_SEASON - turn
    if turn == TURNS_PER_SEASON // 2:
        if leader is None:
            return _pick(rng, HALFWAY_OPEN, season=season)
        return _pick(rng, HALFWAY, season=season, leader=leader, points=top)
    if left == 0:
        return rng.choice(LAST_WEEK)
    if left < 4 and leader:
        words = weeks_words(left)
        return _pick(rng, FINAL_WEEKS, left=words, left_cap=words[0].upper() + words[1:], leader=leader, points=top)
    return None


def _blunder(world, season, turn):
    for cid, mem in sorted(getattr(world, "bot_memory", {}).items()):
        for s, w, text in mem.get("story", []):
            if (s, w) != (season, turn):
                continue
            club = world.clubs[cid]["name"]
            rng = _week_rng(world, season, turn, "blunder")
            if "forgot" in text:
                return _pick(rng, BLUNDER_EASY, club=club)
            if "mix-up" in text:
                found = re.search(r"[MW]_K[124]_\d+", text)
                return _pick(rng, BLUNDER_ENTRY, club=club, event=event_words(found.group(0)) if found else "race")
            if "random" in text:
                return _pick(rng, BLUNDER_RANDOM, club=club)
    return None


def week_lines(world, entry, ai_clubs):
    """Sentences for one played week (entry is the match-log entry run.play_turn returned).

    At most MAX_SENTENCES sentences: the intro and each AI club's standing always, then the most
    newsworthy extras that still fit."""
    season, turn = entry["season"], entry["turn"]
    meet = MEETS.get(turn)
    monday = week_info(season, turn)[0]
    rng = _week_rng(world, season, turn, "intro")
    template = rng.choice(WEEK_INTRO)
    tail = ""
    if meet:
        tail = _pick(rng, RACE_DAY, meet=speakable(meet[0]))
    else:
        upcoming = [t for t in sorted(MEETS) if t > turn]
        if upcoming:
            tail = _pick(rng, COUNTDOWN, meet=speakable(MEETS[upcoming[0]][0]), away=weeks_words(upcoming[0] - turn))
    intro = template.format(season=season, turn=turn, date=f"{monday.day} {monday:%B}", tail=tail)

    clubs = {}                    # cid -> [standing sentence, extras...]
    extras = []                   # (priority, order, cid or None, text)
    order = list(ai_clubs)
    _week_rng(world, season, turn, "order").shuffle(order)       # which club's extras come first
    for cid, club_name in ai_clubs.items():
        who, club = COACH[cid], world.clubs[cid]
        place = place_text(world, cid).replace(" of ", " out of ")      # joint places, as in the reports
        clubs[cid] = [_pick(_week_rng(world, season, turn, "standing", cid), STANDING,
                            who=who, club=club_name, place=place, points=club["points"])]
        k = order.index(cid)
        decision = (entry.get("decisions") or {}).get(cid) or {}
        for n in (entry.get("news") or {}).get(cid, []):
            hurt = re.match(r"(.+?): (.+?) injury in training, out for (\d+) week", n)
            if hurt:
                site = speakable(hurt.group(2))
                extras.append((3, k, cid, _pick(_week_rng(world, season, turn, "injury", cid), INJURY, who=who,
                               athlete=speakable(hurt.group(1)), injury=("an " if site[0] in "aeiou" else "a ") + site,
                               weeks=weeks_words(int(hurt.group(3))))))
                break
        press = " ".join(str(decision.get("press") or "").split())
        aimed = next((x for x in world.exchanges
                      if (x["season"], x["turn"], x["from"]) == (season, turn, club_name)), None)
        if press and aimed:                       # a jab at a rival is worth saying early
            extras.append((2, k, cid, f"{who} to {speakable(aimed['to'])}: {_ended(speakable(_first_sentence(press)))}"))
        elif press:
            extras.append((4, k, cid, _pick(_week_rng(world, season, turn, "press", cid), PRESS,
                                            who=who, press=_ended(speakable(_first_sentence(press))))))
        card = (entry.get("dilemmas") or {}).get(cid)
        if card:
            choice = decision.get("dilemma") if decision.get("dilemma") in card["options"] else card["default"]
            text = speakable(_first_sentence(card["text"], 200)).rstrip(".!? ")
            extras.append((5, k, cid, _pick(_week_rng(world, season, turn, "dilemma", cid), DILEMMA,
                                            who=who, text=text, choice=speakable(choice))))
        elif not press and decision.get("reasoning"):
            extras.append((5, k, cid, _pick(_week_rng(world, season, turn, "reasoning", cid), REASONING,
                                            who=who, text=_ended(speakable(_first_sentence(decision["reasoning"]))))))

    for headline in (entry.get("headlines") or [])[:1]:          # cup ties, comebacks, rivalries, surprises
        extras.append((1, 0, None, _ended(speakable(headline.replace(" CUP", " Cup").replace("CLUB", "Club")))))
    league = []                     # league-wide lines, said after the clubs
    if turn == TURNS_PER_SEASON and world.champions:
        champ = world.champions[-1]
        extras.append((0, 0, "champion", _pick(_week_rng(world, season, turn, "champion"), CHAMPION,
                                               club=champ["club"], points=champ["points"])))
    for priority, line in ((1, _head_to_head(world, season, turn, ai_clubs)), (2, _upset(world, season, turn)),
                           (2, _milestone(world, season, turn) if turn != TURNS_PER_SEASON or not world.champions
                            else None),
                           (6, _blunder(world, season, turn))):
        if line:
            extras.append((priority, 0, None, line))

    used = sentence_count(intro) + sum(sentence_count(v[0]) for v in clubs.values())
    for priority, _, cid, text in sorted(extras, key=lambda e: (e[0], e[1])):
        n = sentence_count(text)
        if used + n > MAX_SENTENCES:
            continue
        used += n
        if cid in clubs:
            clubs[cid].append(text)
        else:
            league.append((priority, cid, text))
    lines = [intro] + [" ".join(clubs[cid]) for cid in ai_clubs]
    champion = [t for _, cid, t in league if cid == "champion"]
    rest = [t for p, cid, t in sorted(league, key=lambda x: x[0]) if cid != "champion"]
    return lines + rest + champion


def race_lines(result, ai_names, seed=0, places=None):
    """{event: {"intro": text, "result": text}} for every final of a meet result.

    seed (the match seed) varies the phrasing between matches; places ({club id: league place
    before the meet}) lets the result call an upset when a bottom-half club wins."""
    out = {}
    season, turn = result.get("season"), result.get("turn")
    for event, lanes in result["events"].items():
        final = [x for x in lanes if x["reached"] == "final"]
        if not any(x["time"] is not None for x in final):
            continue

        def rng(kind):
            return _race_rng(seed, season, turn, event, kind)

        words = event_words(event)
        intro = _pick(rng("intro"), RACE_INTRO, event=words, meet=speakable(result["name"]),
                       conditions=speakable(result["conditions"]))
        ai_in = sorted({ai_names[x["club"]] for x in final if x["club"] in ai_names})
        if ai_in:
            many = len(ai_in) > 1
            intro += _pick(rng("ai_in"), AI_IN, names=" and ".join(ai_in), are="are" if many else "is",
                           have="have" if many else "has")
        intro += rng("go").choice(GO)
        podium = [x for x in final if x["time"] is not None][:3]
        win = podium[0]
        if win["club"] in ai_names:
            text = _pick(rng("ai_win"), AI_WIN, club=win["club"], time=time_words(win["time"]), who=ai_names[win["club"]])
        else:
            text = _pick(rng("result"), WIN, club=win["club"], time=time_words(win["time"]), event=words)
        if len(podium) > 1:
            text += f" {podium[1]['club']} second"
        if len(podium) > 2:
            text += f", {podium[2]['club']} third"
        text += "."
        if len(podium) > 1:
            margin = round(podium[1]["time"] - win["time"], 2)
            if margin < PHOTO_FINISH:
                text += _pick(rng("photo"), PHOTO, margin=f"{margin:.2f}")
            elif margin < CLOSE_FINISH:
                text += _pick(rng("close"), CLOSE, margin=f"{margin:.2f}")
        if places and places.get(win.get("club_id"), 0) > len(places) / 2:
            text += _pick(rng("upset"), RACE_UPSET, club=win["club"], place=ordinal(places[win["club_id"]]))
        behind = {}
        for x in final:
            if x["club"] in ai_names and x not in podium:
                behind.setdefault(ai_names[x["club"]], []).append(ordinal(x["place"]))
        for who, spots in behind.items():
            text += f" {who} finishes {spots[0]}." if len(spots) == 1 else f" {who}'s boats finish {' and '.join(spots)}."
        for x in final:
            if x["status"]:
                text += f" Drama: {x['club']} {x['status']}!"
        out[event] = {"intro": intro, "result": text}
    return out
