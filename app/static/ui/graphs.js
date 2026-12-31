// LabKeel dashboard — graphs.js (4 of 22; index.html loads them in order).
// How the Overview's tiles draw their readings: lines, columns, level bars, gauges, rev counters, VU meters or just the
// number. Settings → Graphs chooses (graphs.py keeps each person's choice with their account).
"use strict";

// What can be chosen. The keys are the ones graphs.py knows.
const GRAPH_TILES = {
  cpu: { name: "CPU", colour: "--cpu", percent: true },
  mem: { name: "Memory", colour: "--mem", percent: true },
  gpu: { name: "GPU", colour: "--s1", percent: true },
  net: { name: "Network", colour: "--rx" },
  power: { name: "Power", colour: "--s1" },
  storage: { name: "Storage", colour: "--mem", percent: true },
};
const GRAPH_STYLES = {
  line: "Line",
  columns: "Columns",
  level: "Level bar",
  modern: "Modern gauge",
  rev: "Rev counter",
  vu: "VU meter",
  number: "Number only",
};
const GRAPH_COLOURS = {
  theme: "The theme's own",
  blue: "Blue",
  teal: "Teal",
  purple: "Purple",
  pink: "Pink",
  grey: "Grey",
};
const GRAPH_USUAL = { style: "line", colour: "theme", face: "theme", red: 90, peak: true, trend: false };

// Each style is { html(tile, look), update(el, tile, look) }: html() draws the tile once, and update() only moves what has
// changed, so needles and arcs glide rather than being redrawn. Everything is in the theme's colours, except the black
// and cream dial faces.
const Graphs = (() => {
  const pol = (cx, cy, r, deg) => {
    const a = ((deg - 90) * Math.PI) / 180;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  };
  const n1 = v => Math.round(v * 10) / 10;
  const arc = (cx, cy, r, a, b) => {
    const [x1, y1] = pol(cx, cy, r, a),
      [x2, y2] = pol(cx, cy, r, b);
    return `M${n1(x1)},${n1(y1)}A${r},${r} 0 ${b - a > 180 ? 1 : 0} 1 ${n1(x2)},${n1(y2)}`;
  };
  // a full scale is a round number, with its numbered marks a round number apart
  const SCALES = [1, 2, 5, 10, 20, 50, 100, 200, 300, 400, 500, 600, 800, 1000, 2000, 3000, 5000, 10000];
  const stepFor = max => [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].find(s => max / s <= 10.001);
  const frac = (v, max) => Math.max(0, Math.min(1, (v || 0) / max));

  /* ---- modern gauge ---- */
  const M = { from: -120, to: 120 };
  const modern = {
    dial: true,
    html(t, o) {
      const at = f => M.from + (M.to - M.from) * f;
      const ring = (r, w, cls, i) => `
        <path class="g-track ${cls}" d="${arc(100, 98, r, M.from, M.to)}" stroke-width="${w}"/>
        <path class="g-fill ${cls}" data-fill="${i}" d="${arc(100, 98, r, M.from, M.to)}" stroke-width="${w}" pathLength="100"/>`;
      const two = t.vals.length > 1;
      return `<svg class="g-dial g-modern" viewBox="0 0 200 162" role="img">
        ${two ? ring(84, 11, "c1", 0) + ring(68, 11, "c2", 1) : ring(82, 15, "c1", 0)}
        ${o.red && t.red ? `<path class="g-redline" d="${arc(100, 98, 95, at(o.red / 100), M.to)}" stroke-width="3"/>` : ""}
        ${o.peak && !two ? `<g data-peak><path class="g-peak" d="M100,6V25"/></g>` : ""}
        ${
          two
            ? `<text class="g-pair" x="100" y="94"><tspan class="i1">↓</tspan> <tspan data-t="0"></tspan></text>
               <text class="g-pair" x="100" y="119"><tspan class="i2">↑</tspan> <tspan data-t="1"></tspan></text>
               <text class="g-cap" x="100" y="138" data-unit></text>`
            : `<text class="g-big" x="100" y="112"><tspan data-t="0"></tspan><tspan class="g-u" dx="2" data-unit></tspan></text>`
        }
        <text class="g-end" x="${two ? 32 : 30}" y="158">0</text><text class="g-end" x="${two ? 168 : 170}" y="158" data-max></text>
      </svg>`;
    },
    update(el, t, o) {
      t.vals.forEach((v, i) => {
        const f = frac(v, t.max),
          p = el.querySelector(`[data-fill="${i}"]`);
        p.style.strokeDasharray = `${Math.max(0.01, f * 100)} 200`;
        p.classList.toggle("over", !!(t.red && o.red && i === 0 && f * 100 >= o.red));
        el.querySelector(`[data-t="${i}"]`).textContent = t.short(v);
      });
      const pk = el.querySelector("[data-peak]");
      if (pk)
        pk.style.transform = `translate(100px,98px) rotate(${M.from + (M.to - M.from) * frac(t.peak, t.max)}deg) translate(-100px,-98px)`;
      el.querySelector("[data-unit]").textContent = t.unit;
      el.querySelector("[data-max]").textContent = t.max;
    },
  };

  /* ---- rev counter ---- */
  const R = { from: -135, to: 135 };
  const needle = (cls, i, len, w) =>
    `<g class="g-needle ${cls}" data-needle="${i}"><path d="M${-w},16L${-w / 2.2},${-len}L0,${-len - 4}L${w / 2.2},${-len}L${w},16Z"/></g>`;
  const rev = {
    dial: true,
    html(t, o) {
      const step = stepFor(t.max),
        n = Math.round(t.max / step),
        div = t.max >= 100 ? (t.max > 1000 ? 100 : 10) : 1,
        at = v => R.from + ((R.to - R.from) * v) / t.max;
      let marks = "";
      for (let i = 0; i <= n * 5; i++) {
        const v = (i * step) / 5,
          big = i % 5 === 0,
          hot = t.red && o.red && (v / t.max) * 100 >= o.red,
          [x1, y1] = pol(100, 100, 86, at(v)),
          [x2, y2] = pol(100, 100, big ? 73 : 79, at(v));
        marks += `<line class="g-tick${big ? " big" : ""}${hot ? " hot" : ""}" x1="${n1(x1)}" y1="${n1(y1)}" x2="${n1(x2)}" y2="${n1(y2)}"/>`;
        if (big) {
          const [x, y] = pol(100, 100, 60, at(v));
          marks += `<text class="g-num${hot ? " hot" : ""}" x="${n1(x)}" y="${n1(y + 6)}">${n1(v / div)}</text>`;
        }
      }
      const two = t.vals.length > 1,
        id = `bz-${t.at}-${t.id}`;
      return `<svg class="g-dial g-rev face-${o.face}" viewBox="0 0 200 200" role="img">
        <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="bz1"/><stop offset="0.5" class="bz2"/><stop offset="1" class="bz3"/></linearGradient></defs>
        <circle cx="100" cy="100" r="98" fill="url(#${id})"/><circle class="g-lip" cx="100" cy="100" r="92.5"/><circle class="g-face" cx="100" cy="100" r="91"/>
        ${o.red && t.red ? `<path class="g-redband" d="${arc(100, 100, 82.5, at((o.red * t.max) / 100), R.to)}"/>` : ""}
        ${marks}
        <text class="g-x" x="100" y="72">${div > 1 ? `×${div} ` : ""}${t.unit}</text>
        ${o.peak && !two ? `<g data-peak><path class="g-tell" d="M0,-90L-4.5,-98H4.5Z"/></g>` : ""}
        ${
          two
            ? `<text class="g-read sm" x="100" y="154"><tspan class="i1">↓</tspan> <tspan data-t="0"></tspan></text><text class="g-read sm" x="100" y="174"><tspan class="i2">↑</tspan> <tspan data-t="1"></tspan></text>`
            : `<text class="g-read" x="100" y="164"><tspan data-t="0"></tspan><tspan class="g-ru" dx="1">${t.unit}</tspan></text>`
        }
        <g transform="translate(100 100)">${two ? needle("n2", 1, 58, 3) : ""}${needle("n1", 0, 74, 4.2)}<circle class="g-hub" r="10"/><circle class="g-hub2" r="4"/></g>
      </svg>`;
    },
    update(el, t) {
      const at = v => R.from + (R.to - R.from) * frac(v, t.max);
      t.vals.forEach((v, i) => {
        el.querySelector(`[data-needle="${i}"]`).style.transform = `rotate(${at(v)}deg)`;
        el.querySelector(`[data-t="${i}"]`).textContent = t.short(v);
      });
      const pk = el.querySelector("[data-peak]");
      if (pk) pk.style.transform = `translate(100px,100px) rotate(${at(t.peak)}deg)`;
    },
  };

  /* ---- VU meter: a needle on a wide, short face ---- */
  const V = { from: -47, to: 47 };
  const vu = {
    html(t, o) {
      const step = stepFor(t.max) * (t.max / stepFor(t.max) > 6 ? 2 : 1),
        n = Math.floor(t.max / step),
        at = v => V.from + ((V.to - V.from) * v) / t.max;
      let marks = "";
      for (let i = 0; i <= n * 4; i++) {
        const v = (i * step) / 4,
          big = i % 4 === 0,
          hot = t.red && o.red && (v / t.max) * 100 >= o.red,
          [x1, y1] = pol(100, 128, 88, at(v)),
          [x2, y2] = pol(100, 128, big ? 97 : 93, at(v));
        marks += `<line class="g-tick${big ? " big" : ""}${hot ? " hot" : ""}" x1="${n1(x1)}" y1="${n1(y1)}" x2="${n1(x2)}" y2="${n1(y2)}"/>`;
        if (big) {
          const [x, y] = pol(100, 128, 107, at(v));
          marks += `<text class="g-num${hot ? " hot" : ""}" x="${n1(x)}" y="${n1(y + 4)}">${n1(v)}</text>`;
        }
      }
      const id = `vc-${t.at}-${t.id}`;
      return `<svg class="g-vu face-${o.face}" viewBox="0 0 200 96" role="img">
        <defs><clipPath id="${id}"><rect x="1" y="1" width="198" height="94" rx="8"/></clipPath></defs>
        <rect class="g-face edge" x="1" y="1" width="198" height="94" rx="8"/>
        <path class="g-scale" d="${arc(100, 128, 88, V.from, o.red && t.red ? at((o.red * t.max) / 100) : V.to)}"/>
        ${o.red && t.red ? `<path class="g-redband thin" d="${arc(100, 128, 85.5, at((o.red * t.max) / 100), V.to)}"/>` : ""}
        ${marks}<text class="g-x" x="188" y="87" style="text-anchor:end">${t.unit}</text>
        <g clip-path="url(#${id})"><g transform="translate(100 128)">${t.vals.length > 1 ? needle("n2", 1, 74, 1.4) : ""}${needle("n1", 0, 86, 1.8)}</g><circle class="g-hub" cx="100" cy="103" r="17"/></g>
      </svg>`;
    },
    update(el, t) {
      t.vals.forEach(
        (v, i) =>
          (el.querySelector(`[data-needle="${i}"]`).style.transform =
            `rotate(${V.from + (V.to - V.from) * frac(v, t.max)}deg)`),
      );
    },
  };

  /* ---- level bar ---- */
  const SEG = 20;
  const level = {
    html: (t, o) =>
      `<div class="g-level">${t.vals.map((_, r) => `<div class="g-segs c${r + 1}" data-row="${r}">${Array.from({ length: SEG }, (_, i) => `<i${t.red && o.red && ((i + 1) / SEG) * 100 > o.red ? ' class="hot"' : ""}></i>`).join("")}</div>`).join("")}
       <div class="g-lscale"><span>0</span><span data-half></span><span data-max></span></div></div>`,
    update(el, t, o) {
      t.vals.forEach((v, r) => {
        const on = Math.max(v > 0 ? 1 : 0, Math.round(frac(v, t.max) * SEG)),
          pk = o.peak && r === 0 ? Math.round(frac(t.peak, t.max) * SEG) - 1 : -1;
        [...el.querySelector(`[data-row="${r}"]`).children].forEach((s, i) => {
          s.classList.toggle("on", i < on);
          s.classList.toggle("pk", i === pk && i >= on);
        });
      });
      el.querySelector("[data-half]").textContent = t.max / 2;
      el.querySelector("[data-max]").textContent = `${t.max}${t.unit === "%" ? "%" : ` ${t.unit}`}`;
    },
  };

  /* ---- columns: the last few minutes, each one the average of its stretch ---- */
  const COLS = 24;
  const columns = {
    html: t =>
      `<div class="g-cols${t.vals.length > 1 ? " two" : ""}">${Array.from({ length: COLS }, () => `<span>${t.vals.map((_, r) => `<i class="c${r + 1}"></i>`).join("")}</span>`).join("")}</div>`,
    update(el, t) {
      const box = el.querySelector(".g-cols").children,
        end = t.times.at(-1) ?? 0,
        from = end - SPARK_WINDOW,
        room = t.hist.length > 1 ? 50 : 100;
      t.hist.forEach((h, r) => {
        const sum = Array(COLS).fill(0),
          n = Array(COLS).fill(0);
        h.forEach((v, i) => {
          const c = Math.min(COLS - 1, Math.floor(((t.times[i] - from) / SPARK_WINDOW) * COLS));
          if (v == null || c < 0) return;
          sum[c] += v;
          n[c]++;
        });
        for (let c = 0; c < COLS; c++)
          box[c].children[r].style.height = n[c] ? `${Math.max(2, frac(sum[c] / n[c], t.max) * room)}%` : "0";
      });
    },
  };
  const nothing = { html: () => "", update() {} };
  const styles = { line: nothing, columns, level, modern, rev, vu, number: nothing };

  /* ---- what a tile shows, from the latest readings ---- */
  const kept = {}; // the scales in use, so they don't jump about
  // Up as soon as it's needed; down only once the readings would sit in the bottom third
  function scale(key, high, least) {
    const need = SCALES.find(s => s >= Math.max(high * 1.08, least)) || Math.ceil(high / 10000) * 10000;
    if (!kept[key] || need > kept[key] || high < kept[key] * 0.3) kept[key] = need;
    return kept[key];
  }
  const whole = v => (v == null ? "–" : `${Math.round(v)}`),
    fine = v => (v == null ? "–" : v >= 10 || v < 0.05 ? `${Math.round(v)}` : v.toFixed(1)),
    mean = l => (l.length ? l.reduce((a, b) => a + b, 0) / l.length : null);
  function reading(id) {
    const h = S.hist,
      s = S.sys || {},
      of = pick => h.map(x => pick(x) ?? null);
    let vals,
      hist,
      unit = "%",
      max = 100,
      short = whole;
    if (id === "cpu") {
      vals = [s.cpu?.percent];
      hist = [of(x => x.cpu)];
    } else if (id === "mem") {
      vals = [s.memory?.percent];
      hist = [of(x => x.mem)];
    } else if (id === "gpu") {
      vals = [mean((s.gpu?.items || []).map(g => g.util).filter(v => v != null))];
      hist = [of(x => mean((x.gpu || []).filter(v => v != null)))];
    } else if (id === "storage") {
      vals = [S.biggest?.pct];
      hist = [[]];
    } else if (id === "power") {
      unit = "W";
      vals = [s.power?.available ? s.power.total : null];
      hist = [of(x => x.pw)];
      max = scale("power", Math.max(vals[0] || 0, ...hist[0]), 50);
    } else {
      // in Mb/s, or Gb/s once it's that fast
      const m = v => (v == null ? null : (v * 8) / 1e6);
      vals = [m(s.network?.rx_rate), m(s.network?.tx_rate)];
      hist = [of(x => m(x.rx)), of(x => m(x.tx))];
      unit = "Mb/s";
      max = scale("net", Math.max(...vals.map(v => v || 0), ...hist.flat()), 10);
      short = fine;
      if (max > 1000) {
        const g = v => (v == null ? null : v / 1000);
        [vals, hist, max, unit] = [vals.map(g), hist.map(l => l.map(g)), max / 1000, "Gb/s"];
      }
    }
    vals = vals.map(v => v ?? null);
    return {
      id,
      vals,
      hist,
      unit,
      max,
      short,
      times: h.map(x => x.t),
      red: GRAPH_TILES[id].percent,
      peak: Math.max(vals[0] || 0, ...hist[0]),
    };
  }

  /* ---- drawing a tile ---- */
  const look = (id, all = S.graphs?.look) => ({ ...GRAPH_USUAL, ...all?.tiles?.[id] });
  // the style it can really have: storage has no recent history to draw, so it keeps its bar
  const styleOf = (id, l) => (id === "storage" && l.style === "columns" ? "line" : l.style);
  const colour = (id, l = look(id)) => (l.colour === "theme" ? GRAPH_TILES[id].colour : `--map-${l.colour}`);
  const isDial = (id, l = look(id)) => !!styles[styleOf(id, l)].dial;
  // Draws one tile: `el` is a .vital, on the Overview or in the preview in Settings (`at` tells them apart)
  function tile(el, id, l, at) {
    const t = { ...reading(id), at },
      style = styleOf(id, l),
      st = styles[style],
      trend = l.trend && id !== "storage" && !["line", "columns"].includes(style),
      key = JSON.stringify([style, l, t.max, t.unit]);
    if (el._graph !== key) {
      el._graph = key;
      el.classList.toggle("g-own", style !== "line");
      el.classList.toggle("g-trend", trend);
      el.classList.toggle("dial", !!st.dial);
      el.classList.toggle("s-number", style === "number");
      el.style.setProperty("--c1", `var(${colour(id, l)})`);
      el.querySelector(":scope > .g-box")?.remove();
      const html = st.html(t, l);
      if (html) {
        const box = document.createElement("div");
        box.className = "g-box";
        box.innerHTML = html;
        if (st.dial) el.querySelector(".vital-label").after(box);
        else if (trend) el.querySelector("canvas").before(box);
        else el.append(box);
      }
    }
    const box = el.querySelector(":scope > .g-box");
    if (!box) return t;
    st.update(box, t, l);
    box
      .querySelector("svg")
      ?.setAttribute(
        "aria-label",
        t.vals.length > 1
          ? `Download ${t.short(t.vals[0])}, upload ${t.short(t.vals[1])} ${t.unit}`
          : `${t.short(t.vals[0])} ${t.unit}`,
      );
    return t;
  }

  let started = false;
  return {
    look,
    colour,
    isDial,
    styleOf,
    tile,
    // the Overview's own tiles
    paint() {
      if (currentView !== "overview" || !S.sys?.cpu || !S.graphs) return;
      for (const id of Tiles.current()) {
        const el = GRAPH_TILES[id] && $(`#view-overview .vital[data-tile="${id}"]`);
        if (el && !el._sweep) tile(el, id, look(id), "o");
      }
      if (!started) {
        started = true;
        this.sweep();
      }
    },
    // The first time the page opens, needles run up to full and back, like a car's when you turn the key
    sweep() {
      if (document.documentElement.dataset.motion === "off" || matchMedia("(prefers-reduced-motion: reduce)").matches)
        return;
      for (const el of $$("#view-overview .vital")) {
        const needles = $$("[data-needle]", el);
        if (!needles.length) continue;
        el._sweep = true; // new readings wait until it's done
        for (const n of needles) n.style.transform = `rotate(${n.closest(".g-vu") ? V.to : R.to}deg)`;
        setTimeout(() => {
          el._sweep = false;
          this.paint();
        }, 700);
      }
    },
  };
})();

/* ---------- Settings → Graphs ---------- */
// Whole sets to start from: [name, note, the same change for every tile, or one for each]
const GRAPH_SETS = {
  usual: ["Lines", "As LabKeel has always been", {}],
  modern: ["Modern gauges", "Clean arcs, with the number in the middle", { style: "modern" }],
  rev: ["Rev counters", "Classic dials in the theme's colours", { style: "rev" }],
  black: ["Black rev counters", "White numbers and an orange needle", { style: "rev", face: "black" }],
  vu: ["VU meters", "Like the front of an old hi-fi", { style: "vu", face: "cream" }],
  level: ["Level bars", "Segments that light up", { style: "level" }],
  columns: ["Columns", "The last few minutes, as bars", { style: "columns" }],
  number: ["Numbers only", "No graphs at all", { style: "number" }],
};
// A small picture of each style, for the buttons
const GRAPH_THUMBS = (() => {
  const line = (d, c, w = 2.5) => `<path d="${d}" stroke="var(--${c})" stroke-width="${w}"/>`,
    bars = (list, at) => list.map((x, i) => at(x, i)).join("");
  return {
    line: line("M4 34l8-8 7 5 9-15 8 9 8-6 10 7", "cpu") + line("M4 42h50", "rule-2", 1),
    columns: bars(
      [12, 20, 15, 28, 22, 32, 24],
      (h, i) => `<rect x="${5 + i * 7}" y="${42 - h}" width="5" height="${h}" rx="1" fill="var(--cpu)"/>`,
    ),
    level: bars(
      ["cpu", "cpu", "cpu", "cpu", "cpu", "rule-2", "rule-2", "bad"],
      (c, i) => `<rect x="${3 + i * 6.6}" y="16" width="5" height="17" rx="1.5" fill="var(--${c})"/>`,
    ),
    modern: line("M14 39A19 19 0 1 1 44 39", "rule-2", 6) + line("M14 39A19 19 0 0 1 34 9", "cpu", 6),
    rev:
      `<circle cx="29" cy="24" r="21" stroke="var(--rule-2)" stroke-width="3"/>` +
      bars(
        [-135, -90, -45, 0, 45, 90],
        a => `<path d="M29 7v4" stroke="var(--text)" stroke-width="1.8" transform="rotate(${a} 29 24)"/>`,
      ) +
      line("M41 36l3 3M44 30l3 2", "bad") +
      line("M29 24 18 13", "cpu", 3) +
      `<circle cx="29" cy="24" r="3.5" fill="var(--text)"/>`,
    vu:
      `<rect x="3" y="8" width="52" height="33" rx="4" stroke="var(--rule-2)" stroke-width="2"/>` +
      line("M11 24A26 26 0 0 1 40 18", "text", 2) +
      line("M42 19l6 4", "bad", 3) +
      line("M29 40 22 21", "cpu"),
    number: `<text x="29" y="33" text-anchor="middle" font-size="26" font-weight="600" fill="var(--text)">42</text>`,
  };
})();
const GraphSettings = {
  draft: null,
  dirty: false, // a change that's still being saved
  toStart: false, // the draft is the starting look: saving forgets your own instead of keeping a copy
  on: "cpu", // the tile being changed, or "*" for all of them
  copy: o => JSON.parse(JSON.stringify(o)),
  shown: () => Tiles.current().filter(id => GRAPH_TILES[id]),
  async show() {
    if (!this.dirty)
      try {
        S.graphs = await api("/api/graphs");
      } catch (e) {
        if (!S.graphs) {
          $("#gs-preview").textContent = e.message;
          return;
        }
      }
    if (!this.dirty) this.draft = this.copy(S.graphs.look);
    if (!S.storage) loadStorage().catch(() => {});
    if (this.on !== "*" && !this.shown().includes(this.on)) this.on = this.shown()[0] || "cpu";
    this.render();
  },
  targets() {
    return this.on === "*" ? Object.keys(GRAPH_TILES) : [this.on];
  },
  change(what, v) {
    for (const id of this.targets()) this.draft.tiles[id][what] = v;
    this.touched();
  },
  touched(toStart = false) {
    this.toStart = toStart;
    this.dirty = true;
    this.render();
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.save(), 400); // several quick choices are one save
  },
  // a new reading: move the needles, leave everything else alone
  refresh() {
    if (this.draft && currentView === "settings" && !$("#gs-preview").closest("[hidden]")) this.preview();
  },
  preview() {
    const box = $("#gs-preview"),
      ids = this.shown(),
      key = ids.join();
    if (box._ids !== key) {
      box._ids = key;
      box.style.setProperty("--tiles", ids.length);
      box.classList.toggle("many", ids.length > 4);
      box.innerHTML = ids.length
        ? ids
            .map(
              id => `<div class="vital click" data-tile="${id}" data-gs="on" data-v="${id}" tabindex="0" role="button" aria-label="Change the ${GRAPH_TILES[id].name} tile">
          <div class="vital-label"><span>${GRAPH_TILES[id].name}</span></div>
          ${id === "net" ? `<div class="netpair mt-8"><div><span class="k key-rx">↓</span><span class="v"></span><span class="u"></span></div><div><span class="k key-tx">↑</span><span class="v"></span><span class="u"></span></div></div>` : `<div class="vital-value"></div>`}
          <div class="vital-sub"></div>
          ${id === "storage" ? `<div class="bar tile-bar"><i></i></div>` : `<canvas aria-hidden="true"></canvas>`}</div>`,
            )
            .join("")
        : `<p class="muted">The Overview has no tiles with a graph just now.</p>`;
    }
    for (const id of ids) {
      const el = $(`.vital[data-tile="${id}"]`, box),
        l = this.draft.tiles[id],
        t = Graphs.tile(el, id, l, "s");
      el.classList.toggle("sel", this.on === "*" || this.on === id);
      if (id === "net")
        $$(".v", el).forEach((v, i) => {
          v.textContent = t.short(t.vals[i]);
          v.nextElementSibling.textContent = t.unit;
        });
      else $(".vital-value", el).innerHTML = `${t.short(t.vals[0])}<small>${t.unit}</small>`;
      if (id === "storage") {
        const bar = $(".tile-bar i", el);
        bar.style.width = `${Math.min(100, t.vals[0] || 0)}%`;
        bar.className = pctClass(t.vals[0] || 0);
      } else {
        const c = hexOf(cssVar(Graphs.colour(id, l)));
        spark(
          $("canvas", el),
          t.hist.map((h, i) => ({ values: h, color: i ? hexOf(cssVar("--tx")) : c, fill: !i })),
          t.unit === "%" ? 100 : null,
          t.times,
        );
      }
    }
  },
  render() {
    const d = this.draft;
    if (!d) return;
    this.preview();
    const at = document.activeElement?.closest?.(
        "#gs-sets [data-gs], #gs-rows [data-gs], #gs-styles [data-gs], #gs-on [data-gs]",
      ),
      key = at && [at.dataset.gs, at.dataset.v];
    const all = this.on === "*",
      ids = this.targets().filter(id => !all || this.shown().includes(id)),
      same = k => {
        const v = ids.map(id => (k === "style" ? Graphs.styleOf(id, d.tiles[id]) : d.tiles[id][k]));
        return v.every(x => x === v[0]) ? v[0] : undefined;
      },
      attrs = (what, v) => `data-gs="${what}" data-v="${v}"`;
    $("#gs-sets").innerHTML = Object.entries(GRAPH_SETS)
      .map(([k, [name, note, look]]) => {
        const want = { ...GRAPH_USUAL, ...look },
          yes = this.shown().every(id => JSON.stringify({ ...GRAPH_USUAL, ...d.tiles[id] }) === JSON.stringify(want));
        return `<button type="button" class="ms-look" role="radio" aria-checked="${yes}" ${attrs("set", k)}>${this.thumb(want.style)}<span>${name}<small>${note}</small></span></button>`;
      })
      .join("");
    $("#gs-on").innerHTML = [...this.shown().map(id => [id, GRAPH_TILES[id].name]), ["*", "All tiles"]]
      .map(
        ([k, n]) =>
          `<button type="button" class="chip ms-chip" role="radio" aria-checked="${k === this.on}" ${attrs("on", k)}>${n}</button>`,
      )
      .join("");
    const style = same("style"),
      bar = this.on === "storage"; // its plain style is a bar, and it has no recent history for columns
    $("#gs-styles").innerHTML = Object.entries(GRAPH_STYLES)
      .filter(([k]) => !(bar && k === "columns"))
      .map(
        ([k, n]) =>
          `<button type="button" role="radio" aria-checked="${style === k}" ${attrs("style", k)}>${this.thumb(k)}<span>${bar && k === "line" ? "Bar" : n}</span></button>`,
      )
      .join("");
    const row = (title, note, control) =>
        `<div class="ap-row"><div><b>${title}</b><small>${note}</small></div>${control}</div>`,
      seg = (what, label, list) =>
        `<div class="seg" role="radiogroup" aria-label="${label}">${list.map(([v, t]) => `<button type="button" role="radio" aria-checked="${same(what) === v}" aria-pressed="${same(what) === v}" ${attrs(what, v)}>${t}</button>`).join("")}</div>`,
      has = (...l) => ids.some(id => l.includes(Graphs.styleOf(id, d.tiles[id]))),
      flip = (what, label) => onOff(label, same(what), attrs(what, !same(what)));
    $("#gs-rows").innerHTML =
      (has("line", "columns", "level", "modern", "rev", "vu")
        ? row(
            "Colour",
            "Green, amber and red aren't offered, because they show health.",
            `<div class="ap-swatches" role="radiogroup" aria-label="Colour">${Object.entries(GRAPH_COLOURS)
              .map(
                ([k, n]) =>
                  `<button type="button" class="ap-sw" role="radio" aria-checked="${same("colour") === k}" ${attrs("colour", k)}><i style="background:var(${k === "theme" ? (all ? "--cpu" : GRAPH_TILES[this.on].colour) : `--map-${k}`})"></i>${n}</button>`,
              )
              .join("")}</div>`,
          )
        : "") +
      (has("rev", "vu")
        ? row(
            "Dial face",
            "Black and cream stay the same in every theme.",
            seg("face", "Dial face", [
              ["theme", "Theme"],
              ["black", "Black"],
              ["cream", "Cream"],
            ]),
          )
        : "") +
      (has("level", "modern", "rev", "vu") && ids.some(id => GRAPH_TILES[id].percent)
        ? row(
            "Red zone",
            "Where the dial turns red. Only how it looks: alerts are separate.",
            seg("red", "Red zone", [
              [70, "70%"],
              [80, "80%"],
              [90, "90%"],
              [95, "95%"],
              [0, "Off"],
            ]),
          )
        : "") +
      (has("level", "modern", "rev") && !bar
        ? row(
            "Mark the highest",
            "A small marker at the highest of the last five minutes.",
            flip("peak", "Mark the highest"),
          )
        : "") +
      (has("level", "modern", "rev", "vu", "number") && !bar
        ? row(
            "Show a line underneath",
            "The last five minutes as a small line, as well.",
            flip("trend", "Show a line underneath"),
          )
        : "");
    $$("#gs-hist button").forEach(b => {
      b.setAttribute("aria-checked", String(b.dataset.v === d.history));
      b.setAttribute("aria-pressed", String(b.dataset.v === d.history));
    });
    const start = JSON.stringify(S.graphs.start);
    $("#gs-reset").disabled = JSON.stringify(d) === start && (!S.graphs.own || this.toStart);
    $("#gs-start").disabled = this.dirty || JSON.stringify(S.graphs.look) === start;
    if (key)
      $$("#view-settings [data-page=graphs] button[data-gs]")
        .find(x => x.dataset.gs === key[0] && (x.dataset.v === key[1] || x.getAttribute("role") === "switch"))
        ?.focus({ preventScroll: true });
  },
  thumb: k =>
    `<svg class="g-thumb" viewBox="0 0 58 48" fill="none" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${GRAPH_THUMBS[k]}</svg>`,
  act(what, v) {
    if (what === "on") {
      this.on = v;
      return this.render();
    }
    if (what === "set") {
      for (const id in GRAPH_TILES) this.draft.tiles[id] = { ...GRAPH_USUAL, ...GRAPH_SETS[v][2] };
      return this.touched();
    }
    if (what === "history") {
      this.draft.history = v;
      return this.touched();
    }
    this.change(what, what === "red" ? Number(v) : ["peak", "trend"].includes(what) ? v === "true" : v);
  },
  // Saves the draft. Anything chosen while it's on its way is kept, and saved next.
  async save() {
    clearTimeout(this.timer);
    if (this.saving || !this.dirty) return;
    const was = { look: this.copy(S.graphs.look), own: S.graphs.own },
      sent = JSON.stringify(this.draft),
      start = this.toStart;
    this.saving = true;
    let ok = true;
    try {
      S.graphs = start
        ? await apiSend("/api/graphs/reset", {}, "POST")
        : await apiSend("/api/graphs", this.draft, "PUT");
      toast("Saved. Your graphs look like this on every device you sign in to", "good", {
        label: "Undo",
        run: () => {
          this.draft = this.copy(was.look);
          this.touched(!was.own);
        },
      });
    } catch (e) {
      ok = false;
      if (e.message !== "Signed out") toast(`Not saved: ${e.message}`, "bad");
    }
    this.saving = false;
    if (ok && JSON.stringify(this.draft) !== sent) return this.save();
    this.dirty = this.toStart = false;
    this.draft = this.copy(S.graphs.look);
    this.render();
  },
};
$$("[data-page=graphs]").forEach(el => {
  if (el.closest("#st-nav")) return;
  const pick = e => e.target.closest("[data-gs]");
  el.addEventListener("click", e => {
    const b = pick(e);
    if (b) GraphSettings.act(b.dataset.gs, b.dataset.v);
  });
  el.addEventListener("keydown", e => {
    const b = pick(e);
    if (!b || b.tagName === "BUTTON" || (e.key !== "Enter" && e.key !== " ")) return;
    e.preventDefault();
    GraphSettings.act(b.dataset.gs, b.dataset.v);
  });
});
$("#gs-reset").addEventListener("click", () => {
  GraphSettings.draft = GraphSettings.copy(S.graphs.start);
  GraphSettings.touched(true);
});
$("#gs-start").addEventListener("click", async e => {
  const b = e.currentTarget;
  b.disabled = true;
  try {
    S.graphs = await apiSend("/api/graphs/start", S.graphs.look, "PUT");
    toast("Saved. People who haven't chosen their own graphs see these", "good");
  } catch (err) {
    if (!err.cancelled && err.message !== "Signed out") toast(err.message, "bad");
  }
  GraphSettings.render();
});
new ResizeObserver(() => GraphSettings.refresh()).observe($("#gs-preview"));
