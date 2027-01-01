// LabKeel dashboard — fileview.js (16 of 23; index.html loads them in order).
// How the Files page looks and is worked: each file's tile and thumbnail, list or pictures, the menu on every
// file, the preview beside the list, the full-screen photo viewer, pinned folders, and Undo after deleting.
"use strict";

// line icons, 20 × 20
const FI = {
  dots: `<path d="M4.5 10h.01M10 10h.01M15.5 10h.01" stroke-width="2.6"/>`,
  back: `<path d="M12.5 4 6.5 10l6 6"/>`,
  next: `<path d="m7.5 4 6 6-6 6"/>`,
  plus: `<path d="M10 4v12M4 10h12"/>`,
  close: `<path d="m5 5 10 10M15 5 5 15"/>`,
  search: `<circle cx="9" cy="9" r="5.5"/><path d="m13.2 13.2 3.8 3.8"/>`,
  grid: `<rect x="3" y="3" width="5.5" height="5.5" rx="1"/><rect x="11.5" y="3" width="5.5" height="5.5" rx="1"/><rect x="3" y="11.5" width="5.5" height="5.5" rx="1"/><rect x="11.5" y="11.5" width="5.5" height="5.5" rx="1"/>`,
  list: `<path d="M3 5h14M3 10h14M3 15h14"/>`,
  move: `<path d="M3 5h5l1.5 2H17v9H3zM8 11.5h5M11 9.5l2 2-2 2"/>`,
  copy: `<rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M13 7V3H3v10h4"/>`,
  bin: `<path d="M4 6h12M8 6V3.5h4V6M5.5 6l.8 10.5h7.4L14.5 6"/>`,
  down: `<path d="M10 3v10M6 9.5l4 4 4-4M4 17h12"/>`,
  up: `<path d="M10 14V4M6 7.5l4-4 4 4M4 17h12"/>`,
  edit: `<path d="M4 16l.7-3.3L13 4.4l2.6 2.6-8.3 8.3z"/>`,
  pin: `<path d="m10 3 2.1 4.4 4.9.6-3.6 3.4.9 4.8L10 13.9l-4.3 2.3.9-4.8L3 8l4.9-.6z"/>`,
  info: `<circle cx="10" cy="10" r="7"/><path d="M10 9.5V14M10 6.6h.01"/>`,
  open: `<path d="M8 4H4v12h12v-4M11 4h5v5M16 4l-7 7"/>`,
  folder: `<path d="M2.5 5.5A1.5 1.5 0 0 1 4 4h3.6l1.6 1.8H16a1.5 1.5 0 0 1 1.5 1.5v7.2A1.5 1.5 0 0 1 16 16H4a1.5 1.5 0 0 1-1.5-1.5z"/>`,
  newfolder: `<path d="M2.5 5h5l1.6 2h8.4v9h-15zM10 9.5v4M8 11.5h4"/>`,
  newfile: `<path d="M5 2.5h6.5L15 6v11.5H5zM10 9v5M7.5 11.5h5"/>`,
  panes: `<rect x="3" y="4" width="14" height="12" rx="1.5"/><path d="M10 4v12"/>`,
  size: `<path d="M10 3a7 7 0 1 0 7 7h-7z"/><path d="M13 2.8A7 7 0 0 1 17.2 7H13z"/>`,
  sort: `<path d="M6 4v12M3 13l3 3 3-3M11 5h6M11 9h4.5M11 13h3"/>`,
  keys: `<rect x="2.5" y="5" width="15" height="10" rx="1.5"/><path d="M5.5 8h.01M8.5 8h.01M11.5 8h.01M14.5 8h.01M7 12h6"/>`,
  tick: `<rect x="3" y="3" width="14" height="14" rx="3"/><path d="m6.5 10.3 2.4 2.4 4.6-5"/>`,
};
const ic = name =>
  `<svg class="fic" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">${FI[name]}</svg>`;
$$("[data-ic]").forEach(el => el.insertAdjacentHTML("afterbegin", ic(el.dataset.ic)));

/* ---------- what kind of file it is ---------- */
const KINDS = {
  dir: ["Folder", FI.folder],
  img: ["Picture", `<rect x="3" y="4" width="14" height="12" rx="1.5"/><circle cx="7" cy="8" r="1.3"/><path d="m3.5 14.5 4-4 3 3 2.5-2.5 3.5 3.5"/>`],
  video: ["Video", `<rect x="3" y="4.5" width="14" height="11" rx="1.5"/><path d="M8.5 7.6v4.8l4-2.4z"/>`],
  audio: ["Audio", `<path d="M7.5 14.5v-9l9-2v9"/><circle cx="5.2" cy="14.5" r="2.3"/><circle cx="14.2" cy="12.5" r="2.3"/>`],
  doc: ["Document", `<path d="M5 2h6.5L15.5 6v12H5zM11.5 2v4h4M7.5 10h5.5M7.5 13h5.5"/>`],
  sheet: ["Spreadsheet", `<rect x="3" y="3" width="14" height="14" rx="1"/><path d="M3 7.5h14M3 12h14M8 3v14"/>`],
  zip: ["Archive", `<path d="M2.5 7h15v10h-15zM2.5 7l1.8-4h11.4l1.8 4M8 10.5h4"/>`],
  code: ["Text", `<path d="m7 6-4 4 4 4M13 6l4 4-4 4"/>`],
  file: ["File", `<path d="M5 2h6.5L15.5 6v12H5zM11.5 2v4h4"/>`],
};
const KIND_OF = {};
for (const [kind, exts] of Object.entries({
  img: [...MEDIA.img, "tif", "tiff", "heic", "heif", "raw", "cr2", "nef", "arw", "dng"],
  video: [...MEDIA.video, "mkv", "avi", "wmv", "ts", "mpg", "mpeg"],
  audio: [...MEDIA.audio, "wma", "aiff", "alac"],
  doc: ["pdf", "txt", "md", "doc", "docx", "odt", "rtf", "epub", "ppt", "pptx", "odp", "log", "nfo", "srt", "vtt"],
  sheet: ["csv", "tsv", "xls", "xlsx", "ods"],
  zip: ["zip", "gz", "tgz", "tar", "7z", "rar", "bz2", "xz", "zst", "iso", "img"],
  code: ["yml", "yaml", "json", "toml", "ini", "conf", "cfg", "env", "xml", "html", "css", "js", "ts", "py", "sh", "sql", "service"],
}))
  for (const x of exts) KIND_OF[x] ??= kind;
const extOf = name => (name.includes(".") ? name.split(".").pop().toLowerCase() : "");
const kindOf = e => (e.dir ? "dir" : KIND_OF[extOf(e.name)] || "file");
const nameOf = path => path.split("/").pop();
const rawUrl = (path, id) => fapi(`/api/files/raw?path=${encodeURIComponent(path)}`, id);

/* ---------- thumbnails: made by the server (thumbs.py), fetched as they come into view ---------- */
const Thumbs = {
  ok: new Set(),
  bad: new Set(),
  queue: [],
  busy: 0,
  watchers: new WeakMap(),
  can(e, id) {
    if (e.dir || !["jpg", "jpeg", "png", "gif", "webp", "bmp"].includes(extOf(e.name))) return false;
    if (!e.size || e.size > 100 * 1024 * 1024) return false;
    const m = Files.machine(id);
    if (!m || m.here) return !!m;
    const v = (/^(\d+)\.(\d+)\.(\d+)/.exec(m.agent_version || "") || [0, 0, 0, 0]).map(Number); // agents since 0.5.5
    return v[1] * 1e6 + v[2] * 1e3 + v[3] >= 5005;
  },
  // v changes when the picture does, so a browser never shows its old copy
  url(e, id, size = "s") {
    return fapi(`/api/files/thumb?path=${encodeURIComponent(e.path)}&size=${size}&v=${Math.round(e.mtime * 1000)}`, id);
  },
  watch(list) {
    this.watchers.get(list)?.disconnect();
    this.queue = this.queue.filter(el => el.isConnected);
    const io = new IntersectionObserver(
      seen => {
        for (const x of seen) {
          if (!x.isIntersecting) continue;
          io.unobserve(x.target);
          this.queue.push(x.target);
        }
        this.next();
      },
      { rootMargin: "300px" },
    );
    this.watchers.set(list, io);
    list.querySelectorAll("[data-thumb]").forEach(el => io.observe(el));
  },
  next() {
    while (this.busy < 4 && this.queue.length) {
      const el = this.queue.shift();
      if (!el.isConnected) continue; // moved on to another folder
      const url = el.dataset.thumb,
        img = new Image(),
        done = good => {
          this.busy--;
          (good ? this.ok : this.bad).add(url);
          if (good && el.isConnected) {
            el.replaceChildren(img);
            el.classList.add("has");
          }
          this.next();
        };
      this.busy++;
      img.alt = "";
      img.draggable = false;
      img.onload = () => done(true);
      img.onerror = () => done(false);
      img.src = url;
    }
  },
};
// the square in front of a name: a small copy of a picture, or an icon in its kind's colour
function tile(e, id) {
  const kind = kindOf(e),
    url = Thumbs.can(e, id) ? Thumbs.url(e, id) : "";
  if (url && Thumbs.ok.has(url)) return `<span class="ftile has"><img src="${esc(url)}" alt="" draggable="false"></span>`;
  return `<span class="ftile k-${kind}"${url && !Thumbs.bad.has(url) ? ` data-thumb="${esc(url)}"` : ""}><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">${KINDS[kind][1]}</svg></span>`;
}
// one file or folder in a list. o: m (its machine), every (say which machine), ticks, picked, open (in the preview),
// drag, under (the folder it's in, for search results), p2 (the second pane, which has no menus)
function fileRow(e, o) {
  const key = o.p2 ? (e.dir ? "p2go" : "p2file") : e.dir ? "go" : "file",
    size = e.dir ? "" : fmtBytes(e.size);
  return `<div class="frow${o.ticks ? " ticks" : ""}${o.picked ? " picked" : ""}${o.open ? " open" : ""}${o.p2 ? " p2" : ""}" tabindex="0" role="button"${o.drag ? ' draggable="true"' : ""}${o.every ? ` data-m="${esc(o.m)}"` : ""} data-${key}="${esc(e.path)}">
      ${o.ticks ? `<input type="checkbox" data-${o.p2 ? "p2sel" : "sel"}="${esc(e.path)}" aria-label="Select ${esc(e.name)}"${o.picked ? " checked" : ""}>` : ""}
      ${tile(e, o.m)}
      <span class="fn"><span class="fname" title="${esc(e.name)}">${esc(e.name)}${e.link ? ` <span class="faint">(link)</span>` : ""}</span>${o.under ? `<span class="fpath">${esc(o.under)}</span>` : ""}<span class="fmeta">${size || "Folder"}${e.mtime ? ` · ${fmtShortDate(e.mtime)}` : ""}</span></span>
      <span class="r">${size}</span><span class="r when" title="${fmtDate(e.mtime)}">${fmtShortDate(e.mtime)}</span>
      ${o.p2 ? "" : `<button class="fdots" type="button" data-dots aria-haspopup="menu" aria-label="Actions for ${esc(e.name)}">${ic("dots")}</button>`}</div>`;
}

/* ---------- list or pictures, and what order ---------- */
const View = {
  grid: false,
  set(grid) {
    this.grid = grid;
    try {
      localStorage.setItem("lk-files-view", grid ? "grid" : "list");
    } catch {}
    this.buttons();
    if (Files.current != null) Files.renderList();
  },
  buttons() {
    $$("#f-views [data-fview]").forEach(b => b.setAttribute("aria-pressed", String((b.dataset.fview === "grid") === this.grid)));
    const b = $("#f-view-btn"); // the phone's one button shows the other view
    b.innerHTML = ic(this.grid ? "list" : "grid");
    b.setAttribute("aria-label", this.grid ? "Show as a list" : "Show as pictures");
  },
  sortBy(key) {
    Files.sort = { key, dir: Files.sort.key === key ? -Files.sort.dir : key === "name" ? 1 : -1 };
    Files.renderList();
  },
};
try {
  View.grid = localStorage.getItem("lk-files-view") === "grid";
} catch {}
View.buttons();
$("#f-view-btn").addEventListener("click", () => View.set(!View.grid));
$("#f-views").addEventListener("click", e => {
  const b = e.target.closest("[data-fview]");
  if (b) View.set(b.dataset.fview === "grid");
});

/* ---------- menus: beside the pointer on a computer or tablet, up from the bottom on a phone ---------- */
const PopMenu = {
  items: [],
  // head: HTML above the items; items: {i (icon), t (words), k (its key), n (a note), run, bad, on} or null for a line; at: {x, y} or an element
  open(label, head, items, at) {
    const d = $("#f-menu"),
      keys = !matchMedia("(hover: none)").matches && !narrow(), // no use on a phone or tablet
      note = x => (keys && x.k) || x.n;
    this.items = items.filter((x, i, all) => x !== false && (x || (i && all[i - 1])));
    d.setAttribute("aria-label", label);
    d.innerHTML = `${head ? `<div class="fm-head">${head}</div>` : ""}<div role="menu" aria-label="${esc(label)}">${this.items
      .map((x, i) =>
        x
          ? `<button type="button" role="${x.on == null ? "menuitem" : "menuitemradio"}"${x.on == null ? "" : ` aria-checked="${x.on}"`} data-mi="${i}"${x.bad ? ' class="bad"' : ""}>${ic(x.i)}<span>${esc(x.t)}</span>${note(x) ? `<small>${esc(note(x))}</small>` : ""}</button>`
          : `<hr role="separator">`,
      )
      .join("")}</div><button type="button" class="btn fm-cancel" data-mi="x">Cancel</button>`;
    if (d.open) d.close();
    d.showModal();
    const r = at.getBoundingClientRect?.(),
      w = d.offsetWidth,
      h = d.offsetHeight,
      x = r ? r.right - w : at.x,
      y = r ? r.bottom + 4 : at.y;
    // on the screen: above what it's for if there's no room below
    d.style.setProperty("--x", `${Math.max(8, Math.min(x, innerWidth - w - 8))}px`);
    d.style.setProperty("--y", `${Math.max(8, y + h > innerHeight - 8 ? (r ? r.top - h - 4 : innerHeight - h - 8) : y)}px`);
    d.querySelector("[data-mi]")?.focus();
  },
};
$("#f-menu").addEventListener("click", e => {
  const d = $("#f-menu"),
    b = e.target.closest("[data-mi]");
  if (!b && e.target !== d) return;
  const run = b && PopMenu.items[b.dataset.mi]?.run;
  d.close(); // first, so what's chosen can open a dialog of its own
  run?.();
});
$("#f-menu").addEventListener("keydown", e => {
  const all = [...$("#f-menu").querySelectorAll("[role^=menuitem]")],
    i = all.indexOf(document.activeElement),
    to = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: all.length - 1 }[e.key];
  if (to == null) return;
  e.preventDefault();
  all[(to + all.length) % all.length].focus();
});
$("#f-menu").addEventListener("contextmenu", e => e.preventDefault());

const findEntry = (path, id) =>
  (Files.shown || []).find(e => e.path === path && (e.m ?? Files.m.id) === id) || { path, name: nameOf(path) };
const headOf = (e, id) =>
  `${tile(e, id)}<span><b>${esc(e.name)}</b><small>${[KINDS[kindOf(e)][0], e.dir ? "" : fmtBytes(e.size), fmtShortDate(e.mtime)].filter(Boolean).join(" · ")}</small></span>`;

// everything that can be done with one file or folder (or with all of those picked, if it's one of them)
function itemMenu(row, at) {
  const path = row.dataset.go ?? row.dataset.file,
    id = row.dataset.m ?? Files.m.id;
  if (Files.sel.size > 1 && Files.sel.has(path)) return pickedMenu(at);
  const e = findEntry(path, id),
    here = id === Files.m.id && !Files.search?.every,
    w = here && Files.writable,
    act = what => () => Files.act(what, [path]);
  PopMenu.open(
    `Actions for ${e.name}`,
    headOf(e, id),
    [
      { i: "open", t: "Open", k: "Enter", run: () => (e.dir ? Files.list(path, id) : Files.preview(path, id, e)) },
      !!Files.search && { i: "folder", t: "Show in its folder", run: () => Files.list(path.split("/").slice(0, -1).join("/"), id) },
      !e.dir && { i: "down", t: "Download", run: () => download([path], id) },
      w && !!Files.current && { i: "edit", t: "Rename", k: "F2", run: act("rename") },
      w && !!Files.current && { i: "move", t: "Move to…", run: act("move") },
      here && !!Files.current && (w || Files.canCopyOut) && { i: "copy", t: "Copy to…", run: act("copy") },
      e.dir && pinItem(path, id),
      e.dir && FolderWin.item(path, id),
      e.dir && { i: "size", t: "Folder size", run: () => measure(path, id) },
      here && {
        i: "tick",
        t: "Select",
        k: "Space",
        run: () => {
          Files.pick(path, true);
          Files.renderList();
        },
      },
      w && !!Files.current && null,
      w && !!Files.current && { i: "bin", t: "Delete", k: "Delete", n: "kept 30 days", bad: true, run: act("delete") },
    ],
    at,
  );
}
function pickedMenu(at) {
  const w = Files.writable,
    act = what => () => Files.act(what);
  PopMenu.open(
    "Actions for what's selected",
    `<span><b>${Files.sel.size} selected</b></span>`,
    [
      { i: "down", t: "Download", run: act("download") },
      w && { i: "move", t: "Move to…", run: act("move") },
      (w || Files.canCopyOut) && { i: "copy", t: "Copy to…", run: act("copy") },
      { i: "close", t: "Stop selecting", k: "Esc", run: act("clear") },
      w && null,
      w && { i: "bin", t: "Delete", k: "Delete", n: "kept 30 days", bad: true, run: act("delete") },
    ],
    at,
  );
}
function addMenu() {
  const act = what => () => Files.act(what);
  PopMenu.open(
    "Add",
    `<span><b>Add to ${esc(nameOf(Files.current))}</b></span>`,
    [
      { i: "up", t: "Upload files", k: "U", run: act("upload") },
      { i: "up", t: "Upload a folder", run: act("uploaddir") },
      { i: "newfolder", t: "New folder", k: "Shift N", run: act("mkdir") },
      { i: "newfile", t: "New text file", run: act("newfile") },
      null,
      { i: "plus", t: "Add a folder from a server", run: () => FolderWin.start() },
    ],
    $("#f-add"),
  );
}
function moreMenu() {
  const cur = Files.current,
    { key, dir } = Files.sort,
    act = what => () => Files.act(what),
    sort = (k, t, up, down) => ({ i: "sort", t, on: key === k, n: key === k ? (dir > 0 ? up : down) : "", run: () => View.sortBy(k) });
  PopMenu.open(
    "More actions",
    "",
    [
      narrow() && { i: "folder", t: "Folders", run: () => showTree(true) },
      { i: "plus", t: "Add a folder", run: () => FolderWin.start() },
      !!cur && FolderWin.item(cur, Files.m.id),
      !!cur && pinItem(cur, Files.m.id, true),
      !!cur && { i: "size", t: "Size of this folder", run: () => measure(cur, Files.m.id) },
      null,
      sort("name", "Sort by name", "A to Z", "Z to A"),
      sort("size", "Sort by size", "smallest first", "largest first"),
      sort("mtime", "Sort by date", "oldest first", "newest first"),
      null,
      !narrow() && { i: "panes", t: Panes.on ? "Back to one pane" : "Two panes", run: () => Panes.set(!Panes.on) },
      Files.m.write && { i: "bin", t: "Bin", run: act("trash") },
      !matchMedia("(hover: none)").matches && { i: "keys", t: "Keyboard shortcuts", k: "?", run: act("keys") },
    ],
    $$("#view-files [data-fx=more]").find(b => b.getClientRects().length) || $("#f-crumbs"),
  );
}
// a right click (or the keyboard's menu key, or a long press) on a file, a folder in the tree, or a pin
$("#view-files").addEventListener("contextmenu", e => {
  const row = e.target.closest("#f-list .frow[role=button]"),
    at = e.clientX || e.clientY ? { x: e.clientX, y: e.clientY } : row || e.target;
  if (row) {
    e.preventDefault();
    return itemMenu(row, at);
  }
  const pin = e.target.closest("[data-pin]"),
    x = pin && Pins.items[pin.dataset.pin];
  if (!x) return;
  e.preventDefault();
  PopMenu.open(`Actions for ${nameOf(x.path)}`, "", [{ i: "open", t: "Open", run: () => Pins.go(x) }, pinItem(x.path, x.m)], at);
});

/* ---------- downloads, folder sizes ---------- */
async function download(paths, id = Files.m.id) {
  const files = paths.filter(p => !findEntry(p, id).dir);
  if (!files.length) return toast("Folders can't be downloaded, only the files in them.", "bad");
  if (files.length > 10) return toast("Choose up to 10 files to download at once.", "bad");
  if (files.length < paths.length) toast("Downloading the files. Folders can't be downloaded.");
  for (const [i, p] of files.entries()) {
    if (i) await new Promise(res => setTimeout(res, 600)); // browsers drop downloads that start all at once
    const a = document.createElement("a");
    a.href = `${rawUrl(p, id)}&download=true`;
    a.download = nameOf(p);
    document.body.append(a);
    a.click();
    a.remove();
  }
}
async function measure(path, id) {
  toast(`Measuring ${nameOf(path)}…`);
  try {
    const r = await api(fapi(`/api/files/dirsize?path=${encodeURIComponent(path)}`, id));
    toast(`${nameOf(path)} is ${fmtBytes(r.bytes)}${r.partial ? " or more (some of it couldn't be read)" : ""}`, "good");
  } catch (e) {
    toast(`Couldn't measure ${nameOf(path)}: ${e.message}`, "bad");
  }
}

/* ---------- deleting, and Undo ---------- */
const Undo = {
  last: null, // what the last delete put in the Bin: {mid, ids, path}
  async remove(paths) {
    if (!paths.length) return;
    const m = Files.m,
      what = paths.length === 1 ? nameOf(paths[0]) : `${paths.length} items`;
    this.last = null;
    try {
      const r = await apiSend(fapi("/api/files/delete", m.id), { paths });
      if (r.ids?.length) this.last = { mid: m.id, ids: r.ids };
      Files.stopPicking();
      if (paths.includes(Side.path)) Side.close();
      toast(
        `${paths.length === 1 ? what : `${r.deleted} items`} moved to ${m.here ? "the" : `${m.name}'s`} Bin`,
        "good",
        // an older agent doesn't say what it put there, but it can still be put back from the Bin
        this.last ? { label: "Undo", run: () => this.back() } : { label: "Open the Bin", run: () => Trash.open() },
      );
    } catch (e) {
      if (!e.cancelled) alertBanner(`Couldn't delete ${what}: ${e.message}`);
    }
    await Files.refresh();
    if (Panes.on) Pane2.refresh();
  },
  async back() {
    const u = this.last;
    if (!u) return;
    this.last = null; // once
    try {
      const r = await apiSend(fapi("/api/files/trash/restore", u.mid), { ids: u.ids });
      if (r.problems?.length) alertBanner(r.problems.join("; "));
      if (r.restored) toast(r.restored === 1 ? "Put back" : `${r.restored} items put back`, "good");
    } catch (e) {
      this.last = u;
      if (!e.cancelled) alertBanner(`Couldn't put it back: ${e.message}. It's in the Bin.`);
    }
    if (currentView === "files") await Files.refresh();
    if (Panes.on) Pane2.refresh();
  },
};

/* ---------- pinned folders: kept with your account, so they're the same on every device ---------- */
const Pins = {
  items: [], // [{m: machine id ("" for this one), path}]
  async load() {
    try {
      this.items = (await api("/api/files/pins")).items;
    } catch {}
    this.render();
  },
  has(path, m) {
    return this.items.some(x => x.path === path && x.m === m);
  },
  async save(items) {
    const was = this.items;
    this.items = items;
    this.render();
    try {
      this.items = (await apiSend("/api/files/pins", { items }, "PUT")).items;
    } catch (e) {
      this.items = was;
      if (!e.cancelled) alertBanner(`Couldn't change your pinned folders: ${e.message}`);
    }
    this.render();
  },
  toggle(path, m) {
    const on = this.has(path, m);
    toast(on ? `Unpinned ${nameOf(path)}` : `Pinned ${nameOf(path)}`, "good");
    return this.save(on ? this.items.filter(x => x.path !== path || x.m !== m) : [...this.items, { m, path }]);
  },
  // a pinned folder (or one above it) has a new name
  renamed(m, old, now) {
    const under = x => x.m === m && (x.path === old || x.path.startsWith(old + "/"));
    if (this.items.some(under))
      this.save(this.items.map(x => (under(x) ? { m, path: now + x.path.slice(old.length) } : x)));
  },
  go(x) {
    Files.open((x.m ? `@${x.m}/` : "") + x.path);
  },
  render() {
    const html = this.items
      .map((x, i) => {
        const m = Files.machine(x.m);
        if (!m) return ""; // a machine that's no longer joined
        const here = x.m === Files.m?.id && x.path === Files.current;
        return `<button type="button" data-pin="${i}"${here ? ' aria-current="true"' : ""} title="${esc(m.here ? x.path : `${m.name}: ${x.path}`)}">${ic("pin")}<span>${esc(nameOf(x.path))}${m.here ? "" : ` <small>${esc(m.name)}</small>`}</span></button>`;
      })
      .join("");
    $("#f-pins").hidden = $("#f-chips").hidden = !html;
    $("#f-pins").innerHTML = `<h2 class="f-side-t">Pinned</h2>${html}`;
    $("#f-chips").innerHTML = html;
  },
};
const pinItem = (path, m, this_ = false) => {
  const on = Pins.has(path, m);
  return { i: "pin", t: `${on ? "Unpin" : "Pin"}${this_ ? " this folder" : ""}`, run: () => Pins.toggle(path, m) };
};
for (const id of ["#f-pins", "#f-chips"])
  $(id).addEventListener("click", e => {
    const b = e.target.closest("[data-pin]");
    if (b) Pins.go(Pins.items[b.dataset.pin]);
  });

/* ---------- the preview beside the list (computers, and tablets on their side) ---------- */
const Side = {
  path: null,
  id: "",
  stamp: 0, // the file's date when it was drawn
  timer: null,
  fits() {
    return !Panes.on && matchMedia("(min-width: 1001px)").matches;
  },
  // following the arrow keys: not until they pause
  soon(path, id) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.path && this.show(path, id), 150);
  },
  async show(path, id) {
    const e = findEntry(path, id),
      kind = kindOf(e),
      ext = extOf(e.name),
      box = $("#f-prev"),
      w = id === Files.m.id && Files.writable && !Files.search?.every;
    this.path = path;
    this.id = id;
    this.stamp = e.mtime;
    $$("#f-list .frow.open").forEach(r => r.classList.remove("open"));
    Files.shown.forEach((x, i) => x === e && Keys.rows()[i]?.classList.add("open"));
    const raw = rawUrl(path, id),
      big = `<div class="fp-icon">${tile({ ...e, size: 0 }, id)}</div>`, // size 0: the icon, not a thumbnail
      pic = Thumbs.can(e, id) ? Thumbs.url(e, id, "l") : MEDIA.img.includes(ext) ? raw : "";
    const media = pic
      ? `<button type="button" class="fp-pic" data-pv="open" aria-label="Open ${esc(e.name)}"><img src="${esc(pic)}" alt="${esc(e.name)}"></button>`
      : MEDIA.video.includes(ext)
        ? `<video src="${raw}" controls preload="metadata"></video>`
        : MEDIA.audio.includes(ext)
          ? `${big}<audio src="${raw}" controls preload="metadata"></audio>`
          : big;
    const b = (what, icon, t, cls = "") => `<button type="button" class="btn ${cls}" data-pv="${what}">${ic(icon)}${t}</button>`;
    box.innerHTML = `<div class="fp-top"><h2>Preview</h2><button class="f-ib" type="button" data-pv="close" aria-label="Close the preview">${ic("close")}</button></div>
      <div class="fp-media">${media}</div><p class="fp-name">${esc(e.name)}</p>
      <p class="fp-sub">${KINDS[kind][0]} · ${fmtBytes(e.size)} · <span title="${fmtDate(e.mtime)}">${fmtShortDate(e.mtime)}</span></p>
      <div class="fp-acts">${b("open", "open", "Open", "primary")}${b("download", "down", "Download")}${w ? b("rename", "edit", "Rename") + b("move", "move", "Move") + b("copy", "copy", "Copy") + b("delete", "bin", "Delete", "danger") : ""}</div>`;
    box.hidden = false;
    $(".files").classList.add("prev");
    const img = box.querySelector(".fp-pic img");
    if (img)
      img.onerror = () => {
        img.onerror = null;
        box.querySelector(".fp-media").innerHTML = big;
      };
    // the start of a text file in place of its icon
    if (["doc", "sheet", "code", "file"].includes(kind) && ext !== "pdf" && e.size) {
      try {
        const p = await api(fapi(`/api/files/preview?path=${encodeURIComponent(path)}`, id));
        if (this.path !== path || p.kind !== "text") return;
        const pre = document.createElement("pre");
        pre.textContent = p.text.slice(0, 4000);
        box.querySelector(".fp-media").replaceChildren(pre);
      } catch {} // the icon stays
    }
  },
  // after the folder was read again: the file may have changed, or gone
  refresh() {
    if (!this.path) return;
    const e = Files.entries.find(x => x.path === this.path);
    if (!e) this.close();
    else if (e.mtime !== this.stamp) this.show(this.path, this.id);
  },
  close() {
    clearTimeout(this.timer);
    if (!this.path) return;
    this.path = null;
    $("#f-prev").hidden = true;
    $("#f-prev").innerHTML = ""; // stops anything playing
    $(".files").classList.remove("prev");
    $$("#f-list .frow.open").forEach(r => r.classList.remove("open"));
  },
};
$("#f-prev").addEventListener("click", e => {
  const what = e.target.closest("[data-pv]")?.dataset.pv,
    { path, id } = Side;
  if (what === "close") {
    Side.close();
    Keys.focus(path);
  } else if (what === "open") Files.preview(path, id, findEntry(path, id));
  else if (what === "download") download([path], id);
  else if (what) Files.act(what, [path]);
});
matchMedia("(min-width: 1001px)").addEventListener("change", e => {
  if (!e.matches) Side.close();
});

/* ---------- pictures, full screen ---------- */
const Viewer = {
  items: [], // [{e, id}]: the pictures around the one that was opened, in the list's order
  i: 0,
  open(path, id, entry) {
    const from = (list, m) => (list || []).filter(e => !e.dir && MEDIA.img.includes(extOf(e.name))).map(e => ({ e, id: e.m ?? m }));
    const at = list => list.findIndex(x => x.e.path === path && x.id === id);
    let items = from(Files.shown, Files.m.id);
    this.mine = at(items) >= 0; // from the first pane, whose files can be changed from here
    if (!this.mine) items = Panes.on ? from(Pane2.entries, Pane2.mid) : [];
    if (at(items) < 0) items = [{ e: { size: null, ...entry, path, name: nameOf(path) }, id }];
    this.items = items;
    this.i = at(items);
    const d = $("#f-viewer"),
      b = (what, icon, t, cls = "") => `<button type="button" data-fv="${what}" class="${cls}">${ic(icon)}${t}</button>`;
    d.innerHTML = `<div class="fv-top"><button type="button" class="f-ib" data-fv="close" aria-label="Back to the folder">${ic("back")}</button><div><h2 id="fv-name"></h2><p id="fv-sub"></p></div></div>
      <div class="fv-stage" id="fv-stage"></div><p class="fv-info" id="fv-info" hidden></p>
      <div class="fv-step"><button type="button" data-fv="prev">${ic("back")}Previous</button><button type="button" data-fv="next">Next${ic("next")}</button></div>
      <div class="fv-acts">${b("download", "down", "Download")}<a id="fv-full" target="_blank" rel="noopener">${ic("open")}Full size</a>${b("info", "info", "Details")}${this.mine && Files.writable && !Files.search?.every ? b("move", "move", "Move") + b("delete", "bin", "Delete", "bad") : ""}</div>`;
    d.classList.toggle("one", items.length < 2);
    if (!d.open) d.showModal();
    this.show();
  },
  src({ e, id }) {
    return Thumbs.can(e, id) && extOf(e.name) !== "gif" ? Thumbs.url(e, id, "l") : rawUrl(e.path, id); // GIFs as they are: they may move
  },
  show() {
    const x = this.items[this.i],
      { e, id } = x,
      raw = rawUrl(e.path, id),
      img = new Image(),
      stage = $("#fv-stage");
    $("#fv-name").textContent = e.name;
    $("#fv-sub").textContent = [this.items.length > 1 ? `${this.i + 1} of ${this.items.length}` : "", e.size != null ? fmtBytes(e.size) : ""].filter(Boolean).join(" · ");
    $("#fv-full").href = raw;
    $("#fv-info").textContent = `${Files.multi ? `${Files.machine(id)?.name}: ` : ""}${e.path}${e.mtime ? ` · changed ${fmtDate(e.mtime)}` : ""}`;
    stage.innerHTML = `<p>Loading…</p>`;
    img.alt = e.name;
    img.draggable = false;
    img.onload = () => x === this.items[this.i] && stage.replaceChildren(img);
    img.onerror = () => {
      if (!img.src.includes("/raw?")) return (img.src = raw); // no smaller copy: the picture itself
      if (x === this.items[this.i]) stage.innerHTML = `<p>This picture can't be shown. Download it to open it in another app.</p>`;
    };
    img.src = this.src(x);
    // the next one, ready for when it's wanted
    const after = this.items[this.i + 1];
    if (after && Thumbs.can(after.e, after.id)) new Image().src = this.src(after);
  },
  step(by) {
    if (this.items.length < 2) return;
    this.i = (this.i + by + this.items.length) % this.items.length;
    this.show();
  },
  close() {
    const x = this.items[this.i];
    if ($("#f-viewer").open) $("#f-viewer").close();
    if (x) Keys.focus(x.e.path); // back at the picture that was on show
  },
};
$("#f-viewer").addEventListener("click", e => {
  const what = e.target.closest("[data-fv]")?.dataset.fv,
    x = Viewer.items[Viewer.i];
  if (what === "close") Viewer.close();
  else if (what === "prev" || what === "next") Viewer.step(what === "next" ? 1 : -1);
  else if (what === "download") download([x.e.path], x.id);
  else if (what === "info") $("#fv-info").hidden = !$("#fv-info").hidden;
  else if (what) {
    Viewer.close(); // moving asks where to; deleting offers Undo
    Files.act(what, [x.e.path]);
  }
});
$("#f-viewer").addEventListener("close", () => {
  $("#f-viewer").innerHTML = "";
});
$("#f-viewer").addEventListener("keydown", e => {
  if (e.key === "ArrowLeft") Viewer.step(-1);
  else if (e.key === "ArrowRight") Viewer.step(1);
  else if (e.key === "Delete") $("#f-viewer [data-fv=delete]")?.click();
});
// a swipe goes to the next or last picture (but not while zoomed in, when it moves the picture about)
{
  let from = null;
  $("#f-viewer").addEventListener("touchstart", e => {
    const t = e.touches[0];
    from = e.touches.length === 1 && (window.visualViewport?.scale || 1) < 1.05 && e.target.closest("#fv-stage") ? { x: t.clientX, y: t.clientY } : null;
  }, { passive: true });
  $("#f-viewer").addEventListener("touchend", e => {
    if (!from) return;
    const t = e.changedTouches[0],
      dx = t.clientX - from.x,
      dy = t.clientY - from.y;
    from = null;
    if (Math.abs(dx) > 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) Viewer.step(dx < 0 ? 1 : -1);
  }, { passive: true });
}
