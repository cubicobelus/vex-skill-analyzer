"""Rating test playground for one VEX season (Over Under, High Stakes or Push Back).

Replays every rated match in order. Before each match every rating predicts
the result from earlier matches only, then updates itself with the result.
Predictions are graded on a tuning period (before January 1, used to pick
tuned settings) and a test period (January 1 on).

Analysis only: the database is opened read-only, results go to v3/data/results
(Over Under) or v3/data/results/<season>.

    py -3 v3/tools/rating_test.py [--season highstakes] suite
    py -3 v3/tools/rating_test.py run --name X --rating wl --fading on --skills on
"""
import argparse
import copy
import csv
import json
import math
import sqlite3
import time
from dataclasses import dataclass, asdict, replace
from datetime import date
from pathlib import Path

import numpy as np

V3 = Path(__file__).resolve().parents[1]

# split: tuning < this, test >= this. worlds: first Worlds match date.
# points, skills: size of this game's match margins and skills totals relative to Over Under, measured on the
# tuning period only (average margin 42.9 / 14.3 / 42.6, average best driver + programming 109.2 / 29.9 / 36.5).
# They stretch the tuning grids below, so every game is searched over the same range in its own units.
SEASONS = {
    "overunder": dict(split=date(2024, 1, 1), worlds=date(2024, 4, 25), worlds_events=(53690, 53691),
                      state="RE-VRC-23-5000", points=1.0, skills=1.0),
    "highstakes": dict(split=date(2025, 1, 1), worlds=date(2025, 5, 6), worlds_events=(58909, 58910),
                       state="RE-V5RC-24-8741", points=0.333, skills=0.273),
    "pushback": dict(split=date(2026, 1, 1), worlds=date(2026, 4, 21), worlds_events=(64025, 64026),
                     state="RE-V5RC-25-2309", points=0.993, skills=0.335),
}
MU0, SIGMA0, BETA = 25.0, 25.0 / 3, 25.0 / 6


def use_season(name):
    """Point the module at one season's database, dates and tuning grids."""
    global DB_PATH, RESULTS, SPLIT_DAY, WORLDS_DAY, WORLDS_EVENTS, STATE_SKU, POINTS, SKILLS
    c = SEASONS[name]
    DB_PATH = V3 / "data" / f"{name}-clean.db"
    RESULTS = V3 / "data" / "results" if name == "overunder" else V3 / "data" / "results" / name
    SPLIT_DAY, WORLDS_DAY = c["split"].toordinal(), c["worlds"].toordinal()
    WORLDS_EVENTS, STATE_SKU, POINTS, SKILLS = c["worlds_events"], c["state"], c["points"], c["skills"]


use_season("overunder")
S0 = SIGMA0 ** 2                                # starting (and maximum) sigma^2

SCALE_GRID = [5, 8, 12, 16, 20, 25, 30, 40]     # margin points per logistic unit
SKILLS_SCALE_GRID = [10, 20, 40, 60, 80, 120]
W_GRID = [0, 0.05, 0.1, 0.2, 0.3, 0.5]          # margin points per skills point
WL_W_GRID = [0, 0.005, 0.01, 0.02, 0.04, 0.08]  # mu per skills point
KMIN_GRID = [0.01, 0.02, 0.05]                  # season-long online floor
KFIX_GRID = [0.05, 0.1, 0.15, 0.2, 0.3]         # fading online fixed rate
TAU_GRID = [25 / 300, 0.25, 0.5, 1.0]           # wl fading: sigma growth per match


# ----------------------------------------------------------------- settings
@dataclass
class Settings:
    rating: str = "wl"           # avg opr ccwm online_opr online_margin wl skills_only
    fading: bool = False         # recent matches count more
    skills: bool = False         # add a tuned skills term to the prediction
    idle: float = 0.0            # idle-weeks uncertainty rate r (0 = off)
    half_life: float = 60.0      # days, for fading score ratings
    tau: float = 25 / 300        # wl fading: sigma growth per match
    certainty: bool = True       # leaderboard: shrink / penalise uncertain teams
    z: float = 3.0               # wl leaderboard: mu - z*sigma
    n0: float = 10.0             # score leaderboard: n / (n + n0) shrink
    match_bonus: float = 0.0     # leaderboard: + b * log(1 + n)


# --------------------------------------------------------------------- data
class Data:
    """All matches as arrays, plus things worked out once and reused by runs."""


def load_data():
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT MatchID, EventID, COALESCE(DivisionID,-1), EventDate, IsElim, RedScore, BlueScore,"
        " Red1, Red2, Blue1, Blue2 FROM RatedMatch ORDER BY Seq").fetchall()
    d = Data()
    d.n = len(rows)
    d.ev = [r[1] for r in rows]
    d.div = [r[2] for r in rows]
    d.day = [date.fromisoformat(r[3]).toordinal() for r in rows]
    d.elim = np.array([r[4] for r in rows], dtype=bool)
    d.red = [float(r[5]) for r in rows]
    d.blue = [float(r[6]) for r in rows]
    team_ids = sorted({t for r in rows for t in r[7:11]})
    index = {t: k for k, t in enumerate(team_ids)}
    d.T = len(team_ids)
    d.teams = [tuple(index[t] for t in r[7:11]) for r in rows]   # red1 red2 blue1 blue2
    d.team_ids = team_ids

    info = {r[0]: r[1:] for r in con.execute("SELECT TeamID, TeamNumber, Region, Country FROM Team")}
    d.team_number = [info[t][0] for t in team_ids]
    d.team_region = [(info[t][1] or info[t][2] or "Unknown") for t in team_ids]
    d.team_n = np.bincount(np.array(d.teams).ravel(), minlength=d.T)

    day_arr = np.array(d.day)
    d.tune = day_arr < SPLIT_DAY
    d.test = ~d.tune
    d.quals = ~d.elim
    d.worlds_idx = np.array([i for i in range(d.n) if d.ev[i] in WORLDS_EVENTS])
    d.first_worlds = int(d.worlds_idx.min())
    red, blue = np.array(d.red), np.array(d.blue)
    d.y = np.where(red > blue, 1.0, np.where(red < blue, 0.0, 0.5))

    build_gaps(d)
    build_skills(d, con)
    build_division_ratings(d)
    build_regions(d)
    con.close()
    return d


def build_gaps(d):
    """Weeks since each team's previous match (rolling), and from the Worlds snapshot (frozen)."""
    last = {}
    d.gap_roll = []
    frozen_last = None
    for i in range(d.n):
        if i == d.first_worlds:
            frozen_last = dict(last)
        d.gap_roll.append(tuple((d.day[i] - last[t]) / 7 if t in last else 0.0 for t in d.teams[i]))
        for t in d.teams[i]:
            last[t] = d.day[i]
    d.gap_frozen = []
    for j in d.worlds_idx:
        d.gap_frozen.append(tuple((WORLDS_DAY - frozen_last[t]) / 7 if t in frozen_last else 0.0
                                  for t in d.teams[int(j)]))


def build_skills(d, con):
    """Skills value (best driver + best programming) per team, only from events dated before each match."""
    index = {t: k for k, t in enumerate(d.team_ids)}
    rows = con.execute("SELECT e.EventDate, s.TeamID, s.Type, s.Score FROM Skill s JOIN Event e "
                       "ON e.EventID = s.EventID ORDER BY e.EventDate").fetchall()
    rows = [(date.fromisoformat(r[0]).toordinal(), index[r[1]], r[2], r[3]) for r in rows if r[1] in index]
    best = {"driver": np.zeros(d.T), "programming": np.zeros(d.T)}
    has = np.zeros(d.T, dtype=bool)
    dates = sorted(set(d.day) | {max(d.day) + 1})
    at = {}
    p = 0
    for D in dates:
        while p < len(rows) and rows[p][0] < D:        # strictly earlier events only
            _, t, typ, score = rows[p]
            best[typ][t] = max(best[typ][t], score)
            has[t] = True
            p += 1
        total = best["driver"] + best["programming"]
        vals = np.where(has, total, np.median(total[has]) if has.any() else 0.0)
        at[D] = vals
    d.skills_final = at[max(d.day) + 1]
    sk = np.zeros((d.n, 4))
    for i in range(d.n):
        sk[i] = at[d.day[i]][list(d.teams[i])]
    d.sk_diff = sk[:, 0] + sk[:, 1] - sk[:, 2] - sk[:, 3]
    fz = np.array([at[WORLDS_DAY][list(d.teams[int(j)])] for j in d.worlds_idx])
    d.sk_diff_fz = fz[:, 0] + fz[:, 1] - fz[:, 2] - fz[:, 3]


def build_division_ratings(d):
    """Least-squares OPR and CCWM for each (event, division), using qual matches only."""
    groups = {}
    for i in range(d.n):
        if not d.elim[i]:
            groups.setdefault((d.ev[i], d.div[i]), []).append(i)
    d.team_divs = [[] for _ in range(d.T)]     # per team: (event day, opr, ccwm, qual matches)
    d.division_opr = {}
    for key, idxs in groups.items():
        local = {}
        for i in idxs:
            for t in d.teams[i]:
                local.setdefault(t, len(local))
        A = np.zeros((2 * len(idxs), len(local)))
        b = np.zeros((2 * len(idxs), 2))
        for r, i in enumerate(idxs):
            t = d.teams[i]
            A[2 * r, [local[t[0]], local[t[1]]]] = 1
            A[2 * r + 1, [local[t[2]], local[t[3]]]] = 1
            b[2 * r] = (d.red[i], d.red[i] - d.blue[i])
            b[2 * r + 1] = (d.blue[i], d.blue[i] - d.red[i])
        sol = np.linalg.lstsq(A, b, rcond=None)[0]
        counts = A.sum(axis=0)
        day = d.day[idxs[0]]
        for t, c in local.items():
            d.team_divs[t].append((day, sol[c, 0], sol[c, 1], counts[c]))
        d.division_opr[key] = {t: sol[c, 0] for t, c in local.items()}
    for lst in d.team_divs:
        lst.sort()


def build_regions(d):
    """Share of each region's pre-Worlds matches that include a team from another region."""
    region_of = d.team_region
    total, mixed, teams = {}, {}, {}
    for t, r in enumerate(region_of):
        teams[r] = teams.get(r, 0) + 1
    for i in range(d.n):
        if d.day[i] >= WORLDS_DAY:
            break
        regs = {region_of[t] for t in d.teams[i]}
        for r in regs:
            total[r] = total.get(r, 0) + 1
            if len(regs) > 1:
                mixed[r] = mixed.get(r, 0) + 1
    d.region_share = {r: mixed.get(r, 0) / total[r] for r in total}
    # a region needs at least 20 matches (and a known name) to be judged
    d.isolated = {r: (s, teams[r], total[r]) for r, s in d.region_share.items()
                  if s < 0.10 and total[r] >= 20 and r != "Unknown"}
    d.worlds_iso = np.array([any(region_of[t] in d.isolated for t in d.teams[int(j)]) for j in d.worlds_idx])


# ------------------------------------------------------------------ ratings
def pull(value, mean, weeks, r):
    """Idle time: shrink a rating toward the field mean by (1-r)^weeks (prediction only)."""
    return mean + (value - mean) * (1 - r) ** weeks if r else value


class FieldMean:
    """Running mean alliance score, shared by the score ratings."""
    def __init__(self):
        self.total, self.count = 0.0, 0

    def per_team(self):
        return self.total / self.count / 2 if self.count else 41.0 * POINTS

    def add(self, d, i):
        self.total += d.red[i] + d.blue[i]
        self.count += 2


class AvgRating:
    """Team value = (faded) average of half its alliance score."""
    def __init__(self, d, s):
        self.d, self.s = d, s
        self.S, self.W, self.last = [0.0] * d.T, [0.0] * d.T, [0] * d.T
        self.field = FieldMean()

    def predict(self, i, gaps, day):
        m = self.field.per_team()
        v = [pull(self.S[t] / self.W[t] if self.W[t] else m, m, g, self.s.idle)
             for t, g in zip(self.d.teams[i], gaps)]
        return v[0] + v[1] - v[2] - v[3], 1.0

    def update(self, i):
        d = self.d
        for t, alliance in zip(d.teams[i], (d.red[i],) * 2 + (d.blue[i],) * 2):
            f = 0.5 ** ((d.day[i] - self.last[t]) / self.s.half_life) if self.s.fading and self.W[t] else 1.0
            self.S[t] = self.S[t] * f + alliance / 2
            self.W[t] = self.W[t] * f + 1
            self.last[t] = d.day[i]
        self.field.add(d, i)

    def final(self, s=None):
        m = self.field.per_team()
        return np.array([self.S[t] / self.W[t] if self.W[t] else m for t in range(self.d.T)]), m


class DivisionRating:
    """OPR or CCWM from earlier divisions, weighted by qual-match count (and age if fading)."""
    def __init__(self, d, s, kind):
        self.d, self.s, self.kind = d, s, kind
        self.col = 1 if kind == "opr" else 2
        self.field = FieldMean()
        self.memo = {}

    def rating_at(self, t, day):
        key = (t, day)
        if key not in self.memo:
            num = den = 0.0
            for div_day, opr, ccwm, count in self.d.team_divs[t]:
                if div_day >= day:
                    break
                w = count * (0.5 ** ((day - div_day) / self.s.half_life) if self.s.fading else 1.0)
                num += w * (opr if self.col == 1 else ccwm)
                den += w
            self.memo[key] = num / den if den else None
        return self.memo[key]

    def default(self):
        return self.field.per_team() if self.kind == "opr" else 0.0

    def predict(self, i, gaps, day):
        m = self.default()
        v = []
        for t, g in zip(self.d.teams[i], gaps):
            x = self.rating_at(t, day)
            v.append(pull(m if x is None else x, m, g, self.s.idle))
        return v[0] + v[1] - v[2] - v[3], 1.0

    def update(self, i):
        self.field.add(self.d, i)

    def final(self, s=None):
        end = max(self.d.day) + 1
        m = self.default()
        vals = [self.rating_at(t, end) for t in range(self.d.T)]
        return np.array([m if x is None else x for x in vals]), m


class OnlineRating:
    """Online OPR (predict alliance score) or online margin rating, nudged after every match."""
    def __init__(self, d, s, kind, k):
        self.d, self.s, self.kind, self.k = d, s, kind, k
        self.value = [None] * d.T
        self.n = [0] * d.T
        self.field = FieldMean()

    def start(self):
        return self.field.per_team() if self.kind == "online_opr" else 0.0

    def stored(self, t):
        return self.start() if self.value[t] is None else self.value[t]

    def predict(self, i, gaps, day):
        m = self.start()
        v = [pull(self.stored(t), m, g, self.s.idle) for t, g in zip(self.d.teams[i], gaps)]
        return v[0] + v[1] - v[2] - v[3], 1.0

    def rate(self, t):
        return self.k if self.s.fading else max(1.0 / (self.n[t] + 1), self.k)

    def update(self, i):
        d = self.d
        t = d.teams[i]
        o = [self.stored(x) for x in t]
        if self.kind == "online_opr":
            errors = (d.red[i] - o[0] - o[1],) * 2 + (d.blue[i] - o[2] - o[3],) * 2
        else:
            e = (d.red[i] - d.blue[i]) - (o[0] + o[1] - o[2] - o[3])
            errors = (e, e, -e, -e)
        for x, old, err in zip(t, o, errors):
            self.value[x] = old + self.rate(x) * err / 2
            self.n[x] += 1
        self.field.add(d, i)

    def final(self, s=None):
        m = self.start()
        return np.array([self.stored(t) for t in range(self.d.T)]), m


class WlRating:
    """Weng-Lin (Bradley-Terry) win/loss rating with uncertainty, two-team alliances."""
    def __init__(self, d, s):
        self.d, self.s = d, s
        self.mu = [MU0] * d.T
        self.s2 = [S0] * d.T
        self.pending = None

    def grown_sigma(self, t, weeks, persist):
        """Sigma^2 after fading growth and idle growth, capped at the starting value."""
        s2 = self.s2[t]
        if persist and self.s.fading:
            s2 += self.s.tau ** 2
        s2 = min(s2 + self.s.idle ** 2 * weeks, S0)
        if persist:
            self.s2[t] = s2
        return s2

    def predict(self, i, gaps, day, persist=True):
        t = self.d.teams[i]
        s2 = [self.grown_sigma(x, g, persist) for x, g in zip(t, gaps)]
        mu = [self.mu[x] for x in t]
        muA, muB = mu[0] + mu[1], mu[2] + mu[3]
        s2A, s2B = s2[0] + s2[1], s2[2] + s2[3]
        c = math.sqrt(s2A + s2B + 2 * BETA ** 2)
        if persist:
            self.pending = (s2A, s2B, c, 1 / (1 + math.exp((muB - muA) / c)))
        return muA - muB, c

    def update(self, i):
        d = self.d
        s2A, s2B, c, pA = self.pending
        sA = 1.0 if d.red[i] > d.blue[i] else 0.0 if d.red[i] < d.blue[i] else 0.5
        for members, s2T, p, s in ((d.teams[i][:2], s2A, pA, sA), (d.teams[i][2:], s2B, 1 - pA, 1 - sA)):
            omega = s2T / c * (s - p)
            delta = math.sqrt(s2T) / c * s2T / c ** 2 * p * (1 - p)
            for t in members:
                share = self.s2[t] / s2T
                self.mu[t] += share * omega
                self.s2[t] *= max(1 - share * delta, 1e-4)

    def final(self, s):
        mu, sig = np.array(self.mu), np.sqrt(np.array(self.s2))
        return (mu - s.z * sig if s.certainty else mu), MU0


class SkillsOnlyRating:
    """No rating at all: the skills term does the work (margin = skills difference)."""
    def __init__(self, d, s):
        self.d = d

    def predict(self, i, gaps, day):
        return 0.0, 1.0

    def update(self, i):
        pass

    def final(self, s=None):
        return self.d.skills_final.copy(), float(np.median(self.d.skills_final))


def make_rating(d, s, k):
    if s.rating == "avg":
        return AvgRating(d, s)
    if s.rating in ("opr", "ccwm"):
        return DivisionRating(d, s, s.rating)
    if s.rating in ("online_opr", "online_margin"):
        return OnlineRating(d, s, s.rating, k)
    if s.rating == "wl":
        if k is not None:                # tuned fading step replaces the default tau
            s = replace(s, tau=k)
        return WlRating(d, s)
    return SkillsOnlyRating(d, s)


# ------------------------------------------------------------------- replay
class Replay:
    pass


def replay(d, s, k):
    """Run one rating through the whole season. Returns predictions and final state."""
    model = make_rating(d, s, k)
    margin, den = np.zeros(d.n), np.ones(d.n)
    fz_margin, fz_den = np.zeros(len(d.worlds_idx)), np.ones(len(d.worlds_idx))
    for i in range(d.n):
        if i == d.first_worlds:      # snapshot: predict every Worlds match, no updating
            for pos, j in enumerate(d.worlds_idx):
                if s.rating == "wl":
                    fz_margin[pos], fz_den[pos] = model.predict(int(j), d.gap_frozen[pos], WORLDS_DAY, persist=False)
                else:
                    fz_margin[pos], fz_den[pos] = model.predict(int(j), d.gap_frozen[pos], WORLDS_DAY)
        margin[i], den[i] = model.predict(i, d.gap_roll[i], d.day[i])
        model.update(i)
    r = Replay()
    r.margin, r.den, r.fz_margin, r.fz_den = margin, den, fz_margin, fz_den
    r.model = model
    return r


def replay_key(s, k):
    return (s.rating, s.fading, s.idle, s.half_life, s.tau, k)


# ------------------------------------------------------------------ metrics
def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -40, 40)))


def metrics(logit, y, mask):
    """Hit rate (ties out, P=0.5 counts half), Brier and log loss (ties = 0.5 outcome)."""
    logit, y = logit[mask], y[mask]
    p = np.clip(sigmoid(logit), 1e-9, 1 - 1e-9)
    live = y != 0.5
    hit = np.where(logit > 0, y == 1, y == 0).astype(float)
    hit[logit == 0] = 0.5
    return {"n": int(len(y)), "ties": int((~live).sum()),
            "hit": float(hit[live].mean()) if live.any() else float("nan"),
            "brier": float(np.mean((p - y) ** 2)),
            "logloss": float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))}


def tuning_score(logit, y, mask):
    m = metrics(logit, y, mask)
    return (round(m["hit"], 6), -m["logloss"])


# ----------------------------------------------------------------- one run
def grids(s):
    if s.rating == "skills_only":
        return [x * SKILLS for x in SKILLS_SCALE_GRID], [1.0]
    if s.rating == "wl":
        return [None], ([w / SKILLS for w in WL_W_GRID] if s.skills else [0.0])
    return [x * POINTS for x in SCALE_GRID], ([w * POINTS / SKILLS for w in W_GRID] if s.skills else [0.0])


def k_grid(s):
    if s.rating == "wl" and s.fading:
        return TAU_GRID
    if s.rating not in ("online_opr", "online_margin"):
        return [None]
    return KFIX_GRID if s.fading else KMIN_GRID


def run_one(d, name, s, cache, y=None):
    """Tune on the tuning period, then grade on the test period and Worlds-frozen."""
    y = d.y if y is None else y
    scales, ws = grids(s)
    best = None
    for k in k_grid(s):
        key = replay_key(s, k)
        if key not in cache:
            cache[key] = replay(d, s, k)
        rep = cache[key]
        for w in ws:
            for scale in scales:
                logit = (rep.margin + w * d.sk_diff) / (rep.den if scale is None else scale)
                score = tuning_score(logit, y, d.tune)
                if best is None or score > best[0]:
                    best = (score, k, w, scale, rep)
    _, k, w, scale, rep = best
    logit = (rep.margin + w * d.sk_diff) / (rep.den if scale is None else scale)
    fz_logit = (rep.fz_margin + w * d.sk_diff_fz) / (rep.fz_den if scale is None else scale)
    fz_y = y[d.worlds_idx]
    everyone = np.ones(len(fz_y), dtype=bool)
    result = {
        "name": name, "settings": asdict(s),
        "tuned": {"k": k, "w": w, "scale": scale},
        "tuning_hit": metrics(logit, y, d.tune)["hit"],
        "test": metrics(logit, y, d.test),
        "test_quals": metrics(logit, y, d.test & d.quals),
        "test_elims": metrics(logit, y, d.test & d.elim),
        "worlds_frozen": metrics(fz_logit, fz_y, everyone),
        "worlds_frozen_isolated": metrics(fz_logit, fz_y, d.worlds_iso),
        "worlds_frozen_rest": metrics(fz_logit, fz_y, ~d.worlds_iso),
    }
    values, mean = rep.model.final(s)
    if s.skills and s.rating != "skills_only":      # skills_only values are already skills
        values = values + w * (d.skills_final - np.median(d.skills_final))
    result["standings"] = make_standings(d, s, (values, mean))
    return result


# ---------------------------------------------------------------- standings
def make_standings(d, s, final):
    """Leaderboard: shrink toward the field mean by n / (n + n0), add a match bonus, rank."""
    values, mean = final
    n = d.team_n
    shown = values.copy()
    if s.certainty and s.rating != "wl":
        shown = mean + (values - mean) * n / (n + s.n0)
    if s.match_bonus:
        shown = shown + s.match_bonus * np.log1p(n)
    keep = [t for t in range(d.T) if n[t] >= 1]
    keep.sort(key=lambda t: -shown[t])
    return [{"rank": r + 1, "team": d.team_number[t], "rating": float(shown[t]), "n": int(n[t]),
             "region": d.team_region[t]} for r, t in enumerate(keep)]


def write_standings(name, standings):
    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / f"{name}_standings.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "TeamNumber", "rating", "n", "region"])
        for r in standings:
            w.writerow([r["rank"], r["team"], f"{r['rating']:.4f}", r["n"], r["region"]])


def read_standings(name):
    with open(RESULTS / f"{name}_standings.csv", newline="", encoding="utf-8") as f:
        return [{"rank": int(r["rank"]), "team": r["TeamNumber"], "rating": float(r["rating"]),
                 "n": int(r["n"]), "region": r["region"]} for r in csv.DictReader(f)]


def average_ranks(x):
    """Ranks 1..n with ties sharing their average rank."""
    _, inv, counts = np.unique(x, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    return (ends - (counts - 1) / 2)[inv]


def compare_standings(mine, ref):
    ref_by = {r["team"]: r for r in ref}
    mine_by = {r["team"]: r for r in mine}
    both = [t for t in mine_by if t in ref_by and mine_by[t]["n"] >= 20]
    a = average_ranks(np.array([-mine_by[t]["rating"] for t in both]))
    b = average_ranks(np.array([-ref_by[t]["rating"] for t in both]))
    spearman = float(np.corrcoef(a, b)[0, 1])
    top = lambda st: {r["team"] for r in st if r["rank"] <= 100}
    changes = [(ref_by[t]["rank"] - mine_by[t]["rank"], t) for t in ref_by
               if ref_by[t]["rank"] <= 300 and t in mine_by]
    changes.sort(reverse=True)
    fmt = lambda c: [{"team": t, "old": ref_by[t]["rank"], "new": mine_by[t]["rank"]} for _, t in c]
    return {"spearman": spearman, "top100_overlap": len(top(mine) & top(ref)),
            "risers": fmt(changes[:10]), "fallers": fmt(changes[::-1][:10]),
            "rank_74074Y": mine_by.get("74074Y", {}).get("rank")}


# -------------------------------------------------------------------- suite
def suite_runs():
    runs = [("avg", Settings(rating="avg"))]
    for rating in ("opr", "ccwm", "online_opr", "online_margin", "wl"):
        for fading in (False, True):
            for skills in (False, True):
                name = f"{rating}_{'fade' if fading else 'season'}_{'skills' if skills else 'noskills'}"
                runs.append((name, Settings(rating=rating, fading=fading, skills=skills)))
    runs.append(("skills_only", Settings(rating="skills_only", skills=True)))
    runs.append(("wl_fade_idle", Settings(rating="wl", fading=True, idle=0.5)))
    runs.append(("online_margin_fade_idle", Settings(rating="online_margin", fading=True, idle=0.02)))
    runs.append(("wl_season_noskills_nocert", Settings(rating="wl", certainty=False)))
    runs.append(("wl_season_noskills_bonus1", Settings(rating="wl", match_bonus=1.0)))
    return runs


REFERENCE = "wl_season_noskills"


def describe(s):
    bits = [s["rating"], "fade" if s["fading"] else "season"]
    if s["skills"]:
        bits.append("skills")
    if s["idle"]:
        bits.append(f"idle={s['idle']}")
    if not s["certainty"]:
        bits.append("nocert")
    if s["match_bonus"]:
        bits.append(f"bonus={s['match_bonus']}")
    return " ".join(bits)


def pct(x):
    return f"{100 * x:.1f}"


def results_table(results):
    head = ("| run | settings | tuned | test hit | quals | elims | WF hit | WF iso | WF rest | Brier | log loss "
            "| Spearman | top100 | 74074Y |")
    lines = [head, "|" + "---|" * 14]
    for r in results:
        t = r["tuned"]
        tuned = ", ".join(f"{k}={v:g}" for k, v in t.items() if v is not None) or "-"
        c = r.get("comparison") or {}
        lines.append("| " + " | ".join([
            r["name"], describe(r["settings"]), tuned,
            pct(r["test"]["hit"]), pct(r["test_quals"]["hit"]), pct(r["test_elims"]["hit"]),
            pct(r["worlds_frozen"]["hit"]), pct(r["worlds_frozen_isolated"]["hit"]),
            pct(r["worlds_frozen_rest"]["hit"]),
            f"{r['test']['brier']:.4f}", f"{r['test']['logloss']:.4f}",
            f"{c['spearman']:.3f}" if c else "-", str(c.get("top100_overlap", "-")),
            str(c.get("rank_74074Y", "-"))]) + " |")
    return "\n".join(lines)


def extra_sections(d, results):
    out = ["", "## Isolated regions (under 10% mixed matches before Worlds)", ""]
    for r, (share, nteams, nmatches) in sorted(d.isolated.items(), key=lambda kv: kv[1][0]):
        out.append(f"- {r}: {share * 100:.1f}% mixed, {nteams} teams, {nmatches} matches")
    out.append(f"- Worlds matches with an isolated-region team: {int(d.worlds_iso.sum())} of {len(d.worlds_iso)}")
    out += ["", "## Standings movers versus the reference (rank in reference -> rank in run)", ""]
    for r in results:
        c = r.get("comparison")
        if not c:
            continue
        fmt = lambda lst: ", ".join(f"{m['team']} {m['old']}->{m['new']}" for m in lst)
        out.append(f"- {r['name']}: risers {fmt(c['risers'])}; fallers {fmt(c['fallers'])}")
    out += ["", f"Teams in standings: {int((d.team_n >= 1).sum())}; with under 10 rated matches: "
                f"{int(((d.team_n >= 1) & (d.team_n < 10)).sum())}."]
    return out


def spot_check(d):
    """Top 5 OPRs of the Oklahoma HS State division that contains 74074Y."""
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    ev = con.execute("SELECT EventID, Name FROM Event WHERE Sku = ?", (STATE_SKU,)).fetchall()
    con.close()
    out = []
    me = d.team_number.index("74074Y")
    for eid, name in ev:
        for (e, dv), table in d.division_opr.items():
            if e == eid and me in table:
                top = sorted(table.items(), key=lambda kv: -kv[1])[:5]
                out.append({"event": name, "division": dv, "74074Y_opr": float(table[me]),
                            "top5": [(d.team_number[t], round(float(v), 2)) for t, v in top]})
    return out


def run_suite(d):
    cache, results = {}, []
    for name, s in suite_runs():
        t0 = time.time()
        r = run_one(d, name, s, cache)
        write_standings(name, r["standings"])
        results.append(r)
        print(f"  {name}: test hit {pct(r['test']['hit'])}% ({time.time() - t0:.0f}s)", flush=True)
    ref = next(r["standings"] for r in results if r["name"] == REFERENCE)
    for r in results:
        r["comparison"] = compare_standings(r["standings"], ref)
    spot = spot_check(d)
    table = results_table(results)
    md = ["# Rating test suite", "", f"Reference for standings comparison: {REFERENCE}. WF = Worlds-frozen "
          "(hit rate %), iso/rest = matches with / without a team from an isolated region. Hit rates in %.", "",
          table] + extra_sections(d, results)
    md += ["", "## OPR spot check (Oklahoma HS State, division with 74074Y)", "", json.dumps(spot, indent=1)]
    (RESULTS / "suite.md").write_text("\n".join(md), encoding="utf-8")
    slim = [{k: v for k, v in r.items() if k != "standings"} | {"standings_top10": r["standings"][:10]}
            for r in results]
    (RESULTS / "suite.json").write_text(json.dumps(
        {"runs": slim, "isolated_regions": {k: list(v) for k, v in d.isolated.items()}, "spot_check": spot},
        indent=1), encoding="utf-8")
    print("\n".join(md))


# ---------------------------------------------------------------------- CLI
def onoff(text):
    return text.lower() in ("on", "true", "1", "yes")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", choices=list(SEASONS), default="overunder", help="goes before suite / run")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("suite")
    r = sub.add_parser("run")
    r.add_argument("--name", required=True)
    r.add_argument("--rating", default="wl",
                   choices=["avg", "opr", "ccwm", "online_opr", "online_margin", "wl", "skills_only"])
    r.add_argument("--fading", type=onoff, default=False)
    r.add_argument("--skills", type=onoff, default=False)
    r.add_argument("--idle", type=float, default=0.0)
    r.add_argument("--half-life", type=float, default=60.0)
    r.add_argument("--tau", type=float, default=25 / 300)
    r.add_argument("--certainty", type=onoff, default=True)
    r.add_argument("--z", type=float, default=3.0)
    r.add_argument("--n0", type=float, default=10.0)
    r.add_argument("--match-bonus", type=float, default=0.0)
    r.add_argument("--ref", default=None, help="name of a saved run to compare standings against")
    r.add_argument("--leak-check", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    use_season(args.season)

    start = time.time()
    d = load_data()
    print(f"loaded {d.n} matches, {d.T} teams in {time.time() - start:.0f}s")
    if args.cmd == "suite":
        run_suite(d)
    else:
        s = Settings(rating=args.rating, fading=args.fading, skills=args.skills, idle=args.idle,
                     half_life=args.half_life, tau=args.tau, certainty=args.certainty, z=args.z,
                     n0=args.n0, match_bonus=args.match_bonus)
        y = d.y
        if args.leak_check:     # shuffle test-period outcomes: a fair model should drop to about 50%
            rng = np.random.default_rng(1)
            idx = np.where(d.test)[0]
            d = copy.copy(d)
            perm = rng.permutation(idx)
            red, blue = np.array(d.red), np.array(d.blue)
            red[idx], blue[idx] = red[perm], blue[perm]
            d.red, d.blue = red.tolist(), blue.tolist()
            y = np.where(red > blue, 1.0, np.where(red < blue, 0.0, 0.5))
        res = run_one(d, args.name, s, {}, y)
        if args.leak_check:
            print(f"LEAK CHECK ({args.rating}) test hit on shuffled outcomes: {pct(res['test']['hit'])}%")
            return
        write_standings(args.name, res["standings"])
        if args.ref:
            res["comparison"] = compare_standings(res["standings"], read_standings(args.ref))
        print(results_table([res]))
        print(json.dumps({k: v for k, v in res.items() if k != "standings"}, indent=1))
    print(f"done in {time.time() - start:.0f}s")


if __name__ == "__main__":
    main()
