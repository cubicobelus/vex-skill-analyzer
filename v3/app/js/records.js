// Season records: the best matches and teams of a season, worked out by v3/tools/export_app.py.
VSA.Records = {
  grade: "",
  FIRST: 5, STEP: 10, MOST: 50,                      // places shown; "Show more" goes to 10, then 10 more each time

  async show(id, season) {
    const here = location.hash;
    document.title = `${season.name} records · VEX Skill Analyzer`;
    document.getElementById("hero").innerHTML = `<h1>${season.name} Records</h1>
      <p class="sub">${count(season.matches)} tournament matches, ${season.years}.</p>`;
    document.getElementById("main").innerHTML = `<p class="note">Loading records…</p>`;
    const data = await VSA.getRecords(id);
    if (location.hash !== here) return;
    document.getElementById("main").innerHTML = `
      <div class="filters one"><label for="who">Grade<select id="who"><option value="">All</option><option value="0">High School</option><option value="1">Middle School</option></select></label></div>
      <div id="lists"></div>`;
    const who = document.getElementById("who");
    who.value = this.grade;
    who.addEventListener("input", () => { this.grade = who.value; this.draw(id, season, data); });
    this.draw(id, season, data);
  },

  draw(id, season, data) {
    const lists = { ...data.lists[this.grade] }, team = i => season.teams[i];
    for (const key of ["awards", "excellence"]) lists[key] = season.teams.filter(t => t[key] && (this.grade === "" || t.grade === +this.grade))
      .sort((a, b) => b[key] - a[key] || a.i - b.i).slice(0, this.MOST).map(t => [t[key], t.i]);
    const who = (i, spot) => `${teamLink(id, team(i), spot)} ${esc(team(i).name)}`;
    const at = spot => `${esc(season.events[spot].name)}, ${day(season.events[spot].date)}`;
    // Match rows are [value, event, match]; the side that set the record is named first.
    const match = (value, lost) => ([v, spot, row]) => {
      const m = VSA.match(season, row), [a, b] = [...m.sides].sort((x, y) => lost ? x.score - y.score : y.score - x.score);
      const names = side => side.teams.map(t => teamLink(id, t, spot)).join(" + ");
      return [value(v), `${names(a)} ${lost ? "lost to" : "beat"} ${names(b)}, <span class="fit">${a.score}–${b.score}</span>`, `${m.label}, ${at(spot)}`];
    };
    const pair = (i, j, between) => [i, j].map(k => who(k)).join(between);
    const chance = v => v < .01 ? `${(v * 100).toFixed(1)}%` : `${Math.round(v * 100)}%`;
    const sections = [
      ["Matches", [
        ["high", "Highest Score", "", match(v => v)],
        ["lost", "Highest Losing Score", "", match(v => v, true)],
        ["combined", "Highest Combined Score", "", match(v => v)]]],
      ["Teams", [
        ["streak", "Longest Win Streak", "", ([v, i, from, to]) => [v, who(i), `${day(from)} to ${day(to)}`]],
        ["wins", "Most Events Won", "", ([v, i]) => [v, who(i), `${wlt(team(i))} record`]],
        ["rate", "Best Win Rate", `At least ${data.rateFrom} matches.`, ([v, i]) => [`${Math.round(v * 100)}%`, who(i), `${wlt(team(i))} record`]],
        ["improved", "Most Improved", "RSI gained after January 1.", ([v, i, from, to]) => [`+${(v * season.unit).toFixed(1)}`, who(i), `${season.scale(from).toFixed(1)} to ${season.scale(to).toFixed(1)}`]]]],
      ["Awards", [
        ["awards", "Most Awards", "", ([v, i]) => [v, who(i), `${wlt(team(i))} record`]],
        ["excellence", "Most Excellence Awards", "", ([v, i]) => [v, who(i), `${team(i).awards} awards in all`]]]],
      ["Upsets and Alliances", [
        ["upset", "Biggest Upset", "The winner's predicted chance before the match.", match(chance)],
        ["seed", "Lowest Seed to Win an Event", "", ([rank, i, field, spot, j, theirs]) => [`#${rank}`, who(i, spot),
          `of ${field} teams${j === null ? "" : `, with ${theirs === null ? "" : `#${theirs} `}${teamLink(id, team(j), spot)}`}, ${at(spot)}`]],
        ["duo", "Best Duo", "", ([wins, i, j, losses, ties]) => [wins, pair(i, j, " + "), `${wlt({ w: wins, l: losses, t: ties })} together`]],
        ["rivalry", "Biggest Rivalry", "", ([met, i, j, wins, losses, ties]) => [met, pair(i, j, " vs "),
          `${wins === losses ? "Even at" : `${esc(team(i).number)} leads`} ${wins}-${losses}${ties ? `-${ties}` : ""}`]]]],
    ];
    const line = (show, r) => {
      const [value, main, more] = show(r);
      return `<li><b>${value}</b><div>${main}<div class="dim">${more}</div></div></li>`;
    };
    const box = document.getElementById("lists"), shows = Object.fromEntries(sections.flatMap(([, items]) => items.map(([key, , , show]) => [key, show])));
    box.innerHTML = sections.map(([title, items]) => `<h2>${title}</h2><div class="records${items.length % 2 === 0 ? " two" : ""}">${items.map(([key, name, about, show]) => {
      const rows = lists[key];
      return `<section><h3>${name}</h3>${about ? `<p class="dim">${about}</p>` : ""}<ol>${rows.slice(0, this.FIRST).map(r => line(show, r)).join("")}</ol>
        ${rows.length > this.FIRST ? `<div class="steps" data-list="${key}"><button class="more" aria-label="Show more: ${name}">Show more</button><button class="less" aria-label="Show less: ${name}" hidden>Show less</button></div>` : ""}</section>`;
    }).join("")}</div>`).join("");
    box.onclick = e => {
      const button = e.target.closest(".steps button");
      if (!button) return;
      const steps = button.parentElement, section = steps.parentElement, list = section.querySelector("ol"), key = steps.dataset.list;
      const [more, less] = steps.children, rows = lists[key].slice(0, this.MOST), shown = list.children.length;
      const next = button === less ? this.FIRST : Math.min(rows.length, (Math.floor(shown / this.STEP) + 1) * this.STEP);
      if (next > shown) list.insertAdjacentHTML("beforeend", rows.slice(shown, next).map(r => line(shows[key], r)).join(""));
      else while (list.children.length > next) list.lastElementChild.remove();
      more.hidden = next === rows.length;
      less.hidden = next === this.FIRST;
      if (button.hidden) (button === more ? less : more).focus({ preventScroll: true });
      if (button === less && section.getBoundingClientRect().top < 0) section.scrollIntoView({ block: "start" });     // back to the list just closed
    };
  },
};
