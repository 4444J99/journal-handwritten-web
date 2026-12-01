// Logic test for the reader fold-in model and the source-reveal gate.
// No DOM, no browser: foldInModel is pure data, sourceRevealAllowed is an
// exact-value check on the pool string.
//
//   node --test tests/test_reader_cut_up.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { foldInModel, erasureMasks, boxInCrop } from '../site/reader-features.js';
import { sourceRevealAllowed } from '../site/reader-packages.js';

// One page, two blocks of three lines: pg1-0-* and pg1-1-*.
const PAGES = { pg1: { B: [{ L: ['a', 'b', 'c'] }, { L: ['d', 'e', 'f'] }] } };
const PIECES = [{ id: 'p001', V: [
  { id: 'p001-0', P: [['pg1', [0, 1]]] },
  { id: 'p001-1', method: 'cut-up', P: [['pg1', [0]]],
    src: [{ piece: 'p002', line: 'pg2-0-0' }, null, null] },
  { id: 'p001-2', method: 'erasure', sourceVersion: 'p001-0', P: [['pg1', [0]]],
    src: [null, null, null] },
] }];

test('source reveal allows exactly series and nothing else', () => {
  assert.equal(sourceRevealAllowed('series'), true);
  for (const pool of ['reserve', 'archive', 'unsorted', 'unknown', 'Series', ' series', '', null, undefined])
    assert.equal(sourceRevealAllowed(pool), false, JSON.stringify(pool));
});

test('fold-in model lists kept lines with their source', () => {
  const model = foldInModel(PIECES[0].V[1], { pieces: PIECES, pages: PAGES }, pid => pid === 'p002' ? 'series' : 'unknown');
  assert.equal(model.versionId, 'p001-1');
  assert.equal(model.method, 'cut-up');
  assert.deepEqual(model.dropped, []);
  assert.equal(model.lines.length, 3);
  assert.deepEqual(model.lines[0].src, { piece: 'p002', line: 'pg2-0-0' });
  assert.equal(model.lines[0].revealed, true);
  assert.equal(model.lines[0].withheld, false);
  assert.equal(model.lines[0].id, 'pg1-0-0');
  assert.equal(model.lines[1].src, null);
  assert.equal(model.lines[1].revealed, false);
  assert.equal(model.lines[1].withheld, false);
});

test('a non-Series source is withheld, never surfaced', () => {
  const model = foldInModel(PIECES[0].V[1], { pieces: PIECES, pages: PAGES }, () => 'reserve');
  assert.equal(model.lines[0].revealed, false);
  assert.equal(model.lines[0].withheld, true);
  // The src entry is still in the model (the studio needs it); only the
  // rendering withholds it. The public build gate refuses such a version
  // outright, so a withheld entry here means a stale or corrupt file.
  assert.deepEqual(model.lines[0].src, { piece: 'p002', line: 'pg2-0-0' });
});

test('erasure lists the source version lines it dropped', () => {
  const model = foldInModel(PIECES[0].V[2], { pieces: PIECES, pages: PAGES }, () => 'series');
  assert.equal(model.method, 'erasure');
  assert.deepEqual(model.dropped.map(l => l.id), ['pg1-1-0', 'pg1-1-1', 'pg1-1-2']);
  assert.equal(model.lines.length, 3);
});

test('erasure without a recorded source version lists no dropped lines', () => {
  const version = { id: 'p001-2', method: 'erasure', P: [['pg1', [0]]], src: [null, null, null] };
  const model = foldInModel(version, { pieces: PIECES, pages: PAGES }, () => 'series');
  assert.deepEqual(model.dropped, []);
});

test('unknown method throws', () => {
  assert.throws(() => foldInModel({ id: 'v', method: 'remix', P: [] }, { pieces: [], pages: {} }), /unknown version method/);
});

// Erasure masks on the scan (journal-handwritten-web #416). The page's box map
// uses the reader's geometry entries [block, line, x0, y0, x1, y1].
const BOXED = { pg1: { ...PAGES.pg1, box: {
  '0-0': [0, 0, .1, .10, .9, .15], '0-1': [0, 1, .1, .20, .9, .25], '0-2': [0, 2, .1, .30, .9, .35],
  '1-0': [1, 0, .1, .50, .9, .55], '1-1': [1, 1, .1, .60, .9, .65], '1-2': [1, 2, .1, .70, .9, .75] } } };

test('erasure masks cover exactly the dropped lines, with their boxes', () => {
  const masks = erasureMasks(PIECES[0].V[2], { pieces: PIECES, pages: BOXED });
  assert.deepEqual(masks.map(m => m.id), ['pg1-1-0', 'pg1-1-1', 'pg1-1-2']);
  assert.deepEqual(masks.map(m => m.key), ['1-0', '1-1', '1-2']);
  assert.deepEqual(masks[0].box, [.1, .50, .9, .55]);
  for (const m of masks) assert.equal(m.page, 'pg1');
  assert.ok(!masks.some(m => m.block === 0), 'no kept line is masked');
});

test('original and cut-up versions have no masks', () => {
  assert.deepEqual(erasureMasks(PIECES[0].V[0], { pieces: PIECES, pages: BOXED }), []);
  assert.deepEqual(erasureMasks(PIECES[0].V[1], { pieces: PIECES, pages: BOXED }), []);
  assert.deepEqual(erasureMasks(null), []);
});

test('a dropped line without a usable box gets no mask', () => {
  const pages = { pg1: { ...BOXED.pg1, box: { ...BOXED.pg1.box, '1-1': undefined, '1-2': [1, 2, .9, .7, .1, .75] } } };
  assert.deepEqual(erasureMasks(PIECES[0].V[2], { pieces: PIECES, pages }).map(m => m.id), ['pg1-1-0']);
});

test('boxInCrop places a page box inside a drawn crop', () => {
  assert.deepEqual(boxInCrop([0, 0, 1, 1], [0, 0, 1, 1], 200, 100), [-100, -50, 200, 100]);
  const [x, y, w, h] = boxInCrop([.25, .5, .75, .6], [0, .4, 1, .8], 400, 200);
  assert.equal(x, -100); assert.ok(Math.abs(y - (-50)) < 1e-9); assert.equal(w, 200); assert.ok(Math.abs(h - 50) < 1e-9);
});
