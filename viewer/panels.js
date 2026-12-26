/* The side panel: layer switches and the findings. Every number comes from assets/data.js. */
(() => {
  "use strict";
  const C = window.Ceres;
  if (!C) return;
  const { DATA, el } = C, NS = "http://www.w3.org/2000/svg";
  const num = (n) => n.toLocaleString("en", { maximumFractionDigits: 0 });
  const pct = (v, d = 0) => `${(Math.round(v * 100 * 10 ** d + 1e-6) / 10 ** d).toFixed(d)}%`;
  const day = (s) => new Date(`${s.slice(0, 10)}T00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const kw = (w) => `${(w / 1000).toFixed(1)} kW`;
  const p = (text) => el("p", { textContent: text });
  const h = (text) => el("h2", { textContent: text });
  const src = (text) => el("p", { className: "src", textContent: `Source: ${text}` });
  const svg = (tag, attrs = {}, text) => { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (text != null) n.textContent = text; return n; };
  const sealbox = () => {
    const b = el("div", { className: "sealbox" }, h("Ahuna Mons and Occator are sealed until the rules are frozen"),
      p("If we saw results from the two target areas first, we could bend the search rules, even without meaning to, until something turned up. So the tools are built and tested elsewhere. The map still shows the ground, the heights and which photos exist there."));
    return b;
  };

  // ------------------------------------------------------------------ layers
  function mark(layer) {
    const s = svg("svg", { viewBox: "-8 -8 16 16", "aria-hidden": "true" }), c = { fill: layer.color, stroke: "#15191b", "stroke-width": 1.4 };
    s.append([() => svg("circle", { r: 5.5, ...c }), () => svg("circle", { r: 5, fill: "none", stroke: "#8a6d12", "stroke-width": 2.4 }), () => svg("path", { d: "M0-7 7 0 0 7-7 0Z", ...c }),
      () => svg("path", { d: "M0-6 7 6H-7Z", ...c }), () => svg("rect", { x: -5, y: -5, width: 10, height: 10, ...c }), () => svg("path", { d: "M-5-5 5 5M5-5-5 5", stroke: "#15191b", "stroke-width": 2.4 })][layer.kind]());
    return s;
  }
  function row({ id, name, count, note, icon, on, change, link }) {
    const box = el("input", { type: "checkbox", id: `layer-${id}`, checked: !!on });
    box.addEventListener("change", () => change(box.checked));
    const lab = el("label", { textContent: name, htmlFor: box.id });
    const text = el("p", { textContent: note });
    if (link) text.append(" ", link);
    return el("div", { className: "layer" }, box, icon ?? el("i"), lab, el("b", { textContent: count ?? "" }), text);
  }
  function layerPage() {
    const page = el("div");
    if (C.failed) { page.append(p("The map cannot be drawn in this browser.")); return page; }
    const find = el("input", { type: "text", id: "find", placeholder: "For example Occator" }), list = el("datalist", { id: "names" });
    find.setAttribute("list", "names");
    const names = DATA.layers.find((l) => l.id === "names").points.map((q) => q[3]).sort();
    list.append(...names.map((n) => el("option", { value: n })));
    find.addEventListener("input", () => { if (names.includes(find.value)) C.findPlace(find.value); });
    find.addEventListener("keydown", (e) => { if (e.key === "Enter") C.findPlace(find.value); });
    page.append(el("label", { className: "find" }, "Find a place", find, list));
    const noteOf = {};

    const mapRows = el("div"), practice = el("div"), main = el("div"), boxes = [];
    const hatch = el("i"); hatch.style.cssText = "background:var(--hatch);outline:1px solid #15191b";
    mapRows.append(row({ id: "areas", name: "Study areas", note: "White outlines." + (DATA.sealed ? " Stripes mark the areas whose results are sealed." : ""), icon: hatch, on: true, count: DATA.areas.length, change: C.showAreas }));
    for (const l of C.layers) {
      let link = null;
      if (l.group !== "map") { link = el("button", { type: "button", className: "link", textContent: "Go to these" }); link.addEventListener("click", () => C.flyToLayer(l.id)); }
      const r = row({ id: l.id, name: l.name, count: num(l.points.length), note: [l.note, l.hidden].filter(Boolean).join(" "), icon: mark(l), on: l.on, change: (on) => l.show(on), link });
      if (l.group !== "map") boxes.push(r.querySelector("input"));
      noteOf[l.id] = r.querySelector("p");
      (l.group === "map" ? mapRows : l.group === "practice" ? practice : main).append(r);
    }
    const blue = el("i"); blue.style.cssText = "background:linear-gradient(90deg,#0f1f33,#1f8c9e,#ffe680)";
    mapRows.append(row({ id: "coverage", name: "Number of photos", note: `Colours the ground by how many of ${num(DATA.coverage.photos)} Dawn photos cover it. Counted from the outer frame of each photo, so slightly too high.`, icon: blue, change: C.cover }));
    page.append(h("On the map"), mapRows);
    if (main.children.length) page.append(h("Search results"), main);
    const all = el("button", { type: "button", className: "link", textContent: "Show all practice results" }), none = el("button", { type: "button", className: "link", textContent: "Hide them" });
    const set = (on) => boxes.forEach((b) => { if (b.checked !== on) b.click(); });
    all.addEventListener("click", () => set(true)); none.addEventListener("click", () => set(false));
    page.append(h("Practice results"), p("These come from testing the tools on ground outside the two target areas. They show how often the tools raise a false alarm. None is a discovery. Faint marks failed a check. Turn a layer on and the count beside it says how many of its marks are in the current view."), el("div", { className: "row" }, all, none), practice);
    const where = (l) => l.points.length && l.points.every((q) => q[1] >= -3 && q[1] <= 17 && q[0] >= 0 && q[0] <= 20) ? "Haulani" : "elsewhere on Ceres";
    C.onFrame(() => {
      for (const l of C.layers) {
        const noteEl = noteOf[l.id]; if (!noteEl) continue;
        const base = noteEl.dataset.base ??= noteEl.textContent;
        if (!l.on) { noteEl.textContent = base; continue; }
        let n = 0;
        for (const q of l.points) if (C.project(q[1], q[0])) n++;
        noteEl.textContent = n ? base + " " + num(n) + " in this view." : base + " None in this view \u2014 they are at " + where(l) + ".";
      }
    });
    return page;
  }

  // ------------------------------------------------------------------ progress
  function progressPage() {
    const page = el("div");
    if (DATA.sealed) page.append(sealbox());
    const ol = el("ol", { className: "phases" });
    for (const s of DATA.phases) ol.append(el("li", {}, el("span", { textContent: s.name }), el("span", { className: `state ${s.state === "done" ? "done" : ""}`, textContent: s.state[0].toUpperCase() + s.state.slice(1) }), s.text ? el("small", { textContent: s.text }) : null));
    page.append(h("Where the study stands"), ol, src("STATUS.md for the steps; their state comes from the lab notebook and the result files, which are newer"));
    return page;
  }

  // ------------------------------------------------------------------ tests
  function testsPage() {
    const page = el("div"), s = DATA.structures, words = { pass: "Passed", fail: "Failed", open: "Not finished" };
    page.append(el("div", {}, h("The computer search failed its test"), p("We planted fake blocks, 420 m long, in real pictures of the ground and let the computer look for them.")));
    const bar = el("div", { className: "meter" }), fill = el("i"), need = el("u"), needText = el("span", { textContent: `${pct(s.need)} needed` });
    fill.style.width = pct(s.got, 1); need.style.left = needText.style.left = pct(s.need);
    bar.append(fill, need, needText);
    page.append(el("p", { className: "big", textContent: pct(s.got, 1) }), p("of the blocks were found."), bar,
      p(`Craters hide the blocks. A looser setting finds ${pct(s.loose)}, but it also flags ${pct(s.loose_tiles)} of the real ground, and the setting was fixed in advance. So the automatic search of all Ceres was dropped, and there is no size limit for structures on Ceres as a whole.`), src(s.source_gate));

    page.append(h("Found by the computer, by shape and size"), p(`Number found of the fakes planted in practice tiles, for fakes 30% brighter or darker than the ground.`));
    for (const t of s.detector) page.append(el("div", { className: "shape" }, el("span", { textContent: t.name }), el("ul", {}, ...t.cells.map((c) => el("li", {}, `${c.size} `, el("b", { textContent: `${c.found}/${c.of}` }))))));
    page.append(src(s.source_detector));

    const [one, two] = s.both, bars = el("div", { className: "bars" });
    for (const r of s.reviewers) { const [a, b] = r.both.split("/").map(Number), i = el("i"); i.style.setProperty("--v", pct(a / b)); bars.append(el("span", { textContent: r.name }), i, el("span", { textContent: `${a} of ${b}` })); }
    page.append(h("Reviewers do better, but miss some shapes"), p(`Reviewers looked at picture tiles by eye. All reviewers are AI models. In the second round both reviewers agreed on ${two.found} of ${two.fakes} fakes and wrongly flagged ${two.wrong} of ${two.real} real tiles. In the first round it was ${one.found} of ${one.fakes} and ${one.wrong} of ${one.real}.`), bars,
      p("Fakes that both reviewers found in the second round, by shape."), src(s.source_reviewers));

    page.append(h("All tests before the rules are frozen"));
    for (const c of DATA.checks) page.append(el("div", { className: "check" }, el("div", {}, el("span", { textContent: c.name }), el("span", { className: `state ${c.state}`, textContent: words[c.state] })),
      p(`Needed: ${c.need}. Result: ${c.got}.`), c.then ? p(c.then) : null, src(c.source)));

    page.append(h("Do the photos line up with the map?"), p("Only photos that line up are used to look for changes and flashes."));
    const t = el("table", {}, el("thead", {}, el("tr", {}, ...["Area", "Accepted", "Rejected"].map((x) => el("th", { textContent: x })))));
    const body = el("tbody");
    for (const r of DATA.registration) body.append(el("tr", {}, el("td", { textContent: r.name }), el("td", { textContent: num(r.accepted) }), el("td", { textContent: num(r.total - r.accepted) })));
    t.append(body);
    page.append(t, p("Most rejected photos do not reach the mapped area, or only just."), src("data/proj/<area>/index.csv"));
    return page;
  }

  // ------------------------------------------------------------------ limits
  function lampChart(curves) {
    const W = 380, H = 210, L = 40, B = 34, T = 8, R = 6, x = (w) => L + Math.log10(w) / 4 * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
    const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": "Share of planted lamps found, by lamp power and photo sharpness" });
    for (const v of [0, .5, 1]) s.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" }), svg("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", class: "dim" }, pct(v)));
    for (const [w, t] of [[1, "1 W"], [10, "10 W"], [100, "100 W"], [1000, "1 kW"], [10000, "10 kW"]]) s.append(svg("text", { x: x(w), y: H - 14, "text-anchor": w === 10000 ? "end" : w === 1 ? "start" : "middle", class: "dim" }, t));
    curves.forEach((c, i) => s.append(svg("path", { d: c.curve.map(([w, v], k) => `${k ? "L" : "M"}${x(w).toFixed(1)} ${y(v).toFixed(1)}`).join(""), fill: "none", stroke: INKS[i], "stroke-width": 2.6 })));
    return s;
  }
  const INKS = ["#8a5a00", "#cf8a00", "#2f8fc4", "#7b888d"];
  function limitsPage() {
    const l = DATA.limits, page = el("div");
    page.append(el("div", {}, h("These are practice numbers"), p("They show what each search can see when we plant a known signal in practice data. They are not yet limits for Ahuna Mons or for Ceres. The final limits need a signal to repeat, which is harder.")));
    page.append(h("Lamps on the night side"), p(`Share of planted lamps found in ${l.lamp_photos} practice photos of the night side. Sharper photos show weaker lamps.`), lampChart(l.lamps));
    const t = el("table", {}, el("thead", {}, el("tr", {}, ...["Photo sharpness", "Photos", "Weakest lamp found at least half the time"].map((x) => el("th", { textContent: x })))), el("tbody", {}, ...l.lamps.map((c, i) => {
      const n = el("td", {}, c.name); n.style.cssText = `border-left:5px solid ${INKS[i]};padding-left:8px`;
      return el("tr", {}, n, el("td", { textContent: c.photos }), el("td", { textContent: c.half ? `${num(c.half)} W` : "none tested" }));
    })));
    page.append(t, p("Watts of visible light, not of electric power, and only for lamps that were on and not covered."));
    if (l.lamps_repeat) { const half = l.lamps_repeat.find(([, v]) => v >= .5); page.append(p(half ? `A steady lamp seen in two photos of the same place: at least half found from ${num(half[0])} W.` : `A steady lamp had to show up in two photos of the same place to count. At no tested power did half of them do so in the practice photos, which rarely cover the same ground twice.`)); }
    page.append(src(l.lamps_source));

    const area = (a) => (a == null ? "none tested" : `${a >= 10 ? num(a) : a.toFixed(1)} m²`);
    page.append(h("Hot spots in daylight"), p(`Smallest hot spot found at least half the time in ${l.heat_scans} practice scans.`),
      el("table", {}, el("thead", {}, el("tr", {}, ...["Temperature", "Seen once, from low orbit", "Seen on two dates, Haulani"].map((x) => el("th", { textContent: x })))), el("tbody", {}, ...l.heat.map((r) => el("tr", {}, el("td", { textContent: `${r.celsius} °C` }), el("td", { textContent: area(r.once_m2) }), el("td", { textContent: area(r.twice_m2) }))))),
      p("Real sizes could be two to four times larger, because the test puts all the heat in one pixel."), src(`${l.heat_source}; preregistration.md, section 13`));

    if (l.changes) page.append(h("Changes on the ground"), p("Share of planted patches found when one photo was changed on purpose, by patch size and by how much brighter or darker the patch became. This is the first step only; a real change must pass further checks."),
      el("table", {}, el("thead", {}, el("tr", {}, ...["Patch width", ...l.changes_steps.map((c) => `${pct(c)} change`)].map((x) => el("th", { textContent: x })))), el("tbody", {}, ...l.changes.map((r) => el("tr", {}, el("td", { textContent: `${num(r.metres)} m` }), ...r.found.map((v) => el("td", { textContent: pct(v) })))))), src(l.changes_source));

    const barsOf = (rows) => { const b = el("div", { className: "bars" }); for (const [a, v] of rows) { const i = el("i"); i.style.setProperty("--v", pct(v)); b.append(el("span", { textContent: a.toFixed(1) + " per s" }), i, el("span", { textContent: pct(v) })); } return b; };
    if (l.gamma_scan) {
      page.append(h("Gamma-ray sources (practice)"), p("Practice self-test, not a limit. The real gamma limits will come from the Phase 6 fakes after the main run. Each bar is the share of planted sources found, by the extra counts per second they would add with Dawn 385 km overhead. The normal background is about " + num(l.gamma_background) + " counts per second."),
        p("Searching the whole surface:"), barsOf(l.gamma_scan), p("Looking only at the target point (" + l.gamma_fixed_place + "):"), barsOf(l.gamma_fixed),
        p("The older gamma-stream fakes in " + l.gamma_source + " are practice description only and are not quoted as limits. We cannot turn counts into the strength of a source, because no published figure says how sensitive the instrument is."), src(l.gamma_p6_source + "; " + l.gamma_source + "; docs/facts.md"));
    } else {
      page.append(h("Gamma-ray sources (practice)"), p("Practice description only, not a limit. The real gamma limits will come from the Phase 6 fakes after the main run. Share of planted sources found, by the extra counts per second they would add with Dawn 385 km overhead. The normal background is about " + num(l.gamma_background) + " counts per second."), barsOf(l.gamma),
        p("We cannot turn this into the strength of a source, because no published figure says how sensitive the instrument is."), src(l.gamma_source + "; docs/facts.md"));
    }
    page.append(h("Radio transmitters"), p(`${DATA.radio.rows.some((q) => q.measured) ? "Estimates and measurements" : "Estimates only, nothing measured at Ceres yet"}: the ${DATA.radio.rows.length} radio images could show transmitters of about ${kw(Math.min(...DATA.radio.rows.map((q) => q.watts)))} to ${kw(Math.max(...DATA.radio.rows.map((q) => q.watts)))}. The Radio tab has the list.`), src(DATA.radio.source));
    return page;
  }

  // ------------------------------------------------------------------ claims
  function claimsPage() {
    const c = DATA.claims, page = el("div");
    if (DATA.sealed) page.append(sealbox());
    page.append(h("Is Ahuna Mons a pyramid?"), p("The test compares a mountain with two shapes: a smooth dome and a pyramid with flat faces. We tried it on made-up mountains with real Ceres ground added on top."));
    const grid = ([n, of], text) => { const g = el("div"); for (let i = 0; i < of; i++) g.append(el("i", { className: i < n ? "on" : "" })); return el("section", {}, g, el("strong", { textContent: `${n} of ${of}` }), p(text)); };
    page.append(el("div", { className: "dots" }, grid(c.pyramids, "made-up pyramids were called pyramids"), grid(c.domes, "made-up domes were called pyramids")),
      p(c.verdicts?.c1 ? `Result for Ahuna Mons: ${c.verdicts.c1}.` : "So the test works. It has not been run on Ahuna Mons."), src(c.verdicts?.c1 ? `${c.source}, results/claims/c1.json` : c.source),
      h("Is it an upside-down copy of the crater beside it?"), p(`The ${c.verdicts?.c2 ? "study compared" : "study will compare"} the mountain with that crater and with ${c.controls} ordinary craters of similar size. If many of them match as well, the likeness means nothing.`),
      p(c.verdicts?.c2 ? `Result: ${c.verdicts.c2}.` : "Not run yet."), src(c.verdicts?.c2 ? `${c.controls_source}, results/claims/c2.json` : c.controls_source),
      h("Is the “square” in Occator unusual?"), p(c.verdicts?.c3 ? `Result: ${c.verdicts.c3}. The square itself was looked at before the rules were frozen, so this test is not fully blind.` : "Not run yet. The square itself was looked at before the rules were frozen, so this test is not fully blind."), src(c.verdicts?.c3 ? "docs/lab_notebook.md, results/claims/c3.json" : "docs/lab_notebook.md"));
    if (!C.failed) { const b = el("button", { type: "button", className: "link", textContent: "Show the three places on the map" }); b.addEventListener("click", () => { const box = document.querySelector("#layer-claims"); if (!box.checked) box.click(); C.flyTo({ lat: 0, lon: 278, dist: 1500, tilt: 0, head: 0 }); }); page.append(b); }
    return page;
  }

  // ------------------------------------------------------------------ radio
  function radioPage() {
    const r = DATA.radio, page = el("div"), wait = r.rows.filter((x) => x.login), rest = r.rows.filter((x) => !x.login), any = r.rows.some((x) => x.measured);
    page.append(el("div", {}, h("Was Ceres sending radio signals?"), p(`Radio telescopes that map the whole sky caught Ceres by chance ${r.rows.length} times. ${any ? "" : "Nobody has measured the spot where Ceres was yet."}`)),
      p(wait.length ? `${wait.length} of these images need a free CASDA login, which the study does not have yet. The other ${rest.length} are public.` : "All images are available."));
    const W = 380, H = 220, L = 34, B = 30, T = 12, R = 10, t = (s) => +new Date(`${s.replace(" ", "T")}Z`), t0 = Date.UTC(+r.rows[0].date.slice(0, 4), 0), t1 = Date.UTC(+r.rows.at(-1).date.slice(0, 4) + 1, 0);
    const x = (s) => L + (s - t0) / (t1 - t0) * (W - L - R), top = Math.ceil(Math.max(...r.rows.map((q) => q.au))), y = (a) => T + (1 - a / top) * (H - T - B);
    const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": "Distance from Earth to Ceres at each radio image" });
    for (let a = 0; a <= top; a++) s.append(svg("line", { x1: L, x2: W - R, y1: y(a), y2: y(a), class: "grid" }), svg("text", { x: L - 8, y: y(a) + 4, "text-anchor": "end", class: "dim" }, a));
    for (let k = new Date(t0).getUTCFullYear(); Date.UTC(k, 0) < t1; k++) s.append(svg("text", { x: x(Date.UTC(k, 6)), y: H - 10, "text-anchor": "middle", class: "dim" }, k));
    for (const q of r.rows) { const g = svg("g"); g.append(svg("line", { x1: x(t(q.date)), x2: x(t(q.date)), y1: y(0), y2: y(q.au), stroke: "#b9c1c3" }), q.login ? svg("circle", { cx: x(t(q.date)), cy: y(q.au), r: 5, fill: "#f5f7f7", stroke: "#15191b", "stroke-width": 2 }) : svg("circle", { cx: x(t(q.date)), cy: y(q.au), r: 6, fill: "#15191b" }), svg("title", {}, `${q.survey}, ${day(q.date)}, ${q.au.toFixed(2)} AU`)); s.append(g); }
    page.append(h("How far away Ceres was"), s, p("Distance in AU. One AU is the distance from Earth to the Sun. Filled dots are public images, open dots wait for the login."));
    const body = el("tbody");
    for (const q of r.rows) body.append(el("tr", {}, el("td", {}, day(q.date), el("br"), el("small", { textContent: `${q.survey}, ${num(q.mhz)} MHz` })), el("td", { textContent: `${q.au.toFixed(2)} AU` }), el("td", {}, kw(q.watts), q.measured ? el("br") : null, q.measured ? el("small", { textContent: "measured" }) : null), el("td", { textContent: q.measured ? "Measured" : q.login ? "Needs login" : "Public" })));
    page.append(h("Weakest transmitter each image could show"), p(any ? "Rows marked measured use the image itself. The others are estimates." : "These are estimates, not results. They assume the usual noise of each survey, and a transmitter that sends equally in all directions and across the whole radio band."),
      el("table", {}, el("thead", {}, el("tr", {}, ...["Image", "Distance", "Estimate", "Image is"].map((q) => el("th", { textContent: q })))), body),
      p("RACS and VAST are surveys by the ASKAP telescope in Australia. VLASS is a survey by the VLA in the United States. For two of the ASKAP images a public list of radio sources gives a second, weaker check."),
      src(`${r.source}; formula in src/radio.py`),
      h("Does the method work?"), p(`Yes, on the VLASS images. It found all ${r.planets_found} of ${r.planets} planet images, ${r.planet_snr[0]} to ${r.planet_snr[1]} times above the noise. In ${r.empty} images of asteroids too faint to see, it found ${r.empty_found || "nothing"}.`), src("results/radio_vlass_measured.csv"));
    return page;
  }

  // ------------------------------------------------------------------ tiles
  function tilesPage() {
    const page = el("div"), T = DATA.tiles;
    if (!T?.rows) { page.append(p("No practice tiles in this export.")); return page; }
    const tbl = el("table"), summary = [num(T.shown) + " tiles"];
    page.append(h("Practice tiles"), p("Every tile the computer scored while practising. None of them is in the sealed areas; the exporter checks every one. Scores are how unusual or straight-edged each tile looked; 0 is typical."), src(T.source));
    const search = el("input", { type: "text", id: "tilesearch", placeholder: "Type part of a tile id, e.g. -12.4" });
    search.setAttribute("aria-label", "Search tile id");
    const sortSel = el("select", { id: "tilesort" }, ...[["d1", "Unusual-looking"], ["d2", "Straight edges"], ["d3", "Bright or dark spots"]].map(([v, t]) => el("option", { value: v, textContent: t })));
    sortSel.setAttribute("aria-label", "Sort by");
    const bout = el("input", { type: "checkbox", id: "tile-outlines" });
    page.append(el("label", { className: "find", textContent: "Search by tile id" }, search),
      el("div", { className: "row" }, el("label", {}, "Sort by ", sortSel)));
    const status = el("p");
    page.append(el("label", {}, bout, " Draw tile outlines (at most 200 at a time)"), status, tbl);
    let shown = [], pageNo = 0;
    const rank = (v) => v == null ? "\u2014" : (Math.round((1 - v) * 1000) / 10).toFixed(1) + "%";
    const csd = (v) => v == null ? "\u2014" : (v > 0 ? "+" : "\u2212") + Math.abs(v).toFixed(1);
    function renderList() {
      const q = search.value.trim().toLowerCase();
      shown = T.rows.filter((r) => !q || r.id.toLowerCase().includes(q));
      const k = sortSel.value;
      shown.sort((a, b) => (b[k] ?? -1e9) - (a[k] ?? -1e9));
      tbl.replaceChildren(
        el("thead", {}, el("tr", {}, ...["Tile", "Unusual-looking", "Straight edges", "Spots"].map((x) => el("th", { textContent: x })))),
        el("tbody", {}, ...shown.slice(pageNo * 200, pageNo * 200 + 200).map((r) => {
          const a = el("button", { type: "button", className: "link tile_id", textContent: r.id });
          a.addEventListener("click", () => selectTile(r, true));
          return el("tr", {}, el("td", {}, a), el("td", { textContent: rank(r.r1) }), el("td", { textContent: rank(r.r2) }), el("td", { textContent: rank(r.r3) }));
        })));
      const total = shown.length, from = total ? pageNo * 200 + 1 : 0, to = Math.min(total, pageNo * 200 + 200);
      status.textContent = num(from) + "\u2013" + num(to) + " of " + num(total) + (q ? " matches" : " tiles") + ".";
      drawOutlines();
    }
    function drawOutlines() {
      if (!bout.checked) { C.setTileOutlines([]); return; }
      const n = C.setTileOutlines(shown.map((r) => ({ lat: r.lat, lon: r.lon, hLat: r.hlat, hLon: r.hlon })).filter((t) => C.project(t.lat, t.lon)));
      if (!n) status.textContent += " No tile outlines in this view.";
    }
    function selectTile(r, fly) {
      if (fly) C.flyTo({ lat: r.lat, lon: r.lon, dist: 130, tilt: 0, head: 0 });
      C.setTileOutlines([{ lat: r.lat, lon: r.lon, hLat: r.hlat, hLon: r.hlon }]);
      C.showCard({ title: "Tile " + r.id, tag: "Practice tile", rows: [
        ["Centre", Math.abs(r.lat).toFixed(2) + "\u00b0 " + (r.lat < 0 ? "south" : "north") + ", " + r.lon.toFixed(2) + "\u00b0 east"],
        ["Unusual-looking score", csd(r.d1) + " (" + rank(r.r1) + " from the top)"],
        ["Straight-edges score", csd(r.d2) + " (" + rank(r.r2) + " from the top)"],
        ["Spot score", csd(r.d3) + " (" + rank(r.r3) + " from the top)"],
        ...(r.reviews ? [["Practice reviewers", r.reviews.replaceAll(";", "; ")]] : []),
        ...(r.fakes ? [["Fakes planted on this tile", r.fakes]] : []),
      ], source: T.source });
    }
    const pager = el("div", { className: "pager" });
    const prev = el("button", { type: "button", className: "link", textContent: "\u2039 Earlier" }), next = el("button", { type: "button", className: "link", textContent: "Later \u203a" });
    prev.addEventListener("click", () => { pageNo = Math.max(0, pageNo - 1); renderList(); });
    next.addEventListener("click", () => { pageNo++; renderList(); });
    pager.append(prev, next);
    page.append(pager);
    search.addEventListener("input", () => { pageNo = 0; renderList(); });
    sortSel.addEventListener("change", () => { pageNo = 0; renderList(); });
    bout.addEventListener("change", drawOutlines);
    renderList();
    page.append(h(DATA.sealed ? "Tiles in the sealed areas (counts only)" : "Tiles at Ahuna Mons and Occator (counts only)"));
    for (const a of T.sealed_counts ?? []) page.append(p(a.name + ": " + num(a.tiles) + " tiles." + (DATA.sealed ? " No scores or records are listed here." : " Their results are in the search-result layers.")));
    return page;
  }

  // ------------------------------------------------------------------ events
  function eventsPage() {
    const page = el("div");
    page.append(h("Practice events as a list"), p("Every practice mark, strongest checks first. Click one to fly there and open its card. If the marks are hard to spot on the map, this list is the way in."));
    for (const l of C.layers.filter((x) => x.group === "practice")) {
      const body = el("div");
      let pageNo = 0;
      const order = l.points.map((q, i) => [q, i]).sort((a, b) => b[0][2] - a[0][2]);
      const status = el("p");
      function render() {
        body.replaceChildren(...order.slice(pageNo * 200, pageNo * 200 + 200).map(([q, i]) => {
          const b = el("button", { type: "button", className: "ev" },
            el("span", { className: q[2] ? "main" : "", textContent: q[3] }),
            " " + Math.abs(q[1]).toFixed(1) + "\u00b0 " + (q[1] < 0 ? "S" : "N") + ", " + q[0].toFixed(1) + "\u00b0 E" + (q[2] ? "" : " (did not pass all checks)"));
          b.addEventListener("click", () => {
            const box = document.querySelector("#layer-" + l.id); if (box && !box.checked) box.click();
            C.flyTo({ lat: q[1], lon: q[0], dist: 130, tilt: 0, head: 0 });
            C.itemCard(l, i);
          });
          return b;
        }));
        const total = order.length, from = total ? pageNo * 200 + 1 : 0, to = Math.min(total, pageNo * 200 + 200);
        status.textContent = num(from) + "\u2013" + num(to) + " of " + num(total) + ".";
      }
      render();
      const prev = el("button", { type: "button", className: "link", textContent: "\u2039 Earlier" }), next = el("button", { type: "button", className: "link", textContent: "Later \u203a" });
      prev.addEventListener("click", () => { pageNo = Math.max(0, pageNo - 1); render(); });
      next.addEventListener("click", () => { pageNo++; render(); });
      page.append(h(l.name), status, body, el("div", { className: "pager" }, prev, next), src(l.source));
    }
    return page;
  }

  // ------------------------------------------------------------------ tabs
  const tabs = document.querySelector("#tabs"), pages = document.querySelector("#pages");
  const list = [["Layers", layerPage], ["Progress", progressPage], ["Tests", testsPage], ["Limits", limitsPage], ["Claims", claimsPage], ["Radio", radioPage], ["Tiles", tilesPage], ["Events", eventsPage]];
  function open(i, focus) {
    [...tabs.children].forEach((b, k) => { b.setAttribute("aria-selected", k === i); b.tabIndex = k === i ? 0 : -1; });
    [...pages.children].forEach((d, k) => { d.hidden = k !== i; });
    pages.scrollTop = 0;
    tabs.children[i].scrollIntoView({ block: "nearest", inline: "nearest" });
    if (focus) tabs.children[i].focus();
  }
  function build() {
    list.forEach(([name, make], i) => {
      const b = el("button", { type: "button", role: "tab", id: `tab-${name}`, textContent: name });
      b.setAttribute("role", "tab"); b.setAttribute("aria-controls", `page-${name}`);
      b.addEventListener("click", () => open(i));
      b.addEventListener("keydown", (e) => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) open((i + d + list.length) % list.length, true); });
      tabs.append(b);
      const page = make(), x = DATA.export;
      page.id = `page-${name}`; page.setAttribute("role", "tabpanel"); page.setAttribute("aria-labelledby", b.id);
      page.append(el("p", { id: i ? "" : "stamp", className: "src", textContent: `Newest data: ${x.newest_data}. Exported ${x.made} from code version ${x.commit}. Maps and photos: NASA/JPL-Caltech/UCLA/MPS/DLR/IDA.` }));
      pages.append(page);
    });
    open(0);
  }
  (C.ready ?? Promise.resolve()).then(build);
})();
