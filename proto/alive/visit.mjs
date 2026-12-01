// Permission-free visit variation for the alive prototype (see README.md, "Every visit different").
//
// Pure functions: they turn the viewer's own clock, calendar, return visits, time spent reading and
// (only when opted in) device tilt into numeric parameters of the reading animation. They never
// produce text and never choose which handwriting is shown beyond the crops the animation already
// uses; every picture stays a crop of the author's scans.
//
// A load that names `seed` or `t` in its query is deterministic: the context is NEUTRAL (unless
// `hour`, `doy` or `visit` are also given), so the parameters equal the fixed values the prototype
// used before this module existed and a frozen frame stays identical on every load.

export const NEUTRAL = Object.freeze({
  cap: 400,                                   // live sprite target
  ramp: 12,                                   // seconds from empty paper to the dense field
  mix: Object.freeze({ line: 0.18, word: 0.52, glyph: 0.30 }),
  lifeScale: 1,                               // multiplies the 5..11 s sprite lifetime
  tilt: 0.9,                                  // spread of the near-upright rotations (radians, scaled)
});

export const VISIT_GAP_MS = 30 * 60 * 1000;   // a load this long after the previous one counts as a new visit
export const STORE_KEY = "alive.visits";
export const DWELL_START = 60;                // seconds in READING before dwell begins to calm the field
export const DWELL_SPAN = 120;                // seconds over which the calming reaches its full value
export const BLOOM_SIZE = 24;                 // sprites released by one tap on a word

const clamp = (x, a, b) => (x < a ? a : x > b ? b : x);
const smooth = x => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));

// day of year, 1..366, in the viewer's local calendar
export function dayOfYear(d) {
  const start = new Date(d.getFullYear(), 0, 1);
  return Math.floor((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - start) / 86400000) + 1;
}

// +1 in early afternoon (13:00), -1 at 01:00; hour may be fractional
export function daylight(hour) { return Math.cos(2 * Math.PI * (hour - 13) / 24); }

// +1 at the June solstice, -1 at the December solstice (northern calendar)
export function seasonPhase(doy) { return Math.cos(2 * Math.PI * (doy - 172) / 365.25); }

// the context of one load: {daylight, season, visit}; NEUTRAL context is {0, 0, 1}
export function contextFrom({ hour = null, doy = null, visit = 1 } = {}) {
  return {
    daylight: hour === null ? 0 : daylight(hour),
    season: doy === null ? 0 : seasonPhase(doy),
    visit: Math.max(1, Math.floor(visit) || 1),
  };
}

// numeric parameters of the reading animation for a context
export function params(ctx) {
  const d = clamp(ctx.daylight, -1, 1), s = clamp(ctx.season, -1, 1);
  const k = clamp((ctx.visit - 1) / 12, 0, 1);  // returning shifts weight from whole lines toward glyphs
  const line = NEUTRAL.mix.line - 0.09 * k, glyph = NEUTRAL.mix.glyph + 0.09 * k;
  return {
    cap: Math.round(NEUTRAL.cap * (1 + 0.2 * d)),       // denser by day (320..480)
    ramp: NEUTRAL.ramp * (1 - 0.25 * d),                 // slower to fill at night (9..15 s)
    mix: { line, word: 1 - line - glyph, glyph },
    lifeScale: 1 - 0.2 * d,                              // longer-lived sprites at night (0.8..1.2)
    tilt: NEUTRAL.tilt * (1 + 0.3 * s),                  // wider swing in summer (0.63..1.17)
  };
}

// the lifetime factor after `t` seconds in READING: 1 until DWELL_START, then up to 1.5
export function dwellFactor(t) { return 1 + 0.5 * smooth((t - DWELL_START) / DWELL_SPAN); }

// sprite kind for a uniform draw u in [0, 1)
export function pickKind(mix, u) { return u < mix.line ? "line" : u < 1 - mix.glyph ? "word" : "glyph"; }

// 32-bit FNV-1a of a string
export function hash32(str) {
  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 0x01000193); }
  return h >>> 0;
}

// Count return visits in a storage object with get(key) and set(key, value) (both may throw).
// Returns the visit number of this load (1 for a first visit or when storage is unavailable).
export function countVisit(store, nowMs) {
  let rec = null;
  try { rec = JSON.parse(store.get(STORE_KEY) || "null"); } catch { rec = null; }
  const ok = rec && Number.isInteger(rec.n) && rec.n >= 1 && Number.isFinite(rec.last);
  let n = ok ? rec.n : 0;
  if (!ok || nowMs - rec.last >= VISIT_GAP_MS || nowMs < rec.last) n += 1;
  try { store.set(STORE_KEY, JSON.stringify({ n, last: nowMs })); } catch { /* private window or blocked storage */ }
  return Math.max(1, n);
}

// Resolve the whole visit from the query string, the clock, storage and a random source.
//   query: URLSearchParams; now: Date; store: {get,set} or null; random: () => [0,1)
// Returns {deterministic, seed, hour, doy, visit, context, params}.
export function resolveVisit(query, now, store, random) {
  const num = (k, lo, hi) => {
    if (!query.has(k)) return null;
    const v = parseFloat(query.get(k));
    return Number.isFinite(v) ? clamp(v, lo, hi) : null;
  };
  const seedQ = query.has("seed") && Number.isFinite(parseInt(query.get("seed"), 10)) ? parseInt(query.get("seed"), 10) : null;
  const deterministic = seedQ !== null || query.has("t");
  let hour = num("hour", 0, 24), doy = num("doy", 1, 366), visit = num("visit", 1, 1e6);
  if (!deterministic) {
    if (hour === null) hour = now.getHours() + now.getMinutes() / 60;
    if (doy === null) doy = dayOfYear(now);
    if (visit === null) visit = store ? countVisit(store, now.getTime()) : 1;
  }
  const seed = seedQ !== null ? seedQ : deterministic ? 1
    : hash32([visit, doy, Math.floor(hour * 60), Math.floor(random() * 4294967296)].join("|"));
  const context = contextFrom({ hour, doy, visit: visit === null ? 1 : visit });
  return { deterministic, seed, hour, doy, visit: context.visit, context, params: params(context) };
}

// Opt-in tilt (deviceorientation beta/gamma in degrees) to a parallax offset in CSS px, bounded by
// half the keep-out margin so a moved sprite never reaches the poem column.
export function motionOffset(beta, gamma, margin) {
  const m = Math.max(0, margin) * 0.5;
  const b = Number.isFinite(beta) ? clamp((beta - 45) / 45, -1, 1) : 0;   // phone held at about 45 degrees is centre
  const g = Number.isFinite(gamma) ? clamp(gamma / 45, -1, 1) : 0;
  return { x: g * m, y: b * m };
}

// Screen rectangle of a page-pixel box inside the reading column. rg: {ox, oy, k}; pb: poem box [x0,y0,...]
export function boxToScreen(box, rg, pb) {
  return [rg.ox + (box[0] - pb[0]) * rg.k, rg.oy + (box[1] - pb[1]) * rg.k, rg.ox + (box[2] - pb[0]) * rg.k, rg.oy + (box[3] - pb[1]) * rg.k];
}

// The word (else the line) under a tap in the reading column; words: [{box, ln}], lines: [{box}]
export function hitUnit(x, y, words, lines, rg, pb, pad = 3) {
  const inside = r => x >= r[0] - pad && x <= r[2] + pad && y >= r[1] - pad && y <= r[3] + pad;
  for (const w of words) if (inside(boxToScreen(w.box, rg, pb))) return { kind: "word", unit: w };
  for (const L of lines) if (inside(boxToScreen(L.box, rg, pb))) return { kind: "line", unit: L };
  return null;
}
