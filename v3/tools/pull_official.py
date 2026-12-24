"""Pull a season's official V5RC results from the VEX Events API into v3's own SQLite databases, one per season.

Read-only and slow on purpose: one request every 1.5 seconds. Safe to stop and rerun; finished
divisions are skipped. The API token is read from a file outside the repo and never printed.

Usage (from the repo root):
    py -3 v3/tools/pull_official.py events                 # the season's event list and divisions
    py -3 v3/tools/pull_official.py divisions [--limit N] [--sku RE-VRC-23-3476 ...]
    py -3 v3/tools/pull_official.py skills [--limit N] [--sku ...]   # best driver and programming score per team per event
    py -3 v3/tools/pull_official.py awards [--limit N] [--sku ...]   # awards, winning teams and what they qualify for
    py -3 v3/tools/pull_official.py teams [--limit N]      # school, location and grade for every team in Team
    py -3 v3/tools/pull_official.py all                    # events, divisions, skills, awards and teams in one go
    py -3 v3/tools/pull_official.py status
Add --season highstakes (2024-25) or --season pushback (2025-26); the default is overunder (2023-24).
Token file: VEX_EVENTS_TOKEN_FILE, or ~/.config/vex-events-token.txt
"""
import argparse, json, os, sqlite3, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

SEASONS = {  # V5RC season ids in the API (VEX U and VEX AI have their own)
    "overunder": (181, "Over Under 2023-24"),
    "highstakes": (190, "High Stakes 2024-25"),
    "pushback": (197, "Push Back 2025-26"),
}
BASE = "https://events.vex.com/api/v2"
PAUSE = 1.5
DATA = Path(__file__).resolve().parent.parent / "data"  # holds <season>-official.db
TOKEN_FILE = Path(os.environ.get("VEX_EVENTS_TOKEN_FILE", Path.home() / ".config" / "vex-events-token.txt"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS Meta (Key TEXT PRIMARY KEY, Value TEXT);
CREATE TABLE IF NOT EXISTS Event (
  EventID INTEGER PRIMARY KEY, Sku TEXT UNIQUE, Name TEXT, Start TEXT, End TEXT, Level TEXT, EventType TEXT,
  Ongoing INTEGER, Venue TEXT, City TEXT, Region TEXT, Country TEXT, Lat REAL, Lon REAL);
CREATE TABLE IF NOT EXISTS Division (
  EventID INTEGER, DivisionID INTEGER, Name TEXT, Ord INTEGER, PRIMARY KEY (EventID, DivisionID));
CREATE TABLE IF NOT EXISTS Team (TeamID INTEGER PRIMARY KEY, TeamNumber TEXT);
CREATE TABLE IF NOT EXISTS TeamInfo (
  TeamID INTEGER PRIMARY KEY, TeamNumber TEXT, TeamName TEXT, Organization TEXT, City TEXT, Region TEXT,
  Country TEXT, Grade TEXT, Program TEXT, FetchedAt TEXT);
CREATE TABLE IF NOT EXISTS Match (
  MatchID INTEGER PRIMARY KEY, EventID INTEGER, DivisionID INTEGER, Round INTEGER, Instance INTEGER,
  MatchNum INTEGER, Name TEXT, Scheduled TEXT, Started TEXT, Field TEXT, RedScore INTEGER, BlueScore INTEGER);
CREATE TABLE IF NOT EXISTS MatchTeam (
  MatchID INTEGER, Color TEXT, Slot INTEGER, TeamID INTEGER, Sitting INTEGER, PRIMARY KEY (MatchID, Color, Slot));
CREATE TABLE IF NOT EXISTS Ranking (
  EventID INTEGER, DivisionID INTEGER, TeamID INTEGER, Rank INTEGER, Wins INTEGER, Losses INTEGER, Ties INTEGER,
  WP INTEGER, AP INTEGER, SP INTEGER, HighScore INTEGER, AvgPoints REAL, TotalPoints INTEGER,
  PRIMARY KEY (EventID, DivisionID, TeamID));
CREATE TABLE IF NOT EXISTS Skill (
  SkillID INTEGER PRIMARY KEY, EventID INTEGER, DivisionID INTEGER, TeamID INTEGER, Type TEXT, Rank INTEGER,
  Score INTEGER, Attempts INTEGER);
CREATE TABLE IF NOT EXISTS Award (
  AwardID INTEGER PRIMARY KEY, EventID INTEGER, Ord INTEGER, Title TEXT, Designation TEXT, Classification TEXT,
  IndividualWinners INTEGER);
CREATE TABLE IF NOT EXISTS AwardTeam (
  AwardID INTEGER, Slot INTEGER, DivisionID INTEGER, TeamID INTEGER, TeamNumber TEXT, PRIMARY KEY (AwardID, Slot));
CREATE TABLE IF NOT EXISTS AwardQualification (
  AwardID INTEGER, Slot INTEGER, Qualification TEXT, PRIMARY KEY (AwardID, Slot));
CREATE TABLE IF NOT EXISTS Fetched (
  EventID INTEGER, DivisionID INTEGER, Kind TEXT, Rows INTEGER, FetchedAt TEXT, PRIMARY KEY (EventID, DivisionID, Kind));
CREATE INDEX IF NOT EXISTS MatchEvent ON Match (EventID, DivisionID);
CREATE INDEX IF NOT EXISTS MatchTeamTeam ON MatchTeam (TeamID);
CREATE INDEX IF NOT EXISTS SkillEvent ON Skill (EventID);
CREATE INDEX IF NOT EXISTS SkillTeam ON Skill (TeamID);
CREATE INDEX IF NOT EXISTS AwardEvent ON Award (EventID);
CREATE INDEX IF NOT EXISTS AwardTeamTeam ON AwardTeam (TeamID);
"""


class Api:
    def __init__(self):
        if not TOKEN_FILE.exists():
            sys.exit(f"No token file at {TOKEN_FILE}")
        self.token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        self.last = 0.0
        self.count = 0

    def get(self, path, params):
        url = BASE + path + "?" + urllib.parse.urlencode(params, doseq=True)
        for attempt in range(5):
            wait = PAUSE - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            req = urllib.request.Request(url, headers={
                "Authorization": "Bearer " + self.token, "Accept": "application/json", "User-Agent": "vex-stats-check/0.1"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    self.last = time.time(); self.count += 1
                    return json.load(r)
            except urllib.error.HTTPError as e:
                self.last = time.time(); self.count += 1
                if e.code in (401, 403):
                    sys.exit(f"HTTP {e.code}: the token was refused. Stopping.")
                if e.code == 429 or e.code >= 500:
                    backoff = 30 * 2 ** attempt
                    print(f"  HTTP {e.code} on {path}, waiting {backoff}s", flush=True)
                    time.sleep(backoff); continue
                raise
            except (urllib.error.URLError, TimeoutError) as e:
                backoff = 30 * 2 ** attempt
                print(f"  network error on {path} ({e}), waiting {backoff}s", flush=True)
                time.sleep(backoff)
        sys.exit(f"Gave up on {path} after 5 tries. Rerun later; finished work is kept.")

    def get_all(self, path, params=None):
        out, page = [], 1
        while True:
            d = self.get(path, dict(params or {}, page=page, per_page=250))
            out += d["data"]
            if d["meta"]["current_page"] >= d["meta"]["last_page"]:
                return out
            page += 1


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pull_events(api, db, season):
    season_id, season_name = SEASONS[season]
    events = api.get_all("/events", {"season[]": season_id})
    for e in events:
        loc = e.get("location") or {}
        co = loc.get("coordinates") or {}
        db.execute("INSERT OR REPLACE INTO Event VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            e["id"], e["sku"], e["name"], e.get("start"), e.get("end"), e.get("level"), e.get("event_type"),
            int(bool(e.get("ongoing"))), loc.get("venue"), loc.get("city"), loc.get("region"), loc.get("country"),
            co.get("lat"), co.get("lon")))
        for d in e.get("divisions") or []:
            db.execute("INSERT OR REPLACE INTO Division VALUES (?,?,?,?)", (e["id"], d["id"], d.get("name"), d.get("order")))
    db.execute("INSERT OR REPLACE INTO Meta VALUES ('events_pulled_at', ?)", (now(),))
    db.execute("INSERT OR REPLACE INTO Meta VALUES ('season', ?)", (f"{season_id} {season_name}",))
    db.commit()
    print(f"{len(events)} events, {db.execute('SELECT COUNT(*) FROM Division').fetchone()[0]} divisions")


def team(db, t):
    db.execute("INSERT OR REPLACE INTO Team VALUES (?,?)", (t["id"], t.get("name")))
    return t["id"]


def pull_division(api, db, eid, did):
    ranks = api.get_all(f"/events/{eid}/divisions/{did}/rankings")
    for r in ranks:
        db.execute("INSERT OR REPLACE INTO Ranking VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            eid, did, team(db, r["team"]), r.get("rank"), r.get("wins"), r.get("losses"), r.get("ties"),
            r.get("wp"), r.get("ap"), r.get("sp"), r.get("high_score"), r.get("average_points"), r.get("total_points")))
    db.execute("INSERT OR REPLACE INTO Fetched VALUES (?,?,?,?,?)", (eid, did, "rankings", len(ranks), now()))
    matches = api.get_all(f"/events/{eid}/divisions/{did}/matches")
    for m in matches:
        al = {a["color"]: a for a in m.get("alliances") or []}
        db.execute("INSERT OR REPLACE INTO Match VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
            m["id"], eid, did, m.get("round"), m.get("instance"), m.get("matchnum"), m.get("name"), m.get("scheduled"),
            m.get("started"), m.get("field"), (al.get("red") or {}).get("score"), (al.get("blue") or {}).get("score")))
        db.execute("DELETE FROM MatchTeam WHERE MatchID=?", (m["id"],))
        for color, a in al.items():
            for slot, t in enumerate(a.get("teams") or [], 1):
                db.execute("INSERT INTO MatchTeam VALUES (?,?,?,?,?)", (m["id"], color, slot, team(db, t["team"]), int(bool(t.get("sitting")))))
    db.execute("INSERT OR REPLACE INTO Fetched VALUES (?,?,?,?,?)", (eid, did, "matches", len(matches), now()))
    db.commit()
    return len(ranks), len(matches)


def pull_divisions(api, db, limit=None, skus=None):
    q = """SELECT d.EventID, d.DivisionID, e.Sku FROM Division d JOIN Event e ON e.EventID = d.EventID
           WHERE NOT EXISTS (SELECT 1 FROM Fetched f WHERE f.EventID = d.EventID AND f.DivisionID = d.DivisionID AND f.Kind = 'matches')"""
    todo = db.execute(q + " ORDER BY e.Start, d.EventID, d.DivisionID").fetchall()
    if skus:
        todo = [t for t in todo if t[2] in skus]
    if limit:
        todo = todo[:limit]
    print(f"{len(todo)} divisions to pull", flush=True)
    t0 = time.time()
    for i, (eid, did, sku) in enumerate(todo, 1):
        try:
            nr, nm = pull_division(api, db, eid, did)
        except urllib.error.HTTPError as e:  # not marked as fetched, so a rerun tries it again
            db.rollback()
            print(f"  SKIPPED {sku} div {did}: HTTP {e.code}", flush=True)
            continue
        if i % 25 == 0 or i == len(todo) or skus:
            rate = (time.time() - t0) / i
            print(f"  {i}/{len(todo)} {sku} div {did}: {nr} rankings, {nm} matches; ~{rate * (len(todo) - i) / 60:.0f} min left", flush=True)
    db.execute("INSERT OR REPLACE INTO Meta VALUES ('divisions_pulled_at', ?)", (now(),))
    db.commit()


def pull_skills(api, db, limit=None, skus=None):
    """Skills results per event (DivisionID 0 in Fetched): one row per team and run type, with its best score."""
    todo = db.execute("""SELECT EventID, Sku FROM Event e WHERE NOT EXISTS (SELECT 1 FROM Fetched f
        WHERE f.EventID = e.EventID AND f.DivisionID = 0 AND f.Kind = 'skills') ORDER BY Start, EventID""").fetchall()
    if skus:
        todo = [t for t in todo if t[1] in skus]
    if limit:
        todo = todo[:limit]
    print(f"{len(todo)} events to pull skills for", flush=True)
    t0 = time.time()
    for i, (eid, sku) in enumerate(todo, 1):
        try:
            rows = api.get_all(f"/events/{eid}/skills")
        except urllib.error.HTTPError as e:
            print(f"  SKIPPED skills for {sku}: HTTP {e.code}", flush=True)
            continue
        db.execute("DELETE FROM Skill WHERE EventID=?", (eid,))
        for r in rows:
            db.execute("INSERT OR REPLACE INTO Skill VALUES (?,?,?,?,?,?,?,?)", (
                r["id"], eid, (r.get("division") or {}).get("id"), team(db, r["team"]), r.get("type"),
                r.get("rank"), r.get("score"), r.get("attempts")))
        db.execute("INSERT OR REPLACE INTO Fetched VALUES (?,?,?,?,?)", (eid, 0, "skills", len(rows), now()))
        db.commit()
        if i % 50 == 0 or i == len(todo) or skus:
            rate = (time.time() - t0) / i
            print(f"  {i}/{len(todo)} {sku}: {len(rows)} skills rows; ~{rate * (len(todo) - i) / 60:.0f} min left", flush=True)
    db.execute("INSERT OR REPLACE INTO Meta VALUES ('skills_pulled_at', ?)", (now(),))
    db.commit()


def pull_awards(api, db, limit=None, skus=None):
    """Awards per event (DivisionID 0 in Fetched). Individual winners are people, so only their count is kept.
    Winning teams keep their number here and are not added to Team, so this never changes another table's rows."""
    todo = db.execute("""SELECT EventID, Sku FROM Event e WHERE NOT EXISTS (SELECT 1 FROM Fetched f
        WHERE f.EventID = e.EventID AND f.DivisionID = 0 AND f.Kind = 'awards') ORDER BY Start, EventID""").fetchall()
    if skus:
        todo = [t for t in todo if t[1] in skus]
    if limit:
        todo = todo[:limit]
    print(f"{len(todo)} events to pull awards for", flush=True)
    t0 = time.time()
    for i, (eid, sku) in enumerate(todo, 1):
        try:
            rows = api.get_all(f"/events/{eid}/awards")
        except urllib.error.HTTPError as e:
            print(f"  SKIPPED awards for {sku}: HTTP {e.code}", flush=True)
            continue
        for t in ("AwardTeam", "AwardQualification"):
            db.execute(f"DELETE FROM {t} WHERE AwardID IN (SELECT AwardID FROM Award WHERE EventID=?)", (eid,))
        db.execute("DELETE FROM Award WHERE EventID=?", (eid,))
        for a in rows:
            db.execute("INSERT INTO Award VALUES (?,?,?,?,?,?,?)", (
                a["id"], eid, a.get("order"), a.get("title"), a.get("designation"), a.get("classification"),
                len(a.get("individualWinners") or [])))
            for slot, w in enumerate(a.get("teamWinners") or [], 1):
                t = w.get("team") or {}
                db.execute("INSERT INTO AwardTeam VALUES (?,?,?,?,?)", (
                    a["id"], slot, (w.get("division") or {}).get("id"), t.get("id"), t.get("name")))
            for slot, q in enumerate(a.get("qualifications") or [], 1):
                db.execute("INSERT INTO AwardQualification VALUES (?,?,?)", (a["id"], slot, q))
        db.execute("INSERT OR REPLACE INTO Fetched VALUES (?,?,?,?,?)", (eid, 0, "awards", len(rows), now()))
        db.commit()
        if i % 50 == 0 or i == len(todo) or skus:
            rate = (time.time() - t0) / i
            print(f"  {i}/{len(todo)} {sku}: {len(rows)} awards; ~{rate * (len(todo) - i) / 60:.0f} min left", flush=True)
    db.execute("INSERT OR REPLACE INTO Meta VALUES ('awards_pulled_at', ?)", (now(),))
    db.commit()


def pull_teams(api, db, limit=None):
    """Team details (school, location, grade) for every TeamID in Team that has no TeamInfo row yet."""
    ids = [r[0] for r in db.execute(
        "SELECT TeamID FROM Team WHERE TeamID NOT IN (SELECT TeamID FROM TeamInfo) ORDER BY TeamID")]
    chunks = [ids[i:i + 200] for i in range(0, len(ids), 200)]
    if limit:
        chunks = chunks[:limit]
    print(f"{len(ids)} teams to look up in {len(chunks)} requests", flush=True)
    for i, chunk in enumerate(chunks, 1):
        d = api.get("/teams", {"id[]": chunk, "per_page": 250})
        for t in d["data"]:
            loc = t.get("location") or {}
            prog = t.get("program") or {}
            db.execute("INSERT OR REPLACE INTO TeamInfo VALUES (?,?,?,?,?,?,?,?,?,?)", (
                t["id"], t.get("number"), t.get("team_name"), t.get("organization"), loc.get("city"), loc.get("region"),
                loc.get("country"), t.get("grade"), prog.get("code") or prog.get("name"), now()))
        db.commit()
        if i % 10 == 0 or i == len(chunks):
            print(f"  {i}/{len(chunks)} requests", flush=True)
    db.execute("INSERT OR REPLACE INTO Meta VALUES ('teams_pulled_at', ?)", (now(),))
    db.commit()


def status(db):
    for t in ("Event", "Division", "Team", "TeamInfo", "Match", "MatchTeam", "Ranking", "Skill", "Award", "AwardTeam",
              "AwardQualification"):
        print(f"{t}: {db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]}")
    done = db.execute("SELECT COUNT(*) FROM Fetched WHERE Kind='matches'").fetchone()[0]
    print(f"divisions done: {done} of {db.execute('SELECT COUNT(*) FROM Division').fetchone()[0]}")
    done = db.execute("SELECT COUNT(*) FROM Fetched WHERE Kind='skills'").fetchone()[0]
    print(f"skills events done: {done} of {db.execute('SELECT COUNT(*) FROM Event').fetchone()[0]}")
    done = db.execute("SELECT COUNT(*) FROM Fetched WHERE Kind='awards'").fetchone()[0]
    print(f"awards events done: {done} of {db.execute('SELECT COUNT(*) FROM Event').fetchone()[0]}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["events", "divisions", "skills", "awards", "teams", "all", "status"])
    p.add_argument("--season", choices=list(SEASONS), default="overunder")
    p.add_argument("--limit", type=int)
    p.add_argument("--sku", nargs="*")
    a = p.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / f"{a.season}-official.db")
    db.executescript(SCHEMA)
    if a.cmd == "status":
        return status(db)
    api = Api()
    if a.cmd in ("events", "all"):
        pull_events(api, db, a.season)
    if a.cmd in ("divisions", "all"):
        pull_divisions(api, db, a.limit, a.sku)
    if a.cmd in ("skills", "all"):
        pull_skills(api, db, a.limit, a.sku)
    if a.cmd in ("awards", "all"):
        pull_awards(api, db, a.limit, a.sku)
    if a.cmd in ("teams", "all"):
        pull_teams(api, db, a.limit)
    print(f"requests made: {api.count}")


if __name__ == "__main__":
    main()
