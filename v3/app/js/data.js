// Loads the files written by v3/tools/export_app.py and turns their rows into named fields.
// They are scripts, not JSON, so the page also works when opened straight from a folder.
const VSA = { store: {}, waiting: {} };

VSA.SEASONS = [["overunder", "Over Under"], ["highstakes", "High Stakes"], ["pushback", "Push Back"]];
VSA.GRADES = ["High School", "Middle School"];
VSA.FINISH = ["", "Won", "Finalist", "Semifinals", "Quarterfinals", "Round of 16", "Quals only", "Won division",
  "Won division, Dome finalist", "Won division, Dome semifinals", "Won division, Dome quarterfinals", "Won division, Dome round of 16"];
// Worlds has a bracket in every division, and the division winners meet in the Dome.
VSA.finish = r => r.event.level !== "World" || !r.finish || r.finish > 5 ? VSA.FINISH[r.finish] || "Skills only"
  : r.finish === 1 ? "Won division and Dome" : `Division ${VSA.FINISH[r.finish].toLowerCase()}`;

VSA.season = s => VSA.store[s] ||= { history: {} };

VSA.load = src => VSA.waiting[src] ||= new Promise((done, fail) => {
  const tag = document.createElement("script");
  tag.src = src;
  tag.onload = done;
  tag.onerror = () => { delete VSA.waiting[src]; tag.remove(); fail(new Error(`Could not load ${src}`)); };
  document.head.append(tag);
});

VSA.teams = d => {
  const s = Object.assign(VSA.season(d.season), { name: d.name, years: `<span class="whole">${d.years}</span>`, matches: d.matches, shard: d.shard, eventShard: d.eventShard, byKey: new Map(), byId: new Map() });
  s.teams = d.teams.map((r, i) => {
    const t = { i, rank: i + 1, number: r[0], name: r[1], org: r[2], region: r[3], country: r[4], grade: r[5], rsi: r[6],
      w: r[7], l: r[8], t: r[9], driver: r[10], prog: r[11], wins: r[12], skillsWins: r[13], id: r[14] };
    t.played = t.w + t.l + t.t;
    t.winRate = t.played ? (t.w + t.t / 2) / t.played : 0;
    t.find = `${t.number} ${t.name} ${t.org}`.toLowerCase();
    t.letter = t.number.slice(-1);
    t.key = t.number;                                   // a few numbers were used by two teams
    for (let n = 2; s.byKey.has(t.key); n++) t.key = `${t.number}~${n}`;
    s.byKey.set(t.key, t);
    s.byId.set(t.id, t);
    return t;
  });
  // Every game scores differently, so RSI is shown on one scale for all seasons: a typical team is 50 and
  // 10 points is one standard deviation of that season's ratings. The order of the teams stays the same.
  const n = s.teams.length, mean = s.teams.reduce((sum, t) => sum + t.rsi, 0) / n;
  s.unit = 10 / Math.sqrt(s.teams.reduce((sum, t) => sum + (t.rsi - mean) ** 2, 0) / n);
  s.scale = v => 50 + (v - mean) * s.unit;
  for (const t of s.teams) t.rsi = s.scale(t.rsi);
};
VSA.events = d => {
  VSA.season(d.season).events = d.events.map(r => ({ name: r[0], date: r[1], level: r[2], city: r[3], region: r[4], country: r[5] }));
};
VSA.history = d => { VSA.season(d.season).history[d.part] = d.rows; };
VSA.matches = d => { (VSA.season(d.season).matchFiles ||= {})[d.part] = d.events; };
// Written by v3/tools/predict_model.py: predictor strength, points in a team's matches, skills averages.
VSA.stats = d => {
  const s = VSA.season(d.season);
  s.line = d.line; s.hit = d.hit;
  d.teams.forEach(([power, points, runs], i) => {
    const t = s.teams[i];
    t.power = power; t.points = points;
    [t.runs, t.avgDriver, t.avgProg, t.bestEvent, t.eventDriver] = runs || [0, null, null, null, null];
    t.eventProg = runs ? t.bestEvent - t.eventDriver : null;
    t.average = runs ? t.avgDriver + t.avgProg : null;
  });
  // Ranked like the official standings: best single event, ties broken by the season's highest programming run, then driver.
  s.bySkills = s.teams.filter(t => t.bestEvent != null).sort((a, b) => b.bestEvent - a.bestEvent || b.prog - a.prog || b.driver - a.driver || a.i - b.i);
  s.bySkills.forEach((t, i, all) => { const p = all[i - 1]; t.skillsRank = p && p.bestEvent === t.bestEvent && p.prog === t.prog && p.driver === t.driver ? p.skillsRank : i + 1; });
};
// Written by v3/tools/team_regions.py: the VEX event region of teams in split states, like California Region 4, and of teams in China. Canada goes by province.
VSA.areas = d => VSA.season(d.season).teams.forEach((t, i) => { t.area = d.names[d.teams[i]] || (t.country === "Canada" ? t.region : ""); });
// Written by v3/tools/graph_stats.py, for the stat graph.
VSA.graph = d => {
  const s = VSA.season(d.season);
  d.teams.forEach((r, i) => { const t = s.teams[i]; [t.trueskill, t.opr, t.dpr, t.ccwm] = r; t.faced = r[4] == null ? null : s.scale(r[4]); });
};
// Written by v3/tools/timeline.py: the average of all teams by month.
VSA.timeline = d => {
  VSA.season(d.season).months = d.months.map(([month, matches, points, margin, quals, awp, runs, skills, driver, prog]) =>
    ({ month, matches, points, margin, quals, awp, runs, skills, driver, prog }));
};
VSA.chances = d => { VSA.season(d.season).chances = d.events; };
VSA.records = d => { VSA.season(d.season).records = d; };

VSA.getSeason = async s => { await VSA.load(`data/${s}/teams.js`); await Promise.all([VSA.load(`data/${s}/stats.js`), VSA.load(`data/${s}/areas.js`)]); return VSA.season(s); };
VSA.getHistory = async (s, team) => {
  const season = VSA.season(s), part = Math.floor(team.i / season.shard);
  await Promise.all([VSA.load(`data/${s}/events.js`), VSA.load(`data/${s}/history-${part}.js`)]);
  return season.history[part][team.i % season.shard].map(r => ({
    spot: r[0], event: season.events[r[0]], qualRank: r[1], qualOf: r[2], w: r[3], l: r[4], t: r[5], finish: r[6],
    driver: r[7], prog: r[8], skillsRank: r[9], rsi: season.scale(r[10]), rank: r[11], best: r[12] }));
};

// One match row: [round, instance, number, red, red, blue, blue, red score, blue score, overall finals].
VSA.match = (season, r) => ({
  label: (r[9] ? "Overall " : "") + (r[0] === 2 ? `Q${r[2]}` : r[0] === 5 ? `Final ${r[2]}` : `${{ 3: "QF", 4: "SF", 6: "R16", 7: "R32" }[r[0]]} ${r[1]}-${r[2]}`),
  sides: [{ teams: [season.teams[r[3]], season.teams[r[4]]], score: r[7] }, { teams: [season.teams[r[5]], season.teams[r[6]]], score: r[8] }] });
// Every match a team played at one event: sides are red then blue, and own says which side the team was on.
VSA.getMatches = async (s, team, spot) => {
  const season = VSA.season(s), part = Math.floor(spot / season.eventShard);
  await Promise.all([VSA.load(`data/${s}/matches-${part}.js`), VSA.load(`data/${s}/chances.js`)]);
  return season.matchFiles[part][spot % season.eventShard].map((r, k) => ({ ...VSA.match(season, r), red: season.chances[spot][k] })).flatMap(m => {
    const own = m.sides.findIndex(a => a.teams.includes(team));
    return own < 0 ? [] : [{ ...m, own, chance: Math.min(99, Math.max(1, own ? 100 - m.red : m.red)), us: m.sides[own].score, them: m.sides[1 - own].score }];
  });
};
// Written by v3/tools/awards.py. Events from d.first on are ones no team page lists.
VSA.awards = d => { VSA.season(d.season).awards = d; };
VSA.awardCounts = d => VSA.season(d.season).teams.forEach((t, i) => { [t.awards, t.excellence] = d.teams[i] || [0, 0]; });
VSA.getAwardCounts = async s => { await VSA.getSeason(s); await VSA.load(`data/${s}/award-counts.js`); };
// The awards a team won, by event: [{ spot, event, titles }].
VSA.getAwards = async (s, team) => {
  await Promise.all([VSA.load(`data/${s}/events.js`), VSA.load(`data/${s}/awards.js`)]);
  const { events, awards: d } = VSA.season(s);
  return (d.teams[team.i] || []).map(([spot, ...won]) => {
    const [name, date] = d.events[spot - d.first] || [];
    return { spot, event: events[spot] || { name, date }, titles: won.map(k => d.titles[k]) };
  });
};
VSA.getRecords = async s => {
  await Promise.all([VSA.load(`data/${s}/events.js`), VSA.load(`data/${s}/records.js`), VSA.getAwardCounts(s)]);
  return VSA.season(s).records;
};

// shared formatting
const POINT = matchMedia("(hover: none)").matches ? "Tap" : "Point at";        // phones have nothing to point with
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const count = n => n.toLocaleString("en-US");
const wlt = x => x.t ? `${x.w}-${x.l}-${x.t}` : `${x.w}-${x.l}`;
const teamLink = (id, t, spot) => `<a class="to" href="#/${id}/team/${encodeURIComponent(t.key)}${spot == null ? "" : `/${spot}`}" title="${esc(t.name)}">${esc(t.number)}</a>`;
const place = t => [t.region, t.country === "United States" && t.region ? "" : t.country].filter(Boolean).join(", ");
const day = (iso, year) => new Date(`${iso}T12:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: year ? "numeric" : undefined });
const LEVEL = { World: "Worlds", Signature: "Signature", National: "Nationals", Regional: "Regional", State: "Regional" };
