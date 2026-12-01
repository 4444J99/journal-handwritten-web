// Cite (journal-handwritten-web #394).
//
// The reader-side half of data/cite.json, the citation record a public build
// carries for its released pieces (tools/cite.py). Pure functions over the
// JSON -- no fetch, and no DOM except copyText(), which is handed a window --
// so `node --test` covers them directly; site/index.html owns fetch and the
// dialog.
//
// A reference is built from metadata only: the recorded credit, the piece's
// permanent identifier, the version, the computed range of writing (an open
// bound stays open), the stable address, the access date and, for a selected
// line or sub-word span, its coordinate. Two formats: a prose line and a
// BibLaTeX @online entry. The same input gives the same bytes. A piece or
// version the record does not list is not released and is refused.
//
// The coordinate grammar below is the one site/reader-coords.js parses
// (#piece/<piece>/<version>/<address>, docs/integration/reader-coordinates.md).
// It is repeated here because a public build does not ship reader-coords.js;
// tests/cite-layer.test.mjs holds the two to the same answers.
//
// Docs: docs/cite.md.

export const FORMAT = 'versforms-cite';
export const FORMAT_VERSION = 1;
export const STATES = Object.freeze(['day', 'range', 'open', 'conflict']);
export const FORMATS = Object.freeze([['prose', 'Prose'], ['biblatex', 'BibLaTeX']]);

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const PIECE_ID = /^[a-z]\d{3,}$/;
const VERSION_ID = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/;
const VF_PIECE = /^vf-[a-z]\d{3,}$/;
const VF_VERSION = /^vf-[a-z]\d{3,}\.[1-9]\d*$/;
const BASE = /^https?:\/\/[^\s{}\\"<>]+[^\s{}\\"<>/]$/;
const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const isText = v => typeof v === 'string' && v.trim().length > 0 && v === v.trim();

function realDay(s) {
  if (typeof s !== 'string' || !DAY.test(s)) return false;
  const d = new Date(s + 'T00:00:00Z');
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

// The state a pair of bounds has (as tools/date_range.py computes it).
export function stateOf(earliest, latest) {
  if (earliest === null || latest === null) return 'open';
  if (earliest > latest) return 'conflict';
  return earliest === latest ? 'day' : 'range';
}

function versionErrors(pieceId, v) {
  const e = [];
  if (!isObject(v) || !VERSION_ID.test(v.versionId || '')) return ['shape'];
  if (!(v.vf === null || VF_VERSION.test(v.vf || ''))) e.push('vf');
  if (v.address !== `/#piece/${pieceId}/${v.versionId}`) e.push('address');
  if (!(v.earliest === null || realDay(v.earliest))) e.push('earliest');
  if (!(v.latest === null || realDay(v.latest))) e.push('latest');
  if (!e.length && v.state !== stateOf(v.earliest, v.latest)) e.push('state');
  return e.map(x => `${v.versionId} ${x}`);
}

// {record: {credit, site, base, pieces: Map pieceId -> entry} | null, errors: [...]}.
// A malformed piece is dropped (and is then refused, as an unreleased one is);
// a file whose header is wrong gives no record at all.
export function validateCite(data) {
  if (!isObject(data) || data.format !== FORMAT || data.formatVersion !== FORMAT_VERSION
    || !Array.isArray(data.pieces)) {
    return {record: null, errors: ['not a citation file']};
  }
  const head = [];
  if (!isText(data.credit)) head.push('credit');
  if (!isText(data.site)) head.push('site');
  if (typeof data.base !== 'string' || !BASE.test(data.base)) head.push('base');
  if (head.length) return {record: null, errors: [`header: ${head.join(', ')}`]};
  const pieces = new Map(), errors = [];
  data.pieces.forEach((p, i) => {
    const id = isObject(p) && typeof p.pieceId === 'string' ? p.pieceId : '#' + i;
    if (!isObject(p) || !PIECE_ID.test(p.pieceId || '') || !VF_PIECE.test(p.vf || '') || !Array.isArray(p.versions)
      || !p.versions.length) { errors.push(`${id}: shape`); return; }
    const e = p.versions.flatMap(v => versionErrors(p.pieceId, v));
    const seen = new Set();
    for (const v of p.versions) { if (isObject(v)) { if (seen.has(v.versionId)) e.push(`${v.versionId} duplicate`); seen.add(v.versionId); } }
    if (!e.length && pieces.has(p.pieceId)) e.push('duplicate piece');
    if (e.length) errors.push(`${id}: ${e.join(', ')}`);
    else pieces.set(p.pieceId, p);
  });
  return {record: {credit: data.credit, site: data.site, base: data.base, pieces}, errors};
}

export function isReleased(record, pieceId, versionId) {
  const p = record && record.pieces && record.pieces.get(pieceId);
  if (!p) return false;
  return versionId === undefined || versionId === null || p.versions.some(v => v.versionId === versionId);
}

/* ---------- coordinates (the grammar of site/reader-coords.js) ---------- */

const CHAIN = /^P(\d{2})\.S(\d{2})\.L(\d{2})\.W(\d{2})(?:\.(m|s)(\d+)(?:\.C(\d{2}))?|\.C(\d{2})|\.p(\d+))?$/;
const PART_ID = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/;
const pad2 = n => String(n).padStart(2, '0');

// The canonical text of a coordinate, or null when the text is not one.
// Accepts what reader-coords.js parseAddress accepts and writes it back the
// way its formatAddress does.
export function normalizeAddress(text) {
  if (typeof text !== 'string' || text.length > 200) return null;
  let m;
  if ((m = /^([LPS])(\d{2})$/.exec(text))) return parseInt(m[2], 10) < 1 ? null : `${m[1]}${m[2]}`;
  if ((m = /^part:(.+):(\d{1,6})$/.exec(text))) {
    const occurrence = parseInt(m[2], 10);
    return PART_ID.test(m[1]) && occurrence >= 1 ? `part:${m[1]}:${occurrence}` : null;
  }
  if (!(m = CHAIN.exec(text))) return null;
  const int = v => (v === undefined ? null : parseInt(v, 10));
  const subN = int(m[6]), c = int(m[7] ?? m[8]), p = int(m[9]);
  if ((subN !== null && subN < 1) || (c !== null && c < 1) || (p !== null && p < 1)) return null;
  let s = `P${m[1]}.S${m[2]}.L${m[3]}.W${m[4]}`;
  if (m[5]) s += `.${m[5]}${subN}` + (c ? `.C${pad2(c)}` : '');
  else if (c) s += `.C${pad2(c)}`;
  else if (p) s += `.p${p}`;
  return s;
}

/* ---------- the two formats ---------- */

// The range of writing as words: one day, a range, an open end, or a conflict.
export function dateText(v) {
  const lo = v.earliest, hi = v.latest;
  if (lo === null && hi === null) return 'open';
  if (lo === null) return `open to ${hi}`;
  if (hi === null) return `${lo} to open`;
  if (lo === hi) return lo;
  return lo < hi ? `${lo} to ${hi}` : `${lo} to ${hi} (conflict)`;
}

// The range as an ISO 8601-2 (EDTF) interval for BibLaTeX's date field, with
// ".." for an open end; null when there is nothing honest to put there (both
// ends open, or the bounds conflict).
export function isoDate(v) {
  const lo = v.earliest, hi = v.latest;
  if ((lo === null && hi === null) || stateOf(lo, hi) === 'conflict') return null;
  if (lo === hi) return lo;
  return `${lo === null ? '..' : lo}/${hi === null ? '..' : hi}`;
}

// BibLaTeX field text: braces balanced, the characters TeX treats as commands escaped.
function tex(s) {
  return String(s).replace(/[\\{}%&$#_^~]/g, ch => ({
    '\\': '\\textbackslash{}', '{': '\\{', '}': '\\}', '%': '\\%', '&': '\\&', '$': '\\$',
    '#': '\\#', '_': '\\_', '^': '\\textasciicircum{}', '~': '\\textasciitilde{}',
  })[ch]);
}

// The local calendar date of a Date, YYYY-MM-DD (the access date).
export function localDay(date) {
  return `${String(date.getFullYear()).padStart(4, '0')}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

// {ok: true, prose, biblatex, url, coordinate} or {ok: false, reason}.
// opts: {pieceId, versionId, address (a coordinate or null), accessed (YYYY-MM-DD)}.
export function citation(record, opts) {
  const {pieceId, versionId, accessed} = opts || {};
  const address = opts && opts.address != null && opts.address !== '' ? opts.address : null;
  if (!record || !record.pieces) return {ok: false, reason: 'not released'};
  const p = record.pieces.get(pieceId);
  if (!p) return {ok: false, reason: 'not released'};
  const v = p.versions.find(x => x.versionId === versionId);
  if (!v) return {ok: false, reason: 'not released'};
  if (!realDay(accessed)) return {ok: false, reason: 'no access date'};
  const coordinate = address === null ? null : normalizeAddress(address);
  if (address !== null && coordinate === null) return {ok: false, reason: 'not a coordinate'};
  const url = record.base + v.address + (coordinate ? '/' + coordinate : '');
  const version = v.vf || v.versionId;

  const prose = [
    `${record.credit}.`,
    `${p.vf}, version ${version}.`,
    `Date of writing: ${dateText(v)}.`,
    `${record.site}.`,
    coordinate ? `${url} (coordinate ${coordinate}).` : `${url}.`,
    `Accessed ${accessed}.`,
  ].join(' ');

  const iso = isoDate(v);
  const fields = [
    ['author', tex(record.credit)],
    ['title', tex(p.vf)],
    ['version', tex(version)],
    iso ? ['date', iso] : ['note', tex(`Date of writing: ${dateText(v)}`)],
    ['organization', tex(record.site)],
    ['url', url],
    ['urldate', accessed],
  ];
  if (coordinate) fields.push(['addendum', tex(`Coordinate ${coordinate}`)]);
  const key = version + (coordinate ? ':' + coordinate : '');
  const biblatex = `@online{${key},\n` + fields.map(([k, val]) => `  ${k} = {${val}},\n`).join('') + '}\n';

  return {ok: true, prose, biblatex, url, coordinate};
}

/* ---------- copy ---------- */

// Copy text: the asynchronous clipboard first, then the older copy command
// through a hidden text area. Returns 'clipboard', 'command', or null when
// neither worked (the caller then shows the text selected for a manual copy).
// container: where the hidden text area goes (inside an open modal dialog,
// the rest of the page is inert and cannot hold a selection); default body.
export async function copyText(win, text, container) {
  try {
    if (win && win.navigator && win.navigator.clipboard && win.isSecureContext !== false) {
      await win.navigator.clipboard.writeText(text);
      return 'clipboard';
    }
  } catch {}
  try {
    const doc = win && win.document;
    if (!doc || typeof doc.execCommand !== 'function') return null;
    const area = doc.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.setAttribute('aria-hidden', 'true');
    area.style.position = 'fixed';
    area.style.top = '0';
    area.style.left = '0';
    area.style.opacity = '0';
    (container || doc.body || doc.documentElement).append(area);
    area.select();
    let ok = false;
    try { ok = !!doc.execCommand('copy'); } finally { area.remove(); }
    return ok ? 'command' : null;
  } catch { return null; }
}
