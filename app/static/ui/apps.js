// LabKeel dashboard — apps.js (10 of 21; index.html loads them in order).
// The Apps page: your apps, a catalogue of popular ones to install, and the window that installs one a step at a
// time (where its data lives, your folders, then a check of everything LabKeel has filled in), shows how it's
// going, and shows the details of one you have. The server side is app/apps.py.
"use strict";

// how far along an add is, from the steps the server has finished: the furthest one that matches
const APP_STEPS = [
  [/^Added to Services/, 5],
  [/^(It answers|Tailscale serves)/, 4],
  [/^(Started it|Its containers are running)/, 3],
  [/^Downloaded/, 2],
  [/^Wrote the compose file/, 1],
];
const DARK_LOGOS = ["owncloud", "vaultwarden", "paperless"]; // these get a light plate, so they show on dark themes

const Apps = {
  data: null,
  cat: "All",
  q: "",
  html: {}, // what each part of the page last showed, so a part is only redrawn when it has changed
  logoUrl(id) {
    return `/api/apps/logo/${encodeURIComponent(id)}`;
  },
  app(id) {
    return this.data?.catalogue.find(a => a.id === id);
  },
  logo(id, name = "", cls = "") {
    if (this.app(id))
      return `<span class="as-logo ${cls}${DARK_LOGOS.includes(id) ? " light" : ""}" aria-hidden="true"><img src="${esc(this.logoUrl(id))}" alt=""></span>`;
    return `<span class="as-logo mono ${cls}" style="--h:${SvcView.hue(name)}" aria-hidden="true">${esc((name.trim()[0] || "?").toUpperCase())}</span>`;
  },
  link(a) {
    const w = a.web;
    return w ? `${w.scheme || "http"}://${w.host || location.hostname}:${w.port}${w.path || ""}` : null;
  },
  async load() {
    try {
      this.data = await api("/api/apps");
    } catch (e) {
      this.html = {};
      $("#apps-grid").innerHTML = `<div class="banner bad"><div>${esc(e.message)}</div></div>`;
      return;
    }
    this.render();
    AppCount.load().catch(() => {});
    for (const slug of Object.keys(this.data.jobs || {}))
      if (this.data.jobs[slug].state === "running") this.follow(slug);
  },
  // every app that's here: the ones added on this page, and the ones LabKeel can see running
  mine() {
    const d = this.data,
      out = [];
    const ctr = name => ownContainers().find(c => c.name === name);
    for (const [slug, a] of Object.entries(d.added || {}))
      out.push({ key: slug, slug, id: a.app, name: a.name, c: ctr(a.container), added: a, url: this.link(a) });
    for (const a of d.catalogue) {
      if (!a.running_as || out.some(m => m.added?.container === a.running_as)) continue;
      const c = ctr(a.running_as),
        web = a.ports.find(p => p.web),
        port = c?.ports?.find(p => String(p.container).endsWith("/tcp"))?.host || (a.host_network && web?.default);
      const known = (S.services?.items || []).find(s => s.container === a.running_as)?.url;
      const url = known || (web && port ? `http://${location.hostname}:${port}` : null);
      out.push({ key: `running:${a.id}`, id: a.id, name: a.name, c, url });
    }
    for (const m of out) m.update = !!m.c && cUpdate(m.c)?.status === "update";
    return out.sort((x, y) => !!y.added - !!x.added || y.update - x.update || x.name.localeCompare(y.name));
  },
  state(m) {
    if (m.update) return `<small class="as-upd">Update ready</small>`;
    if (!(ON ? S.own?.containers : S.containers)) return "<small>&nbsp;</small>"; // not known yet
    const up = m.c?.state === "running";
    return `<small><span class="dot ${up ? "good" : "bad"}"></span>${up ? "Running" : "Stopped"}</small>`;
  },
  put(sel, html) {
    if (this.html[sel] === html) return;
    this.html[sel] = html;
    const el = $(sel),
      at = el.scrollLeft;
    el.innerHTML = html;
    el.scrollLeft = at;
  },
  render() {
    const d = this.data;
    if (!d) return;
    this.put(
      "#apps-off",
      d.available
        ? ""
        : `<div class="banner info"><div><b>Have a look round; installing is switched off.</b> ${esc(d.why_not || "")}</div></div>`,
    );

    // your apps, with any being added or removed first
    const mine = this.mine(),
      jobs = Object.entries(d.jobs || {}).filter(([, j]) => j.state === "running" || j.state === "failed");
    const tiles = jobs.map(([slug, j]) => {
      const st =
        j.state === "failed"
          ? `<small class="as-bad">Didn't work</small>`
          : `<small><span class="spin" aria-hidden="true"></span>${j.kind === "remove" ? "Removing" : "Installing"}</small>`;
      return `<button class="as-app" type="button" data-app-job="${esc(slug)}">${this.logo(j.app, j.name || slug)}<span class="t"><b>${esc(j.name || slug)}</b>${st}</span></button>`;
    });
    for (const m of mine)
      if (!jobs.some(([slug]) => slug === m.slug))
        tiles.push(
          `<button class="as-app" type="button" data-app-mine="${esc(m.key)}">${this.logo(m.id, m.name)}<span class="t"><b>${esc(m.name)}</b>${this.state(m)}</span></button>`,
        );
    $("#apps-mine-wrap").hidden = !tiles.length;
    this.put("#apps-mine", tiles.join(""));

    // more to install: what you haven't got, or anything at all that matches a search
    const q = this.q.trim().toLowerCase(),
      got = new Set(mine.map(m => m.id)),
      free = d.catalogue.filter(a => !got.has(a.id));
    const cats = ["All", ...d.categories.filter(c => free.some(a => a.category === c))];
    if (!cats.includes(this.cat)) this.cat = "All";
    this.put(
      "#apps-cats",
      cats
        .map(
          c =>
            `<button type="button" class="chip" data-cat="${esc(c)}" aria-pressed="${!q && c === this.cat}">${esc(c)}</button>`,
        )
        .join(""),
    );
    const shown = q
      ? d.catalogue.filter(a => `${a.name} ${a.short} ${a.description} ${a.category}`.toLowerCase().includes(q))
      : free.filter(a => this.cat === "All" || a.category === this.cat);
    this.put(
      "#apps-grid",
      shown
        .map(a => {
          const m = mine.find(x => x.id === a.id);
          return `<div class="as-card">${this.logo(a.id)}<div class="t"><b>${esc(a.name)}</b><p>${esc(a.short)}</p></div>${
            m
              ? `<button class="btn" type="button" data-app-mine="${esc(m.key)}" aria-label="View ${esc(a.name)}">View</button>`
              : `<button class="btn primary" type="button" data-app-add="${esc(a.id)}" aria-label="Install ${esc(a.name)}">Install</button>`
          }</div>`;
        })
        .join("") ||
        `<p class="muted m-0">${q ? "Nothing here matches that." : "You have everything in the list."}</p>`,
    );
  },
  // keep up with an add or a remove until it's finished
  async follow(slug) {
    if (this.following?.has(slug)) return;
    (this.following ||= new Set()).add(slug);
    try {
      for (;;) {
        await new Promise(r => setTimeout(r, 1000));
        let j;
        try {
          j = await api(`/api/apps/job/${encodeURIComponent(slug)}`);
        } catch {
          continue;
        }
        this.data.jobs = { ...(this.data.jobs || {}), [slug]: j };
        if (j.state !== "running") {
          await (ON ? loadOwn : loadContainers)().catch(() => {}); // first, so the page shows the new containers running
          await Promise.all([this.load(), loadServices(true).catch(() => {})]);
          if (AppWin.job === slug && $("#app-win").open) AppWin.draw();
          else if (j.state === "done")
            toast(`${j.name || slug} ${j.kind === "remove" ? "removed" : "is ready"}`, "good");
          else toast(`${j.name || slug}: that didn't work`, "bad");
          break;
        }
        if (currentView === "apps") this.render();
        if (AppWin.job === slug && $("#app-win").open) AppWin.draw();
      }
    } finally {
      this.following.delete(slug);
    }
  },
  started(slug, job) {
    this.data.jobs = { ...(this.data.jobs || {}), [slug]: { state: "running", steps: [], ...job } };
    this.render();
    this.follow(slug);
  },
  async remove(slug) {
    const a = this.data.added[slug];
    const ok = await confirmAsync(
      `Remove ${a.name}?`,
      `<p class="m-0">This stops and removes its containers (<code>docker compose down</code>). Its folder <code>${esc(a.dir)}</code>, with its settings and data, stays where it is${a.data ? `, and so does its data in <code>${esc(a.data)}</code>` : ""}.</p>`,
      "Remove",
    );
    if (!ok) return;
    try {
      await apiSend(`/api/apps/${encodeURIComponent(slug)}/remove`, {});
      $("#app-win").close();
      this.started(slug, { kind: "remove", name: a.name, app: a.app });
    } catch (e) {
      if (!e.cancelled) toast(e.message, "bad");
    }
  },
  // your own compose file
  custom() {
    $("#app-form").reset();
    $("#app-error").hidden = true;
    $("#app-ok").disabled = !this.data.available;
    $("#app-ok").title = this.data.available ? "" : this.data.why_not || "";
    $("#app-dlg").showModal();
  },
  async addCustom() {
    const f = $("#app-form"),
      btn = $("#app-ok");
    btn.disabled = true;
    try {
      const values = Object.fromEntries(["name", "web_port", "compose"].map(k => [k, f.elements[k].value]));
      const r = await apiSend("/api/apps/add", { app: "custom", values });
      $("#app-dlg").close();
      this.started(r.slug, { name: values.name });
      AppWin.showJob(r.slug);
    } catch (e) {
      if (!e.cancelled) {
        $("#app-error").textContent = e.message;
        $("#app-error").hidden = false;
      }
    } finally {
      btn.disabled = !this.data.available;
    }
  },
};

// ---------- beside Apps in the menu: how many have an update ready or, if you'd rather (Settings, Looks), how many
// are running. The server counts, so it's right on every page and with another machine chosen.
const AppCount = {
  data: null,
  running: () => stored("hd-apps-running") === "1",
  async load() {
    this.data = await api("/api/apps/count", { here: true });
    this.render();
  },
  render() {
    const n = $("#nav-apps"),
      on = this.running(),
      d = this.data,
      many = d ? (on ? d.running : d.updates) : 0,
      word = on ? "running" : many === 1 ? "update" : "updates";
    n.classList.toggle("quiet", on);
    const html = many ? `${many}<span class="w"> ${word}</span>` : "";
    if (n.innerHTML !== html) n.innerHTML = html;
  },
  set(on) {
    store("hd-apps-running", on ? "1" : null);
    this.render();
  },
};

// ---------- the window: installing an app, how it's going, or one you have
const AppWin = {
  s: null, // the choices for the app being installed
  job: null, // the add or remove being shown
  key: null, // the app of yours being shown
  file: null, // its compose file, once asked for

  show() {
    const w = $("#app-win");
    this.draw();
    if (!w.open) w.showModal();
    w.focus();
  },
  showJob(slug) {
    Object.assign(this, { job: slug, key: null });
    this.show();
  },
  showMine(key) {
    Object.assign(this, { key, job: null, s: null, file: null });
    this.show();
  },

  // ---------- installing: everything starts filled in
  start(id) {
    const d = Apps.data,
      a = Apps.app(id),
      names = Apps.mine().map(m => m.name.toLowerCase());
    let name = a.name;
    for (let n = 2; names.includes(name.toLowerCase()) || d.added?.[slugify(name)]; n++) name = `${a.name} ${n}`;
    const taken = { tcp: new Set(d.busy_ports?.tcp), udp: new Set(d.busy_ports?.udp) };
    const ports = {};
    let moved = null;
    for (const p of a.ports) {
      const busy = taken[p.proto === "udp" ? "udp" : "tcp"];
      let n = p.default;
      while (!p.fixed && busy.has(n) && n < 65535) n++;
      busy.add(n);
      ports[p.i] = n;
      if (p.web && n !== p.default) moved = p.default;
    }
    const best = d.storage.best?.[a.library ? "library" : "small"] || "default";
    const exists = {},
      folders = {};
    for (const f of a.folders)
      if (!f.default) {
        const g = d.folders?.[f.key];
        folders[f.key] = g?.path || "";
        if (g) exists[g.path] = g.exists;
      }
    const host = location.hostname;
    this.s = {
      id,
      a,
      name,
      ports,
      moved,
      folders,
      exists,
      best,
      step: 0,
      place: best,
      all: false,
      own: !!d.storage.zfs_write,
      limit: false,
      amount: a.library ? 500 : 20,
      unit: "G",
      reserve: false,
      fields: Object.fromEntries(
        a.fields.map(f => [f.key, f.default || (f.secret && !f.optional ? this.password() : "")]),
      ),
      https: d.https?.tailscale ? "tailscale" : "self-signed",
      address: /^[a-z0-9.-]+$/i.test(host) ? host : d.https_default_address || "",
      eula: false,
      edit: {},
      browse: null,
      check: null,
      err: "",
    };
    Object.assign(this, { job: null, key: null });
    this.show();
    $("#app-win .as-body").scrollTop = 0;
  },
  password() {
    const c = "abcdefghjkmnpqrstuvwxyz23456789",
      out = [];
    while (out.length < 16) {
      const n = crypto.getRandomValues(new Uint8Array(1))[0];
      if (n < 248) out.push(c[n % 31]); // (248 = 8 × 31, so every letter is as likely as the next)
    }
    return out.join("").replace(/(.{4})(?=.)/g, "$1-");
  },
  place() {
    const pl = Apps.data.storage.places;
    return pl.find(p => p.id === this.s.place) || pl[0];
  },
  makes() {
    return this.s.own && this.place().kind === "zfs" && !!Apps.data.storage.zfs_write;
  },
  // the folder its own folders start from, as the server will work it out
  base() {
    const p = this.place(),
      slug = slugify(this.s.name) || "app";
    return `${(p.kind === "default" ? Apps.data.apps_dir : p.path).replace(/\/+$/, "")}/${slug}`;
  },
  folder(f) {
    return this.s.folders[f.key] ?? f.default.replaceAll("{dir}", this.base());
  },
  values() {
    const s = this.s,
      size = this.makes() && s.limit && s.amount ? `${s.amount}${s.unit}` : "";
    return {
      name: s.name,
      ports: Object.fromEntries(Object.entries(s.ports).map(([k, v]) => [k, String(v)])),
      folders: Object.fromEntries(s.a.folders.map(f => [f.key, this.folder(f)])),
      fields: s.fields,
      eula: s.eula,
      ...(s.a.https ? { https: s.https, address: s.address } : {}),
      storage: { place: s.place, new: this.makes(), name: slugify(s.name), size, reserve: !!size && s.reserve },
    };
  },

  // ---------- step: where its data lives
  option(p) {
    const s = this.s,
      name = p.kind === "default" ? "This server's own drive" : p.kind === "zfs" ? p.dataset : p.path;
    const best = p.id === s.best && Apps.data.storage.places.length > 1;
    return `<label class="as-opt"><input type="radio" name="as-place" value="${esc(p.id)}"${s.place === p.id ? " checked" : ""}><span class="t"><b>${esc(name)}</b>${
      best ? `<span class="as-best">Best choice</span>` : ""
    }</span>${p.free != null ? `<span class="fr">${fmtBytes(p.free)} free</span>` : ""}</label>`;
  },
  setsLabel(open, n, picked) {
    if (open) return "Hide datasets";
    if (picked) return "Choose a different dataset";
    return n === 1 ? "Choose your dataset instead" : `Choose one of your ${n} datasets instead`;
  },
  sw(key, on, title, text, off = false) {
    return `<div class="as-sw"><span class="t" id="as-l-${key}">${title}<small>${text}</small></span><label class="switch"><input type="checkbox" role="switch" data-sw="${key}" aria-labelledby="as-l-${key}"${on ? " checked" : ""}${off ? " disabled" : ""}><span class="switch-ui" aria-hidden="true"></span></label></div>`;
  },
  isTop(p) {
    return p.kind !== "zfs" || p.dataset === p.pool;
  },
  whereStep() {
    const s = this.s,
      st = Apps.data.storage,
      place = this.place();
    const top = st.places
      .filter(this.isTop)
      .sort((a, b) => (b.id === s.best) - (a.id === s.best) || (a.kind === "default") - (b.kind === "default"));
    const sets = st.places.filter(p => !this.isTop(p)),
      picked = !s.all && sets.find(p => p.id === s.place), // folded away, a chosen dataset stays on show
      rest = sets.filter(p => p !== picked);
    let h = `<div class="as-opts" role="radiogroup" aria-label="Where to keep its data">${top.map(p => this.option(p)).join("")}${picked ? this.option(picked) : ""}`;
    if (rest.length)
      h += `<button class="as-link as-tog" type="button" data-sets aria-expanded="${s.all}" aria-controls="as-sets"><span>${this.setsLabel(s.all, sets.length, picked)}</span>${ic("next")}</button>
        <div class="as-fold${s.all ? " open" : ""}" id="as-sets"><div>${rest.map(p => this.option(p)).join("")}</div></div>`;
    h += "</div>";
    if (place.kind === "zfs") {
      const on = this.makes(),
        folder = `Off: it goes in a folder on ${esc(place.dataset)}`;
      h += this.sw(
        "own",
        on,
        "Give it its own dataset",
        !st.zfs_write
          ? `${folder}. To turn this on, allow pool changes first (LABKEEL_ALLOW_ZFS_CHANGES=1)`
          : on
            ? `On: LabKeel makes ${esc(place.dataset)}/${esc(slugify(s.name) || "app")}, with its own snapshots`
            : folder,
        !st.zfs_write,
      );
      if (on)
        h += this.sw(
          "limit",
          s.limit,
          "Limit how big it can grow",
          s.limit ? "On: it can't use more than this. You can change it later" : "Off: it can use whatever's free",
        );
      if (on && s.limit) {
        const units = [
          ["G", "GB"],
          ["T", "TB"],
        ].map(([v, t]) => `<option value="${v}"${s.unit === v ? " selected" : ""}>${t}</option>`);
        h += `<div class="as-size"><input class="input" type="number" min="1" step="any" inputmode="decimal" data-f="amount" value="${esc(s.amount)}" aria-label="Size limit"><select class="input" data-f="unit" aria-label="Unit">${units.join("")}</select></div>`;
        h += this.sw(
          "reserve",
          s.reserve,
          "Set that much aside for it now",
          s.reserve ? "On: nothing else can use that space" : "Off: other things can use it until it's needed",
        );
      }
    }
    return this.q(`Where should it keep ${esc(s.a.keeps || "its data")}?`, "", h);
  },
  q(title, text, body) {
    return `<section class="as-q"><h3 tabindex="-1">${title}</h3>${text ? `<p>${text}</p>` : ""}${body}</section>`;
  },
  // the list slides open and shut; the window is redrawn once it has
  toggleSets(b) {
    const s = this.s,
      still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    s.all = !s.all;
    b.setAttribute("aria-expanded", s.all);
    $("span", b).textContent = this.setsLabel(s.all, Apps.data.storage.places.filter(p => !this.isTop(p)).length);
    $("#as-sets").classList.toggle("open", s.all);
    setTimeout(
      () => {
        if (this.s === s && !this.job && !this.key) this.draw();
      },
      still ? 0 : 230,
    );
  },

  // ---------- step: your folders
  yours() {
    return this.s.a.folders.filter(f => !f.default);
  },
  foldersStep() {
    const s = this.s,
      need = this.yours(),
      what = f => f.label.replace(/ folder$/, ""),
      first = what(need[0]);
    const title =
      need.length > 1
        ? "Which folders should it use?"
        : s.id === "syncthing"
          ? "Which folder should it sync?"
          : `Where ${/s$/.test(first) ? "are" : "is"} your ${esc(first.toLowerCase())}?`;
    const text =
      need.length > 1
        ? "LabKeel has suggested these. Change any that aren't right."
        : "LabKeel has suggested this one. Change it if it isn't right.";
    const pick = f => {
      if (s.browse?.key === f.key) return this.browser(f);
      const v = s.folders[f.key];
      return `<div class="as-pick">${ic("folder")}<span class="t"><b>${esc(what(f))}</b><small>${esc(v) || "Not chosen yet"}${
        v && s.exists[v] === false ? " · new, LabKeel will make it" : ""
      }${f.ro ? "<br>It can look here, but can't change or delete anything" : ""}</small></span><button class="btn" type="button" data-browse="${esc(f.key)}" aria-label="Change the ${esc(f.label.toLowerCase())}">Change</button></div>`;
    };
    return this.q(title, text, need.map(pick).join(""));
  },
  browser(f) {
    const b = this.s.browse,
      d = b.data;
    const list = b.err
      ? `<li><p>${esc(b.err)}</p></li>`
      : !d
        ? `<li><p>Looking…</p></li>`
        : d.folders
            .map(x => `<li><button type="button" data-cd="${esc(x.path)}">${ic("folder")}${esc(x.name)}</button></li>`)
            .join("") || `<li><p>No folders inside this one.</p></li>`;
    return `<div class="as-br"><div class="as-br-h"><button class="btn" type="button" data-cd="${esc(d?.up || "")}" aria-label="Up one folder" title="Up one folder"${d?.up == null ? " disabled" : ""}>↑</button>
      <input class="input" data-path value="${esc(b.path)}" placeholder="Choose below, or type one" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Folder">
      <button class="btn primary" type="button" data-use="${esc(f.key)}"><span>Use this<span class="as-wide"> folder</span></span></button></div><ul>${list}</ul></div>`;
  },
  async look(path) {
    const s = this.s,
      b = s.browse;
    Object.assign(b, { path, err: "", data: null });
    this.draw();
    let d = null,
      err = "";
    try {
      d = await api(`/api/apps/folders?path=${encodeURIComponent(path)}`);
    } catch (e) {
      err = e.message;
    }
    if (this.s !== s || s.browse !== b || b.path !== path) return;
    b.data = d || { up: "", folders: [] };
    b.err = err;
    if (d) b.path = d.path;
    this.draw();
  },
  browse(key) {
    const s = this.s,
      v = s.folders[key];
    s.browse = { key, path: "", data: null, err: "" };
    this.look(!v ? "" : s.exists[v] === false ? v.slice(0, v.lastIndexOf("/")) : v);
  },
  use(key) {
    const s = this.s,
      b = s.browse,
      v = `/${b.path.trim().replace(/^\/+|\/+$/g, "")}`,
      seen = b.data?.path === v;
    if (v.split("/").length < 3 || (seen && !b.data.usable)) {
      b.err = "Choose a folder inside that one: a whole drive or pool is too much to hand to an app.";
      return this.draw();
    }
    s.folders[key] = v;
    s.err = "";
    if (seen) s.exists[v] = true;
    s.browse = null;
    this.draw();
    this.checkSoon(); // (a typed one may be new)
  },

  // ---------- step: a password, a licence, or how you'll open it
  extrasStep() {
    const s = this.s,
      a = s.a;
    let h = "";
    for (const f of a.fields) {
      const made = f.secret && !f.optional;
      h += this.q(
        made ? "Its password" : `${esc(f.label)}${f.optional ? " (you can skip this)" : ""}`,
        f.help
          ? esc(f.help)
          : made
            ? "LabKeel has made you a strong one. Keep it somewhere safe, or type your own."
            : "",
        `<div class="as-pw"><input class="input${f.secret && f.optional ? " masked" : ""}" data-field="${esc(f.key)}" value="${esc(s.fields[f.key])}" aria-label="${esc(f.label)}" autocomplete="off" spellcheck="false" data-1p-ignore data-lpignore="true" data-bwignore>${made ? `<button class="btn" type="button" data-copy="${esc(f.key)}">Copy</button>` : ""}</div>`,
      );
    }
    if (a.https) {
      const { tailscale: ts, why } = Apps.data.https || {};
      const opt = (v, title, text, off) =>
        `<label class="as-opt${off ? " off" : ""}"><input type="radio" name="as-https" value="${v}"${off ? " disabled" : ""}${s.https === v ? " checked" : ""}><span class="t"><b>${title}</b><small>${text}</small></span></label>`;
      const tail = ts
        ? "Trusted by every device on your Tailscale network, phone apps too"
        : `Works with phone apps too. ${esc((why || "Tailscale isn't available here").replace(/\.$/, ""))}`;
      h += this.q(
        "How will you open it?",
        `${esc(a.name)} needs a secure connection. LabKeel sets it up for you.`,
        `<div class="as-opts" role="radiogroup" aria-label="Secure connection">${opt("tailscale", "With Tailscale", tail, !ts)}${opt("self-signed", "In a browser at home", "Your browser warns you once. Phone apps usually won't connect")}</div>`,
      );
    }
    if (a.eula)
      h += `<label class="check as-eula"><input type="checkbox" data-eula${s.eula ? " checked" : ""}><span>I accept the game's <a href="${esc(a.eula)}" target="_blank" rel="noopener">licence (EULA)</a></span></label>`;
    return h;
  },

  // ---------- step: check it, and install
  checkStep() {
    const s = this.s,
      a = s.a,
      e = s.edit;
    const web = a.ports.find(p => p.web),
      main = web || a.ports[0],
      auto = a.folders.filter(f => f.default);
    const host = !a.https
      ? location.hostname
      : s.https === "tailscale"
        ? Apps.data.https.tailscale
        : s.address || "this server";
    // one line: what it is, what it's set to, and a button that opens it for changing
    const row = (k, v, key, edit, wide = "") => {
      const verb = e[key] ? "Done" : key === "file" ? "Show" : "Change";
      return `<div class="as-row"><span class="k">${k}</span><span class="v">${e[key] && edit ? edit : v}</span>${
        key
          ? `<button class="as-link" type="button" data-edit="${key}" aria-expanded="${!!e[key]}" aria-label="${verb}: ${k.toLowerCase()}">${verb}</button>`
          : ""
      }${e[key] ? wide : ""}</div>`;
    };
    const portBox = p =>
      `<input class="input" type="number" min="1" max="65535" inputmode="numeric" data-port="${p.i}" value="${esc(s.ports[p.i])}" aria-label="${p.web ? "Port" : esc(`${p.name} port`)}">`;
    const ownName = a.https && s.https === "self-signed",
      others = a.ports.filter(p => p !== main && !p.fixed);
    let h = row(
      "Name",
      esc(s.name),
      "name",
      `<input class="input" data-f="name" maxlength="60" value="${esc(s.name)}" aria-label="Name">`,
    );
    if (main) {
      const at = web
        ? `${a.https ? "https://" : ""}${esc(host)}:${esc(s.ports[main.i])}`
        : `Port ${esc(s.ports[main.i])}`;
      h += row(
        "Address",
        `${at}${s.moved ? `<small>${s.moved} is taken, so it has the next free number</small>` : ""}`,
        !main.fixed || ownName || others.length ? "port" : "",
        `${ownName ? `<input class="input" data-f="address" value="${esc(s.address)}" aria-label="Address you'll open it at" spellcheck="false" autocapitalize="off">` : ""}${main.fixed ? (ownName ? "" : at) : portBox(main)}`,
        `<div class="wide">${ownName ? `<small>The name or number you'll open it by, like homelab.local or 192.168.1.20. Its certificate is made for it.</small>` : ""}${others.map(p => `<label>${esc(p.name)} port${portBox(p)}</label>`).join("")}</div>`,
      );
    }
    if (auto.length)
      h += row(
        "Its folders",
        `<span id="as-base">${esc(this.base())}</span>`,
        "dirs",
        "",
        `<div class="wide">${auto.map(f => `<label>${esc(f.label)}<input class="input" data-folder="${esc(f.key)}" value="${esc(this.folder(f))}" spellcheck="false" autocapitalize="off"></label>`).join("")}</div>`,
      );
    h += row(
      "Can see",
      a.full_control
        ? "Everything on this server"
        : `Only the folders you've seen here${a.host_network ? "<small>It uses this server's network directly</small>" : ""}`,
    );
    h += row("Compose file", "Written for you", "file", "", `<div class="wide" id="as-file">${this.files()}</div>`);
    const full = a.full_control
      ? `<div class="as-warn"><b>${esc(a.name)} asks for full control of this server.</b> Its own instructions say it needs that, to reach things like USB sticks and Bluetooth. Only install it if you're happy with that.</div>`
      : "";
    return `${full}${this.q("LabKeel has sorted the rest", "", `<div class="as-sum">${h}</div>`)}<div id="as-check" aria-live="polite">${this.notes()}</div>`;
  },
  files() {
    const c = this.s.check;
    if (!c) return "<small>Working it out…</small>";
    return Object.entries(c.files || {})
      .map(([n, t]) => `<small>${esc(n)}</small><pre class="code-box">${esc(t)}</pre>`)
      .join("");
  },
  notes() {
    const c = this.s.check;
    if (!c) return "";
    const again = c.again
      ? `<p class="as-note">${esc(c.dir)} is from last time. Its settings and data will be used again.</p>`
      : "";
    return again + (c.warnings || []).map(w => `<p class="as-warn">${esc(w)}</p>`).join("");
  },
  // ask the server what it would do with these choices, so a problem shows before you press Install
  async check() {
    const s = this.s;
    if (!s || this.job || this.key) return;
    const ask = (s.asked = (s.asked || 0) + 1);
    let c;
    try {
      c = await apiSend("/api/apps/preview", { app: s.id, values: this.values() });
      for (const f of this.yours()) {
        const v = s.folders[f.key];
        if (v) s.exists[v] = !c.new_folders?.includes(v);
      }
    } catch (e) {
      c = { warnings: [e.message] };
    }
    if (this.s !== s || s.asked !== ask || this.job || this.key) return;
    s.check = c;
    if ($("#as-check")) {
      $("#as-check").innerHTML = this.notes();
      if ($("#as-file")) $("#as-file").innerHTML = this.files();
    } else if ($("#app-win .as-pick") && !s.browse) this.draw();
  },
  checkSoon: debounce(() => AppWin.check(), 300),

  steps() {
    const a = this.s.a,
      out = [() => this.whereStep()];
    if (this.yours().length) out.push(() => this.foldersStep());
    if (a.fields.length || a.https || a.eula) out.push(() => this.extrasStep());
    return [...out, () => this.checkStep()];
  },
  // what still needs filling in on the step you're on, or ""
  missing() {
    const s = this.s,
      on = sel => $(`#app-win ${sel}`);
    if (s.browse) return "Press Use this first, or choose another folder.";
    if (on(".as-pick")) {
      const f = this.yours().find(x => !x.optional && !s.folders[x.key]);
      if (f) return `Choose the ${f.label.toLowerCase()} first.`;
    }
    if (on("[data-field]")) {
      const f = s.a.fields.find(x => !x.optional && !s.fields[x.key].trim());
      if (f) return `Fill in "${f.label}" first.`;
    }
    if (on("[data-eula]") && !s.eula) return "Tick the box to accept the game's licence first.";
    if (on("[data-f='amount']") && !(+s.amount > 0)) return "Type a size limit, or turn the limit off.";
    return "";
  },
  go(by) {
    const s = this.s;
    s.err = by > 0 ? this.missing() : "";
    if (!s.err) {
      s.step += by;
      s.browse = null;
      if (s.step === this.steps().length - 1) {
        s.check = null;
        this.checkSoon();
      }
    }
    this.draw();
    if (s.err) return void $("#app-win .as-err")?.scrollIntoView({ block: "nearest" });
    $("#app-win .as-body").scrollTop = 0;
    $("#app-win .as-q h3")?.focus({ preventScroll: true });
  },
  async install(btn) {
    const s = this.s;
    btn.disabled = true;
    s.err = "";
    try {
      const r = await apiSend("/api/apps/add", { app: s.id, values: this.values() });
      s.slug = r.slug;
      Apps.started(r.slug, { name: s.name, app: s.id });
      if (this.s !== s) return;
      this.job = r.slug;
    } catch (e) {
      if (!e.cancelled) s.err = e.message;
    }
    this.draw();
    if (s.err) $("#app-win .as-err")?.scrollIntoView({ block: "nearest" });
  },

  // ---------- drawing
  x() {
    return `<button class="as-x" type="button" data-close aria-label="Close">${ic("close")}</button>`;
  },
  head(id, name, sub) {
    return `<div class="as-top">${Apps.logo(id, name, "big")}<div class="t"><h2 id="as-title">${esc(name)}</h2><p>${sub}</p></div>${this.x()}</div>`;
  },
  form() {
    const s = this.s,
      steps = this.steps(),
      last = s.step === steps.length - 1,
      off = !Apps.data.available;
    return `${this.head(s.id, s.a.name, esc(s.a.short))}<div class="as-dots" aria-hidden="true">${steps.map((_, i) => `<i${i <= s.step ? ' class="on"' : ""}></i>`).join("")}</div>
      <div class="as-body">${steps[s.step]()}${last && off ? `<p class="as-warn">${esc(Apps.data.why_not || "")}</p>` : ""}${s.err ? `<p class="banner bad as-err" role="alert">${esc(s.err)}</p>` : ""}</div>
      <div class="as-foot"><span class="as-at">Step ${s.step + 1} of ${steps.length}</span>${s.step ? `<button class="btn" type="button" data-step="-1">Back</button>` : ""}${
        last
          ? `<button class="btn primary" type="button" data-install${off ? " disabled" : ""}>Install ${esc(s.a.name)}</button>`
          : `<button class="btn primary" type="button" data-step="1">Next</button>`
      }</div>`;
  },
  mine() {
    const m = Apps.mine().find(x => x.key === this.key);
    if (!m)
      return `<div class="as-top"><div class="t"><h2 id="as-title">It isn't here any more</h2></div>${this.x()}</div>`;
    const a = Apps.app(m.id),
      ad = m.added,
      slug = m.slug || "",
      up = m.c?.state === "running",
      logs = m.c && !ON; // (with another machine chosen, Containers shows that machine's)
    const row = (k, v, more = "") =>
      `<div class="as-row"><span class="k">${k}</span><span class="v">${v}</span>${more}</div>`;
    let rows = row("Address", m.url ? esc(m.url.replace(/^https?:\/\//, "")) : "It has no web page");
    if (ad) {
      const limit = ad.quota ? `, limited to ${esc(ad.quota)}. Change that on the pool's page` : "";
      if (ad.data)
        rows += row(
          "Its data",
          `${esc(ad.data)}${ad.dataset ? `<small>Its own dataset, ${esc(ad.dataset)}${limit}</small>` : ""}`,
        );
      rows += row("Its folder", esc(ad.dir));
      rows += row("Added", `${fmtShortDate(ad.added)}${ad.by ? ` by ${esc(ad.by)}` : ""}`);
      const open = this.file != null;
      rows += row(
        "Compose file",
        "Yours to change by hand",
        `<button class="as-link" type="button" data-file="${esc(slug)}" aria-expanded="${open}">${open ? "Done" : "Show"}</button>${
          open
            ? `<div class="wide"><pre class="code-box">${esc(this.file)}</pre><small>After a change, run <code>docker compose up -d</code> in its folder.</small></div>`
            : ""
        }`,
      );
    } else
      rows += row(
        "Its data",
        "Where you set it up<small>You added this one yourself, so LabKeel leaves its files alone</small>",
      );
    const btn = t => `<button class="btn" type="button" data-logs="${esc(m.c.id)}">${t}</button>`,
      again = a && !a.ports.some(p => p.fixed); // (an app that needs one certain port can't be here twice)
    return `${this.head(m.id, m.name, `<span class="dot ${up ? "good" : "bad"}"></span> ${up ? "Running" : "Stopped"}${m.update ? " · update ready" : ""}`)}
      <div class="as-body"><div class="toolbar">${
        m.url
          ? `<a class="btn primary" href="${esc(m.url)}" target="_blank" rel="noopener" data-app-open="${esc(slug)}">Open ${esc(m.name)}</a>`
          : ""
      }${logs && m.update ? btn("Update") : ""}${logs ? btn("Logs") : ""}</div>
      <div class="as-sum">${rows}</div>
      <div class="as-ends">${again ? `<button class="as-link" type="button" data-app-add="${esc(m.id)}">Install a second copy</button>` : "<span></span>"}${ad ? `<button class="as-link bad" type="button" data-remove="${esc(slug)}">Remove</button>` : ""}</div></div>`;
  },
  progress() {
    const slug = this.job,
      j = Apps.data.jobs?.[slug] || { state: "running", steps: [] },
      ad = Apps.data.added?.[slug],
      a = Apps.app(j.app),
      name = j.name || slug,
      ours = this.s?.slug === slug; // installed from this window, so its choices are still here
    const logo = Apps.logo(j.app, name, "big"),
      steps = j.steps || [],
      top = `<div class="as-top"><div class="t"></div>${this.x()}</div>`;
    if (j.state === "failed") {
      const did = steps
        .filter(x => !/^Stopped:/.test(x.text))
        .map(x => `<li class="ok"><span>✓</span><span>${esc(x.text)}</span></li>`);
      return `${top}<div class="as-body"><div class="as-go">${logo}<h2 id="as-title">That didn't work</h2><p class="banner bad as-err" role="alert">${esc(j.detail || "")}</p>
        <ol class="as-steps">${did.join("")}</ol></div></div>
        <div class="as-foot"><button class="btn" type="button" data-dismiss="${esc(slug)}">Dismiss</button>${ours ? `<button class="btn primary" type="button" data-retry>Check and try again</button>` : ""}</div>`;
    }
    if (j.kind === "remove")
      return `${top}<div class="as-body"><div class="as-go">${logo}<h2 id="as-title">${j.state === "done" ? `${esc(name)} is removed` : `Removing ${esc(name)}`}</h2><p>${esc(steps.map(x => x.text).join(" "))}</p></div></div>`;
    if (j.state === "done") {
      const url = ad && Apps.link(ad),
        pw = ours && a?.fields.find(f => f.secret && !f.optional);
      return `${top}<div class="as-body"><div class="as-go"><span class="as-tick">${logo}</span><h2 id="as-title">${esc(name)} is ready</h2><p>${url ? esc(url.replace(/^https?:\/\//, "")) : "It's running now"}</p>
        ${a?.next ? `<div class="as-next"><b>First thing to do</b>${esc(a.next)}</div>` : ""}${pw ? `<div class="as-next"><b>Its password</b><span class="as-pw"><code>${esc(this.s.fields[pw.key])}</code><button class="btn" type="button" data-copy="${esc(pw.key)}">Copy</button></span></div>` : ""}</div></div>
        <div class="as-foot"><button class="btn" type="button" data-close>Done</button>${url ? `<a class="btn primary" href="${esc(url)}" target="_blank" rel="noopener" data-app-open="${esc(slug)}">Open ${esc(name)}</a>` : ""}</div>`;
    }
    const at = Math.max(0, ...steps.map(x => APP_STEPS.find(([re]) => re.test(x.text))?.[1] || 0)),
      page = !a || a.ports.some(p => p.web);
    const list = [
      "Make room for it",
      "Download it",
      "Start it",
      page ? "Check it answers" : "Check it's running",
      "Add it to Services",
    ].map((t, i) => {
      const mark = i < at ? "✓" : i === at ? `<span class="spin" aria-hidden="true"></span>` : "·";
      return `<li class="${i < at ? "ok" : i === at ? "now" : ""}"><span>${mark}</span><span>${t}</span></li>`;
    });
    return `${top}<div class="as-body"><div class="as-go" data-run="${esc(slug)}">${logo}<h2 id="as-title">Installing ${esc(name)}</h2><p>You can close this. It carries on by itself.</p>
      <div class="as-bar" role="progressbar" aria-label="Progress" aria-valuemin="0" aria-valuemax="5" aria-valuenow="${at}"><i style="width:${8 + at * 18}%"></i></div>
      <ol class="as-steps">${list.join("")}</ol></div></div>`;
  },
  // still installing: touch only what has changed. Redrawing it all would send the spinner back to its start
  update(was, html) {
    const t = document.createElement("template");
    t.innerHTML = html;
    const now = $("[data-run]", t.content);
    if (now?.dataset.run !== was.dataset.run) return false;
    const bar = $(".as-bar", now),
      next = $$(".as-steps li", now);
    $(".as-bar i", was).style.width = $("i", bar).style.width;
    $(".as-bar", was).setAttribute("aria-valuenow", bar.getAttribute("aria-valuenow"));
    $$(".as-steps li", was).forEach((li, i) => {
      if (li.className !== next[i].className) li.replaceWith(next[i]);
    });
    return true;
  },
  draw() {
    const w = $("#app-win"),
      html = this.job ? this.progress() : this.key ? this.mine() : this.s ? this.form() : "",
      was = this.job && $("[data-run]", w);
    if (was && this.update(was, html)) return;
    const top = $(".as-body", w)?.scrollTop || 0,
      f = w.contains(document.activeElement) && document.activeElement !== w ? document.activeElement : null;
    // the same button or box keeps the focus, for anyone using a keyboard
    const same = f
      ? [...f.attributes]
          .filter(x => x.name.startsWith("data-") || (x.name === "value" && f.type === "radio"))
          .map(x => `[${x.name}="${CSS.escape(x.value)}"]`)
          .join("")
      : "";
    w.innerHTML = html;
    if ($(".as-body", w)) $(".as-body", w).scrollTop = top;
    if (f && w.open) ((same && $(f.tagName + same, w)) || w).focus({ preventScroll: true });
  },

  click(e) {
    const b = e.target.closest("button, a");
    if (!b) return;
    const d = b.dataset,
      s = this.s;
    if ("close" in d) return $("#app-win").close();
    if (d.dismiss) {
      delete Apps.data.jobs[d.dismiss];
      $("#app-win").close();
      return Apps.render();
    }
    if ("retry" in d) {
      delete Apps.data.jobs[this.job];
      Apps.render();
      this.job = null;
      s.step = this.steps().length - 1;
      s.check = null;
      this.draw();
      return this.checkSoon();
    }
    if (d.appAdd) return this.start(d.appAdd);
    if (d.remove) return void Apps.remove(d.remove);
    if (d.logs) {
      $("#app-win").close();
      location.hash = "#containers";
      return void setTimeout(() => Logs.open(d.logs), 300);
    }
    if (d.file) return void this.showFile(d.file);
    if (d.copy) return void this.copy(s.fields[d.copy]);
    if (!s || this.job || this.key) return;
    if (d.step) return this.go(+d.step);
    if ("install" in d) return void this.install(b);
    if ("sets" in d) return this.toggleSets(b);
    if (d.browse) return this.browse(d.browse);
    if ("cd" in d) return void this.look(d.cd);
    if (d.use) return this.use(d.use);
    if (d.edit) {
      s.edit[d.edit] = !s.edit[d.edit];
      this.draw();
    }
  },
  async copy(text) {
    try {
      await navigator.clipboard.writeText(text); // (browsers only allow this over HTTPS)
      toast("Copied", "good");
    } catch {
      toast("Your browser won't let LabKeel copy it. Select it and copy it by hand", "bad");
    }
  },
  async showFile(slug) {
    if (this.file != null) this.file = null;
    else {
      this.file = "Loading…";
      this.draw();
      let t;
      try {
        t = (await api(`/api/apps/${encodeURIComponent(slug)}/files`)).compose;
      } catch (e) {
        t = e.message;
      }
      if (this.key !== slug || this.file == null) return;
      this.file = t;
    }
    this.draw();
  },
  input(e) {
    const t = e.target,
      d = t.dataset,
      s = this.s;
    if (!s) return;
    s.err = ""; // what was missing may not be now
    $("#app-win .as-err")?.remove();
    if (t.name === "as-place") s.place = t.value;
    else if (d.sw) s[d.sw] = t.checked;
    if (d.sw === "limit" && t.checked) {
      // the size it offers is one that fits
      const room = Math.floor((this.place().free || Infinity) / 2 / 2 ** 30);
      if (s.unit === "G" && s.amount > room) s.amount = Math.max(1, room);
    }
    if (t.name === "as-place" || d.sw) return this.draw();
    if (t.name === "as-https") s.https = t.value;
    else if ("eula" in d) s.eula = t.checked;
    else if ("path" in d) s.browse.path = t.value;
    else if (d.field) s.fields[d.field] = t.value;
    else if (d.folder) s.folders[d.folder] = t.value;
    else if (d.port) {
      s.ports[d.port] = t.value;
      s.moved = null;
    } else if (d.f) s[d.f] = t.value;
    if (d.f === "name") {
      // its own folders are named after it, unless you've typed your own
      if ($("#as-base")) $("#as-base").textContent = this.base();
      for (const f of s.a.folders)
        if (f.default && s.folders[f.key] == null) {
          const el = $(`#app-win [data-folder="${CSS.escape(f.key)}"]`);
          if (el) el.value = this.folder(f);
        }
    }
    if ($("#as-check")) this.checkSoon();
  },
};

function slugify(s) {
  return (s || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40)
    .replace(/-+$/, "");
}
function debounce(fn, ms) {
  let t;
  return function (...args) {
    clearTimeout(t);
    t = setTimeout(() => fn.apply(this, args), ms);
  };
}

$("#view-apps").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b || !Apps.data) return;
  const d = b.dataset;
  if (d.appAdd) AppWin.start(d.appAdd);
  if (d.appMine) AppWin.showMine(d.appMine);
  if (d.appJob) AppWin.showJob(d.appJob);
  if (d.cat) {
    Apps.cat = d.cat;
    Apps.q = $("#apps-q").value = "";
    Apps.render();
    $(`#apps-cats [data-cat="${CSS.escape(d.cat)}"]`)?.focus();
  }
  if (b.id === "apps-custom") Apps.custom();
});
$("#apps-q").addEventListener("input", e => {
  Apps.q = e.target.value;
  Apps.render();
});
$("#app-win").addEventListener("click", e => AppWin.click(e));
$("#app-win").addEventListener("input", e => AppWin.input(e));
$("#app-win").addEventListener("keydown", e => {
  if (e.key !== "Enter" || !("path" in e.target.dataset)) return;
  e.preventDefault();
  AppWin.look(e.target.value.trim());
});
$("#app-form").addEventListener("submit", e => {
  e.preventDefault();
  Apps.addCustom();
});
$("#app-cancel").addEventListener("click", () => $("#app-dlg").close());
