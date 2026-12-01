// Verify flow: the logic behind the Studio's "Verify" tab (docs/verify-flow.md).
//
// Pure functions only. The page (studio/index.html) owns rendering, keys and
// the single write path; this module decides which lines still need the
// author, in which order pieces are offered, where the cursor goes next, and
// builds the review document a confirmation or a correction writes.
//
// The documents are the ones the Review tab has always written
// (tests/test_verify_flow.mjs pins both against studio/index.html):
//   confirmed  {status:'confirmed', original, at}
//   corrected  {status:'corrected', text, original, at}
// Nothing here writes, and nothing here confirms more than the one line it is
// given.

// Gate (b) of docs/posting.md: a line counts as verified when its review is
// "confirmed", or "corrected" with a text. Gate (ii) refuses a review whose
// `original` is not the current machine reading, so such a line is offered
// again here too.
export function lineState(review, reading) {
  if (!review || typeof review !== 'object') return 'open';
  const ok = review.status === 'confirmed' || (review.status === 'corrected' && typeof review.text === 'string');
  if (!ok) return 'invalid';
  if (review.original !== reading) return 'stale';
  return review.status;
}

export const isVerified = (review, reading) => {
  const s = lineState(review, reading);
  return s === 'confirmed' || s === 'corrected';
};

// pieces: [{id, index, lineIds}], with lineIds in reading order.
// verified(lineId) -> boolean.
// Returns the pieces that still have at least one unverified line, fewest
// lines left first; ties keep the Studio's own item order.
export function nextUp(pieces, verified) {
  const out = [];
  for (const p of pieces) {
    const total = p.lineIds.length;
    if (!total) continue;
    let left = 0;
    for (const id of p.lineIds) if (!verified(id)) left++;
    if (left) out.push({ id: p.id, index: p.index, left, total });
  }
  out.sort((a, b) => a.left - b.left || a.index - b.index);
  return out;
}

export function queueTotals(list) {
  let lines = 0;
  for (const r of list) lines += r.left;
  return { pieces: list.length, lines };
}

// A session walks the lines of one piece that were unverified when it was
// opened (`lines`, reading order). Lines verified during the session stay in
// the list so Previous can return to them; Skip and the advance after a save
// look only at lines still unverified.

// Next still-unverified position after `pos`, wrapping to the start;
// -1 when none is left. `pos` itself is never returned.
export function nextOpen(lines, pos, verified) {
  const n = lines.length;
  for (let k = 1; k < n; k++) {
    const i = (pos + k) % n;
    if (!verified(lines[i])) return i;
  }
  return -1;
}

export function firstOpen(lines, verified) {
  for (let i = 0; i < lines.length; i++) if (!verified(lines[i])) return i;
  return -1;
}

export const step = (lines, pos, d) => Math.max(0, Math.min(lines.length - 1, pos + d));

export function leftIn(lines, verified) {
  let n = 0;
  for (const id of lines) if (!verified(id)) n++;
  return n;
}

/* ------------------------------------------------------------ documents */

export function balanced(s) {
  let d = 0;
  for (let i = 0; i < s.length; i++) {
    if (s.startsWith('[[', i)) { d++; i++; }
    else if (s.startsWith(']]', i)) { d--; i++; if (d < 0) return false; }
  }
  return d === 0;
}

const QUOTE = /\[\[quoted passage:/;
export const isQuoteLine = (reading, blockType) => blockType === 'quotation' || QUOTE.test(reading);

export function confirmDoc(reading, at) {
  return { status: 'confirmed', original: reading, at };
}

// The Review tab's editor rules: newlines fold to spaces, [[ ]] must balance,
// a quotation placeholder can be neither added nor removed, and a value equal
// to the machine reading is stored as a confirmation.
export function correctionDoc(reading, value, at) {
  const v = String(value).replace(/\s*\n\s*/g, ' ');
  if (!balanced(v)) return { error: 'Unbalanced [[ ]] — not saved' };
  if (markProblems(v).length) return { error: 'Write [[?]] for illegible, [[? reading]] for uncertain — not saved' };
  if (QUOTE.test(v) !== QUOTE.test(reading)) return { error: 'Quotation placeholders cannot be added or removed here' };
  if (v.trim() === reading.trim()) return { doc: confirmDoc(reading, at) };
  return { doc: { status: 'corrected', text: v, original: reading, at } };
}

/* ------------------------------------------------------------ keys */

// One key per action. A held key repeats keydown events; a repeat never
// confirms or saves, so each confirmation is its own keypress.
export const KEYS = {
  confirm: ['c'],
  correct: ['e'],
  prev: ['ArrowLeft', 'k'],
  next: ['ArrowRight', 'j'],
  skip: ['s'],
  undo: ['u'],
  page: ['v'],
  list: ['Escape'],
};

export function keyAction(key, repeat) {
  const k = key.length === 1 ? key.toLowerCase() : key;
  for (const [action, keys] of Object.entries(KEYS)) {
    if (!keys.includes(k)) continue;
    if (repeat && (action === 'confirm' || action === 'correct' || action === 'undo')) return null;
    return action;
  }
  return null;
}

/* ------------------------------------------------------------ session summary */

// What the author did in their last sitting, read from the review documents
// alone (docs/verify-flow.md, "Session summary"). Nothing here writes.
//
// A session is the run of review times (`at`) that ends at the newest one,
// with no gap between neighbours longer than `gapMs`. Times come from the
// documents, so the summary is the same on any device and after a reload.
export const SESSION_GAP_MS = 30 * 60 * 1000;

export function lastSession(times, gapMs = SESSION_GAP_MS) {
  const ts = times.filter(Number.isFinite).sort((a, b) => a - b);
  if (!ts.length) return null;
  const end = ts[ts.length - 1];
  let start = end;
  for (let i = ts.length - 2; i >= 0; i--) {
    if (start - ts[i] > gapMs) break;
    start = ts[i];
  }
  return { start, end };
}

// lineIds: every line the Studio knows. pieces: as for nextUp().
// review(id) -> the line's review document or null; reading(id) -> its
// current machine reading. Returns null when no review has a time.
//   start, end   the session's first and last review time (ms)
//   confirmed    lines whose review from this session counts as confirmed
//   corrected    lines whose review from this session counts as corrected
//   completed    pieces fully verified now with a line verified this session
//   nearest      the first `nearest` pieces of nextUp() (fewest lines left)
//   next         where the next session starts: nextUp()'s first piece and
//                its first unverified line in reading order, or null
export function sessionSummary({ lineIds, pieces, review, reading, gapMs = SESSION_GAP_MS, nearest = 3 }) {
  const timeOf = id => {
    const r = review(id);
    return r && typeof r.at === 'string' ? Date.parse(r.at) : NaN;
  };
  const ids = [...new Set(lineIds)];
  const s = lastSession(ids.map(timeOf), gapMs);
  if (!s) return null;
  const inSession = id => { const t = timeOf(id); return t >= s.start && t <= s.end; };
  const verified = id => isVerified(review(id), reading(id));
  let confirmed = 0, corrected = 0;
  for (const id of ids) {
    if (!inSession(id)) continue;
    const st = lineState(review(id), reading(id));
    if (st === 'confirmed') confirmed++;
    else if (st === 'corrected') corrected++;
  }
  const completed = pieces
    .filter(p => p.lineIds.length && p.lineIds.every(verified) && p.lineIds.some(id => inSession(id) && verified(id)))
    .map(p => ({ id: p.id, index: p.index, total: p.lineIds.length }));
  const up = nextUp(pieces, verified);
  let next = null;
  if (up.length) {
    const p = pieces.find(x => x.index === up[0].index);
    const at = firstOpen(p.lineIds, verified);
    next = { ...up[0], lineId: p.lineIds[at] };
  }
  return { start: s.start, end: s.end, confirmed, corrected, completed, nearest: up.slice(0, nearest), next };
}

/* ------------------------------------------------------------ uncertain readings */

// The one marking for a reading that cannot be settled (docs/uncertain-readings.md),
// the same grammar as tools/uncertain_readings.py (tests/fixtures/uncertain-readings.json
// holds the cases both must agree on):
//   [[?]]           illegible
//   [[? reading]]   uncertain reading: one space after '?', no space at either end of the
//                   reading, never empty, never another [[? inside it.
const FOREIGN = /(?<!\[)\[\?\](?!\])|\[illegible\]|\[unclear\]|\[\[\s*(?:illegible|unclear)|\[\[\s+\?/g;

function closeAt(s, i) {
  let j = i + 2, d = 1;
  while (j < s.length) {
    if (s.startsWith('[[', j)) { d++; j += 2; }
    else if (s.startsWith(']]', j)) { d--; if (d === 0) return j; j += 2; }
    else j++;
  }
  return -1;
}

export function scanMarks(s, insideUncertain = false) {
  s = s || '';
  const marks = [], problems = [];
  let i = 0;
  while (i < s.length) {
    if (!s.startsWith('[[', i)) { i++; continue; }
    const j = closeAt(s, i);
    if (j < 0) { if (s.startsWith('[[?', i)) problems.push('unclosed [[?'); break; }
    const inner = s.slice(i + 2, j);
    if (inner.startsWith('?')) {
      if (insideUncertain) problems.push('an uncertain reading inside an uncertain reading');
      if (inner === '?') marks.push({ kind: 'illegible', reading: null });
      else if (inner.startsWith('? ') && inner.length > 2 && inner.slice(2) === inner.slice(2).trim()) {
        const reading = inner.slice(2);
        marks.push({ kind: 'uncertain', reading });
        const sub = scanMarks(reading, true);
        marks.push(...sub.marks); problems.push(...sub.problems);
      } else problems.push('malformed uncertainty mark: use [[?]] or [[? reading]]'); // never echo the text
    } else {
      const m = /^(struck|ins):\s?/.exec(inner);
      if (m && inner.slice(m[0].length) === '?') marks.push({ kind: 'illegible', reading: null }); // [[struck: ?]] / [[ins: ?]]: the short form
      else if (m) { const sub = scanMarks(inner.slice(m[0].length), insideUncertain); marks.push(...sub.marks); problems.push(...sub.problems); }
    }
    i = j + 2;
  }
  if (!insideUncertain) for (const _ of s.matchAll(FOREIGN)) problems.push('foreign uncertainty form: use [[?]] or [[? reading]]');
  return { marks, problems };
}

export const uncertainMarks = s => scanMarks(s).marks;
export const markProblems = s => scanMarks(s).problems;

export function countMarks(texts) {
  const out = { illegible: 0, uncertain: 0 };
  for (const t of texts) for (const m of uncertainMarks(t)) out[m.kind]++;
  out.total = out.illegible + out.uncertain;
  return out;
}
