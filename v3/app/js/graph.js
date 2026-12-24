// The stat graph: every team in a season as a dot, any stat against any other, with a line of best fit.
// The shaded band is one standard deviation of the distance from the line, so teams far outside it stand out.
// Dots are painted on one canvas and highlights on another above it, so pointing stays quick with 12,000 teams.
VSA.Graph = {
  state: { x: "ccwm", y: "trueskill", where: "", grade: "", min: "20", q: "" },
  MIN: ["1", "10", "20", "30", "50", "75"],
  STATS: {
    rsi: ["RSI", t => t.rsi, 1, "this app's rating, 50 is a typical team."],
    trueskill: ["TrueSkill", t => t.trueskill, 1, "looks only at wins, losses and ties and at who they were against, match by match over the whole season. Shown as skill minus three times its uncertainty, so it takes matches to climb."],
    opr: ["OPR", t => t.opr, 1, "points a team adds to its alliance's score. Solved at each event from its qualification matches, like the VEX app, then averaged over the season by matches played."],
    dpr: ["DPR", t => t.dpr, 1, "points a team's opponents score, so lower is better. Solved at each event from its qualification matches, like the VEX app, then averaged over the season by matches played."],
    ccwm: ["CCWM", t => t.ccwm, 1, "OPR minus DPR, what a team adds to its alliance's winning margin. It doesn't know how strong the opponents were."],
    win: ["Win rate", t => t.played ? t.winRate * 100 : null, 0, "share of matches won, a tie counts half.", "%"],
    skills: ["Skills score", t => t.bestEvent, 0, "best driver plus programming at one event."],
    driver: ["Driver skills", t => t.driver, 0, "best driver run of the season."],
    prog: ["Programming skills", t => t.prog, 0, "best programming run of the season."],
    faced: ["Opponents' RSI", t => t.faced, 1, "average RSI of the teams it played against, at the end of the season."],
    played: ["Matches played", t => t.played, 0, "all tournament matches, eliminations too."],
  },

  show(id, season, axes) {
    const st = this.state, [x, y] = axes.split(",");
    if (Object.hasOwn(this.STATS, x) && Object.hasOwn(this.STATS, y) && x !== y) { st.x = x; st.y = y; }
    this.id = id; this.season = season; this.pinned = this.over = null;
    document.title = `${season.name} trends · VEX Skill Analyzer`;
    document.getElementById("hero").innerHTML = `<h1>${season.name} Trends</h1>
      <p class="sub">Every dot is a team. Pick two stats and see who stands out from the line. Below it, how the game changed over the season.</p>`;
    const stats = Object.entries(this.STATS).map(([k, [name]]) => `<option value="${k}">${name}</option>`).join("");
    document.getElementById("main").innerHTML = `
      <div class="filters graph">
        <label for="x">Across<select id="x">${stats}</select></label>
        <label for="y">Up<select id="y">${stats}</select></label>
        <label for="where">Region<select id="where">${VSA.Board.places(season)}</select></label>
        <label for="grade">Grade<select id="grade"><option value="">All</option>${VSA.GRADES.map((g, i) => `<option value="${i}">${g}</option>`).join("")}</select></label>
        <label for="min">Minimum matches<select id="min">${this.MIN.map(n => `<option>${n}</option>`).join("")}</select></label>
        <label for="q">Find<input id="q" type="search" placeholder="Number or name" autocomplete="off"></label>
      </div>
      <div class="read" id="read" role="status"></div>
      <div class="plot" id="plot"><canvas></canvas><canvas role="img"></canvas></div>
      <div class="note" id="about"></div>
      <section id="season"></section>`;
    VSA.Timeline.show(season, document.getElementById("season"));

    for (const f of ["x", "y", "where", "grade", "min", "q"]) {
      const el = document.getElementById(f);
      el.value = st[f];
      if (el.value !== st[f]) { st[f] = ""; el.value = ""; }          // that region has no teams this season
      el.addEventListener("input", () => {
        const before = st[f];
        st[f] = el.value;
        if (st.x === st.y) {                                          // the same stat twice: swap the axes instead
          const other = f === "x" ? "y" : "x";
          st[other] = document.getElementById(other).value = before;
        }
        if (f === "q") this.pinned = null;
        this.update();
        if (this.pinned && !this.points.some(p => p.t === this.pinned)) { this.pinned = null; this.mark(); }     // a team no longer shown can't stay picked
      });
    }
    const box = document.getElementById("plot"), top = box.lastElementChild;
    const near = e => { const r = top.getBoundingClientRect(); return this.nearest(e.clientX - r.left, e.clientY - r.top); };
    top.addEventListener("pointermove", e => {
      if (e.pointerType === "touch" || this.pinned) return;           // a finger scrolls the page, a tap picks
      this.over = near(e); this.mark();
    });
    top.addEventListener("click", e => {                              // a picked team stays, so its link can be reached
      const p = near(e);
      this.pinned = p && this.pinned === p.t ? null : p?.t; this.over = p; this.mark();
    });
    this.watch?.disconnect();
    let width = box.clientWidth;
    this.watch = new ResizeObserver(() => requestAnimationFrame(() => { if (box.isConnected && box.clientWidth !== width) { width = box.clientWidth; this.draw(); } }));
    this.update();
    this.watch.observe(box);
    document.fonts?.ready.then(() => { if (box.isConnected) this.draw(); });
  },

  value: (key, v) => { const [, , digits, , unit = ""] = VSA.Graph.STATS[key]; return v.toFixed(digits).replace(/^-(0(\.0+)?)$/, "$1").replace("-", "−") + unit; },

  // The teams to show and the numbers about them. Runs when a stat or a filter changes.
  update() {
    const st = this.state, [nameX, getX] = this.STATS[st.x], [nameY, getY] = this.STATS[st.y];
    history.replaceState(null, "", `#/${this.id}/graph/${st.x},${st.y}`);
    VSA.nav(this.id, `/graph/${st.x},${st.y}`);
    const q = st.q.trim().toLowerCase(), fits = q.length > 1 ? t => t.find.includes(q) : () => false;
    this.hits = this.season.teams.filter(fits);
    this.points = this.season.teams.filter(t => t.played >= +st.min && (st.grade === "" || t.grade === +st.grade) && VSA.Board.inPlace(t, st.where))
      .map(t => ({ t, x: getX(t), y: getY(t), hit: fits(t) })).filter(p => p.x != null && p.y != null);

    const p = this.points, n = p.length, mean = k => p.reduce((sum, a) => sum + a[k], 0) / n;
    const mx = mean("x"), my = mean("y"), sum = f => p.reduce((s, a) => s + f(a), 0);
    const xx = sum(a => (a.x - mx) ** 2), yy = sum(a => (a.y - my) ** 2), xy = sum(a => (a.x - mx) * (a.y - my));
    this.fit = n > 2 && xx > 0 && yy > 0 ? { slope: xy / xx, base: my - xy / xx * mx, r: xy / Math.sqrt(xx * yy) } : null;
    if (this.fit) {
      for (const a of p) a.off = a.y - this.fit.base - this.fit.slope * a.x;
      this.fit.sd = Math.sqrt(sum(a => a.off ** 2) / n);
    }
    const spread = { [st.x]: [mx, xx], [st.y]: [my, yy] };
    const typical = k => n ? ` Average ${this.value(k, spread[k][0])}, standard deviation ${this.value(k, Math.sqrt(spread[k][1] / n))}.` : "";
    document.getElementById("about").innerHTML = `<p>The line is the best fit. The shaded band is one standard deviation either side of it, and the named teams are among the furthest outside.</p>`
      + [st.x, st.y].map(k => `<p><b>${this.STATS[k][0]}</b>: ${this.STATS[k][3]}${typical(k)}</p>`).join("");
    this.plot().lastElementChild.setAttribute("aria-label", `Scatter plot of ${nameY} against ${nameX} for ${count(n)} teams${this.fit ? `, correlation ${this.fit.r.toFixed(2)}` : ""}`);
    this.over = null;
    this.draw();
  },

  plot: () => document.getElementById("plot"),
  nearest(px, py) {
    let best = null, least = Infinity;
    for (const p of this.points) { const d = (p.px - px) ** 2 + (p.py - py) ** 2; if (d < least) { least = d; best = p; } }
    return best;
  },

  draw() {
    const box = this.plot(), W = box.clientWidth, small = W < 600, H = Math.round(small ? W * 1.05 : Math.min(620, W * .56, Math.max(400, innerHeight - 260)));
    if (!W) return;
    const css = getComputedStyle(document.documentElement), color = k => css.getPropertyValue(`--${k}`).trim();
    const ratio = Math.min(3, devicePixelRatio || 1);
    const [g, over] = [...box.children].map(c => {
      c.width = W * ratio; c.height = H * ratio; c.style.height = `${H}px`;
      const ctx = c.getContext("2d");
      ctx.scale(ratio, ratio);
      return ctx;
    });
    box.style.height = `${H}px`;
    const L = 40, R = W - 8, T = 28, B = H - 46, FONT = "Barlow, system-ui, sans-serif";
    this.view = { over, W, H, L, R, T, B, color, FONT };
    const { x: kx, y: ky } = this.state, p = this.points;
    g.font = `600 14px ${FONT}`; g.fillStyle = color("soft");
    g.fillText(`${this.STATS[ky][0]} ↑`, 0, 14);
    g.textAlign = "right"; g.fillText(`${this.STATS[kx][0]} →`, R, H - 4);
    if (!p.length) { this.mark(); return; }

    const range = k => {
      let lo = Infinity, hi = -Infinity;
      for (const a of p) { if (a[k] < lo) lo = a[k]; if (a[k] > hi) hi = a[k]; }
      const pad = (hi - lo) * .04 || 1;
      return [lo - pad, hi + pad];
    };
    const [x0, x1] = range("x"), [y0, y1] = range("y");
    const X = v => L + (v - x0) / (x1 - x0) * (R - L), Y = v => B - (v - y0) / (y1 - y0) * (B - T);
    g.font = `500 13px ${FONT}`; g.strokeStyle = color("line"); g.lineWidth = 1;
    const label = v => String(v).replace("-", "−"), line = (a, b, c, d) => { g.beginPath(); g.moveTo(a, b); g.lineTo(c, d); g.stroke(); };
    g.textAlign = "center";
    for (const v of VSA.Charts.ticks(x0, x1, small ? 4 : 7)) if (v >= x0 && v <= x1) { line(X(v), T, X(v), B); g.fillText(label(v), X(v), B + 18); }
    g.textAlign = "right";
    for (const v of VSA.Charts.ticks(y0, y1, 5)) if (v >= y0 && v <= y1) { line(L, Y(v), R, Y(v)); g.fillText(label(v), L - 6, Y(v) + 4); }

    const f = this.fit;
    g.save(); g.beginPath(); g.rect(L, T, R - L, B - T); g.clip();
    if (f) {
      const at = v => f.base + f.slope * v;
      g.fillStyle = "rgba(248, 184, 48, .16)";
      g.beginPath(); g.moveTo(X(x0), Y(at(x0) + f.sd)); g.lineTo(X(x1), Y(at(x1) + f.sd)); g.lineTo(X(x1), Y(at(x1) - f.sd)); g.lineTo(X(x0), Y(at(x0) - f.sd)); g.fill();
    }
    const size = p.length > 3000 ? (small ? 1.6 : 2.2) : p.length > 400 ? (small ? 2.4 : 3) : 4;
    g.fillStyle = color("ink"); g.globalAlpha = p.length > 3000 ? (small ? .3 : .42) : p.length > 400 ? .55 : .8;
    for (const a of p) { a.px = X(a.x); a.py = Y(a.y); g.beginPath(); g.arc(a.px, a.py, size, 0, 7); g.fill(); }
    g.globalAlpha = 1;
    if (f) { g.strokeStyle = color("gold"); g.lineWidth = 2; line(X(x0), Y(f.base + f.slope * x0), X(x1), Y(f.base + f.slope * x1)); }
    g.restore();

    // Name the teams furthest above and below the line, where their names have room.
    this.used = [];
    if (f && f.sd > 1e-9) {
      const far = [...p].sort((a, b) => b.off - a.off), each = small ? 3 : 5;
      for (const list of [far.slice(0, 40), far.slice(-40).reverse()]) {
        let named = 0;
        for (const a of list) if (named < each && Math.abs(a.off) > f.sd && this.name(g, a, "ink")) named++;
      }
    }
    this.mark();
  },

  // Writes a team's number beside its dot. Without force it gives up when another name is in the way.
  name(g, a, tint, force) {
    const { L, R, T, B, color, FONT } = this.view;
    g.font = `600 13px ${FONT}`; g.textAlign = "left";
    const w = g.measureText(a.t.number).width;
    for (const [x, y] of [[a.px + 7, a.py + 4], [a.px - 7 - w, a.py + 4], [a.px - w / 2, a.py - 8], [a.px - w / 2, a.py + 17]]) {
      const spot = [x - 3, y - 12, x + w + 3, y + 4];
      if (x < L || x + w > R || y - 11 < T || y > B || !force && this.used.some(u => spot[0] < u[2] && spot[2] > u[0] && spot[1] < u[3] && spot[3] > u[1])) continue;
      this.used.push(spot);
      g.lineWidth = 4; g.lineJoin = "round"; g.strokeStyle = color("bg"); g.strokeText(a.t.number, x, y);
      g.fillStyle = color(tint); g.fillText(a.t.number, x, y);
      return true;
    }
    return false;
  },

  // Highlights: the teams searched for, and the one pointed at or picked. Its numbers go above the graph.
  mark() {
    const { over: g, W, H, color } = this.view, st = this.state, q = st.q.trim();
    g.clearRect(0, 0, W, H);
    const hits = this.points.filter(p => p.hit), exact = hits.find(p => p.t.number.toLowerCase() === q.toLowerCase());
    const on = this.pinned ? this.points.find(p => p.t === this.pinned) : this.over || exact || (hits.length === 1 ? hits[0] : null);
    const dot = (a, r) => { g.beginPath(); g.arc(a.px, a.py, r, 0, 7); g.lineWidth = 2; g.strokeStyle = color("bg"); g.fillStyle = color("gold"); g.fill(); g.stroke(); };
    const names = this.used;
    hits.forEach(a => dot(a, 5));
    this.used = [];
    if (on) { dot(on, 7); this.name(g, on, "gold", true); }
    if (hits.length <= 12) for (const a of hits) if (a !== on) this.name(g, a, "gold");
    this.used = names;

    const read = document.getElementById("read");
    if (!on) {
      read.innerHTML = q.length > 1 ? `<p>${hits.length ? `${count(hits.length)} teams lit up in gold.` : this.hits.length ? `${this.hits.length === 1 ? esc(this.hits[0].number) + " is" : "Those teams are"} not on this graph: filtered out, or missing one of the stats.` : "No team matches that search."}</p>`
        : !this.points.length ? "<p>No teams match. Try fewer matches or a wider region.</p>"
        : `<b>${count(this.points.length)} ${this.points.length === 1 ? "team" : "teams"}${this.fit ? ` · Correlation ${this.fit.r.toFixed(2).replace("-", "−")}` : ""}</b>${this.fit ? "<span>1 or −1 is a perfect line, 0 is no link.</span>" : ""}<p>${POINT} a dot to see the team${POINT === "Tap" ? "" : ", click to keep it"}.</p>`;
      return;
    }
    const facts = [st.x, st.y].map((k, i) => [this.STATS[k][0], this.value(k, i ? on.y : on.x)]);
    if (this.fit?.sd > 1e-9) facts.push(["From the line", `${Math.abs(on.off / this.fit.sd).toFixed(1)} SD ${on.off < 0 ? "below" : "above"}`]);
    read.innerHTML = `<b>${teamLink(this.id, on.t)} ${esc(on.t.name)}</b><span>${esc(place(on.t))} · ${wlt(on.t)}</span><dl>${facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>`;
  },
};
