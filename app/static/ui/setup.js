// LabKeel dashboard — setup.js (16 of 18; index.html loads them in order).
// The set-up page (#setup): what LabKeel found on this machine, in four steps. It opens straight after the first
// account is made, and from Settings → General. Looking changes nothing; only the Services step (when you go on
// from it) and the switches (after you review them) do.
"use strict";

const Setup = {
  STEPS: ["This machine", "Drives and pools", "Services", "What LabKeel may change"],
  at: 0,
  data: null,
  files: null,
  inited: false,

  init() {
    if (this.inited) return;
    this.inited = true;
    $("#su-back").addEventListener("click", () => this.show(this.at - 1));
    $("#su-next").addEventListener("click", () => this.next());
    $("#su-body").addEventListener("change", () => {
      if (this.at === 3) $("#su-review").disabled = !Object.keys(this.wanted()).length;
    });
    $("#su-body").addEventListener("click", e => {
      if (e.target.id === "su-review") this.reviewSwitches();
    });
  },

  async open() {
    this.init();
    this.show(0, true);
    try {
      [this.data, this.files] = await Promise.all([api("/api/discover"), api("/api/config/files")]);
      this.show(0);
    } catch (e) {
      $("#su-body").innerHTML = `<div class="banner bad">${esc(e.message)}</div>`;
    }
  },

  show(i, loading) {
    this.at = i;
    $("#su-steps").innerHTML = this.STEPS.map(
      (t, n) =>
        `<li class="${n < i ? "done" : n === i ? "now" : ""}"${n === i ? ' aria-current="step"' : ""}><span>${n < i ? "✓" : n + 1}</span>${esc(t)}</li>`,
    ).join("");
    $("#su-body").innerHTML = loading
      ? `<div class="muted">Looking at this machine…</div>`
      : [this.machine, this.storage, this.services, this.switches][i].call(this);
    $("#su-back").hidden = i === 0;
    $("#su-next").textContent = i === this.STEPS.length - 1 ? "Done" : "Next";
    $("#su-next").disabled = !!loading;
  },

  async next() {
    if (this.at === 2) {
      // going on from Services saves what's switched on there
      const picked = $$("#su-body input[data-ctr]:checked").map(x => x.dataset.ctr);
      try {
        await apiSend("/api/discover/services", { containers: picked });
        loadServices(true).catch(() => {});
      } catch (e) {
        return toast(e.message, "bad");
      }
    }
    if (this.at === this.STEPS.length - 1) location.hash = "#overview";
    else this.show(this.at + 1);
  },

  section(title, lede, body) {
    return `<section class="set"><div class="set-head"><div><h2>${title}</h2><p class="muted set-lede">${lede}</p></div></div>
      <div class="set-body">${body}</div></section>`;
  },

  machine() {
    const rows = this.data.machine.map(
      c => `<div class="sec-row"><span class="dot ${c.state === "info" ? "" : c.state}" aria-hidden="true"></span>
        <div><b>${esc(c.name)}:</b> ${esc(c.found)}${c.note ? `<p>${esc(c.note)}</p>` : ""}</div></div>`,
    );
    return (
      this.section(
        "This machine",
        "What LabKeel found here. Nothing has been changed.",
        `<div class="sec-list">${rows.join("")}</div>`,
      ) +
      this.section(
        "Power use",
        "What each part draws now, worked out from the hardware found. There's nothing to fill in.",
        `<div class="list">${powerParts(this.data.power)}</div>
      <p class="st-note">Add your electricity price in <a href="#settings:server">Settings → Restarts and power</a> to see what it costs.</p>`,
      )
    );
  },

  storage() {
    const d = this.data,
      // an array's members are partitions (sdb1) or whole drives (sdb): either way, not "other drives"
      inArray = new Set(d.raid.flatMap(a => a.devices.flatMap(x => [x, x.replace(/p?\d+$/, "")])));
    const driveText = list => list.map(x => esc(x.label || x.device.replace("/dev/", ""))).join(", ") || "none found";
    const pools = d.pools.map(p => {
      const ok = p.health === "ONLINE";
      return `<div class="li"><span class="dot ${ok ? "good" : "bad"}" aria-hidden="true"></span><span class="grow">
        <b>${esc(p.name)}</b> <span class="muted">ZFS pool · ${fmtBytes(p.free)} free of ${fmtBytes(p.size)}${p.scan ? ` · ${esc(p.scan)}` : ""}</span>
        <br><span class="faint fs-13">Drives: ${driveText(d.drives.filter(x => (x.pools || []).includes(p.name)))}</span></span>
        <span class="tag ${ok ? "good" : "bad"}">${esc(p.health)}</span></div>`;
    });
    const arrays = d.raid.map(
      a => `<div class="li"><span class="dot ${a.healthy ? "good" : "bad"}" aria-hidden="true"></span><span class="grow">
        <b>${esc(a.name)}</b> <span class="muted">${esc(a.level || "RAID")} · ${esc(a.devices.join(", "))}</span>
        ${a.progress ? `<br><span class="faint fs-13">${esc(a.progress.what)}: ${a.progress.percent}%</span>` : ""}</span>
        <span class="tag ${a.healthy ? "good" : "bad"}">${a.healthy ? "Healthy" : a.failed.length ? "Drive failed" : esc(a.state)}</span></div>`,
    );
    const others = d.drives
      .filter(x => !(x.pools || []).length && !inArray.has(String(x.device).replace("/dev/", "")))
      .map(
        x => `<div class="li"><span class="dot ${x.status === "good" ? "good" : x.status === "unknown" ? "" : x.status}" aria-hidden="true"></span>
        <span class="grow"><b>${esc(x.label || x.device)}</b> <span class="muted">${esc(x.model || "")}${x.capacity ? ` · ${fmtBytes(x.capacity)}` : ""}${
          (x.mounts || []).length ? ` · mounted at ${esc(x.mounts.join(", "))}` : " · not mounted"
        }</span></span>${x.temp != null ? `<span class="tag">${x.temp} °C</span>` : ""}</div>`,
      );
    const group = (title, rows, none) =>
      `<h3 class="su-h">${title}</h3>${rows.length ? `<div class="list">${rows.join("")}</div>` : `<p class="muted m-0">${none}</p>`}`;
    return this.section(
      "Drives and pools",
      "LabKeel watches all of these: each drive's health every 10 minutes, and each pool's state and space. It won't format, import or change any of them.",
      group("ZFS pools", pools, "No ZFS pools here.") +
        group("Software RAID (mdadm)", arrays, "No software RAID arrays here.") +
        group("Other drives", others, "Every drive is in a pool or an array.") +
        `<p class="st-note">Choose what you're warned about in <a href="#settings:alerts">Settings → Alerts</a>, and what counts as too hot in <a href="#settings:storage">Settings → Drives</a>.</p>`,
    );
  },

  services() {
    const d = this.data;
    const rows = d.services.map(s => {
      const on = d.services_saved ? s.chosen : !s.listed && (s.known || s.answers);
      const url = s.url.replace("{host}", location.hostname);
      return `<div class="li"><span class="grow"><b>${esc(s.name)}</b> ${
        s.answers ? '<span class="tag good">Answering</span>' : '<span class="tag">Not answering</span>'
      }<br><span class="muted fs-13">${esc(url)} · container ${esc(s.container)}</span></span>${
        s.listed
          ? '<span class="tag">Already on the Services page</span>'
          : `<label class="switch"><input type="checkbox" data-ctr="${esc(s.container)}"${on ? " checked" : ""}><span class="switch-ui" aria-hidden="true"></span><span class="sr">Show ${esc(s.name)} on the Services page</span></label>`
      }</div>`;
    });
    return this.section(
      "Services",
      "Found from the running containers and the ports they open. The ones switched on go on the Services page when you go on, each with a light saying whether it answers.",
      rows.length
        ? `<div class="list">${rows.join("")}</div><p class="st-note">You can rename them and give them logos later. Apps added on the Apps page appear there by themselves.</p>`
        : `<p class="muted m-0">No running container has a web page on a port of this machine.</p>`,
    );
  },

  switches() {
    const f = this.files,
      why = f.compose_missing; // only a compose file LabKeel can't find stops these
    const how = {
      "first-run":
        "You made this account with the set-up code, so you can choose these now. Changing them later takes a one-time code from the server's log, or LABKEEL_ALLOW_CONFIG_CHANGES=1.",
      code: "Changing these takes a one-time code from the server's log, to show you can get at the machine. You'll be asked for it when you save.",
    }[f.switches_by];
    const rows = this.data.switches.map(
      s => `<div class="li"><span class="grow"><span class="mono fs-13-5">${esc(s.name)}</span><br><span class="muted fs-13">${esc(s.note.replace(/^1 = (.)/, (_, c) => c.toUpperCase()))}</span></span>
        <label class="switch"><input type="checkbox" data-switch="${esc(s.name)}"${s.on ? " checked" : ""}${why ? " disabled" : ""}><span class="switch-ui" aria-hidden="true"></span><span class="sr">${esc(s.name)}</span></label></div>`,
    );
    return this.section(
      "What LabKeel may change",
      "Everything starts off, so LabKeel only looks. Turn on what you'd like to do from here. Each is a real power over the machine, and each use asks for your password again and goes in the activity log.",
      (why || how ? `<div class="banner info">${esc(why || how)}</div>` : "") +
        `<div class="list">${rows.join("")}</div>
        <div class="toolbar jc-end"><button class="btn primary" type="button" id="su-review" disabled>Review and restart LabKeel…</button></div>`,
    );
  },

  wanted() {
    const out = {};
    $$("#su-body input[data-switch]").forEach(x => {
      const was = this.data.switches.find(s => s.name === x.dataset.switch).on;
      if (x.checked !== was) out[x.dataset.switch] = x.checked;
    });
    return out;
  },

  async reviewSwitches() {
    try {
      const r = await apiSend("/api/config/switches", { set: this.wanted() });
      ConfigReview.open(r);
    } catch (e) {
      toast(e.message, "bad");
    }
  },
};
