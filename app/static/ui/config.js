// LabKeel dashboard — config.js (16 of 17; index.html loads them in order).
// Settings → Configuration files: LabKeel's own docker-compose.yml, config.json and each app's compose file. A
// compose file can be shown as a form or as text; the form edits the same text, a line at a time. Saving shows
// what will change, is checked by the server first, and asks for the password again.
"use strict";

const ConfigFiles = {
  list: null,
  file: null,
  inited: false,
  mode: "form", // or "text": a compose file's last choice, kept in this browser

  init() {
    if (this.inited) return;
    this.inited = true;
    $("#cfg-files").addEventListener("click", e => {
      const b = e.target.closest("button[data-file]");
      if (b && b.dataset.file !== this.file?.id) this.switchTo(b.dataset.file);
    });
    $("#cfg-undo").addEventListener("click", () => {
      $("#cfg-text").value = this.file.text;
      this.show();
    });
    $("#cfg-review").addEventListener("click", () => this.review());
    $("#cfg-mode").addEventListener("click", e => {
      const b = e.target.closest("button[data-mode]");
      if (!b) return;
      this.mode = b.dataset.mode;
      try {
        localStorage.setItem("hd-cfg-mode", this.mode);
      } catch {}
      this.show();
    });
    try {
      this.mode = localStorage.getItem("hd-cfg-mode") || "form";
    } catch {}
    ComposeForm.init();
  },

  // the file as a form or as text: config.json is always text (the form would lay it out afresh)
  show() {
    const form = this.mode === "form" && this.file.kind === "compose";
    $("#cfg-mode").hidden = this.file.kind !== "compose";
    $$("#cfg-mode button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.mode === this.mode)));
    $("#cfg-form").hidden = !form;
    $("#cfg-text").hidden = form;
    if (form) ComposeForm.render();
  },

  // another file: with unsaved changes in this one, ask first
  switchTo(id) {
    if (!this.file || $("#cfg-text").value === this.file.text) return this.open(id);
    Confirm.open({
      title: "Leave without saving?",
      ok: "Leave without saving",
      body: `<p>Your changes to ${esc(this.file.name)} haven't been saved.</p>`,
      onOk: () => this.open(id),
    });
  },

  async load() {
    this.init();
    try {
      this.list = await api("/api/config/files");
    } catch (e) {
      $("#cfg-note").innerHTML = `<div class="banner bad">${esc(e.message)}</div>`;
      return;
    }
    const why = [this.list.why_not, this.list.compose_missing && `Compose files: ${this.list.compose_missing}`].filter(
      Boolean,
    );
    $("#cfg-note").innerHTML = why.map(w => `<div class="banner info">${esc(w)}</div>`).join("");
    $("#cfg-text").readOnly = !this.list.can_change;
    $("#cfg-review").hidden = $("#cfg-undo").hidden = !this.list.can_change;
    const still = this.list.files.find(f => f.id === this.file?.id);
    await this.open(still ? still.id : this.list.files[0].id, !!still);
  },

  async open(id, keepEdits) {
    const edits = keepEdits && this.file ? $("#cfg-text").value : null;
    try {
      this.file = await api(`/api/config/file/${encodeURIComponent(id)}`);
    } catch (e) {
      return toast(e.message, "bad");
    }
    $("#cfg-files").innerHTML = this.list.files
      .map(f => `<button type="button" data-file="${esc(f.id)}" aria-pressed="${f.id === id}">${esc(f.name)}</button>`)
      .join("");
    $("#cfg-path").textContent = this.file.path;
    $("#cfg-text").value = edits ?? this.file.text;
    this.show();
  },

  async review() {
    const text = $("#cfg-text").value;
    try {
      const r = await apiSend(`/api/config/file/${encodeURIComponent(this.file.id)}/check`, { text });
      ConfigReview.open({ ...this.file, text, changes: r.changes, problems: r.problems });
    } catch (e) {
      toast(e.message, "bad");
    }
  },
};
$("#cfg-text").addEventListener("keydown", e => {
  if (e.key !== "Tab" || e.target.readOnly) return; // Tab types two spaces, as YAML wants; Esc then Tab leaves
  e.preventDefault();
  e.target.setRangeText("  ", e.target.selectionStart, e.target.selectionEnd, "end");
});

// ---------- a compose file as a form
// It reads the usual layout (services → a service → "key: value" lines and "- item" lists) a line at a time, and
// writes a change back into its own line only, so comments and spacing stay as they were. Anything it doesn't
// read stays in the text, untouched: Text shows all of it.
const Yaml = {
  // a line's value and what's around it: '    image: plex  # note' → pre '    image: ', value 'plex', post '  # note'
  split(line, pre) {
    const rest = line.slice(pre.length),
      q = rest[0] === '"' || rest[0] === "'" ? rest[0] : "";
    const end = q ? rest.indexOf(q, 1) : -1;
    if (end > 0) return { pre, value: rest.slice(1, end), quote: q, post: rest.slice(end + 1) };
    const m = /^(.*?)(\s+#.*)?$/.exec(rest);
    return { pre, value: m[1].trimEnd(), quote: "", post: m[2] || "" };
  },
  // put a new value in, keeping its quotes, or adding them where YAML needs them (or `quote` asks)
  join(p, value, quote) {
    if (p.map) {
      // a "NAME: value" line, shown as NAME=value
      const [name, ...rest] = value.split("=");
      return this.join({ ...p, map: false, pre: p.pre + (name.trim() || "NAME") + p.sep }, rest.join("="), quote);
    }
    const q = p.quote || (quote || /^$|^[\s'"&*!|>%@`{[\]},?#-]|: |\s#|\s$/.test(value) ? '"' : "");
    const v =
      q === '"' ? value.replace(/\\/g, "\\\\").replace(/"/g, '\\"') : q === "'" ? value.replace(/'/g, "''") : value;
    return p.pre + q + v + q + p.post;
  },
  // escaped quotes or backslashes inside quotes: left to Text, rather than risk changing what they mean
  tricky: p => !!p.quote && /\\|''/.test(p.value),

  // the services: [{name, end (its last line), indent (of its keys), fields: {image: part}, lists: {ports: {line,
  // indent, items: [part], map (environment as "NAME: value" lines), odd}}}], or null with no "services:" at the top
  read(text) {
    const lines = text.split("\n"),
      top = lines.findIndex(l => /^services:\s*(#.*)?$/.test(l));
    if (top < 0) return null;
    const out = [];
    let svcIndent = null,
      cur = null,
      list = null;
    for (let i = top + 1; i < lines.length; i++) {
      const l = lines[i],
        t = l.trim(),
        n = l.length - l.trimStart().length;
      if (!t || t.startsWith("#")) continue;
      if (n === 0) break; // the next top-level section (volumes:, networks:)
      svcIndent ??= n;
      if (n === svcIndent) {
        const m = /^\s*([\w.-]+):\s*(#.*)?$/.exec(l);
        cur = m ? { name: m[1], end: i, indent: null, fields: {}, lists: {} } : null;
        if (cur) out.push(cur);
        list = null;
        continue;
      }
      if (!cur) continue;
      cur.end = i;
      cur.indent ??= n;
      if (n === cur.indent) {
        const m = /^(\s*)([\w.-]+):(\s*)(.*)$/.exec(l);
        list = null;
        if (!m) continue;
        if (m[4] && !m[4].startsWith("#")) cur.fields[m[2]] = { line: i, ...this.split(l, m[1] + m[2] + ":" + m[3]) };
        else list = cur.lists[m[2]] = { line: i, indent: n + 2, items: [], map: false };
      } else if (list) {
        const item = /^\s*-\s+/.exec(l),
          pair = !list.items.length || list.map ? /^(\s*)([\w.-]+):(\s*)/.exec(l) : null,
          same = !list.items.length || n === list.indent;
        list.indent = n;
        if (item && same && !list.map) list.items.push({ line: i, ...this.split(l, item[0]) });
        else if (pair && same && lines[list.line].trim().startsWith("environment")) {
          const p = this.split(l, pair[0]);
          list.map = true;
          list.items.push({
            ...p,
            line: i,
            map: true,
            pre: pair[1],
            sep: ":" + (pair[3] || " "),
            value: `${pair[2]}=${p.value}`,
          });
        } else list.odd = true; // something else, or an item over several lines
      }
    }
    return out;
  },
};

const ComposeForm = {
  LISTS: [
    ["ports", "Ports", "this machine : container, such as 8080:80"],
    ["volumes", "Folders", "this machine : container, such as /srv/media:/media (add :ro for read only)"],
    ["environment", "Environment", "NAME=value"],
  ],
  RESTART: ["no", "always", "unless-stopped", "on-failure"],
  parts: {},
  svcs: [],

  init() {
    const box = $("#cfg-form");
    box.addEventListener("input", e => this.change(e.target));
    box.addEventListener("click", e => {
      const add = e.target.closest("[data-add]"),
        del = e.target.closest("[data-del]");
      if (add) this.add(...add.dataset.add.split(":"));
      if (del) this.edit(lines => lines.splice(+del.dataset.del, 1));
    });
  },

  // change the text's lines, then show the form again (lines have moved)
  edit(fn, focus) {
    const lines = $("#cfg-text").value.split("\n");
    fn(lines);
    $("#cfg-text").value = lines.join("\n");
    this.render();
    if (focus != null) $(`#cfg-form [data-line="${focus}"]`)?.focus();
  },

  // one field changed: just its own line
  change(x) {
    const p = this.parts[x.dataset.line];
    if (!p) return;
    const value = x.type === "checkbox" ? `${x.dataset.name}=${x.checked ? 1 : 0}` : x.value;
    const lines = $("#cfg-text").value.split("\n");
    lines[p.line] = Yaml.join(p, value, x.dataset.list === "ports");
    $("#cfg-text").value = lines.join("\n");
  },

  // a new item at the end of a list, or the list itself if the service hasn't got one yet
  add(si, key) {
    const s = this.svcs[si],
      l = s.lists[key],
      pad = n => " ".repeat(n);
    const at = l ? (l.items.length ? l.items[l.items.length - 1].line : l.line) + 1 : s.end + 1;
    const item = `${pad(l ? l.indent : s.indent + 2)}${l?.map ? 'NAME: ""' : key === "ports" ? '- ""' : "- "}`;
    this.edit(lines => lines.splice(at, 0, ...(l ? [item] : [`${pad(s.indent)}${key}:`, item])), at + (l ? 0 : 1));
  },

  render() {
    const svcs = (this.svcs = Yaml.read($("#cfg-text").value) || []),
      off = !ConfigFiles.list.can_change;
    this.parts = {};
    const field = (p, extra = "") => {
      this.parts[p.line] = p;
      return `data-line="${p.line}"${off || Yaml.tricky(p) ? " disabled" : ""}${extra}`;
    };
    const restart = p => {
      const opts = this.RESTART.includes(p.value) ? this.RESTART : [p.value, ...this.RESTART];
      return `<select class="input" ${field(p)}>${opts.map(o => `<option${o === p.value ? " selected" : ""}>${esc(o)}</option>`).join("")}</select>`;
    };
    const item = (p, key) => {
      const flag = key === "environment" && /^(LABKEEL_ALLOW_\w+)=([01])$/.exec(p.value); // LabKeel's switches
      const input = flag
        ? `<label class="switch"><input type="checkbox" data-name="${flag[1]}"${flag[2] === "1" ? " checked" : ""} ${field(p)}><span class="switch-ui" aria-hidden="true"></span><span class="mono fs-13-5">${esc(flag[1]).replace(/_/g, "_<wbr>")}</span></label>`
        : `<input class="input mono" value="${esc(p.value)}" aria-label="${esc(key)}" ${field(p, ` data-list="${key}"`)}>`;
      return `<div class="cfg-row">${input}${off ? "" : `<button class="btn" type="button" data-del="${p.line}" aria-label="Remove">✕</button>`}</div>`;
    };
    const list = (s, si, [key, label, hint]) => {
      const l = s.lists[key];
      if (l?.odd)
        return `<div class="field"><span class="cfg-k">${label}</span><p class="muted m-0">Laid out in a way the form doesn't read: see Text.</p></div>`;
      if (!l && off) return "";
      return `<div class="field"><span class="cfg-k">${label} <span class="faint fs-13">${esc(hint)}</span></span>
        ${(l?.items || []).map(p => item(p, key)).join("")}
        ${off ? "" : `<button class="linkbtn" type="button" data-add="${si}:${key}">Add ${label === "Environment" ? "a setting" : label === "Ports" ? "a port" : "a folder"}</button>`}</div>`;
    };
    $("#cfg-form").innerHTML = svcs.length
      ? svcs
          .map(
            (s, si) => `<section class="cfg-svc"><h3>${esc(s.name)}</h3>
          ${s.fields.image ? `<label class="field"><span class="cfg-k">Image</span><input class="input mono" value="${esc(s.fields.image.value)}" ${field(s.fields.image)}></label>` : ""}
          ${s.fields.restart ? `<label class="field"><span class="cfg-k">Restart</span>${restart(s.fields.restart)}</label>` : ""}
          ${this.LISTS.map(x => list(s, si, x)).join("")}</section>`,
          )
          .join("")
      : `<p class="muted m-0">This file has no services the form can read. Text shows all of it.</p>`;
  },
};

// The review dialog, for the editor and the set-up page's switches: what will change, any problem the server
// found, then Save, or Save and apply for a compose file (for LabKeel's own, that restarts it).
const ConfigReview = {
  f: null,
  open(f) {
    this.f = f;
    const own = f.id === "labkeel";
    $("#cfr-title").textContent = `Save ${f.name}?`;
    $("#cfr-path").textContent = f.path;
    $("#cfr-problems").hidden = !(f.problems || []).length;
    $("#cfr-problems").textContent = (f.problems || []).join(" ");
    $("#cfr-diff").innerHTML = f.changes.length
      ? f.changes
          .map(l => `<span class="${{ "+": "add", "-": "del", "@": "at" }[l[0]] || ""}">${esc(l) || " "}</span>`)
          .join("\n")
      : `<span class="muted">Nothing has changed.</span>`;
    $("#cfr-note").textContent =
      f.kind === "json"
        ? "LabKeel reads it again by itself. The old one is kept in LabKeel's data folder."
        : own
          ? "Save and restart puts the change into effect: LabKeel restarts, and this page comes back by itself. The old file is kept."
          : "Save and apply runs docker compose up -d for this app. The old file is kept.";
    const blocked = !f.changes.length || !!(f.problems || []).length;
    $("#cfr-save").disabled = $("#cfr-apply").disabled = blocked;
    $("#cfr-apply").hidden = f.kind !== "compose";
    $("#cfr-save").hidden = !!f.switches; // the switches only count once LabKeel restarts
    $("#cfr-code-row").hidden = f.by !== "code";
    $("#cfr-code").value = "";
    $("#cfr-apply").textContent = own ? "Save and restart LabKeel" : "Save and apply";
    $("#cfr-save").className = f.kind === "compose" ? "btn" : "btn primary";
    $("#cfr-dlg").showModal();
  },
  async save(apply) {
    const f = this.f,
      at = `/api/config/file/${encodeURIComponent(f.id)}`;
    try {
      if (f.switches) {
        const r = await apiSend("/api/config/switches/apply", {
          set: f.switches,
          hash: f.hash,
          code: $("#cfr-code").value,
        });
        $("#cfr-dlg").close();
        return r.restarting ? SelfSplash.show(false) : toast("Nothing to change");
      }
      await apiSend(`${at}/save`, { text: f.text, hash: f.hash });
      $("#cfr-dlg").close();
      if (apply) {
        const r = await apiSend(`${at}/apply`);
        if (r.restarting) return SelfSplash.show(false);
      }
      toast(apply ? `Saved and applied ${f.name}` : `Saved ${f.name}`);
      if (currentView === "settings") ConfigFiles.load();
    } catch (e) {
      if (!e.cancelled) {
        $("#cfr-problems").hidden = false;
        $("#cfr-problems").textContent = e.message;
        if (!$("#cfr-dlg").open) toast(e.message, "bad");
      }
    }
  },
};
$("#cfr-cancel").addEventListener("click", () => $("#cfr-dlg").close());
$("#cfr-save").addEventListener("click", () => ConfigReview.save(false));
$("#cfr-apply").addEventListener("click", () => ConfigReview.save(true));
$("#cfr-askcode").addEventListener("click", async () => {
  try {
    const r = await apiSend("/api/config/switches/code");
    toast(`A code is in LabKeel's log now, for the next ${r.minutes} minutes`);
    $("#cfr-code").focus();
  } catch (e) {
    toast(e.message, "bad");
  }
});
