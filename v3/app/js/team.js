// Team page: key numbers, every season, progress through this one, and every event with its matches.
VSA.Team = {
  async show(id, season, key, open) {
    const hero = document.getElementById("hero"), main = document.getElementById("main");
    const back = `<a class="back" href="${esc(VSA.Board.link(id, "rsi"))}">← ${season.name} Leaderboard</a>`;
    const t = season.byKey.get(key) || season.byKey.get(key.toUpperCase());
    if (!t) {
      document.title = `${key} · VEX Skill Analyzer`;
      hero.innerHTML = `${back}<div class="team"><div class="plate">${esc(key.slice(0, 10))}</div></div>`;
      main.innerHTML = `<h2>No ${season.name} results</h2><p>${esc(key)} has no tournament matches in ${season.years}. Try another season above, or search the <a href="#/${id}">leaderboard</a>.</p>`;
      return;
    }
    document.title = `${t.number} ${t.name} · ${season.name}`;
    const near = t.country === "United States" && t.region ? "region" : "country";
    const local = season.teams.filter(o => o[near] === t[near] && o.country === t.country).indexOf(t) + 1;
    hero.innerHTML = `${back}<div class="team"><div class="plate">${esc(t.number)}</div>
      <div><h1>${esc(t.name)}</h1><p class="sub">${esc([t.org, place(t)].filter(Boolean).join(" · "))}<br>${VSA.GRADES[t.grade]}, ${season.name} ${season.years}<br><a href="#/${id}/predict/${encodeURIComponent(t.key)}">Use in Match Predictor</a></p></div></div>`;
    main.innerHTML = `<div class="stats">
        <div><b>${t.rsi.toFixed(1)}</b><span>RSI</span><small>typical team is 50</small></div>
        <div><b>#${count(t.rank)}</b><span>in the world</span><small>${t[near] ? `#${count(local)} in ${esc(t[near])}` : ""}</small></div>
        <div><b>${wlt(t)}</b><span>record</span><small>${Math.round(t.winRate * 100)}% won, ${t.wins} ${t.wins === 1 ? "event" : "events"} won</small></div>
        <div><b>${t.bestEvent ?? "–"}</b><span>best skills event</span><small>${t.bestEvent == null ? "no runs" : `#${count(t.skillsRank)} in the world<br>${t.eventDriver} driver + ${t.eventProg} programming`}</small></div>
      </div><div id="years"></div><div id="season-log"><p class="note">Loading events…</p></div>`;

    this.years(id, t);
    const [rows, awards] = await Promise.all([VSA.getHistory(id, t),
      VSA.getAwards(id, t).catch(err => { console.error(err); return []; })]);      // the page still works without them
    const log = document.getElementById("season-log");
    if (!log || location.hash !== this.at) return;            // the reader has already moved on
    const won = new Map(awards.map(a => [a.spot, a.titles.map(esc).join(" · ")]));
    const listed = new Set(rows.map(r => r.spot)), other = awards.filter(a => !listed.has(a.spot));
    log.innerHTML = `
      <div class="charts">
        <h2>RSI After Each Event</h2>
        <p class="key"><span><i class="dot" style="background:var(--gold)"></i>Won the event</span><span><i class="dot"></i>Didn't win</span></p>
        <div class="read"></div>
        <svg role="img" aria-label="RSI after each event. The table below has every value."></svg>
        <h2>Skills at Each Event</h2>
        <p class="key"><span><i style="background:var(--gold)"></i>Driver</span><span><i style="background:var(--second)"></i>Programming</span></p>
        <div class="read"></div>
        <svg role="img" aria-label="Driver and programming skills at each event. The table below has every value."></svg>
      </div>
      <h2>Events</h2>
      <div class="wrap"><table class="events"><thead><tr><th>Date</th><th>Event</th><th>Finish</th><th class="r">Record</th><th class="r">Quals Rank</th><th class="r">Skills</th><th class="r">RSI After</th><th class="r">World Rank</th></tr></thead>
      <tbody>${[...rows].reverse().map(r => `<tr>
        <td data-l="Date" style="white-space:nowrap">${day(r.event.date)}</td>
        <td class="name">${LEVEL[r.event.level] ? `<span class="tag">${LEVEL[r.event.level]}</span>` : ""}${r.finish ? `<button aria-expanded="false" data-spot="${r.spot}">${esc(r.event.name)}</button>` : esc(r.event.name)}${won.has(r.spot) ? `<div class="awards">${won.get(r.spot)}</div>` : ""}</td>
        <td data-l="Finish" class="${r.event.level === "World" ? "worlds" : "fit"}${r.finish === 1 || r.finish > 6 ? " win" : ""}">${VSA.finish(r)}</td>
        <td data-l="Record" class="r fit">${r.finish ? wlt(r) : "–"}</td>
        <td data-l="Quals rank" class="r fit">${r.qualRank ? `${r.qualRank} of ${r.qualOf}` : "–"}</td>
        <td data-l="Skills" class="r fit"><span>${r.driver == null ? "–" : `${r.driver + r.prog}${r.skillsRank ? ` <span class="dim">#${r.skillsRank}</span>` : ""}`}</span></td>
        <td data-l="RSI after" class="r">${r.rsi.toFixed(1)}</td>
        <td data-l="World rank" class="r">${r.rank ? count(r.rank) : "–"}</td></tr>`).join("")}</tbody></table></div>
      ${other.length ? `<p class="note">Awards at other events: ${other.map(a => `<span class="awards">${won.get(a.spot)}</span> at ${esc(a.event.name)} (${day(a.event.date)})`).join("; ")}.</p>` : ""}`;
    VSA.Charts.mount(log.querySelector(".charts"), rows);
    const body = log.querySelector(".events tbody");
    body.addEventListener("click", e => {
      const button = e.target.closest("tr:not(.detail)")?.querySelector("button");
      if (button) this.toggle(id, t, button);
    });
    const button = open && body.querySelector(`button[data-spot="${CSS.escape(open)}"]`);
    if (button) { await this.toggle(id, t, button); button.closest("tr").scrollIntoView({ block: "start" }); }
  },

  // Opens or closes the match list under one event.
  async toggle(id, t, button) {
    const row = button.closest("tr"), wasOpen = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", !wasOpen);
    if (wasOpen) { row.nextElementSibling.remove(); return; }
    row.insertAdjacentHTML("afterend", `<tr class="detail"><td colspan="8"><p class="note">Loading matches…</p></td></tr>`);
    const cell = row.nextElementSibling.firstChild;
    try {
      const list = await VSA.getMatches(id, t, +button.dataset.spot);
      // The bars are the two scores; the event's highest score fills its half.
      const most = Math.max(1, ...list.flatMap(m => m.sides.map(a => a.score)));
      // This team's alliance is always on the left; the color still says which alliance it was.
      const color = n => n ? "blue" : "red";
      const bar = (m, n) => `<u class="${color(n)}" style="width:${(m.sides[n].score / most * 50).toFixed(1)}%"></u>`;
      const num = (m, n) => `<b class="${color(n)}${m.sides[n].score > m.sides[1 - n].score ? " top" : ""}">${m.sides[n].score}</b>`;
      const side = (m, n) => `<span class="al ${color(n)}">${m.sides[n].teams.map(o =>
        `<span>${o === t ? `<strong>${esc(o.number)}</strong>` : teamLink(id, o)} <small title="World rank">#${count(o.rank)}</small></span>`).join("")}</span>`;
      cell.innerHTML = `<ol class="matches">${list.map(m => {
        const own = m.own, other = 1 - own, res = m.us > m.them ? "Won" : m.us < m.them ? "Lost" : "Tied";
        return `<li><b>${m.label}</b><span class="res ${res.toLowerCase()}">${res}</span>${side(m, own)}
          <span class="score"><span>${num(m, own)}${num(m, other)}</span>
          <i>${bar(m, own)}${bar(m, other)}</i></span>${side(m, other)}
          <span class="odd${m.chance >= 50 ? " good" : ""}" title="${esc(t.number)}'s chance before the match"><b>${m.chance}%</b> to win</span></li>`;
      }).join("")}</ol>`;
    } catch (err) {
      console.error(err);
      cell.innerHTML = `<p class="note">The matches didn't load. Close this event and open it again to retry.</p>`;
    }
  },

  // The same team in all three seasons. Found by VEX's team ID, or by number if the ID is new.
  async years(id, t) {
    const here = location.hash;
    let all;
    try { all = await Promise.all(VSA.SEASONS.map(([s]) => VSA.getSeason(s))); } catch (err) { console.error(err); return; }
    await Promise.all(VSA.SEASONS.map(([s]) => VSA.getAwardCounts(s).catch(err => console.error(err))));      // a dash if they don't load
    const box = document.getElementById("years");
    if (!box || location.hash !== here) return;
    const found = VSA.SEASONS.map(([s, name], i) => ({ s, name, season: all[i], t: s === id ? t : all[i].byId.get(t.id) || all[i].byKey.get(t.number) }));
    if (found.filter(f => f.t).length < 2) return;
    // Nobody goes from high school back to middle school, so then the number went to someone else.
    const passed = found.filter(f => f.t).some((f, i, a) => i && a[i - 1].t.grade === 0 && f.t.grade === 1);
    box.innerHTML = `<h2>Season by Season</h2>
      <table class="years"><thead><tr><th>Season</th><th class="r">RSI</th><th class="r">World Rank</th><th class="r hide-small">Record</th><th class="r hide-small">Events Won</th><th class="r hide-small">Awards</th><th class="r">Skills Rank</th></tr></thead>
      <tbody>${found.map(f => f.t ? `<tr${f.s === id ? ' class="now"' : ""}><td><a class="to" href="#/${f.s}/team/${encodeURIComponent(f.t.key)}"${f.s === id ? ' aria-current="page"' : ""}>${f.name}</a><div class="dim">${esc(f.t.name)}, ${VSA.GRADES[f.t.grade]}</div></td>
        <td class="r"><b>${f.t.rsi.toFixed(1)}</b></td><td class="r"><b>#${count(f.t.rank)}</b><div class="dim">of ${count(f.season.teams.length)}</div></td><td class="r fit hide-small">${wlt(f.t)}<div class="dim">${Math.round(f.t.winRate * 100)}%</div></td>
        <td class="r hide-small">${f.t.wins || "–"}</td><td class="r hide-small">${f.t.awards || "–"}</td><td class="r">${f.t.skillsRank ? `<b>#${count(f.t.skillsRank)}</b><div class="dim">${f.t.bestEvent} points</div>` : "–"}</td></tr>`
        : `<tr><td>${f.name}<div class="dim">No tournament matches</div></td><td class="r">–</td><td class="r">–</td><td class="r hide-small">–</td><td class="r hide-small">–</td><td class="r hide-small">–</td><td class="r">–</td></tr>`).join("")}</tbody></table>
      ${passed ? `<p class="note">This number went from high school to middle school, so it was probably passed on to a different team.</p>` : ""}`;
  },
};
