// The two team charts: rating after each event, and skills at each event. They share one x axis.
// The event under the pointer is written above each chart, so nothing covers the graph.
VSA.Charts = {
  ticks(lo, hi, parts = 3) {
    const raw = (hi - lo) / parts || 1, mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw);
    const out = [];
    for (let v = Math.floor(lo / step) * step; v < hi + step * .999; v += step) out.push(+v.toFixed(6));
    return out;
  },

  mount(box, rows) {
    const [top, bottom] = box.querySelectorAll("svg"), reads = box.querySelectorAll(".read");
    const L = 44, R = 46, H1 = 240, H2 = 240, PAD = 26;
    let x, runs, picked = -1;                            // no event until the reader points at one
    // Until then the whole season is written there.
    const events = n => `${n} ${n === 1 ? "event" : "events"}`, both = r => r.driver + r.prog;
    const high = rows.reduce((a, r) => r.rsi > a.rsi ? r : a), ran = rows.filter(r => r.driver != null);
    const best = ran.length && ran.reduce((a, r) => both(r) > both(a) ? r : a);
    const season = [
      `<b>${rows.length > 1 ? `From ${rows[0].rsi.toFixed(1)} to ${rows.at(-1).rsi.toFixed(1)}` : rows[0].rsi.toFixed(1)}</b><span>${events(rows.length)}, highest ${high.rsi.toFixed(1)} on ${day(high.event.date)}</span>`,
      best ? `<b>Average ${Math.round(ran.reduce((sum, r) => sum + both(r), 0) / ran.length)}</b><span>${events(ran.length)}, best ${both(best)} on ${day(best.event.date)}</span>` : `<b>No skills runs</b>`];

    const draw = () => {
      const W = box.clientWidth, slot = (W - L - R) / rows.length;
      x = i => L + slot * (i + .5);
      const every = Math.ceil(52 / slot);
      const shown = i => (rows.length - 1 - i) % every === 0;
      const grid = (t, y) => t.map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${Math.abs(v)}</text>`).join("");
      const dates = h => rows.map((r, i) => shown(i) ? `<text x="${x(i)}" y="${h - 4}" text-anchor="middle">${day(r.event.date)}</text>` : "").join("");
      const cross = h => `<line class="cross" y1="8" y2="${h - PAD}" stroke="var(--soft)" visibility="hidden"/>`;

      const t1 = this.ticks(Math.min(45, ...rows.map(r => r.rsi)), Math.max(55, ...rows.map(r => r.rsi)));
      const y1 = v => 12 + (H1 - PAD - 12) * (1 - (v - t1[0]) / (t1.at(-1) - t1[0]));
      top.setAttribute("viewBox", `0 0 ${W} ${H1}`); top.style.height = `${H1}px`;
      top.innerHTML = grid(t1, y1) + dates(H1) + cross(H1)
        + `<polyline points="${rows.map((r, i) => `${x(i)},${y1(r.rsi)}`).join(" ")}" fill="none" stroke="var(--gold)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>`
        + rows.map((r, i) => `<circle cx="${x(i)}" cy="${y1(r.rsi)}" r="7.5" fill="var(--bg)"/><circle class="point" data-i="${i}" cx="${x(i)}" cy="${y1(r.rsi)}" r="4.5" fill="${r.finish === 1 ? "var(--gold)" : "var(--bg)"}" stroke="var(--gold)" stroke-width="2"/>`).join("")
        + `<text class="val" x="${x(rows.length - 1) + 11}" y="${y1(rows.at(-1).rsi) + 5}">${rows.at(-1).rsi.toFixed(1)}</text>`;

      // Driver goes up and programming goes down from a shared zero line, on the same scale.
      const drv = rows.map(r => r.driver || 0), prg = rows.map(r => r.prog || 0);
      const lo = -Math.max(0, ...prg), hi = Math.max(1, ...drv), w = Math.min(24, slot * .6);
      const y2 = v => 22 + (H2 - PAD - 44) * (hi - v) / (hi - lo);
      const t2 = this.ticks(lo, hi).filter(v => v >= lo && v <= hi);
      const bar = (i, v, color) => {
        const h = Math.abs(y2(v) - y2(0)), c = Math.min(4, h, w / 2), up = v > 0 ? -1 : 1;
        return h < .5 ? "" : `<path fill="${color}" d="M${x(i) - w / 2},${y2(0)}v${up * (h - c)}q0,${up * c} ${c},${up * c}h${w - 2 * c}q${c},0 ${c},${-up * c}V${y2(0)}z"/>`;
      };
      const label = (list, sign) => {                    // the best run of each kind
        const v = Math.max(...list), i = list.indexOf(v);
        return v ? `<text class="val best" x="${x(i)}" y="${y2(sign * v) + (sign > 0 ? -6 : 17)}" text-anchor="middle">${v}</text>` : "";
      };
      bottom.setAttribute("viewBox", `0 0 ${W} ${H2}`); bottom.style.height = `${H2}px`;
      bottom.innerHTML = grid(t2, y2) + dates(H2) + cross(H2)
        + rows.map((r, i) => bar(i, drv[i], "var(--gold)") + bar(i, -prg[i], "var(--second)")).join("")
        + `<line x1="${L}" x2="${W - R}" y1="${y2(0)}" y2="${y2(0)}" stroke="var(--soft)"/>` + label(drv, 1) + label(prg, -1)
        + `<text class="val over" text-anchor="middle"/><text class="val over" text-anchor="middle"/>`;
      // Both runs of the event under the pointer, at the ends of its bars. A best-run label too close to them steps aside.
      runs = i => {
        const has = rows[i].driver != null;
        bottom.querySelectorAll(".over").forEach((el, k) => {
          el.textContent = has ? [drv, prg][k][i] : "";
          el.setAttribute("x", x(i));
          el.setAttribute("y", k ? y2(-prg[i]) + 17 : y2(drv[i]) - 6);
        });
        bottom.querySelectorAll(".best").forEach(el => el.setAttribute("visibility", has && Math.abs(el.getAttribute("x") - x(i)) < 34 ? "hidden" : "visible"));
      };
      const keep = picked;
      picked = -1;
      if (keep < 0) reads.forEach((el, k) => { el.innerHTML = season[k] + `<p>${POINT} an event to see its numbers.</p>`; });
      else point(keep);
    };

    // Shows event i. It stays after the pointer leaves, until another one is pointed at.
    const point = i => {
      if (i === picked) return;
      picked = i;
      box.querySelectorAll(".cross").forEach(c => { c.setAttribute("visibility", "visible"); c.setAttribute("x1", x(i)); c.setAttribute("x2", x(i)); });
      top.querySelectorAll(".point").forEach(p => p.setAttribute("r", +p.dataset.i === i ? 6.5 : 4.5));
      const r = rows[i], name = `<b>${esc(r.event.name)}</b><span>${day(r.event.date, true)}</span>`;
      const facts = list => `<dl>${list.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>`;
      runs(i);
      reads[0].innerHTML = name + facts([["RSI", r.rsi.toFixed(1)], ["World Rank", r.rank ? `#${count(r.rank)}` : "–"], ["Record", r.finish ? wlt(r) : "–"], ["Finish", VSA.finish(r)]]);
      reads[1].innerHTML = name + facts(r.driver == null ? [["Combined", "No runs"]] : [["Combined", r.driver + r.prog], ["Driver", r.driver], ["Programming", r.prog]]);
    };
    for (const svg of [top, bottom]) {
      const move = e => {
        if (!x) return;                                  // not drawn yet
        const px = e.clientX - svg.getBoundingClientRect().left, slot = (box.clientWidth - L - R) / rows.length;
        const i = Math.max(0, Math.min(rows.length - 1, Math.floor((px - L) / slot)));
        point(i);
      };
      svg.addEventListener("pointermove", move);
      svg.addEventListener("pointerdown", move);
    }
    this.watch?.disconnect();
    let width = box.clientWidth;
    draw();
    this.watch = new ResizeObserver(() => { if (box.clientWidth !== width) { width = box.clientWidth; draw(); } });
    this.watch.observe(box);
  },
};
