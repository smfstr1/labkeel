// LabKeel dashboard — containers.js (5 of 23; index.html loads them in order).
// The Containers page: its two sections (groups, and apps by themselves; groups.js keeps the groups), filters,
// update badges, bulk and whole-group actions, the side drawer, a container's logs and details,
// start/stop/restart/remove, and toast messages.
"use strict";

/* ---------- containers view ---------- */
let cFilter = "all";
const C_FILTERS = [
  ["all", "All"],
  ["running", "Running"],
  ["stopped", "Stopped"],
  ["attention", "Needs attention"],
  ["updates", "Updates"],
];
function cMatches(c, f) {
  return (
    f === "all" ||
    (f === "running"
      ? c.state === "running"
      : f === "attention"
        ? ["bad", "warn"].includes(cState(c))
        : f === "updates"
          ? cUpdate(c)?.status === "update" || !!cUpdate(c)?.major
          : c.state !== "running")
  );
}
// The filters above the list, each saying how many it would show. One that would show nothing isn't offered.
const CFilter = {
  set(f) {
    cFilter = f;
    CTable.fresh();
    renderContainers();
  },
  render() {
    const items = S.containers?.items || [];
    const html = C_FILTERS.map(([k, t]) => [k, t, items.filter(c => cMatches(c, k)).length])
      .filter(([k, , n]) => n || k === "all" || k === cFilter || allServers())
      .map(
        ([k, t, n]) =>
          `<button type="button" class="chip" data-cfilter="${k}" aria-pressed="${k === cFilter}">${t}${allServers() ? "" : ` <span class="n${k === "attention" ? " bad" : ""}">${n}</span>`}</button>`, // (the counts are this server's)
      )
      .join("");
    const el = $("#c-chips");
    if (el.dataset.was === html) return;
    const had = el.contains(document.activeElement);
    el.innerHTML = el.dataset.was = html;
    if (had) $('[aria-pressed="true"]', el).focus();
  },
};
$("#c-chips").addEventListener("click", e => {
  const b = e.target.closest("[data-cfilter]");
  if (b) CFilter.set(b.dataset.cfilter);
});
$("#c-search").addEventListener("input", () => {
  CTable.fresh();
  renderContainers();
});

// The list itself: which groups are folded away (kept in this browser), and the moment of movement when what's
// shown changes (not on every refresh of the numbers).
const CTable = {
  folded: new Set(
    (() => {
      try {
        const v = JSON.parse(stored("hd-cfold") || "[]");
        return Array.isArray(v) ? v.filter(x => typeof x === "string") : [];
      } catch {
        return [];
      }
    })(),
  ),
  keys: [],
  save() {
    store("hd-cfold", this.folded.size ? JSON.stringify([...this.folded]) : null);
    this.button();
  },
  fresh() {
    const t = $("#c-table");
    t.classList.add("fresh");
    clearTimeout(this.timer);
    this.timer = setTimeout(() => t.classList.remove("fresh"), 700);
  },
  fold(key, on) {
    if (on) this.folded.add(key);
    else this.folded.delete(key);
    this.save();
    // on the page as it stands, so it glides; the next refresh draws it the same way
    const g = $$("#c-table .cg").find(x => x.dataset.group === key);
    if (g) {
      g.classList.toggle("folded", on);
      $(".cg-fold", g).setAttribute("aria-expanded", String(!on));
    }
  },
  button() {
    const b = $("#c-fold"),
      all = this.keys.length > 1 && this.keys.every(k => this.folded.has(k));
    b.hidden = this.keys.length < 2;
    b.textContent = all ? "Expand all" : "Collapse all";
    b.dataset.to = all ? "open" : "shut";
  },
};
$("#c-fold").addEventListener("click", e => {
  const shut = e.currentTarget.dataset.to === "shut";
  for (const k of CTable.keys) CTable.fold(k, shut);
});

// a container's published ports as links to open them in a new tab
function portLinks(c) {
  const seen = new Set();
  return (
    (c.ports || [])
      .filter(p => p.host && !seen.has(p.host) && seen.add(p.host))
      .map(p => {
        const proto = p.container.endsWith("/udp") ? "udp" : "tcp";
        const port = String(p.host).replace(/\D/g, ""); // Docker only reports numbers here; never trust it into a link
        return proto === "tcp"
          ? `<a href="http://${esc(OnMachine.host())}:${port}" target="_blank" rel="noopener">${port}</a>`
          : `<span class="muted">${port}/udp</span>`;
      })
      .join("") || (c.network_mode === "host" ? `<span class="faint">host net</span>` : `<span class="faint">–</span>`)
  );
}

// "All servers" chosen at the top: this one's containers, then what each of the others last reported
const allServers = () => !ON && $("#c-scope").value === "all" && !!S.servers?.servers?.length;

// The logos LabKeel comes with (static/logos), found by a container's name or image; its first letter if there's none
const CTR_LOGOS = [
  "audiobookshelf",
  "home-assistant",
  "immich",
  "jellyfin",
  "jellyseerr",
  "minecraft-bedrock",
  "navidrome",
  "nextcloud",
  "owncloud",
  "paperless",
  "pihole",
  "plex",
  "prowlarr",
  "qbittorrent",
  "radarr",
  "sonarr",
  "syncthing",
  "uptime-kuma",
  "vaultwarden",
];
function ctrLogo(c, cls = "sm") {
  if (c.is_self) return `<span class="as-logo ${cls}" aria-hidden="true"><img src="/app-icon.png" alt=""></span>`;
  const t = `${c.name} ${c.image || ""}`.toLowerCase(),
    id = CTR_LOGOS.find(x => t.includes(x)) || (t.includes("minecraft") ? "minecraft-bedrock" : "");
  return id
    ? `<span class="as-logo ${cls}${DARK_LOGOS.includes(id) ? " light" : ""}" aria-hidden="true"><img src="/api/apps/logo/${id}" alt="" loading="lazy"></span>`
    : `<span class="as-logo mono ${cls}" style="--h:${SvcView.hue(dname(c))}" aria-hidden="true">${esc((dname(c).trim()[0] || "?").toUpperCase())}</span>`;
}
const ctrCpu = c => (c.state === "running" && c.stats?.cpu != null ? `${c.stats.cpu.toFixed(1)}%` : "–"),
  ctrMem = c => (c.state === "running" && c.stats?.mem != null ? fmtBytes(c.stats.mem, false) : "–");

// How the rows are drawn. A row is a container; a group (see groups.js) is a heading that folds, with its rows inside.
const CRow = {
  // one container's buttons, or a whole group's. LabKeel's own are red, and it's never part of a group's.
  acts(list, name, what) {
    const mine = list.filter(c => !c.is_self),
      self = !mine.length;
    if (lookOnly() || list[0].far || (self && ON)) return "";
    const on = (self ? list : mine).some(c => ["running", "restarting"].includes(c.state)),
      off = mine.some(c => ["exited", "created", "dead"].includes(c.state)),
      held = list.length === 1 && list[0].state === "paused";
    const b = (act, label, icon) =>
      `<button class="icon-btn c-act${self ? " danger" : ""}" type="button" ${what}="${act}" title="${label} ${esc(name)}" aria-label="${label} ${esc(name)}">${icon}</button>`;
    return (
      (held ? b("unpause", "Resume", ICON_START) : off ? b("start", "Start", ICON_START) : "") +
      (on ? b("restart", "Restart", ICON_RESTART) + b("stop", "Stop", ICON_STOP) : "")
    );
  },
  // said only when it isn't simply running
  state(c) {
    const s = cState(c);
    if (s === "good") return "";
    const text = c.state === "exited" ? (s === "bad" ? "Crashed" : "Stopped") : cStateText(c).replace("Running · ", "");
    return `<span class="c-state ${s}">${esc(text[0].toUpperCase() + text.slice(1))}</span>`;
  },
  tick(attrs, label, on) {
    return `<input type="checkbox" class="csel" ${attrs} aria-label="${esc(label)}"${on ? " checked" : ""}>`;
  },
  item(c, i) {
    const st = c.stats || {},
      run = c.state === "running",
      name = esc(dname(c)),
      tag = c.far ? "a" : "div",
      bar = (pct, cls = "") => `<span class="bar"><i${cls} style="width:${Math.min(100, pct)}%"></i></span>`;
    const link = c.far
      ? `href="${esc(machineHref(c.far))}"`
      : `tabindex="0" role="button" data-cid="${esc(c.id)}" aria-label="Open ${name}"`;
    return `<${tag} class="crow item${run ? "" : " alt"}" style="--i:${Math.min(i, 24)}" ${link}>
      <span class="cname">${allServers() ? "" : c.is_self ? `<span class="csel none"></span>` : this.tick(`data-sel="${esc(c.id)}"`, `Select ${dname(c)}`, CSel.has(c.id))}<span class="c-logo">${ctrLogo(c)}<span class="dot ${cState(c)}"></span></span><b>${name}</b>${updBadge(c)}${this.state(c)}</span>
      <span class="c-up">${run && c.uptime ? fmtDur(c.uptime) : "–"}</span>
      <span class="metric">${ctrCpu(c)}${run ? bar(st.cpu || 0, ` class="cpu"`) : ""}</span>
      <span class="metric">${ctrMem(c)}${run && st.mem_limit ? bar((st.mem / st.mem_limit) * 100) : ""}</span>
      <span class="c-net">${run && st.net_rx_rate != null ? `<span class="key-rx">↓</span> ${fmtBits(st.net_rx_rate)}<br><span class="key-tx">↑</span> ${fmtBits(st.net_tx_rate)}` : "–"}</span>
      <span class="ports">${c.far ? "" : portLinks(c)}</span>
      <span class="c-acts">${this.acts([c], dname(c), "data-rowact")}</span></${tag}>`;
  },
  // every: all its containers. list: the ones the filter and the search leave
  group(g, list, open, i) {
    const name = esc(g.name),
      up = g.every.filter(c => c.state === "running"),
      sum = f => up.reduce((t, c) => t + (c.stats?.[f] || 0), 0),
      mine = g.every.filter(c => !c.is_self);
    return `<section class="cg${open ? "" : " folded"}" data-group="${esc(g.id)}">
      <div class="crow cgroup"><span class="cname">${allServers() ? "" : this.tick(`data-all="${esc(g.id)}"`, `Select every container in ${g.name}`, mine.length && mine.every(c => CSel.has(c.id))).replace("csel", "csel cg-all")}<button class="cg-fold" type="button" aria-expanded="${open}" aria-label="${name}: show or hide its containers"><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 3.5 4.5 4.5L6 12.5"/></svg><b>${name}</b></button><span class="cg-count">${up.length} of ${g.every.length}<i> running</i></span>${Groups.can() ? `<button class="icon-btn cg-pen" type="button" data-gname title="Rename ${name}" aria-label="Rename the group ${name}">${ICON_PEN}</button>` : ""}</span>
        <span class="c-up"></span><span class="metric">${up.length ? `${sum("cpu").toFixed(1)}%` : ""}</span><span class="metric">${up.length ? fmtBytes(sum("mem"), false) : ""}</span><span class="c-net"></span><span class="ports"></span>
        <span class="c-acts">${this.acts(g.every, g.name, "data-gact")}</span></div>
      <div class="cg-body"><div class="cg-in">${list.map((c, n) => this.item(c, i + n)).join("")}</div></div></section>`;
  },
};

// One machine's containers as its two sections: Grouped, then Apps (each a container by itself)
function containerSections(items, far) {
  const q = $("#c-search").value.trim().toLowerCase(),
    show = c =>
      cMatches(c, cFilter) &&
      (!q || `${dname(c)}\n${c.name}\n${c.image || ""}\n${c.project || ""}\n${Groups.name(Groups.of(c))}`.toLowerCase().includes(q)),
    byName = (a, b) => dname(a).localeCompare(dname(b)),
    { groups, apps } = far ? { groups: [], apps: items } : Groups.arrange(items);
  let n = 0;
  const shown = groups
    .map(g => ({ g, list: g.every.filter(show).sort(byName) }))
    .filter(x => x.list.length)
    .sort((a, b) => a.g.name.localeCompare(b.g.name));
  const alone = apps.filter(show).sort(byName);
  if (!far) CTable.keys = shown.map(x => x.g.id);
  const section = (title, ids, body, none) => {
    ids = ids.filter(c => !c.is_self).map(c => c.id);
    const all = ids.length && ids.every(id => CSel.has(id));
    return `<section class="c-sec${none ? " c-none" : ""}" data-zone="${title}"><h2>${title}${title === "Grouped" ? `<span class="c-newgroup" data-newgroup>New group</span>` : ""}</h2><div class="ctable">${
      none
        ? `<div class="empty">Drop here to take it out of its group</div>`
        : `<div class="crow head"><span class="cname">${allServers() ? "" : CRow.tick(`data-section="${title}"`, `Select everything in ${title}`, all)}Name</span><span class="c-up">Uptime</span><span>CPU</span><span>Memory</span><span class="c-net">Network</span><span class="ports">Ports</span><span class="c-acts"></span></div>${body}`
    }</div></section>`;
  };
  if (!shown.length && !alone.length) return "";
  return (
    (shown.length
      ? section(
          "Grouped",
          shown.flatMap(x => x.list),
          shown
            .map(({ g, list }) => {
              const html = CRow.group(g, list, !!q || !CTable.folded.has(g.id), n); // a search looks inside folded groups too
              n += list.length;
              return html;
            })
            .join(""),
        )
      : "") +
    (alone.length
      ? section("Apps", alone, alone.map(c => CRow.item(c, n++)).join(""))
      : far || allServers()
        ? ""
        : section("Apps", [], "", true)) // only seen while something is being dragged
  );
}

// What needs looking at, above the list, with what to do about it
function containerAlerts(items) {
  if (cFilter !== "all" || $("#c-search").value || allServers()) return "";
  return items
    .filter(c => ["bad", "warn"].includes(cState(c)) && c.health !== "starting")
    .map(c => {
      const s = cState(c),
        what = c.state === "exited" ? `Crashed (${c.exit_code})${c.restarts ? `, after ${c.restarts} restart${c.restarts === 1 ? "" : "s"}` : ""}` : cStateText(c);
      const fix = c.state === "exited" ? ["start", "Start"] : c.state === "paused" ? ["unpause", "Resume"] : null;
      return `<div class="sp-ban ${s}" data-cid="${esc(c.id)}"><svg class="tri ${s}" width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><path class="tri-b" d="M10 3 18 17H2Z"/><path class="tri-m" d="M10 8.2v4M10 14.7v.01"/></svg><div><b>${esc(dname(c))}</b><p>${esc(what)}</p></div><span class="toolbar"><button class="btn" type="button">See its log</button>${fix && !lookOnly() && !c.is_self ? `<button class="btn primary" type="button" data-rowact="${fix[0]}">${ICON_START} ${fix[1]}</button>` : ""}</span></div>`;
    })
    .join("");
}

function renderContainers() {
  const d = S.containers;
  if (!d || currentView !== "containers") return;
  if (Drag.held) return (Drag.missed = true); // redrawing a row while it's held would drop it: see Drag.end
  const all = allServers(),
    items = d.items || [];
  $("#c-scope").hidden = !!ON || !S.servers?.servers?.length;
  $("#c-error").innerHTML = d.error
    ? `<div class="banner bad">Can't reach Docker: ${esc(d.error)}. Check that /var/run/docker.sock is mounted into the dashboard container.</div>`
    : "";
  if (all) CSel.clear(); // ticking is for one server at a time
  CFilter.render();
  Updates.note();
  $("#c-alerts").innerHTML = containerAlerts(items);
  let html = containerSections(items);
  if (all) {
    const machine = (name, body, off) =>
      `<h2 class="c-machine">${esc(name)}${off ? ` <span class="faint">not reporting, as last seen</span>` : ""}</h2>${body || `<p class="muted">No containers match.</p>`}`;
    html =
      machine(S.servers.this.name, html) +
      S.servers.servers
        .map(s => {
          const theirs = (s.container_list || []).map(c => ({ ...c, far: s, stats: { cpu: c.cpu, mem: c.mem } }));
          return machine(s.name, containerSections(theirs, true), s.state === "offline");
        })
        .join("");
  }
  const t = $("#c-table"),
    at = t.contains(document.activeElement) && document.activeElement.getAttribute("aria-label");
  t.classList.toggle("drag", Groups.can());
  t.innerHTML =
    html ||
    `<div class="ctable"><div class="empty">${
      !items.length
        ? "No containers found."
        : cFilter === "updates"
          ? S.updates?.last
            ? "Every container is on the newest image its tag points to."
            : "Not checked yet."
          : "No containers match."
    }</div></div>`;
  // the keyboard keeps its place when the figures refresh
  if (at) $$("[aria-label]", t).find(x => x.getAttribute("aria-label") === at)?.focus({ preventScroll: true });
  if (!html) CTable.keys = [];
  CTable.button();
  Bulk.render();
}

function openContainer(e) {
  const r = e.target.closest("[data-cid]");
  if (!r) return;
  const act = e.target.closest("[data-rowact]");
  if (act) containerAction(r.dataset.cid, act.dataset.rowact);
  else if (!e.target.closest("a, input")) Logs.open(r.dataset.cid);
}
$("#c-alerts").addEventListener("click", openContainer);
$("#c-table").addEventListener("click", e => {
  const head = e.target.closest(".cgroup");
  if (!head) return openContainer(e);
  if (e.target.closest("input")) return;
  const g = head.closest(".cg"),
    id = g.dataset.group,
    act = e.target.closest("[data-gact]");
  if (e.target.closest("[data-gname]")) return Groups.rename(id);
  if (!act) return CTable.fold(id, !g.classList.contains("folded"));
  const every = Groups.members(id),
    mine = every.filter(c => !c.is_self);
  if (every.length === 1) return containerAction(every[0].id, act.dataset.gact);
  Bulk.run(act.dataset.gact, mine, Groups.name(id));
});
$("#c-table").addEventListener("keydown", e => {
  if (!e.target.matches("[data-cid]") || (e.key !== "Enter" && e.key !== " ")) return;
  e.preventDefault();
  Logs.open(e.target.dataset.cid);
});
$("#c-table").addEventListener("change", e => {
  const box = e.target.closest(".csel");
  if (!box) return;
  const { sel, all, section } = box.dataset,
    // a section's box ticks what's on show in it
    ids = sel
      ? [sel]
      : all
        ? Groups.members(all).filter(c => !c.is_self).map(c => c.id)
        : $$("[data-sel]", box.closest(".c-sec")).map(x => x.dataset.sel);
  for (const id of ids) box.checked ? CSel.add(id) : CSel.delete(id);
  renderContainers();
});

// Newer images (see updates.py): a badge on each container that's behind, the Updates filter, a note under the
// list, how to update in the container's drawer, and the "Check for updates" button (admins)
function cUpdate(c) {
  return S.updates?.containers?.[c.id];
}
// A new major version is told apart from an ordinary update, as it may need something done by hand first
function updBadge(c) {
  const u = cUpdate(c);
  if (u?.major && (u.crosses || u.status !== "update"))
    return `<em class="upd major" title="Version ${esc(u.major)} is out">v${esc(u.major)}</em>`;
  return u?.status === "update" ? `<em class="upd">Update</em>` : "";
}
async function loadUpdates() {
  S.updates = await api("/api/updates");
  if (changed("upd", S.updates)) {
    renderContainers();
    Logs.renderCtl();
    if (AppCount.data) AppCount.load().catch(() => {});
  }
}
const Updates = {
  note() {
    const u = S.updates,
      el = $("#c-upd-note");
    if (!el) return;
    el.textContent = !u
      ? ""
      : u.checking
        ? "Checking for newer images…"
        : u.last
          ? `Images checked for updates ${ago(u.last)}${u.count ? `: ${u.count} container${u.count === 1 ? " has" : "s have"} a newer one.` : "."}${u.majors ? ` New major versions: ${u.majors}.` : ""}`
          : u.enabled
            ? "Images haven't been checked for updates yet."
            : "";
  },
  banner(c) {
    const job = CtrUpdate.jobs[c.name];
    if (job?.state === "running" || (job?.finished && Date.now() / 1000 - job.finished < 120))
      return CtrUpdate.banner(c, job);
    const u = cUpdate(c),
      moving = Major.banner(c); // LabKeel can move this app itself, or has something to say about that
    if (moving !== null && (!u?.major || u.crosses || Major.job(c)?.state === "running")) return moving;
    if (!u) return "";
    if (moving !== null) return this.ready(c, u) + moving;
    return this.ready(c, u) + (u.major && !u.crosses ? this.major(c, u) : "");
  },
  notes: u =>
    u.notes ? `<a class="btn small" href="${esc(u.notes)}" target="_blank" rel="noopener noreferrer">Release notes</a>` : "",
  // a new major version, for a container whose tag names the one it's on: LabKeel says so, and how to move to it
  major(c, u) {
    const tag = c.image.split("@")[0].split(":").pop(),
      cmd = c.project ? "docker compose pull &amp;&amp; docker compose up -d" : "";
    return `<div class="upd-bar major"><b>Version ${esc(u.major)} is out</b>
      <details><summary>How to move to it</summary><ol>
        <li>Read the release notes. A new major version can need changes by hand, so LabKeel doesn't install it for you.</li>
        <li>Back up the app's data. Going back afterwards may not work.</li>
        <li>${
          c.project
            ? `In the folder with the <b>${esc(c.project)}</b> compose file, change <code>${esc(tag)}</code> to <code>${esc(u.major_tag)}</code>. It's in the compose file, or in <code>.env</code> beside it.`
            : `Change <code>${esc(tag)}</code> to <code>${esc(u.major_tag)}</code> in the image's name, and re-create the container with the same settings.`
        }</li>${cmd ? `<li>There, run <code>${cmd}</code>.</li>` : ""}
      </ol></details>${this.notes(u)}</div>`;
  },
  ready(c, u) {
    if (u.status === "current") return "";
    if (u.status !== "update") return u.detail ? `<p class="faint small">Update check: ${esc(u.detail)}.</p>` : "";
    const how =
      c.project && c.service
        ? `In the folder with the <b>${esc(c.project)}</b> compose file: <code>docker compose pull ${esc(c.service)} &amp;&amp; docker compose up -d ${esc(c.service)}</code>`
        : `Pull it with <code>docker pull ${esc(c.image)}</code>, then re-create the container with the same settings.`;
    const button =
      c.project && c.service && !lookOnly()
        ? `<button class="btn primary small" type="button" data-ctr-update="${esc(c.name)}">Update now</button>`
        : "";
    if (button)
      return `<div class="upd-bar${u.crosses ? " major" : ""}"><b>${u.crosses ? `Version ${esc(u.major)} is ready` : "Update ready"}</b><details><summary>By hand</summary>${how}</details>${u.crosses ? this.notes(u) : ""}${button}</div>`;
    return (
      (u.crosses
        ? `<div class="upd-bar major"><b>This is a new major version (${esc(u.major)})</b><span>Read its release notes first: it can need changes by hand.</span>${this.notes(u)}</div>`
        : "") +
      `<div class="banner info upd-banner"><div><b>${u.pulled ? "A newer image is downloaded" : "A newer image is out"}</b> for ` +
      `<code>${esc(c.image)}</code>.<br>${how}</div></div>`
    );
  },
  async check() {
    const b = $("#c-check");
    b.disabled = true;
    b.textContent = "Checking…";
    try {
      const r = await apiSend("/api/updates/check");
      await loadUpdates();
      if (!r.done) {
        toast("Still checking. The results appear here when it's done.");
        return;
      }
      const n = r.counts.update,
        bad = r.counts.error + r.counts.unknown;
      toast(
        (n
          ? `${n} image${n === 1 ? " has" : "s have"} a newer version`
          : r.majors
            ? "No ordinary updates"
            : "Every image is up to date") +
          (r.majors ? `. New major versions: ${r.majors}` : "") +
          (bad ? ` (${bad} couldn't be checked)` : ""),
        n || r.majors ? "" : "good",
      );
      if (n || r.majors) CFilter.set("updates");
    } catch (e) {
      if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
    } finally {
      b.disabled = false;
      b.textContent = "Check for updates";
    }
  },
};
$("#c-check").addEventListener("click", () => Updates.check());

// Containers ticked for doing something to several at once (the bar above the list)
const CSel = new Set();
const Bulk = {
  render() {
    const have = new Set((S.containers?.items || []).map(c => c.id));
    for (const id of [...CSel]) if (!have.has(id)) CSel.delete(id); // gone since it was ticked
    const bar = $("#c-bulk"),
      n = CSel.size;
    bar.classList.toggle("hidden", !n);
    if (!n) {
      bar.innerHTML = "";
      return;
    }
    if (bar.dataset.busy) return;
    bar.innerHTML =
      `<b>${n} selected</b>` +
      [
        ["start", "Start"],
        ["stop", "Stop"],
        ["restart", "Restart"],
        ["pause", "Pause"],
        ["unpause", "Resume"],
        ["remove", "Remove…"],
      ]
        .map(
          ([a, label]) =>
            `<button class="btn small${a === "remove" ? " danger" : ""}" type="button" data-bulk="${a}">${label}</button>`,
        )
        .join("") +
      `<button class="linkbtn" type="button" data-bulk="clear">Clear</button>`;
  },
  // on the ticked containers, or (from an app's own buttons) on every container of that app
  async run(action, list, app) {
    if (action === "clear") {
      CSel.clear();
      renderContainers();
      return;
    }
    const picked = list || (S.containers.items || []).filter(c => CSel.has(c.id));
    if (!picked.length) return;
    const names = picked.map(dname),
      n = picked.length,
      what = app ? (n === 1 ? app : `${app} (${n} containers)`) : n === 1 ? names[0] : `${n} containers`;
    const label = {
      start: "Start",
      stop: "Stop",
      restart: "Restart",
      pause: "Pause",
      unpause: "Resume",
      remove: "Remove",
    }[action];
    const players = picked.flatMap(playersOn);
    const go = async () => {
      const bar = $("#c-bulk");
      bar.dataset.busy = "1";
      $$("button", bar).forEach(b => (b.disabled = true));
      $$("#c-table .c-act").forEach(b => (b.disabled = true));
      try {
        const r = await apiSend("/api/containers/bulk", {
          action,
          ids: picked.map(c => c.id),
          force: action === "remove",
        });
        const failed = r.results.filter(x => !x.ok);
        toast(
          failed.length
            ? `${label}: ${r.done} of ${n} done. ${failed.map(x => x.error).join(" ")}`
            : `${label}: done for ${what}`,
          failed.length ? "bad" : "good",
        );
        if (action === "remove" && !list) CSel.clear();
        await loadContainers();
        setTimeout(loadServices.bind(null, true), 2500);
      } catch (e) {
        if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
      } finally {
        delete bar.dataset.busy;
        renderContainers();
      }
    };
    if (action === "start" || action === "unpause") return go();
    Confirm.open({
      title: `${label} ${what}?`,
      ok: label,
      safe: action === "pause" || action === "restart",
      body:
        (n > 1 ? `<p>${names.map(esc).join(", ")}</p>` : "") +
        ({
          stop: "<p>They stay off until you start them again.</p>",
          restart: "<p>Each goes offline for a few seconds while it restarts.</p>",
          pause: "<p>They're frozen in place until you resume them: nothing runs, but nothing is lost.</p>",
          remove:
            "<p>Running ones are stopped first. Their volumes (saved data) are kept. Any that belong to a compose project come back the next time that project is started.</p>",
        }[action] || "") +
        (players.length
          ? `<p class="tag warn">${players.map(x => `${x.n} player${x.n === 1 ? " is" : "s are"} on ${esc(x.name)}`).join(", ")}.</p>`
          : ""),
      onOk: go,
    });
  },
};
$("#c-bulk").addEventListener("click", e => {
  const b = e.target.closest("[data-bulk]");
  if (b) Bulk.run(b.dataset.bulk);
});

/* ---------- drawer ---------- */
const Drawer = {
  onClose: null,
  lastFocus: null,
  open(title, sub, actionsHtml, bodyHtml, onClose) {
    this.close(true);
    this.lastFocus = document.activeElement;
    this.onClose = onClose || null;
    $("#drawer-title").textContent = title;
    $("#drawer-sub").innerHTML = sub || "";
    $("#drawer-actions").innerHTML = actionsHtml + `<button class="btn" type="button" data-close>Close</button>`;
    $("#drawer-body").innerHTML = bodyHtml || "";
    for (const x of ["note", "logo", "pen", "top"]) $(`#drawer-${x}`).innerHTML = "";
    $("#drawer").hidden = false;
    $("#scrim").classList.remove("hidden");
    $("#drawer [data-close]").focus();
  },
  close(silent) {
    if ($("#drawer").hidden) return;
    if (this.onClose) this.onClose();
    this.onClose = null;
    $("#drawer").hidden = true;
    $("#drawer").classList.remove("sheet");
    $("#scrim").classList.add("hidden");
    $("#drawer-body").innerHTML = "";
    if (!silent && this.lastFocus) this.lastFocus.focus();
  },
};
$("#drawer").addEventListener("click", e => {
  if (e.target.closest("[data-close]")) Drawer.close();
});
$("#scrim").addEventListener("click", () => Drawer.close());
// Esc closes the drawer, unless a dialog is open on top of it (Esc then closes just the dialog)
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !document.querySelector("dialog[open]")) Drawer.close();
});
// keep Tab inside the open drawer, as with the dialogs (keyboard and screen-reader users don't wander behind it)
document.addEventListener("keydown", e => {
  if (e.key !== "Tab" || $("#drawer").hidden || document.querySelector("dialog[open]")) return;
  const f = [
    ...$("#drawer").querySelectorAll('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])'),
  ].filter(el => !el.disabled && !el.closest("[hidden]") && el.getClientRects().length);
  if (!f.length) return;
  const first = f[0],
    last = f[f.length - 1],
    inside = $("#drawer").contains(document.activeElement);
  if (e.shiftKey && (document.activeElement === first || !inside)) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
    e.preventDefault();
    first.focus();
  }
});

// A container in the drawer: its figures, then its log or its details. The log is shown as a terminal: dark whatever the theme, errors and warnings picked out,
// matches of your search marked, and new lines followed every 3 s while Live is on.
const LOG_BAD = /\b(error|err|fatal|panic|exception|traceback|fail(ed|ure)?|crit(ical)?)\b/i,
  LOG_WARN = /\b(warn(ing)?|deprecated|timeout|timed out|retry(ing)?)\b/i;
const Logs = {
  timer: null,
  cid: null,
  cname: null,
  text: "",
  live: true,
  open(cid) {
    this.cid = cid;
    const c = (S.containers.items || []).find(x => x.id === cid) || { name: cid };
    this.cname = c.name;
    this.text = "";
    this.shown = null;
    const tb = (id, label, icon, pressed) =>
      `<button class="tbtn" type="button" id="${id}" title="${label}"${pressed == null ? "" : ` aria-pressed="${pressed}"`}>${icon}<span>${label}</span></button>`;
    const ic = d =>
      `<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
    Drawer.open(
      dname(c),
      "",
      `<span class="toolbar" id="lg-open"></span><span class="toolbar" id="lg-ctl"></span>`,
      `<div class="ct-info" id="ct-info" hidden></div>
       <div class="term" id="ct-log">
         <div class="term-bar">
           <input class="input" id="lg-q" type="search" placeholder="Search the log" aria-label="Search the log">
           <select class="input" id="lg-since" aria-label="From"><option value="">All of it</option><option value="900">Last 15 minutes</option><option value="3600">Last hour</option><option value="86400">Last day</option></select>
           <select class="input" id="lg-tail" aria-label="Lines"><option value="300">Last 300 lines</option><option value="1000">Last 1,000</option><option value="5000">Last 5,000</option></select>
           <div class="term-btns" role="group" aria-label="Log tools">
             ${tb("lg-follow", "Live", `<i class="live-dot" aria-hidden="true"></i>`, true)}
             ${tb("lg-wrap", "Wrap", ic(`<path d="M2 4h12M2 8h9.5a2.5 2.5 0 0 1 0 5H8"/><path d="m9.5 11-2 2 2 2"/>`), true)}
             ${tb("lg-copy", "Copy", ic(`<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5v-2a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2"/>`))}
             ${tb("lg-save", "Download", ic(`<path d="M8 2.5v8M4.5 7.5 8 11l3.5-3.5M3 13.5h10"/>`))}
             ${tb("lg-refresh", "Refresh", ic(`<path d="M13.5 8a5.5 5.5 0 1 1-1.6-3.9"/><path d="M13.5 2.5v3h-3"/>`))}
           </div>
           <div class="term-meta" id="lg-meta" aria-live="polite"></div>
         </div>
         <pre id="lg-pre" class="term-out" tabindex="0" aria-label="Log">Loading logs…</pre>
         <button class="term-jump" type="button" id="lg-bottom" hidden>↓ Latest</button>
       </div>`,
      () => {
        clearInterval(this.timer);
        this.timer = null;
        clearTimeout(this.qTimer);
      },
    );
    $("#drawer-top").innerHTML =
      `<div class="ct-figs" id="ct-figs"></div><div class="sp-tabs" role="group" aria-label="Show"><button type="button" data-ctab="log" aria-pressed="true">Log</button><button type="button" data-ctab="info" aria-pressed="false">Details</button></div>`;
    $("#drawer-logo").innerHTML = ctrLogo(c, "");
    if (!lookOnly()) {
      $("#drawer-pen").innerHTML =
        `<button class="icon-btn" type="button" id="lg-rename" title="Rename" aria-label="Rename">${ICON_PEN}</button>`;
      $("#lg-rename").addEventListener("click", () =>
        Rename.open("containers", c.name, c.display, async shown => {
          $("#drawer-title").textContent = shown;
          await loadContainers();
        }),
      );
    }
    this.renderCtl();
    $("#lg-ctl").addEventListener("click", e => {
      const b = e.target.closest("[data-act]");
      if (b) containerAction(this.cid, b.dataset.act);
    });
    $("#lg-tail").addEventListener("change", () => this.load(true));
    $("#lg-since").addEventListener("change", () => this.load(true));
    $("#lg-q").addEventListener("input", () => {
      clearTimeout(this.qTimer);
      this.qTimer = setTimeout(() => this.load(true), 300);
    });
    $("#lg-refresh").addEventListener("click", () => this.load(true));
    $("#lg-follow").addEventListener("click", () => this.follow(!this.live));
    $("#lg-wrap").addEventListener("click", e => {
      const on = e.currentTarget.getAttribute("aria-pressed") !== "true";
      e.currentTarget.setAttribute("aria-pressed", String(on));
      $("#lg-pre").classList.toggle("nowrap", !on);
    });
    $("#lg-copy").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(this.text);
        toast(this.text ? "Copied what's shown" : "Nothing to copy", this.text ? "good" : "");
      } catch {
        toast("Select the lines and copy them by hand");
      }
    });
    $("#lg-save").addEventListener("click", () => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([this.text + "\n"], { type: "text/plain" }));
      a.download = `${this.cname.replace(/[^\w.-]+/g, "_")}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.log`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
    const body = $("#drawer-body");
    body.onscroll = () => {
      const jump = $("#lg-bottom");
      if (jump) jump.hidden = body.scrollHeight - body.scrollTop - body.clientHeight < 80;
    };
    $("#lg-bottom").addEventListener("click", () => body.scrollTo({ top: body.scrollHeight, behavior: "smooth" }));
    this.load(true);
    this.follow(true);
  },
  tab(t) {
    for (const b of $$("#drawer-top [data-ctab]")) b.setAttribute("aria-pressed", String(b.dataset.ctab === t));
    $("#ct-info").hidden = t !== "info";
    $("#ct-log").hidden = t !== "log";
    const body = $("#drawer-body");
    body.scrollTop = t === "log" ? body.scrollHeight : 0;
  },
  // its figures, and what's under Details
  facts(c) {
    const put = (el, html) => {
      if (el.dataset.was !== html) el.innerHTML = el.dataset.was = html; // (only when it changes: you may be copying from it)
    };
    const st = c.stats || {},
      run = c.state === "running",
      fig = (k, v) => `<div><small>${k}</small><b>${v}</b></div>`,
      li = (k, v) => `<div class="li"><span class="k">${k}</span><span class="v">${v}</span></div>`,
      mono = x => `<span class="mono">${esc(x)}</span>`;
    put(
      $("#ct-figs"),
      fig("CPU", ctrCpu(c)) +
        fig("Memory", ctrMem(c)) +
        fig(
          "Network",
          run && st.net_rx_rate != null
            ? `<span class="nt"><span><span class="key-rx">↓</span> ${fmtBits(st.net_rx_rate)}</span> <span><span class="key-tx">↑</span> ${fmtBits(st.net_tx_rate)}</span></span>`
            : "–",
        ) +
        fig("Up for", run && c.uptime ? fmtDur(c.uptime) : "–"),
    );
    const info = $("#ct-info");
    if (!info.contains(document.activeElement))
      put(
        info,
        `<div class="list">` +
          (Groups.can() ? li("Group", Groups.select(c)) : "") +
          li("Container", mono(c.name)) +
          li("Compose project", esc(c.project || "None")) +
          li("Image", mono(c.image || "")) +
          li("Ports", `<span class="ports">${portLinks(c)}</span>`) +
          li("Folders", (c.mounts || []).map(mono).join("<br>") || "None") +
          li("Restarts", fmtNum(c.restarts || 0)) +
          li("ID", mono(c.id)) +
          `</div>`,
      );
    // its web page: the first port it publishes, unless that's known not to be one (a database, SSH, DNS, Minecraft)
    const web = (c.ports || []).find(p => p.host && /\/tcp$/.test(p.container) && !/^(22|53|1883|3306|5432|6379|25565|27017)\//.test(p.container));
    put(
      $("#lg-open"),
      web && run
        ? `<a class="btn" target="_blank" rel="noopener" href="http://${esc(OnMachine.host())}:${String(web.host).replace(/\D/g, "")}">Open</a>`
        : "",
    );
  },
  renderCtl() {
    const ctl = $("#lg-ctl");
    if (!ctl || $("#drawer").hidden) return;
    const items = S.containers.items || [];
    let c = items.find(x => x.id === this.cid);
    if (!c) {
      // Re-created (an update, or docker compose up): same name, new ID. Follow it rather than freeze.
      c = items.find(x => x.name === this.cname);
      if (!c) return;
      this.cid = c.id;
      if ($("#lg-pre")) this.load(true);
    }
    const run = c.state === "running" || c.state === "restarting";
    $("#drawer-sub").innerHTML =
      `<span class="tag ${cState(c)}"><span class="dot ${cState(c)}"></span>${esc(cState(c) === "bad" && c.state === "exited" ? `Crashed (${c.exit_code})` : cStateText(c))}</span>`;
    this.facts(c);
    const note = Updates.banner(c); // only rewritten when it changes, so it can be selected and copied
    if ($("#drawer-note").innerHTML !== note) $("#drawer-note").innerHTML = note;
    if (ctl.dataset.busy) return;
    if (lookOnly() || (ON && c.is_self)) {
      // (its LabKeel agent is how this page reaches it, so that isn't stopped from here)
      ctl.innerHTML = "";
      return;
    }
    const btn = (act, label, cls = "") => `<button class="btn${cls}" type="button" data-act="${act}">${label}</button>`;
    ctl.innerHTML =
      c.state === "paused"
        ? btn("unpause", `${ICON_START} Resume`, " primary") +
          (c.is_self ? "" : btn("stop", `${ICON_STOP} Stop`, " danger"))
        : run
          ? c.is_self // LabKeel's own container: both in red, and both ask first (see containerAction)
            ? btn("restart", `${ICON_RESTART} Restart LabKeel`, " danger-fill") +
              btn("stop", `${ICON_STOP} Stop LabKeel`, " danger-fill")
            : btn("restart", `${ICON_RESTART} Restart`) +
              btn("pause", "Pause") +
              btn("stop", `${ICON_STOP} Stop`, " danger")
          : btn("start", `${ICON_START} Start`, " primary") + (c.is_self ? "" : btn("remove", "Remove…", " danger"));
  },
  follow(on) {
    this.live = on;
    clearInterval(this.timer);
    this.timer = on ? setInterval(() => this.load(false), 3000) : null;
    const b = $("#lg-follow");
    if (b) {
      b.setAttribute("aria-pressed", String(on));
      b.title = on
        ? "New lines appear as they're written. Press to hold still."
        : "Held still. Press to follow new lines.";
      $("span", b).textContent = on ? "Live" : "Paused";
    }
    const m = $("#lg-state");
    if (m) m.textContent = on ? "Following new lines" : "Held still";
  },
  // the lines as the terminal shows them: one element a line, coloured by what it says, your search marked
  paint(text, q) {
    const mark = line => {
      if (!q) return esc(line);
      const low = line.toLowerCase(),
        needle = q.toLowerCase();
      let out = "",
        at = 0;
      for (let i = low.indexOf(needle); i !== -1; i = low.indexOf(needle, at)) {
        out += esc(line.slice(at, i)) + `<mark>${esc(line.slice(i, i + needle.length))}</mark>`;
        at = i + needle.length;
      }
      return out + esc(line.slice(at));
    };
    // Docker's long timestamp is shown as the day and time, dimmed, so the eye lands on the message
    const line = l => {
      const m = /^(\d{4}-(\d\d-\d\d)T(\d\d:\d\d:\d\d)\S*) /.exec(l);
      return m
        ? `<span class="ts" title="${esc(m[1])}">${m[2]} ${m[3]}</span> ${mark(l.slice(m[0].length))}`
        : mark(l) || " ";
    };
    return text
      .split("\n")
      .map(l => `<span class="ln${LOG_BAD.test(l) ? " bad" : LOG_WARN.test(l) ? " warn" : ""}">${line(l)}</span>`)
      .join("");
  },
  async load(scroll) {
    const pre = $("#lg-pre");
    if (!pre) return;
    const body = $("#drawer-body"),
      atBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 40;
    try {
      const q = $("#lg-q").value.trim(),
        since = $("#lg-since").value;
      const t = (
        await api(
          `/api/containers/${encodeURIComponent(this.cid)}/logs?tail=${$("#lg-tail").value}` +
            (since ? `&since=${since}` : "") +
            (q ? `&q=${encodeURIComponent(q)}` : ""),
        )
      ).replace(/\n+$/, "");
      this.text = t;
      const key = `${q}\n${t}`;
      if (key !== this.shown) {
        this.shown = key; // (only redrawn when it changes, so a selection you're making isn't lost)
        if (t) pre.innerHTML = this.paint(t, q);
        else
          pre.textContent = q
            ? "No lines match that search."
            : since
              ? "Nothing in that time."
              : "This container hasn't written any logs.";
        pre.classList.toggle("empty", !t);
      }
      const lines = t ? t.split("\n") : [],
        bad = lines.filter(l => LOG_BAD.test(l)).length;
      $("#lg-meta").innerHTML =
        `<span>${lines.length.toLocaleString("en-GB")} line${lines.length === 1 ? "" : "s"}${q ? " matching" : ""}</span>` +
        (bad ? `<span class="bad">${bad.toLocaleString("en-GB")} with errors</span>` : "") +
        `<span id="lg-state">${this.live ? "Following new lines" : "Held still"}</span>`;
    } catch (e) {
      this.shown = null;
      pre.textContent = `Couldn't load logs: ${e.message}`;
      pre.classList.add("empty");
    }
    if ((scroll || atBottom) && !$("#ct-log").hidden) body.scrollTop = body.scrollHeight;
    this.renderCtl();
  },
};

$("#drawer-top").addEventListener("click", e => {
  const b = e.target.closest("[data-ctab]");
  if (b) Logs.tab(b.dataset.ctab);
});

const ICON_RESTART = `<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" aria-hidden="true"><path d="M13.5 8a5.5 5.5 0 1 1-1.6-3.9"/><path d="M13.5 2.5v3h-3"/></svg>`;
const ICON_STOP = `<svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><rect x="3" y="3" width="10" height="10" rx="1.5"/></svg>`;
const ICON_START = `<svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M4 2.8v10.4a.6.6 0 0 0 .9.5l8.2-5.2a.6.6 0 0 0 0-1L4.9 2.3a.6.6 0 0 0-.9.5z"/></svg>`;

// players on the game servers this container runs (from the service checks)
function playersOn(c) {
  if (ON) return []; // the services are this LabKeel's own
  return (S.services?.items || [])
    .filter(s => s.container && (s.container === c.name || s.container === c.service))
    .map(s => ({ name: s.display || s.name, n: s.status?.info?.players || 0 }))
    .filter(x => x.n > 0);
}

async function containerAction(cid, action) {
  const c = (S.containers.items || []).find(x => x.id === cid);
  if (!c) return;
  const name = dname(c);
  const words = {
    restart: ["Restart", "Restarting…", "Restarted"],
    stop: ["Stop", "Stopping…", "Stopped"],
    start: ["Start", "Starting…", "Started"],
    pause: ["Pause", "Pausing…", "Paused"],
    unpause: ["Resume", "Resuming…", "Resumed"],
    remove: ["Remove", "Removing…", "Removed"],
  }[action];
  const go = async () => {
    const ctl = $("#lg-ctl");
    if (ctl) {
      ctl.dataset.busy = "1";
      $$("button", ctl).forEach(b => {
        b.disabled = true;
        if (b.dataset.act === action) b.textContent = words[1];
      });
    }
    try {
      const r = await apiSend(`/api/containers/${encodeURIComponent(cid)}/action`, { action });
      if (r.self) return SelfSplash.show(r.stopped);
      toast(`${words[2]} ${name}`, "good");
      if (action === "remove") {
        Drawer.close();
        CSel.delete(cid);
      }
      await loadContainers();
      setTimeout(loadServices.bind(null, true), 2500);
      Logs.load(true);
    } catch (e) {
      if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
    } finally {
      if (ctl) delete ctl.dataset.busy;
      Logs.renderCtl();
    }
  };
  if (action === "start" || action === "unpause") return go();
  if (c.is_self) {
    // LabKeel's own container: say plainly what's about to happen before anything does
    const stop = action === "stop";
    return Confirm.open({
      title: stop ? "Stop the LabKeel dashboard?" : "Restart the LabKeel dashboard?",
      ok: stop ? "Stop LabKeel" : "Restart LabKeel",
      typed: stop ? "stop" : null,
      typedLabel: "Type stop to confirm",
      body: `<div class="self-warn" role="alert"><svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 2 20.5h20L12 3Z"/><path d="M12 10v5M12 18v.01"/></svg>
        <div><b>This is LabKeel itself.</b> ${
          stop
            ? "Stopping it turns this dashboard off for everyone, on every device."
            : "Restarting it takes this dashboard away for everyone for a few seconds."
        }</div></div>
        ${
          stop
            ? `<p><b>You can't start it again from here</b>, because there'll be no page to do it from. On the machine, in LabKeel's folder, run:</p><pre class="code-box">sudo docker compose up -d</pre>
               <p>Your apps and other containers keep running. Alerts, update checks and history stop until LabKeel is back. It asks for your password.</p>`
            : `<p>This page waits and comes back by itself. Your apps and other containers aren't touched. Anything in progress here (an upload, an app being added, an update) is cut short.</p>`
        }`,
      onOk: go,
    });
  }
  const p = playersOn(c);
  const busy = p.length
    ? `<p class="tag warn">${p.map(x => `${x.n} player${x.n === 1 ? " is" : "s are"} on ${esc(x.name)}`).join(", ")}. They'll be disconnected.</p>`
    : "";
  Confirm.open({
    title: `${words[0]} ${name}?`,
    ok: words[0],
    body:
      {
        restart: c.is_self
          ? "<p>This is LabKeel itself. The page reconnects by itself once it's back, usually within a few seconds.</p>"
          : "<p>It goes offline for a few seconds while it restarts.</p>",
        stop: "<p>It stays off until you start it again. Stopping it here won't set off a crash or service-down alert.</p>",
        pause: "<p>It's frozen in place until you resume it: nothing runs, but nothing is lost.</p>",
        remove: `<p>The container is deleted. Its volumes (saved data) are kept.${c.project ? ` It belongs to the compose project <b>${esc(c.project)}</b>, so it comes back the next time that project is started.` : ""}</p>`,
      }[action] + busy,
    safe: action === "pause",
    onOk: go,
  });
}

// The screen left behind when LabKeel has stopped or is restarting itself: it says so, and comes back by itself.
const SelfSplash = {
  show(stopped) {
    Drawer.close();
    document.querySelector(".self-splash")?.remove();
    const el = document.createElement("div");
    el.className = "self-splash";
    el.setAttribute("role", "alertdialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-label", stopped ? "LabKeel has stopped" : "LabKeel is restarting");
    el.innerHTML = stopped
      ? `<div><span class="self-dot off" aria-hidden="true"></span><h2>LabKeel has stopped</h2>
           <p>The dashboard is off. Your apps and other containers are still running.</p>
           <p>To start it again, on the machine, in LabKeel's folder:</p><pre class="code-box">sudo docker compose up -d</pre>
           <p class="muted">This page comes back by itself once LabKeel is running.</p></div>`
      : `<div><span class="spin big" aria-hidden="true"></span><h2>LabKeel is restarting</h2>
           <p>This page comes back by itself, usually within a few seconds.</p>
           <p class="muted" id="self-wait"></p></div>`;
    document.body.appendChild(el);
    el.tabIndex = -1;
    el.focus();
    const began = Date.now();
    let gone = stopped; // a restart: wait until it has actually gone away before watching for it to return
    const look = async () => {
      let up = false;
      try {
        up = (await fetch("/login", { cache: "no-store", redirect: "manual" })).status < 500;
      } catch {}
      if (!up) gone = true;
      if (up && (gone || Date.now() - began > 20000)) return location.reload();
      const w = el.querySelector("#self-wait");
      if (w && Date.now() - began > 45000)
        w.textContent =
          "It's taking longer than usual. If it doesn't return, run sudo docker compose up -d in LabKeel's folder.";
      setTimeout(look, 2000);
    };
    setTimeout(look, stopped ? 12000 : 2500);
  },
};

let toastTimer = null;
// A moment's message at the bottom. action: {label, run} adds a button, and it stays up longer, and for as long
// as the pointer or keyboard is on it.
function toast(msg, kind = "", action = null) {
  const t = $("#toast");
  t.className = `toast ${kind}`;
  t.textContent = msg;
  if (action) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = action.label;
    b.addEventListener("click", () => {
      t.hidden = true;
      action.run();
    });
    t.append(b);
  }
  t.hidden = false;
  const wait = () => {
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.matches(":hover, :focus-within") ? wait() : (t.hidden = true)), action ? 10000 : 5000);
  };
  wait();
}

// Updating a container from its drawer: pull, re-create, check it works, or go back (see ctrupdate.py)
const CtrUpdate = {
  jobs: {},
  banner(c, job) {
    const steps = job.steps.map(s => `<li>${esc(s.text)}</li>`).join("");
    const head =
      job.state === "running"
        ? `<span class="spin" aria-hidden="true"></span><b>Updating ${esc(dname(c))}…</b>`
        : job.result === "updated"
          ? `<b>Updated</b> to the newest ${esc(job.image)}.`
          : job.result === "current"
            ? `<b>Already up to date.</b>`
            : job.result === "rolled_back"
              ? `<b>The new image didn't work</b> (${esc(job.detail)}), so it's back on the previous one.`
              : `<b>The update stopped:</b> ${esc(job.detail || "")}`;
    const lvl = job.state === "running" || job.result === "updated" || job.result === "current" ? "info" : "bad";
    return `<div class="banner ${lvl}"><div>${head}</div><ol class="upd-steps">${steps}</ol></div>`;
  },
  async start(name) {
    try {
      await apiSend(`/api/containers/${encodeURIComponent(name)}/update`, {});
      this.jobs[name] = { state: "running", steps: [], image: "" };
      this.follow(name);
    } catch (e) {
      if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
    }
  },
  async follow(name) {
    for (;;) {
      try {
        this.jobs[name] = await api(`/api/containers/${encodeURIComponent(name)}/update`);
      } catch {}
      Logs.renderCtl();
      const j = this.jobs[name];
      if (j.state !== "running") {
        if (j.result === "updated") toast(`Updated ${name}`, "good");
        else if (j.result === "current") toast(`${name} was already up to date`);
        else toast(`Updating ${name} didn't work: ${j.detail}`, "bad");
        await loadContainers();
        await loadUpdates();
        // The container list can lag the re-create by a moment: look again shortly, so the badge goes
        for (const ms of [3000, 8000])
          setTimeout(
            () =>
              loadContainers()
                .then(loadUpdates)
                .catch(() => {}),
            ms,
          );
        return;
      }
      await new Promise(r => setTimeout(r, 1500));
    }
  },
};
document.addEventListener("click", e => {
  const b = e.target.closest("[data-ctr-update]");
  if (!b) return;
  const name = b.dataset.ctrUpdate,
    c = S.containers?.items.find(x => x.name === name),
    u = c && cUpdate(c);
  if (!u?.crosses) return CtrUpdate.start(name);
  Confirm.open({
    title: `Update ${dname(c)} to version ${u.major}?`,
    ok: "Update",
    body: `<p>This is a new major version, so it can need changes by hand, and going back afterwards may not work.</p>
      <p>Read its release notes and back up its data first.</p>${u.notes ? `<p><a href="${esc(u.notes)}" target="_blank" rel="noopener noreferrer">Release notes</a></p>` : ""}`,
    onOk: () => CtrUpdate.start(name),
  });
});
