// LabKeel dashboard — settings.js (18 of 21; index.html loads them in order).
// The Settings page: the form and saving, security, the activity log, signing out, and LabKeel updating
// itself.
"use strict";

// The Settings page: its tabs, saving each change as it's made (with the password where needed), finding a
// setting, status and the activity log
const Settings = {
  data: null,
  inited: false,
  PAGES: [
    "general",
    "alerts",
    "containers",
    "storage",
    "server",
    "graphs",
    "map",
    "appearance",
    "security",
    "advanced",
  ],
  OLD: { config: "advanced", activity: "advanced" }, // pages of their own until 0.5.10: old links still work
  form() {
    return $("#st-form");
  },
  // every setting's box, by its name in settings.json. A few switches stand for a number or a list instead
  // (data-virtual): off is 0 or none
  fields() {
    return [...this.form().elements].filter(el => el.name);
  },
  field(name) {
    return this.fields().find(el => el.name === name);
  },
  virtual(path) {
    return $(`#st-form [data-virtual="${path}"]`);
  },
  init() {
    if (this.inited) return;
    this.inited = true;
    const f = this.form();
    f.addEventListener("submit", e => {
      e.preventDefault();
      document.activeElement?.blur?.(); // Enter in a box: done with it, so it saves
    });
    f.addEventListener("change", e => this.changed(e.target));
    // part-way through typing: a refresh mustn't put the old value back (see fill)
    f.addEventListener("input", e => e.target.name && (e.target.dataset.typing = "1"));
    f.addEventListener("focusout", e => {
      this.flush();
      delete e.target.dataset.typing;
    });
    window.addEventListener("pagehide", () => this.flush());
    window.addEventListener("hashchange", () => this.flush());
    f.addEventListener("click", e => {
      const b = e.target.closest("[data-put-back]");
      if (b) this.putBack(b.dataset.putBack);
      const tab = e.target.closest(".ss-open");
      if (tab) this.find("");
    });
    $("#st-events").addEventListener("click", e => {
      if (e.target.id === "st-ev-more") {
        this.evShown = (this.evShown || 20) + 40;
        this.renderEvents();
      }
    });
    $("#st-plex-clear").addEventListener("click", () =>
      this.save({ plex: { clear_token: true } }, "Plex token removed").catch(() => {}),
    );
    $("#st-find").addEventListener("input", e => this.find(e.target.value));
    $("#st-find").addEventListener("keydown", e => {
      if (e.key === "Escape") this.find("");
    });
    $("#st-test").addEventListener("click", () => this.test());
    $("#st-restart-now").addEventListener("click", () => this.confirmRestart());
    $("#st-shutdown-now").addEventListener("click", () => confirmShutdown());
    $("#st-cleanup-now").addEventListener("click", () => this.cleanupNow());
    $("#sec-out").addEventListener("click", () => signOut(false));
    $("#sec-out-all").addEventListener("click", () =>
      Confirm.open({
        title: "Sign out everywhere?",
        ok: "Sign out everywhere",
        body: "<p>Every phone and computer signed in to the dashboard, including this one, will need the password again.</p>",
        onOk: () => signOut(true),
      }),
    );
    setInterval(() => {
      if (currentView === "settings" && !document.hidden) this.load();
    }, 30000);
  },
  async open(page) {
    // a viewer has no settings to change, except how it looks for them
    if (document.body.classList.contains("viewer")) return this.page(page === "graphs" ? page : "appearance");
    this.init();
    const name = this.OLD[page] || page;
    if (this.query) this.find("");
    this.page(this.PAGES.includes(name) ? name : this.lastPage || "general");
    if (this.OLD[page]) $(`#st-${page}`).scrollIntoView({ block: "start" });
    await this.load();
  },
  // Settings is split into tabs: one shows at a time
  page(name) {
    this.lastPage = name;
    if (name === "appearance") Appearance.render();
    if (name === "advanced") ConfigFiles.load();
    if (name === "map") MapSettings.show();
    if (name === "graphs") GraphSettings.show();
    $$("#st-form > section").forEach(el => (el.hidden = el.dataset.page !== name));
    $$("#st-nav a").forEach(a =>
      a.dataset.page === name ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"),
    );
    // where the tabs don't all fit they scroll sideways: bring the chosen one into view
    const nav = $("#st-nav"),
      tab = $(`#st-nav a[data-page="${name}"]`);
    if (tab && nav.scrollWidth > nav.clientWidth) {
      const n = nav.getBoundingClientRect(),
        t = tab.getBoundingClientRect();
      nav.scrollLeft += t.left - n.left - (n.width - t.width) / 2;
    }
  },

  /* ---- finding a setting: every tab at once, showing only the rows that match. They work as they are ---- */
  find(text) {
    const box = $("#st-find"),
      q = text.trim().toLowerCase(),
      was = this.query;
    if (box.value !== text) box.value = text;
    this.query = q;
    $("#view-settings").classList.toggle("searching", !!q);
    const mark = window.Highlight && CSS.highlights ? new Highlight() : null;
    if (!q) {
      $$("#st-form .no-hit").forEach(el => el.classList.remove("no-hit"));
      $("#st-found").hidden = true;
      CSS.highlights?.delete("st-find");
      if (was) this.page(this.lastPage || "general");
      return;
    }
    if (!was) Appearance.render(); // the one tab whose rows are only drawn when it's opened
    let n = 0;
    const words = q.split(/\s+/),
      hit = t => words.every(w => t.toLowerCase().includes(w));
    for (const sec of $$("#st-form > section")) {
      const head = $(".ss-h", sec),
        tab = $(`#st-nav a[data-page="${sec.dataset.page}"]`).textContent,
        rows = $$(".ss-b > .s, .ss-b .ap-row, #sec-list > .s", sec);
      if (!$(".ss-open", head))
        head.insertAdjacentHTML(
          "beforeend",
          `<a class="ss-open" href="#settings:${sec.dataset.page}">Open ${esc(tab)}</a>`,
        );
      const named = hit(`${$("h2", head).textContent} ${tab} ${sec.dataset.find || ""}`),
        found = rows.filter(r =>
          hit(
            $$("b, p, small", r)
              .map(x => x.textContent)
              .join(" "),
          ),
        ),
        big = sec.classList.contains("ss-big"); // a whole page of its own: just say where it is
      const show = big ? named : named || found.length;
      sec.hidden = !show || !!sec.classList.contains("hidden");
      rows.forEach(r => r.classList.toggle("no-hit", !big && found.length > 0 && !found.includes(r)));
      if (!show) continue;
      n += big ? 1 : found.length || rows.length;
      if (mark)
        for (const el of [$("h2", head), ...(big ? [] : rows.flatMap(r => $$("b, p", r)))])
          for (const t of el.childNodes)
            if (t.nodeType === 3)
              for (const w of words)
                for (
                  let i = t.data.toLowerCase().indexOf(w);
                  i >= 0;
                  i = t.data.toLowerCase().indexOf(w, i + w.length)
                ) {
                  const r = new Range();
                  r.setStart(t, i);
                  r.setEnd(t, i + w.length);
                  mark.add(r);
                }
    }
    if (mark) CSS.highlights.set("st-find", mark);
    $("#st-found").hidden = false;
    $("#st-found").textContent = n
      ? `${n} match${n === 1 ? "" : "es"} for “${text.trim()}”. Change them here, or open their tab.`
      : `Nothing matches “${text.trim()}”. Try another word, such as restart, update or drive.`;
  },

  async loadSecurity() {
    let d;
    try {
      d = await api("/api/security");
    } catch {
      return;
    }
    const t = d.tls || {},
      until = t.expires
        ? new Date(t.expires * 1000).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })
        : "";
    let conn;
    if (!d.https)
      conn = [
        "bad",
        "The connection isn't encrypted",
        'Passwords and everything on this page travel in plain text. Remove <span class="mono">LABKEEL_HTTPS: "off"</span> from docker-compose.yml, or only open the dashboard through Caddy over https.',
      ];
    else if (t.mode === "tailscale")
      conn = [
        t.error ? "warn" : "good",
        "The connection is encrypted",
        `Nobody on your network can read what you send. A trusted Tailscale certificate for <span class="mono">${esc(t.domain)}</span>, renewed automatically. Valid until ${esc(until)}.` +
          (t.error ? ` ${esc(t.error)}. The dashboard keeps trying every 10 minutes.` : ""),
      ];
    else if (t.mode === "custom")
      conn = [
        "good",
        "The connection is encrypted, with your certificate",
        `Valid until ${esc(until)}${t.domain ? ` for <span class="mono">${esc(t.domain)}</span>` : ""}.`,
      ];
    else if (t.mode === "self-signed")
      conn = [
        "warn",
        "Encrypted, with the dashboard's own certificate",
        "Browsers warn about it until you accept it once on each device. For a trusted certificate, turn on HTTPS on the DNS page of the Tailscale admin console. The dashboard switches over within 10 minutes." +
          (t.error && !/turned off/.test(t.error) ? ` (${esc(t.error)})` : ""),
      ];
    else
      conn = [
        "good",
        "Encrypted by your reverse proxy",
        "HTTPS is handled in front of the dashboard, for example by Caddy.",
      ];
    const a = d.accounts || {},
      n = (k, w) => `${a[k]} ${w}${a[k] === 1 ? "" : "s"}`;
    const auth = d.auth
      ? [
          "good",
          "Everyone has to sign in",
          `${n("admins", "admin")} and ${n("viewers", "viewer")}. Passwords are stored only as Argon2id hashes. After 5 wrong passwords, sign-in from that address pauses for 15 minutes and you get an alert.`,
        ]
      : [
          "bad",
          "Nobody has to sign in",
          'Anyone who can reach this page can restart the server and change settings. Remove <span class="mono">LABKEEL_ALLOW_NO_SIGN_IN</span> from docker-compose.yml to set up an account.',
        ];
    $("#sec-accounts").hidden = !d.auth;
    const rows = [conn, auth];
    if (d.proxy?.on)
      rows.push(
        d.proxy.problem
          ? ["bad", "Sign-in through your proxy isn't working", esc(d.proxy.problem)]
          : [
              "good",
              "Sign-in through your proxy",
              `Your reverse proxy signs people in and passes their name in <span class="mono">${esc(d.proxy.header)}</span>. It's only believed from <span class="mono">LABKEEL_TRUSTED_PROXY</span>, with the proxy's secret.`,
            ],
      );
    if (d.hsts)
      rows.push([
        "good",
        "Browsers must use the secure address",
        "They're told to always use https:// for this address (LABKEEL_HSTS).",
      ]);
    const poor = rows.filter(r => r[0] !== "good").length;
    $("#sec-lede").textContent = !poor
      ? "Everything here is as it should be."
      : `${poor === 1 ? "One thing" : `${poor} things`} here could be better.`;
    $("#sec-list").innerHTML = rows
      .map(
        ([lvl, title, text]) => `<div class="s s-check">${secIcon(lvl)}<div><b>${title}</b><p>${text}</p></div></div>`,
      )
      .join("");
    $("#sec-foot").classList.toggle("hidden", !d.auth);
  },
  async load() {
    this.loadSecurity();
    Passkeys.load();
    AppIcon.load();
    SelfUpdate.load();
    $("#st-power").innerHTML = powerParts(ownSystem()?.power);
    try {
      const d = await api("/api/settings");
      if (!this.busy()) this.got(d);
    } catch (e) {
      $("#st-banners").innerHTML = `<div class="banner bad">Couldn't load settings: ${esc(e.message)}</div>`;
    }
    this.loadEvents();
  },
  got(d) {
    this.data = d;
    this.fill(d.settings);
    this.renderStatus();
  },

  /* ---- showing what's saved ---- */
  fill(s) {
    const typing = document.activeElement;
    for (const el of this.fields()) {
      // leave a box alone while someone is part-way through typing in it
      if (el === typing && el.dataset.typing && !["checkbox", "select-one"].includes(el.type)) continue;
      const v = getPath(s, el.name);
      if (el.name === "plex.token") {
        el.value = "";
        el.placeholder = s.plex.token_set ? "Saved. Paste a new one to replace it" : "Paste your Plex token";
        continue;
      }
      if (el.dataset.true) el.checked = v === el.dataset.true;
      else if (el.type === "checkbox") el.checked = !!v;
      else if (el.name === "power.price") el.value = v ? String(v) : "";
      else if (this.virtual(el.name) && !v)
        el.value = String(getPath(this.data.defaults, el.name)); // off: what it'd be if it were on
      else if (v != null) el.value = String(v);
    }
    for (const el of $$("#st-form [data-virtual]")) {
      const v = getPath(s, el.dataset.virtual);
      el.checked = Array.isArray(v) ? v.length > 0 || (this.picking && el.checked) : !!v;
    }
    this.renderPauseList(s.drivecare.pause_containers || []);
    $("#st-plex-clear").hidden = !s.plex.token_set;
    this.syncUI();
  },
  // containers to stop while a pool has no redundancy: everything Docker knows about, plus any saved name that's gone
  renderPauseList(selected) {
    const el = $("#st-pause-list"),
      chosen = new Set(selected);
    const items = ownContainers().filter(c => !c.is_self).map(c => [c.name, c.display || c.name]);
    for (const n of chosen) if (!items.some(([k]) => k === n)) items.push([n, n]);
    items.sort((a, b) => a[1].localeCompare(b[1]));
    const html = items.length
      ? items
          .map(
            ([k, label]) =>
              `<label class="check"><input type="checkbox" data-pause value="${esc(k)}"${chosen.has(k) ? " checked" : ""}><span title="${esc(k)}">${esc(label)}</span></label>`,
          )
          .join("")
      : `<span class="faint small">No containers found.</span>`;
    const at = document.activeElement?.closest?.("[data-pause]")?.value;
    el.innerHTML = html;
    this.pauseKey = items.map(i => i[0]).join("|");
    if (at)
      $$("[data-pause]", el)
        .find(i => i.value === at)
        ?.focus({ preventScroll: true });
  },
  // what follows from the boxes as they are now: each switch says what it means, and shows what goes with it
  syncUI() {
    const on = key => $(`#st-form [data-key="${key}"]`)?.checked;
    for (const el of $$("#st-form [data-key]")) {
      const p = $(`#${el.getAttribute("aria-describedby")}`);
      p.textContent = el.checked ? p.dataset.on : p.dataset.off;
      el.previousElementSibling.textContent = el.checked ? "On" : "Off";
    }
    for (const el of $$("#st-form [data-when]")) el.hidden = !el.dataset.when.split("|").some(on);
    const freq = this.field("restart.frequency").value;
    $("#st-day-field").hidden = freq === "daily";
    $("#st-day-label").textContent = freq === "monthly" ? "on the first" : "on";
    // only means something while drives are tested, or while something is worth waiting for
    this.pair("drivecare.selftest_long_monthly", on("drivecare.selftest"));
    this.pair("restart.if_still_busy", on("restart.wait_minecraft") || on("restart.wait_plex"));
    for (const k of ["restart.only_if_updates", "restart.wait_minecraft", "restart.wait_plex"])
      this.pair(k, on("restart.enabled"));
    if (!on("restart.enabled")) this.pair("restart.if_still_busy", false);
    if (!this.data) return;
    // a limit that isn't LabKeel's own: say so, with a way back
    for (const el of $$("#st-form [data-back]")) {
      const f = this.field(el.dataset.back),
        usual = String(getPath(this.data.defaults, f.name)),
        same = f.value === usual;
      el.hidden = same;
      if (same) continue;
      const words = f.options ? [...f.options].find(o => o.value === usual).textContent : usual;
      el.innerHTML = `<span class="pill info">Changed</span> <button class="linkbtn" type="button" data-put-back="${f.name}">Put back to ${esc(words)}</button>`;
    }
  },
  pair(key, usable) {
    const el = $(`#st-form [data-key="${key}"]`);
    el.disabled = !usable;
    el.closest(".s").classList.toggle("idle", !usable);
  },

  /* ---- saving: each change by itself, one at a time, in the order they were made ---- */
  waiting: new Map(), // boxes changed a moment ago: a time or a number may still be on its way up
  queue: Promise.resolve(),
  sent: new Map(), // values on their way to the server
  sending: 0,
  busy() {
    return this.sending > 0 || this.waiting.size > 0;
  },
  changed(el) {
    if (el.matches("[data-pause]")) return this.changedPause();
    if (el.dataset.virtual) return this.changedVirtual(el);
    if (!el.name) return;
    this.syncUI();
    this.later(el, el.type === "time" || el.type === "number" ? 800 : 0);
  },
  later(el, ms) {
    clearTimeout(this.waiting.get(el));
    if (!ms) {
      this.waiting.delete(el);
      return this.commit(el);
    }
    this.waiting.set(
      el,
      setTimeout(() => this.later(el, 0), ms),
    );
  },
  flush() {
    for (const el of [...this.waiting.keys()]) this.later(el, 0);
  },
  value(el) {
    if (el.dataset.true) return el.checked ? el.dataset.true : el.dataset.false;
    if (el.type === "checkbox") return el.checked;
    return el.hasAttribute("data-num") ? Number(el.value) : el.value.trim();
  },
  commit(el) {
    delete el.dataset.typing;
    const name = this.title(el);
    if (!el.checkValidity()) {
      const why =
        el.min && el.max && el.type === "number"
          ? `${name}: use a number from ${el.min} to ${el.max}`
          : `${name}: that isn't something LabKeel can use`;
      toast(`${why}. It's back as it was.`, "bad");
      return this.fill(this.data.settings);
    }
    if (el.name === "plex.token") {
      if (el.value.trim()) this.save({ plex: { token: el.value.trim() } }, "Plex token saved").catch(() => {});
      return;
    }
    this.set(el.name, this.value(el), `${name}: ${this.said(el)}`);
  },
  // a switch that stands for a number: off is 0, and on is whatever its box says
  changedVirtual(el) {
    const path = el.dataset.virtual;
    this.syncUI();
    if (path === "drivecare.pause_containers") {
      this.picking = el.checked; // nothing to save until one is ticked
      if (!el.checked) this.set(path, [], `${this.title(el)}: off`);
      return;
    }
    this.set(path, el.checked ? Number(this.field(path).value) : 0, `${this.title(el)}: ${el.checked ? "on" : "off"}`);
  },
  changedPause() {
    const list = $$("#st-pause-list input:checked").map(i => i.value);
    this.picking = true; // the last one unticked: leave the list open rather than snap it shut
    this.set("drivecare.pause_containers", list, `Pause busy containers: ${list.length || "none"} chosen`);
  },
  // the words beside a box, for "Saved" and for problems
  title(el) {
    return ($("b", el.closest(".s"))?.textContent || "Setting").trim();
  },
  said(el) {
    if (el.type === "checkbox") return el.checked ? "on" : "off";
    if (el.name === "alerts.url" || el.name === "power.price") return el.value ? "changed" : "cleared";
    const text = el.options ? el.selectedOptions[0].textContent : el.value,
      unit = $(".s-u", el.closest(".s"))?.textContent || "";
    return `${text}${unit && (unit === "%" ? unit : ` ${unit}`)}`;
  },
  // one setting, with Undo
  set(path, value, what) {
    // what it was: the last value sent, if that's still on its way
    const was = this.sent.has(path) ? this.sent.get(path) : getPath(this.data.settings, path);
    if (JSON.stringify(was) === JSON.stringify(value)) return;
    const body = {};
    setPath(body, path, value);
    this.sent.set(path, value);
    this.save(body, `Saved. ${what}`, () => this.set(path, was, `${what.split(":")[0]}: back as it was`)).catch(
      () => {},
    );
  },
  putBack(path) {
    const el = this.field(path);
    el.value = String(getPath(this.data.defaults, path));
    this.syncUI();
    this.commit(el);
    el.focus({ preventScroll: true });
  },
  // Sends only what changed, after anything still being sent. If it's refused, or the password it asks for isn't
  // given, the page goes back to what's really saved. Throws then, so Send test knows not to go on.
  save(body, done, undo) {
    this.sending++;
    const job = this.queue.then(async () => {
      let d = null;
      try {
        d = await apiSend("/api/settings", body, "PUT");
        toast(done, "good", undo ? { label: "Undo", run: undo } : null);
        applyRefresh(d.settings.display.refresh_ms);
      } catch (e) {
        if (e.message !== "Signed out")
          toast(
            e.cancelled ? "Not changed: it needs your password" : `Not saved: ${e.message}`,
            e.cancelled ? "" : "bad",
          );
        throw e;
      } finally {
        this.sending--;
        if (d) this.data = d;
        // with more on its way, wait for the last answer rather than flick those switches back
        if (!this.busy()) {
          this.sent.clear();
          if (!d) this.picking = false;
          this.got(this.data);
        }
      }
      this.loadEvents();
    });
    this.queue = job.catch(() => {});
    return job;
  },
  when(iso) {
    const tz = this.data.status.timezone,
      d = new Date(iso);
    const fmt = new Intl.DateTimeFormat(undefined, {
      weekday: "long",
      day: "numeric",
      month: "long",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: tz,
    });
    return `${fmt.format(d)}, in ${fmtDur((d - Date.now()) / 1000)}`;
  },
  renderStatus() {
    if (!this.data) return;
    const st = this.data.status,
      s = this.data.settings;
    $$(".st-tz").forEach(el => (el.textContent = `Times are in ${st.timezone}, the server's time zone.`));
    let b = "";
    if (st.reboot_required)
      b += `<div class="banner">Ubuntu has installed updates that need a restart${st.reboot_pkgs.length ? ` (${esc(st.reboot_pkgs.slice(0, 4).join(", "))}${st.reboot_pkgs.length > 4 ? " and more" : ""})` : ""}.</div>`;
    for (const n of st.notes || []) b += `<div class="banner">${esc(n)}</div>`;
    $("#st-banners").innerHTML = b;
    settingsBadge();
    let next = "";
    if (s.restart.enabled && st.next_restart) {
      next = `Next restart: <b>${esc(this.when(st.next_restart))}</b>`;
      if (st.waiting)
        next += `<br><span class="tag warn">Holding it now: ${esc(st.busy_now.join(", ") || "in use")}</span>`;
      else if (st.busy_now.length)
        next += `<br><span class="muted">In use right now: ${esc(st.busy_now.join(", "))}</span>`;
    }
    $("#st-next").innerHTML = next;
    const rb = $("#st-restart-now");
    rb.disabled = !st.can_reboot;
    rb.title = st.can_reboot
      ? ""
      : "The dashboard container needs pid: host and privileged mode to restart the machine";
    $("#st-shutdown-now").disabled = !st.can_shutdown;
    $("#st-quiet-note").textContent = st.quiet_now
      ? `. It's quiet now${st.held_alerts ? `, and ${st.held_alerts} alert${st.held_alerts === 1 ? " is" : "s are"} waiting` : ""}.`
      : "";
    // new containers may have appeared since the list was drawn
    const shown = new Set((this.pauseKey || "").split("|"));
    if (!this.busy() && ownContainers().some(c => !c.is_self && !shown.has(c.name)))
      this.renderPauseList(s.drivecare.pause_containers || []);
    const last = st.cleanup_last;
    $("#st-cleanup-last").textContent =
      (last ? `Last run ${ago(last.t)}, freed ${fmtBytes(last.freed)}.` : "Hasn't run yet.") +
      (s.cleanup.enabled && st.cleanup_next ? ` Next: ${this.when(st.cleanup_next).split(", in")[0]}.` : "");
  },
  async loadEvents() {
    try {
      this.events = await api("/api/events?limit=300");
      this.renderEvents();
    } catch {}
  },
  renderEvents() {
    const ev = this.events || [],
      shown = this.evShown || 20,
      cls = { alert: "warn", error: "bad", boot: "good", slow: "bad" };
    const more = ev.length - shown;
    $("#st-events").innerHTML = ev.length
      ? ev
          .slice(0, shown)
          .map(
            e =>
              `<div class="ev"><span class="dot ${cls[e.kind] || ""}"></span><time datetime="${new Date(e.t * 1000).toISOString()}">${fmtDate(e.t)}</time><span>${esc(e.text)}${e.user && !e.text.startsWith(e.user + " ") ? ` <span class="faint">· ${esc(e.user)}</span>` : ""}</span></div>`,
          )
          .join("") +
        (more > 0
          ? `<div class="ev-more"><button class="linkbtn" type="button" id="st-ev-more">Show ${Math.min(more, 40)} older</button><span class="faint small">${more} more</span></div>`
          : "")
      : `<div class="li muted">Nothing yet. Restarts, alerts and clean-ups will be listed here.</div>`;
  },
  async test() {
    const out = $("#st-test-result"),
      btn = $("#st-test");
    if (!this.form().elements["alerts.url"].value.trim()) {
      out.textContent = "Add an address first.";
      return;
    }
    btn.disabled = true;
    btn.textContent = "Sending…";
    this.flush();
    await this.queue; // the address may only just have been typed
    if (this.form().elements["alerts.url"].value.trim() !== this.data.settings.alerts.url) {
      btn.disabled = false;
      btn.textContent = "Send test";
      return;
    }
    try {
      await api("/api/alerts/test", { method: "POST" });
      out.innerHTML = `<span class="tag good">Sent. Check your phone or Discord.</span>`;
    } catch (e) {
      out.innerHTML = `<span class="tag bad">Couldn't send: ${esc(e.message)}</span>`;
    }
    btn.disabled = false;
    btn.textContent = "Send test";
  },
  confirmRestart() {
    const st = this.data?.status || {},
      host = $("#host-name").textContent;
    Confirm.open({
      title: `Restart ${host} now?`,
      body:
        `<p>Plex, Immich, the game servers and this dashboard will be offline for a few minutes.</p>` +
        (st.busy_now?.length
          ? `<p class="tag warn">In use right now: ${esc(st.busy_now.join(", "))}. They'll be disconnected.</p>`
          : ""),
      ok: "Restart now",
      onOk: async () => {
        try {
          await apiSend("/api/restart", { confirm: "restart" });
          $("#global-banner").innerHTML =
            `<div class="banner">Restarting ${esc(host)}. This page reconnects by itself when it's back, usually within a few minutes.</div>`;
        } catch (e) {
          if (!e.cancelled) alertBanner(`Couldn't restart: ${e.message}`);
        }
      },
    });
  },
  async cleanupNow() {
    const btn = $("#st-cleanup-now");
    btn.disabled = true;
    btn.textContent = "Cleaning up…";
    try {
      const r = await api("/api/cleanup", { method: "POST" });
      $("#st-cleanup-last").textContent = r.text + ".";
      this.loadEvents();
    } catch (e) {
      alertBanner(`Clean-up failed: ${e.message}`);
    }
    btn.disabled = false;
    btn.textContent = "Clean up now";
  },
};

// a tick in a circle, or the warning triangle Storage uses, for the Security tab's list
const secIcon = lvl =>
  lvl === "good"
    ? `<svg class="s-ok" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Good"><circle cx="10" cy="10" r="7.5"/><path d="M6.8 10.2l2.2 2.2 4.2-4.6"/></svg>`
    : tri(lvl, "Could be better");

async function signOut(all) {
  try {
    await api(all ? "/api/logout-all" : "/api/logout", { method: "POST" });
  } catch {}
  location.href = "/login";
}
$("#signout-btn").addEventListener("click", () => signOut(false));

// Secret fields are plain text boxes drawn as dots, so password managers don't fill your password into them.
// Browsers that can't draw a text box as dots get a password box that asks password managers to stay out.
if (!CSS.supports("-webkit-text-security", "disc"))
  $$("input.masked").forEach(i => {
    i.type = "password";
    i.autocomplete = "new-password";
  });

// Phones: the top bar has no room for "Account" and "Sign out", so your initial opens a small menu with both
const MeMenu = {
  setUp(user) {
    $("#me-initial").textContent = (user.name || "?").slice(0, 1).toUpperCase();
    $("#me-name").textContent = user.name;
    $("#me-role").textContent = user.role === "admin" ? "Admin" : "Viewer";
    $("#me-wrap").hidden = false;
  },
  toggle(open = $("#me-menu").hidden) {
    $("#me-menu").hidden = !open;
    $("#me-btn").setAttribute("aria-expanded", String(open));
    if (open) $("#me-menu [role=menuitem]").focus();
  },
};
$("#me-btn").addEventListener("click", e => {
  e.stopPropagation();
  MeMenu.toggle();
});
$("#me-signout").addEventListener("click", () => signOut(false));
document.addEventListener("click", e => {
  if (!$("#me-menu").hidden && !e.target.closest("#me-wrap")) MeMenu.toggle(false);
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !$("#me-menu").hidden) {
    MeMenu.toggle(false);
    $("#me-btn").focus();
  }
});

// LabKeel updating itself (see selfupdate.py): Settings → General, and "update" beside Settings in the sidebar
function settingsBadge() {
  const ready = Settings.data?.status?.reboot_required || SelfUpdate.d?.check?.status === "update";
  const ns = $("#nav-settings");
  ns.textContent = ready ? "update" : "";
  ns.classList.remove("alert");
}
const SelfUpdate = {
  d: null,
  waiting: false,
  async load(fresh) {
    try {
      this.d = await api("/api/labkeel/update" + (fresh ? "?fresh=true" : ""));
      this.loadCompose();
    } catch (e) {
      if (currentView === "settings") $("#lk-body").innerHTML = `<div class="muted">${esc(e.message)}</div>`;
      return;
    }
    this.render();
    settingsBadge();
  },
  // whether docker-compose.yml has caught up with this version (composefile.py)
  async loadCompose() {
    try {
      this.compose = await api("/api/labkeel/compose");
    } catch {
      this.compose = null;
    }
    this.render();
  },
  composeHtml() {
    const d = this.d,
      cf = this.compose,
      lc = d.last?.compose,
      code = x => `<code>${esc(x)}</code>`,
      what = c =>
        [
          c.added?.length ? `added ${c.added.map(a => code(`${a.name}=${a.value}`)).join(", ")}` : "",
          c.renamed?.length ? `renamed ${c.renamed.map(r => `${code(r.old)} to ${code(r.new)}`).join(", ")}` : "",
        ]
          .filter(Boolean)
          .join("; ");
    if (d.running) return "";
    let h = "";
    if (lc && Date.now() / 1000 - d.last.t < 86400)
      h += lc.ok
        ? lc.changed
          ? this.row(
              "good",
              `${esc(lc.file.split("/").pop())} brought up to date`,
              `After the update, LabKeel ${what(lc)}. The old one is ${code(lc.backup)}.`,
            )
          : ""
        : this.row("warn", "docker-compose.yml wasn't brought up to date", esc(lc.detail));
    if (cf?.possible && (cf.changed || cf.notes.length)) {
      const name = cf.file.split("/").pop(),
        miss = cf.added.length,
        old = cf.renamed.length,
        parts = [
          miss
            ? `it doesn't list ${miss === 1 ? "a setting" : `${miss} settings`} this version has (${cf.added.map(a => code(a.name)).join(", ")})`
            : "",
          old
            ? `it uses ${old === 1 ? "an old name" : `${old} old names`} (${cf.renamed.map(r => `${code(r.old)} → ${code(r.new)}`).join(", ")})`
            : "",
        ].filter(Boolean),
        why = parts.length ? parts.join(", and ") : "";
      h += cf.changed
        ? this.row(
            "info",
            `${esc(name)} is behind this version`,
            `${why.charAt(0).toUpperCase() + why.slice(1)}. Bringing it up to date changes nothing LabKeel does: new settings go in switched off, your values stay as they are, and the old file is kept as ${code(name + ".bak")}.` +
              (cf.notes.length ? ` ${cf.notes.map(esc).join(" ")}` : "") +
              `</p><p><button class="btn" type="button" id="lk-tidy">Bring it up to date…</button>`,
          )
        : this.row("info", `${esc(name)} has a line that does nothing`, cf.notes.map(esc).join(" "));
    }
    return h ? `<div class="lk-compose">${h}</div>` : "";
  },
  tidy() {
    const name = (this.compose?.file || "docker-compose.yml").split("/").pop();
    Confirm.open({
      title: `Bring ${name} up to date?`,
      ok: "Bring it up to date",
      safe: true,
      body: `<p>LabKeel adds the settings this version has, switched off, and gives old names their new ones. Your values, comments and layout stay as they are. Docker Compose checks the new file before it's saved, and the old one is kept as <code>${esc(name)}.bak</code>.</p><p class="muted">Nothing changes in what LabKeel does, so it doesn't restart. The next <code>docker compose up -d</code> picks the file up.</p>`,
      onOk: async () => {
        try {
          const r = await apiSend("/api/labkeel/compose/tidy", {});
          toast(r.changed ? `${name} is up to date` : `${name} was already up to date`, "good");
          await this.loadCompose();
        } catch (e) {
          if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
        }
      },
    });
  },
  row(lvl, title, text) {
    return `<div class="sec-row"><span class="dot ${lvl}"></span><div><b>${title}</b>${text ? `<p>${text}</p>` : ""}</div></div>`;
  },
  render() {
    const d = this.d;
    if (!d) return;
    const i = d.install,
      c = d.check,
      last = d.last;
    $("#lk-lede").innerHTML =
      `Version <b>${esc(d.version)}</b>` +
      (!i
        ? "."
        : i.mode === "source"
          ? `, built from the git copy in <code>${esc(i.repo)}</code>, following <code>${esc(i.upstream)}</code>.`
          : `, from the image <code>${esc(i.image)}</code>.`);
    let h = "";
    if (d.running) {
      h =
        this.row(
          "warn",
          "Updating now…",
          `Started ${ago(d.running.t)}${d.running.by ? ` by ${esc(d.running.by)}` : ""}. LabKeel restarts at the end; this page reloads by itself.`,
        ) + `<pre class="lk-log">${esc(d.log)}</pre>`;
    } else if (!d.possible) {
      h = this.row(
        "warn",
        "Updates are done by hand here",
        `${esc(d.reason)} From LabKeel's folder: <code>git pull &amp;&amp; docker compose up -d --build</code> (or <code>docker compose pull &amp;&amp; docker compose up -d</code> if you use the published image).`,
      );
    } else if (!c) {
      if (!last?.ok) h = this.row("", "Not checked yet", "Check for an update to see what's new.");
    } else if (c.status === "update") {
      const n = c.behind,
        what = i?.mode === "source" ? `${n} new change${n === 1 ? "" : "s"}` : "A newer image";
      h = this.row(
        "info",
        `An update is ready: ${what}${c.latest_version && c.latest_version !== d.version ? ` (version ${esc(c.latest_version)})` : ""}`,
        `Checked ${ago(c.checked)}. Installing takes a minute or two (longer while it builds), then LabKeel restarts. Your accounts, settings and history stay put.`,
      );
      if (c.changes?.length)
        h += `<ul class="lk-changes">${c.changes.map(x => `<li><span class="faint">${esc(x.date)}</span>${esc(x.text)}</li>`).join("")}</ul>`;
    } else if (c.status === "current") {
      h = this.row("good", "Up to date", `Checked ${ago(c.checked)}.`);
    } else {
      h = this.row(
        c.status === "blocked" ? "warn" : "bad",
        c.status === "blocked" ? "Can't update automatically" : "Couldn't check for an update",
        esc(c.detail || ""),
      );
    }
    if (last && !d.running) {
      h += last.ok
        ? Date.now() / 1000 - last.t < 86400
          ? `<div style="${h ? "margin-top:12px" : ""}">${this.row("good", `Updated ${ago(last.t)}`, `From version ${esc(last.from_version)}${last.by ? `, by ${esc(last.by)}` : ""}.`)}</div>`
          : ""
        : `<div class="mt-12">${this.row("bad", `The last update failed (${ago(last.t)})`, `${esc(last.detail)} LabKeel kept running the version it had.`)}</div>`;
      if (d.log && (!last.ok || Date.now() / 1000 - last.t < 86400))
        h += `<details><summary>What the update printed</summary><pre class="lk-log">${esc(d.log)}</pre></details>`;
    }
    h += this.composeHtml();
    $("#lk-body").innerHTML = h;
    $("#lk-install").hidden = !(d.possible && c?.status === "update" && !d.running);
    $("#lk-check").hidden = !d.possible || !!d.running;
    if (d.running && !this.waiting) this.wait();
  },
  async check() {
    const b = $("#lk-check");
    b.disabled = true;
    b.textContent = "Checking…";
    try {
      await apiSend("/api/labkeel/update/check");
      await this.load(true);
    } catch (e) {
      if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
    } finally {
      b.disabled = false;
      b.textContent = "Check for an update";
    }
  },
  install() {
    Confirm.open({
      title: "Update LabKeel?",
      ok: "Update and restart",
      safe: true,
      body:
        `<p>LabKeel ${this.d.install?.mode === "source" ? "fetches the new code, builds it" : "downloads the new image"} and restarts itself. ` +
        `It's away for a minute or two; containers, drives and files aren't touched.</p>` +
        `<p>Afterwards it brings your docker-compose.yml up to date: settings the new version has are added, switched off, and old names get their new ones. Your values stay as they are, and the old file is kept as <code>docker-compose.yml.bak</code>.</p>` +
        `<p class="muted">If anything goes wrong, the current version keeps running and this page shows what happened.</p>`,
      onOk: async () => {
        try {
          await apiSend("/api/labkeel/update/install", { confirm: "update" });
          toast("Updating LabKeel…");
          await this.load();
          this.wait();
        } catch (e) {
          if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
        }
      },
    });
  },
  // Poll until the update has finished. While the new LabKeel starts, requests fail for a little while: keep going.
  async wait() {
    this.waiting = true;
    const from = this.d?.version,
      end = Date.now() + 20 * 60000;
    $("#global-banner").innerHTML =
      `<div class="banner info"><b>LabKeel is updating.</b> It'll be away for a minute or two while it restarts; this page reloads by itself.</div>`;
    while (Date.now() < end) {
      await new Promise(r => setTimeout(r, 3000));
      let d;
      try {
        d = await api("/api/labkeel/update");
      } catch {
        continue;
      }
      this.d = d;
      if (currentView === "settings") this.render();
      if (!d.running) {
        $("#global-banner").innerHTML = "";
        if (d.last?.ok) {
          toast(`LabKeel updated${d.version !== from ? ` to ${d.version}` : ""}`, "good");
          setTimeout(() => location.reload(), 1500);
        } else if (d.last) toast("The update failed: LabKeel kept the version it had", "bad");
        break;
      }
    }
    this.waiting = false;
  },
};
$("#lk-check").addEventListener("click", () => SelfUpdate.check());
$("#lk-install").addEventListener("click", () => SelfUpdate.install());
$("#lk-body").addEventListener("click", e => {
  if (e.target.closest("#lk-tidy")) SelfUpdate.tidy();
});

// Settings → Looks: the theme, and the menu's order. Both are this browser's own (core.js keeps and applies
// them), so they need no admin and nothing is sent to the server.
const Appearance = {
  render() {
    const now = getLook();
    $("#th-grid").innerHTML = LOOKS.map(([name, label, note, , bg, panel, accent, text]) => {
      const sw = bg
        ? `<span class="th-swatch" style="background:${bg}"><i style="background:${panel};height:100%"></i><i style="background:${accent};height:60%"></i><i style="background:${text};height:30%"></i></span>`
        : `<span class="th-swatch split"></span>`;
      return `<button type="button" class="th-card" role="radio" aria-checked="${name === now}" data-look="${name}">${sw}<span>${label}<small>${note}</small></span></button>`;
    }).join("");
    const u = UiPrefs.get(),
      light = effectiveTheme() === "light";
    const pick = (key, list) =>
      `<div class="seg" role="radiogroup">${list.map(([v, t]) => `<button type="button" role="radio" aria-checked="${u[key] === v}" aria-pressed="${u[key] === v}" data-ui="${key}" data-v="${v}">${t}</button>`).join("")}</div>`;
    const row = (title, note, control) =>
      `<div class="ap-row"><div><b>${title}</b><small>${note}</small></div>${control}</div>`;
    $("#ap-rows").innerHTML =
      row(
        "Accent colour",
        "Buttons, links, charts and what's selected.",
        `<div class="ap-swatches" role="radiogroup" aria-label="Accent colour">${ACCENTS.map(
          a =>
            `<button type="button" class="ap-sw" role="radio" aria-checked="${u.accent === a[0]}" data-ui="accent" data-v="${a[0]}"><i style="background:${a[0] === "theme" ? "conic-gradient(#6fa8ee, #5fcf9a, #f0b45a, #f58fb3, #b79cf5, #6fa8ee)" : a[light ? 4 : 2]}"></i>${a[1]}</button>`,
        ).join("")}</div>`,
      ) +
      row(
        "Page width",
        "On a big screen: use all of it, or hold pages to a width in the middle.",
        pick("width", [
          ["fill", "Fill the screen"],
          ["wide", "Wide"],
          ["standard", "Standard"],
        ]),
      ) +
      row(
        "Lettering",
        "The typeface for everything but logs and code.",
        pick("font", [
          ["labkeel", "LabKeel's"],
          ["system", "This device's"],
          ["mono", "Fixed-width"],
        ]),
      ) +
      row(
        "Icons in the menu",
        u.icons === "on" ? "A small picture beside each page's name, on a computer." : "The menu shows names only.",
        onOff("Icons in the menu", u.icons === "on", `data-ui="icons" data-v="${u.icons === "on" ? "off" : "on"}"`),
      ) +
      row(
        "Movement",
        u.motion === "on"
          ? "Rows glide in and menus ease open. Always off if your device asks for less motion."
          : "Everything appears straight away.",
        onOff("Movement", u.motion === "on", `data-ui="motion" data-v="${u.motion === "on" ? "off" : "on"}"`),
      );
    $("#ap-reset").disabled = !stored("hd-ui");
    const viewer = document.body.classList.contains("viewer");
    const { order, hidden } = NavPrefs.get();
    const rows = order
      .map(v => $(`.nav a[data-view="${v}"]`))
      .filter(a => !(viewer && (a.dataset.view === "files" || a.classList.contains("admin-only"))));
    $("#nv-list").innerHTML = rows
      .map((a, i) => {
        const v = a.dataset.view,
          name = esc($(".nav-lbl", a).textContent),
          off = hidden.includes(v);
        return `<li class="nv-row ${off ? "off" : ""}"><span class="nv-name">${name}</span>
          <label class="switch s-sw"><span class="s-on">${off ? "Hidden" : "Shown"}</span><input type="checkbox" role="switch" aria-label="Show ${name}" data-nv-show="${v}"${off ? "" : " checked"}${v === "settings" ? " disabled" : ""}><span class="switch-ui" aria-hidden="true"></span></label>
          <button class="btn small" type="button" data-nv-move="${v}" data-by="-1" aria-label="Move ${name} up"${i ? "" : " disabled"}>↑</button>
          <button class="btn small" type="button" data-nv-move="${v}" data-by="1" aria-label="Move ${name} down"${i < rows.length - 1 ? "" : " disabled"}>↓</button></li>`;
      })
      .join("");
    const running = AppCount.running();
    $("#nv-apps").innerHTML = row(
      "Show how many apps are running",
      running
        ? "The number beside Apps in the menu is how many are running."
        : "A number shows beside Apps in the menu only when some have updates ready.",
      onOff("Show how many apps are running", running, `data-apps-running="${running ? "" : "1"}"`),
    );
    $("#nv-reset").disabled = order.join() === NavPrefs.usual.join() && !hidden.length;
  },
};
$("#th-grid").addEventListener("click", e => {
  const b = e.target.closest("[data-look]");
  if (!b) return;
  setLook(b.dataset.look);
  Appearance.render();
  $(`#th-grid [data-look="${b.dataset.look}"]`).focus();
});
$("#nv-list").addEventListener("change", e => {
  const v = e.target.dataset.nvShow;
  if (!v) return;
  const { order, hidden } = NavPrefs.get();
  NavPrefs.set(order, e.target.checked ? hidden.filter(x => x !== v) : [...hidden, v]);
  Appearance.render();
});
$("#nv-list").addEventListener("click", e => {
  const b = e.target.closest("[data-nv-move]");
  if (!b) return;
  // swap with the neighbour shown in this list (pages this account can't see keep their place around it)
  const shown = $$("#nv-list [data-nv-show]").map(x => x.dataset.nvShow),
    v = b.dataset.nvMove,
    other = shown[shown.indexOf(v) + Number(b.dataset.by)];
  if (!other) return;
  const { order, hidden } = NavPrefs.get();
  const i = order.indexOf(v),
    j = order.indexOf(other);
  [order[i], order[j]] = [order[j], order[i]];
  NavPrefs.set(order, hidden);
  Appearance.render();
  (
    $(`#nv-list [data-nv-move="${v}"][data-by="${b.dataset.by}"]:not([disabled])`) ||
    $(`#nv-list [data-nv-show="${v}"]`)
  ).focus();
});
$("#nv-apps").addEventListener("click", e => {
  const b = e.target.closest("[data-apps-running]");
  if (!b) return;
  AppCount.set(!!b.dataset.appsRunning);
  Appearance.render();
  $("#nv-apps [data-apps-running]").focus();
});
$("#nv-reset").addEventListener("click", () => {
  NavPrefs.set(NavPrefs.usual, []);
  Appearance.render();
});
$("#ap-rows").addEventListener("click", e => {
  const b = e.target.closest("[data-ui]");
  if (!b) return;
  UiPrefs.set(b.dataset.ui, b.dataset.v);
  Appearance.render();
  (
    $(`#ap-rows [data-ui="${b.dataset.ui}"][data-v="${b.dataset.v}"]`) || $(`#ap-rows [data-ui="${b.dataset.ui}"]`)
  ).focus();
});
$("#ap-reset").addEventListener("click", () => {
  UiPrefs.reset();
  Appearance.render();
});
