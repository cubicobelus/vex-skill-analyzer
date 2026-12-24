// The RSI and skills leaderboards: search, filter and sort every team in a season, 50 at a time.
VSA.Board = {
  PAGE: 50,
  state: { q: "", where: "", letter: "", grade: "", sort: "rsi", up: false, page: 0 },
  kind: "rsi",
  COLUMNS: { rsi: t => t.rsi, record: t => t.winRate, skills: t => -(t.skillsRank ?? Infinity), wins: t => t.wins, driver: t => t.eventDriver, prog: t => t.eventProg, average: t => t.average, first: t => t.skillsWins },

  // The address of a leaderboard, with the region picked in it. The other filters stay out of the address.
  link(id, kind) {
    const where = encodeURIComponent(this.state.where).replace("%3A", ":");
    return `#/${id}${kind === "skills" ? "/skills" : where && "/region"}${where && `/${where}`}`;
  },
  // Remembers the page and scroll position, for coming back from a team.
  leave() { if (this.id) this.spot = { at: this.link(this.id, this.kind), page: this.state.page, y: scrollY }; },

  show(id, season, kind, back) {
    const st = this.state, skills = kind === "skills";
    if (kind !== this.kind) { this.kind = st.sort = kind; st.up = false; }
    this.id = id; this.season = season; st.page = 0;
    document.title = `${season.name} ${skills ? "skills" : "leaderboard"} · VEX Skill Analyzer`;
    document.getElementById("hero").innerHTML = `<h1>${season.name} ${skills ? "Skills" : "Leaderboard"}</h1>
      <p class="sub">${skills ? `${count(season.bySkills.length)} teams, ${season.years}. Ranked by best single event. “High” is a better run at another event, and Average is a typical event.` : `${count(season.teams.length)} teams, ${count(season.matches)} tournament matches, ${season.years}.`}</p>${skills ? "" : `
      <p class="sub">RSI is how much a team adds to its winning margin. 50 is typical. Built by Ethan Holm.</p>`}`;

    const letters = this.tally(season, "letter");
    document.getElementById("main").innerHTML = `
      <div class="filters">
        <label for="q">Search<input id="q" type="search" placeholder="Team number, name or school" autocomplete="off"></label>
        <label for="where">Region<select id="where">${this.places(season)}</select></label>
        <label for="grade">Grade<select id="grade"><option value="">All</option>${VSA.GRADES.map((g, i) => `<option value="${i}">${g}</option>`).join("")}</select></label>
        <label for="letter">Team letter<select id="letter"><option value="">Any</option>${letters.map(([l, c]) => `<option value="${l}">${l} (${count(c)})</option>`).join("")}</select></label>
      </div>
      <p class="note" id="found" role="status"></p>
      <table class="board"><thead><tr><th class="c-place">#</th><th>Team</th><th class="c-region">Region</th>
        ${skills ? this.head("skills", "Score", "r c-num") + this.head("driver", "Driver", "r c-num") + this.head("prog", "Prog.", "r c-num") + this.head("average", "Average", "r c-num hide-small") + this.head("first", "Wins", "r c-num hide-small") + this.head("rsi", "RSI", "r c-num hide-small")
          : this.head("rsi", "RSI", "c-rsi") + this.head("record", "Record", "r c-num") + this.head("skills", "Skills", "r c-num") + this.head("wins", "Events Won", "r c-wide hide-small")}
      </tr></thead><tbody id="rows"></tbody></table>
      <div class="pages"><button id="prev">Previous</button><span id="where-at"></span><button id="next">Next</button></div>`;

    for (const f of ["q", "where", "letter", "grade"]) {
      const el = document.getElementById(f);
      el.value = st[f];
      if (el.value !== st[f]) { st[f] = ""; el.value = ""; }          // that region or letter has no teams this season
      el.addEventListener("input", () => { st[f] = el.value; st.page = 0; this.draw(); if (f === "where") this.address(); });
    }
    this.address();
    const spot = back && this.spot?.at === this.link(id, kind) ? this.spot : null;
    if (spot) st.page = spot.page;
    document.querySelectorAll("th button").forEach(b => b.addEventListener("click", () => {
      st.up = st.sort === b.dataset.sort ? !st.up : false;
      st.sort = b.dataset.sort; st.page = 0; this.draw();
    }));
    const turn = by => () => { st.page += by; this.draw(); document.querySelector(".board").scrollIntoView(); };
    document.getElementById("prev").addEventListener("click", turn(-1));
    document.getElementById("next").addEventListener("click", turn(1));
    document.getElementById("rows").addEventListener("click", e => {
      const row = e.target.closest("tr");
      if (row && !e.target.closest("a")) location.hash = row.dataset.to;
    });
    this.draw();
    if (spot) scrollTo(0, spot.y);
  },
  address() {
    const to = this.link(this.id, this.kind);
    if (location.hash !== to) history.replaceState(null, "", to);
    VSA.nav(this.id, to.slice(this.id.length + 2));
  },

  tally: (season, key) => Object.entries(season.teams.reduce((o, t) => {
    if (key !== "region" || t.country === "United States") { const k = t[key]; if (k) o[k] = (o[k] || 0) + 1; }
    return o;
  }, {})).sort((a, b) => a[0].localeCompare(b[0])),

  // The region menu, and whether a team is in the place picked there.
  places(season) {
    const parts = country => Object.entries(season.teams.reduce((o, t) => { if (t.area && t.country === country) o[t.area] = (o[t.area] || 0) + 1; return o; }, {})).sort((a, b) => a[0].localeCompare(b[0]));
    const options = (list, mark) => list.map(([n, c]) => `<option value="${mark}${esc(n)}">${esc(n)} (${count(c)})</option>`).join("");
    return `<option value="">Everywhere</option>
          <optgroup label="US states">${options(this.tally(season, "region"), "r:")}</optgroup>
          <optgroup label="Regions within states">${options(parts("United States"), "a:")}</optgroup>
          <optgroup label="Canada">${options(parts("Canada"), "a:")}</optgroup>
          <optgroup label="China">${options(parts("China"), "a:")}</optgroup>
          <optgroup label="Countries">${options(this.tally(season, "country"), "c:")}</optgroup>`;
  },
  inPlace(t, where) {
    const kind = where[0], name = where.slice(2);
    return !where || (kind === "a" ? t.area === name : kind === "c" ? t.country === name : t.region === name && t.country === "United States");
  },

  head: (key, text, cls) => `<th class="${cls}" data-col="${key}"><button data-sort="${key}">${text}</button></th>`,

  draw() {
    const st = this.state, value = this.COLUMNS[st.sort];
    // Places count within the chosen region, letter and grade; searching only picks rows out of that list.
    const skills = this.kind === "skills";
    let list = (skills ? this.season.bySkills : this.season.teams).filter(t => this.inPlace(t, st.where)
      && (!st.letter || t.letter === st.letter) && (st.grade === "" || t.grade === +st.grade));
    list.sort((a, b) => value(b) - value(a) || a.i - b.i);
    if (st.up) list.reverse();
    const narrowed = st.where || st.letter || st.grade !== "" || st.sort !== this.kind || st.up;
    let last = 0;                                       // teams level on the tiebreaks too share a place
    let rows = list.map((t, i) => [t, last = i && skills && value(t) === value(list[i - 1]) ? last : i + 1]);
    const q = st.q.trim().toLowerCase();
    if (q) {
      rows = rows.filter(([t]) => t.find.includes(q));
      const starts = ([t]) => t.number.toLowerCase().startsWith(q) ? 0 : 1;
      rows.sort((a, b) => starts(a) - starts(b) || a[1] - b[1]);
    }
    const high = (best, here) => best > here ? `<div class="dim">high ${best}</div>` : "";
    const pages = Math.max(1, Math.ceil(rows.length / this.PAGE)), from = st.page * this.PAGE;

    document.querySelectorAll("th[data-col]").forEach(th => {
      const on = th.dataset.col === st.sort;
      on ? th.setAttribute("aria-sort", st.up ? "ascending" : "descending") : th.removeAttribute("aria-sort");
      const b = th.firstChild; b.textContent = b.textContent.replace(/ [▼▲]$/, "") + (on ? (st.up ? " ▲" : " ▼") : "");
    });
    document.getElementById("found").textContent = rows.length
      ? `${count(rows.length)} ${rows.length === 1 ? "team" : "teams"}`
      : "No teams match. Try a shorter search or a wider region.";
    document.getElementById("rows").innerHTML = rows.slice(from, from + this.PAGE).map(([t, n]) => {
      const to = `#/${this.id}/team/${encodeURIComponent(t.key)}`;
      return `<tr data-to="${esc(to)}"><td class="place${n <= 3 && !st.up ? ` p${n}` : ""}">${count(n)}${narrowed ? `<div class="dim" title="World rank">${count(skills ? t.skillsRank : t.rank)}</div>` : ""}</td>
        <td title="${esc(t.name)}"><div class="cut"><a class="num" href="${esc(to)}">${esc(t.number)}</a><span class="team-name">${esc(t.name)}</span></div><div class="dim cut org">${esc(t.org)}</div><div class="dim cut in-team">${esc(place(t))}</div></td>
        <td class="in-region"><div class="cut">${esc(place(t))}</div></td>
        ${skills ? `<td class="r"><b>${t.bestEvent}</b><div class="split"><i style="flex:${t.eventDriver}"></i><i style="flex:${t.eventProg}"></i></div><div class="dim only-small">avg ${t.average.toFixed(0)}</div></td><td class="r"><span class="drv">${t.eventDriver}</span>${high(t.driver, t.eventDriver)}</td><td class="r"><span class="prg">${t.eventProg}</span>${high(t.prog, t.eventProg)}</td>
        <td class="r hide-small">${t.average.toFixed(1)}<div class="dim">${t.runs} ${t.runs === 1 ? "event" : "events"}</div></td><td class="r hide-small">${t.skillsWins || "–"}</td><td class="r hide-small">${t.rsi.toFixed(1)}<div class="dim">#${count(t.rank)}</div></td>` : `
        <td><div class="meter">${t.rsi.toFixed(1)}<i><b style="width:${Math.min(100, Math.max(0, t.rsi)).toFixed(1)}%"></b></i></div></td>
        <td class="r fit">${wlt(t)}<div class="dim">${Math.round(t.winRate * 100)}%</div></td>
        <td class="r">${t.bestEvent ?? "–"}${t.skillsRank ? `<div class="dim">#${count(t.skillsRank)}</div>` : ""}</td><td class="r hide-small">${t.wins || "–"}</td>`}</tr>`;
    }).join("");
    document.getElementById("where-at").textContent = `Page ${st.page + 1} of ${count(pages)}`;
    document.getElementById("prev").disabled = st.page === 0;
    document.getElementById("next").disabled = st.page >= pages - 1;
  },
};
