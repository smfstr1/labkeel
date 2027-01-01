// LabKeel dashboard — groups.js (6 of 23; index.html loads them in order).
// The Containers page's groups: which apps are listed together (kept on the server, app/groups.py), and dragging
// them in and out. It only changes where LabKeel lists an app: its container and compose file stay as they are.
"use strict";

const Groups = {
  // Who can change them. (A machine whose LabKeel is older than 0.5.15 doesn't keep groups.)
  can: () => !lookOnly() && !allServers() && Array.isArray(S.containers?.groups),
  // the group a container is in, or "" if it's by itself
  of(c) {
    if (c.group !== undefined) return c.group;
    const same = x => x.project === c.project;
    return c.project && (S.containers?.items || []).filter(same).length > 1 ? `project:${c.project}` : "";
  },
  name(id) {
    return S.containers?.groups?.find(g => g.id === id)?.name || id.replace(/^project:/, "");
  },
  members(id) {
    return (S.containers?.items || []).filter(c => this.of(c) === id);
  },
  arrange(items) {
    const groups = new Map(),
      apps = [];
    for (const c of items) {
      const id = this.of(c);
      if (!id) apps.push(c);
      else if (groups.has(id)) groups.get(id).every.push(c);
      else groups.set(id, { id, name: this.name(id), every: [c] });
    }
    return { groups: [...groups.values()], apps };
  },
  what: names => {
    const c = names.length === 1 && S.containers.items.find(x => x.name === names[0]);
    return c ? dname(c) : `${names.length} apps`;
  },
  // show the change, and mark the rows that moved
  async done(names, message, undo) {
    CSel.clear();
    await loadContainers();
    renderContainers();
    Logs.renderCtl();
    const ids = S.containers.items.filter(c => names.includes(c.name)).map(c => c.id);
    for (const r of $$("#c-table .crow.item")) if (ids.includes(r.dataset.cid)) r.classList.add("landed");
    toast(message, "good", undo && { label: "Undo", run: () => this.send(undo, "Put back") });
  },
  // moves: {container: group, "" for by itself, or null for where its compose file puts it}
  async send(moves, message, canUndo) {
    try {
      const r = await apiSend("/api/groups/move", { moves });
      await this.done(Object.keys(moves), message, canUndo && r.undo);
    } catch (e) {
      if (!e.cancelled && e.message !== "Signed out") toast(e.message, "bad");
      renderContainers();
    }
  },
  move(names, to) {
    names = S.containers.items.filter(c => names.includes(c.name) && this.of(c) !== to).map(c => c.name);
    if (!names.length) return;
    if (to && CTable.folded.has(to)) CTable.fold(to, false); // open, so you see it arrive
    const message = to
      ? `Moved ${this.what(names)} to ${this.name(to)}`
      : `Took ${this.what(names)} out of ${names.length === 1 ? "its group" : "their groups"}`;
    return this.send(Object.fromEntries(names.map(n => [n, to])), message, true);
  },
  // the little window that asks for a group's name. save(name) can refuse it by throwing.
  ask(title, value, save) {
    $("#gr-title").textContent = title;
    $("#gr-input").value = value;
    $("#gr-error").textContent = "";
    this.save = save;
    $("#group-dlg").showModal();
    $("#gr-input").select();
  },
  make(names) {
    this.ask("New group", "", async name => {
      const r = await apiSend("/api/groups", { name, containers: names });
      $("#group-dlg").close();
      await this.done(names, `Made the group ${name}`, r.undo);
    });
  },
  rename(id) {
    this.ask("Rename group", this.name(id), async name => {
      await api(`/api/groups/${encodeURIComponent(id)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      $("#group-dlg").close();
      await loadContainers();
    });
  },
  // the same choice without dragging, under a container's Details
  select(c) {
    const now = this.of(c),
      opt = (v, t) => `<option value="${esc(v)}"${v === now ? " selected" : ""}>${esc(t)}</option>`,
      list = [...S.containers.groups].sort((a, b) => a.name.localeCompare(b.name));
    return `<select class="input" id="ct-group" aria-label="Group" data-name="${esc(c.name)}">${opt("", "None")}${list.map(g => opt(g.id, g.name)).join("")}<option value="+">New group…</option></select>`;
  },
};
$("#gr-form").addEventListener("submit", async e => {
  e.preventDefault();
  const name = $("#gr-input").value.replace(/\s+/g, " ").trim();
  if (!name) return;
  try {
    await Groups.save(name);
  } catch (err) {
    if (!err.cancelled) $("#gr-error").textContent = err.message;
  }
});
$("#gr-cancel").addEventListener("click", () => $("#group-dlg").close());
$("#drawer-body").addEventListener("change", async e => {
  if (e.target.id !== "ct-group") return;
  const { name } = e.target.dataset,
    to = e.target.value;
  e.target.blur();
  delete $("#ct-info").dataset.was; // drawn again from what's saved, whatever happens next
  if (to === "+") Groups.make([name]);
  else await Groups.move([name], to);
  Logs.renderCtl();
});

// Dragging a row: with a mouse from anywhere on it; by touch after holding it for a moment, so the page still scrolls.
const Drag = {
  held: null, // the row under the finger or the mouse button, until it's let go
  on: false, // it has moved far enough to be a drag
  missed: false, // the list wanted drawing again meanwhile
  ended: 0,
  down(e) {
    const row = e.target.closest("#c-table .crow.item[data-cid]");
    if (this.held || !row || e.button || !e.isPrimary || !Groups.can() || e.target.closest("a, input, button")) return;
    const items = S.containers.items,
      c = items.find(x => x.id === row.dataset.cid);
    if (!c) return;
    const touch = e.pointerType !== "mouse";
    this.held = {
      c,
      touch,
      pointer: e.pointerId,
      from: [e.clientX, e.clientY],
      names: CSel.has(c.id) ? items.filter(x => CSel.has(x.id)).map(x => x.name) : [c.name], // ticked ones go together
      timer: touch && setTimeout(() => this.start(), 380),
    };
  },
  start() {
    const { c, names, from } = this.held;
    this.on = true;
    document.body.classList.add("dragging");
    $("#toast").hidden = true;
    navigator.vibrate?.(15);
    const ids = S.containers.items.filter(x => names.includes(x.name)).map(x => x.id);
    for (const r of $$("#c-table .crow.item")) r.classList.toggle("lifted", ids.includes(r.dataset.cid));
    const g = document.createElement("div");
    g.id = "c-ghost";
    g.innerHTML = `${ctrLogo(c)}<b>${esc(Groups.what(names))}</b><small></small>`;
    document.body.append(g);
    this.over(...from);
    this.scroll();
  },
  move(e) {
    const h = this.held;
    if (!h || e.pointerId !== h.pointer) return;
    if (!this.on) {
      if (Math.hypot(e.clientX - h.from[0], e.clientY - h.from[1]) < 7) return;
      if (h.touch) return this.end(); // moved before the hold was up: that's a scroll
      this.start();
    }
    e.preventDefault();
    this.over(e.clientX, e.clientY);
  },
  // Where it would land: a group, the Apps section, another app (which makes a group of the two) or "New group"
  target(x, y) {
    const { names } = this.held,
      own = S.containers.items.filter(c => names.includes(c.name)),
      el = document.elementFromPoint(x, y),
      group = el?.closest("#c-table .cg"),
      apps = el?.closest('#c-table [data-zone="Apps"]'),
      row = apps && el.closest(".crow.item"),
      grouped = own.some(c => Groups.of(c));
    const fresh = el?.closest("[data-newgroup]");
    if (fresh) return { hit: fresh, say: "New group", drop: () => Groups.make(names) };
    if (group) {
      const id = group.dataset.group;
      if (own.every(c => Groups.of(c) === id)) return null;
      return { hit: group, say: `Move to ${Groups.name(id)}`, drop: () => Groups.move(names, id) };
    }
    if (apps && grouped)
      return { hit: $(".ctable", apps), say: "Take out of its group", drop: () => Groups.move(names, "") };
    const other = row && S.containers.items.find(c => c.id === row.dataset.cid);
    if (other && !names.includes(other.name))
      return { hit: row, say: `New group with ${dname(other)}`, drop: () => Groups.make([...names, other.name]) };
    return null;
  },
  over(x, y) {
    const h = this.held,
      g = $("#c-ghost"),
      to = this.target(x, y);
    h.at = [x, y];
    if (h.to?.hit !== to?.hit) {
      h.to?.hit.classList.remove("drop-here");
      to?.hit.classList.add("drop-here");
    }
    h.to = to;
    $("small", g).textContent = to?.say || "";
    g.classList.toggle("ok", !!to);
    g.style.left = `${Math.max(8, Math.min(x + 14, innerWidth - g.offsetWidth - 8))}px`;
    g.style.top = `${Math.min(y + 14, innerHeight - g.offsetHeight - 8)}px`;
  },
  // near the top or bottom edge, the page moves along
  scroll() {
    if (!this.on) return;
    const [x, y] = this.held.at,
      top = 90,
      bottom = innerHeight - 110,
      by = y < top ? (y - top) / 6 : y > bottom ? (y - bottom) / 6 : 0;
    if (by) {
      scrollBy(0, by);
      this.over(x, y);
    }
    requestAnimationFrame(() => this.scroll());
  },
  end(dropped) {
    const h = this.held,
      was = this.on;
    if (!h) return;
    clearTimeout(h.timer);
    this.held = null;
    this.on = false;
    if (was) {
      document.body.classList.remove("dragging");
      $("#c-ghost").remove();
      this.ended = Date.now();
      if (dropped && h.to) h.to.drop();
    }
    // catch up with what changed while it was held (after the click this may be part of, which needs its row)
    if (was || this.missed) setTimeout(renderContainers, 120);
    this.missed = false;
  },
};
document.addEventListener("pointerdown", e => Drag.down(e));
document.addEventListener("pointermove", e => Drag.move(e));
document.addEventListener("pointerup", e => {
  if (Drag.held?.pointer === e.pointerId) Drag.end(true);
});
document.addEventListener("pointercancel", () => Drag.end());
window.addEventListener("blur", () => Drag.end());
// while a row is held by touch, the page doesn't scroll and the phone's own menu stays away
document.addEventListener("touchmove", e => Drag.on && e.preventDefault(), { passive: false });
document.addEventListener("contextmenu", e => Drag.held?.touch && e.preventDefault());
$("#c-table").addEventListener("dragstart", e => e.preventDefault()); // (the browser's own dragging of links and pictures)
// the click that ends a drag doesn't open the row
window.addEventListener(
  "click",
  e => {
    if (Date.now() - Drag.ended > 250) return;
    e.stopPropagation();
    e.preventDefault();
  },
  true,
);
window.addEventListener(
  "keydown",
  e => {
    if (e.key !== "Escape" || !Drag.on) return;
    e.stopImmediatePropagation();
    Drag.end();
  },
  true,
);
