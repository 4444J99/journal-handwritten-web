// Cite (journal-handwritten-web #394): site/cite-layer.mjs. Invented fixtures only
// (no poem text): the formats byte for byte, refusal of anything not released,
// coordinates for a line and a sub-word span, open and conflicting date ranges,
// the copy fallbacks, and the coordinate grammar held to site/reader-coords.js.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  FORMAT, FORMAT_VERSION, FORMATS, validateCite, isReleased, citation, normalizeAddress,
  dateText, isoDate, localDay, copyText, stateOf,
} from '../site/cite-layer.mjs';
import * as C from '../site/reader-coords.js';

const version = (piece, id, vf, lo, hi) =>
  ({versionId: id, vf, address: `/#piece/${piece}/${id}`, earliest: lo, latest: hi, state: stateOf(lo, hi)});
const doc = (pieces, extra = {}) => ({
  _doc: 'fixture', format: FORMAT, formatVersion: FORMAT_VERSION, generator: 'fixture',
  credit: 'A. Fixture', site: 'versforms', base: 'https://example.test', pieces, ...extra,
});
const FIX = doc([
  {pieceId: 'p001', vf: 'vf-p001', versions: [
    version('p001', 'p001-pg1-0', 'vf-p001.1', '2014-01-01', '2015-12-31'),
    version('p001', 'p001-pg2-0', 'vf-p001.2', '2014-06-14', '2014-06-14'),
  ]},
  {pieceId: 'p003', vf: 'vf-p003', versions: [
    version('p003', 'p003-0', null, null, '2016-03-01'),
    version('p003', 'p003-1', 'vf-p003.2', '2014-02-01', null),
    version('p003', 'p003-2', 'vf-p003.3', null, null),
  ]},
]);
const record = () => validateCite(FIX).record;
const ACC = '2026-12-01';

test('reads the record and drops what is malformed', () => {
  const {record: r, errors} = validateCite(FIX);
  assert.deepEqual(errors, []);
  assert.deepEqual([...r.pieces.keys()], ['p001', 'p003']);
  assert.deepEqual(validateCite(null), {record: null, errors: ['not a citation file']});
  assert.equal(validateCite({...FIX, formatVersion: 2}).record, null);
  assert.deepEqual(validateCite({...FIX, credit: ' '}).errors, ['header: credit']);
  assert.deepEqual(validateCite({...FIX, base: 'https://example.test/'}).errors, ['header: base']);
  const bad = doc([
    FIX.pieces[0], FIX.pieces[0],
    {pieceId: 'p004', vf: 'vf-p004', versions: [{...version('p004', 'p004-0', null, '2015-01-01', '2014-01-01'), state: 'range'}]},
    {pieceId: 'p005', vf: 'vf-p005', versions: [{...version('p005', 'p005-0', null, null, null), address: '/#piece/p001/p005-0'}]},
    {pieceId: 'p006', vf: 'vf-p006', versions: [version('p006', 'p006-0', null, '2014-02-30', null)]},
    {pieceId: 'p007', vf: 'vf-p007', versions: []},
    'nope',
  ]);
  const out = validateCite(bad);
  assert.deepEqual([...out.record.pieces.keys()], ['p001']);
  assert.deepEqual(out.errors, ['p001: duplicate piece', 'p004: p004-0 state', 'p005: p005-0 address',
    'p006: p006-0 earliest', 'p007: shape', '#6: shape']);
});

test('prose and BibLaTeX, byte for byte, for a version', () => {
  const c = citation(record(), {pieceId: 'p001', versionId: 'p001-pg1-0', address: null, accessed: ACC});
  assert.equal(c.ok, true);
  assert.equal(c.prose, 'A. Fixture. vf-p001, version vf-p001.1. Date of writing: 2014-01-01 to 2015-12-31. '
    + 'versforms. https://example.test/#piece/p001/p001-pg1-0. Accessed 2026-12-01.');
  assert.equal(c.biblatex, [
    '@online{vf-p001.1,',
    '  author = {A. Fixture},',
    '  title = {vf-p001},',
    '  version = {vf-p001.1},',
    '  date = {2014-01-01/2015-12-31},',
    '  organization = {versforms},',
    '  url = {https://example.test/#piece/p001/p001-pg1-0},',
    '  urldate = {2026-12-01},',
    '}', ''].join('\n'));
  assert.equal(c.coordinate, null);
  assert.deepEqual(FORMATS.map(([k]) => typeof c[k]), ['string', 'string']);
});

test('a selected line and a sub-word span carry their coordinate', () => {
  const r = record();
  const line = citation(r, {pieceId: 'p001', versionId: 'p001-pg2-0', address: 'L03', accessed: ACC});
  assert.equal(line.prose, 'A. Fixture. vf-p001, version vf-p001.2. Date of writing: 2014-06-14. versforms. '
    + 'https://example.test/#piece/p001/p001-pg2-0/L03 (coordinate L03). Accessed 2026-12-01.');
  assert.ok(line.biblatex.startsWith('@online{vf-p001.2:L03,\n'));
  assert.ok(line.biblatex.includes('  date = {2014-06-14},\n'));
  assert.ok(line.biblatex.includes('  url = {https://example.test/#piece/p001/p001-pg2-0/L03},\n'));
  assert.ok(line.biblatex.endsWith('  addendum = {Coordinate L03},\n}\n'));
  const span = citation(r, {pieceId: 'p001', versionId: 'p001-pg2-0', address: 'P01.S02.L03.W04.C02', accessed: ACC});
  assert.equal(span.coordinate, 'P01.S02.L03.W04.C02');
  assert.ok(span.prose.includes('/#piece/p001/p001-pg2-0/P01.S02.L03.W04.C02 (coordinate P01.S02.L03.W04.C02).'));
  assert.ok(span.biblatex.includes('  addendum = {Coordinate P01.S02.L03.W04.C02},\n'));
  const punct = citation(r, {pieceId: 'p001', versionId: 'p001-pg2-0', address: 'P01.S02.L03.W04.p1', accessed: ACC});
  assert.equal(punct.coordinate, 'P01.S02.L03.W04.p1');
  const part = citation(r, {pieceId: 'p001', versionId: 'p001-pg2-0', address: 'part:seg-a_1:2', accessed: ACC});
  assert.ok(part.biblatex.includes('  addendum = {Coordinate part:seg-a\\_1:2},\n'));
  assert.equal(citation(r, {pieceId: 'p001', versionId: 'p001-pg2-0', address: 'L3', accessed: ACC}).reason, 'not a coordinate');
  assert.equal(citation(r, {pieceId: 'p001', versionId: 'p001-pg2-0', address: 'P01.S02.L03.W04.C00', accessed: ACC}).reason, 'not a coordinate');
});

test('refuses unreleased pieces and versions, and a missing access date', () => {
  const r = record();
  for (const [pieceId, versionId] of [['p002', 'p002-0'], ['p001', 'p001-pg9-0'], ['p003', 'p001-pg1-0'], [undefined, undefined]]) {
    assert.deepEqual(citation(r, {pieceId, versionId, address: null, accessed: ACC}), {ok: false, reason: 'not released'});
    assert.equal(isReleased(r, pieceId, versionId), false);
  }
  // A record that lists nothing, or no record at all (the source tree has no data/cite.json).
  assert.equal(citation(validateCite(doc([])).record, {pieceId: 'p001', versionId: 'p001-pg1-0', accessed: ACC}).reason, 'not released');
  assert.equal(citation(null, {pieceId: 'p001', versionId: 'p001-pg1-0', accessed: ACC}).reason, 'not released');
  // A piece dropped as malformed is refused as an unreleased one is.
  const broken = doc([{...FIX.pieces[0], vf: 'p001'}]);
  assert.equal(citation(validateCite(broken).record, {pieceId: 'p001', versionId: 'p001-pg1-0', accessed: ACC}).reason, 'not released');
  for (const accessed of [undefined, '2026-13-01', '2026-02-30', '1 Dec 2026']) {
    assert.equal(citation(r, {pieceId: 'p001', versionId: 'p001-pg1-0', accessed}).reason, 'no access date');
  }
  assert.equal(isReleased(r, 'p001', 'p001-pg1-0'), true);
  assert.equal(isReleased(r, 'p001'), true);
});

test('open and conflicting ranges are shown as they are, never filled in', () => {
  const r = record();
  const v = id => r.pieces.get('p003').versions.find(x => x.versionId === id);
  assert.equal(dateText(v('p003-0')), 'open to 2016-03-01');
  assert.equal(isoDate(v('p003-0')), '../2016-03-01');
  assert.equal(dateText(v('p003-1')), '2014-02-01 to open');
  assert.equal(isoDate(v('p003-1')), '2014-02-01/..');
  assert.equal(dateText(v('p003-2')), 'open');
  assert.equal(isoDate(v('p003-2')), null);
  const conflict = {earliest: '2016-01-01', latest: '2014-01-01'};
  assert.equal(dateText(conflict), '2016-01-01 to 2014-01-01 (conflict)');
  assert.equal(isoDate(conflict), null);
  // No version identifier in the registry: the version is cited by its reader id.
  const c0 = citation(r, {pieceId: 'p003', versionId: 'p003-0', accessed: ACC});
  assert.ok(c0.prose.startsWith('A. Fixture. vf-p003, version p003-0. Date of writing: open to 2016-03-01. '));
  assert.ok(c0.biblatex.startsWith('@online{p003-0,\n'));
  // Both ends open: no date field; the note says so.
  const c2 = citation(r, {pieceId: 'p003', versionId: 'p003-2', accessed: ACC});
  assert.ok(!c2.biblatex.includes('  date = '));
  assert.ok(c2.biblatex.includes('  note = {Date of writing: open},\n'));
  assert.ok(c2.prose.includes('Date of writing: open.'));
});

test('the same input gives the same bytes; TeX characters in the credit are escaped', () => {
  const a = citation(record(), {pieceId: 'p001', versionId: 'p001-pg1-0', address: 'L01', accessed: ACC});
  const b = citation(validateCite(JSON.parse(JSON.stringify(FIX))).record, {pieceId: 'p001', versionId: 'p001-pg1-0', address: 'L01', accessed: ACC});
  assert.deepEqual(a, b);
  const odd = validateCite({...FIX, credit: 'A & B_{x}% #1 ~^\\'}).record;
  const c = citation(odd, {pieceId: 'p001', versionId: 'p001-pg1-0', accessed: ACC});
  assert.ok(c.biblatex.includes('  author = {A \\& B\\_\\{x\\}\\% \\#1 \\textasciitilde{}\\textasciicircum{}\\textbackslash{}},\n'));
  assert.ok(c.prose.startsWith('A & B_{x}% #1 ~^\\. '));
});

test('the access date is the local calendar day', () => {
  assert.equal(localDay(new Date(2026, 11, 1, 23, 59)), '2026-12-01');
  assert.equal(localDay(new Date(2027, 0, 9, 0, 0)), '2027-01-09');
});

test('the coordinate grammar is the one site/reader-coords.js reads', () => {
  const samples = ['L01', 'L00', 'L3', 'P02', 'S04', 'S99', 'P01.S02.L03.W04', 'P01.S02.L03.W04.C02',
    'P01.S02.L03.W04.C00', 'P01.S02.L03.W04.p1', 'P01.S02.L03.W04.p01', 'P01.S02.L03.W04.p0', 'P01.S02.L03.W04.m1',
    'P01.S02.L03.W04.s2.C01', 'P01.S02.L03.W04.s0', 'part:seg-1:1', 'part:seg-1:0', 'part:-x:1', 'part:a b:1',
    'JHW.001-C1.r0:P01.S01.L01.W01', 'L01/x', '', 'x'.repeat(201)];
  for (const s of samples) {
    const a = C.parseAddress(s);
    assert.equal(normalizeAddress(s), a ? C.formatAddress(a) : null, s);
  }
});

test('copy: clipboard, then the copy command, then nothing', async () => {
  const appended = [];
  const fakeDoc = ok => ({
    body: {append: n => appended.push(n)},
    createElement: () => ({style: {}, setAttribute() {}, select() { this.selected = true; }, remove() { this.removed = true; }}),
    execCommand: cmd => { assert.equal(cmd, 'copy'); return ok; },
  });
  const wrote = [];
  assert.equal(await copyText({navigator: {clipboard: {writeText: async t => { wrote.push(t); }}}, document: fakeDoc(true)}, 'x'), 'clipboard');
  assert.deepEqual(wrote, ['x']);
  const refuse = {writeText: async () => { throw new Error('denied'); }};
  assert.equal(await copyText({navigator: {clipboard: refuse}, document: fakeDoc(true)}, 'y'), 'command');
  assert.equal(appended.at(-1).value, 'y');
  assert.equal(appended.at(-1).selected, true);
  assert.equal(appended.at(-1).removed, true);
  // The hidden text area goes inside the container (an open modal dialog) when one is given.
  const inside = [];
  assert.equal(await copyText({navigator: {}, document: fakeDoc(true)}, 'z', {append: n => inside.push(n)}), 'command');
  assert.equal(inside.length, 1);
  assert.equal(await copyText({navigator: {clipboard: refuse}, document: fakeDoc(false)}, 'w'), null);
  assert.equal(await copyText({navigator: {}, document: {}}, 'v'), null);
  assert.equal(await copyText(null, 'u'), null);
  // An insecure page has no asynchronous clipboard; the command is tried instead.
  assert.equal(await copyText({isSecureContext: false, navigator: {clipboard: {writeText: async () => {}}}, document: fakeDoc(true)}, 't'), 'command');
});
