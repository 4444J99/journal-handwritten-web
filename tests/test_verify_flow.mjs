// Unit tests for studio/verify-flow.mjs and its contract with studio/index.html
// (docs/verify-flow.md). The browser walk-through is tests/test_verify_flow_browser.mjs.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  lineState, isVerified, nextUp, queueTotals, nextOpen, firstOpen, step, leftIn,
  balanced, isQuoteLine, confirmDoc, correctionDoc, keyAction, KEYS,
  lastSession, sessionSummary, SESSION_GAP_MS,
} from '../studio/verify-flow.mjs';

const AT = '2026-12-01T12:00:00.000Z';
const HTML = readFileSync(new URL('../studio/index.html', import.meta.url), 'utf8');

test('line state follows gate (b) and the stale-transcript stop', () => {
  assert.equal(lineState(null, 'a'), 'open');
  assert.equal(lineState(undefined, 'a'), 'open');
  assert.equal(lineState({ status: 'confirmed', original: 'a' }, 'a'), 'confirmed');
  assert.equal(lineState({ status: 'corrected', text: 'b', original: 'a' }, 'a'), 'corrected');
  assert.equal(lineState({ status: 'corrected', original: 'a' }, 'a'), 'invalid', 'a correction needs a text');
  assert.equal(lineState({ status: 'corrected', text: 7, original: 'a' }, 'a'), 'invalid');
  assert.equal(lineState({ status: 'Confirmed', original: 'a' }, 'a'), 'invalid', 'no guessing at other spellings');
  assert.equal(lineState({ status: 'confirmed' }, 'a'), 'stale', 'no original: cannot pass gate (ii)');
  assert.equal(lineState({ status: 'confirmed', original: 'old' }, 'a'), 'stale');
  assert.equal(isVerified({ status: 'confirmed', original: 'a' }, 'a'), true);
  assert.equal(isVerified({ status: 'corrected', text: '', original: 'a' }, 'a'), true, 'an empty correction is still a text');
  for (const r of [null, { status: 'confirmed', original: 'old' }, { status: 'corrected', original: 'a' }]) assert.equal(isVerified(r, 'a'), false);
});

test('next up: fewest lines left first, ties in Studio order, finished and empty pieces left out', () => {
  const done = new Set(['a1', 'b1', 'b2', 'd1']);
  const v = id => done.has(id);
  const pieces = [
    { id: 'p001', index: 0, lineIds: ['a1', 'a2', 'a3'] }, // 2 left
    { id: 'p002', index: 1, lineIds: ['b1', 'b2', 'b3'] }, // 1 left
    { id: 'p003', index: 2, lineIds: ['c1', 'c2'] }, // 2 left
    { id: 'p004', index: 3, lineIds: ['d1'] }, // done
    { id: 'p005', index: 4, lineIds: [] }, // nothing to verify
    { id: 'p006', index: 5, lineIds: ['f1'] }, // 1 left
  ];
  const list = nextUp(pieces, v);
  assert.deepEqual(list.map(r => [r.id, r.left, r.total]), [['p002', 1, 3], ['p006', 1, 1], ['p001', 2, 3], ['p003', 2, 2]]);
  assert.deepEqual(queueTotals(list), { pieces: 4, lines: 6 });
  assert.deepEqual(queueTotals([]), { pieces: 0, lines: 0 });
});

test('cursor: skip and advance look only at unverified lines and wrap; previous/next clamp', () => {
  const lines = ['l0', 'l1', 'l2', 'l3'];
  const done = new Set(['l1']);
  const v = id => done.has(id);
  assert.equal(firstOpen(lines, v), 0);
  assert.equal(nextOpen(lines, 0, v), 2);
  assert.equal(nextOpen(lines, 3, v), 0, 'wraps to the first line still open');
  done.add('l0'); done.add('l2'); done.add('l3');
  assert.equal(nextOpen(lines, 3, v), -1);
  assert.equal(firstOpen(lines, v), -1);
  done.delete('l3');
  assert.equal(nextOpen(lines, 3, v), -1, 'never returns the current position');
  assert.equal(leftIn(lines, v), 1);
  assert.equal(step(lines, 0, -1), 0);
  assert.equal(step(lines, 3, 1), 3);
  assert.equal(step(lines, 1, 1), 2);
  assert.equal(nextOpen([], 0, v), -1);
});

test('a confirmation is exactly the Review tab document', () => {
  assert.deepEqual(confirmDoc('reading', AT), { status: 'confirmed', original: 'reading', at: AT });
  assert.deepEqual(Object.keys(confirmDoc('r', AT)), ['status', 'original', 'at']);
});

test('a correction follows the Review tab editor rules', () => {
  assert.deepEqual(correctionDoc('reading', 'changed', AT), { doc: { status: 'corrected', text: 'changed', original: 'reading', at: AT } });
  assert.deepEqual(Object.keys(correctionDoc('a', 'b', AT).doc), ['status', 'text', 'original', 'at']);
  assert.deepEqual(correctionDoc('reading', ' reading \n', AT), { doc: { status: 'confirmed', original: 'reading', at: AT } }, 'unchanged text is a confirmation');
  assert.equal(correctionDoc('a', 'one\n two', AT).doc.text, 'one two', 'newlines fold to one space');
  assert.match(correctionDoc('a', '[[struck: x', AT).error, /Unbalanced/);
  assert.match(correctionDoc('[[quoted passage: x; begins \'y\']]', 'plain', AT).error, /Quotation/);
  assert.match(correctionDoc('plain', '[[quoted passage: z]]', AT).error, /Quotation/);
  assert.ok(balanced('[[ins: a [[? b]]]]'));
  assert.ok(!balanced(']][['));
  assert.ok(isQuoteLine('x', 'quotation'));
  assert.ok(isQuoteLine('[[quoted passage: a]]', 'text'));
  assert.ok(!isQuoteLine('x', 'text'));
});

test('keys: one action per key; a held key never confirms, corrects or undoes', () => {
  assert.equal(keyAction('c', false), 'confirm');
  assert.equal(keyAction('C', false), 'confirm');
  assert.equal(keyAction('c', true), null);
  assert.equal(keyAction('e', false), 'correct');
  assert.equal(keyAction('e', true), null);
  assert.equal(keyAction('u', true), null);
  assert.equal(keyAction('ArrowRight', true), 'next', 'moving may repeat');
  assert.equal(keyAction('ArrowLeft', false), 'prev');
  assert.equal(keyAction('s', false), 'skip');
  assert.equal(keyAction('Escape', false), 'list');
  assert.equal(keyAction('Enter', false), null, 'Enter only saves an open correction');
  assert.equal(keyAction(' ', false), null);
  const all = Object.values(KEYS).flat();
  assert.equal(new Set(all).size, all.length, 'no key does two things');
});

// The Review tab's own writes, read from the page source: the module must build
// the same documents, so a confirmation means the same thing from either tab.
test('studio/index.html: the Review tab writes the documents verify-flow builds', () => {
  assert.ok(HTML.includes("write('reviews', id, { status: 'confirmed', original: l.tx, at: nowISO() });"));
  assert.ok(HTML.includes("else write('reviews', id, { status: 'corrected', text: v, original: l.tx, at: nowISO() });"));
  assert.ok(HTML.includes("if (v.trim() === l.tx.trim()) write('reviews', id, { status: 'confirmed', original: l.tx, at: nowISO() });"));
});

test('studio/index.html: the Verify tab writes one line per action and never in a loop', () => {
  const a = HTML.indexOf('/* ------------------------------------------------------------ verify (docs/verify-flow.md) */');
  const b = HTML.indexOf('/* ------------------------------------------------------------ views + wiring */');
  assert.ok(a > 0 && b > a);
  const block = HTML.slice(a, b);
  const writes = block.match(/write\([^;]*;/g) || [];
  assert.deepEqual(writes, [
    "write('reviews', id, res.doc);",
    "write('reviews', id, VF.confirmDoc(ln.l.tx, nowISO()));",
    "write('reviews', id, null);",
  ]);
  for (const w of writes) {
    const at = block.indexOf(w);
    const fn = block.lastIndexOf('\nfunction ', at);
    const body = block.slice(fn, at);
    assert.ok(!/\bfor\s*\(|\.forEach\(|\.map\(|while\s*\(/.test(body), 'no loop leads to a write: ' + w);
  }
  assert.ok(!/confirmRest|Confirm all/.test(block), 'no bulk confirmation in the Verify tab');
  assert.ok(HTML.includes("try { VF = await import('./verify-flow.mjs'); }"));
  assert.ok(HTML.includes('data-view="verify"'));
});

/* ------------------------------------------------------------ session summary */

test('last session: the run of review times ending at the newest, split by a gap', () => {
  const min = 60 * 1000;
  assert.equal(lastSession([]), null);
  assert.equal(lastSession([NaN]), null);
  assert.deepEqual(lastSession([5 * min]), { start: 5 * min, end: 5 * min });
  // 0 .. 100 min, then a 2-hour gap, then 220, 240, 265 min (gaps 20 and 25 min)
  const t = [0, 100 * min, 220 * min, 240 * min, 265 * min, NaN];
  assert.deepEqual(lastSession(t), { start: 220 * min, end: 265 * min });
  assert.deepEqual(lastSession(t, 200 * min), { start: 0, end: 265 * min });
  assert.equal(SESSION_GAP_MS, 30 * min);
  // a gap of exactly the limit stays in the session
  assert.deepEqual(lastSession([0, SESSION_GAP_MS]), { start: 0, end: SESSION_GAP_MS });
});

test('session summary: counts, completed pieces, nearest, next start; reads only', () => {
  const OLD = '2026-11-01T09:00:00.000Z';
  const T1 = '2026-12-01T12:00:00.000Z', T2 = '2026-12-01T12:20:00.000Z';
  const reading = id => 'r-' + id;
  const docs = {
    a1: { status: 'confirmed', original: 'r-a1', at: OLD },
    a2: { status: 'confirmed', original: 'r-a2', at: T1 },          // completes A
    b1: { status: 'corrected', text: 'x', original: 'r-b1', at: T2 },
    b2: { status: 'confirmed', original: 'old reading', at: T2 },    // stale: not counted, not verified
    c1: { status: 'corrected', original: 'r-c1', at: T2 },           // incomplete: not counted
    d1: { status: 'confirmed', original: 'r-d1', at: OLD },          // D was already complete
    o1: { status: 'confirmed', original: 'r-o1', at: T1 },           // a line outside any piece still counts
  };
  const frozen = JSON.stringify(docs);
  const pieces = [
    { id: 'A', index: 0, lineIds: ['a1', 'a2'] },
    { id: 'B', index: 1, lineIds: ['b1', 'b2', 'b3'] },
    { id: 'C', index: 2, lineIds: ['c1', 'c2'] },
    { id: 'D', index: 3, lineIds: ['d1'] },
    { id: 'E', index: 4, lineIds: ['e1', 'e2', 'e3', 'e4'] },
  ];
  const lineIds = [...pieces.flatMap(p => p.lineIds), 'o1', 'a1'];
  const s = sessionSummary({ lineIds, pieces, review: id => docs[id] || null, reading, nearest: 2 });
  assert.equal(JSON.stringify(docs), frozen, 'nothing is changed');
  assert.equal(s.start, Date.parse(T1));
  assert.equal(s.end, Date.parse(T2));
  assert.equal(s.confirmed, 2);   // a2, o1
  assert.equal(s.corrected, 1);   // b1
  assert.deepEqual(s.completed, [{ id: 'A', index: 0, total: 2 }]);
  // ties keep the Studio's item order, as in nextUp()
  assert.deepEqual(s.nearest, [{ id: 'B', index: 1, left: 2, total: 3 }, { id: 'C', index: 2, left: 2, total: 2 }]);
  assert.deepEqual(s.next, { id: 'B', index: 1, left: 2, total: 3, lineId: 'b2' }, 'b1 is verified; b2 is stale');

  const none = sessionSummary({ lineIds, pieces, review: () => null, reading });
  assert.equal(none, null, 'no review with a time: no summary');
  const all = Object.fromEntries(lineIds.map(id => [id, { status: 'confirmed', original: reading(id), at: T1 }]));
  const fin = sessionSummary({ lineIds, pieces, review: id => all[id], reading });
  assert.equal(fin.next, null);
  assert.deepEqual(fin.nearest, []);
  assert.equal(fin.completed.length, 5);
});

test('studio/index.html: the session summary reads reviews and writes nothing', () => {
  const a = HTML.indexOf('function vfSummary()');
  const b = HTML.indexOf('function renderVerifyList(');
  assert.ok(a > 0 && b > a);
  const block = HTML.slice(a, b);
  assert.ok(block.includes('VF.sessionSummary('));
  assert.ok(!/\bwrite\(/.test(block), 'no write in the summary');
  assert.ok(HTML.includes('renderVerifySummary(root);'));
});
