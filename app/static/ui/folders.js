// LabKeel dashboard — folders.js (17 of 23; index.html loads them in order).
// Choosing which folders the Files page shows, on this server or another, without a terminal: "Add a folder", and
// "Folder settings" to rename one, change whether LabKeel may change files in it, or take it off the page. The
// checks, the saving and the restart are folders.py's; the window looks like the one for installing an app.
"use strict";

const FolderWin = {
  s: null, // what's being chosen: {mode: add|edit|work|done, id (the server), step, picked, extra, browse, err, how, ...}
  info: {}, // each server's /api/folders, once asked for
  sugg: {}, // and the folders it suggests
  w: () => $("#fd-win"),
  m(id = this.s.id) {
    return Files.machine(id);
  },
  name(id = this.s.id) {
    return this.m(id)?.name || "that server";
  },
  url(path, id = this.s.id) {
    return id ? path.replace(/^\/api\//, `/api/on/${id}/`) : path;
  },
  get(path, id) {
    return api(this.url(path, id), { here: true });
  },
  viewer: () => document.body.classList.contains("viewer"),
  // ok, or why not: down, old (its agent), off (not turned on there), cant (it says why), wait (still asking)
  state(id) {
    const m = this.m(id),
      i = this.info[id];
    if (!m) return "down";
    if (!m.here) {
      if (m.state === "offline" || !m.connected) return "down";
      if (m.folders == null) return "old";
      if (!m.folders) return "off";
    }
    return !i ? "wait" : i.error ? "down" : i.possible ? "ok" : "cant";
  },
  async load(id) {
    if (["down", "old", "off"].includes(this.state(id)) && !this.info[id]?.error) return;
    try {
      this.info[id] = await this.get("/api/folders", id);
    } catch (e) {
      this.info[id] = { error: e.message };
    }
  },
  async suggest(id) {
    try {
      this.sugg[id] = (await this.get("/api/folders/found", id)).folders;
    } catch {
      this.sugg[id] = []; // choosing one by hand still works
    }
  },

  // ---------- opening it
  async start(id = Files.m?.id || "") {
    const s = (this.s = { mode: "add", id, step: 0, picked: [], extra: [], browse: null, err: "", how: null });
    this.info = {};
    this.sugg = {};
    this.show();
    await Files.loadMachines(); // a server turned on, or allowed, since the page opened
    await Promise.all(Files.machines.map(m => this.load(m.id)));
    if (this.s !== s) return;
    if (Files.multi && ["off", "old", "cant"].includes(this.state(s.id))) s.how = s.id; // say why, for the one that was asked for
    if (this.state(s.id) === "ok") this.suggesting(s.id);
    this.draw();
  },
  suggesting(id) {
    if (this.sugg[id]) return;
    this.suggest(id).then(() => this.s?.mode === "add" && this.s.id === id && this.draw());
  },
  async edit(id, root) {
    const s = (this.s = { mode: "edit", id, root, picked: [], err: "" });
    this.info = {};
    this.show();
    await this.load(id);
    if (this.s !== s) return;
    const i = this.info[id],
      f = i?.folders?.find(x => x.name === root);
    s.stop = i?.error || i?.why_not || (!i ? `${this.name()} isn't answering.` : "");
    if (!s.stop && !f) s.stop = `${root} isn't in Files any more.`;
    if (!s.stop && f.path == null)
      s.stop = "That one is a Docker volume rather than a folder, so it can only be changed in the compose file.";
    if (f) s.picked = [{ path: f.path, name: root, change: f.change }];
    this.draw();
  },
  show() {
    this.draw();
    if (!this.w().open) this.w().showModal();
    this.w().focus();
  },

  // ---------- the steps
  steps() {
    return [...(Files.multi ? ["server"] : []), "folders", "check"];
  },
  server() {
    const s = this.s;
    return AppWin.q(
      "Which server is the folder on?",
      "",
      `<div class="as-opts" role="radiogroup" aria-label="Server">${Files.machines
        .map(m => {
          const st = this.state(m.id),
            ok = st === "ok",
            n = m.roots.length;
          const side = ok
            ? `<span class="fr">${n ? `${n} folder${n === 1 ? "" : "s"} in Files` : "No folders yet"}</span>`
            : st === "wait"
              ? `<span class="fr">Asking…</span>`
              : st === "down"
                ? `<span class="fr">Not answering</span>`
                : `<button class="as-link" type="button" data-fd-how="${m.id}" aria-expanded="${s.how === m.id}">${st === "cant" ? "Why not?" : "Allow this"}</button>`;
          return `<label class="as-opt${ok ? "" : " off"}"><input type="radio" name="fd-srv" value="${m.id}"${ok ? "" : " disabled"}${ok && m.id === s.id ? " checked" : ""}><span class="t"><b>${esc(m.name)}</b></span>${side}</label>${s.how === m.id && !["ok", "wait", "down"].includes(st) ? this.lock(m, st) : ""}`;
        })
        .join("")}</div>`,
    );
  },
  // how to turn it on. It's done at the machine itself, so nobody who gets into this LabKeel can do it from here
  lock(m, st) {
    if (st === "cant") return `<div class="as-lock"><p>${esc(this.info[m.id].why_not)}</p></div>`;
    const n = esc(m.name);
    return `<div class="as-lock"><b>${st === "old" ? `Update LabKeel's agent on ${n}, and let folders be added` : `Let folders on ${n} be added from here`}</b>
      <p>You do this once, at ${n} itself, so nobody who gets into this LabKeel can do it for you. In a terminal on ${n}, in the folder that holds <code>labkeel-agent</code>:</p>
      <pre class="code-box">${esc(this.cmd(st))}</pre>
      <div class="toolbar"><button class="btn primary" type="button" data-fd-allow="${m.id}"${this.checking ? " disabled" : ""}>${this.checking ? "Checking…" : "Check again"}</button><button class="btn" type="button" data-fd-copy="${st}">Copy</button></div></div>`;
  },
  cmd(st) {
    return [
      "cd labkeel-agent",
      st === "old" && "git pull",
      "echo LABKEEL_ALLOW_FOLDER_CHANGES=1 >> .env",
      `docker compose -f agent.compose.yml $([ -f agent.local.yml ] && echo -f agent.local.yml) up -d${st === "old" ? " --build" : ""}`,
    ]
      .filter(Boolean)
      .join("\n");
  },
  // its agent takes a moment to start and report, so keep looking for half a minute
  async check1(id) {
    const s = this.s,
      open = () => this.s === s && s.mode === "add" && this.w().open;
    this.checking = true;
    this.draw();
    for (let n = 0; n < 10 && open(); n++) {
      if (n) await new Promise(r => setTimeout(r, 3000));
      await Files.loadMachines();
      await this.load(id);
      if (["ok", "cant"].includes(this.state(id))) break;
    }
    this.checking = false;
    if (!open()) return;
    if (this.state(id) === "ok") {
      this.server1(id);
      s.how = null;
      toast(`${this.name(id)} can have folders added now`, "good");
    } else if (this.state(id) !== "cant") toast(`${this.name(id)} hasn't said it's allowed yet`, "bad");
    this.draw();
  },
  server1(id) {
    Object.assign(this.s, { id, picked: [], extra: [], browse: null, err: "" });
    this.suggesting(id);
  },
  folders() {
    const s = this.s,
      i = this.info[s.id];
    if (!i) return `<p class="fd-note">Looking for folders…</p>`;
    if (!i.possible) return `<p class="banner bad" role="alert">${esc(i.error || i.why_not)}</p>`;
    const offered = this.sugg[s.id],
      rows = [...(offered || []), ...s.extra.filter(p => !offered?.some(f => f.path === p)).map(path => ({ path }))];
    return AppWin.q(
      "Which folders do you want to see?",
      rows.length ? `LabKeel found these on ${esc(this.name())}. Tick any you'd like in Files.` : "",
      `${
        rows.length
          ? `<div class="as-opts">${rows.map(f => `<label class="as-opt"><input type="checkbox" data-fd-pick="${esc(f.path)}"${s.picked.some(x => x.path === f.path) ? " checked" : ""}><span class="t"><b>${esc(nameOf(f.path))}</b><small>${esc(f.path)}</small></span><span class="fr">${f.size != null ? fmtBytes(f.size) : ""}</span></label>`).join("")}</div>`
          : offered
            ? ""
            : `<p class="fd-note" role="status">Looking for folders on ${esc(this.name())}…</p>`
      }${s.browse ? this.browser() : `<button class="as-link as-more" type="button" data-fd-look="">Choose a different folder</button>`}`,
    );
  },
  browser() {
    const b = this.s.browse,
      at = b.path;
    return `<div class="as-br"><div class="as-br-h"><button class="btn" type="button" data-fd-look="${esc(b.up || "")}" aria-label="Up one folder"${at ? "" : " disabled"}>↑</button><input class="input" id="fd-path" value="${esc(b.typed ?? at)}" placeholder="Choose below, or type one" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Folder"><button class="btn primary" type="button" data-fd-use><span>Choose<span class="as-wide"> this folder</span></span></button></div>${b.err ? `<p class="fd-err" role="alert">${esc(b.err)}</p>` : ""}<ul>${
      !b.subs
        ? "<li><p>Looking…</p></li>"
        : b.subs
            .map(
              f =>
                `<li><button type="button" data-fd-look="${esc(f.path)}">${ic("folder")}${esc(f.name)}</button></li>`,
            )
            .join("") || "<li><p>No folders inside this one.</p></li>"
    }</ul></div>`;
  },
  async look(path) {
    const s = this.s,
      was = s.browse,
      b = (s.browse = { path, up: was?.up, subs: was?.subs });
    s.err = "";
    if (!was) this.draw();
    try {
      const d = await this.get(`/api/folders/look?path=${encodeURIComponent(path)}`);
      Object.assign(b, { path: d.path, up: d.up, subs: d.folders });
    } catch (e) {
      Object.assign(b, was?.subs ? was : { path: "", subs: [] }, { err: e.message });
    }
    if (this.s !== s || s.browse !== b) return;
    this.draw();
    const box = $(".as-br", this.w());
    box?.scrollIntoView({ block: "nearest" });
    if (was) ($(".as-br li button", box) || $("[data-fd-use]", box))?.focus({ preventScroll: true });
  },
  // the folder in the box, checked by that server: it says where it really is, or why it can't be shown
  async use() {
    const s = this.s,
      b = s.browse,
      v = $("#fd-path").value.trim(),
      no = m => {
        if (this.s !== s || s.browse !== b) return;
        Object.assign(b, { typed: v, err: m });
        this.draw();
        $("#fd-path").focus();
      };
    if (b.asking) return;
    if (!v) return no("Choose a folder from the list first, or type where it is.");
    b.asking = true;
    try {
      const { path } = await this.get(`/api/folders/check?path=${encodeURIComponent(v)}`);
      if (this.s !== s || s.browse !== b) return;
      if (!s.extra.includes(path)) s.extra.push(path);
      this.pick(path, true);
      s.browse = null;
      s.err = "";
      this.draw();
      $$("[data-fd-pick]", this.w())
        .find(x => x.dataset.fdPick === path)
        ?.focus();
    } catch (e) {
      no(e.message);
    } finally {
      b.asking = false;
    }
  },
  pick(path, on) {
    const s = this.s;
    s.picked = s.picked.filter(x => x.path !== path);
    if (!on) return;
    const used = [...this.m().roots, ...s.picked.map(x => x.name)].map(n => n.toLowerCase()),
      base =
        nameOf(path)
          .replace(/[^A-Za-z0-9 ._-]+/g, "-")
          .replace(/^[^A-Za-z0-9]+/, "")
          .slice(0, 36)
          .trim() || "folder";
    let name = base;
    for (let n = 2; used.includes(name.toLowerCase()); n++) name = `${base}-${n}`;
    s.picked.push({ path, name, change: false });
  },
  one(x, i) {
    const m = this.m(),
      fixed = !this.info[m.id]?.write;
    return `<div class="fd-one"><label class="field"><span>Name in Files</span><input class="input" data-fd-name="${i}" maxlength="40" value="${esc(x.name)}" autocomplete="off" spellcheck="false" autocapitalize="off"></label><small>${esc(x.path)} on ${esc(m.name)}</small><div class="as-sw"><span class="t" id="fd-l${i}">Let LabKeel change files in it<small>${
      fixed
        ? `Changing files is off on ${esc(m.name)}, so you can only look`
        : x.change
          ? "On: you can upload, rename, move and delete here"
          : "Off: you can look and download, and nothing can be changed"
    }</small></span><label class="switch"><input type="checkbox" role="switch" data-fd-change="${i}" aria-labelledby="fd-l${i}"${x.change && !fixed ? " checked" : ""}${fixed ? " disabled" : ""}><span class="switch-ui" aria-hidden="true"></span></label></div></div>`;
  },
  note() {
    return `<p class="fd-note">${this.s.id ? `LabKeel's agent on ${esc(this.name())} restarts` : "LabKeel restarts"} to do this, which takes about ten seconds. Your apps and containers keep running.</p>`;
  },
  check() {
    const p = this.s.picked;
    return (
      AppWin.q(p.length === 1 ? "Is this right?" : "Are these right?", "", p.map((x, i) => this.one(x, i)).join("")) +
      this.note()
    );
  },

  // ---------- drawing
  head(t, p) {
    return `<div class="as-top"><span class="fd-ic">${ic("folder")}</span><div class="t"><h2 id="fd-title">${t}</h2><p>${p}</p></div><button class="as-x" type="button" data-close aria-label="Close">${ic("close")}</button></div>`;
  },
  draw() {
    const s = this.s,
      w = this.w(),
      top = $(".as-body", w)?.scrollTop || 0,
      err = s.err ? `<p class="banner bad as-err" role="alert">${esc(s.err)}</p>` : "";
    if (s.mode === "work" || s.mode === "done") w.innerHTML = this.progress();
    else if (s.mode === "edit") {
      const x = s.picked[0];
      w.innerHTML = `${this.head(esc(s.root), `On ${esc(this.name())}`)}<div class="as-body">${
        s.stop
          ? `<p class="banner bad" role="alert">${esc(s.stop)}</p>`
          : x
            ? this.one(x, 0) + this.note() + err
            : `<p class="fd-note">One moment…</p>`
      }</div><div class="as-foot">${
        s.stop || !x
          ? `<button class="btn" type="button" data-close>Close</button>`
          : `<button class="btn danger" type="button" data-fd-hide>Remove from Files</button><button class="btn primary" type="button" data-fd-save>Save</button>`
      }</div>`;
    } else {
      const st = this.steps(),
        last = s.step === st.length - 1,
        n = s.picked.length,
        stuck = st[s.step] === "folders" && this.state(s.id) !== "ok";
      w.innerHTML = `${this.head("Add a folder", st[s.step] === "server" ? "Choose what shows on the Files page" : `From ${esc(this.name())}`)}<div class="as-dots" aria-hidden="true">${st.map((_, i) => `<i${i <= s.step ? ' class="on"' : ""}></i>`).join("")}</div><div class="as-body">${this[st[s.step]]()}${err}</div><div class="as-foot"><span class="as-at">Step ${s.step + 1} of ${st.length}</span>${s.step ? `<button class="btn" type="button" data-fd-step="-1">Back</button>` : ""}${
        last
          ? `<button class="btn primary" type="button" data-fd-save>Add ${n === 1 ? "folder" : `${n} folders`}</button>`
          : `<button class="btn primary" type="button" data-fd-step="1"${stuck ? " disabled" : ""}>Next</button>`
      }</div>`;
    }
    const b = $(".as-body", w);
    if (b) b.scrollTop = top;
  },
  progress() {
    const s = this.s,
      done = s.mode === "done",
      n = s.picked.length,
      one = esc(s.picked[0]?.name || "");
    const title = {
      add: done
        ? n === 1
          ? `${one} is in Files`
          : `${n} folders are in Files`
        : `Adding ${n === 1 ? one : `${n} folders`}`,
      hide: done ? `${esc(s.root)} is no longer in Files` : `Removing ${esc(s.root)} from Files`,
      edit: done ? "Saved" : "Saving",
    }[s.what];
    const ready = {
      add: s.picked.some(x => x.change)
        ? `${n === 1 ? "It's" : "They're"} ready to open, and you can change files where you allowed it.`
        : `${n === 1 ? "It's ready to open. Nothing in it" : "They're ready to open. Nothing in them"} can be changed from here.`,
      hide: "Nothing in it was deleted. You can add it back at any time.",
      edit: "Your change is in place.",
    }[s.what];
    const list = [
      "Checked and saved the settings, and kept the old ones",
      s.id ? `Restarting the agent on ${esc(this.name())}` : "Restarting LabKeel",
      s.what === "hide" ? "Making sure it's gone" : "Opening it to make sure it works",
    ];
    return `${this.head(done ? "All done" : "One moment", `On ${esc(this.name())}`)}<div class="as-body"><div class="as-go" aria-live="polite">${done ? `<span class="as-tick"><span class="fd-ic">${ic("folder")}</span></span>` : ""}<h2>${title}</h2>${done ? `<p>${ready}</p>` : `<div class="as-bar"><i style="width:${[15, 50, 85][s.at]}%"></i></div>`}</div>${
      done
        ? ""
        : `<ul class="as-steps">${list.map((t, i) => `<li class="${i < s.at ? "ok" : i === s.at ? "now" : ""}"><span>${i < s.at ? "✓" : i === s.at ? `<span class="spin"></span>` : ""}</span>${t}</li>`).join("")}</ul><p class="fd-note">If anything goes wrong, LabKeel puts the old settings back by itself.</p>`
    }</div>${
      done
        ? `<div class="as-foot">${s.what === "hide" ? `<button class="btn primary" type="button" data-close>Done</button>` : `<button class="btn" type="button" data-fd-start>Add another</button><button class="btn primary" type="button" data-fd-open>Open ${one}</button>`}</div>`
        : ""
    }`;
  },

  // ---------- what the buttons do
  complain(text) {
    this.s.err = text;
    this.draw();
    $(".as-err", this.w())?.scrollIntoView({ block: "nearest" });
  },
  go(by) {
    const s = this.s,
      at = this.steps()[s.step];
    let no = "";
    if (by > 0 && at === "server" && !$("[name=fd-srv]:checked", this.w())) no = "Choose a server first.";
    if (by > 0 && at === "folders" && !s.picked.length)
      no = s.browse ? "Press Choose first, or tick a folder above." : "Tick at least one folder first.";
    if (no) return this.complain(no);
    Object.assign(s, { step: s.step + by, browse: null, err: "" });
    this.draw();
    $(".as-body", this.w()).scrollTop = 0;
    this.w().focus();
  },
  bad() {
    const s = this.s,
      seen = new Set(
        this.m()
          .roots.filter(n => n !== s.root)
          .map(n => n.toLowerCase()),
      );
    for (const x of s.picked) {
      x.name = x.name.trim();
      if (!/^[A-Za-z0-9][A-Za-z0-9 ._-]*$/.test(x.name))
        return "A name needs to start with a letter or number, and can have spaces, dots and dashes.";
      if (seen.has(x.name.toLowerCase()))
        return `There's already a folder called ${x.name} here. Give this one another name.`;
      seen.add(x.name.toLowerCase());
    }
    return "";
  },
  // a copy between machines that involves this one would be cut short by the restart. (Its own server checks the rest.)
  copying(id) {
    return Xfers.live().some(j => !id || j.from.server === id || j.to.server === id);
  },
  async save(what) {
    const s = this.s,
      no =
        (what !== "hide" && this.bad()) ||
        (this.copying(s.id) && "Files are being copied to or from there. Wait for that to finish, then try again.");
    if (no) return this.complain(no);
    s.err = "";
    let r;
    try {
      r = await apiSend(this.url("/api/folders/save"), { what, root: s.root, folders: s.picked });
    } catch (e) {
      if (!e.cancelled) this.complain(e.message);
      return;
    }
    if (!r.id) return this.w().close(); // nothing was different
    Object.assign(s, { mode: "work", what, at: 1 });
    this.draw();
    const why = await this.wait(s, r.id);
    if (why) {
      s.mode = s.root ? "edit" : "add";
      if (this.s === s && this.w().open) this.complain(why);
      else toast(why, "bad");
      return this.reload(s).catch(() => {});
    }
    s.at = 2;
    if (this.s === s) this.draw();
    await this.reload(s).catch(() => {});
    const now = s.picked[0]?.name;
    if (what === "edit" && now !== s.root) Pins.renamed(s.id, s.root, now);
    if (what === "hide" && Pins.items.some(x => this.under(x, s))) Pins.save(Pins.items.filter(x => !this.under(x, s)));
    s.mode = "done";
    if (this.s === s && this.w().open) this.draw();
    else
      toast(
        what === "hide" ? `${s.root} is no longer in Files` : what === "add" ? "Your folders are ready" : "Saved",
        "good",
      );
  },
  under: (x, s) => x.m === s.id && (x.path === s.root || x.path.startsWith(`${s.root}/`)),
  // Ask how it went until that server is back and says. "" once it has worked, or why it didn't.
  async wait(s, job) {
    const end = Date.now() + 240000; // it gives itself 90 seconds to start, then puts things back
    while (Date.now() < end) {
      await new Promise(r => setTimeout(r, 1000));
      try {
        const r = await fetch(this.url("/api/folders", s.id), { signal: AbortSignal.timeout(8000) });
        if (r.status === 401) return (toSignIn(), "Signed out");
        if (!r.ok) continue; // it's still starting
        const last = (await r.json()).job.last;
        if (last?.id === job) return last.ok ? "" : last.detail;
      } catch {}
    }
    return `${this.name(s.id)} hasn't come back to say how it went. Look at its log on that machine: docker logs ${s.id ? "labkeel-agent" : "labkeel"}`;
  },
  // the Files page again, with the folders there are now
  async reload(s) {
    S.meta = await api("/api/meta");
    const here = Files.machines[0];
    Object.assign(here, { writable: S.meta.file_writable || {}, roots: S.meta.file_roots || [] });
    const want = ((await this.get("/api/folders", s.id)).folders || []).map(f => f.name).join("/");
    for (let n = 0; n < 10; n++) {
      await Files.loadMachines(); // another server's agent says which folders it has when it next reports
      const m = Files.machine(s.id);
      if (!m || (m.connected && [...m.roots].sort().join("/") === want.split("/").sort().join("/"))) break;
      await new Promise(r => setTimeout(r, 1500));
    }
    for (const r of here.roots) if (!here.nodes.has(r)) here.nodes.set(r, fnode(r));
    const m = Files.machine(s.id),
      gone = p => !m.roots.includes(p.split("/")[0]);
    for (const p of [...m.nodes.keys()]) if (gone(p)) m.nodes.delete(p);
    if (Files.m !== m) return Files.renderTree();
    const cur = Files.current,
      renamed = s.what === "edit" && cur && gone(cur) ? s.picked[0].name + cur.slice(s.root.length) : null;
    if (cur && !gone(cur)) return Files.list(cur);
    Files.current = "";
    return Files.open((s.id ? `@${s.id}/` : "") + (renamed || ""));
  },
  // the Files page for a server that shares nothing yet, or "" when there's something else to say about it
  empty(m) {
    if (m.roots.length || (!m.here && (m.state === "offline" || !m.files || !m.connected))) return "";
    return `<div class="fd-empty">${ic("folder")}<h2>No folders from ${esc(m.name)} yet</h2><p>Choose which of its folders you'd like to see here. Nothing else on it is shown.</p>${this.viewer() ? "" : `<button class="btn primary" type="button" data-fd-start>Add a folder</button>`}</div>`;
  },
  // "Folder settings" for a menu, for one of the folders at the top of a server that allows it
  item(path, id) {
    const m = this.m(id);
    return (
      !!m &&
      !this.viewer() &&
      m.roots.includes(path) &&
      (m.here || m.folders === true) && { i: "edit", t: "Folder settings", run: () => this.edit(id, path) }
    );
  },
  click(e) {
    const s = this.s,
      b = e.target.closest("button"),
      d = b?.dataset;
    if (!b) return;
    if ("close" in d) return this.w().close();
    if ("fdStart" in d) return this.start(s.id);
    if ("fdStep" in d) return this.go(+d.fdStep);
    if ("fdSave" in d) return this.save(s.mode);
    if ("fdLook" in d) return this.look(d.fdLook);
    if ("fdUse" in d) return this.use();
    if ("fdHow" in d) {
      e.preventDefault(); // it's inside the server's own label
      s.how = s.how === d.fdHow ? null : d.fdHow;
      this.draw();
      return $(".as-lock", this.w())?.scrollIntoView({ block: "nearest" });
    }
    if ("fdCopy" in d) return AppWin.copy(this.cmd(d.fdCopy));
    if ("fdAllow" in d) return this.check1(d.fdAllow);
    if ("fdOpen" in d) {
      this.w().close();
      return Files.open((s.id ? `@${s.id}/` : "") + s.picked[0].name);
    }
    if ("fdHide" in d)
      return Confirm.open({
        title: `Remove ${s.root} from Files?`,
        body: `<p>The folder and everything in it stay on ${esc(this.name())}. It just stops showing here.</p>${
          s.picked[0].change
            ? "<p>Anything from it in the Bin can be put back only after you add the folder again with the same name.</p>"
            : ""
        }${this.note()}`,
        ok: "Remove from Files",
        onOk: () => this.save("hide"),
      });
  },
  input(e) {
    const s = this.s,
      d = e.target.dataset,
      calm = () => {
        s.err = "";
        $(".as-err", this.w())?.remove();
      };
    if (e.target.name === "fd-srv") {
      this.server1(e.target.value);
      calm();
    }
    if (e.target.id === "fd-path") s.browse.typed = e.target.value; // so drawing it again keeps it
    if ("fdPick" in d) {
      this.pick(d.fdPick, e.target.checked);
      calm();
    }
    if ("fdName" in d) {
      s.picked[d.fdName].name = e.target.value;
      calm();
    }
    if ("fdChange" in d) {
      s.picked[d.fdChange].change = e.target.checked;
      this.draw();
      $(`[data-fd-change="${d.fdChange}"]`, this.w()).focus();
    }
  },
};
FolderWin.w().addEventListener("click", e => FolderWin.click(e));
FolderWin.w().addEventListener("input", e => FolderWin.input(e));
FolderWin.w().addEventListener("keydown", e => {
  if (e.key !== "Enter" || !e.target.matches("#fd-path")) return;
  e.preventDefault();
  FolderWin.use();
});
$("#view-files").addEventListener("click", e => {
  const b = e.target.closest("[data-fd-start], [data-fd-edit]");
  if (!b) return;
  showTree(false);
  "fdEdit" in b.dataset ? FolderWin.edit(Files.m.id, b.dataset.fdEdit) : FolderWin.start();
});
// a right click (or a long press) on a folder in the tree that has settings
$("#f-tree").addEventListener("contextmenu", e => {
  const b = e.target.closest("[data-go]"),
    x = b && FolderWin.item(b.dataset.go, b.dataset.m);
  if (!x) return;
  e.preventDefault();
  const open = { i: "open", t: "Open", run: () => Files.list(b.dataset.go, b.dataset.m) };
  PopMenu.open(`Actions for ${b.dataset.go}`, "", [open, x], e.clientX ? { x: e.clientX, y: e.clientY } : b);
});
