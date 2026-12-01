// Dates layer (journal-handwritten-web #284).
//
// The reader-side half of site/data/dates.json, the one computed range of
// writing of every piece and version (tools/date_range.py). Pure functions
// over the JSON -- no DOM, no fetch -- so `node --test` covers them directly;
// site/index.html owns fetch and DOM.
//
// The reader shows the computed value as it is: a null bound is open and is
// shown as open, never filled in. Entries that are not well formed are
// dropped, so a hand-edited file never breaks the reader. No entry for a
// piece means no control and no view.

export const FORMAT = 'versforms-dates';
export const FORMAT_VERSION = 1;
export const STATES = Object.freeze(['day', 'range', 'open', 'conflict']);
export const SOURCES = Object.freeze(['set', 'chronology', 'witness']);

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const isText = v => typeof v === 'string' && v.length > 0;

function evidenceOk(e) {
  return isObject(e) && SOURCES.includes(e.source) && isText(e.ref) && isText(e.value)
    && (e.basis === null || typeof e.basis === 'string');
}

function boundOk(b) {
  return isObject(b) && (b.date === null || DAY.test(b.date || '')) && Array.isArray(b.evidence)
    && b.evidence.every(evidenceOk) && (b.date !== null || b.evidence.length === 0);
}

function rangeErrors(r) {
  const e = [];
  if (!boundOk(r.earliest)) e.push('earliest');
  if (!boundOk(r.latest)) e.push('latest');
  if (!STATES.includes(r.state)) e.push('state');
  else if (!e.length && r.state !== stateOf(r.earliest.date, r.latest.date)) e.push('state');
  return e;
}

// The state a pair of bounds has (as tools/date_range.py computes it).
export function stateOf(earliest, latest) {
  if (earliest === null || latest === null) return 'open';
  if (earliest > latest) return 'conflict';
  return earliest === latest ? 'day' : 'range';
}

// {index: Map pieceId -> entry, errors: [...]}.
export function validateDates(data) {
  if (!isObject(data) || data.format !== FORMAT || data.formatVersion !== FORMAT_VERSION
    || !Array.isArray(data.pieces)) {
    return {index: new Map(), errors: ['not a dates file']};
  }
  const index = new Map(), errors = [];
  data.pieces.forEach((p, i) => {
    const id = isObject(p) && isText(p.pieceId) ? p.pieceId : '#' + i;
    if (!isObject(p) || !isText(p.pieceId) || !Array.isArray(p.versions)) { errors.push(`${id}: shape`); return; }
    const e = rangeErrors(p);
    p.versions.forEach((v, j) => {
      if (!isObject(v) || !isText(v.versionId)) { e.push(`version #${j}`); return; }
      const ve = rangeErrors(v);
      if (ve.length) e.push(`${v.versionId} ${ve.join(' ')}`);
    });
    if (!e.length && index.has(p.pieceId)) e.push('duplicate piece');
    if (e.length) errors.push(`${id}: ${e.join(', ')}`);
    else index.set(p.pieceId, p);
  });
  return {index, errors};
}

export function datesFor(index, pieceId) {
  return (index && index.get(pieceId)) || null;
}

// Plain functional words only.
const SOURCE_LABEL = {set: 'Set estimate', chronology: 'Chronology', witness: 'Witness'};
const STATE_LABEL = {day: 'One day', range: 'Range', open: 'Open', conflict: 'Conflict'};

// What set a bound, as one line: the first item, and how many more set it too.
export function evidenceLabel(bound) {
  const items = (bound && bound.evidence) || [];
  if (!items.length) return 'No evidence';
  const e = items[0];
  const first = e.source === 'set' ? `${SOURCE_LABEL.set} ${e.value}`
    : e.source === 'chronology' ? `${SOURCE_LABEL.chronology} ${e.value}`
      : `${SOURCE_LABEL.witness} ${e.ref}`;
  return items.length > 1 ? `${first} +${items.length - 1}` : first;
}

function row(label, r) {
  return {
    label,
    earliest: r.earliest.date === null ? 'Open' : r.earliest.date,
    earliestFrom: evidenceLabel(r.earliest),
    latest: r.latest.date === null ? 'Open' : r.latest.date,
    latestFrom: evidenceLabel(r.latest),
    state: STATE_LABEL[r.state],
  };
}

// The rows of the view: the piece, then each version in order.
// versionLabel(versionId) names a version for the reader.
export function dateRows(entry, versionLabel = id => id) {
  if (!entry) return [];
  return [row('Piece', entry), ...entry.versions.map(v => row(versionLabel(v.versionId), v))];
}

export const COLUMNS = Object.freeze([
  ['label', ''], ['earliest', 'Earliest'], ['earliestFrom', 'Earliest from'],
  ['latest', 'Latest'], ['latestFrom', 'Latest from'], ['state', 'State'],
]);
