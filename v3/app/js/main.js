// Picks the screen from the address: #/pushback, #/pushback/team/74074Y (add /12 to open its
// matches at event 12), #/pushback/skills, #/pushback/region/r:Texas (or skills/r:Texas) for one region, #/pushback/regions, #/pushback/graph/ccwm,trueskill, #/pushback/records or #/pushback/predict/A,B,C,D,
// so every page can be linked.
VSA.nav = (id, rest) => {
  document.getElementById("home").href = document.getElementById("nav-board").href = VSA.Board.link(id, "rsi");
  document.getElementById("nav-predict").href = `#/${id}/predict`;
  document.getElementById("nav-records").href = `#/${id}/records`;
  document.getElementById("nav-skills").href = VSA.Board.link(id, "skills");
  document.getElementById("nav-regions").href = `#/${id}/regions`;
  document.getElementById("nav-graph").href = `#/${id}/graph`;
  const page = (rest.split("/")[1] || "").replace(/^region$/, "");      // a team page belongs to no tab
  for (const [tab, name] of [["board", ""], ["skills", "skills"], ["regions", "regions"], ["graph", "graph"], ["records", "records"], ["predict", "predict"]]) {
    const link = document.getElementById(`nav-${tab}`);
    page === name ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
  }
  document.getElementById("seasons").innerHTML = VSA.SEASONS.map(([s, name]) =>
    `<a href="#/${s}${esc(rest)}"${s === id ? ' aria-current="true"' : ""}>${name}</a>`).join("");
};

VSA.route = async () => {
  const [, id = "pushback", screen, raw = "", open] = location.hash.split("/");
  if (!VSA.SEASONS.some(([s]) => s === id)) { location.replace("#/pushback"); return; }
  let key = raw;
  try { key = decodeURIComponent(raw); } catch { /* keep it as typed */ }
  const page = screen === "team" && key ? "team" : ["predict", "records", "regions", "graph", "skills"].includes(screen) ? screen : "", here = location.hash;
  const board = !page || page === "skills", back = VSA.screen === "team";
  if (VSA.screen === "board") VSA.Board.leave();
  VSA.screen = board ? "board" : page;
  if (board) VSA.Board.state.where = page || screen === "region" ? key : "";
  VSA.nav(id, board ? VSA.Board.link(id, page).slice(id.length + 2) : `/${page}${raw && `/${raw}`}`);
  try {
    const season = await VSA.getSeason(id);
    if (location.hash !== here) return;
    scrollTo(0, 0);
    VSA.Team.at = here;
    if (page === "team") await VSA.Team.show(id, season, key, open);
    else if (page === "records") await VSA.Records.show(id, season);
    else if (page === "regions") VSA.Regions.show(id, season);
    else if (page === "graph") { await Promise.all([VSA.load(`data/${id}/graph.js`), VSA.load(`data/${id}/timeline.js`)]); if (location.hash === here) VSA.Graph.show(id, season, key); }
    else if (page === "predict") VSA.Predictor.show(id, season, key);
    else VSA.Board.show(id, season, page === "skills" ? "skills" : "rsi", back);
  } catch (err) {
    console.error(err);
    if (location.hash === here) document.getElementById("main").innerHTML =
      `<h2>The data didn't load</h2><p>Check your connection and reload. If you're running this from the code, make the data first with <code>py -3 v3/tools/export_app.py</code>.</p>`;
  }
};
history.scrollRestoration = "manual";                   // each screen starts at the top, or where Board.show puts it
addEventListener("hashchange", VSA.route);
VSA.route();
