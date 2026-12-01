// The one uncertainty marking in the Studio and the readiness report (JHW #280).
// Shares tests/fixtures/uncertain-readings.json with tests/test_uncertain_readings.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { scanMarks, uncertainMarks, markProblems, countMarks, correctionDoc } from '../studio/verify-flow.mjs';
import { reviewProgress, format } from '../tools/release_readiness.mjs';

const { cases } = JSON.parse(readFileSync(new URL('./fixtures/uncertain-readings.json', import.meta.url), 'utf8'));

test('the shared cases give the same marks and problem counts as the Python tool', () => {
  for (const c of cases) {
    const r = scanMarks(c.text);
    assert.deepEqual(r.marks.map(m => [m.kind, m.reading]), c.marks, c.text);
    assert.equal(r.problems.length, c.problems, c.text);
  }
});

test('problems never echo the text', () => {
  for (const t of ['[[?secret]]', '[[? secret ]]', '[[?  secret]]', '[[? a [[? secret]]]]', 'open [[? secret']) {
    for (const p of markProblems(t)) assert.ok(!p.includes('secret'), t);
  }
});

test('counts', () => {
  assert.deepEqual(countMarks(['[[?]] [[? a]]', '[[? b]]', 'none']), { illegible: 1, uncertain: 2, total: 3 });
  assert.deepEqual(uncertainMarks(''), []);
  assert.deepEqual(markProblems(undefined), []);
});

test('a correction with a malformed mark is not saved; the one form is', () => {
  assert.match(correctionDoc('a b', 'a [[?b]]', 'T').error, /\[\[\?\]\] for illegible, \[\[\? reading\]\] for uncertain/);
  assert.match(correctionDoc('a b', 'a [?]', 'T').error, /not saved/);
  assert.equal(correctionDoc('a b', 'a [[? b]]', 'T').doc.status, 'corrected');
  assert.equal(correctionDoc('a b', 'a [[?]]', 'T').doc.text, 'a [[?]]');
});

test('the Review tab refuses the same malformed marks', () => {
  const html = readFileSync(new URL('../studio/index.html', import.meta.url), 'utf8');
  assert.ok(html.includes("if (VF && VF.markProblems(v).length) { msg.textContent = 'Write [[?]] for illegible, [[? reading]] for uncertain — not saved'; return; }"));
});

test('readiness: uncertain and illegible readings per piece, in the text the piece reads now', () => {
  const source = {
    review: {
      items: [{ id: 'pA', versions: [{ page: 'x', blocks: [0] }] }],
      pages: [{ id: 'x', blocks: [{ lines: [
        { id: 'l1', tx: 'a [[?]]' }, { id: 'l2', tx: 'b [[? c]]' }, { id: 'l3', tx: '[[? d]] [[?]]' }, { id: 'l4', tx: 'e' },
      ] }] }],
    },
  };
  const db = { reviews: {
    l1: { status: 'corrected', text: 'a settled', original: 'a [[?]]' },  // resolved by the author
    l2: { status: 'confirmed', original: 'b [[? c]]' },                    // confirmed as uncertain: still counts
    l3: { status: 'corrected', text: 'd', original: 'stale' },             // stale: the machine reading counts
  } };
  const p = reviewProgress(source, db, 'pA');
  assert.deepEqual(p, { lines: 4, confirmed: 1, corrected: 1, uncertain: 2, illegible: 1 });
  assert.deepEqual(reviewProgress(source, db, 'none'), { lines: 0, confirmed: 0, corrected: 0, uncertain: 0, illegible: 0 });
  const text = format([{ piece: 'pA', ready: false, first: 'x', pool: null, versions: 1, review: p, blockers: [], warnings: [] }]);
  assert.match(text, /lines 2\/4 reviewed \(1 corrected\)  uncertain 2 illegible 1  versions 1/);
});
