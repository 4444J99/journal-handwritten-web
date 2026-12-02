// Logic test for the Cut tab cut-up helpers. No DOM, no browser.
// It slices the real helper block out of studio/index.html and runs it in a vm,
// so the test exercises the code the page ships, not a copy.
//
//   node --test tests/test_cut_up.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', 'studio', 'index.html'), 'utf8');
const begin = '/* cut-up helpers begin */';
const end = '/* cut-up helpers end */';
const i = html.indexOf(begin), j = html.indexOf(end);
assert.ok(i >= 0 && j > i, 'helper block markers not found in studio/index.html');
assert.equal(html.indexOf(begin, i + 1), -1, 'helper block appears more than once');

const ctx = vm.createContext({ URL });
vm.runInContext(html.slice(i + begin.length, j) + '\nthis.CUT_UP_METHODS = CUT_UP_METHODS; this.CUT_UP_WITHHELD_POOLS = CUT_UP_WITHHELD_POOLS; this.cutUpMethod = cutUpMethod; this.cutUpValidate = cutUpValidate; this.cutUpReserveSources = cutUpReserveSources; this.cutUpRecord = cutUpRecord; this.cutUpWarningText = cutUpWarningText; this.cutUpBadVersions = cutUpBadVersions; this.cutUpShuffle = cutUpShuffle; this.cutUpReplayOrder = cutUpReplayOrder; this.cutUpOrderMode = cutUpOrderMode; this.cutUpOrder = cutUpOrder; this.cutUpSources = cutUpSources; this.cutUpErasureMasks = cutUpErasureMasks;', ctx);
const { CUT_UP_METHODS, CUT_UP_WITHHELD_POOLS, cutUpMethod, cutUpValidate, cutUpReserveSources, cutUpRecord, cutUpWarningText, cutUpBadVersions, cutUpShuffle, cutUpReplayOrder, cutUpOrderMode, cutUpOrder, cutUpSources, cutUpErasureMasks } = ctx;
// vm arrays come from another realm; compare as plain JSON.
const plain = x => JSON.parse(JSON.stringify(x));

// Pages for the length check: one block of three lines each.
const PAGES = { pg2: { B: [{ L: ['a', 'b', 'c'] }] }, pg3: { B: [{ L: ['a', 'b', 'c'] }] } };
const version = (src, method = 'cut-up') => ({ id: 'p001-1', P: [['pg2', [0]]], method, src });

test('method defaults to original and unknown methods throw', () => {
  assert.equal(cutUpMethod({ id: 'v' }), 'original');
  assert.deepEqual([...CUT_UP_METHODS], ['original', 'cut-up', 'erasure']);
  assert.throws(() => cutUpMethod({ id: 'v', method: 'remix' }), /unknown version method/);
});

test('validate rejects src on original, bad entries, and wrong lengths', () => {
  assert.throws(() => cutUpValidate(version([null, null, null], 'original')), /carries src provenance/);
  assert.throws(() => cutUpValidate(version('nope')), /not a list/);
  assert.throws(() => cutUpValidate(version([{ piece: 'p006' }, null, null])), /bad src entry/);
  assert.throws(() => cutUpValidate(version([null, null]), PAGES), /2 entries for 3 lines/);
  assert.equal(cutUpValidate(version([null, null, null]), PAGES), 'cut-up');
});

test('reserve sources flags every non-Series pool', () => {
  const poolOf = pid => ({ p006: 'reserve', p004: 'archive', p007: 'unsorted', p008: 'unknown' }[pid] || 'series');
  const v = { id: 'p001-1', P: [['pg2', [0]], ['pg3', [0]]], method: 'cut-up',
    src: [{ piece: 'p006', line: 'diary54-0-0' }, { piece: 'p004', line: 'pg1-2-0' },
          { piece: 'p007', line: 'pg5-0-0' }, { piece: 'p008', line: 'pg5-1-0' },
          { piece: 'p003', line: 'pg3-0-0' }, null] };
  assert.deepEqual([...cutUpReserveSources(v, poolOf, PAGES).map(b => b.pool)],
    ['reserve', 'archive', 'unsorted', 'unknown']);
  // The pool definition is #65's: all four non-Series pools are withheld.
  assert.deepEqual([...CUT_UP_WITHHELD_POOLS], ['reserve', 'archive', 'unsorted', 'unknown']);
});

test('series sources and own lines pass', () => {
  // Length checks, not deepEqual: vm-realm arrays carry a different Array
  // prototype, and strict deepEqual rejects them (same reason the
  // mark-posted test spreads its results into this realm first).
  assert.equal(cutUpReserveSources(version([{ piece: 'p003', line: 'pg3-0-0' }, null, null]), () => 'series', PAGES).length, 0);
  assert.equal(cutUpReserveSources({ id: 'v' }, () => 'reserve').length, 0);
});

test('record requires parallel src and carries method and source version', () => {
  assert.throws(() => cutUpRecord('p001', ['a'], [null, null]), /must parallel/);
  const rec = cutUpRecord('p001', ['pg2-0-0'], [null], '2026-11-25T00:00:00Z', { method: 'erasure', sourceVersion: 'p001-0' });
  assert.equal(rec.method, 'erasure');
  assert.equal(rec.sourceVersion, 'p001-0');
  assert.equal(cutUpRecord('p001', ['pg2-0-0'], [null]).method, 'cut-up');
});

test('warning names the piece, line, and pool', () => {
  const text = cutUpWarningText('p001', [{ src: { piece: 'p006', line: 'diary54-0-0' }, pool: 'reserve' }]);
  assert.match(text, /p006 line diary54-0-0 \(pool is reserve\)/);
  assert.match(text, /Mark posted is refused/);
});

test('release warning trigger: a Series piece reusing a Reserve line', () => {
  // Synthetic versions-collection docs, as the Cut tab saves them: a
  // cut-up of p001 reusing a Reserve line, an erasure of p001 with only
  // Series sources, a cut-up of another piece, and an original version.
  // The trigger fires exactly on the Reserve reuse — that is the warning
  // firing in the Release tab (calDetail shows it and disables Mark
  // posted while the returned list is non-empty).
  const poolOf = pid => ({ p006: 'reserve', p003: 'series' }[pid] || 'unsorted');
  const versions = [
    { pieceId: 'p001', method: 'cut-up', lines: ['pg2-0-0'], src: [{ piece: 'p006', line: 'diary54-0-0' }] },
    { pieceId: 'p001', method: 'erasure', lines: ['pg2-0-1'], src: [{ piece: 'p003', line: 'pg3-0-0' }] },
    { pieceId: 'p002', method: 'cut-up', lines: ['pg2-1-0'], src: [{ piece: 'p006', line: 'diary54-0-0' }] },
    { pieceId: 'p001', method: 'original', lines: ['pg2-0-2'], src: undefined },
  ];
  const bad = cutUpBadVersions(versions, poolOf, 'p001');
  assert.equal(bad.length, 1);
  assert.equal(bad[0].src.piece, 'p006');
  assert.equal(bad[0].pool, 'reserve');
  assert.equal(cutUpBadVersions(versions, () => 'series', 'p001').length, 0);
  assert.equal(cutUpBadVersions(versions, poolOf, 'p002').length, 1);
});

// F13: the Cut tab's sourceVersion must be the piece's TOP version (V[top]),
// not the last entry of V (the newest), which differs for 7 of 126 pieces.
function loadCutTopVersionId(map) {
  const a = html.indexOf('let CUT_VERSIONS = null;'), b = html.indexOf('function renderCut()');
  assert.ok(a >= 0 && b > a, 'cutTopVersionId block not found in studio/index.html');
  const c = vm.createContext({ fetch: async () => ({ json: async () => map }) });
  vm.runInContext(html.slice(a, b) + '\nthis.cutTopVersionId = cutTopVersionId;', c);
  return c.cutTopVersionId;
}

test('cutTopVersionId names V[top], not the last V entry', async () => {
  const map = { pieces: [
    { id: 'p001', top: 0, V: [{ id: 'p001-top' }, { id: 'p001-newest' }] },
    { id: 'p002', top: 1, V: [{ id: 'a' }, { id: 'p002-top' }, { id: 'p002-newest' }] },
    { id: 'p003', top: 0, V: [{ id: 'p003-only' }] },
    { id: 'p004', V: [{ id: 'x' }, { id: 'y' }] },
    { id: 'p005', top: 9, V: [{ id: 'x' }] },
  ] };
  const f = loadCutTopVersionId(map);
  assert.equal(await f('p001'), 'p001-top');
  assert.equal(await f('p002'), 'p002-top');
  assert.equal(await f('p003'), 'p003-only');
  assert.equal(await f('p004'), null, 'no top field: name nothing rather than guess');
  assert.equal(await f('p005'), null, 'top out of range');
  assert.equal(await f('p999'), null);
});

test('save snapshots method and order before awaiting the version lookup', async () => {
  // Runs the real saveCut() with its collaborators stubbed. The version
  // lookup is held open while the author switches method and moves a line;
  // the record written must still describe the cut as it stood at save time.
  const start = html.indexOf('async function saveCut()');
  const end = html.indexOf('/* ------------------------------------------------------------ release */', start);
  assert.ok(start >= 0 && end > start, 'saveCut not found in studio/index.html');
  let release;
  const lookup = new Promise(r => { release = r; });
  const calls = [];
  const c = vm.createContext({
    Date, Math, Map,
    CUT: { pieceId: 'p001', method: 'cut-up', order: ['a', 'x', 'b'], struck: new Set(), source: ['a', 'b'],
           steps: [{ op: 'draw', line: 'x' }, { op: 'move', line: 'x', to: 1 }], msg: '' },
    S: { items: [{ id: 'p001', g: 0 }] },
    canWrite: () => true,
    cutLineOwners: () => new Map([['a', 'p001'], ['b', 'p001'], ['x', 'p002']]),
    cutUpSources: (kept, pid, ownerOf, method) => kept.map(id => ownerOf(id) === pid ? null : { piece: ownerOf(id), line: id }),
    cutTopVersionId: () => lookup,
    cutUpRecord: (pid, kept, src, at, opts) => ({ pid, kept, src, opts: JSON.parse(JSON.stringify(opts)) }),
    cutUpOrderMode: steps => steps.length + ' steps',
    nowISO: () => 't',
    write: (kind, id, rec) => calls.push(rec),
    renderCut: () => {},
  });
  vm.runInContext(html.slice(start, end) + '\nthis.saveCut = saveCut;', c);
  const saving = c.saveCut();
  c.CUT.method = 'erasure';
  c.CUT.source.push('late');
  c.CUT.steps[1].to = 0;
  c.CUT.steps.push({ op: 'move', line: 'a', to: 2 });
  c.CUT.order.push('late');
  release('p001-top');
  await saving;
  assert.equal(calls.length, 1);
  const rec = calls[0];
  assert.equal(rec.opts.method, 'cut-up');
  assert.equal(rec.opts.sourceVersion, 'p001-top');
  assert.deepEqual(rec.opts.order, { source: ['a', 'b'], steps: [{ op: 'draw', line: 'x' }, { op: 'move', line: 'x', to: 1 }] });
  assert.match(c.CUT.msg, /^Saved cut-up version with 3 lines \(0 struck, 1 drawn from other pieces; order 2 steps\)\.$/);
});

test('cross-piece sources: own lines null, drawn lines named, erasure refuses drawn lines', () => {
  const owners = { 'pg2-0-0': 'p001', 'pg2-0-1': 'p001', 'pg3-0-0': 'p003' };
  const ownerOf = id => owners[id];
  const src = cutUpSources(['pg2-0-0', 'pg3-0-0', 'pg2-0-1'], 'p001', ownerOf, 'cut-up');
  assert.equal(JSON.stringify(src), JSON.stringify([null, { piece: 'p003', line: 'pg3-0-0' }, null]));
  assert.throws(() => cutUpSources(['zz-0-0'], 'p001', ownerOf, 'cut-up'), /no known piece/);
  assert.throws(() => cutUpSources(['pg2-0-0', 'pg3-0-0'], 'p001', ownerOf, 'erasure'), /erasure keeps only/);
  assert.equal(JSON.stringify(cutUpSources(['pg2-0-1'], 'p001', ownerOf, 'erasure')), '[null]');
});

test('a drawn-in line from a reserve piece fires the release warning trigger', () => {
  const owners = { 'pg2-0-0': 'p001', 'diary54-0-0': 'p006' };
  const lines = ['pg2-0-0', 'diary54-0-0'];
  const rec = cutUpRecord('p001', lines, cutUpSources(lines, 'p001', id => owners[id], 'cut-up'), '2026-12-01T00:00:00Z');
  const poolOf = pid => (pid === 'p006' ? 'reserve' : 'series');
  const bad = cutUpBadVersions([{ id: 'cut-x', ...rec }], poolOf, 'p001');
  assert.equal(bad.length, 1);
  assert.equal(bad[0].src.piece, 'p006');
  assert.equal(cutUpBadVersions([{ id: 'cut-x', ...rec }], () => 'series', 'p001').length, 0);
});

// #54: chance versus rule is the author's call per poem; the record says which
// was used. These vectors are pinned in tests/test_cut_up.py too, so the
// studio's Shuffle and tools/cut_up.py stay one generator.
const SRC = ['pg2-0-0', 'pg2-0-1', 'pg2-0-2'];

test('seeded shuffle matches the shared vectors and rejects bad seeds', () => {
  const ten = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];
  assert.deepEqual(plain(cutUpShuffle(ten, 17)), [2, 5, 7, 9, 3, 0, 8, 4, 1, 6]);
  assert.deepEqual(plain(cutUpShuffle(ten, 4294967295)), [3, 0, 9, 4, 2, 7, 6, 5, 1, 8]);
  assert.deepEqual(plain(cutUpShuffle(['a', 'b', 'c'], 0)), ['b', 'c', 'a']);
  assert.deepEqual(ten, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], 'input is not mutated');
  for (const seed of [-1, 2 ** 32, 1.5, '17', null]) assert.throws(() => cutUpShuffle([1, 2], seed), /seed/);
});

test('order mode names chance, hand, both or neither', () => {
  assert.equal(cutUpOrderMode([]), 'as-written');
  assert.equal(cutUpOrderMode([{ op: 'shuffle', seed: 1 }]), 'chance');
  assert.equal(cutUpOrderMode([{ op: 'move', from: 0, to: 1 }]), 'hand');
  assert.equal(cutUpOrderMode([{ op: 'shuffle', seed: 1 }, { op: 'move', from: 0, to: 1 }]), 'mixed');
});

test('replay applies moves and refuses bad steps', () => {
  assert.deepEqual(plain(cutUpReplayOrder(SRC, [{ op: 'move', from: 2, to: 0 }])), ['pg2-0-2', 'pg2-0-0', 'pg2-0-1']);
  for (const bad of [{ op: 'move', from: 3, to: 0 }, { op: 'move', from: 0 }, { op: 'shuffle' }, { op: 'shuffle', seed: 1, x: 2 }, { op: 'remix' }, 'shuffle'])
    assert.throws(() => cutUpReplayOrder(SRC, [bad]), /order step|seed/);
});

test('record carries a replayable order, struck lines dropped, and refuses a mismatch', () => {
  const steps = [{ op: 'shuffle', seed: 0 }, { op: 'move', from: 0, to: 2 }];
  const kept = plain(cutUpReplayOrder(SRC, steps)).filter(x => x !== 'pg2-0-1');
  const rec = cutUpRecord('p001', kept, kept.map(() => null), '2026-12-01T00:00:00Z', { order: { source: SRC, steps } });
  assert.deepEqual(plain(rec.order), { mode: 'mixed', source: SRC, steps });
  assert.equal(cutUpRecord('p001', ['pg2-0-0'], [null]).order, undefined);
  assert.throws(() => cutUpOrder(SRC, [], ['pg2-0-1', 'pg2-0-0']), /do not replay/);
  assert.throws(() => cutUpRecord('p001', ['pg2-0-1', 'pg2-0-0'], [null, null], null, { order: { source: SRC, steps: [] } }), /do not replay/);
});

test('a drawn-in line replays as a draw step and a removal as a remove step', () => {
  const steps = [{ op: 'draw', line: 'pg3-0-0' }, { op: 'move', from: 3, to: 0 }, { op: 'draw', line: 'pg3-0-1' }, { op: 'remove', at: 4 }];
  assert.deepEqual(plain(cutUpReplayOrder(SRC, steps)), ['pg3-0-0', 'pg2-0-0', 'pg2-0-1', 'pg2-0-2']);
  assert.equal(cutUpOrderMode(steps), 'hand');
  assert.equal(cutUpOrderMode([{ op: 'draw', line: 'pg3-0-0' }]), 'as-written');
  const kept = ['pg3-0-0', 'pg2-0-0', 'pg2-0-2'];
  const owners = { 'pg3-0-0': 'p003' };
  const rec = cutUpRecord('p001', kept, cutUpSources(kept, 'p001', id => owners[id] || 'p001', 'cut-up'), null, { order: { source: SRC, steps } });
  assert.equal(rec.order.mode, 'hand');
  assert.equal(rec.src[0].piece, 'p003');
  for (const bad of [{ op: 'draw', line: 'pg2-0-0' }, { op: 'draw', line: '' }, { op: 'draw' }, { op: 'remove', at: 3 }, { op: 'remove', at: -1 }])
    assert.throws(() => cutUpReplayOrder(SRC, [bad]), /order step/);
});

// Erasure preview masks (journal-handwritten-web #416): the Cut tab covers
// exactly the struck lines on their page, as the reader does for the saved erasure.
test('erasure preview masks only struck lines, per page, with their boxes', () => {
  const at = { 'pg2-0-0': { page: 'pg2', box: [.1, .1, .9, .15] }, 'pg2-0-1': { page: 'pg2', box: [.1, .2, .9, .25] },
    'pg2-0-2': { page: 'pg2', box: [.1, .3, .9, .35] }, 'pg3-0-0': { page: 'pg3', box: [.1, .1, .9, .15] }, 'pg3-0-1': { page: 'pg3', box: null } };
  const order = ['pg2-0-2', 'pg2-0-0', 'pg2-0-1', 'pg3-0-0', 'pg3-0-1'];
  const out = plain(cutUpErasureMasks(order, new Set(['pg2-0-0', 'pg2-0-2', 'pg3-0-1']), id => at[id] || null));
  assert.deepEqual(out.map(p => p.page), ['pg2', 'pg3']);
  assert.deepEqual(out[0].masks.map(m => m.id), ['pg2-0-2', 'pg2-0-0']);
  assert.deepEqual(out[0].masks[1].box, [.1, .1, .9, .15]);
  assert.deepEqual(out[1].masks, [], 'a struck line with no box gets no mask; kept lines never do');
  assert.deepEqual(plain(cutUpErasureMasks(order, [], id => at[id] || null)).map(p => p.masks.length), [0, 0]);
  assert.deepEqual(plain(cutUpErasureMasks(['missing'], ['missing'], () => null)), []);
});
