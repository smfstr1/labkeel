// LabKeel dashboard — storage.js (7 of 21; index.html loads them in order).
// The Storage page: pools and drives in a list on the left, and everything about the chosen one on the right
// (a pool's own part is in zfs.js). Also drive care (self-tests, cases) and the step-by-step drive replacement.
"use strict";

function renderStorage() {
  const d = S.storage;
  renderCache();
  if (!d || !SP.here()) return;
  $("#s-errors").innerHTML = (d.errors || []).map(e => `<div class="banner">${esc(e)}</div>`).join("");
  const fs = d.filesystems
    .slice()
    .sort((a, b) => (a.type === "zfs") - (b.type === "zfs") || a.mount.localeCompare(b.mount));
  const hiddenFs = fs.filter(f => f.hidden),
    list = S.showHiddenFs ? fs : fs.filter(f => !f.hidden);
  let fsHtml = list
    .map(f =>
      usageRow({
        name: f.mount,
        sub: `${f.type} · ${f.source}`,
        used: f.used,
        size: f.size,
        pct: f.percent,
        mount: f.mount,
        hidden: f.hidden,
      }),
    )
    .join("");
  if (!fs.length) fsHtml = `<div class="li muted">No filesystems reported.</div>`;
  else if (!list.length) fsHtml = `<div class="li muted">Every filesystem is hidden.</div>`;
  if (hiddenFs.length)
    fsHtml += `<div class="list-more"><span>${S.showHiddenFs ? "Faded ones are hidden. Use the eye to change that." : `${hiddenFs.length} hidden: ZFS datasets share the pool's space, so ones with little in them are left out.`}</span>
    <button class="linkbtn" type="button" id="fs-more">${S.showHiddenFs ? "Done" : `Show ${hiddenFs.length} hidden`}</button></div>`;
  $("#s-fs").innerHTML = fsHtml;
  SP.render();
}

function renderDrives() {
  const d = S.drives;
  if (!d || !SP.here()) return;
  $("#smart-updated").textContent = d.updated ? `Drives checked ${ago(d.updated)}` : "";
  SP.render();
}

/* ---------- drives: helpers ---------- */
function driveKey(x) {
  return x.serial || x.device || "";
}
// A drive can be taken off the dashboard only while nothing uses it: not mounted, and not in a pool.
function driveRemovable(x) {
  return !(x.mounts || []).length && !(x.pools || []).length && !mountsOf(x).length;
}
function hideDrive(key) {
  const x = (S.drives?.items || []).find(d => driveKey(d) === key);
  if (!x) return;
  const name = driveName(x);
  Confirm.open({
    title: `Remove ${name} from the dashboard?`,
    body: `<p class="m-0">LabKeel stops showing this drive, checking its health and alerting about it. <b>Nothing on the drive is touched</b>, and it stays connected to the machine.</p>
      <p class="m-0">It comes back by itself if it's mounted or added to a pool. You can also show it again from the foot of the list.</p>`,
    ok: "Remove from dashboard",
    onOk: async () => {
      try {
        await apiSend("/api/drives/hide", { drive: key });
        if (SP.kind()[0] === "drive") location.hash = "#storage";
        toast(`Removed ${name} from the dashboard`, "good");
        await loadDrives();
      } catch (e) {
        if (!e.cancelled) toast(e.message, "bad");
      }
    },
  });
}
// short label for the pill; the full reason (detail) goes in the summary and the details panel
function driveStatus(x) {
  const detail = (x.issues || [])[0] || "";
  if (x.standby) return { cls: x.status === "bad" || x.status === "warn" ? x.status : "off", text: "Asleep", detail };
  if (x.status === "bad") return { cls: "bad", text: "Failing", detail: detail || "Failing" };
  if (x.status === "warn") {
    const text = /hot/i.test(detail)
      ? "Running hot"
      : /sector/i.test(detail)
        ? "Bad sectors"
        : /CRC|cable/i.test(detail)
          ? "Cable errors"
          : /endurance/i.test(detail)
            ? "Wearing out"
            : "Warning";
    return { cls: "warn", text, detail: detail || text };
  }
  if (x.status === "good") return { cls: "good", text: "Healthy", detail: "" };
  return { cls: "off", text: "Unknown", detail: "" };
}
function driveKind(x) {
  if (x.kind === "nvme") return "NVMe SSD";
  if (x.kind === "ssd") return "SATA SSD";
  if (x.kind === "hdd") return x.rotation ? `Hard drive, ${x.rotation.toLocaleString()} rpm` : "Hard drive";
  return null;
}
function driveWear(x) {
  return x.wear != null ? x.wear : x.life_left != null ? 100 - x.life_left : null;
}
function driveBadSectors(x) {
  return x.reallocated != null || x.pending != null ? (x.reallocated || 0) + (x.pending || 0) : null;
}
function driveHot(x) {
  return x.temp != null && x.temp >= (x.hot_at ?? (x.kind === "nvme" ? 70 : 55));
}
function wearCls(x, w) {
  return w >= (x.wear_bad ?? 90) ? "crit" : w >= (x.wear_warn ?? 70) ? "hot" : "";
}
function mountsOf(x) {
  const all = S.storage?.filesystems || [];
  return (x.mounts || [])
    .filter(m => m !== "[SWAP]")
    .map(m => all.find(f => f.mount === m) || { mount: m })
    .sort((a, b) => (b.size || 0) - (a.size || 0));
}
// a drive's state in its pool, as a badge (null when there's nothing to say)
function zfsState(z) {
  if (!z) return null;
  if (z.replace_role === "new") return { cls: "info", text: "Rebuilding" };
  if (z.replace_role === "old") return { cls: "warn", text: "Being replaced" };
  if (["FAULTED", "UNAVAIL", "REMOVED"].includes(z.state)) return { cls: "bad", text: "Failed" };
  if (z.state === "OFFLINE") return { cls: "warn", text: "Offline" };
  if (z.state === "DEGRADED" || z.errors) return { cls: "warn", text: "ZFS errors" };
  return null;
}
// how a drive is doing, from its health (x) and its place in a pool (m): either can be missing
function driveState(x, m) {
  const zs = zfsState(m);
  if (m?.missing && m.replace_role !== "new")
    return m.replace_role === "old" ? zs : { cls: "bad", text: "Missing", detail: "The server can't see it" };
  if (!x) return zs || { cls: "good", text: "In use" };
  const st = driveStatus(x);
  if (zs && (zs.cls === "bad" || zs.cls === "info" || st.cls !== "bad")) return { ...zs, detail: zs.text };
  return st;
}
// the triangle at the end of a drive or pool: red when a drive has failed and needs replacing, amber for a warning
function tri(cls, label, size = 18) {
  if (cls !== "bad" && cls !== "warn") return "";
  return `<svg class="tri ${cls}" width="${size}" height="${size}" viewBox="0 0 20 20" ${label ? `role="img" aria-label="${esc(label)}"` : 'aria-hidden="true"'}><path class="tri-b" d="M10 2.6 18.3 17H1.7z"/><path class="tri-m" d="M10 8v4.2M10 14.6v.1"/></svg>`;
}
const CHEV = `<svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 4 4 4-4 4"/></svg>`;
const SHIELD = `<svg class="sp-shield" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M10 2.5 16.5 5v4.6c0 4-2.7 6.7-6.5 7.9-3.8-1.2-6.5-3.9-6.5-7.900V5z"/><path d="m7.2 9.8 2 2 3.8-4"/></svg>`;
const safeNote = html => `<p class="sp-safe">${SHIELD}<span>${html}</span></p>`;
// a warning at the top of a pool's or drive's page, with what to do about it
function spBanner(cls, title, text, button = "") {
  return `<div class="sp-ban ${cls}">${cls === "info" ? `<span class="spin" aria-hidden="true"></span>` : tri(cls, "", 24)}<div><b>${title}</b>${text ? `<p>${text}</p>` : ""}</div>${button}</div>`;
}

/* ---------- pools: their names, and what fills them ---------- */
// the name you've given a pool, or its own. Only for showing: everything sent to the server uses the ZFS name.
function poolShown(name) {
  return (S.storage?.pools || []).find(p => p.name === name)?.display || name;
}
const SEG_COLOURS = ["--cpu", "--rx", "--mem", "--s2"];
const segSeen = {};
// each folder keeps its colour, in the list and on the pool's page, for as long as the page is open
function segColour(pool, key) {
  if (key === "\0snaps") return "--tx";
  const seen = (segSeen[pool] ??= []);
  if (!seen.includes(key)) seen.push(key);
  return SEG_COLOURS[seen.indexOf(key)] || "--off";
}
// what's kept straight in a pool, in no dataset of its own: its folders by name once they've been measured
function looseGroups(pool, used, display) {
  const f = S.folders?.[pool]?.items || [],
    rest = used - f.reduce((a, x) => a + x.used, 0);
  const out = f.map(x => ({ key: "/" + x.path, name: x.display || x.path, real: x.path, used: x.used, folder: true }));
  if (!f.length || rest > used * 0.005)
    out.push({ key: "", name: display || (f.length ? "Other files" : "Files not in a dataset"), real: pool, used: Math.max(0, rest) });
  return out;
}
// what fills a pool, biggest first, as far as the list of mounted datasets tells: [{key, name, used}]
function poolGroups(name) {
  const by = {},
    names = {};
  for (const f of S.storage?.filesystems || []) {
    if (f.type !== "zfs" || (f.source !== name && !f.source.startsWith(name + "/"))) continue;
    const key = f.source.split("/")[1] || "";
    by[key] = (by[key] || 0) + (f.used || 0);
    if (f.source.split("/").length <= 2) names[key] = f.display;
  }
  return Object.entries(by)
    .flatMap(([key, used]) => (key ? [{ key, name: names[key] || key, used }] : looseGroups(name, used, names[""])))
    .sort((a, b) => b.used - a.used);
}
// the coloured bar: what fills the space, then what's free. label: said by screen readers
function segBar(pool, groups, used, size, label, big) {
  let left = used;
  const parts = [];
  for (const g of groups) {
    const colour = segColour(pool, g.key),
      n = Math.min(g.used, left);
    if (colour === "--off" || n / size < 0.004) continue;
    parts.push([colour, n]);
    left -= n;
  }
  if (left / size > 0.002) parts.push(["--off", left]);
  return `<span class="segs${big ? " big" : ""}" role="img" aria-label="${esc(label)}">${parts.map(([c, n]) => `<i style="width:${((n / size) * 100).toFixed(2)}%;background:var(${c})"></i>`).join("")}</span>`;
}

/* ---------- the page ---------- */
const byDriveName = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }) || a.key.localeCompare(b.key);
const SP = {
  arg: "", // what's open on the right while the address is #storage:…
  open: {}, // pools you've opened or closed, remembered in this browser
  first: true,
  here() {
    return currentView === "storage" || currentView === "pool";
  },
  // pools and their drives, from storage, drive care and SMART together
  pools() {
    const drives = this.drives();
    const names = S.storage ? S.storage.pools.map(p => p.name) : (S.dc?.pools || []).map(p => p.name);
    return names.map(name => {
      const p = (S.storage?.pools || []).find(q => q.name === name) || {},
        dp = (S.dc?.pools || []).find(q => q.name === name);
      const health = dp?.health || p.health || "UNKNOWN",
        u = p.name ? poolUsage(p) : { used: 0, size: 0, free: 0, pct: 0 };
      const members = dp
        ? dp.members.map(m => {
            const x = m.serial && !m.missing ? drives.find(d => d.serial === m.serial) : null;
            return { key: x ? driveKey(x) : m.guid, name: x ? driveName(x) : m.name, x, m, st: driveState(x, m) };
          })
        : drives
            .filter(x => (x.pools || []).includes(name))
            .map(x => ({ key: driveKey(x), name: driveName(x), x, m: null, st: driveState(x) }));
      members.sort(byDriveName);
      const bad =
        members.some(d => d.st.cls === "bad") ||
        !["ONLINE", "DEGRADED", "UNKNOWN"].includes(health) ||
        (p.errors && p.errors !== "No known data errors");
      const warn = members.some(d => d.st.cls === "warn") || health === "DEGRADED" || u.pct >= 80;
      return { name, show: p.display || name, p, dp, health, u, members, cls: bad ? "bad" : warn ? "warn" : "good" };
    });
  },
  // a drive that has just died can linger in the last health check for a few minutes: ZFS knows better
  drives() {
    const gone = new Set((S.dc?.pools || []).flatMap(p => p.members.filter(m => m.missing).map(m => m.serial)).filter(Boolean));
    return (S.drives?.items || []).filter(x => !gone.has(x.serial));
  },
  // how many drives have failed or need attention, for the menu: the same rule as the triangles
  count() {
    const inPool = this.pools().flatMap(p => p.members),
      keys = new Set(inPool.map(d => d.key)),
      all = [...inPool.map(d => d.st), ...this.drives().filter(x => !keys.has(driveKey(x))).map(x => driveState(x))];
    return { bad: all.filter(s => s.cls === "bad").length, warn: all.filter(s => s.cls === "warn").length };
  },
  // one drive by its key (a serial number, a device or, for one that's missing, ZFS's own number for it)
  find(key) {
    for (const p of this.pools()) {
      const d = p.members.find(x => x.key === key || (x.m && (x.m.guid === key || x.m.serial === key)));
      if (d) return { ...d, pool: p };
    }
    const x = this.drives().find(d => driveKey(d) === key);
    return x ? { key, name: driveName(x), x, m: null, st: driveState(x), pool: null } : null;
  },
  isOpen(p) {
    return this.open[p.name] ?? p.cls !== "good";
  },
  setOpen(name, on) {
    this.open[name] = on;
    store("lk-pools-open", JSON.stringify(this.open));
  },
  // the address says what's open: #storage, #pool:<name>, #storage:drive=<serial>, :replace=<guid>, :new, :add, :space
  route(arg) {
    const was = this.arg;
    this.arg = currentView === "storage" ? arg || "" : "";
    if (this.arg !== was || this.arg.startsWith("new")) {
      const [k, v] = this.kind();
      Replace.stop();
      $("#sp-pane").innerHTML = "";
      this.paneSig = null;
      if (k === "replace" && v) Replace.start(v);
      if (k === "new") NewPool.start(v);
      if (k === "add") AddDrives.start();
    }
    this.render();
    if (currentView === "pool" || this.arg) window.scrollTo(0, 0);
    loadDriveCare(true).catch(() => {});
    if (!S.drives) loadDrives().catch(() => {});
  },
  kind() {
    const i = this.arg.indexOf("=");
    return i < 0 ? [this.arg, ""] : [this.arg.slice(0, i), safeDecode(this.arg.slice(i + 1))];
  },
  render() {
    if (!this.here()) return;
    const [k, key] = this.kind(),
      detail = currentView === "pool" || !!k;
    $("#view-storage").classList.toggle("has-detail", detail);
    $("#view-pool").classList.toggle("hidden", currentView !== "pool");
    $("#sp-space").classList.toggle("hidden", k !== "space");
    $("#sp-pane").classList.toggle("hidden", currentView === "pool" || k === "space");
    if (!S.storage && !S.dc) return;
    const pools = this.pools();
    // with room for both sides, something is always open on the right: a pool that needs you, or the first one
    if (!detail && !narrow() && S.storage) {
      const p = pools.find(q => q.cls === "bad") || pools.find(q => q.cls === "warn") || pools[0];
      if (p || this.drives().length || S.drives?.updated) {
        const x = this.drives()[0];
        location.replace(
          p ? `#pool:${encodeURIComponent(p.name)}` : x ? `#storage:drive=${encodeURIComponent(driveKey(x))}` : "#storage:space",
        );
        return;
      }
    }
    this.renderList(pools, currentView === "pool" ? PoolV.name : null, k === "drive" ? key : null);
    if (k === "drive") this.paint(drivePane(key));
    if (k === "replace" && !key) this.paint(Replace.chooser());
  },
  // the right-hand side, only touched when something in it has changed
  paint({ html, wire }) {
    if (html === this.paneSig || $("#sp-pane").contains(document.activeElement?.closest("input, select"))) return;
    this.paneSig = html;
    const el = $("#sp-pane");
    el.innerHTML = html;
    wire?.(el);
  },

  /* ----- the list ----- */
  row(d, i, sel) {
    const { st, x } = d,
      hot = x && !x.standby && driveHot(x);
    const end =
      st.cls === "bad" || st.cls === "info"
        ? esc(st.text)
        : x?.standby
          ? "Asleep"
          : x?.temp != null
            ? `${x.temp}°C`
            : "";
    return `<button type="button" class="sp-row${d.key === sel ? " on" : ""}" style="--i:${i}" data-go="drive" data-key="${esc(d.key)}"${d.key === sel ? ' aria-current="true"' : ""}>
      <span class="dot ${st.cls === "off" ? "" : st.cls}"></span><span class="nm">${esc(d.name)}</span><span class="end ${st.cls === "bad" ? "tc-bad" : hot ? "tc-warn" : ""}">${end}</span><span class="tri-slot">${tri(st.cls, st.cls === "bad" ? "Needs replacing" : "Needs attention")}</span></button>`;
  },
  renderList(pools, selPool, selDrive) {
    const box = $("#sp-pools"),
      still = this.first; // no opening animation for what was already open when the page loaded
    if (S.storage && S.drives) this.first = false;
    const put = (el, html) => {
      if (el._html !== html) {
        const f = el.contains(document.activeElement) ? document.activeElement.dataset.key : null;
        el.innerHTML = el._html = html;
        if (f) el.querySelector(`[data-key="${CSS.escape(f)}"]`)?.focus();
      }
    };
    for (const el of [...box.children]) if (!pools.some(p => p.name === el.dataset.pool)) el.remove();
    pools.forEach((p, i) => {
      let el = [...box.children].find(e => e.dataset.pool === p.name);
      const fresh = !el;
      if (fresh) {
        el = document.createElement("section");
        el.className = "sp-pool";
        el.dataset.pool = p.name;
        el.innerHTML = `<button type="button" class="sp-ph" data-go="pool" data-key="${esc(p.name)}"></button><div class="bays"><div></div></div>`;
      }
      if (box.children[i] !== el) box.insertBefore(el, box.children[i] || null);
      const head = el.firstElementChild,
        on = this.isOpen(p),
        why = p.cls === "bad" ? "A drive or the pool has failed" : "Needs attention";
      put(
        head,
        `<span class="l1">${CHEV}<b>${esc(p.show)}</b><span class="end ${p.u.pct >= 80 ? "tc-warn" : ""}">${p.u.size ? `${fmtBytes(p.u.free)} free` : ""}</span><span class="tri-slot">${tri(p.cls, why)}</span></span>
         ${p.u.size ? segBar(p.name, poolGroups(p.name), p.u.used, p.u.size, `${Math.round(p.u.pct)}% full`) : ""}`,
      );
      head.setAttribute("aria-expanded", String(on));
      head.classList.toggle("on", p.name === selPool);
      put(
        el.lastElementChild.firstElementChild,
        p.members.map((d, n) => this.row(d, n, selDrive)).join("") +
          `<button type="button" class="sp-row sp-more" style="--i:${p.members.length}" data-go="page" data-key="${esc(p.name)}"><span class="nm">Space, snapshots and upkeep</span>${CHEV}</button>`,
      );
      if (fresh && on && !still) {
        el.offsetHeight; // drawn closed first, so a pool that has just been made opens its bays like any other
        requestAnimationFrame(() => el.classList.add("open"));
      } else el.classList.toggle("open", on);
    });
    if (!pools.length && S.storage)
      box.innerHTML = `<p class="sp-none">${S.dc?.zfs?.available ? `No pools yet. ${S.dc.zfs.write ? "Use + to combine free drives into one, or to import one." : ""}` : ""}</p>`;
    const inPool = new Set(pools.flatMap(p => p.members.map(d => d.key)));
    const rest = this.drives()
      .filter(x => !inPool.has(driveKey(x)))
      .map(x => ({ key: driveKey(x), name: driveName(x), x, st: driveState(x) }))
      .sort(byDriveName);
    const wait = !S.drives?.updated && !S.drives?.items?.length;
    put(
      $("#sp-other"),
      (rest.length ? `<h2>${pools.length ? "Non-RAID drives" : "Drives"}</h2>${rest.map((d, n) => this.row(d, n, selDrive)).join("")}` : "") +
        (!S.drives?.items?.length
          ? `<p class="sp-none">${esc(S.drives?.error || (wait ? "Reading drive health…" : "smartctl didn't report any drives. LabKeel's container needs privileged mode to read them."))}</p>`
          : "") +
        `<button type="button" class="sp-row sp-files${this.arg === "space" ? " on" : ""}" data-go="space" data-key="space"><span class="nm">Filesystems and cache</span>${CHEV}</button>`,
    );
    const gone = S.drives?.hidden || [];
    $("#s-hidden").hidden = !gone.length;
    put(
      $("#s-hidden"),
      gone.length
        ? `${gone.length === 1 ? "1 drive" : `${gone.length} drives`} removed from the dashboard: ${gone
            .map(
              h =>
                `<span class="s-gone"><b>${esc(h.name || h.key)}</b> <button class="linkbtn admin-only" type="button" data-unhide="${esc(h.key)}">Show again</button></span>`,
            )
            .join(", ")}${gone.length > 1 ? ` <button class="linkbtn admin-only" type="button" data-unhide-all>Show all</button>` : ""}`
        : "",
    );
    const paused = S.dc?.paused || [];
    put(
      $("#s-paused"),
      paused.length
        ? `<div class="banner info"><b>Paused while a pool is at risk.</b> ${esc(paused.join(", "))} ${paused.length === 1 ? "starts" : "start"} again by ${paused.length === 1 ? "itself" : "themselves"} once it's healthy.</div>`
        : "",
    );
  },
  pick(kind, key) {
    if (kind === "pool") {
      const p = this.pools().find(q => q.name === key);
      if (!p) return;
      const on = this.isOpen(p);
      // on a phone a tap only opens and closes it; beside the details, the first click also shows the pool
      const chosen = currentView === "pool" && PoolV.name === key;
      this.setOpen(key, narrow() || chosen ? !on : true);
      if (narrow() || chosen) return this.render();
      this.render();
      location.hash = `#pool:${encodeURIComponent(key)}`;
    } else if (kind === "page") location.hash = `#pool:${encodeURIComponent(key)}`;
    else if (kind === "drive") location.hash = `#storage:drive=${encodeURIComponent(key)}`;
    else if (kind === "space") location.hash = "#storage:space";
  },
  // everything that adds or changes storage, under one +
  addMenu(at) {
    const w = S.dc?.zfs?.available && S.dc.zfs.write;
    const go = h => () => (location.hash = h);
    PopMenu.open(
      "Add or manage storage",
      w || !S.dc?.zfs?.available ? "" : `<span class="fm-note"><b>Pool changes are off</b><small>${ON ? "Turn them on at the server itself, with" : "Turn them on with"} LABKEEL_ALLOW_ZFS_CHANGES=1</small></span>`,
      [
        w && { i: "plus", t: "New pool…", n: "Combine free drives", run: go("#storage:new") },
        w && S.storage?.pools.length && { i: "newfolder", t: "Add drives to a pool…", n: "More space or a spare", run: go("#storage:add") },
        w && { i: "down", t: "Import a pool…", n: "From another machine", run: () => ImportV.open() },
        w && null,
        w && S.storage?.pools.length && { i: "move", t: "Replace a drive…", n: "Step by step", run: go("#storage:replace") },
        { i: "search", t: "Look for new drives", n: "After plugging one in", run: () => this.look() },
      ].filter(x => x !== undefined && x !== 0),
      at,
    );
  },
  // checks every drive again, and says whether a new one has turned up
  async look() {
    const b = $("#smart-refresh"),
      had = new Set((S.drives?.items || []).map(driveKey)),
      was = S.drives?.updated;
    if (b.disabled) return;
    b.disabled = true;
    b.textContent = "Checking…";
    toast("Checking the drives…");
    try {
      await api("/api/drives/refresh", { method: "POST" });
      for (let i = 0; i < 12 && S.drives?.updated === was; i++) {
        await new Promise(r => setTimeout(r, 2000));
        await loadDrives();
      }
      const found = (S.drives?.items || []).filter(x => !had.has(driveKey(x)));
      toast(
        found.length ? `Found ${found.map(driveName).join(", ")}` : S.drives?.updated === was ? "Still checking. The list updates by itself." : "Drives checked. No new ones.",
        "good",
      );
    } catch (e) {
      toast(e.message, "bad");
    }
    b.disabled = false;
    b.textContent = "Check again";
  },
  // a pool that has just been disbanded or exported goes from the list straight away
  forget(name) {
    if (S.storage) S.storage.pools = S.storage.pools.filter(p => p.name !== name);
    if (S.dc) S.dc.pools = S.dc.pools.filter(p => p.name !== name);
    delete this.open[name];
    store("lk-pools-open", JSON.stringify(this.open));
  },
};
try {
  const o = JSON.parse(stored("lk-pools-open") || "{}");
  if (o && typeof o === "object" && !Array.isArray(o)) SP.open = o;
} catch {}
store("lk-pools-folded", null); // what the old layout remembered

$("#view-storage").addEventListener("click", e => {
  const g = e.target.closest("[data-go]");
  if (g) return SP.pick(g.dataset.go, g.dataset.key);
  if (e.target.closest("#sp-add")) return SP.addMenu($("#sp-add"));
  const on = e.target.closest("[data-online]");
  if (on) return memberAction(on.dataset.pool, on.dataset.online, "online");
  const r = e.target.closest("[data-replace]");
  if (r) return Replace.open(r.dataset.replace);
  const un = e.target.closest("[data-unhide], [data-unhide-all]");
  if (un) return showDrives(un.dataset.unhide);
});
$("#smart-refresh").addEventListener("click", () => SP.look());
matchMedia("(max-width: 820px)").addEventListener("change", () => SP.render());

/* ---------- scrubs and rebuilds ---------- */
// scrubs and rebuilds: a progress bar while one runs, and a line about the latest one
function scanProgress(sc) {
  if (!sc || !["running", "paused"].includes(sc.state)) return "";
  const what = sc.kind === "resilver" ? "Rebuilding" : "Scrubbing",
    pct = sc.percent ?? 0;
  const right = [
    sc.eta && sc.state === "running" ? `about ${fmtEta(sc.eta)} to go` : "",
    sc.speed && sc.state === "running" ? `${sc.speed.replace(/([KMGT])$/, " $1")}B/s` : "",
  ]
    .filter(Boolean)
    .join(" · ");
  return `<div class="prog pool-scan"><div class="prog-top"><span><b>${what}${sc.state === "paused" ? " (paused)" : ""}</b> · ${pct.toFixed(pct < 10 ? 1 : 0)}% done</span><span>${esc(right)}</span></div>
    <div class="bar" role="progressbar" aria-valuenow="${Math.round(pct)}" aria-valuemin="0" aria-valuemax="100" aria-label="${what}"><i class="${sc.kind === "resilver" ? "warn" : "info"}" style="width:${Math.max(1, pct)}%"></i></div></div>`;
}
function scanText(sc) {
  if (!sc) return null;
  if (sc.state === "never") return "Never scrubbed";
  if (sc.state === "canceled") return "Last scrub was stopped before it finished";
  if (sc.state === "finished" && sc.finished) {
    const errs = sc.errors ? `<b class="tc-bad">${sc.errors} error${sc.errors === 1 ? "" : "s"}</b>` : "no errors";
    return sc.kind === "resilver"
      ? `Last rebuild ${esc(fmtDay(sc.finished))}, ${errs}`
      : `Last scrub ${esc(fmtDay(sc.finished))}, ${errs}`;
  }
  return null;
}

async function showDrives(key) {
  try {
    await apiSend("/api/drives/show", key ? { drive: key } : { all: true });
    toast(key ? "It's back on the dashboard" : "They're back on the dashboard", "good");
    await loadDrives();
  } catch (e) {
    if (!e.cancelled) toast(e.message, "bad");
  }
}

/* ---------- drive care ---------- */
async function loadDriveCare(force) {
  S.dc = await api("/api/drivecare"); // on every page: the menu says when a drive has failed
  if (changed("dc", S.dc) || force) {
    renderOverviewDrives();
    SP.render();
    if (currentView === "pool") PoolV.renderHead();
  }
}
// a drive's place in a pool (from drive care), found by serial number or ZFS guid
function dcMember(serial) {
  for (const p of S.dc?.pools || []) {
    const m = p.members.find(x => x.serial && x.serial === serial);
    if (m) return { pool: p.name, m };
  }
  for (const p of S.dc?.pools || []) {
    const m = p.members.find(x => x.guid === serial);
    if (m) return { pool: p.name, m };
  }
  return null;
}
// sends a drive care action, shows how it went, and refreshes the Storage page
async function dcPost(url, body, okMsg) {
  try {
    await apiSend(url, body || {});
    if (okMsg) toast(okMsg, "good");
    return true;
  } catch (e) {
    if (!e.cancelled) alertBanner(e.message);
    return false;
  } finally {
    await Promise.allSettled([loadDriveCare(true), loadStorage(), loadDrives()]);
    if (currentView === "pool") PoolV.refresh(true);
  }
}
function poolAction(pool, act) {
  if (act === "clear")
    return Confirm.open({
      title: `Clear the error counts on ${pool}?`,
      ok: "Clear errors",
      body: `<p>Do this once you've dealt with the cause, such as a loose cable or a power cut. If the errors come back, the drive itself is the problem.</p>`,
      onOk: () => dcPost(`/api/pools/${encodeURIComponent(pool)}/clear`, {}, "Error counts cleared"),
    });
  const msg = { start: "Scrub started. It runs in the background.", pause: "Scrub paused", stop: "Scrub stopped" }[act];
  if (act === "stop")
    return Confirm.open({
      title: `Stop the scrub of ${pool}?`,
      ok: "Stop scrub",
      body: "<p>Pausing keeps its progress; stopping means the next one starts from the beginning.</p>",
      onOk: () => dcPost(`/api/pools/${encodeURIComponent(pool)}/scrub`, { action: "stop" }, msg),
    });
  return dcPost(`/api/pools/${encodeURIComponent(pool)}/scrub`, { action: act }, msg);
}
function memberAction(pool, guid, action, name, onDone) {
  const url = `/api/pools/${encodeURIComponent(pool)}/members/${encodeURIComponent(guid)}/${action}`;
  if (action === "online")
    return dcPost(url, {}, "Brought back online").then(r => {
      onDone?.();
      return r;
    });
  Confirm.open({
    title: `Take ${name || "this drive"} offline?`,
    ok: "Take offline",
    body: `<p>Pool <b>${esc(pool)}</b> keeps working from its other drives, but has no redundancy until the new drive has rebuilt it.</p>
      <p>If there's a free slot for the new drive, you don't need this: plug the new one in and choose Replace. The pool then stays protected while it rebuilds.</p>`,
    onOk: async () => {
      await dcPost(url, {}, "Taken offline: it's safe to swap");
      onDone?.();
    },
  });
}
function confirmShutdown(why) {
  const host = $("#host-name").textContent;
  Confirm.open({
    title: `Shut down ${host}?`,
    ok: "Shut down",
    body:
      `<p>Everything stops, including this dashboard, and the server <b>stays off until someone presses its power button</b>. Remote access won't work until then.</p>` +
      (why === "swap"
        ? `<p>Swap the drive, turn the server back on, then open this page again to choose the new drive.</p>`
        : ""),
    onOk: async () => {
      try {
        await apiSend("/api/shutdown", { confirm: "shutdown", why });
        $("#global-banner").innerHTML =
          `<div class="banner">Shutting down ${esc(host)}. Turn it back on with its power button.</div>`;
      } catch (e) {
        if (!e.cancelled) alertBanner(`Couldn't shut down: ${e.message}`);
      }
    },
  });
}

/* ---------- what a pool needs, at the top of its page ---------- */
function poolBanners(p) {
  const w = S.dc?.zfs?.write,
    cases = (S.dc?.cases || []).filter(c => c.pool === p.name),
    seen = new Set(cases.flatMap(c => [c.serial, c.guid]).filter(Boolean)),
    out = [];
  for (const c of cases) {
    if (c.stage === "replacing") {
      out.push(
        spBanner(
          "info",
          `Replacing ${esc(c.name)}`,
          "Everything keeps working meanwhile, and you'll get an alert when it's done.",
          `<button class="btn" type="button" data-replace="${esc(c.guid)}">Follow it</button>`,
        ),
      );
      continue;
    }
    const lvl = c.stage === "failing" || c.stage === "offline" ? "warn" : "bad",
      failed = c.stage === "failed" || SP.find(c.guid)?.st.cls === "bad";
    out.push(
      spBanner(
        failed ? "bad" : lvl,
        { failed: `${esc(c.name)} has failed and needs replacing`, offline: `${esc(c.name)} is offline, ready to swap`, failing: `${esc(c.name)} is failing` }[c.stage],
        `${esc(c.reason)}. ${c.stage === "failing" ? "The pool is still protected, but replace it soon." : "The pool keeps working, but isn't fully protected until it's replaced."} Noticed ${ago(c.since)}.`,
        w
          ? (c.stage === "offline"
              ? `<button class="btn" type="button" data-pool="${esc(c.pool)}" data-online="${esc(c.guid)}">Bring back online</button>`
              : "") + `<button class="btn primary" type="button" data-replace="${esc(c.guid)}">Replace it, step by step</button>`
          : "",
      ),
    );
  }
  for (const d of p.members) {
    if (!["bad", "warn"].includes(d.st.cls) || seen.has(d.m?.serial) || seen.has(d.m?.guid) || d.m?.replace_role) continue;
    out.push(
      spBanner(
        d.st.cls,
        d.st.cls === "bad" ? `${esc(d.name)} has a serious problem` : `${esc(d.name)} needs a look`,
        esc((d.x?.issues || []).join(". ") || d.st.detail || d.st.text) + ".",
        `<button class="btn" type="button" data-go="drive" data-key="${esc(d.key)}">See the drive</button>`,
      ),
    );
  }
  if (p.p.errors && p.p.errors !== "No known data errors")
    out.push(spBanner("bad", "Some files are damaged", `${esc(p.p.errors)}. Restore them from a backup, then check the pool for errors again.`));
  if (p.u.pct >= 80)
    out.push(
      spBanner("warn", `${p.u.pct >= 90 ? "Almost" : "Nearly"} full: ${fmtBytes(p.u.free)} left`, "ZFS slows down as a pool fills up. Free some space, or add drives with the + button."),
    );
  return out.join("");
}

/* ---------- step-by-step guides ---------- */
// the numbered steps across the top; now: the step being done (1 is the first), all.length + 1 when finished
function stepper(all, now) {
  return `<ol class="gd-steps">${all
    .map((t, i) => {
      const c = i + 1 < now ? "done" : i + 1 === now ? "now" : "";
      return `<li class="${c}"${c === "now" ? ' aria-current="step"' : ""}><span class="n">${c === "done" ? `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Done"><path d="m3.5 8.3 3 3 6-6.5"/></svg>` : i + 1}</span><span>${t}</span></li>`;
    })
    .join("")}</ol>`;
}
const guideHead = (title, sub, back) =>
  `<div class="gd-head"><div><h2>${title}</h2><p class="muted">${sub}</p></div><a class="btn f-sq" href="${back}" aria-label="Close" title="Close">${ic("close")}</a></div>`;
// one of several choices, as a wide button with a radio mark
const guideOpt = (attr, on, title, text, off) =>
  `<button type="button" class="opt${on ? " on" : ""}" role="radio" aria-checked="${on}" ${attr}${off ? " disabled" : ""}><span class="rad"></span><span><b>${title}</b><small>${text}</small></span></button>`;

// Replacing one drive: Find it, Swap it, Choose, Rebuild. It follows the pool while it's open, so it can be left and
// come back to at any point (after shutting down to swap the drive, say).
const Replace = {
  guid: null,
  step: 0,
  slot: "free",
  pick: null,
  typed: "",
  cands: null,
  timer: null,
  sig: null,
  STEPS: ["Find it", "Swap it", "Choose", "Rebuild"],
  open(guid) {
    location.hash = `#storage:replace=${encodeURIComponent(guid)}`;
  },
  start(guid) {
    Object.assign(this, { guid, step: 0, slot: "free", pick: null, typed: "", cands: null, sig: null, seen: null, busy: false });
    $("#sp-pane").innerHTML = `<p class="muted">Checking the pool…</p>`;
    this.load();
  },
  stop() {
    clearTimeout(this.timer);
    this.timer = this.guid = null;
  },
  find() {
    for (const p of S.dc?.pools || []) {
      const m = p.members.find(x => x.guid === this.guid);
      if (m) return { p, m };
    }
    return {};
  },
  async load() {
    clearTimeout(this.timer);
    const guid = this.guid;
    try {
      const dc = await api("/api/drivecare");
      if (guid !== this.guid) return;
      S.dc = dc;
      const { p } = this.find();
      const cands = p
        ? (await api(`/api/drivecare/candidates?pool=${encodeURIComponent(p.name)}&guid=${encodeURIComponent(guid)}`)).items
        : [];
      if (guid !== this.guid) return;
      this.cands = cands;
      this.err = null;
    } catch (e) {
      if (guid !== this.guid) return;
      this.err = e.message;
    }
    SP.render();
    this.render();
    this.timer = setTimeout(() => this.load(), 4000);
  },
  // choosing which drive to replace, from the + menu: any that need it come first
  chooser() {
    const rows = SP.pools().flatMap(p => p.members.filter(d => d.m && d.m.section === "data" && !d.m.replace_role).map(d => ({ ...d, p })));
    const rank = { bad: 0, warn: 1 };
    rows.sort((a, b) => (rank[a.st.cls] ?? 2) - (rank[b.st.cls] ?? 2));
    const html = `<div class="gd">${guideHead("Replace a drive", "Choose the drive that's coming out", "#storage")}
      <div class="opts">${
        rows
          .map(
            d => `<button type="button" class="opt" data-replace="${esc(d.m.guid)}"><span class="dot ${d.st.cls}"></span><span><b>${esc(d.name)}</b><small>${esc(d.p.show)} · ${esc(d.st.text)}</small></span><span class="tri-slot">${tri(d.st.cls, d.st.cls === "bad" ? "Needs replacing" : "Needs attention")}</span></button>`,
          )
          .join("") || `<p class="muted">There are no drives in a pool.</p>`
      }</div></div>`;
    return { html };
  },
  go(step) {
    this.step = step;
    this.render();
    $("#sp-pane h3")?.focus();
  },
  render() {
    const el = $("#sp-pane");
    if (!this.guid || !el || (this.busy && this.step === 4)) return;
    const { p, m } = this.find();
    const set = html => {
      if (html === this.sig || el.contains(document.activeElement?.closest("input"))) return;
      this.sig = html;
      el.innerHTML = html;
    };
    const err = this.err ? `<div class="banner bad">${esc(this.err)}</div>` : "";
    if (!m) {
      if (!S.dc) return;
      const h = (S.dc.history || []).find(x => x.guid === this.guid),
        pool = S.dc.pools.find(x => x.name === (h?.pool || this.seen?.pool)),
        good = pool?.health === "ONLINE",
        name = h?.name || this.seen?.name || "The drive";
      if (!h && !this.seen) return set(`<div class="gd">${err}${guideHead("Replace a drive", "", "#storage")}<p>That drive isn't part of a pool any more.</p></div>`);
      clearTimeout(this.timer);
      return set(`<div class="gd">${guideHead(`Replace ${esc(name)}`, pool ? `In the pool ${esc(poolShown(pool.name))}` : "", pool ? `#pool:${esc(encodeURIComponent(pool.name))}` : "#storage")}${stepper(this.STEPS, 5)}
        <div class="gd-done ${good ? "" : "warn"}">${SHIELD}<div><h3 tabindex="-1">${esc(name)} has been replaced</h3><p class="muted">${good ? "The pool is healthy and fully protected again." : `The pool is ${esc((pool?.health || "unknown").toLowerCase())}, so something else needs a look.`} It's safe to take the old drive out.</p></div></div>
        <div class="row-acts"><a class="btn primary" href="${pool ? `#pool:${esc(encodeURIComponent(pool.name))}` : "#storage"}">Done</a></div></div>`);
    }
    this.seen = { name: m.name, pool: p.name };
    const failed = ["FAULTED", "UNAVAIL", "REMOVED"].includes(m.state) || m.missing,
      out = failed || m.state === "OFFLINE",
      rebuilding = m.replace_role === "old";
    const d = SP.find(this.guid),
      top = (p.tree || []).find(t => (t.leaves || []).includes(m.guid)),
      alone = top ? top.kind === "disk" : false;
    const cands = this.cands || [],
      usable = cands.filter(c => c.big_enough);
    if (m.replace_role === "new") return set(`<div class="gd">${guideHead(`Replace a drive`, "", "#storage")}<p>${esc(m.name)} is the new drive: the pool is rebuilding onto it.</p>${scanProgress(p.scan)}</div>`);
    if (!this.step) this.step = m.state === "OFFLINE" ? 3 : 1; // it was taken out of use here: carry on from there
    if (rebuilding) this.step = 4;
    if (!this.pick || !usable.some(c => c.serial === this.pick)) this.pick = usable.length === 1 || usable[0]?.blank ? usable[0].serial : null;
    const c = usable.find(x => x.serial === this.pick);
    if (this.step === 4 && !rebuilding && !c) this.step = 3;
    const name = esc(m.name),
      w = S.dc.zfs?.write;
    const btn = (what, label, primary, off) =>
      `<button class="btn${primary ? " primary" : ""}" type="button" data-rp="${what}"${off ? " disabled" : ""}>${label}</button>`;
    let body;
    if (this.step === 1)
      body = `<h3 tabindex="-1">Find this drive in the server</h3><p>Match the serial number on its label, so you pull out the right one.</p>
        <div class="gd-card"><span class="muted">Serial number</span><b class="gd-serial">${esc(m.serial || "Not known")}</b><span class="muted">${esc([m.model, m.size ? fmtBytes(m.size, true, 0) : ""].filter(Boolean).join(", "))}</span>${m.id_path ? `<span class="muted">Slot <span class="mono">${esc(m.id_path)}</span></span>` : ""}${failed && (m.last_disk || m.was) ? `<span class="muted">Last seen as ${esc(m.last_disk || m.was)}</span>` : ""}</div>
        <p>You need a new drive${m.size ? ` of ${fmtBytes(m.size, true, 0)} or more` : " at least as big"}.</p>
        ${safeNote(alone ? driveSafety(d) : `Your files stay available the whole time.${out ? "" : ` ${driveSafety(d)}`}`)}
        <div class="row-acts">${btn("next", "I've found it", 1)}</div>`;
    else if (this.step === 2)
      body = `<h3 tabindex="-1">How will you fit the new drive?</h3><div class="opts" role="radiogroup" aria-label="How you'll fit it">
        ${guideOpt('data-rp="slot" data-arg="free"', this.slot === "free", "There's a free slot", out ? "Plug it in beside the old one." : "Plug it in beside the old one. The pool keeps all its protection. Safest.")}
        ${guideOpt('data-rp="slot" data-arg="same"', this.slot === "same", "It has to go in the same slot", alone ? "Not possible here: this drive holds the only copy of its data, so the pool needs it until the new one is ready." : out ? "The pool has already stopped using it, so you can take it out." : `LabKeel stops using ${name}, then you swap them. The pool has less protection until the rebuild ends.`, alone)}</div>
        ${this.slot === "same" && out ? `<p>Unless the slot is hot-swap, shut the server down first, then power it back on. Come back to this page afterwards and it carries on from here.</p>` : ""}
        <div class="row-acts">${
          this.slot === "free" || out
            ? btn("next", "The new drive is in", 1)
            : btn("offline", `Take ${name} out of use…`, 1)
        }${S.dc.can_power && (this.slot === "free" || out) ? btn("shutdown", "Shut down to fit it…") : ""}${btn("prev", "Back")}</div>`;
    else if (this.step === 3)
      body = `<h3 tabindex="-1">${usable.length > 1 ? "Which is the new drive?" : usable.length ? "Is this the new drive?" : "Waiting for the new drive"}</h3>
        ${
          usable.length
            ? `<div class="opts" role="radiogroup" aria-label="The new drive">${usable
                .map(x =>
                  guideOpt(
                    `data-rp="pick" data-arg="${esc(x.serial)}"`,
                    x.serial === this.pick,
                    `${esc(x.model || "Drive")}, ${fmtBytes(x.size, true, 0)}`,
                    `Serial number <span class="mono">${esc(x.serial || "–")}</span>. ${x.blank ? "Blank." : `<span class="tc-warn">Has data on it: ${esc(x.found.join(", "))}.</span>`}`,
                  ),
                )
                .join("")}</div>`
            : `<p class="waiting"><span class="spin" aria-hidden="true"></span>It appears here as soon as the server sees it.</p>${S.dc.auto_replace ? `<p class="muted">Automatic rebuilding is on: a blank drive at least as big as this one is used straight away.</p>` : ""}`
        }
        ${cands.length > usable.length ? `<p class="muted">Too small: ${cands.filter(x => !x.big_enough).map(x => `${esc(x.model || "a drive")} (${fmtBytes(x.size, true, 0)})`).join(", ")}.</p>` : ""}
        <p class="muted">Only drives that aren't in use are listed. USB drives never are.</p>
        ${!usable.length && out && S.dc.can_power ? `<div class="row-acts">${btn("shutdown", "Shut down to fit it…")}</div>` : ""}
        <div class="row-acts">${btn("next", "Use this drive", 1, !c)}${btn("prev", "Back")}</div>`;
    else if (rebuilding)
      body = `<h3 tabindex="-1">Rebuilding onto the new drive</h3><div class="gd-card">${scanProgress(p.scan) || "<p>Starting…</p>"}</div>${safeNote("Your files are still available. This carries on if you close the page, and you'll get an alert when it's done.")}`;
    else
      body = `<h3 tabindex="-1">Ready to rebuild</h3><dl class="dd-list"><dt>Taking out</dt><dd>${name}${m.serial ? `, <span class="mono">${esc(m.serial)}</span>` : ""}</dd><dt>Putting in</dt><dd>${esc(c.model || "Drive")}, <span class="mono">${esc(c.serial)}</span></dd><dt>Pool</dt><dd>${esc(poolShown(p.name))}</dd></dl>
        ${c.blank ? "" : `<div class="banner bad m-0">This drive has data on it (${esc(c.found.join(", "))}). All of it will be erased.</div><label class="field"><span>Type its serial number, ${esc(c.serial)}, to allow that</span><input class="input mono" id="rp-typed" value="${esc(this.typed)}" autocomplete="off" spellcheck="false"></label>`}
        <p>Everything the old drive held is copied onto the new one. It can take hours, and you can close this page meanwhile.</p>
        <div class="row-acts">${btn("start", "Start rebuilding", 1, !w || (!c.blank && this.typed !== c.serial))}${btn("prev", "Back")}</div>`;
    set(`<div class="gd">${err}${guideHead(`Replace ${name}`, `In the pool ${esc(poolShown(p.name))}`, `#pool:${esc(encodeURIComponent(p.name))}`)}${stepper(this.STEPS, this.step)}<div class="gd-body">${body}</div></div>`);
  },
  async act(what, arg) {
    const { p, m } = this.find();
    if (!m) return;
    if (what === "next") return this.go(this.step + 1);
    if (what === "prev") return this.go(this.step - 1);
    if (what === "slot") this.slot = arg;
    if (what === "pick") {
      if (this.pick !== arg) this.typed = "";
      this.pick = arg;
    }
    if (what === "shutdown") return confirmShutdown("swap");
    if (what === "offline") return memberAction(p.name, m.guid, "offline", m.name, () => this.load());
    if (what === "start") {
      this.busy = true;
      const b = $('[data-rp="start"]');
      b.disabled = true;
      const ok = await dcPost(
        `/api/pools/${encodeURIComponent(p.name)}/replace`,
        { old: m.guid, new: this.pick, confirm: this.typed },
        "Rebuild started",
      );
      this.busy = false;
      if (!ok) b.disabled = false;
      return this.load();
    }
    this.render();
  },
};
$("#sp-pane").addEventListener("click", e => {
  const b = e.target.closest("[data-rp]");
  if (b && !b.disabled) Replace.act(b.dataset.rp, b.dataset.arg);
});
$("#sp-pane").addEventListener("input", e => {
  if (e.target.id !== "rp-typed") return;
  Replace.typed = e.target.value.trim();
  $('[data-rp="start"]').disabled = Replace.typed !== Replace.pick;
});

/* ---------- drive details ---------- */
// every part of a drive's details, ready to lay out: on its own page here, or in the side panel on the Overview
function driveParts(x) {
  const st = driveStatus(x),
    nvme = x.kind === "nvme",
    wear = driveWear(x),
    bad = driveBadSectors(x);
  const row = (k, v, cls = "") => (v == null || v === "" ? "" : `<dt>${k}</dt><dd class="${cls}">${v}</dd>`);
  const sec = (title, body) => (body.trim() ? `<section class="dd-sec"><h3>${title}</h3>${body}</section>` : "");
  const list = rows => (rows.trim() ? `<dl class="dd-list">${rows}</dl>` : "");
  const zeroGood = v => (v == null ? null : v ? "warn" : "");

  let lead;
  if (x.issues && x.issues.length)
    lead = `<div class="dd-issues ${st.cls === "bad" ? "bad" : ""}"><b>${st.cls === "bad" ? "This drive may be failing" : "Worth keeping an eye on"}</b><ul>${x.issues.map(i => `<li>${esc(i)}</li>`).join("")}</ul></div>`;
  else if (x.standby)
    lead = `<p class="dd-note">The drive was asleep at the last check, so the dashboard didn't wake it. ${x.model ? "The figures below are from the last time it was awake." : "It hasn't been awake since the dashboard started, so there's nothing to show yet."}</p>`;
  else if (x.status === "good")
    lead = `<p class="dd-note good">No problems found. The drive's own self-check (SMART) passed.</p>`;
  else lead = `<p class="dd-note">The dashboard couldn't read this drive's health.</p>`;

  const stats = [
    [x.standby || x.temp == null ? "–" : `${x.temp}°C`, "Temperature", !x.standby && driveHot(x) ? "hot" : ""],
    wear != null
      ? [`${wear}%`, "Endurance used", wearCls(x, wear)]
      : [bad != null ? fmtNum(bad) : "–", "Bad sectors", bad ? "hot" : ""],
    [x.power_on_hours != null ? fmtHours(x.power_on_hours) : "–", "Powered on", ""],
    [x.written ? fmtBytes(x.written) : "–", "Data written", ""],
  ];
  const ms = mountsOf(x);
  const usedRows = [
    ...(x.pools || []).map(name => {
      const p = (S.storage?.pools || []).find(q => q.name === name);
      if (!p)
        return `<div class="li">ZFS pool ${esc(name)} <span class="muted">(not imported: Storage → Import a pool)</span></div>`;
      const u = poolUsage(p);
      return usageRow({ name, sub: "ZFS pool", used: u.used, size: u.size, pct: u.pct });
    }),
    ...ms.map(f =>
      f.size
        ? usageRow({ name: f.mount, sub: f.type || "", used: f.used, size: f.size, pct: f.percent })
        : `<div class="li"><span class="mono">${esc(f.mount)}</span></div>`,
    ),
  ].join("");
  const health = nvme
    ? row(
        "Self-check (SMART)",
        x.passed == null ? null : x.passed ? "Passed" : "Failed",
        x.passed === false ? "bad" : "",
      ) +
      row(
        "Available spare",
        x.spare != null
          ? `${x.spare}%${x.spare_threshold != null ? ` <span class="muted">(alert at ${x.spare_threshold}%)</span>` : ""}`
          : null,
      ) +
      row("Media errors", fmtNum(x.media_errors), x.media_errors ? "bad" : "") +
      row(
        "Critical warnings",
        x.critical_warning == null ? null : x.critical_warning ? `Flag ${x.critical_warning}` : "None",
        x.critical_warning ? "bad" : "",
      ) +
      row("Unsafe shutdowns", fmtNum(x.unsafe_shutdowns))
    : row(
        "Self-check (SMART)",
        x.passed == null ? null : x.passed ? "Passed" : "Failed",
        x.passed === false ? "bad" : "",
      ) +
      row("Reallocated sectors", fmtNum(x.reallocated), zeroGood(x.reallocated)) +
      row("Pending sectors", fmtNum(x.pending), zeroGood(x.pending)) +
      row("Uncorrectable sectors", fmtNum(x.uncorrectable), x.uncorrectable ? "bad" : "") +
      row("Cable (CRC) errors", fmtNum(x.crc_errors), zeroGood(x.crc_errors)) +
      (x.life_left != null ? row("Life left", `${x.life_left}%`) : "");
  const usage =
    row("Data written", x.written ? fmtBytes(x.written) : null) +
    row("Data read", x.read ? fmtBytes(x.read) : null) +
    row(
      "Powered on",
      x.power_on_hours != null
        ? `${fmtNum(x.power_on_hours)} hours <span class="muted">(${fmtHours(x.power_on_hours)})</span>`
        : null,
    ) +
    row("Power cycles", fmtNum(x.power_cycles));
  const identity =
    row("Model", x.model ? esc(x.model) : null) +
    row("Serial number", x.serial ? `<span class="mono">${esc(x.serial)}</span>` : null) +
    row("Firmware", x.firmware ? esc(x.firmware) : null) +
    row("Capacity", x.capacity ? fmtBytes(x.capacity, true, 0) : null) +
    row("Type", driveKind(x)) +
    row("Device", `<span class="mono">${esc(x.block_path || x.device || "")}</span>`);

  // in a pool: ZFS's view, and the swap tools
  const zm = x.serial ? dcMember(x.serial) : null;
  let poolSec = "";
  if (zm) {
    const m = zm.m,
      zs = zfsState(m),
      failed = ["FAULTED", "UNAVAIL", "REMOVED"].includes(m.state);
    const acts = m.replace_role
      ? `<button class="btn small" type="button" data-dd-replace>Follow the rebuild</button>`
      : (m.state === "OFFLINE"
          ? `<button class="btn small" type="button" data-dd-online>Bring back online</button>`
          : !failed
            ? `<button class="btn small" type="button" data-dd-offline>Take offline to swap…</button>`
            : "") +
        `<button class="btn small" type="button" data-dd-replace>Replace…</button>` +
        (m.errors ? `<button class="btn small" type="button" data-dd-clear>Clear its errors…</button>` : "");
    poolSec = sec(
      `In pool ${esc(zm.pool)}`,
      list(
        row(
          "State",
          zs ? `<span class="tag ${zs.cls === "info" ? "" : zs.cls}">${esc(zs.text)}</span>` : "In use, no problems",
        ) +
          row("ZFS errors", `${m.read} read · ${m.write} write · ${m.cksum} checksum`, m.errors ? "warn" : "") +
          row("Group", m.group ? esc(m.group) : null) +
          row("Slot", m.id_path ? `<span class="mono">${esc(m.id_path)}</span>` : null),
      ) + `<div class="dd-actions">${acts}</div>`,
    );
  }
  // self-tests
  const t = x.self_test,
    mins = k =>
      t?.minutes?.[k]
        ? ` (about ${t.minutes[k] >= 90 ? `${Math.round(t.minutes[k] / 60)} h` : `${t.minutes[k]} min`})`
        : "";
  const tstatus = t?.running
    ? `<p class="dd-note">A self-test is running${t.percent != null ? `: ${t.percent}% done` : ""}. The drive keeps working meanwhile.</p>`
    : t?.last
      ? `<p class="dd-note ${t.last.passed ? "good" : ""}">Last test: ${esc(t.last.type || "self-test")}, ${esc((t.last.result || "").replace(/^./, c => c.toLowerCase()))}${t.last.hours != null ? ` (${fmtNum(t.last.hours)} hours into its life)` : ""}.</p>`
      : `<p class="dd-note">No self-test recorded${x.standby ? " (it's asleep; a test wakes it)" : ""}.</p>`;
  const testSec = x.device
    ? sec(
        "Self-test",
        `${tstatus}<div class="dd-actions">
      <button class="btn small" type="button" data-selftest="short"${t?.running ? " disabled" : ""}>Run a short test${mins("short")}</button>
      <button class="btn small" type="button" data-selftest="long"${t?.running ? " disabled" : ""}>Run a long test${mins("long")}</button></div>`,
      )
    : "";

  return {
    st,
    lead,
    stats:
      x.standby && !x.model
        ? ""
        : `<div class="dd-stats">${stats.map(([v, l, c]) => `<div class="dd-stat ${c}"><b>${esc(v)}</b><small>${esc(l)}</small></div>`).join("")}</div>`,
    wear:
      wear != null
        ? `<div class="dd-wear"><div class="wear-label"><span>Endurance used</span><span>${wear}% of its rated lifetime writes</span></div><div class="bar"><i class="${{ crit: "bad", hot: "warn" }[wearCls(x, wear)] || ""}" style="width:${Math.max(wear, 1)}%"></i></div></div>`
        : "",
    used: sec("Used for", usedRows ? `<div class="list">${usedRows}</div>` : `<p class="dd-note">Not part of a pool and not mounted.</p>`),
    pool: poolSec,
    health: sec("Health", list(health)),
    test: testSec,
    usage: sec("Usage", list(usage)),
    identity: sec("Identity", list(identity)),
  };
}
// the buttons inside those parts; after: what to do once one of them has changed something
function wireDrive(root, x, after) {
  const key = driveKey(x),
    zm = x.serial ? dcMember(x.serial) : null;
  root.querySelectorAll("[data-selftest]").forEach(b =>
    b.addEventListener("click", async () => {
      b.disabled = true;
      try {
        await api("/api/drives/selftest", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ drive: key, test: b.dataset.selftest }),
        });
        toast(`${b.dataset.selftest === "long" ? "Long" : "Short"} self-test started on ${driveName(x)}`, "good");
        setTimeout(after, 12000);
      } catch (e) {
        alertBanner(e.message);
        b.disabled = false;
      }
    }),
  );
  if (zm) {
    root.querySelector("[data-dd-replace]")?.addEventListener("click", () => Replace.open(zm.m.guid));
    root
      .querySelector("[data-dd-online]")
      ?.addEventListener("click", () => memberAction(zm.pool, zm.m.guid, "online", driveName(x), after));
    root
      .querySelector("[data-dd-offline]")
      ?.addEventListener("click", () => memberAction(zm.pool, zm.m.guid, "offline", driveName(x), after));
    root.querySelector("[data-dd-clear]")?.addEventListener("click", () =>
      Confirm.open({
        title: `Clear ${driveName(x)}'s error counts?`,
        ok: "Clear errors",
        body: "<p>Do this once you've dealt with the cause. If the errors come back, the drive itself is the problem.</p>",
        onOk: async () => {
          await dcPost(`/api/pools/${encodeURIComponent(zm.pool)}/clear`, { guid: zm.m.guid }, "Error counts cleared");
          after();
        },
      }),
    );
  }
}
// the same details in the side panel, opened from the Overview
function openDrive(key) {
  const x = (S.drives?.items || []).find(d => driveKey(d) === key);
  if (!x) return;
  const p = driveParts(x),
    again = async () => {
      await loadDrives();
      if (!$("#drawer").hidden && $("#dd-rename")) openDrive(key);
    };
  Drawer.open(
    driveName(x),
    `<span class="pill ${p.st.cls}">${esc(p.st.text)}</span>`,
    `<a class="btn" href="#storage:drive=${esc(encodeURIComponent(key))}">Open in Storage</a><button class="btn admin-only" type="button" id="dd-rename">${ICON_PEN} Rename</button>`,
    `<div class="dd">${p.lead}${p.stats}${p.wear}${p.used}${p.pool}${p.health}${p.test}${p.usage}${p.identity}</div>`,
  );
  $("#dd-rename").addEventListener("click", () =>
    Rename.open(
      "drives",
      key,
      x.display || x.label,
      async shown => {
        $("#drawer-title").textContent = shown;
        await loadDrives();
      },
      driveDev(x),
    ),
  );
  wireDrive($("#drawer-body"), x, again);
}

/* ---------- a drive's page ---------- */
// what happens to the data if this drive goes, from the group it's in
function driveSafety(d) {
  if (!d.pool)
    return (d.x?.mounts || []).length
      ? "There is no second copy of this drive, so keep a backup of anything on it that matters."
      : "Nothing is using it. You can add it to a pool.";
  if (!d.m || d.m.section !== "data") return "It holds no files of its own, so losing it loses nothing.";
  const top = (d.pool.dp?.tree || []).find(t => (t.leaves || []).includes(d.m.guid)),
    others = (top?.leaves?.length || 1) - 1;
  if (!top) return "";
  if (d.pool.health !== "ONLINE") return "The pool is already missing some of its protection, so take care with its other drives.";
  if (top.kind === "mirror") return others === 1 ? "The other drive in its mirror holds a full copy." : `The other ${others} drives in its mirror each hold a full copy.`;
  if (/^raidz|^draid/.test(top.kind)) return `If it fails, the other ${others} drives can rebuild everything on it.`;
  return "There is no second copy of this drive: if it fails, everything in the pool is lost. Keep a backup.";
}
function drivePane(key) {
  const d = SP.find(key),
    w = S.dc?.zfs?.write;
  if (!d) return { html: `<p class="muted">${S.drives && S.dc ? "That drive isn't here any more." : "Loading…"}</p>` };
  const { x, m, st, pool } = d;
  const P = x ? driveParts(x) : null;
  const pooled = m && (m.section === "data" || m.replace_role);
  let ban = "";
  const rep = w && pooled ? `<button class="btn primary" type="button" data-replace="${esc(m.guid)}">${m.replace_role ? "Follow the rebuild" : "Replace it, step by step"}</button>` : "";
  if (m?.replace_role) ban = spBanner("info", m.replace_role === "new" ? "The pool is rebuilding onto this drive" : "This drive is being replaced", "Everything keeps working meanwhile.", rep);
  else if (st.cls === "bad" || st.cls === "warn") {
    const issues = [...(x?.issues || []), m?.errors ? `ZFS counted ${m.read} read, ${m.write} write and ${m.cksum} checksum errors` : "", !x && st.detail ? st.detail : ""].filter(Boolean);
    const off = m?.state === "OFFLINE";
    ban = spBanner(
      st.cls,
      st.cls === "bad" ? (pooled ? (st.text === "Failing" ? "Replace this drive now" : "This drive has failed and needs replacing") : "This drive is failing") : off ? "This drive has been taken out of use" : /sectors|Wearing/.test(st.text) ? "Plan to replace this drive soon" : "Keep an eye on this drive",
      esc(issues.join(". ") || st.text) + ".",
      off ? `<button class="btn" type="button" data-pool="${esc(pool.name)}" data-online="${esc(m.guid)}">Bring back online</button>${rep}` : rep,
    );
  }
  const kv = (k, v, cls = "") => (v ? `<dt>${k}</dt><dd class="${cls}">${v}</dd>` : "");
  const html = `<div class="sp-d">
    <div class="sp-title"><h2><button type="button" class="sp-name" data-dp="rename" title="Rename">${esc(d.name)}${ICON_PEN}</button></h2><span class="pill ${st.cls === "off" ? "" : st.cls}">${esc(st.text)}</span>${pool ? `<a class="muted" href="#pool:${esc(encodeURIComponent(pool.name))}">in ${esc(pool.show)}</a>` : ""}</div>
    ${ban}
    ${!ban && P ? P.lead : ""}
    ${safeNote(driveSafety(d))}
    ${P?.stats || ""}
    <div class="row-acts admin-only">
      ${w && !pool && !x.mounts?.length ? `<button class="btn primary" type="button" data-dp="pool">Make a pool with it…</button>` : ""}
      ${rep && !ban ? `<button class="btn" type="button" data-replace="${esc(m.guid)}">Replace…</button>` : ""}
      ${x?.device ? `<button class="btn" type="button" data-selftest="short"${x.self_test?.running ? " disabled" : ""}>${x.self_test?.running ? "Test running…" : "Test it now"}</button>` : ""}
      ${x && driveRemovable(x) ? `<button class="btn" type="button" data-dp="hide">Remove from the dashboard…</button>` : ""}
    </div>
    <dl class="dd-list">${kv("Model", esc(x?.model || m?.model || ""))}${kv("Size", x?.capacity || m?.size ? fmtBytes(x?.capacity || m.size, true, 0) : "")}${kv("Serial number", x?.serial || m?.serial ? `<span class="mono">${esc(x?.serial || m.serial)}</span>` : "")}${kv(x ? "System name" : "Last seen as", x ? `<span class="mono">${esc(driveDev(x))}</span>` : esc(m?.last_disk || m?.was || ""), "")}</dl>
    ${P ? `<details class="sp-all" data-dp-all${S.spAll ? " open" : ""}><summary>All health readings</summary><div class="dd">${P.wear}${P.used}${P.pool}${P.health}${P.test}${P.usage}${P.identity}</div></details>` : ""}
  </div>`;
  const wire = root => {
    root.querySelector("[data-dp=pool]")?.addEventListener("click", () => (location.hash = `#storage:new=${encodeURIComponent(x.serial || "")}`));
    root.querySelector("[data-dp=hide]")?.addEventListener("click", () => hideDrive(key));
    root.querySelector("[data-dp=rename]").addEventListener("click", () => {
      if (lookOnly()) return;
      if (!x) return toast("It can be renamed once the server can see it");
      Rename.open("drives", driveKey(x), driveName(x), () => loadDrives(), driveDev(x));
    });
    root.querySelector("[data-dp-all]")?.addEventListener("toggle", e => (S.spAll = e.target.open));
    if (x) wireDrive(root, x, () => loadDrives());
  };
  return { html, wire };
}

$("#s-fs").addEventListener("click", async e => {
  if (e.target.closest("#fs-more")) {
    S.showHiddenFs = !S.showHiddenFs;
    return renderStorage();
  }
  const b = e.target.closest("[data-fs-mount]");
  if (!b) return;
  b.disabled = true;
  try {
    await api("/api/filesystems/visibility", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mount: b.dataset.fsMount, visible: b.dataset.visible === "true" }),
    });
    await loadStorage();
  } catch (err) {
    alertBanner(`Couldn't change that: ${err.message}`);
    b.disabled = false;
  }
});

/* ---------- the ZFS memory cache: how full it is, and its limit ---------- */
function renderCache() {
  const m = S.sys?.memory;
  const has = !!(m && m.zfs_cache != null && m.zfs_cache_limit);
  $("#s-cache-sec").classList.toggle("hidden", !has);
  if (!has || !SP.here()) return;
  const pct = Math.min(100, (m.zfs_cache / m.zfs_cache_limit) * 100);
  const html = `<div class="usage"><span class="nm">ZFS cache<small>${Math.round((m.zfs_cache / m.total) * 100)}% of this server's memory</small></span>
    <span class="nums">${fmtBytes(m.zfs_cache, false)} of its ${fmtBytes(m.zfs_cache_limit, false, 0)} limit</span>
    <span class="bar"><i style="width:${Math.max(pct, 1)}%"></i></span></div>`;
  if ($("#s-cache").innerHTML !== html) $("#s-cache").innerHTML = html;
  const tools = S.dc?.zfs?.write
    ? `<button class="btn small" type="button" id="s-cache-limit">Change limit…</button>`
    : "";
  if ($("#s-cache-tools").innerHTML !== tools) $("#s-cache-tools").innerHTML = tools;
}
const CacheLimit = {
  GIB: 1024 ** 3,
  async open() {
    let d;
    try {
      d = await api("/api/zfs/cache");
    } catch (e) {
      return toast(e.message, "bad");
    }
    const gb = n => +(n / this.GIB).toFixed(1),
      lo = Math.ceil(d.smallest / this.GIB),
      hi = Math.floor(d.largest / this.GIB);
    Confirm.open({
      title: "Memory cache limit",
      ok: "Set limit",
      safe: true,
      body: `<p class="m-0">The cache holds <b>${fmtBytes(d.size, false)}</b> now and may grow to <b>${fmtBytes(d.limit, false, 0)}</b>${d.auto ? " (ZFS chose that itself)" : ""}.</p>
        <label class="field"><span>Limit</span><select class="input" id="cl-mode"><option value="set">A size I choose</option><option value="auto"${d.auto ? " selected" : ""}>Automatic: let ZFS decide</option></select></label>
        <label class="field" id="cl-size-wrap"><span>Size in GB (${lo} to ${hi})</span><input class="input" id="cl-size" type="number" inputmode="decimal" min="${lo}" max="${hi}" step="1" value="${gb(d.limit)}"></label>
        <p class="st-note m-0">A smaller cache frees memory, and files you open often (photos, databases) are read from the drives more. Playing films isn't affected. It applies straight away, shrinks over a minute or so, and is kept after a restart.</p>
        ${d.saved != null && d.saved !== d.limit && !d.auto ? `<p class="st-note m-0">After a restart it's currently set to return to ${fmtBytes(d.saved, false, 0)}. Setting a limit here fixes that.</p>` : ""}`,
      onOk: async () => {
        const auto = $("#cl-mode").value === "auto",
          size = parseFloat($("#cl-size").value);
        if (!auto && !(size >= lo && size <= hi)) return toast(`Choose a size from ${lo} to ${hi} GB`, "bad");
        try {
          const r = await apiSend("/api/zfs/cache", { limit: auto ? 0 : Math.round(size * this.GIB) });
          toast(
            r.saved
              ? `Cache limit set to ${auto ? "automatic" : `${size} GB`}`
              : "The limit is set for now, but couldn't be saved for the next restart. The activity log says why.",
            r.saved ? "good" : "bad",
          );
          if (S.sys?.memory && r.limit) S.sys.memory.zfs_cache_limit = r.limit; // shown now; the next reading brings the rest
          renderCache();
        } catch (e) {
          if (!e.cancelled) toast(e.message, "bad");
        }
      },
    });
    const sync = () => $("#cl-size-wrap").classList.toggle("hidden", $("#cl-mode").value === "auto");
    $("#cl-mode").addEventListener("change", sync);
    sync();
  },
};
$("#s-cache-tools").addEventListener("click", e => {
  if (e.target.closest("#s-cache-limit")) CacheLimit.open();
});
