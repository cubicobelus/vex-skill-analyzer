// Match predictor: any four teams from a season, as they stood at the end of it.
// The address holds the lineup (#/pushback/predict/RED1,RED2,BLUE1,BLUE2), so a matchup can be linked.
VSA.Predictor = {
  SLOTS: ["Red 1", "Red 2", "Blue 1", "Blue 2"],
  // The lineup it opens with: the high school Worlds final, red alliance first.
  FINALS: { overunder: "55286A,9123C,72711P,11101B", highstakes: "5150Z,1698V,80001B,2775V", pushback: "1028A,10B,9123C,16610A" },

  // A stand-in for a typical opponent: the average of every team in the season.
  average(season) {
    const mean = key => season.teams.reduce((sum, t) => sum + t[key], 0) / season.teams.length;
    return season.average ||= { key: "AVG", number: "AVG", name: "Average Team", typical: true, rsi: mean("rsi"), power: mean("power"), points: mean("points") };
  },

  // Win chance for red and the estimated score, from the numbers predict_model.py worked out.
  predict(season, [a, b, c, d]) {
    const gap = a.power + b.power - c.power - d.power, [base, perPoint, perGap, top, bend] = season.line;
    const curve = Math.tanh(gap / bend), margin = top * curve;
    const total = Math.max(Math.abs(margin), base + perPoint * (a.points + b.points + c.points + d.points) + perGap * Math.abs(curve));
    return { red: 1 / (1 + Math.exp(-gap)), margin, score: [(total + margin) / 2, (total - margin) / 2].map(Math.round) };
  },

  show(id, season, lineup) {
    this.id = id; this.season = season;
    this.keys = (lineup || this.FINALS[id]).split(",").slice(0, 4);
    while (this.keys.length < 4) this.keys.push("");
    document.title = `Match Predictor · ${season.name}`;
    document.getElementById("hero").innerHTML = `<h1>Match Predictor</h1>
      <p class="sub">Any four ${season.name} teams, as they stood at the end of ${season.years}.</p>`;
    const side = (color, name, from) => `<section class="side ${color}" aria-label="${name}"><h2>${name}</h2><div class="pair">${[from, from + 1].map(i => `
      <div class="pick"><div class="combo"><input class="plate" id="team-${i}" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-controls="hints-${i}" aria-label="${this.SLOTS[i]} team number" placeholder="Team" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="10" value="${esc(this.keys[i])}">
      <ul class="hints" id="hints-${i}" role="listbox" aria-label="Teams" hidden></ul></div>
      <button class="swap" data-i="${i}" aria-pressed="false">Swap</button>
      <div id="card-${i}"></div></div>`).join("")}</div></section>`;
    document.getElementById("main").innerHTML = `
      <div id="result" role="status"></div>
      <div class="sides">${side("red", "Red Alliance", 0)}${side("blue", "Blue Alliance", 2)}</div>
      <div class="pages"><button id="average">Average Opponents</button><button id="clear">Clear</button></div>
      <p class="note">Uses each team's whole season: margins (recent ones count more), schedule, points scored and allowed, skills, ${id === "overunder" ? "and region" : "region, and last season"}. Tested on ${season.name} Worlds with only earlier results, it called ${Math.round(season.hit * 100)}% of the matches right. Real scores vary a lot around the estimate.</p>`;

    for (let i = 0; i < 4; i++) {
      const el = document.getElementById(`team-${i}`);
      const list = document.getElementById(`hints-${i}`);
      let at = -1;
      const close = () => { list.hidden = true; at = -1; el.setAttribute("aria-expanded", "false"); el.removeAttribute("aria-activedescendant"); };
      const set = () => {
        const t = this.find(el.value);
        this.keys[i] = t ? t.key : el.value.trim();
        this.update();
      };
      const choose = key => { el.value = key; close(); set(); };
      const mark = n => {
        const items = [...list.children];
        at = (n + items.length) % items.length;
        items.forEach((o, k) => o.setAttribute("aria-selected", k === at));
        items[at].scrollIntoView({ block: "nearest" });
        el.setAttribute("aria-activedescendant", items[at].id);
      };
      const open = () => {
        const found = this.hints(el.value);
        list.innerHTML = found.map((t, k) => `<li role="option" id="hint-${i}-${k}" aria-selected="false" data-key="${esc(t.key)}"><b>${esc(t.number)}</b><span>${esc(t.name)}</span>${t.rank ? `<small>#${count(t.rank)}</small>` : ""}</li>`).join("");
        list.hidden = !found.length; at = -1;
        el.setAttribute("aria-expanded", String(!!found.length)); el.removeAttribute("aria-activedescendant");
      };
      el.addEventListener("focus", () => el.select());
      el.addEventListener("input", () => { open(); set(); });
      el.addEventListener("blur", close);
      el.addEventListener("keydown", e => {
        if (e.key === "Escape") close();
        else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          if (list.hidden) open();
          if (!list.hidden) mark(e.key === "ArrowDown" ? at + 1 : at < 0 ? -1 : at - 1);
        } else if (e.key === "Enter" && !list.hidden) { e.preventDefault(); choose(list.children[Math.max(0, at)].dataset.key); }
      });
      list.addEventListener("mousedown", e => e.preventDefault());       // keep the box focused, so the list stays open
      list.addEventListener("click", e => { const o = e.target.closest("li"); if (o) choose(o.dataset.key); });
    }
    const fill = keys => { this.keys = keys; keys.forEach((k, i) => { document.getElementById(`team-${i}`).value = k; }); this.update(); };
    // Swap: press it on one team, then on the team to trade places with.
    const swaps = [...document.querySelectorAll(".swap")];
    let from = -1;
    const arm = i => {
      from = i;
      swaps.forEach((b, k) => { b.setAttribute("aria-pressed", k === i); b.textContent = i < 0 ? "Swap" : k === i ? "Cancel" : "Swap Here"; });
    };
    swaps.forEach((b, i) => b.addEventListener("click", () => {
      if (from < 0) { arm(i); return; }
      const keys = [...this.keys];
      [keys[from], keys[i]] = [keys[i], keys[from]];
      arm(-1); fill(keys);
    }));
    document.getElementById("average").addEventListener("click", () => { arm(-1); fill([this.keys[0], this.keys[1], "AVG", "AVG"]); });
    document.getElementById("clear").addEventListener("click", () => { arm(-1); fill(["", "", "", ""]); document.getElementById("team-0").focus(); });
    this.update();
  },

  find(text) {
    const k = text.trim();
    return k.toUpperCase() === "AVG" ? this.average(this.season) : this.season.byKey.get(k) || this.season.byKey.get(k.toUpperCase());
  },

  // Up to 8 teams for what was typed: numbers that start with it, or else names and schools that contain it.
  hints(text) {
    const q = text.trim().toLowerCase(), out = [];
    if (!q) return [this.average(this.season), ...this.season.teams.slice(0, 7)];
    if ("average team".startsWith(q)) out.push(this.average(this.season));
    for (const t of this.season.teams) { if (out.length === 8) break; if (t.number.toLowerCase().startsWith(q)) out.push(t); }
    if (!out.some(t => !t.typical) && q.length > 2) for (const t of this.season.teams) { if (out.length === 8) break; if (t.find.includes(q)) out.push(t); }
    return out;
  },

  update() {
    const teams = this.keys.map(k => k ? this.find(k) : undefined), season = this.season;
    // How an alliance's strength splits between its two teams, in percent: the odds of one against the other.
    const share = i => {
      const mate = teams[i ^ 1];
      if (!teams[i] || !mate || teams[i] === mate && !mate.typical) return null;
      const first = Math.round(100 / (1 + Math.exp(teams[i | 1].power - teams[i & 2].power)));
      return i & 1 ? 100 - first : first;
    };
    const part = i => share(i) == null ? "" : `<div><dt>Alliance Share</dt><dd>${share(i)}%</dd></div>`;
    teams.forEach((t, i) => {
      document.getElementById(`card-${i}`).innerHTML = t?.typical ? `<b>${t.name}</b><div class="dim">Every ${season.name} team</div>
          <dl><div><dt>RSI</dt><dd>${t.rsi.toFixed(1)}</dd></div>${part(i)}</dl>`
        : t ? `<b>${esc(t.name)}</b><div class="dim">${esc(place(t))}</div>
          <dl><div><dt>RSI</dt><dd>${t.rsi.toFixed(1)}</dd></div><div><dt>World Rank</dt><dd>#${count(t.rank)}</dd></div><div><dt>Record</dt><dd>${wlt(t)}</dd></div><div><dt>Skills</dt><dd>${t.bestEvent ?? "–"}</dd></div>${part(i)}</dl>
          <a href="#/${this.id}/team/${encodeURIComponent(t.key)}">Team Page</a>`
        : this.keys[i] ? `<b>Not found</b><div class="dim">No ${season.name} matches for ${esc(this.keys[i])}.</div>` : `<div class="dim">Type a team number or name.</div>`;
    });
    history.replaceState(null, "", `#/${this.id}/predict/${this.keys.map(encodeURIComponent).join(",")}`);
    // The season buttons keep the lineup, but from one season's final they go to the other season's final.
    VSA.nav(this.id, this.keys.join() === this.FINALS[this.id] ? "/predict" : `/predict/${this.keys.map(encodeURIComponent).join(",")}`);

    const box = document.getElementById("result"), ready = teams.every(Boolean);
    const twice = teams.find((t, i) => t && !t.typical && teams.indexOf(t) !== i);
    if (!ready || twice) {
      box.innerHTML = `<p class="verdict">${twice ? `${esc(twice.number)} is in there twice` : "Pick four teams"}</p>`;
      return;
    }
    const p = this.predict(season, teams), red = Math.min(99, Math.max(1, Math.round(p.red * 100)));
    const winner = p.margin > 0 ? "Red" : "Blue";
    const half = (color, width, from) => `<i class="${color}" style="width:${width}%">${[from, from + 1].map(i =>
      `<span style="width:${share(i)}%" title="${esc(teams[i].number)} is ${share(i)}% of its alliance's strength"><em>${esc(teams[i].number)}</em></span>`).join("")}</i>`;
    const thin = teams.filter(t => t.played < 10);
    box.innerHTML = `<p class="verdict">${red === 50 ? "Too close to call" : red === 99 || red === 1 ? `${winner} heavily favored` : `${winner} favored`}</p>
      <div class="odds" role="img" aria-label="Red ${red}%, blue ${100 - red}%">${half("red", red, 0)}${half("blue", 100 - red, 2)}</div>
      <div class="chance"><span><b>${red}%</b> red</span>
        <div class="guess"><b class="red">${p.score[0]}</b><b class="blue">${p.score[1]}</b><span>Estimated score</span></div>
        <span>blue <b>${100 - red}%</b></span></div>
      <p class="note">Each color is split by how much of the alliance's strength each team brings.</p>
      ${thin.length ? `<p class="note">Less certain: ${thin.map(t => `${esc(t.number)} played only ${t.played} ${t.played === 1 ? "match" : "matches"}`).join(", ")}.</p>` : ""}`;
  },
};
