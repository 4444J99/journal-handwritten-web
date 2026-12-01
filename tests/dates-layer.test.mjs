// Dates layer (journal-handwritten-web #284). Fixtures only, plus a read of the real
// site/data/dates.json to prove the reader accepts what tools/date_range.py writes.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {
  FORMAT, FORMAT_VERSION, validateDates, datesFor, stateOf, evidenceLabel, dateRows, COLUMNS,
} from '../site/dates-layer.mjs';

const SET = {source: 'set', ref: 'release/facsimile/set-C.json time.written', value: '2014/2015 est.', basis: null};
const WIT = {source: 'witness', ref: 'wit-a', value: '2014-06-14', basis: 'photo shows'};
const CHR = {source: 'chronology', ref: 'p1 diary1', value: '2014-05-01..2014-06-10', basis: 'interpolated'};
const bound = (date, evidence = date ? [SET] : []) => ({date, rule: 'r', evidence});
const range = (lo, hi, extra = {}) => ({earliest: bound(lo), latest: bound(hi), state: stateOf(lo, hi), span_days: null, ...extra});
const piece = (id, lo, hi, versions = [{versionId: id + '-0', pages: ['diary1'], ...range(lo, hi)}]) =>
  ({pieceId: id, ...range(lo, hi), unconfirmed: 0, versions});
const doc = pieces => ({format: FORMAT, formatVersion: FORMAT_VERSION, generator: 'date-range/1', excluded: [], pieces});

test('states', () => {
  assert.equal(stateOf('2014-01-01', '2015-12-31'), 'range');
  assert.equal(stateOf('2014-01-01', '2014-01-01'), 'day');
  assert.equal(stateOf(null, '2014-01-01'), 'open');
  assert.equal(stateOf('2014-01-01', null), 'open');
  assert.equal(stateOf('2016-01-01', '2014-01-01'), 'conflict');
});

test('rejects anything that is not the dates file', () => {
  assert.deepEqual(validateDates(null).errors, ['not a dates file']);
  assert.deepEqual(validateDates({format: 'other', formatVersion: 1, pieces: []}).errors, ['not a dates file']);
  assert.equal(validateDates(null).index.size, 0);
});

test('drops malformed and duplicate entries, keeps the rest', () => {
  const badState = piece('p3', '2014-01-01', '2015-12-31');
  badState.state = 'day';
  const badDate = piece('p4', '2014-1-1', '2015-12-31');
  const openWithEvidence = piece('p5', null, '2015-12-31');
  openWithEvidence.earliest.evidence = [SET];
  const badVersion = piece('p6', '2014-01-01', '2015-12-31', [{versionId: 'p6-0', ...range('2014-01-01', '2015-12-31'), state: 'open'}]);
  const badEvidence = piece('p7', '2014-01-01', '2015-12-31');
  badEvidence.latest.evidence = [{source: 'scan', ref: 'x', value: 'y', basis: null}];
  const {index, errors} = validateDates(doc([
    piece('p1', '2014-01-01', '2015-12-31'), piece('p1', '2014-01-01', '2015-12-31'),
    piece('p2', null, null), badState, badDate, openWithEvidence, badVersion, badEvidence, 'nope',
  ]));
  assert.deepEqual([...index.keys()], ['p1', 'p2']);
  assert.equal(errors.length, 7);
  assert.ok(errors.some(e => e.startsWith('p1: duplicate')));
  assert.ok(errors.some(e => e.startsWith('p6: p6-0 state')));
  assert.equal(datesFor(index, 'p2').state, 'open');
  assert.equal(datesFor(index, 'nope'), null);
  assert.equal(datesFor(null, 'p1'), null);
});

test('labels name what set each bound, plainly', () => {
  assert.equal(evidenceLabel(bound('2014-01-01')), 'Set estimate 2014/2015 est.');
  assert.equal(evidenceLabel(bound('2014-06-14', [WIT, {...WIT, ref: 'wit-b'}])), 'Witness wit-a +1');
  assert.equal(evidenceLabel(bound('2014-05-01', [CHR])), 'Chronology 2014-05-01..2014-06-10');
  assert.equal(evidenceLabel(bound(null)), 'No evidence');
});

test('rows: the piece, then each version; an open end is shown as open', () => {
  const p = piece('p1', null, '2014-06-14', [
    {versionId: 'p1-0', pages: ['diary1'], ...range('2014-01-01', '2014-06-14')},
    {versionId: 'p1-1', pages: [], ...range(null, null)},
  ]);
  const rows = dateRows(p, vid => vid === 'p1-0' ? 'Version 1 of 2' : 'Version 2 of 2');
  assert.deepEqual(rows.map(r => r.label), ['Piece', 'Version 1 of 2', 'Version 2 of 2']);
  assert.deepEqual(rows[0], {label: 'Piece', earliest: 'Open', earliestFrom: 'No evidence', latest: '2014-06-14',
    latestFrom: 'Set estimate 2014/2015 est.', state: 'Open'});
  assert.equal(rows[1].state, 'Range');
  assert.equal(rows[2].latest, 'Open');
  assert.deepEqual(dateRows(null), []);
  assert.deepEqual(COLUMNS.map(([k]) => k), Object.keys(rows[0]));
});

test('the repository file validates whole', () => {
  const real = JSON.parse(readFileSync(new URL('../site/data/dates.json', import.meta.url), 'utf8'));
  const j = JSON.parse(readFileSync(new URL('../site/data/j.json', import.meta.url), 'utf8'));
  const {index, errors} = validateDates(real);
  assert.deepEqual(errors, []);
  assert.equal(index.size, j.pieces.length);
});

test('the reader wires the Dates control to the same file', () => {
  const html = readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
  assert.match(html, /import\("\.\/dates-layer\.mjs"\)/);
  assert.match(html, /fetch\("data\/dates\.json"/);
  assert.match(html, /id='v-dates-btn';datesButton\.hidden=true/);
  assert.match(html, /loadDates\(\)/);
  assert.match(html, /updateDatesControl\(source\)/);
});
