"""Match predictor and extra stats, worked out from the app's own data files.

    py -3 v3/tools/predict_model.py          all three seasons (about a minute)

Run by export_app.py after an export. It needs no database, only v3/app/data/, and writes per season:
- stats.js    each team's predictor strength, points in its matches and skills averages
- records.js  adds its own lists to the ones export_app.py wrote
- chances.js  red's win chance before every match, using only what came before it

A team's strength is a weighted sum of FEATURES. "Solved rating" finds the ratings that best explain every
margin of the season at once, with blowouts capped. A match counts half as much every 120 days back from the
day being predicted. A rating is a start value, plus the team's own part, plus a part shared by the teams of
its region and one shared by its country. The start value is what the skills scores and the team's strength
last season suggest (Over Under has no season before it, so skills alone). Schedule and points use all
matches equally.
The weights are a logistic fit over all three seasons: on Worlds, called from ratings frozen the day before,
for the predictor screen, and on every match for the match lists. The match lists also use recent form, which
follows a team through the day; on frozen ratings it added nothing. The formula was picked for calling the most
Worlds matches right. Hit rates are honest: each season is scored with weights fitted on the other two.
"""
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent.parent / "app" / "data"
SEASONS = {"overunder": 2024, "highstakes": 2025, "pushback": 2026}        # year of Worlds
FEATURES = ["solved rating", "schedule", "points scored", "points allowed"]
# solved rating: newer matches count more, with shared region and country parts, started from skills and last season
# schedule: the plain ratings (no start, all matches equal) of the opponents minus those of the partners
# points scored, points allowed: alliance points in the team's matches against the season's typical score
PULL = 12.0                 # how strongly a team's own part is held to zero, so to its start value, in matches
REGION, COUNTRY = 100.0, 30.0       # the same for the part shared by a region's teams and by a country's
HALF = 120                  # days for a match to count half as much in the solved rating
RECORDS = 50                # places in each season record
SIDE = np.array([1, 1, -1, -1])


def read(path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("(") + 1:text.rindex(")")])


def write(path, call, data):
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    path.write_text(f"VSA.{call}({text});\n", encoding="utf-8", newline="\n")


def load(season):
    folder = DATA / season
    teams, events = read(folder / "teams.js"), read(folder / "events.js")["events"]
    parts = lambda kind: [read(folder / f"{kind}-{k}.js") for k in range(len(list(folder.glob(f"{kind}-*.js"))))]
    history = [rows for p in parts("history") for rows in p["rows"]]
    by_event = [rows for p in parts("matches") for rows in p["events"]]
    return teams, events, history, by_event


def solve(who, side, y, pull, x, w=1.0, scale=1.0):
    """x with least sum w * (y - x[who] @ side)^2 + sum pull * x^2, by conjugate gradients starting from the x given.
    scale (how much data and pull each unknown has) makes it settle faster when those differ widely."""
    spread = lambda v: np.bincount(who.ravel(), (v[:, None] * side).ravel(), len(x))
    x, goal = x.copy(), spread(w * y)
    r = goal - spread(w * (x[who] @ side)) - pull * x
    z = r / scale
    p, old = z.copy(), r @ z
    enough = 1e-7 * (goal @ (goal / scale))
    while old > enough:
        step = spread(w * (p[who] @ side)) + pull * p
        a = old / (p @ step)
        x += a * p
        r -= a * step
        z = r / scale
        old, before = r @ z, old
        p = z + old / before * p
    return x


def capped(margin, unit):
    return 1.5 * np.tanh(margin / unit / 1.5)


def skill_points(best, has, unit):
    """Each team's best driver and programming runs against the middle team, in typical margins."""
    middle = np.median(best[:, has], axis=1) if has.any() else np.zeros(2)
    return np.where(has, (best - middle[:, None]).sum(axis=0), 0.0) / unit


def start_values(inputs, plain, known):
    """The mix of the inputs (teams x inputs) that best matches the plain ratings of well-known teams."""
    if known.sum() <= 100:
        return np.zeros(len(plain))
    return inputs @ np.linalg.lstsq(inputs[known], plain[known], rcond=None)[0]


def last_strength(season):
    """A finished season's final rating of each team, by team id: from skills, without fading or places."""
    teams, _, history, by_event = load(season)
    rows = [r for event in by_event for r in event]
    who, margin = np.array([r[3:7] for r in rows]), np.array([r[7] - r[8] for r in rows], float)
    size, unit = len(teams["teams"]), np.abs(margin).mean()
    best = np.array([[max((r[k] for r in mine if r[7] is not None), default=0) for mine in history] for k in (7, 8)], float)
    has = np.array([any(r[7] is not None for r in mine) for mine in history])
    y, none = capped(margin, unit), np.zeros(size)
    known = has & (np.bincount(who.ravel(), minlength=size) >= 20)
    start = start_values(skill_points(best, has, unit)[:, None], solve(who, SIDE, y, 5.0, none), known)
    rating = start + solve(who, SIDE, y - start[who] @ SIDE, PULL, none)
    return {t[14]: float(v) for t, v in zip(teams["teams"], rating)}


def replay(season):
    """The features of every team in every match, from earlier days only, plus those at the end of the season."""
    year = SEASONS[season]
    teams, events, history, by_event = load(season)
    size = len(teams["teams"])
    day = [date.fromisoformat(e[1]).toordinal() for e in events]
    spots = [k for k, rows in enumerate(by_event) for _ in rows]
    rows = [r for event in by_event for r in event]
    four = np.array([r[3:7] for r in rows])
    red, blue = np.array([r[7] for r in rows], float), np.array([r[8] for r in rows], float)
    margin = red - blue
    days = np.array([day[k] for k in spots])                       # events are stored in date order
    world = np.array([events[k][2] == "World" for k in spots])
    runs = {}
    for t, team_rows in enumerate(history):
        for r in team_rows:
            if r[7] is not None:
                runs.setdefault(day[r[0]], []).append((t, r[7] + 0.0, r[8] + 0.0))
    pending = sorted(runs)
    best, has = np.zeros((2, size)), np.zeros(size, bool)
    earlier = list(SEASONS)[:list(SEASONS).index(season)]
    previous = last_strength(earlier[-1]) if earlier else {}
    former = np.array([previous.get(t[14], 0.0) for t in teams["teams"]])   # 0 for a team that is new
    # the unknowns of the solved rating: every team's own part, then every region's, then every country's
    region = np.unique([f"{t[4] or ''}|{t[3] or ''}" for t in teams["teams"]], return_inverse=True)[1]
    country = np.unique([t[4] or "" for t in teams["teams"]], return_inverse=True)[1]
    counts = [size, region.max() + 1, country.max() + 1]
    region, country = region + size, country + size + counts[1]
    parts = np.concatenate([four, region[four], country[four]], axis=1)
    sides, pulls = np.tile(SIDE, 3), np.repeat([PULL, REGION, COUNTRY], counts)
    warm = {"plain": np.zeros(size), "faded": np.zeros(size), "parts": np.zeros(len(pulls))}   # yesterday's answers

    def features(n, limit):
        """Every team's features from the first n matches and the skills runs before day limit."""
        while pending and pending[0] < limit:
            for t, driver, prog in runs[pending.pop(0)]:
                best[0, t], best[1, t], has[t] = max(best[0, t], driver), max(best[1, t], prog), True
        if not n:
            return np.zeros((size, len(FEATURES)))
        who, unit = four[:n], np.abs(margin[:n]).mean()
        add = lambda v: np.bincount(who.ravel(), v.ravel(), size)
        count = add(np.ones((n, 4)))
        skills, y = skill_points(best, has, unit), capped(margin[:n], unit)
        warm["plain"] = plain = solve(who, SIDE, y, 5.0, warm["plain"])
        w = 0.5 ** ((min(limit, days[-1] + 1) - days[:n]) / HALF)    # counted from the day after the last match at most
        w *= n / w.sum()                                              # same total weight, so the pulls keep their meaning
        weighed = lambda cols, length: np.bincount(cols.ravel(), np.repeat(w, cols.shape[1]), length)
        warm["faded"] = faded = solve(who, SIDE, y, 5.0, warm["faded"], w, weighed(who, size) + 5.0)
        inputs = np.stack([skills, former], axis=1) if former.any() else skills[:, None]
        start = start_values(inputs, faded, has & (count >= 20))
        warm["parts"] = x = solve(parts[:n], sides, y - start[who] @ SIDE, pulls, warm["parts"], w, weighed(parts[:n], len(pulls)) + pulls)
        rating = start + x[:size] + x[region] + x[country]
        pair = plain[who]
        against = np.stack([pair[:, 2] + pair[:, 3]] * 2 + [pair[:, 0] + pair[:, 1]] * 2, axis=1)
        typical = (red[:n].mean() + blue[:n].mean()) / 2
        own, other = np.stack([red[:n]] * 2 + [blue[:n]] * 2, axis=1), np.stack([blue[:n]] * 2 + [red[:n]] * 2, axis=1)
        return np.stack([rating, add(against) / (count + 5), add(own - typical) / (count + 5) / unit, add(other - typical) / (count + 5) / unit], axis=1)

    now = np.zeros((len(rows), 4, len(FEATURES)))
    for today in np.unique(days):
        first, last = np.searchsorted(days, today), np.searchsorted(days, today, side="right")
        table = features(first, today)
        now[first:last] = table[four[first:last]]
        if today == days[world].min():
            seen = np.bincount(four[:first].ravel(), minlength=size) > 0
            at = np.where(world)[0]
            at = at[seen[four[at]].all(axis=1)]
            frozen = table[four[at]]
    form, recent = np.zeros(size), np.zeros((len(rows), 4, 1))
    unit = np.abs(margin).mean()
    for i, who in enumerate(four):
        recent[i, :, 0] = form[who] / unit
        form[who] += 0.3 * (margin[i] - form[who] @ SIDE) * SIDE / 2
    now = np.concatenate([now, recent], axis=2)
    return {"now": now, "frozen": frozen, "at": at, "final": features(len(rows), 10 ** 9), "red": red, "blue": blue,
            "year": days >= date(year, 1, 1).toordinal()}


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def fit(x, y, ridge=20.0):
    """Logistic weights without an intercept: swapping red and blue has to swap the chances."""
    spread = x.std(axis=0)
    x, w = x / spread, np.zeros(x.shape[1])
    for _ in range(30):
        p = sigmoid(x @ w)
        w += np.linalg.solve((x * (p * (1 - p))[:, None]).T @ x + ridge * np.eye(len(w)), x.T @ (y - p) - ridge * w)
    return w / spread


def hit(logit, y):
    live = y != 0.5
    return float(((logit > 0) == (y == 1))[live].mean())


def score_line(strength, d, at, points):
    """Total points and margin for the estimated score: (constants, average miss of the margin)."""
    margin, total = d["red"][at] - d["blue"][at], d["red"][at] + d["blue"][at]
    options = []
    for bend in (1, 2, 3, 5, 8):                      # huge gaps don't mean endless margins
        curve = np.tanh(strength / bend)
        top = float((curve * margin).sum() / (curve ** 2).sum())
        options.append((float(np.abs(margin - top * curve).mean()), top, bend))
    miss, top, bend = min(options)
    x = np.c_[np.ones(len(at)), points, np.abs(np.tanh(strength / bend))]
    return [float(v) for v in np.linalg.lstsq(x, total, rcond=None)[0]] + [top, bend], miss


def skills_stats(rows):
    """[events with runs, average driver, average programming, best total at one event, driver part of it] or None."""
    runs = [(r[7], r[8]) for r in rows if r[7] is not None]
    if not runs:
        return None
    drivers, progs = zip(*runs)
    return [len(runs), round(sum(drivers) / len(runs), 1), round(sum(progs) / len(runs), 1), *max((a + b, b, a) for a, b in runs)[::2]]


def pair_tallies(size, by_event):
    """Partners: [wins, losses, ties] together. Opponents: [wins of the lower index, wins of the other, ties]."""
    partners, rivals = {}, {}
    for rows in by_event:
        for r in rows:
            red, blue = ([t for t in side if t is not None and 0 <= t < size] for side in (r[3:5], r[5:7]))
            if set(red) & set(blue):                                # a team on both sides is bad data
                continue
            won = 0 if r[7] > r[8] else 1 if r[8] > r[7] else 2
            for side, flip in ((red, (0, 1, 2)), (blue, (1, 0, 2))):
                if len(side) == 2 and side[0] != side[1]:
                    partners.setdefault(tuple(sorted(side)), [0, 0, 0])[flip[won]] += 1
            for a in set(red):
                for b in set(blue):
                    rivals.setdefault((min(a, b), max(a, b)), [0, 0, 0])[won if a < b or won == 2 else 1 - won] += 1
    return partners, rivals


def seed_wins(by_event, history):
    """Each team's lowest quals rank that still won an event, lowest seeds first."""
    order = {7: 0, 6: 1, 3: 2, 4: 3, 5: 4}                          # elimination rounds, first to last
    found = []
    for t, rows in enumerate(history):
        won = [r for r in rows if r[6] == 1 and r[1] is not None]
        if won:
            r = min(won, key=lambda r: (-r[1], -r[2], r[0]))
            found.append((-r[1], -r[2], r[0], t))
    out = []
    for rank, size, spot, t in sorted(found):
        played = [m for m in by_event[spot] if m[0] != 2 and t in m[3:7]]
        partner = None
        if played:
            last = max(played, key=lambda m: (m[9], order.get(m[0], -1), m[1], m[2]))
            side = last[3:5] if t in last[3:5] else last[5:7]
            partner = next((i for i in side if i != t and i is not None and 0 <= i < len(history)), None)
        theirs = None if partner is None else next((r[1] for r in history[partner] if r[0] == spot), None)
        out.append([-rank, t, -size, spot, partner, theirs])
    return out


def record_lists(teams, by_event, chances, history):
    out = {}
    partners, rivals = pair_tallies(len(teams), by_event)
    seeds = seed_wins(by_event, history)
    for grade in ("", "0", "1"):
        fits = lambda pair: grade == "" or all(teams[t][5] == int(grade) for t in pair)
        upset, combined = [], []
        for spot, rows in enumerate(by_event):
            for r, p in zip(rows, chances[spot]):
                a, b = r[7], r[8]
                if fits(r[3:7]):
                    combined.append((-(a + b), len(combined), [a + b, spot, r], frozenset(r[3:7])))
                winners = r[3:5] if a > b else r[5:7]
                if a != b and min(a, b) > 0 and fits(winners):      # a 0 usually means a no-show or a disqualification
                    upset.append(((p if a > b else 1 - p), len(upset), [round(p if a > b else 1 - p, 4), spot, r], frozenset(winners)))
        lists = {}
        for key, found in (("upset", upset), ("combined", combined)):
            seen, lists[key] = set(), []
            for _, _, row, who in sorted(found, key=lambda f: f[:2]):
                if who not in seen:                                # one place per group of teams
                    seen.add(who)
                    lists[key].append(row)
                    if len(seen) == RECORDS:
                        break
        duos = sorted((-w, l, -(w + l + t), pair, [w, *pair, l, t]) for pair, (w, l, t) in partners.items() if w and fits(pair))
        lists["duo"] = [d[-1] for d in duos[:RECORDS]]
        met = sorted((-(x + y + t), abs(x - y), pair, [x + y + t, *(pair if x >= y else pair[::-1]), max(x, y), min(x, y), t])
                     for pair, (x, y, t) in rivals.items() if fits(pair))
        lists["rivalry"] = [m[-1] for m in met[:RECORDS]]
        lists["seed"] = [s for s in seeds if fits([s[1]])][:RECORDS]
        out[grade] = lists
    return out


def main():
    with ProcessPoolExecutor(3) as pool:
        data = dict(zip(SEASONS, pool.map(replay, SEASONS)))
    gap = lambda f: np.einsum("ijk,j->ik", f, SIDE)
    for d in data.values():
        d["then"], d["gaps"] = gap(d["frozen"]), gap(d["now"])
        d["y"] = 0.5 + 0.5 * np.sign(d["red"] - d["blue"])
        d["y_then"] = d["y"][d["at"]]

    def weights(x, y, seasons):
        return fit(np.concatenate([data[s][x] for s in seasons]), np.concatenate([data[s][y] for s in seasons]))

    every, worlds = weights("gaps", "y", SEASONS), weights("then", "y_then", SEASONS)
    print("weights (every match | Worlds):", ", ".join(f"{n} {a:.2f} | {b:.2f}" for n, a, b in zip(FEATURES, every, worlds)), f"recent form {every[-1]:.2f}")
    for season, d in data.items():
        others = [s for s in SEASONS if s != season]
        test, snap = d["gaps"] @ weights("gaps", "y", others), d["then"] @ weights("then", "y_then", others)
        for name, logit, real in (("before each match, from January", test[d["year"]], d["y"][d["year"]]), ("Worlds, frozen the day before", snap, d["y_then"])):
            p = sigmoid(logit)
            sure, won = np.maximum(p, 1 - p), np.where(logit > 0, real, 1 - real)
            bins = "  ".join(f"{sure[m].mean():.0%} said, {won[m].mean():.0%} won ({m.sum()})" for lo, hi in ((.5, .7), (.7, .9), (.9, 1.01)) for m in [(sure >= lo) & (sure < hi)] if m.any())
            print(f"{season}: {name}: {hit(logit, real):.1%} right;  {bins}")

        teams, _, history, by_event = load(season)
        late = np.where(d["year"])[0]
        points = d["now"][:, :, 2] + d["now"][:, :, 3]
        line, miss = score_line(d["gaps"][late, :len(FEATURES)] @ worlds, d, late, points[late].sum(axis=1))
        print(f"  estimated margin misses by {miss:.1f} on average")
        chance, chances, i = sigmoid(d["gaps"] @ every), [], 0
        for rows in by_event:
            chances.append(chance[i:i + len(rows)].tolist())
            i += len(rows)
        power, points = d["final"] @ worlds, d["final"][:, 2] + d["final"][:, 3]
        write(DATA / season / "stats.js", "stats", {
            "season": season, "hit": round(hit(snap, d["y_then"]), 3), "line": [round(v, 3) for v in line],
            "teams": [[round(float(a), 3), round(float(b), 3), skills_stats(rows)] for a, b, rows in zip(power, points, history)]})
        records = read(DATA / season / "records.js")
        for grade, lists in record_lists(teams["teams"], by_event, chances, history).items():
            records["lists"][grade].update(lists)
        write(DATA / season / "records.js", "records", records)
        write(DATA / season / "chances.js", "chances", {"season": season, "events": [[round(100 * p) for p in rows] for rows in chances]})


if __name__ == "__main__":
    main()
