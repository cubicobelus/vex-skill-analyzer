// Regions ranked by their ten best teams, so a big region doesn't win on numbers alone.
// VEX splits five states into regions, and China holds four regional championships; the list shows those parts, Canada's provinces,
// and every other state and country whole.
VSA.Regions = {
  TOP: 10,
  state: { sort: "rsi" },
  COLUMNS: { rsi: g => g.rsi, skills: g => g.skills && -g.skills, teams: g => g.teams.length },

  groups(season) {
    return season.regions ||= (() => {
      const all = new Map(), top = (list, value) => list.slice(0, this.TOP).reduce((sum, t) => sum + value(t), 0) / this.TOP;
      const add = (where, name, t) => { if (name) { if (!all.has(where)) all.set(where, { where, name, teams: [] }); all.get(where).teams.push(t); } };
      for (const t of season.teams) {
        if (t.area) add(`a:${t.area}`, t.area, t);
        add(`c:${t.country}`, t.country, t);
        if (t.country === "United States") add(`r:${t.region}`, t.region, t);
      }
      // Fewer than ten teams, or ten with skills runs, can't fill the average, so there is no number for it.
      for (const g of all.values()) {
        const ran = g.teams.filter(t => t.skillsRank).sort((a, b) => a.skillsRank - b.skillsRank);
        g.rsi = g.teams.length < this.TOP ? null : top(g.teams, t => t.rsi);
        g.skills = ran.length < this.TOP ? null : top(ran, t => t.skillsRank);      // places, not scores: every game scores differently
      }
      const split = new Set(["c:United States", "c:Canada", "c:China"]);
      for (const t of season.teams) if (t.area && t.country === "United States") split.add(`r:${t.region}`);
      return [...all.values()].filter(g => g.rsi != null && !split.has(g.where));
    })();
  },

  show(id, season) {
    this.id = id; this.season = season;
    document.title = `${season.name} regions · VEX Skill Analyzer`;
    document.getElementById("hero").innerHTML = `<h1>${season.name} Regions</h1>
      <p class="sub">Ranked by the average RSI of each region's ten best teams.</p>`;
    const head = VSA.Board.head;
    document.getElementById("main").innerHTML = `
      <p class="note first" id="found"></p>
      <table class="board"><thead><tr><th class="c-place">#</th><th>Region</th>${head("rsi", "Top 10 RSI", "c-rsi")}${head("skills", "Top 10 Skills", "r c-num")}${head("teams", "Teams", "r c-num")}<th class="r c-wide hide-small">Best Team</th></tr></thead><tbody id="rows"></tbody></table>
      <p class="note">Top 10 Skills is the average world skills place of a region's ten best teams in skills, so lower is better. Regions with fewer than ten teams are left out. Teams in split states, like California, are placed by where they compete. China is split by its four regional championships.</p>`;
    document.querySelectorAll("th button").forEach(b => b.addEventListener("click", () => { this.state.sort = b.dataset.sort; this.draw(); }));
    // A region opens the leaderboard filtered to it.
    document.getElementById("rows").addEventListener("click", e => {
      const row = e.target.closest("tr");
      if (!row || e.target.closest("a.to") || e.ctrlKey || e.metaKey || e.shiftKey) return;      // those open a new tab
      e.preventDefault();
      Object.assign(VSA.Board.state, { q: "", where: row.dataset.where, letter: "", grade: "" });
      location.hash = VSA.Board.link(this.id, "rsi");
    });
    this.draw();
  },

  draw() {
    const { sort } = this.state, value = g => this.COLUMNS[sort](g) ?? -Infinity;
    const list = [...this.groups(this.season)].sort((a, b) => value(b) - value(a) || b.rsi - a.rsi);
    document.querySelectorAll("th[data-col]").forEach(th => {
      const on = th.dataset.col === sort;
      const up = sort === "skills";                      // place 1 is the best
      on ? th.setAttribute("aria-sort", up ? "ascending" : "descending") : th.removeAttribute("aria-sort");
      th.firstChild.textContent = th.firstChild.textContent.replace(/ [▼▲]$/, "") + (on ? (up ? " ▲" : " ▼") : "");
    });
    document.getElementById("found").textContent = `${count(list.length)} regions`;
    document.getElementById("rows").innerHTML = list.map((g, i) => `<tr data-where="${esc(g.where)}"><td class="place${i < 3 ? ` p${i + 1}` : ""}">${i + 1}</td>
      <td><a class="region" href="#/${this.id}/region/${esc(encodeURIComponent(g.where).replace("%3A", ":"))}">${esc(g.name)}</a></td>
      <td><div class="meter">${g.rsi.toFixed(1)}<i><b style="width:${Math.min(100, Math.max(0, g.rsi)).toFixed(1)}%"></b></i></div></td>
      <td class="r">${g.skills == null ? "–" : `#${count(Math.round(g.skills))}`}</td><td class="r">${count(g.teams.length)}</td>
      <td class="r hide-small">${teamLink(this.id, g.teams[0])}</td></tr>`).join("");
  },
};
