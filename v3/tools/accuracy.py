"""The README's accuracy table: how many Worlds matches each method calls right.

    py -3 v3/tools/accuracy.py          all three seasons (half a minute)

Needs no database, only v3/app/data/, and changes no files. Every method is frozen the day before Worlds and
graded on the same matches: no ties, and all four teams had played that season. A method that rates both alliances
exactly even gets half a point.

Match predictor  the formula in predict_model.py, each season with weights fitted on the other two
RSI              the leaderboard rating, with the settings in export_app.py. As a check it is also run to the end of
                 the season and compared with the RSI in the app
TrueSkill        the ratings in graph_stats.py; the alliance with the higher sum of means is the favorite
Win rate         (wins + half the ties + 5) / (matches + 10), so a team with few matches starts near 50%
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import export_app as E
import graph_stats as G
import predict_model as P


def rsi(rows, runs, size, season):
    """The leaderboard rating after these matches (in order) and skills runs [(team, driver, programming)]."""
    value, played, best, has = np.zeros(size), np.zeros(size), np.zeros((2, size)), np.zeros(size, bool)
    for r in rows:
        who = r[3:7]
        old = value[who]                                # a copy: a few matches list a team twice
        miss = r[7] - r[8] - old @ P.SIDE
        for t, start, side in zip(who, old, P.SIDE):
            value[t] = start + max(1 / (played[t] + 1), E.RATE) * side * miss / 2
            played[t] += 1
    for t, driver, prog in runs:
        best[0, t], best[1, t], has[t] = max(best[0, t], driver), max(best[1, t], prog), True
    total, share = best.sum(axis=0), played / (played + E.RATING.n0)
    middle = np.median(total[has])
    return (value + E.SKILLS_WEIGHT[season] * (E.soft_skills(total, has, middle, value, share, played) - middle)) * share


def win_rate(rows, size):
    won, played = np.zeros(size), np.zeros(size)
    for r in rows:
        won[r[3:7]] += 0.5 + 0.5 * np.sign(r[7] - r[8]) * P.SIDE
        played[r[3:7]] += 1
    return (won + 5) / (played + 10)


def season_calls(season):
    """The predictor's features and every other method's lead for red in each Worlds match, plus who won."""
    d = P.replay(season)
    teams, events, history, by_event = P.load(season)
    size, worlds = len(teams["teams"]), min(e[1] for e in events if e[2] == "World")
    rows = [(events[k][1], r) for k, event in enumerate(by_event) for r in event]
    runs = [(events[r[0]][1], (t, r[7], r[8])) for t, mine in enumerate(history) for r in mine if r[7] is not None]
    before = lambda dated: [x for day, x in dated if day < worlds]
    known, everything = before(rows), [r for _, r in rows]
    four = np.array([everything[i][3:7] for i in d["at"]])
    lead = lambda rating: np.round(rating[four] @ P.SIDE, 9)        # so rounding noise can't break an exact tie
    leads = {"RSI": lead(rsi(known, before(runs), size, season)),
             "TrueSkill win chance": lead(G.trueskill([r for r in known if len(set(r[3:7])) == 4], size)[0]),
             "Win rate only": lead(win_rate(known, size))}
    off = np.abs(rsi(everything, [x for _, x in runs], size, season) - np.array([t[6] for t in teams["teams"]], float)).max()
    return np.einsum("ijk,j->ik", d["frozen"], P.SIDE), leads, np.sign(d["red"] - d["blue"])[d["at"]], off


def main():
    with ProcessPoolExecutor(3) as pool:
        data = dict(zip(P.SEASONS, pool.map(season_calls, P.SEASONS)))
    table = {}
    for season, (gaps, leads, won, off) in data.items():
        others = [data[s] for s in P.SEASONS if s != season]
        weights = P.fit(np.concatenate([o[0] for o in others]), np.concatenate([0.5 + 0.5 * o[2] for o in others]))
        for name, lead in {"Match predictor": gaps @ weights, **leads}.items():
            table.setdefault(name, []).append((0.5 + 0.5 * np.sign(lead) * won)[won != 0].mean())
        print(f"{season}: {(won != 0).sum()} Worlds matches; largest difference from the RSI in the app: {off:.2f}")
    for name, hits in table.items():
        print(f"{name:22}" + "".join(f"{h:8.1%}" for h in hits))


if __name__ == "__main__":
    main()
