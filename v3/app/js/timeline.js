// The season graph, below the stat graph: the average of all teams, month by month, with how much is behind each month below it.
// Both parts share one x axis. The month under the pointer is written above the graph.
VSA.Timeline = {
  stat: "points",
  // name, value, how many are behind it, what those are, digits, explanation, unit
  STATS: {
    points: ["Points per match", m => m.points, m => m.matches, "matches", 1, "the average score of an alliance, eliminations included."],
    awp: ["AWP rate", m => m.awp, m => m.quals, "team matches", 1, "how often a team earns the autonomous win point in a qualification match. Worked out from win points: what is left after 2 per win and 1 per tie. A team match is one team in one qualification match.", "%"],
    margin: ["Win margin", m => m.margin, m => m.matches, "matches", 1, "the average gap between the two alliances' scores, eliminations included."],
    skills: ["Skills score", m => m.skills, m => m.runs, "skills scores", 1, "a team's best driver plus best programming run at an event, averaged over every team that ran."],
  },

  show(season, place) {
    this.season = season; this.picked = -1;
    place.innerHTML = `
      <h2>Season by Month</h2>
      <p class="note">The average of all teams, month by month. The filters above don't change it.</p>
      <div class="filters one"><label for="stat">Average<select id="stat">${Object.entries(this.STATS).map(([k, [name]]) => `<option value="${k}">${name}</option>`).join("")}</select></label></div>
      <div class="read" id="month" role="status"></div>
      <div class="charts" id="months"><svg role="img"></svg></div>
      <div class="note" id="behind"></div>`;
    const pick = document.getElementById("stat"), box = document.getElementById("months"), svg = box.firstElementChild;
    pick.value = this.stat;
    pick.addEventListener("input", () => { this.stat = pick.value; this.update(); });
    const move = e => {
      const { L, slot } = this.view, i = Math.floor((e.clientX - svg.getBoundingClientRect().left - L) / slot);
      this.picked = Math.max(0, Math.min(season.months.length - 1, i));
      this.mark();
    };
    svg.addEventListener("pointermove", move);
    svg.addEventListener("pointerdown", move);
    this.update();
    this.watch?.disconnect();
    let width = box.clientWidth;
    this.watch = new ResizeObserver(() => { if (box.isConnected && box.clientWidth !== width) { width = box.clientWidth; this.draw(); } });
    this.watch.observe(box);
  },

  value(v) { const [, , , , digits, , unit = ""] = this.STATS[this.stat]; return v == null ? "–" : v.toFixed(digits) + unit; },
  month: (m, long) => new Date(`${m.month}-15T12:00`).toLocaleDateString("en-US", long ? { month: "long", year: "numeric" } : { month: "short" }),

  update() {
    const [name, get, size, what, , text] = this.STATS[this.stat];
    document.getElementById("behind").innerHTML = `<p><b>${name}</b>: ${text}</p>
      <p>The bars show how many ${what} are behind each month. The first months hold few, and the last month is mostly Worlds, where the field is much stronger. Leagues and events after Worlds are left out.</p>`;
    document.querySelector("#months svg").setAttribute("aria-label", `${name} by month: `
      + this.season.months.map(m => `${this.month(m, true)} ${this.value(get(m))} from ${count(size(m))} ${what}`).join(", "));
    this.draw();
  },

  draw() {
    const svg = document.querySelector("#months svg"), W = svg.parentNode.clientWidth, months = this.season.months;
    if (!W) return;
    const [, get, size, what] = this.STATS[this.stat];
    const L = 44, R = 12, T = 24, B = 290, T2 = 338, B2 = 400, H = 426, slot = (W - L - R) / months.length;
    const x = i => L + slot * (i + .5), known = months.map((m, i) => [i, get(m)]).filter(([, v]) => v != null);
    const t = VSA.Charts.ticks(0, Math.max(...known.map(([, v]) => v)), 4), y = v => B - (B - T) * v / t.at(-1);
    const most = Math.max(...months.map(size)), h = m => (B2 - T2) * size(m) / most, w = Math.min(24, slot * .6);
    this.view = { L, slot, x };
    const bar = (m, i) => {
      const tall = Math.max(1, h(m)), c = Math.min(4, tall);
      return `<path class="pile" d="M${x(i) - w / 2},${B2}v${c - tall}q0,${-c} ${c},${-c}h${w - 2 * c}q${c},0 ${c},${c}V${B2}z"/>`;
    };
    const ends = [[known.at(-1), known.at(-2)], [known[0], known[1]]].slice(0, slot < 50 ? 1 : 2);     // on a phone the first label has no room
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.style.height = `${H}px`;
    svg.innerHTML = t.map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")
      + `<line class="cross" y1="${T - 12}" y2="${B2}" stroke="var(--soft)" visibility="hidden"/>`
      + `<text x="0" y="${T2 - 16}">${what[0].toUpperCase() + what.slice(1)} behind each month</text>`
      + months.map(bar).join("") + `<line x1="${L}" x2="${W - R}" y1="${B2}" y2="${B2}" stroke="var(--soft)"/>`
      + months.map((m, i) => `<text x="${x(i)}" y="${H - 4}" text-anchor="middle">${this.month(m)}</text>`).join("")
      + `<polyline points="${known.map(([i, v]) => `${x(i)},${y(v)}`).join(" ")}" fill="none" stroke="var(--gold)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`
      + known.map(([i, v]) => `<circle class="point" data-i="${i}" cx="${x(i)}" cy="${y(v)}" r="4.5" fill="var(--gold)" stroke="var(--bg)" stroke-width="2"/>`).join("")
      + ends.map(([[i, v], beside]) => `<text class="val over" x="${x(i)}" y="${y(v) + (beside?.[1] > v ? 22 : -12)}" text-anchor="middle">${this.value(v)}</text>`).join("");
    this.mark();
  },

  mark() {
    const svg = document.querySelector("#months svg"), months = this.season.months, i = this.picked, m = months[i];
    const [name, get, size, what] = this.STATS[this.stat];
    const facts = list => `<dl>${list.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>`;
    svg.querySelector(".cross").setAttribute("visibility", m ? "visible" : "hidden");
    svg.querySelectorAll(".point").forEach(p => p.setAttribute("r", +p.dataset.i === i ? 6.5 : 4.5));
    svg.querySelectorAll(".pile").forEach((b, k) => b.classList.toggle("on", k === i));
    if (m) for (const end of ["x1", "x2"]) svg.querySelector(".cross").setAttribute(end, this.view.x(i));
    const known = months.filter(a => get(a) != null), total = known.reduce((sum, a) => sum + size(a), 0);
    document.getElementById("month").innerHTML = m
      ? `<b>${this.month(m, true)}</b><span>${count(size(m))} ${what}</span>${facts([[name, this.value(get(m))], ...this.stat === "skills" && m.skills != null ? [["Driver", this.value(m.driver)], ["Programming", this.value(m.prog)]] : []])}`
      : `<b>Whole season: ${this.value(known.reduce((sum, a) => sum + get(a) * size(a), 0) / total)}</b><span>${count(total)} ${what}</span><p>${POINT} a month to see its numbers.</p>`;
  },
};
