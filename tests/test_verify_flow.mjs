// Logic test for the Studio's Verify tab. No DOM, no browser.
// Part 1 tests studio/verify-flow.mjs (queue order, counts, stepping).
// Part 2 slices the review-doc helper block out of studio/index.html and runs it
// in a vm (same technique as test_mark_posted.mjs), so the documents a
// confirmation or correction writes are the ones the page ships, and checks
// that every review write in the page goes through those helpers.
//
//   node --test tests/test_verify_flow.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { isVerified, unverifiedIds, nextUp, queueTotals, startSession, currentId, step, nextUnverified, sessionLeft } from '../studio/verify-flow.mjs';

const C = { status: 'confirmed', original: 'a', at: 'T' };
const X = { status: 'corrected', text: 'b', original: 'a', at: 'T' };

test('verified means gate (b): confirmed, or corrected with a string text', () => {
  assert.equal(isVerified(C), true);
  assert.equal(isVerified(X), true);
  assert.equal(isVerified({ status: 'corrected', original: 'a' }), false);
  assert.equal(isVerified({ status: 'corrected', text: null }), false);
  assert.equal(isVerified({ status: 'Confirmed' }), false);
  assert.equal(isVerified({}), false);
  assert.equal(isVerified(null), false);
  assert.equal(isVerified(undefined), false);
  assert.equal(isVerified('confirmed'), false);
});

test('unverifiedIds keeps reading order and drops verified lines', () => {
  const docs = { l2: C, l4: X, l5: { status: 'corrected' } };
  assert.deepEqual(unverifiedIds(['l1', 'l2', 'l3', 'l4', 'l5'], id => docs[id]), ['l1', 'l3', 'l5']);
});

test('next up: fewest lines left first, ties in Studio order, finished and empty pieces left out', () => {
  const pieces = [
    { index: 0, id: 'a', total: 10, left: 4 },
    { index: 1, id: 'b', total: 3, left: 0 },
    { index: 2, id: 'c', total: 7, left: 1 },
    { index: 3, id: 'd', total: 0, left: 0 },
    { index: 4, id: 'e', total: 9, left: 4 },
    { index: 5, id: 'f', total: 2, left: 2 },
  ];
  assert.deepEqual(nextUp(pieces).map(p => p.id), ['c', 'f', 'a', 'e']);
  assert.deepEqual(pieces.map(p => p.id), ['a', 'b', 'c', 'd', 'e', 'f'], 'input order is not changed');
  assert.deepEqual(queueTotals(pieces), { lines: 11, open: 4, done: 1 });
});

test('a session walks only the lines unverified when the piece was opened', () => {
  const docs = { l2: C };
  const get = id => docs[id];
  const s = startSession(['l1', 'l2', 'l3', 'l4'], get);
  assert.deepEqual(s.ids, ['l1', 'l3', 'l4']);
  assert.equal(currentId(s), 'l1');
  assert.equal(sessionLeft(s, get), 3);
  // confirming the current line (the page writes it) moves to the next unverified one
  docs.l1 = C;
  s.pos = nextUnverified(s, s.pos, get);
  assert.equal(currentId(s), 'l3');
  assert.equal(sessionLeft(s, get), 2);
  // previous returns to the confirmed line; it stays in the session
  s.pos = step(s, -1);
  assert.equal(currentId(s), 'l1');
  s.pos = step(s, -1);
  assert.equal(s.pos, 0, 'clamped at the start');
  s.pos = step(s, 5);
  assert.equal(currentId(s), 'l4', 'clamped at the end');
});

test('skip leaves the line unverified, moves on, and wraps round to it', () => {
  const docs = {};
  const get = id => docs[id];
  const s = startSession(['l1', 'l2', 'l3'], get);
  s.pos = nextUnverified(s, s.pos, get); // skip l1
  assert.equal(currentId(s), 'l2');
  docs.l2 = C; docs.l3 = X;
  s.pos = nextUnverified(s, s.pos, get);
  assert.equal(currentId(s), 'l1', 'wraps to the skipped line');
  assert.equal(nextUnverified(s, s.pos, get), -1, 'no other line is left');
});

test('a piece with nothing left gives an empty session', () => {
  const s = startSession(['l1'], () => C);
  assert.equal(currentId(s), null);
  assert.equal(step(s, 1), 0);
  assert.equal(nextUnverified(s, 0, () => C), -1);
});

test('the flow module writes nothing: it exports no function that takes a writer', () => {
  const src = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'studio', 'verify-flow.mjs'), 'utf8');
  assert.doesNotMatch(src, /\bwrite\s*\(|collection\s*\(|\.set\s*\(|\.delete\s*\(/);
});

// ---- the review documents the page writes ----
const html = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'studio', 'index.html'), 'utf8');
const begin = '/* review-doc helpers begin */', end = '/* review-doc helpers end */';
const i = html.indexOf(begin), j = html.indexOf(end);
assert.ok(i >= 0 && j > i, 'review-doc helper block markers not found in studio/index.html');
assert.equal(html.indexOf(begin, i + 1), -1, 'helper block appears more than once');
const bal = html.slice(html.indexOf('function balanced(s) {'), html.indexOf('function renderNodes('));
assert.ok(bal.startsWith('function balanced'), 'balanced() not found');
const ctx = vm.createContext({});
vm.runInContext(bal + html.slice(i + begin.length, j) + '\nthis.confirmDoc = confirmDoc; this.editDoc = editDoc;', ctx);
const { confirmDoc, editDoc } = ctx;
const plain = o => JSON.parse(JSON.stringify(o));

test('a confirmation is exactly { status, original, at }', () => {
  assert.deepEqual(plain(confirmDoc('machine', 'T')), { status: 'confirmed', original: 'machine', at: 'T' });
});

test('saving the correction field: changed text is a correction, unchanged text a confirmation', () => {
  assert.deepEqual(plain(editDoc('machine', 'fixed', 'T')), { doc: { status: 'corrected', text: 'fixed', original: 'machine', at: 'T' } });
  assert.deepEqual(plain(editDoc('machine', '  machine \n', 'T')), { doc: { status: 'confirmed', original: 'machine', at: 'T' } });
  assert.deepEqual(plain(editDoc('a b', 'a\nc', 'T')).doc.text, 'a c', 'newlines collapse to one space');
});

test('saving refuses unbalanced markup and added or removed quotation placeholders', () => {
  assert.match(editDoc('m', 'x [[struck: y', 'T').err, /Unbalanced/);
  assert.match(editDoc('m', '[[quoted passage: x]]', 'T').err, /Quotation/);
  assert.match(editDoc('[[quoted passage: x]]', 'plain', 'T').err, /Quotation/);
  assert.equal(editDoc('m', 'x [[struck: y]]', 'T').doc.status, 'corrected');
});

test('every review write in the page goes through the helpers or is an undo', () => {
  const writes = html.match(/write\('reviews',[^;]*;/g) || [];
  assert.ok(writes.length >= 6, 'expected the Review and Verify write sites');
  for (const w of writes) assert.match(w, /^write\('reviews', id, (confirmDoc\(|res\.doc\)|null\))/, w);
});

test('the Verify tab confirms one line per keypress and ignores held keys', () => {
  const vk = html.slice(html.indexOf('function verifyKey(e) {'), html.indexOf('/* ------------------------------------------------------------ viewer */'));
  assert.match(vk, /if \(!VF \|\| e\.repeat\) return;/);
  const vc = html.slice(html.indexOf('function vfConfirm() {'), html.indexOf('function vfEdit() {'));
  assert.equal((vc.match(/write\(/g) || []).length, 1, 'one write per confirmation');
  assert.doesNotMatch(vc, /for\s*\(|forEach|\.map\(/, 'no loop in the Verify confirmation');
  assert.match(vc, /if \(rv\(id\)\) return;/, 'an existing review document is never overwritten');
});
