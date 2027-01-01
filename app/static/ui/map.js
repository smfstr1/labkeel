// LabKeel dashboard — map.js (13 of 23; index.html loads them in order).
// The map on the Servers page: every machine LabKeel knows, how they're connected, and the clusters around them.
// Settings → Servers map changes how it looks (servermap.py keeps that, for everyone who signs in).
"use strict";

// Drawn on a 20 × 20 grid, as lines, so they take the theme's colours
const MAP_SYMBOLS = {
  server: ["Server", "M3.5 3h13v5.5h-13zM3.5 11.5h13V17h-13zM6.5 5.8h.1M6.5 14.2h.1"],
  tower: ["Tower", "M6 2.5h8v15H6zM8.3 5.5h3.4M8.3 8h3.4M10 14h.1"],
  rack: ["Rack", "M3 2.5h14v15H3zM3 7.5h14M3 12.5h14M6 5h.1M6 10h.1M6 15h.1M10 5h4M10 10h4M10 15h4"],
  nas: ["Storage box", "M3 4h14v12H3zM6.5 6.5v7M10 6.5v7M13.5 6.5v7"],
  mini: ["Mini PC", "M3 7.5h14v6H3zM6 10.5h.1M11 10.5h3M5.5 13.5v1.5M14.5 13.5v1.5"],
  board: ["Small board", "M5.5 5.5h9v9h-9zM8 2.5v3M12 2.5v3M8 14.5v3M12 14.5v3M2.5 8h3M2.5 12h3M14.5 8h3M14.5 12h3"],
  pc: ["PC", "M3 4h14v9.5H3zM7 17h6M10 13.5V17"],
  laptop: ["Laptop", "M4.5 4.5h11v8h-11zM2.5 15.5h15"],
  cloud: ["Cloud", "M6 15.5a3.5 3.5 0 0 1-.4-7 4.6 4.6 0 0 1 8.9-.6 3.8 3.8 0 0 1-.5 7.6z"],
  vm: ["Virtual machine", "M10 2.8 16.5 6.4v7.2L10 17.2l-6.5-3.6V6.4zM3.5 6.4 10 10l6.5-3.6M10 10v7.2"],
  media: ["Media", "M2.5 4.5h15v11h-15zM8.3 7.5v5l4.2-2.5z"],
  game: [
    "Games",
    "M6 6h8a3.5 3.5 0 0 1 3.5 4l-.5 3a2 2 0 0 1-3.5 1L12.4 12.5H7.6L6.5 14A2 2 0 0 1 3 13l-.5-3A3.5 3.5 0 0 1 6 6zM6.5 8v2.5M5.25 9.25h2.5M13.5 9.2h.1",
  ],
  camera: ["Camera", "M3 5.5h14l-1.5 4.5h-11zM10 10v3.5M6.5 17h7M10 13.5a3 3 0 0 1 3 3.5M10 13.5a3 3 0 0 0-3 3.5"],
  home: ["Home", "M3 9.5 10 3.5l7 6M5 8v8.5h10V8M8.5 16.5V12h3v4.5"],
};
// Things LabKeel doesn't check, drawn only to show how it all connects
const MAP_EXTRAS = {
  internet: [
    "Internet",
    "M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15M2.5 10h15M10 2.5c2.6 2.4 2.6 12.6 0 15M10 2.5c-2.6 2.4-2.6 12.6 0 15",
  ],
  router: ["Router", "M3 11h14v5.5H3zM6 13.8h.1M9 13.8h.1M13.5 11V5M6.5 11V8"],
  switch: ["Network switch", "M2.5 7h15v6h-15zM5.5 10h.1M8.5 10h.1M11.5 10h.1M14.5 10h.1"],
  ups: ["Battery backup", "M5 3h10v14H5zM10.8 5.5 8 10.2h4L9.2 14.5"],
};
// No green, amber or red: those only ever mean a machine's health
const MAP_COLOURS = {
  blue: "Blue",
  teal: "Teal",
  purple: "Purple",
  pink: "Pink",
  grey: "Grey",
};
const MAP_LOOKS = {
  simple: [
    "Simple",
    "Processor and memory",
    { figures: ["cpu", "memory"], style: "text", size: "m", lines: "curved", areas: "filled", extras: [] },
    "M4 10h6M10 10c4 0 4-5 8-5M10 10c4 0 4 5 8 5",
  ],
  names: [
    "Names only",
    "Just names and health",
    { figures: [], style: "text", size: "s", lines: "straight", areas: "outline", extras: [] },
    "M3 10h16M8 5h6M8 15h6",
  ],
  dials: [
    "Dials",
    "Gauges to read from afar",
    { figures: ["cpu", "memory", "storage"], style: "dials", size: "m", lines: "curved", areas: "filled", extras: [] },
    "M10 4a6 6 0 1 0 6 6M10 10l3-3",
  ],
  detailed: [
    "Detailed",
    "Every figure, with bars",
    {
      figures: ["cpu", "memory", "storage", "power", "containers"],
      style: "bars",
      size: "l",
      lines: "curved",
      areas: "filled",
      extras: [],
    },
    "M3 5h9M3 10h14M3 15h6",
  ],
  network: [
    "Whole network",
    "With the internet and router",
    {
      figures: ["cpu", "containers"],
      style: "text",
      size: "m",
      lines: "curved",
      areas: "outline",
      extras: ["internet", "router"],
    },
    "M10 3v5M10 8 4 15M10 8l6 7M10 8v7",
  ],
};
// [name in Settings, short name for a dial, how it's written, and its percentage if it has one]
const MAP_FIGURES = {
  cpu: ["CPU", "CPU", m => pct(m.cpu), m => m.cpu],
  memory: ["Memory", "Mem", m => pct(m.memory), m => m.memory],
  storage: ["Storage", "Disk", m => pct(m.disk), m => m.disk],
  power: ["Power", "Power", m => (m.power == null ? "–" : `${Math.round(m.power)} W`), null],
  containers: ["Containers", "Ctrs", m => (m.running == null ? "–" : String(m.running)), null],
};
// The map is drawn at one size and then scaled to fit, so the Servers page and the preview in Settings always match
const MAP_WIDE = 1240, // how wide the computer's arrangement is drawn
  MAP_SMALL = 360, // and the phone's, with smaller cards
  MAP_NARROW = 560, // with less room than this, the phone's map is used
  MAP_LEAST = 0.85, // never scaled smaller than this on the Servers page: the writing would be too small
  MAP_MOST = 1.3;
const MAP_USUAL = {
  look: "simple",
  ...MAP_LOOKS.simple[2],
  symbols: {},
  colours: {},
  hidden: [],
  wide: {},
  small: {},
};
const mapSvg = (d, size = 18) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;

S.map = null;

const ServerMap = {
  /* ---------- what's on it ---------- */
  // Every machine once: LabKeel's own list, plus any that are only in the Swarm (matched by name, as the server does)
  model() {
    const d = S.servers,
      cl = S.clusters?.clusters || [];
    if (!d) return null;
    const nodes = [{ ...d.this, id: "this", own: true }, ...(d.servers || [])].map(s => ({
      ...s,
      in: [],
      agent: !s.own,
    }));
    const byId = new Map(nodes.map(n => [n.id, n])),
      byName = new Map(nodes.map(n => [(n.name || "").toLowerCase(), n]));
    const clusters = cl.map((c, i) => {
      const ids = [];
      for (const n of c.nodes || []) {
        let m = c.kind === "group" ? byId.get(n.id) : n.this ? byId.get("this") : byName.get(n.name.toLowerCase());
        if (!m && c.kind === "swarm") {
          m = {
            id: `node:${n.id}`,
            name: n.name,
            in: [],
            state: n.state === "ready" ? "online" : "offline",
            nodeOnly: true,
          };
          m.last_seen = n.since;
          nodes.push(m);
        }
        if (!m) continue;
        if (c.kind === "swarm") m.node = n;
        m.in.push(c.id);
        ids.push(m.id);
      }
      return { id: c.id, name: c.name, kind: c.kind, status: c.status, note: c.note, quorum: c.quorum, ids, i };
    });
    for (const n of nodes) {
      const downInSwarm = n.node && n.node.state !== "ready";
      n.off = n.state === "offline";
      n.level = n.off ? "bad" : n.problems || downInSwarm ? "warn" : "";
      n.since = n.off && n.last_seen ? `since ${this.when(n.last_seen)}` : "";
      if (n.off) n.why = `Offline${n.since && ` ${n.since}`}`;
      else if (n.state === "waiting") n.why = "Waiting for its first report";
      else if (n.problems) n.why = clPlural(n.problems, "problem");
      else if (downInSwarm) n.why = "Its Docker isn't answering the Swarm";
    }
    return { nodes, clusters };
  },
  when(t) {
    const same = new Date(t * 1000).toDateString() === new Date().toDateString();
    return same ? fmtClock(t) : fmtDate(t);
  },
  symbol(cfg, n) {
    const chosen = cfg.symbols[n.id];
    if (MAP_SYMBOLS[chosen]) return chosen;
    const t = `${n.name} ${n.os || ""} ${n.cpu_model || ""}`.toLowerCase();
    if (n.own) return "server";
    if (/raspberry|raspbian|\bpi\d?\b|cortex-a/.test(t)) return "board";
    if (/\bnas\b|truenas|synology|unraid|openmediavault/.test(t) || n.pools?.length) return "nas";
    if (/laptop|thinkpad|macbook/.test(t)) return "laptop";
    return /mini|nuc/.test(t) ? "mini" : "server";
  },
  colour(cfg, c) {
    if (MAP_COLOURS[cfg.colours[c.id]]) return cfg.colours[c.id];
    return c.kind === "swarm" ? "blue" : ["teal", "purple", "pink", "grey"][c.i % 4];
  },
  shown(cfg, model) {
    const hide = new Set(cfg.hidden);
    return model.nodes.filter(n => n.own || n.level || !hide.has(n.id)); // a problem is never hidden
  },

  /* ---------- where everything goes ---------- */
  // Sizes for a map drawn W wide. Places are kept as [share of the width, rows down].
  sizes(cfg, W, most = 999) {
    const gap = 44,
      w = Math.round(Math.min({ s: 158, m: 204, l: 250 }[cfg.size], W / 3 - gap, most)),
      { dialled, plain } = this.split(cfg),
      long = plain.filter(f => f === "storage" || f === "containers").length,
      // side by side, unless long names would end up in both columns
      two = w >= 204 && !(w < 235 && long && (long > 1 || plain.some(f => f === "memory" || f === "power")));
    const figs = cfg.figures;
    let fh = 0;
    if (figs.length)
      fh =
        cfg.style === "bars"
          ? figs.length * 24 + 2
          : (dialled.length ? 70 : 0) + (plain.length ? Math.ceil(plain.length / (two ? 2 : 1)) * 21 + 4 : 0);
    const tiny = cfg.size === "s" && !figs.length,
      h = tiny ? 46 : 54 + Math.max(fh, 30);
    return {
      W,
      w,
      h,
      eh: tiny ? 46 : 68,
      step: h + 84,
      cols: Math.max(3, Math.floor(W / (w + gap))),
      two,
      dialled,
      plain,
      tiny,
      // how far the cards keep from the edge, the narrowest they get, and the outlines' room round them
      edge: w / 2 + 26,
      least: 150,
      gap: -2,
      pad: 12,
      rise: 8,
      head: 34,
      top: 54,
    };
  },
  // The same for a phone: smaller cards, with less round them, so two or three fit side by side
  narrow(cfg, W, most = 999) {
    const w = Math.round(Math.min({ s: 110, m: 132, l: 158 }[cfg.size], most)),
      { dialled, plain } = this.split(cfg),
      row = Math.max(2, Math.floor((w - 20) / 37)), // dials side by side
      tiny = cfg.size === "s" && !cfg.figures.length;
    const fh =
      cfg.style === "bars"
        ? cfg.figures.reduce((t, f) => t + (MAP_FIGURES[f][3] ? 28 : 19), 0)
        : Math.ceil(dialled.length / row) * 56 + plain.length * 19;
    const h = tiny ? 40 : 40 + Math.max(fh, 36);
    return {
      small: true,
      W,
      w,
      h,
      eh: 38,
      step: h + 56,
      cols: Math.max(2, Math.floor(W / 118)),
      two: false,
      dialled,
      plain,
      tiny,
      edge: w / 2 + 9,
      least: 88,
      gap: 14,
      pad: 7,
      rise: 5,
      head: 26,
      top: 40,
    };
  },
  // which figures are dials, and which are written out
  split(cfg) {
    const dialled = cfg.style === "dials" ? cfg.figures.filter(f => MAP_FIGURES[f][3]) : [];
    return { dialled, plain: cfg.figures.filter(f => !dialled.includes(f)) };
  },
  // LabKeel's own arrangement. Machines in the same clusters sit together, and clusters that share machines sit side
  // by side (or one above the other when there isn't the width), so each cluster's outline holds only its own.
  order(z, nodes, clusters, extras) {
    const pos = {},
      has = x => extras.includes(x),
      left = new Set(clusters.filter(c => c.ids.some(id => nodes.some(n => n.id === id))));
    const share = (a, b) => a.ids.filter(id => b.ids.includes(id)).length;
    const blocks = [];
    while (left.size) {
      // one chain of clusters that share machines, starting from an end of it
      const near = c => [...left].filter(o => o !== c && share(c, o));
      const all = new Set([[...left][0]]);
      for (const c of all) near(c).forEach(o => all.add(o));
      const chain = [[...all].sort((a, b) => near(a).length - near(b).length || a.i - b.i)[0]];
      while (chain.length < all.size) {
        const rest = [...all].filter(c => !chain.includes(c));
        chain.push(rest.sort((a, b) => share(b, chain.at(-1)) - share(a, chain.at(-1)))[0]);
      }
      chain.forEach(c => left.delete(c));
      const sets = new Map();
      for (const n of nodes) {
        const at = chain.map((c, i) => (c.ids.includes(n.id) ? i : -1)).filter(i => i >= 0);
        if (!at.length) continue;
        const k = at.join();
        if (!sets.has(k)) sets.set(k, { at: at[0] + at.at(-1), ids: [] });
        sets.get(k).ids.push(n.id);
      }
      blocks.push({ sets: [...sets.values()].sort((a, b) => a.at - b.at).map(s => s.ids) });
    }
    const alone = nodes.filter(n => !clusters.some(c => c.ids.includes(n.id))).map(n => n.id);
    // each block as columns of machines if it fits across, otherwise as rows
    for (const b of blocks) {
      const wide = r => b.sets.reduce((t, s) => t + Math.ceil(s.length / r), 0);
      const r = [2, 3, 4].find(x => wide(x) <= z.cols);
      b.cells = [];
      if (r) {
        b.h = Math.max(...b.sets.map(s => Math.ceil(s.length / Math.ceil(s.length / r))));
        let col = 0;
        for (const s of b.sets) {
          const cols = Math.ceil(s.length / r),
            tall = Math.ceil(s.length / cols);
          s.forEach((id, i) => {
            const c = Math.floor(i / tall),
              n = Math.min(tall, s.length - c * tall);
            b.cells.push([id, col + c, (b.h - n) / 2 + (i % tall)]);
          });
          col += cols;
        }
        b.w = col;
      } else {
        let row = 0;
        for (const s of b.sets) {
          s.forEach((id, i) => {
            const y = Math.floor(i / z.cols),
              n = Math.min(z.cols, s.length - y * z.cols);
            b.cells.push([id, (z.cols - n) / 2 + (i % z.cols), row + y]);
          });
          row += Math.ceil(s.length / z.cols);
        }
        b.w = z.cols;
        b.h = row;
      }
    }
    for (let i = 0; i < alone.length; i += z.cols) {
      const part = alone.slice(i, i + z.cols);
      blocks.push({ w: part.length, h: 1, cells: part.map((id, x) => [id, x, 0]) });
    }
    // blocks along a line until it's full, then the next line
    const lines = [];
    for (const b of blocks) {
      const l = lines.at(-1);
      if (l && l.w + b.w <= z.cols) {
        l.b.push(b);
        l.w += b.w;
      } else lines.push({ w: b.w, b: [b] });
    }
    let y = 0;
    if (z.small) {
      if (has("internet")) pos.internet = [has("router") ? 0.25 : 0.5, 0];
      if (has("router")) pos.router = [has("internet") ? 0.75 : 0.5, 0];
      y = has("internet") || has("router") ? 1 : 0;
    } else {
      for (const x of ["internet", "router"])
        if (has(x)) {
          pos[x] = [0.5, y];
          y += 0.8;
        }
      if (y) y += 0.15;
    }
    const slots = Math.min(z.cols, Math.max(z.small ? 2 : 3, ...lines.map(l => l.w)));
    for (const l of lines) {
      const tall = Math.max(...l.b.map(b => b.h));
      let x = (slots - l.w) / 2;
      for (const b of l.b) {
        for (const [id, cx, cy] of b.cells) pos[id] = [(x + cx + 0.5) / slots, y + (tall - b.h) / 2 + cy];
        x += b.w;
      }
      y += tall;
    }
    const low = ["switch", "ups"].filter(has);
    low.forEach((x, i) => (pos[x] = [low.length > 1 ? (z.small ? [0.25, 0.75] : [0.35, 0.65])[i] : 0.5, y]));
    return pos;
  },
  rects(z, pos, top) {
    const R = {},
      edge = z.edge;
    for (const [id, [fx, fy]] of Object.entries(pos)) {
      const h = MAP_EXTRAS[id] ? z.eh : z.h,
        cx = Math.min(z.W - edge, Math.max(edge, fx * z.W)),
        cy = top + fy * z.step + z.h / 2;
      R[id] = { cx, cy, x: cx - z.w / 2, y: cy - h / 2, w: z.w, h };
    }
    return R;
  },
  clash: (a, b, room = 0, above = room) =>
    Math.abs(a.cx - b.cx) < (a.w + b.w) / 2 + room && Math.abs(a.cy - b.cy) < (a.h + b.h) / 2 + above,
  // somewhere free for `id`: near the machines it belongs with, otherwise further down
  place(z, pos, id, model) {
    const mates = new Set(model.clusters.filter(c => c.ids.includes(id)).flatMap(c => c.ids));
    const ys = Object.entries(pos)
        .map(([k, p]) => (mates.has(k) ? p[1] : null))
        .filter(v => v != null),
      from = MAP_EXTRAS[id] ? 0.5 : ys.length ? Math.min(...ys) : 0,
      xs = Array.from({ length: z.cols }, (_, i) => (i + 0.5) / z.cols);
    for (let y = from; y < 90; y += 0.5)
      for (const x of xs) {
        const next = { ...pos, [id]: [x, y] },
          R = this.rects(z, next, 0);
        if (Object.keys(R).some(k => k !== id && this.clash(R[k], R[id], 6))) continue;
        const r = R[id],
          out = this.boxes(z, R, model.clusters, Object.keys(R));
        if (out.some(b => b.mixed)) continue;
        // the router and the like belong to no cluster, so never inside an outline
        if (MAP_EXTRAS[id] && out.some(b => r.x < b.x + b.w && r.x + r.w > b.x && r.y < b.y + b.h && r.y + r.h > b.y))
          continue;
        return [x, y];
      }
    return [0.5, Math.min(99, Math.max(0, ...Object.values(pos).map(p => p[1])) + 1)];
  },
  // The outline round each cluster's machines. `mixed`: it would also go round a machine that isn't in it, so the
  // cluster is shown as a tag on its own machines instead of an outline that isn't true.
  boxes(z, R, clusters, ids) {
    const on = c => c.ids.filter(id => R[id] && ids.includes(id));
    return clusters
      .filter(c => on(c).length)
      .map((c, i, all) => {
        // of clusters that share machines, the bigger ones stand a little further out, so no two edges coincide
        const mates = all.filter(o => o !== c && o.ids.some(id => c.ids.includes(id))),
          size = o => on(o).length * 100 - o.i,
          rank = Math.min(2, mates.filter(o => size(o) < size(c)).length),
          l = on(c).map(id => R[id]),
          pad = z.pad + rank * z.rise;
        const edge = z.small ? 5 - rank * 2 : 1,
          x = Math.max(edge, Math.min(...l.map(r => r.x)) - pad),
          y = Math.min(...l.map(r => r.y)) - z.head - rank * z.rise,
          w = Math.min(z.W - edge, Math.max(...l.map(r => r.x + r.w)) + pad) - x,
          h = Math.max(...l.map(r => r.y + r.h)) + pad - y;
        const mixed = ids.some(id => {
          const r = R[id];
          if (c.ids.includes(id) || MAP_EXTRAS[id] || !r) return false;
          return r.x + 8 < x + w && r.x + r.w - 8 > x && r.y + 8 < y + h && r.y + r.h - 8 > y;
        });
        return { c, x, y, w, h, mixed, right: false };
      })
      .map((b, i, all) => {
        // names that would land on each other: one goes to the right-hand end
        b.right = all
          .slice(0, i)
          .some(o => !o.right && Math.abs(o.y - b.y) < z.head - 4 && o.x < b.x + b.w && b.x < o.x + o.w);
        const inner = all.some(o => o !== b && o.x < b.x && o.x + o.w > b.x + 4 && o.x + o.w < b.x + b.w);
        if (inner) b.right = true; // another outline crosses its left end
        return b;
      })
      .map((b, i, all) => {
        // two names on one line: each keeps to its own part of it
        const by = all.filter(
          o => o.right !== b.right && Math.abs(o.y - b.y) < z.head - 4 && o.x < b.x + b.w && b.x < o.x + o.w,
        );
        b.name = Math.min(b.w, ...by.map(o => (b.w > o.w ? b.w - Math.min(o.w, b.w / 2) : Math.min(b.w, o.w / 2))));
        return b;
      });
  },
  // The cards as wide as these places leave room for: [sizes, whether any two still touch]
  trim(size, pos, ids) {
    let z = size(),
      R = this.rects(z, pos, 0);
    const near = room => ids.some((a, i) => ids.slice(i + 1).some(b => this.clash(R[a], R[b], room, -2)));
    while (near(z.gap) && z.w > z.least) {
      z = size(Math.max(z.least, z.w - (z.small ? 2 : 8)));
      R = this.rects(z, pos, 0);
    }
    return [z, near(-2)];
  },
  // The map drawn W wide: saved places where there are some, LabKeel's own order where there aren't.
  // `small`: the phone's. `fixed`: use these places, whatever's saved. `touch`: two machines don't fit side by side.
  layout(cfg, model, W, { fixed, small } = {}) {
    const size = most => (small ? this.narrow(cfg, W, most) : this.sizes(cfg, W, most));
    let z = size();
    const nodes = this.shown(cfg, model),
      saved = fixed || (small ? cfg.small : cfg.wide),
      ids = [...cfg.extras, ...nodes.map(n => n.id)],
      out = model.clusters.some(c => c.ids.length);
    let pos = {},
      touch = false;
    for (const id of ids) if (saved[id]) pos[id] = saved[id];
    let mine = Object.keys(pos).length > 0;
    if (mine) {
      for (const id of ids) if (!pos[id]) pos[id] = this.place(z, pos, id, model);
      // a bigger card size, or less width, and two machines side by side may no longer fit
      [z, touch] = this.trim(size, pos, ids);
      if (touch && !fixed) {
        mine = touch = false;
        z = size();
      }
    }
    if (!mine) {
      pos = (small && this.shrink(cfg, model, size, ids)) || this.order(z, nodes, model.clusters, cfg.extras);
      if (small) [z] = this.trim(size, pos, ids);
    }
    const top = out && cfg.areas !== "off" ? z.top : 8,
      R = this.rects(z, pos, top),
      boxes = cfg.areas === "off" ? [] : this.boxes(z, R, model.clusters, ids);
    const h = Math.max(60, ...Object.values(R).map(r => r.y + r.h), ...boxes.filter(b => !b.mixed).map(b => b.y + b.h));
    return { z, nodes, ids, pos, R, boxes, top, h: h + 6, mine, touch };
  },

  /* ---------- on a phone: the computer's map, smaller ---------- */
  // Everything where it is on the computer, closed up to fit. Nothing if that can't be done truthfully, because an
  // outline would go round a machine that isn't in it: then LabKeel's own order is used.
  shrink(cfg, model, size, ids) {
    const whole = this.layout(cfg, model, MAP_WIDE),
      mixed = boxes => boxes.filter(b => b.mixed).length;
    for (const even of [false, true]) {
      const pos = this.closeUp(whole, size().cols, even),
        [z, touch] = this.trim(size, pos, ids);
      if (touch) continue;
      if (cfg.areas === "off" || mixed(this.boxes(z, this.rects(z, pos, 0), model.clusters, ids)) <= mixed(whole.boxes))
        return pos;
    }
    return null;
  },
  // `even`: every row a whole row apart, rather than keeping ones that are only part of a row apart
  closeUp(L, cols, even) {
    const X = id => L.R[id].cx,
      rows = [];
    for (const id of L.ids.slice().sort((a, b) => L.pos[a][1] - L.pos[b][1])) {
      const y = L.pos[id][1];
      if (rows.length && y - rows.at(-1).y < 0.3) rows.at(-1).ids.push(id);
      else rows.push({ y, ids: [id] });
    }
    const all = L.ids.map(X),
      lo = Math.min(...all),
      span = Math.max(...all) - lo,
      most = Math.max(2, ...rows.map(r => Math.min(cols, r.ids.length))),
      cell = 1 / most,
      pos = {};
    let y = 0;
    rows.forEach((r, i) => {
      if (i) {
        const gap = r.y - rows[i - 1].y,
          drawings = [r, rows[i - 1]].every(x => x.ids.every(id => MAP_EXTRAS[id])); // they're not as tall
        y += drawings ? 0.6 : even || gap > 0.75 ? 1 : gap;
      }
      r.ids.sort((a, b) => X(a) - X(b));
      const n = r.ids.length;
      if (n > cols) {
        // too many to go side by side: on to another row
        const lines = Math.ceil(n / cols),
          each = Math.ceil(n / lines);
        r.ids.forEach((id, k) => {
          const line = Math.floor(k / each),
            on = Math.min(each, n - line * each);
          pos[id] = [((k % each) + 0.5 + (each - on) / 2) / each, y + line];
        });
        y += lines - 1;
        return;
      }
      const at = r.ids.map(id => (span ? cell / 2 + ((X(id) - lo) / span) * (1 - cell) : 0.5));
      for (let k = 1; k < n; k++) at[k] = Math.max(at[k], at[k - 1] + cell);
      for (let k = n - 1; k >= 0; k--) at[k] = Math.min(at[k], 1 - cell / 2 - (n - 1 - k) * cell);
      r.ids.forEach((id, k) => (pos[id] = [at[k], y]));
    });
    return pos;
  },

  /* ---------- fitting it in the room there is ---------- */
  bounds(L) {
    const all = [...Object.values(L.R), ...L.boxes.filter(b => !b.mixed)],
      x = Math.min(...all.map(r => r.x)) - 2,
      y = Math.min(...all.map(r => r.y)) - 2;
    return { x, y, w: Math.max(...all.map(r => r.x + r.w)) + 2 - x, h: L.h - y };
  },
  // For the Servers page. The same drawing as the preview in Settings, without the empty space round it, as big as fits.
  // If it would get too small to read, the gaps between machines close up first, then it's drawn as on a phone.
  // `tall`: the height left on the screen. Anything that fits at full size isn't blown up past the bottom of it.
  fit(cfg, model, room, tall) {
    const wide = room >= MAP_NARROW && this.squeeze(cfg, model, room),
      W = room <= 430 ? Math.min(MAP_SMALL, room / MAP_LEAST) : Math.max(MAP_SMALL, Math.min(620, room / 1.15)),
      L = wide || this.layout(cfg, model, W, { small: true }),
      b = this.bounds(L),
      scale = Math.min(wide ? Math.max(1, Math.min(MAP_MOST, tall / b.h)) : 1.15, room / b.w);
    return { L, scale, dx: (room - b.w * scale) / 2 - b.x * scale, dy: -b.y * scale, h: b.h * scale };
  },
  squeeze(cfg, model, room) {
    const whole = this.layout(cfg, model, MAP_WIDE),
      mixed = L => L.boxes.filter(b => b.mixed).length,
      fits = L => !L.touch && mixed(L) <= mixed(whole) && room / this.bounds(L).w >= MAP_LEAST;
    for (let W = MAP_WIDE; W >= 660; W -= 40) {
      const L = W === MAP_WIDE ? whole : this.layout(cfg, model, W, { fixed: whole.pos });
      if (fits(L)) return L;
    }
    // nobody has arranged it, so LabKeel can put fewer side by side
    if (!whole.mine)
      for (let W = MAP_WIDE - 40; W >= 660; W -= 40) {
        const L = this.layout(cfg, model, W);
        if (fits(L)) return L;
      }
    return null;
  },

  /* ---------- drawing it ---------- */
  links(cfg, L) {
    if (cfg.lines === "off") return "";
    const { R, nodes } = L,
      node = Object.fromEntries(nodes.map(n => [n.id, n])),
      hub = R.router ? "router" : "this";
    const to = id => {
      if (id === "internet") return null;
      if (id === "router") return R.internet ? "internet" : null;
      if (id === "this") return R.router ? "router" : R.internet ? "internet" : null;
      return MAP_EXTRAS[id] ? "this" : hub;
    };
    const f = v => v.toFixed(1),
      cls = id => {
        const n = node[id];
        return !n || n.own || n.state === "waiting" ? "" : n.off ? "bad" : "good";
      };
    return Object.keys(R)
      .map(id => [id, to(id)])
      .filter(([, t]) => t && R[t])
      .map(([id, t]) => {
        const a = R[t],
          b = R[id],
          side = Math.abs(b.cy - a.cy) < (a.h + b.h) / 2 + 24;
        let d;
        if (cfg.lines === "straight") d = `M${f(a.cx)} ${f(a.cy)}L${f(b.cx)} ${f(b.cy)}`;
        else if (side) {
          const g = b.cx > a.cx ? 1 : -1,
            x1 = a.cx + (g * a.w) / 2,
            x2 = b.cx - (g * b.w) / 2,
            c = (x1 + x2) / 2;
          d = `M${f(x1)} ${f(a.cy)}C${f(c)} ${f(a.cy)} ${f(c)} ${f(b.cy)} ${f(x2)} ${f(b.cy)}`;
        } else {
          const g = b.cy > a.cy ? 1 : -1,
            y1 = a.cy + (g * a.h) / 2,
            y2 = b.cy - (g * b.h) / 2,
            c = (y1 + y2) / 2;
          d = `M${f(a.cx)} ${f(y1)}C${f(a.cx)} ${f(c)} ${f(b.cx)} ${f(c)} ${f(b.cx)} ${f(y2)}`;
        }
        return `<path class="${cls(id)}" d="${d}"/>`;
      })
      .join("");
  },
  areas(cfg, L) {
    return L.boxes
      .filter(b => !b.mixed)
      .map(
        b =>
          `<div class="map-area ${cfg.areas}" style="left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px;--c:var(--map-${this.colour(cfg, b.c)})"></div>`,
      )
      .join("");
  },
  labels(cfg, L, edit) {
    return L.boxes
      .filter(b => !b.mixed)
      .map(b => {
        const c = b.c,
          note =
            c.kind === "group" || L.z.small
              ? ""
              : c.quorum
                ? `${c.quorum.up} of ${c.quorum.managers} manager${c.quorum.managers === 1 ? "" : "s"} up`
                : "";
        const inside = `<b>${esc(c.name)}</b>${c.status === "attention" || c.status === "down" ? tri(c.status === "down" ? "bad" : "warn", c.status === "down" ? "Not working" : "Needs attention", L.z.small ? 14 : 16) : ""}${note ? `<span>${note}</span>` : ""}`;
        const name = `class="map-name" style="max-width:${Math.round(b.name)}px"`;
        return `<div class="map-label${b.right ? " right" : ""}" style="left:${b.x}px;top:${b.y}px;width:${b.w}px">${edit ? `<span ${name}>${inside}</span>` : `<a ${name} href="#cluster:${esc(c.id)}">${inside}</a>`}</div>`;
      })
      .join("");
  },
  dial(f, n) {
    const [label, short, text, num] = MAP_FIGURES[f],
      v = Math.max(0, Math.min(100, num(n) || 0));
    return `<span class="map-dial"><svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17"/>${v ? `<circle class="on${this.hot(v)}" cx="20" cy="20" r="17" stroke-dasharray="${(v * 1.068).toFixed(1)} 200" transform="rotate(-90 20 20)"/>` : ""}</svg><b>${text(n)}</b><i aria-label="${label}">${short}</i></span>`;
  },
  hot: v => (v >= 85 ? " hot" : ""),
  figures(cfg, L, n) {
    const z = L.z;
    if (!cfg.figures.length || n.nodeOnly) return "";
    if (cfg.style === "bars")
      return `<span class="map-bars${z.w < 180 ? " tight" : ""}">${cfg.figures
        .map(f => {
          const [label, , text, num] = MAP_FIGURES[f],
            v = num?.(n);
          return `<span${num ? "" : ' class="plain"'}><i>${label}</i>${num ? `<span class="bar"><i class="${this.hot(v)}" style="width:${Math.max(0, Math.min(100, v || 0))}%"></i></span>` : ""}<b>${text(n)}</b></span>`;
        })
        .join("")}</span>`;
    const dials = z.dialled.map(f => this.dial(f, n)).join("");
    const plain = z.plain.map(f => `<span><i>${MAP_FIGURES[f][0]}</i><b>${MAP_FIGURES[f][2](n)}</b></span>`).join("");
    return `${dials ? `<span class="map-dials">${dials}</span>` : ""}${plain ? `<span class="map-figs${z.two ? " two" : ""}">${plain}</span>` : ""}`;
  },
  card(cfg, L, id, edit) {
    const r = L.R[id],
      n = L.nodes.find(x => x.id === id),
      at = `left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px`,
      small = L.z.small,
      symbol = d => (small && r.w < 116 ? "" : mapSvg(d, small ? 16 : 18)), // the name needs the room
      how = edit ? ". Drag it, or use the arrow keys, to move it" : "";
    if (!n) {
      const [name, d] = MAP_EXTRAS[id];
      return `<${edit ? "button type=button" : "div"} class="map-node extra" data-node="${id}" style="${at}"${edit ? ` aria-label="${name}${how}"` : ""}><span class="map-head">${symbol(d)}<b>${name}</b></span>${L.z.tiny || small ? "" : `<span class="map-note">Not checked by LabKeel</span>`}</${edit ? "button" : "div"}>`;
    }
    const tags = L.boxes
      .filter(b => b.mixed && b.c.ids.includes(id))
      .map(b => `<i class="map-tag" style="--c:var(--map-${this.colour(cfg, b.c)})" title="In ${esc(b.c.name)}"></i>`)
      .join("");
    const mark = n.level
        ? tri(n.level, n.why, small ? 15 : 17)
        : `<span class="dot ${n.state === "waiting" ? "" : "good"}"></span>`,
      quiet = n.off || n.state === "waiting" || n.nodeOnly,
      why = !small
        ? esc(n.why || "In the Swarm, no LabKeel agent")
        : n.off
          ? `<b>Offline</b>${esc(n.since.replace(/( \d{4})?,.*/, ""))}`
          : esc(n.why || "Swarm only"),
      note = quiet && !L.z.tiny ? `<span class="map-note">${why}</span>` : "";
    return `<button type="button" class="map-node ${n.level}" data-node="${esc(id)}" style="${at}" aria-label="${esc(n.name)}: ${esc(n.why || "working")}${how}"><span class="map-head">${symbol(MAP_SYMBOLS[this.symbol(cfg, n)][1])}<b>${esc(n.name)}</b>${tags}<span class="map-state">${mark}</span></span>${note || this.figures(cfg, L, n)}</button>`;
  },
  // Draws a layout into `el`, scaled and moved into place. Only touches the page when something changed, and keeps the
  // keyboard's place.
  draw(el, cfg, { L, scale, dx, dy, h }, edit) {
    const at = `width:${L.z.W}px;height:${L.h.toFixed(1)}px;transform:translate(${dx.toFixed(1)}px,${dy.toFixed(1)}px) scale(${scale.toFixed(4)})`,
      html = `<div class="map-in${L.z.small ? " small" : ""}" style="${at}"><div class="map-areas">${this.areas(cfg, L)}</div><svg class="map-lines" aria-hidden="true">${this.links(cfg, L)}</svg><div class="map-labels">${this.labels(cfg, L, edit)}</div>${L.ids.map(id => this.card(cfg, L, id, edit)).join("")}</div>`;
    el.style.height = `${Math.ceil(h)}px`;
    if (el._html !== html) {
      const had = el.contains(document.activeElement) ? document.activeElement.dataset.node : null;
      el.innerHTML = html;
      el._html = html;
      if (had)
        [...el.querySelectorAll("[data-node]")].find(x => x.dataset.node === had)?.focus({ preventScroll: true });
    }
  },

  /* ---------- the Servers page ---------- */
  async load() {
    S.map = await api("/api/map");
  },
  render() {
    const model = this.model();
    this.badge(model);
    if (!model || !S.map) return;
    if (currentView === "settings") MapSettings.refresh();
    if (currentView !== "servers") return;
    const el = $("#map"),
      W = el.clientWidth;
    if (!W) return;
    const view = this.fit(S.map, model, W, innerHeight - el.getBoundingClientRect().top - scrollY - 70),
      L = view.L;
    this.draw(el, S.map, view, false);
    this.banner(model);
    // clusters without an outline on the map are still one tap away
    const drawn = new Set(L.boxes.filter(b => !b.mixed).map(b => b.c.id)),
      rest = model.clusters.filter(c => !drawn.has(c.id));
    $("#map-clusters").innerHTML = rest.length
      ? `<span class="muted">Clusters</span>${rest
          .map(c => {
            const tagged = L.boxes.some(b => b.mixed && b.c === c);
            return `<a class="chip" href="#cluster:${esc(c.id)}">${tagged ? `<i class="map-tag" style="--c:var(--map-${this.colour(S.map, c)})"></i>` : ""}${esc(c.name)}${c.ids.length ? "" : " · empty"}${["attention", "down"].includes(c.status) ? tri(c.status === "down" ? "bad" : "warn", "Needs attention", 15) : ""}</a>`;
          })
          .join("")}`
      : "";
    this.foot(model);
  },
  banner(model) {
    const out = [],
      off = model.nodes.filter(n => n.off),
      row = (cls, title, text, button = "", brief = false) =>
        `<div class="sp-ban ${cls}${brief ? " brief" : ""}">${tri(cls, "", 24)}<div><b>${title}</b>${text ? `<p>${text}</p>` : ""}</div>${button}</div>`;
    // a Swarm that's only in trouble because of these machines: said with them, rather than twice
    const names = new Set(off.map(n => n.name.toLowerCase())),
      same = c =>
        c.status === "attention" &&
        c.nodes.some(n => n.state !== "ready") &&
        c.nodes.every(n => n.state === "ready" || names.has(n.name.toLowerCase())),
      swarm = (S.clusters?.clusters || []).find(c => c.kind === "swarm" && same(c)),
      rest = (swarm?.note || "").replace(/^.*? (is|are) down\.\s*/, "");
    off.forEach((n, i) =>
      out.push(
        row(
          "bad",
          `${esc(n.name)} is offline`,
          [
            n.last_seen ? `Last heard from ${ago(n.last_seen)}.` : "",
            rest && i === off.length - 1 ? `${esc(swarm.name)}: ${esc(rest)}` : "",
          ]
            .filter(Boolean)
            .join(" "),
          `<button class="btn" type="button" data-map-open="${esc(n.id)}">Get it back</button>`,
          true, // on a phone, the rest is in its panel
        ),
      ),
    );
    for (const n of model.nodes)
      if (!n.off && n.problems)
        out.push(
          row(
            "warn",
            `${esc(n.name)} has ${clPlural(n.problems, "problem")}`,
            "",
            `<a class="btn" href="#server:${encodeURIComponent(n.id)}">See what's wrong</a>`,
          ),
        );
    for (const c of model.clusters)
      if (c.kind === "swarm" && c.note && c.status !== "healthy" && c.id !== swarm?.id)
        out.push(
          row(
            c.status === "down" ? "bad" : "warn",
            esc(c.name),
            esc(c.note),
            c.ids.length ? `<a class="btn" href="#cluster:swarm">Open</a>` : "",
          ),
        );
    const sw = S.clusters?.swarm;
    if (sw?.state === "unavailable") out.push(row("warn", "Docker didn't answer", esc(sw.message)));
    this.put("#map-banner", out.join(""));
  },
  foot(model) {
    const d = S.servers,
      up = model.nodes.filter(n => !n.off && !n.nodeOnly),
      sum = k => up.reduce((t, n) => t + (n[k] || 0), 0),
      watts = up.filter(n => n.power != null);
    this.put(
      "#map-sum",
      up.length > 1
        ? [
            `${sum("running")} of ${sum("total")} containers running`,
            `${fmtBytes(sum("storage_used"))} of ${fmtBytes(sum("storage_size"))} used`,
            watts.length
              ? `${Math.round(sum("power"))} W${watts.length < up.length ? ` across the ${watts.length} that measure it` : ""}`
              : "",
          ]
            .filter(Boolean)
            .join(" · ")
        : "",
    );
    const wait = (d.pending || [])
      .map(
        p =>
          `<div class="li"><span class="grow"><b>${esc(p.name)}</b> <span class="faint">waiting to join, code works until ${fmtClock(p.expires)}</span></span><button class="linkbtn admin-only" type="button" data-code-cancel="${esc(p.name)}">Cancel</button></div>`,
      )
      .join("");
    this.put("#map-wait", wait ? `<div class="list">${wait}</div>` : "");
    $("#map-first").hidden = model.nodes.length > 1 || !!wait;
  },
  put(sel, html) {
    const el = $(sel);
    if (el._html === html) return;
    el._html = html;
    el.innerHTML = html;
  },
  badge(model) {
    const el = $("#nav-servers");
    if (!model) return;
    const off = model.nodes.filter(n => n.off).length,
      warn =
        model.nodes.filter(n => !n.off && n.level).length +
        model.clusters.filter(c => c.kind === "swarm" && c.status !== "healthy" && !(off && c.status === "attention"))
          .length;
    // the slim menu and phones show a dot, only when something needs looking at
    el.textContent = off ? `${off} offline` : warn ? `${warn} alert${warn > 1 ? "s" : ""}` : "";
    el.classList.toggle("alert", !!off);
  },

  /* ---------- one machine, in the side panel ---------- */
  open(id) {
    const model = this.model(),
      n = model?.nodes.find(x => x.id === id);
    if (!n) return;
    const line = (k, v, cls = "") =>
        `<div class="li${cls}"><span class="grow">${k}</span><span class="end">${v}</span></div>`,
      cmd = c => `<pre class="code-box">${esc(c)}</pre>`;
    const figs =
      n.off || n.nodeOnly || n.state === "waiting"
        ? ""
        : [
            ["CPU", pct(n.cpu)],
            ["Memory", pct(n.memory)],
            [`Storage${n.disk_mount ? ` (${esc(n.disk_mount)})` : ""}`, pct(n.disk)],
            ["Containers running", `${n.running} of ${n.total}`],
            ["Power", n.power == null ? "Not measured" : `${Math.round(n.power)} W`],
            ["Up for", n.uptime ? fmtDur(n.uptime) : "–"],
          ]
            .map(([k, v], i) => line(k, v, i < 3 ? " as-dial" : ""))
            .join("");
    const clusters = model.clusters
      .filter(c => c.ids.includes(id))
      .map(c =>
        line(
          `<a href="#cluster:${esc(c.id)}"><b>${esc(c.name)}</b></a> <span class="faint">${c.kind === "swarm" ? "Docker Swarm" : "group"}</span>`,
          c.kind === "swarm" && n.node ? clRole(n.node) : "",
        ),
      )
      .join("");
    const swarm = S.clusters?.clusters?.find(c => c.kind === "swarm" && c.note && c.status !== "healthy"),
      note = n.in.includes(swarm?.id) ? `<p class="muted">${esc(swarm.name)}: ${esc(swarm.note)}</p>` : "";
    const steps = !n.off
      ? ""
      : `<h3>Get ${esc(n.name)} back</h3><ol class="map-steps"><li><b>Is it switched on?</b> Check its power and its network cable or Wi-Fi.</li>${
          n.nodeOnly
            ? `<li><b>Is Docker running on it?</b> In a terminal there:${cmd("sudo systemctl restart docker")}</li>`
            : `<li><b>Is its agent running?</b> In a terminal on ${esc(n.name)}, in the folder that holds <span class="mono">labkeel-agent</span>:${cmd("cd labkeel-agent && docker compose -f agent.compose.yml $([ -f agent.local.yml ] && echo -f agent.local.yml) up -d")}</li><li><b>Still not back?</b> The agent's log says why:${cmd("docker logs --tail 20 labkeel-agent")}</li>`
        }</ol><p class="muted">This page updates by itself once it's back.</p>`;
    const srv = n.own ? S.servers?.this : S.servers?.servers?.find(x => x.id === id),
      open = srv ? machineHref(srv) : "",
      details = `#server:${encodeURIComponent(id)}`;
    const actions = n.nodeOnly
      ? `<a class="btn primary" href="#cluster:swarm/nodes">Open its cluster</a>`
      : n.own
        ? `<a class="btn primary" href="${open || "#overview"}">Open the Overview</a>`
        : open && open !== details
          ? `<a class="btn primary" href="${open}">Open ${esc(n.name)}</a><a class="btn" href="${details}">Details</a>`
          : `<a class="btn primary" href="${details}">Open its page</a>`;
    const sub = [n.own ? "This server" : n.nodeOnly ? "In the Swarm only" : "", n.os, n.cpu_model]
      .filter(Boolean)
      .map(esc);
    Drawer.open(
      n.name,
      `<span class="tc-${n.level || (n.state === "waiting" ? "off" : "good")}">${esc(n.why || "Working")}</span>${sub.length ? ` · ${sub.join(" · ")}` : ""}`,
      actions,
      `<div class="map-panel">${steps}${figs ? `<div class="map-dials" aria-hidden="true">${["cpu", "memory", "storage"].map(f => this.dial(f, n)).join("")}</div><div class="list">${figs}</div>` : ""}${clusters ? `<h3>Part of</h3><div class="list">${clusters}</div>${note}` : ""}</div>`,
    );
    $("#drawer-logo").innerHTML = mapSvg(MAP_SYMBOLS[this.symbol(S.map || MAP_USUAL, n)][1], 24);
    $("#drawer").classList.add("sheet"); // on a phone it comes up from the bottom, with the map still in view
  },
};

$("#map").addEventListener("click", e => {
  const b = e.target.closest("button[data-node]");
  if (b) ServerMap.open(b.dataset.node);
});
$("#map-banner").addEventListener("click", e => {
  const b = e.target.closest("[data-map-open]");
  if (b) ServerMap.open(b.dataset.mapOpen);
});
new ResizeObserver(() => ServerMap.render()).observe($("#map").parentElement);

// the + menu: everything that can be added, in one place
const MapAdd = {
  toggle(open = $("#map-add-menu").hidden) {
    if (open) {
      const c = S.clusters,
        swarm = c?.clusters.some(x => x.kind === "swarm"),
        off = swarm && !c.changes ? c.why_not : "",
        item = (what, name, note, why) =>
          `<button type="button" role="menuitem" data-add="${what}"${why ? " disabled" : ""}><span><b>${name}</b><small>${esc(why || note)}</small></span></button>`;
      $("#map-add-menu").innerHTML =
        item("server", "A server…", "A NAS, a Raspberry Pi, another PC") +
        item("group", "A group…", "A name for machines you look after together") +
        (swarm
          ? item("join", "A machine to the Swarm…", "As a worker or a manager", off) +
            item("service", "A Swarm service…", "Runs as copies across machines", off)
          : item("swarm", "Docker Swarm…", "Run services across your machines"));
    }
    $("#map-add-menu").hidden = !open;
    $("#map-add").setAttribute("aria-expanded", String(open));
    if (open) $("#map-add-menu button:not(:disabled)")?.focus();
  },
};
$("#map-add").addEventListener("click", e => {
  e.stopPropagation();
  MapAdd.toggle();
});
$("#map-add-menu").addEventListener("click", e => {
  const b = e.target.closest("[data-add]");
  if (!b) return;
  MapAdd.toggle(false);
  const what = b.dataset.add;
  if (what === "server") AddServer.open();
  if (what === "group" || what === "swarm") clNew(what);
  if (what === "join") clJoin();
  if (what === "service") clAddService();
});
document.addEventListener("click", e => {
  if (!$("#map-add-menu").hidden && !e.target.closest("#map-add-menu")) MapAdd.toggle(false);
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !$("#map-add-menu").hidden) {
    MapAdd.toggle(false);
    $("#map-add").focus();
  }
});

/* ---------- Settings → Servers map ---------- */
const MapSettings = {
  draft: null,
  dirty: false,
  phone: null, // which arrangement the preview shows
  open: null, // the machine whose symbols are open
  drag: null,
  copy: o => JSON.parse(JSON.stringify(o)),
  async show() {
    if (this.phone == null) this.phone = innerWidth <= 820;
    if (!S.map || !this.dirty)
      try {
        await ServerMap.load();
        if (!S.servers) await loadServers();
        if (!S.clusters) await loadClusters();
      } catch (e) {
        $("#ms-preview").textContent = e.message;
        return;
      }
    if (!this.dirty) this.draft = this.copy(S.map);
    this.render();
  },
  set(change, own = true) {
    Object.assign(this.draft, change);
    if (own) this.draft.look = "own";
    this.touched();
    this.render();
  },
  // saves by itself, a moment after the last change (an arrow key can move a machine several times a second)
  touched() {
    this.dirty = true;
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.save(), 600);
  },
  refresh() {
    if (!this.draft || this.drag || $("#ms-frame").closest("[hidden]")) return;
    const model = ServerMap.model();
    if (model) this.preview(model);
  },
  // what the Servers page shows, with the empty space round it to move things into
  preview(model) {
    const room = $("#ms-frame").clientWidth - 2;
    if (room < 100) return;
    const L = ServerMap.layout(this.draft, model, this.phone ? MAP_SMALL : MAP_WIDE, { small: this.phone }),
      scale = this.phone ? Math.min(1, room / MAP_SMALL) : Math.max(0.55, Math.min(1, room / MAP_WIDE)),
      el = $("#ms-preview");
    el.style.width = `${Math.floor(L.z.W * scale)}px`;
    ServerMap.draw(el, this.draft, { L, scale, dx: 0, dy: 0, h: (L.h + 70) * scale }, true);
    this.L = L;
    this.scale = scale;
  },
  chips(name, list, on, multi) {
    return `<div class="ms-chips" role="${multi ? "group" : "radiogroup"}">${list
      .map(([v, t, d]) => {
        const yes = multi ? on.includes(v) : on === v;
        return `<button type="button" class="chip ms-chip" ${multi ? `aria-pressed="${yes}"` : `role="radio" aria-checked="${yes}"`} data-ms="${name}" data-v="${v}">${d ? mapSvg(d, 20) : ""}${t}</button>`;
      })
      .join("")}</div>`;
  },
  render() {
    const model = ServerMap.model(),
      d = this.draft;
    if (!model || !d) return;
    this.preview(model);
    const at = document.activeElement?.closest?.("[data-ms]"),
      key = at && [at.dataset.ms, at.dataset.v, at.dataset.id];
    $$("#ms-device button").forEach(b =>
      b.setAttribute("aria-pressed", String((b.dataset.v === "phone") === this.phone)),
    );
    $("#ms-tidy").textContent = this.phone ? "Match the computer's map" : "Tidy up the arrangement";
    $("#ms-tidy").disabled = !Object.keys(d[this.phone ? "small" : "wide"]).length;
    $("#ms-looks").innerHTML = Object.entries(MAP_LOOKS)
      .map(
        ([k, [name, note, , p]]) =>
          `<button type="button" class="ms-look" role="radio" aria-checked="${d.look === k}" data-ms="look" data-v="${k}">${mapSvg(p, 26)}<span>${name}<small>${note}</small></span></button>`,
      )
      .join("");
    const row = (title, note, control) =>
        `<div class="ap-row"><div><b>${title}</b><small>${note}</small></div>${control}</div>`,
      seg = (k, list) =>
        `<div class="seg" role="radiogroup">${list.map(([v, t]) => `<button type="button" role="radio" aria-checked="${d[k] === v}" aria-pressed="${d[k] === v}" data-ms="${k}" data-v="${v}">${t}</button>`).join("")}</div>`;
    $("#ms-rows").innerHTML =
      row(
        "On each machine",
        "The figures its card shows.",
        this.chips(
          "figures",
          Object.entries(MAP_FIGURES).map(([k, f]) => [k, f[0]]),
          d.figures,
          true,
        ),
      ) +
      row(
        "Shown as",
        "Power and containers are always text.",
        seg("style", [
          ["text", "Text"],
          ["bars", "Bars"],
          ["dials", "Dials"],
        ]),
      ) +
      row(
        "Card size",
        "Smaller cards leave room for more.",
        seg("size", [
          ["s", "Small"],
          ["m", "Medium"],
          ["l", "Large"],
        ]),
      ) +
      row(
        "Lines",
        "How machines are joined up.",
        seg("lines", [
          ["curved", "Curved"],
          ["straight", "Straight"],
          ["off", "Off"],
        ]),
      ) +
      row(
        "Clusters",
        "The outline round each one.",
        seg("areas", [
          ["filled", "Filled"],
          ["outline", "Outline"],
          ["off", "Off"],
        ]),
      ) +
      row(
        "Also on the map",
        "Only drawings, to show how it connects. LabKeel doesn't check them.",
        this.chips(
          "extras",
          Object.entries(MAP_EXTRAS).map(([k, x]) => [k, ...x]),
          d.extras,
          true,
        ),
      );
    $("#ms-machines").innerHTML = model.nodes
      .map(n => {
        const sym = ServerMap.symbol(d, n),
          open = this.open === n.id,
          hid = d.hidden.includes(n.id);
        return `<li class="ms-row"><button type="button" class="ms-sym" data-ms="open" data-id="${esc(n.id)}" aria-expanded="${open}">${mapSvg(MAP_SYMBOLS[sym][1], 22)}<span><b>${esc(n.name)}</b><small>${MAP_SYMBOLS[sym][0]}</small></span><span class="ms-change">${open ? "Done" : "Change symbol"}</span></button>
          <label class="switch s-sw"><span class="s-on">${hid ? "Hidden" : "Shown"}</span><input type="checkbox" role="switch" aria-label="Show ${esc(n.name)} on the map" data-ms="show" data-id="${esc(n.id)}"${hid ? "" : " checked"}${n.own ? " disabled" : ""}><span class="switch-ui" aria-hidden="true"></span></label>
          ${
            open
              ? `<div class="ms-syms" role="radiogroup" aria-label="Symbol for ${esc(n.name)}">${Object.entries(
                  MAP_SYMBOLS,
                )
                  .map(
                    ([k, [t, p]]) =>
                      `<button type="button" role="radio" aria-checked="${k === sym}" data-ms="symbol" data-id="${esc(n.id)}" data-v="${k}">${mapSvg(p, 26)}<span>${t}</span></button>`,
                  )
                  .join("")}</div>`
              : ""
          }</li>`;
      })
      .join("");
    $("#ms-clusters-wrap").classList.toggle("hidden", !model.clusters.length);
    $("#ms-clusters").innerHTML = model.clusters
      .map(c => {
        const now = ServerMap.colour(d, c);
        return row(
          esc(c.name),
          c.kind === "swarm" ? "Docker Swarm" : "Group",
          `<div class="ap-swatches" role="radiogroup" aria-label="Colour for ${esc(c.name)}">${Object.entries(
            MAP_COLOURS,
          )
            .map(
              ([k, t]) =>
                `<button type="button" class="ap-sw" role="radio" aria-checked="${k === now}" data-ms="colour" data-id="${esc(c.id)}" data-v="${k}"><i style="background:var(--map-${k})"></i>${t}</button>`,
            )
            .join("")}</div>`,
        );
      })
      .join("");
    if (key)
      $$("[data-ms]")
        .find(x => x.dataset.ms === key[0] && x.dataset.v === key[1] && x.dataset.id === key[2])
        ?.focus({ preventScroll: true });
  },
  act(what, v, id) {
    const d = this.draft,
      flip = (list, x) => (list.includes(x) ? list.filter(y => y !== x) : [...list, x]);
    if (what === "look") {
      const next = MAP_LOOKS[v][2],
        moved = Object.keys({ ...d.wide, ...d.small }).length,
        same = next.extras.join() === d.extras.join();
      if (!same && moved) toast("This look shows different things, so the machines went back in LabKeel's order");
      return this.set({ look: v, ...this.copy(next), ...(same ? {} : { wide: {}, small: {} }) }, false);
    }
    if (what === "figures")
      return this.set({ figures: Object.keys(MAP_FIGURES).filter(f => flip(d.figures, v).includes(f)) });
    if (what === "extras") {
      const extras = Object.keys(MAP_EXTRAS).filter(x => flip(d.extras, v).includes(x));
      delete d.wide[v];
      delete d.small[v];
      return this.set({ extras });
    }
    if (["style", "size", "lines", "areas"].includes(what)) return this.set({ [what]: v });
    if (what === "open") {
      this.open = this.open === id ? null : id;
      return this.render();
    }
    if (what === "symbol") return this.set({ symbols: { ...d.symbols, [id]: v } }, false);
    if (what === "colour") return this.set({ colours: { ...d.colours, [id]: v } }, false);
    if (what === "show") return this.set({ hidden: flip(d.hidden, id) }, false);
  },
  // Saves the draft. Anything changed while it's on its way is kept, and saved next.
  async save() {
    clearTimeout(this.timer);
    if (this.saving || !this.dirty) return;
    if (this.drag?.on) return this.touched(); // mid-drag: once it's put down
    const was = this.copy(S.map),
      sent = JSON.stringify(this.draft);
    this.saving = true;
    let ok = true;
    try {
      S.map = await apiSend("/api/map", this.draft, "PUT");
      toast("Saved. Everyone who signs in sees this map", "good", {
        label: "Undo",
        run: () => {
          this.draft = this.copy(was);
          this.touched();
          this.render();
        },
      });
    } catch (e) {
      ok = false;
      if (e.message !== "Signed out") toast(`Not saved: ${e.message}`, "bad");
    }
    this.saving = false;
    if (ok && JSON.stringify(this.draft) !== sent) return this.save();
    this.dirty = false;
    if (this.drag) return; // the next machine is already on the move: its own save follows
    this.draft = this.copy(S.map);
    this.render();
  },

  /* moving things: by dragging, or with the arrow keys */
  // With a finger, a machine is picked up by holding it for a moment, so the page still scrolls
  begin(e, id) {
    const r = this.L.R[id],
      touch = e.pointerType === "touch";
    this.drag = { id, x: e.clientX, y: e.clientY, cx: r.cx, cy: r.cy, was: this.L.pos, on: false, touch, held: !touch };
    if (touch) this.holding = setTimeout(() => this.hold(), 300);
  },
  hold() {
    this.drag.held = true;
    navigator.vibrate?.(15);
    $$("#ms-preview [data-node]")
      .find(x => x.dataset.node === this.drag.id)
      ?.classList.add("moving");
  },
  to(x, y) {
    const { z, top } = this.L;
    // to a fine grid, so it's easy to line things up
    const fx = Math.round(Math.max(0, Math.min(1, x / z.W)) * 40) / 40,
      fy = Math.round(Math.max(0, Math.min(99, (y - top - z.h / 2) / z.step)) * 8) / 8;
    return [fx, fy];
  },
  // while it moves: the card, the lines and the outlines follow the pointer
  follow(e) {
    const g = this.drag;
    if (!g) return;
    if (!g.on && Math.hypot(e.clientX - g.x, e.clientY - g.y) < (g.held ? 5 : 8)) return;
    if (!g.held) return this.letGo(); // moved before it was picked up: that's a scroll
    const dx = (e.clientX - g.x) / this.scale,
      dy = (e.clientY - g.y) / this.scale;
    g.on = true;
    const L = this.L,
      el = $("#ms-preview"),
      card = [...el.querySelectorAll("[data-node]")].find(x => x.dataset.node === g.id);
    g.at = this.to(g.cx + dx, g.cy + dy);
    L.pos = { ...g.was, [g.id]: g.at };
    L.R = ServerMap.rects(L.z, L.pos, L.top);
    if (this.draft.areas !== "off") L.boxes = ServerMap.boxes(L.z, L.R, ServerMap.model().clusters, L.ids);
    this.redraw(el, L);
    if (card) {
      card.classList.add("moving");
      card.style.left = `${L.R[g.id].x}px`;
      card.style.top = `${L.R[g.id].y}px`;
    }
    el.style.height = `${Math.max(el.offsetHeight, (L.R[g.id].y + L.z.h + 60) * this.scale)}px`;
  },
  redraw(el, L) {
    $(".map-areas", el).innerHTML = ServerMap.areas(this.draft, L);
    $(".map-lines", el).innerHTML = ServerMap.links(this.draft, L);
    $(".map-labels", el).innerHTML = ServerMap.labels(this.draft, L, true);
    el._html = null;
  },
  letGo() {
    const g = this.drag;
    clearTimeout(this.holding);
    this.drag = null;
    return g;
  },
  end(cancel) {
    const g = this.letGo();
    if (!g) return;
    if (!g.on && !cancel && !(g.touch && g.held)) return this.pick(g.id); // (held, then put down again: nothing)
    if (g.on && !cancel) this.drop(g.id, g.at, g.was);
    $("#ms-preview")._html = null; // put everything back as it's drawn
    this.render();
  },
  pick(id) {
    if (MAP_EXTRAS[id]) return;
    this.open = id;
    this.render();
    const b = $$("#ms-machines [data-ms=open]").find(x => x.dataset.id === id);
    b?.scrollIntoView({ block: "center", behavior: "smooth" });
    b?.focus({ preventScroll: true });
  },
  drop(id, at, was) {
    const model = ServerMap.model(),
      { z, ids } = this.L,
      pos = { ...was, [id]: at },
      // on a phone the cards get narrower to make room
      R = ServerMap.rects(z.small ? ServerMap.narrow(this.draft, z.W, z.least) : z, pos, 0),
      name = x => MAP_EXTRAS[x]?.[0] || model.nodes.find(n => n.id === x)?.name || x;
    const before = ServerMap.boxes(z, ServerMap.rects(z, was, 0), model.clusters, ids),
      r = R[id],
      n = model.nodes.find(x => x.id === id);
    if (n && this.draft.areas !== "off") {
      const into = before.find(
        b => !b.mixed && !b.c.ids.includes(id) && r.cx > b.x && r.cx < b.x + b.w && r.cy > b.y && r.cy < b.y + b.h,
      );
      if (into) return this.join(n, into.c);
    }
    if (ids.some(o => o !== id && ServerMap.clash(R[o], r, z.small ? 2 : -4)))
      return toast("There's already something there, so it went back");
    if (this.draft.areas !== "off") {
      const b = ServerMap.boxes(z, R, model.clusters, ids).find(
        x => x.mixed && !before.some(y => y.c === x.c && y.mixed) && x.c.ids.includes(id),
      );
      if (b) return toast(`That would put another machine inside ${b.c.name}, so ${name(id)} went back`);
    }
    this.draft[z.small ? "small" : "wide"] = Object.fromEntries(ids.map(x => [x, pos[x]]));
    this.touched();
  },
  // dropped inside a cluster it isn't in: ask, because that's a change to the cluster rather than to the map
  join(n, c) {
    if (c.kind === "group") {
      if (n.nodeOnly) return toast(`${n.name} doesn't run LabKeel's agent, so it can't go in a group`);
      return Confirm.open({
        title: `Add ${n.name} to ${c.name}?`,
        body: `<p class="m-0">A group only changes how machines are shown. Nothing is installed or changed on ${esc(n.name)}. It's added straight away.</p>`,
        ok: "Add it",
        safe: true,
        onOk: async () => {
          try {
            await apiSend(`/api/clusters/groups/${encodeURIComponent(c.id)}`, {
              name: c.name,
              servers: [...c.ids, n.id],
            });
            toast(`Added ${n.name} to ${c.name}`, "good");
            await loadClusters();
            this.render();
          } catch (e) {
            if (!e.cancelled) toast(e.message, "bad");
          }
        },
      });
    }
    if (!S.clusters.changes) return toast(S.clusters.why_not);
    Confirm.open({
      title: `Add ${n.name} to ${c.name}?`,
      body: `<p class="m-0">Joining a Swarm changes the machine: Docker on ${esc(n.name)} would start taking Swarm services. Next, LabKeel shows the command to run on it, after your password.</p>`,
      ok: "Continue",
      safe: true,
      onOk: () => clJoin(),
    });
  },
};
$$("[data-page=map]").forEach(el => {
  if (el.closest("#st-nav")) return;
  el.addEventListener("click", e => {
    const b = e.target.closest("button[data-ms]");
    if (b) MapSettings.act(b.dataset.ms, b.dataset.v, b.dataset.id);
  });
  el.addEventListener("change", e => {
    if (e.target.dataset.ms === "show") MapSettings.act("show", null, e.target.dataset.id);
  });
});
$("#ms-device").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  MapSettings.phone = b.dataset.v === "phone";
  MapSettings.render();
});
$("#ms-reset").addEventListener("click", () => MapSettings.set(MapSettings.copy(MAP_USUAL), false));
$("#ms-tidy").addEventListener("click", () => MapSettings.set({ [MapSettings.phone ? "small" : "wide"]: {} }, false));
new ResizeObserver(() => MapSettings.refresh()).observe($("#ms-frame"));
{
  const el = $("#ms-preview"),
    node = e => e.target.closest?.("[data-node]")?.dataset.node;
  el.addEventListener("pointerdown", e => {
    const id = node(e);
    if (!id || e.button || MapSettings.drag) return;
    MapSettings.begin(e, id);
    el.setPointerCapture(e.pointerId);
  });
  el.addEventListener("pointermove", e => MapSettings.follow(e));
  el.addEventListener("pointerup", () => MapSettings.end());
  el.addEventListener("pointercancel", () => MapSettings.end(true));
  // while a machine is held by touch, the page doesn't scroll and the phone's own menu stays away
  el.addEventListener("touchmove", e => MapSettings.drag?.held && e.preventDefault(), { passive: false });
  el.addEventListener("contextmenu", e => MapSettings.drag?.touch && e.preventDefault());
  el.addEventListener("keydown", e => {
    const id = node(e),
      by = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, -0.25], ArrowDown: [0, 0.25] }[e.key];
    if (id && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      return MapSettings.pick(id);
    }
    if (!id || !by) return;
    e.preventDefault();
    const was = MapSettings.L.pos,
      p = was[id];
    MapSettings.drop(id, [Math.max(0, Math.min(1, p[0] + by[0])), Math.max(0, Math.min(99, p[1] + by[1]))], was);
    MapSettings.render();
  });
}
