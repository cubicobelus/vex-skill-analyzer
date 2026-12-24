"""Turn the clean season databases into the data files the app reads.

    py -3 v3/tools/export_app.py            every season
    py -3 v3/tools/export_app.py pushback   one season (the steps after it still need all three databases)

Writes v3/app/data/<season>/ (committed). The app only reads these files, so
changing the rating means changing RATING below and running this again; no
page code has to change. The databases are opened read-only. predict_model.py then
adds the match predictor, extra stats and more records, graph_stats.py the stat graph's,
timeline.py the monthly averages and awards.py the awards.
"""
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import date

import numpy as np

import awards
import graph_stats
import predict_model
import team_regions
import timeline
import rating_test as R

# The leaderboard rating. Season-long online margin plus skills.
RATING = R.Settings(rating="online_margin", fading=False, skills=True)
RATE = 0.05                                                             # smallest step after a match
SKILLS_WEIGHT = {"overunder": 0.2, "highstakes": 0.366, "pushback": 0.593}   # margin points per skills point
SHORTFALL = 0.5             # skills below what a team's match results suggest: how much of the gap counts against it
EXPECT_FROM = 20            # matches a team needs to help set what results suggest
EXPECT_TEAMS = 100          # with fewer such teams (early season), a team without runs counts as the middle team

NAMES = {"overunder": ("Over Under", "2023-24"), "highstakes": ("High Stakes", "2024-25"),
         "pushback": ("Push Back", "2025-26")}
SHARD = 400                 # teams per history file
EVENT_SHARD = 40            # events per match file
RECORDS = predict_model.RECORDS     # places in each season record
IMPROVED_FROM = 20          # matches a team needs before January 1 to count as most improved
BEST_RECORD_FROM = 50       # matches a team needs for the best win rate
WINNER, FINALIST, SEMI, QUARTER, R16, QUALS, DIVISION = 1, 2, 3, 4, 5, 6, 7
DOME = {WINNER: WINNER, FINALIST: 8, SEMI: 9, QUARTER: 10, R16: 11}     # Worlds: division winners play on in the Dome
STAGE = {5: FINALIST, 4: SEMI, 3: QUARTER, 6: R16, 7: R16}              # round number -> finish when knocked out


def skills_by_day(con, index, days, teams):
    """Best driver and programming so far at the end of each day."""
    rows = con.execute("SELECT e.EventDate, s.TeamID, s.Type, s.Score FROM Skill s JOIN Event e USING (EventID) "
                       "ORDER BY e.EventDate").fetchall()
    rows = [(date.fromisoformat(a).toordinal(), index[t], 0 if ty == "driver" else 1, sc)
            for a, t, ty, sc in rows if t in index]
    best, has, p = np.zeros((2, teams)), np.zeros(teams, dtype=bool), 0
    for day in days:
        while p < len(rows) and rows[p][0] <= day:
            _, t, ty, sc = rows[p]
            best[ty, t] = max(best[ty, t], sc)
            has[t] = True
            p += 1
        yield day, best, has


def soft_skills(total, has, middle, values, share, played):
    """Best skills as the rating counts them. No runs: what the team's match results suggest. Below that: part of the gap."""
    expected, known = np.full(len(total), middle), has & (played >= EXPECT_FROM)
    if known.sum() > EXPECT_TEAMS:
        slope, base = np.polyfit(values[known], total[known], 1)
        expected = np.maximum(0, base + slope * values * share)
    counted = np.where(has, total, expected)
    return np.where(counted < expected, expected - SHORTFALL * (expected - counted), counted)


def histories(d, con, season):
    """Rating, world rank and best skills of every team at the end of each day it had an event."""
    index = {t: k for k, t in enumerate(d.team_ids)}
    event_day = {e: date.fromisoformat(day).toordinal() for e, day in con.execute("SELECT EventID, EventDate FROM Event")}
    active = {}
    for e, t in con.execute("SELECT DISTINCT EventID, TeamID FROM RatedTeamMatch UNION SELECT EventID, TeamID FROM Skill"):
        if t in index:
            active.setdefault(event_day[e], set()).add(index[t])
    days = sorted(set(active) | set(d.day))
    model = R.make_rating(d, RATING, RATE)
    played, i, after = np.zeros(d.T), 0, {}
    w = SKILLS_WEIGHT[season]
    for day, best, has in skills_by_day(con, index, days, d.T):
        while i < d.n and d.day[i] <= day:
            model.update(i)
            for t in d.teams[i]:
                played[t] += 1
            i += 1
        total = best.sum(axis=0)
        middle = np.median(total[has]) if has.any() else 0.0
        values, mean = model.final(RATING)
        share = played / (played + RATING.n0)
        values = values + w * (soft_skills(total, has, middle, values, share, played) - middle)
        shown = mean + (values - mean) * share
        order = np.sort(-shown[played > 0])
        for t in active.get(day, ()):
            rank = int(np.searchsorted(order, -shown[t])) + 1 if played[t] else None
            after[t, day] = (round(float(shown[t]), 1), rank, int(total[t]) if has[t] else None)
    return shown, best.copy(), has.copy(), after, event_day


def finishes(con):
    """How far each team got at each event: {(event, team): finish code}, and {event: overall finals division}."""
    finals = {}
    for e, dv, level in con.execute("SELECT DISTINCT m.EventID, m.DivisionID, e.Level FROM RatedMatch m "
                                    "JOIN Event e USING (EventID) WHERE m.Round = 5"):
        finals.setdefault((e, level), set()).add(dv)
    # Big events run a final in each division, then an overall final in an extra division
    # (numbered 100 and up, or the last one at Worlds).
    split = {e for (e, _), dvs in finals.items() if len(dvs) > 1}
    worlds = {e for e, level in finals if level == "World"}
    overall = {e: max(dvs) for (e, level), dvs in finals.items()
               if len(dvs) > 1 and (max(dvs) >= 100 or level == "World")}
    seen = {}
    for e, dv, rnd, order, team, own, opp in con.execute(
            "SELECT m.EventID, m.DivisionID, m.Round, r.StageOrder, t.TeamID, t.Score, t.OppScore "
            "FROM RatedMatch m JOIN Round r USING (Round) JOIN RatedTeamMatch t USING (MatchID) "
            "WHERE m.IsElim = 1 ORDER BY m.Seq"):
        seen.setdefault((e, team), {}).setdefault(dv, {}).setdefault((order, rnd), []).append((own > opp) - (own < opp))
    out = {}
    for (e, team), divisions in seen.items():
        def result(dv):
            (_, rnd), res = max(divisions[dv].items())
            won = sum(res) > 0 or (sum(res) == 0 and res[-1] > 0)
            return WINNER if rnd == 5 and won else STAGE[rnd]
        top = overall.get(e)
        if top in divisions:
            code = result(top)
            out[e, team] = DOME[code] if e in worlds else code if code in (WINNER, FINALIST) else DIVISION
        else:
            code = min(result(dv) for dv in divisions)
            out[e, team] = DIVISION if code == WINNER and e in split else code
    return out, overall


MS_EVENT = re.compile(r"\bMS\b|_MS\b|middle[- ]school|初中", re.I)
HS_EVENT = re.compile(r"\bHS\b|_HS\b|high[- ]school|高中", re.I)
BLENDED = re.compile(r"blend|初高|combined|\b(MS|middle)( school)?s? ?([/&+,-]|and|or) ?(HS|high)\b|\b(HS|high)( school)?s? ?([/&+,-]|and|or) ?(MS|middle)\b", re.I)
HOST = re.compile(r"(\bat|@|hosted by) [^:;,()]*?(middle|high)[- ]school", re.I)      # where it was held, not who played


def names_and_grades(con, season):
    """Each team's name and grade as they were that season: {TeamID: (name, grade)}.

    The API only knows today's name and grade, but numbers get passed on and teams move up. So:
    - Grade: the Worlds a team played settles it. Over Under then uses v2's database, saved in June 2024.
      Otherwise one middle-school-only event means middle school (those teams may play up at high school
      events, never the reverse), then high-school-only events mean high school, then today's grade.
    - Name: Over Under uses v2's. High Stakes does too when the grade shows the number changed hands later.
    """
    v2 = sqlite3.connect(f"file:{(R.V3.parent / 'v2-nationals' / 'VRCv5OUstats.db').as_posix()}?mode=ro", uri=True)
    then = {n.strip().upper(): (name, g) for n, name, g in v2.execute("SELECT TeamNumber, TeamName, GradeLevel FROM Team")}
    v2.close()
    kinds = {}
    for t, name, level in con.execute("SELECT p.TeamID, e.Name, e.Level FROM (SELECT EventID, TeamID FROM RatedTeamMatch "
                                      "UNION SELECT EventID, TeamID FROM Skill) p JOIN Event e USING (EventID)"):
        name = HOST.sub("", name)
        ms, hs = bool(MS_EVENT.search(name)), bool(HS_EVENT.search(name))
        if ms != hs and not BLENDED.search(name):
            grade = "Middle School" if ms else "High School"
            kinds.setdefault(t, set()).update({grade, f"Worlds {grade}"} if level == "World" else {grade})
    out = {}
    for t, number, name, grade in con.execute("SELECT TeamID, TeamNumber, TeamName, Grade FROM Team"):
        old_name, old_grade = then.get(number.upper(), (None, None))
        seen, today = kinds.get(t, set()), grade
        for g in ("High School", "Middle School"):
            if f"Worlds {g}" in seen:
                grade = g
                break
        else:
            if season == "overunder" and old_grade:
                grade = old_grade
            else:
                grade = next((g for g in ("Middle School", "High School") if g in seen), grade)
        if old_name and (season == "overunder" or (season == "highstakes" and grade == old_grade != today)):
            name = old_name
        out[t] = (name, grade)
    return out


def season_records(d, matches, teams, grades, place, after):
    """The season's best for everyone, high school and middle school: {"": lists, "0": lists, "1": lists}.

    predict_model.py adds the lists it works out. matches: (event spot, app match row) in playing order. Match records
    need the alliance that set them in that grade. Only teams on the leaderboard count, which leaves out college teams.
    """
    split, first, last = R.SPLIT_DAY, {}, {}
    count_before = Counter(t for i in range(d.n) if d.day[i] < split for t in d.teams[i])
    for (t, day), (rating, _, _) in after.items():
        if day < split and day > first.get(t, (0,))[0]:
            first[t] = (day, rating)
        if day > last.get(t, (0,))[0]:
            last[t] = (day, rating)
    streak, run = {}, {}
    for i in range(d.n):
        for side, t in enumerate(d.teams[i]):
            own, opp = (d.red[i], d.blue[i]) if side < 2 else (d.blue[i], d.red[i])
            if own > opp:
                run.setdefault(t, []).append(d.day[i])
                if len(run[t]) > streak.get(t, (0,))[0]:
                    streak[t] = (len(run[t]), run[t][0], d.day[i])
            else:
                run[t] = []
    iso = lambda n: date.fromordinal(n).isoformat()

    out = {}
    for grade in ("", "0", "1"):
        fits = lambda t: grade == "" or grades[t] == int(grade)
        high, lost = [], []
        for i, (event, row) in enumerate(matches):
            if d.red[i] == d.blue[i]:
                continue
            red_won = d.red[i] > d.blue[i]
            sides = d.teams[i][:2], d.teams[i][2:]
            winners, losers = sides if red_won else sides[::-1]
            if all(map(fits, losers)):
                lost.append((min(d.red[i], d.blue[i]), i, losers))
            if all(map(fits, winners)):
                high.append((max(d.red[i], d.blue[i]), i, winners))

        def best(found):
            seen, rows = set(), []
            for value, i, pair in sorted(found, key=lambda x: (-x[0], x[1])):
                pair = frozenset(pair)
                if pair not in seen:                       # one place per alliance
                    seen.add(pair)
                    rows.append([int(value), *matches[i]])
                    if len(rows) == RECORDS:
                        break
            return rows

        def top(found):
            return [row for _, _, row in sorted(found, key=lambda x: (-x[0], x[1]))[:RECORDS]]

        ours = [t for t in range(d.T) if fits(t)]
        row = lambda t: teams[place[t]]
        out[grade] = {
            "high": best(high), "lost": best(lost),
            "streak": top((streak[t][0], place[t], [streak[t][0], place[t], iso(streak[t][1]), iso(streak[t][2])]) for t in ours if t in streak),
            "improved": top((last[t][1] - first[t][1], place[t], [round(last[t][1] - first[t][1], 1), place[t], first[t][1], last[t][1]])
                            for t in ours if t in first and count_before[t] >= IMPROVED_FROM and last[t][0] >= split),
            "wins": top((row(t)[12], place[t], [row(t)[12], place[t]]) for t in ours),
            "rate": top(((row(t)[7] + row(t)[9] / 2) / sum(row(t)[7:10]), place[t], [round((row(t)[7] + row(t)[9] / 2) / sum(row(t)[7:10]), 4), place[t]])
                        for t in ours if sum(row(t)[7:10]) >= BEST_RECORD_FROM)}
    return out


def write(path, call, data):
    """Data files are scripts that hand their contents to the app, so they also load from a double-clicked page."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    path.write_text(f"VSA.{call}({text});\n", encoding="utf-8", newline="\n")
    return path.stat().st_size


def export(season):
    R.use_season(season)
    d = R.load_data()
    con = sqlite3.connect(f"file:{R.DB_PATH.as_posix()}?mode=ro", uri=True)
    shown, best, has, after, event_day = histories(d, con, season)
    finish, overall = finishes(con)
    played = con.execute("SELECT EventID, DivisionID, Round, Instance, MatchNum FROM RatedMatch ORDER BY Seq").fetchall()

    record = {}
    for e, t, res, n in con.execute("SELECT EventID, TeamID, Result, COUNT(*) FROM RatedTeamMatch GROUP BY 1, 2, 3"):
        record.setdefault((e, t), Counter())[res] += n
    skills = {}
    for e, t, ty, score, rank in con.execute("SELECT EventID, TeamID, Type, Score, Rank FROM Skill"):
        s = skills.setdefault((e, t), [0, 0, None])
        s[0 if ty == "driver" else 1] = score
        s[2] = rank if s[2] is None else min(s[2], rank)
    size = dict(((e, dv), n) for e, dv, n in con.execute(
        "SELECT EventID, DivisionID, COUNT(*) FROM Ranking GROUP BY 1, 2"))
    quals = {}
    for e, dv, t, rank in con.execute("SELECT EventID, DivisionID, TeamID, Rank FROM Ranking WHERE Rank > 0 "
                                      "AND EventID IN (SELECT EventID FROM Match WHERE RedScore + BlueScore > 0) ORDER BY DivisionID DESC"):
        quals[e, t] = (rank, size[e, dv])               # lowest division number wins: overall finals have no quals

    by_team = {}
    for e, t in set(record) | set(skills):
        by_team.setdefault(t, []).append(e)
    used = sorted({e for lst in by_team.values() for e in lst}, key=lambda e: (event_day[e], e))
    spot = {e: k for k, e in enumerate(used)}
    info = {r[0]: r[1:] for r in con.execute("SELECT EventID, Name, EventDate, Level, City, Region, Country FROM Event")}
    people = {r[0]: r[1:] for r in con.execute(
        "SELECT TeamID, TeamNumber, TeamName, Organization, Region, Country, Grade FROM Team")}
    then = names_and_grades(con, season)
    con.close()

    order = np.argsort(-shown, kind="stable")
    teams, history = [], []
    for t in order:
        team = d.team_ids[t]
        total, wins, skills_wins, rows = Counter(), 0, 0, []
        for e in sorted(by_team[team], key=spot.get):
            rec, sk = record.get((e, team), Counter()), skills.get((e, team))
            total += rec
            end = finish.get((e, team), QUALS if rec else 0)
            wins += end == WINNER
            skills_wins += bool(sk and sk[2] == 1 and sk[0] + sk[1] > 0)
            rating, rank, so_far = after[t, event_day[e]]
            rows.append([spot[e], *quals.get((e, team), (None, None)), rec["W"], rec["L"], rec["T"], end,
                         *(sk or (None, None, None)), rating, rank, so_far])
        number, _, org, region, country, _ = people[team]
        name, grade = then[team]
        teams.append([number, name or "", org or "", region or "", country or "", {"High School": 0, "Middle School": 1}.get(grade, 2),
                      round(float(shown[t]), 1), total["W"], total["L"], total["T"],
                      int(best[0, t]) if has[t] else None, int(best[1, t]) if has[t] else None, wins, skills_wins, team])
        history.append(rows)

    place = {int(t): k for k, t in enumerate(order)}
    matches = []                                            # playing order: (event, [round, instance, number, red, red, blue, blue, scores, overall])
    for i, (e, dv, rnd, instance, num) in enumerate(played):
        matches.append((spot[e], [rnd, instance, num, *(place[t] for t in d.teams[i]), int(d.red[i]), int(d.blue[i]),
                                  int(overall.get(e) == dv and rnd != 2)]))
    grades = {t: teams[k][5] for t, k in place.items()}
    records = season_records(d, matches, teams, grades, place, after)
    by_event = [[] for _ in used]
    for k, row in matches:
        by_event[k].append(row)

    out = R.V3 / "app" / "data" / season
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.js"):
        old.unlink()
    name, years = NAMES[season]
    bytes_out = write(out / "teams.js", "teams", {
        "season": season, "name": name, "years": years, "matches": d.n, "last": max(info[e][1] for e in used),
        "shard": SHARD, "eventShard": EVENT_SHARD, "teams": teams})
    bytes_out += write(out / "events.js", "events", {"season": season, "events": [list(info[e]) for e in used]})
    for k in range(0, len(history), SHARD):
        bytes_out += write(out / f"history-{k // SHARD}.js", "history",
                           {"season": season, "part": k // SHARD, "rows": history[k:k + SHARD]})
    for k in range(0, len(used), EVENT_SHARD):
        bytes_out += write(out / f"matches-{k // EVENT_SHARD}.js", "matches",
                           {"season": season, "part": k // EVENT_SHARD, "events": by_event[k:k + EVENT_SHARD]})
    bytes_out += write(out / "records.js", "records", {
        "season": season, "improvedFrom": IMPROVED_FROM, "rateFrom": BEST_RECORD_FROM, "lists": records})
    print(f"{season}: {len(teams)} teams, {len(used)} events, {bytes_out / 1e6:.1f} MB in {len(list(out.glob('*.js')))} files",
          flush=True)


if __name__ == "__main__":
    # The later steps read every season, so stop before anything is overwritten.
    missing = [f"{s}-clean.db" for s in R.SEASONS if not (R.V3 / "data" / f"{s}-clean.db").exists()]
    if missing:
        raise SystemExit(f"Missing in v3/data/: {', '.join(missing)}. An export needs all three seasons. Nothing was changed.")
    for s in sys.argv[1:] or list(R.SEASONS):
        export(s)
    predict_model.main()                                    # needs all three seasons
    team_regions.main()
    graph_stats.main()
    timeline.main()
    awards.main()
