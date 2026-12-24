"""The stat graph's extra stats, worked out from the app's own data files.

    py -3 v3/tools/graph_stats.py          all three seasons (under a minute)

Run by export_app.py after an export. It needs no database, only v3/app/data/, and writes graph.js per season.
One row per team, in leaderboard order: [TrueSkill, OPR, DPR, CCWM, average opponent RSI (raw scale), qualification matches].

OPR, DPR, CCWM  Solved for each event from its qualification matches, the way the VEX app does it: an alliance's score
                is the sum of its two teams' OPR, the score it allows the sum of their DPR, and CCWM = OPR - DPR.
                The season number is the average over a team's events, weighted by its matches there.
TrueSkill       One pass through every match in order, on wins, losses and ties only. Shown as mu - 3 sigma, so a
                team has to prove itself. Usual settings: mu 25, sigma 25/3, beta 25/6, tau 25/300, 1% ties.
                Written from the 2006 paper. Microsoft allows the name and method for non-commercial use only.
"""
import math

import numpy as np

from predict_model import DATA, SEASONS, load, write

QUALS = 2                                               # round number
MU, SIGMA, BETA, TAU, DRAW = 25.0, 25 / 3, 25 / 6, 25 / 300, 0.01


def pdf(x):
    return math.exp(-x * x / 2) / math.sqrt(2 * math.pi)


def cdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2))


def draw_margin():
    """The performance gap that counts as a tie, so that two even alliances tie DRAW of the time."""
    lo, hi = 0.0, 8.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if 2 * cdf(mid) - 1 < DRAW else (lo, mid)
    return lo * 2 * BETA


EPSILON = draw_margin()


def update(mu, var, tie):
    """New means and variances after one match. The first two teams won, unless it was a tie."""
    var = [v + TAU * TAU for v in var]
    c = math.sqrt(sum(var) + 4 * BETA * BETA)
    t, e = (mu[0] + mu[1] - mu[2] - mu[3]) / c, EPSILON / c
    if tie:
        chance = max(cdf(e - t) - cdf(-e - t), 1e-12)
        v = (pdf(-e - t) - pdf(e - t)) / chance
        w = v * v + ((e - t) * pdf(e - t) + (e + t) * pdf(e + t)) / chance
    else:
        v = pdf(t - e) / max(cdf(t - e), 1e-12)
        w = v * (v + t - e)
    side = (1, 1, -1, -1)
    return ([m + s * x / c * v for m, s, x in zip(mu, side, var)],
            [x * max(1 - x / (c * c) * w, 1e-4) for x in var])


def trueskill(rows, size):
    """Every team's mean and variance after these matches."""
    mu, var = [MU] * size, [SIGMA * SIGMA] * size
    for r in rows:
        who = r[3:7] if r[7] >= r[8] else r[5:7] + r[3:5]
        new = update([mu[t] for t in who], [var[t] for t in who], r[7] == r[8])
        for t, m, v in zip(who, *new):
            mu[t], var[t] = m, v
    return np.array(mu), np.array(var)


def event_ratings(rows):
    """{team: (OPR, DPR, qualification matches)} at one event. Divisions never share teams in quals, so they solve apart."""
    quals = [r for r in rows if r[0] == QUALS]
    if not quals:
        return {}
    teams = sorted({t for r in quals for t in r[3:7]})
    at = {t: k for k, t in enumerate(teams)}
    a, scores = np.zeros((2 * len(quals), len(teams))), np.zeros((2 * len(quals), 2))
    for k, r in enumerate(quals):
        for row, side, own, other in ((2 * k, r[3:5], r[7], r[8]), (2 * k + 1, r[5:7], r[8], r[7])):
            for t in side:
                a[row, at[t]] = 1
            scores[row] = own, other
    x = np.linalg.lstsq(a, scores, rcond=None)[0]
    return {t: (*x[k], int(a[:, k].sum())) for t, k in at.items()}


def main():
    for season in SEASONS:
        teams, _, _, by_event = load(season)
        by_event = [[r for r in event if len(set(r[3:7])) == 4] for event in by_event]      # a team listed twice is bad data
        size, rows = len(teams["teams"]), [r for event in by_event for r in event]
        mu, var = trueskill(rows, size)
        skill = mu - 3 * np.sqrt(var)
        total, quals = np.zeros((size, 2)), np.zeros(size, int)
        for event in by_event:
            for t, (opr, dpr, n) in event_ratings(event).items():
                total[t] += n * opr, n * dpr
                quals[t] += n
        rsi = np.array([t[6] for t in teams["teams"]])
        against, played = np.zeros(size), np.zeros(size, int)
        for r in rows:
            for side, other in ((r[3:5], r[5:7]), (r[5:7], r[3:5])):
                for t in side:
                    against[t] += rsi[other].mean()
                    played[t] += 1
        out = []
        for t in range(size):
            opr, dpr = total[t] / quals[t] if quals[t] else (None, None)
            number = lambda v: None if v is None else round(float(v), 1)
            out.append([round(float(skill[t]), 2) if played[t] else None, number(opr), number(dpr),
                        None if opr is None else number(opr - dpr),
                        round(float(against[t] / played[t]), 2) if played[t] else None, int(quals[t])])
        write(DATA / season / "graph.js", "graph", {"season": season, "teams": out})
        print(f"{season}: {size} teams, {sum(q > 0 for q in quals)} with OPR")


if __name__ == "__main__":
    main()
