// LabKeel dashboard — major.js (19 of 23; index.html loads them in order).
// Moving an app to a new major version (see app/majorup.py): the dialog that asks when LabKeel needs an answer, which
// opens by itself if apps are moved automatically, and what a container's panel says about it. This server only.
"use strict";

const Major = {
  data: null,
  project: null, // the one the dialog is about
  plan: null, // what the server worked out for it: {state, why, plan}
  error: "",
  off: () => !!ON || !S.meta || (S.meta.auth && S.meta.user?.role !== "admin"),
  async load() {
    if (this.off()) return;
    const d = await api("/api/major"),
      was = this.data;
    this.data = d;
    if (changed("major", d)) {
      Logs.renderCtl();
      if (Apps.data) Apps.render();
    }
    for (const [p, j] of Object.entries(d.jobs)) {
      const before = was?.jobs[p];
      if (j.state === "running" && before?.state !== "running") this.follow();
      if (j.state !== "running" && before?.state === "running") this.ended(p, j);
    }
    this.pop();
  },
  // while one is going, look often enough to follow its steps
  follow() {
    if (this.timer) return;
    this.timer = setInterval(async () => {
      await this.load().catch(() => {}); // (LabKeel may be busy: the next look will do)
      if (!Object.values(this.data.jobs).some(j => j.state === "running")) {
        clearInterval(this.timer);
        this.timer = null;
      }
    }, 2000);
  },
  ended(p, j) {
    if (j.state === "done") toast(`${j.name} is on version ${j.major}`, "good");
    else toast(j.back ? `${j.name} ${j.major} didn't work, so it's back on the version before` : `${j.name} needs you`, "bad");
    loadContainers()
      .then(loadUpdates)
      .catch(() => {});
  },
  // what there is to say about the app a container belongs to
  of(c) {
    return (!this.off() && c?.project && this.data?.apps[c.project]) || null;
  },
  job(c) {
    return (!this.off() && c?.project && this.data?.jobs[c.project]) || null;
  },

  // ---------- in a container's panel. null: nothing here, so the usual notice shows
  banner(c) {
    const a = this.of(c),
      j = this.job(c),
      p = esc(c.project);
    if (j?.state === "running")
      return `<div class="banner info"><div><span class="spin" aria-hidden="true"></span><b>Moving ${esc(j.name)} to version ${esc(j.major)}…</b></div><ol class="upd-steps">${j.steps.map(s => `<li>${esc(s.text)}</li>`).join("")}</ol></div>`;
    const copy = this.data?.copies[c.project],
      kept =
        copy && !this.off()
          ? `<div class="upd-bar"><b>A copy from before version ${esc(copy.major)} is kept</b><details><summary>${fmtBytes(copy.size)}</summary><p>Delete it once you're happy with the new version.</p>${copy.folders.map(f => `<code>${esc(f)}</code>`).join("<br>")}</details><button class="btn small" type="button" data-major-tidy="${p}">Delete the copy</button></div>`
          : "";
    if (!a) return kept || null;
    const u = cUpdate(c),
      v = esc(a.major),
      go = t => `<button class="btn primary small" type="button" data-major="${p}">${t}</button>`;
    if (a.skipped)
      return `${kept}<div class="upd-bar"><b>Staying off version ${v}</b><details><summary>Why it's here</summary><p>You chose to skip it. LabKeel tells you about the version after that.</p></details><button class="btn small" type="button" data-major-skip="${p}" data-skip="0">Stop skipping</button></div>`;
    if (a.failed)
      return `${kept}<div class="banner bad"><div><b>${a.failed.stuck ? `Version ${v} didn't work, and LabKeel couldn't put it back.` : `Version ${v} didn't work, so it's back on the version before.`}</b><br>${esc(a.failed.why)}</div>${a.failed.stuck ? `<p>Copies of its data: ${a.failed.stuck.map(f => `<code>${esc(f)}</code>`).join(", ") || "none"}</p>` : ""}<div class="toolbar">${Updates.notes(u || {})}${a.failed.stuck ? "" : go("Try again")}</div></div>`;
    const when =
      this.data.on && a.state === "ready"
        ? `<span class="upd-when">LabKeel moves to it by itself from ${esc(this.data.time)}</span>`
        : a.asked
          ? `<span class="upd-when">Needs your answer</span>`
          : "";
    return `${kept}<div class="upd-bar major"><b>Version ${v} is out</b>${when}${Updates.notes(u || {})}${go(a.asked ? "Answer" : `Update to ${v}`)}</div>`;
  },

  // ---------- the dialog
  // by itself, once a session for each question, and never over something else that's open
  pop() {
    if (!this.data.on || $("dialog[open]")) return;
    for (const [p, a] of Object.entries(this.data.apps)) {
      if (!a.asked || a.skipped || a.failed || !["ask", "cant"].includes(a.state) || this.data.jobs[p]?.state === "running") continue;
      const key = `mj-later:${p}:${a.major}`;
      if (sessionStorage.getItem(key)) continue;
      sessionStorage.setItem(key, "1");
      return this.open(p, { state: a.state, why: a.why, plan: a.plan });
    }
  },
  async open(p, known) {
    Object.assign(this, { project: p, plan: known || null, error: "" });
    this.draw();
    $("#mj-dlg").showModal();
    if (known) return;
    try {
      const got = await apiSend(`/api/major/${encodeURIComponent(p)}/plan`);
      if (this.project === p) this.plan = got;
    } catch (e) {
      this.error = e.message;
    }
    if (this.project === p && $("#mj-dlg").open) this.draw();
  },
  draw() {
    const a = this.data.apps[this.project],
      got = this.plan,
      pl = got?.plan,
      v = esc(a?.major ?? ""),
      name = esc(pl?.name || this.project),
      url = pl?.notes_url || "";
    const li = x => `<li>${esc(x)}</li>`,
      notes = url ? `<a class="btn" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Release notes</a>` : "";
    let body, ok = "";
    if (this.error) body = `<p class="banner bad">${esc(this.error)}</p>`;
    else if (!got) body = `<p><span class="spin" aria-hidden="true"></span> Working out what it takes…</p>`;
    else if (got.state === "cant")
      body = `<p><b>LabKeel can't do this one by itself.</b> ${esc(got.why)}</p>`;
    else {
      const asks = pl.ask.length
        ? `<div class="mj-ask"><b>LabKeel needs you to check</b><ul>${pl.ask.map(li).join("")}</ul></div>`
        : "";
      body = `${asks}<p>LabKeel downloads it, stops ${name}, ${pl.folders.length ? `copies its data (${fmtBytes(pl.size)}), ` : ""}and starts version ${v}. That usually takes a few minutes. If it doesn't work, LabKeel puts ${pl.folders.length ? "everything it copied" : "the old version"} back.</p>
        ${pl.notes.length ? `<ul class="mj-notes">${pl.notes.map(li).join("")}</ul>` : ""}
        <details><summary>What changes</summary><ul>${pl.changes.map(li).join("")}${pl.files.map(f => `<li>In <code>${esc(f)}</code></li>`).join("")}${pl.folders.map(f => `<li>Copied first: <code>${esc(f)}</code></li>`).join("")}${pl.left.map(li).join("")}</ul></details>
        ${pl.ask.length ? `<label class="mj-sure"><input type="checkbox" id="mj-sure"> I've checked, and want to go ahead</label>` : ""}`;
      ok = `<button class="btn primary" type="button" id="mj-go"${pl.ask.length ? " disabled" : ""}>Update now</button>`;
    }
    $("#mj-dlg").innerHTML = `<form method="dialog"><h2 id="mj-title">${name} ${v}${got?.state === "ready" || !got ? "" : " needs you"}</h2><div class="mj-body">${body}</div>
      <div class="toolbar mj-foot"><button class="linkbtn" type="button" id="mj-skip">Skip version ${v}</button>${notes}<button class="btn" value="later" autofocus>Later</button>${ok}</div></form>`;
  },
  async go() {
    const p = this.project,
      b = $("#mj-go");
    b.disabled = true;
    try {
      await apiSend(`/api/major/${encodeURIComponent(p)}/start`, { major: this.data.apps[p].major });
      $("#mj-dlg").close();
      await this.load();
      const c = ownContainers().find(x => x.project === p && cUpdate(x)?.major);
      if (c) Logs.open(c.id); // its panel shows each step
    } catch (e) {
      b.disabled = false;
      if (!e.cancelled && e.message !== "Signed out") {
        this.error = e.message;
        this.draw();
      }
    }
  },
  async skip(p, on) {
    try {
      await apiSend(`/api/major/${encodeURIComponent(p)}/skip`, { skip: on });
      if ($("#mj-dlg").open) $("#mj-dlg").close();
      const n = this.data.apps[p]?.major;
      toast(on ? `Skipping version ${n}` : `No longer skipping version ${n}`, "", on ? { label: "Undo", run: () => this.skip(p, false) } : null);
      await this.load();
    } catch (e) {
      if (!e.cancelled) toast(e.message, "bad");
    }
  },
  tidy(p) {
    const c = this.data.copies[p];
    Confirm.open({
      title: "Delete the copy?",
      ok: "Delete",
      body: `<p>${esc(c.name)} keeps running. Without the copy (${fmtBytes(c.size)}), you can't go back to how it was before version ${esc(c.major)}.</p>`,
      onOk: async () => {
        try {
          await apiSend(`/api/major/${encodeURIComponent(p)}/tidy`);
          toast("Copy deleted", "good");
          await this.load();
        } catch (e) {
          if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
        }
      },
    });
  },
};
$("#mj-dlg").addEventListener("click", e => {
  if (e.target.closest("#mj-go")) Major.go();
  else if (e.target.closest("#mj-skip")) Major.skip(Major.project, true);
});
$("#mj-dlg").addEventListener("change", e => {
  if (e.target.id === "mj-sure") $("#mj-go").disabled = !e.target.checked;
});
// "Answer" on one of the Overview's notices opens the question itself
document.addEventListener("click", e => {
  const id = e.target.closest("a.attn-row")?.parentElement.querySelector("[data-attn-x], [data-attn-back]")?.dataset,
    [kind, p, , more] = (id?.attnX || id?.attnBack || "").split(":");
  if (kind !== "major" || more || !Major.data?.apps[p] || Major.off()) return;
  e.preventDefault();
  Major.open(p);
});
document.addEventListener("click", e => {
  const b = e.target.closest("[data-major], [data-major-skip], [data-major-tidy]");
  if (!b) return;
  if (b.dataset.major) {
    if ($("#app-win").open) $("#app-win").close();
    Major.open(b.dataset.major);
  } else if (b.dataset.majorSkip) Major.skip(b.dataset.majorSkip, b.dataset.skip !== "0");
  else Major.tidy(b.dataset.majorTidy);
});
