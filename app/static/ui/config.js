// LabKeel dashboard — config.js (16 of 17; index.html loads them in order).
// Settings → Configuration files: LabKeel's own docker-compose.yml, config.json and each app's compose file, as
// text. Saving shows what will change, is checked by the server first, and asks for the password again.
"use strict";

const ConfigFiles = {
  list: null,
  file: null,
  inited: false,

  init() {
    if (this.inited) return;
    this.inited = true;
    $("#cfg-files").addEventListener("click", e => {
      const b = e.target.closest("button[data-file]");
      if (b && b.dataset.file !== this.file?.id) this.switchTo(b.dataset.file);
    });
    $("#cfg-undo").addEventListener("click", () => ($("#cfg-text").value = this.file.text));
    $("#cfg-review").addEventListener("click", () => this.review());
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
