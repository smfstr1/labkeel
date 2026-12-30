// LabKeel dashboard — format.js (1 of 21; index.html loads them in order).
// How numbers, sizes, speeds, times and dates are written, everywhere in the dashboard.
"use strict";

/* ---------- sizes and speeds ---------- */
function fmtBytes(n, si = true, digits = 1) {
  if (n == null || isNaN(n)) return "–";
  const k = si ? 1000 : 1024,
    u = ["B", "KB", "MB", "GB", "TB", "PB"];
  let i = 0;
  n = Number(n);
  while (Math.abs(n) >= k && i < u.length - 1) {
    n /= k;
    i++;
  }
  return `${n.toFixed(i === 0 ? 0 : n >= 100 ? 0 : digits)} ${u[i]}`;
}
// "12.3 GB" -> ["12.3", "GB"], for showing the number and its unit in different sizes
function splitUnit(s) {
  const i = s.lastIndexOf(" ");
  return [s.slice(0, i), s.slice(i + 1)];
}
function fmtRate(b) {
  return b == null ? "–" : `${fmtBytes(b)}/s`;
}
function fmtBits(bytesPerSec) {
  let b = (bytesPerSec || 0) * 8;
  const u = ["b/s", "kb/s", "Mb/s", "Gb/s"];
  let i = 0;
  while (b >= 1000 && i < u.length - 1) {
    b /= 1000;
    i++;
  }
  return `${b.toFixed(b >= 100 || i === 0 ? 0 : 1)} ${u[i]}`;
}
// a count with thousands separators; null stays null
function fmtNum(v) {
  return v == null ? null : Number(v).toLocaleString();
}

/* ---------- power and money ---------- */
function fmtW(w) {
  return w == null ? "–" : w < 10 ? `${w.toFixed(1)} W` : `${Math.round(w)} W`;
}
function fmtKwh(k) {
  return k == null
    ? "–"
    : k < 10
      ? `${k.toFixed(2)} kWh`
      : k < 100
        ? `${k.toFixed(1)} kWh`
        : `${Math.round(k).toLocaleString()} kWh`;
}
function fmtMoney(v, cur) {
  return v == null ? "–" : `${cur || ""}${v < 10 ? v.toFixed(2) : Math.round(v).toLocaleString()}`;
}

/* ---------- how long ---------- */
function fmtDur(s) {
  if (s == null) return "–";
  s = Math.floor(s);
  const d = Math.floor(s / 86400),
    h = Math.floor((s % 86400) / 3600),
    m = Math.floor((s % 3600) / 60);
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}m`;
  if (m) return `${m}m`;
  return `${s}s`;
}
function fmtHours(h) {
  if (h == null) return "–";
  return h > 24 * 365 ? `${(h / 8766).toFixed(1)} yrs` : h > 48 ? `${Math.round(h / 24)} days` : `${h} h`;
}
function fmtSecs(s) {
  return s < 90
    ? `${Math.round(s)} s`
    : s < 5400
      ? `${Math.round(s / 60)} min`
      : s < 172800
        ? `${(s / 3600).toFixed(s < 36000 ? 1 : 0)} h`
        : `${Math.round(s / 86400)} days`;
}
// time left on a copy or move
function fmtLeft(s) {
  return s < 60
    ? "under a minute"
    : s < 3600
      ? `about ${Math.ceil(s / 60)} min`
      : `about ${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`;
}
// ZFS's own "1 days 02:03:04" for time left on a scrub or rebuild
function fmtEta(t) {
  const m = /^(?:(\d+) days? )?(\d+):(\d\d):\d\d$/.exec(t || "");
  if (!m) return t || "";
  const mins = (+m[1] || 0) * 1440 + +m[2] * 60 + +m[3];
  return mins >= 1440
    ? `${Math.floor(mins / 1440)} d ${Math.round((mins % 1440) / 60)} h`
    : mins >= 60
      ? `${Math.floor(mins / 60)} h ${mins % 60} min`
      : `${Math.max(1, mins)} min`;
}
function ago(t) {
  if (!t) return "never";
  const s = Date.now() / 1000 - t;
  return s < 60 ? "just now" : `${fmtDur(s)} ago`;
}

/* ---------- when (times are seconds since 1970, as the server sends them) ---------- */
const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
function fmtDate(t) {
  return t ? dateFmt.format(new Date(t * 1000)) : "–";
}
// 14:05
function fmtClock(t) {
  return t ? new Date(t * 1000).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : "";
}
// 25 Nov
function fmtDay(t) {
  return new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
// Wed 25 Nov
function fmtWeekDay(t) {
  return new Date(t * 1000).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}
// 25 Nov, or 25 Nov 2024 for another year
function fmtShortDate(t) {
  if (!t) return "";
  const d = new Date(t * 1000),
    now = new Date();
  return d.toLocaleDateString(
    undefined,
    d.getFullYear() === now.getFullYear()
      ? { day: "numeric", month: "short" }
      : { day: "numeric", month: "short", year: "numeric" },
  );
}
// Wed 25 Nov, 14:05 (also takes a date string)
function fmtWhen(t) {
  const d = typeof t === "number" ? new Date(t * 1000) : new Date(t);
  return d.toLocaleString(undefined, {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/* ---------- the Overview's charts ---------- */
// a label under the time axis
function fmtTick(range, t) {
  if (range === "hour" || range === "day") return fmtClock(t);
  if (range === "week") return new Date(t * 1000).toLocaleDateString(undefined, { weekday: "short" });
  return fmtDay(t);
}
// the time a reading in the chart covers
function fmtTipTime(range, t, step) {
  if (range === "hour") return fmtClock(t);
  const span = `${fmtClock(t)}–${fmtClock(t + step)}`;
  return range === "day" ? span : `${fmtWeekDay(t)}, ${span}`;
}

// An on/off switch that's a button, for choices kept outside Settings' form. `attrs` says what pressing it does.
// on === undefined: some of what it changes is on and some off.
const onOff = (label, on, attrs) =>
  `<button type="button" class="switch s-sw sw-btn" role="switch" aria-checked="${!!on}" aria-label="${label}" ${attrs}><span class="s-on">${on === undefined ? "Some" : on ? "On" : "Off"}</span><span class="switch-ui" aria-hidden="true"></span></button>`;
