// Pure logic for the Studio's Verify tab: which lines of a piece are still
// unverified, the "next up" order of pieces, and stepping through one piece's
// unverified lines. No DOM, no database access: the page passes in a lookup for
// the effective review document of a line (rv() in studio/index.html) and writes
// the documents itself, with the same helpers the Review tab uses.
// Tested by tests/test_verify_flow.mjs; technical note in docs/studio-verify.md.
//
// "Verified" is exactly gate (b) of docs/posting.md: the line's review document
// has status 'confirmed', or status 'corrected' with a string text. Nothing here
// creates, changes or deletes a review document.

export function isVerified(doc) {
  if (!doc || typeof doc !== 'object') return false;
  if (doc.status === 'confirmed') return true;
  return doc.status === 'corrected' && typeof doc.text === 'string';
}

// Line ids (in reading order) that are not verified yet.
export function unverifiedIds(ids, getDoc) {
  return ids.filter(id => !isVerified(getDoc(id)));
}

// pieces: [{ index, id, total, left }] in Studio order.
// Returns the pieces that still have lines left, fewest lines left first;
// ties keep Studio order. Pieces with no transcribed lines are left out.
export function nextUp(pieces) {
  return pieces
    .filter(p => p.total > 0 && p.left > 0)
    .slice()
    .sort((a, b) => (a.left - b.left) || (a.index - b.index));
}

// Totals for the whole queue: lines left and pieces with lines left, plus
// pieces whose every line is verified.
export function queueTotals(pieces) {
  let lines = 0, open = 0, done = 0;
  for (const p of pieces) {
    if (!p.total) continue;
    lines += p.left;
    if (p.left > 0) open++; else done++;
  }
  return { lines, open, done };
}

// A session walks the lines that were unverified when the piece was opened.
// Lines verified during the session stay in it, so "previous" can return to
// them; they are never written again by the flow.
export function startSession(ids, getDoc) {
  return { ids: unverifiedIds(ids, getDoc), pos: 0 };
}

export function currentId(session) {
  return session && session.ids.length ? session.ids[session.pos] : null;
}

// Previous / next: one step in session order, clamped at the ends.
export function step(session, d) {
  if (!session.ids.length) return session.pos;
  return Math.max(0, Math.min(session.ids.length - 1, session.pos + d));
}

// Position of the next still-unverified line after `from`, wrapping round to
// the start; -1 when no other line is left. The line at `from` itself is
// skipped, so "skip" never stays on the same line.
export function nextUnverified(session, from, getDoc) {
  const n = session.ids.length;
  for (let k = 1; k < n; k++) {
    const i = (from + k) % n;
    if (!isVerified(getDoc(session.ids[i]))) return i;
  }
  return -1;
}

// Lines of the session still left (the current one included when unverified).
export function sessionLeft(session, getDoc) {
  return session.ids.filter(id => !isVerified(getDoc(id))).length;
}
