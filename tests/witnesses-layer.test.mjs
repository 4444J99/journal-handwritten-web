// Witnesses layer (journal-handwritten-web #268). Fixtures only; no real witness.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  SIDECAR_FORMAT, SIDECAR_VERSION, validateSidecar, indexSidecar, witnessesFor,
  span, compareWitnesses, witnessRow, COLUMNS,
} from '../site/witnesses-layer.mjs';

const w = (id, value, precision = 'day', extra = {}) => ({
  id, kind: 'photo', captured: {value, precision}, device: null, place: null,
  pieceId: 'pX', versionId: null, relation: 'shows', ...extra,
});
const sidecar = list => ({format: SIDECAR_FORMAT, formatVersion: SIDECAR_VERSION, witnesses: list});

test('rejects anything that is not the sidecar', () => {
  assert.deepEqual(validateSidecar(null).records, []);
  assert.deepEqual(validateSidecar({format: 'other', formatVersion: 1, witnesses: []}).errors, ['not a witnesses sidecar']);
});

test('drops malformed and duplicate records, keeps the rest', () => {
  const {records, errors} = validateSidecar(sidecar([
    w('wit-a', '2015-03-14'),
    w('wit-a', '2015-03-15'),
    w('wit-b', '2015-03', 'day'),
    w('wit-c', null, 'unknown'),
    w('wit-d', '2015', 'year', {place: {street: 'x'}}),
    w('wit-e', '2015', 'year', {relation: 'mentions'}),
    w('BAD', '2015', 'year'),
  ]));
  assert.deepEqual(records.map(r => r.id), ['wit-a', 'wit-c']);
  assert.equal(errors.length, 5);
});

test('spans follow precision; times compare as wall clock', () => {
  assert.deepEqual(span({value: '2016-02', precision: 'month'}), ['2016-02-01T00:00:00', '2016-02-29T23:59:59']);
  assert.deepEqual(span({value: '2015', precision: 'year'}), ['2015-01-01T00:00:00', '2015-12-31T23:59:59']);
  assert.deepEqual(span({value: '2015-02-03T10:20-05:00', precision: 'time'}), ['2015-02-03T10:20:00', '2015-02-03T10:20:00']);
  assert.equal(span({value: null, precision: 'unknown'}), null);
});

test('orders like tools/witnesses.py: start, end, kind, id; undated last', () => {
  const list = [
    w('wit-u', null, 'unknown'),
    w('wit-day', '2015-03-14'),
    w('wit-month', '2015-03', 'month'),
    w('wit-note', '2015-03-14', 'day', {kind: 'note'}),
    w('wit-scan', '2015-03-14', 'day', {kind: 'scan'}),
    w('wit-early', '2014', 'year'),
  ];
  assert.deepEqual([...list].sort(compareWitnesses).map(x => x.id),
    ['wit-early', 'wit-month', 'wit-scan', 'wit-day', 'wit-note', 'wit-u']);
});

test('index by piece, in order; no witness, nothing', () => {
  const {records} = validateSidecar(sidecar([
    w('wit-b', '2015-06-01'), w('wit-a', '2015-01-01'), w('wit-y', '2015-01-01', 'day', {pieceId: 'pY'}),
  ]));
  const index = indexSidecar(records);
  assert.deepEqual(witnessesFor(index, 'pX').map(x => x.id), ['wit-a', 'wit-b']);
  assert.deepEqual(witnessesFor(index, 'pZ'), []);
  assert.deepEqual(witnessesFor(null, 'pX'), []);
});

test('rows are plain labels, one per column', () => {
  const row = witnessRow(w('wit-a', '2015-03', 'month', {
    kind: 'note', versionId: 'pX-b', relation: 'predates', device: 'Phone model',
    place: {country: 'C', city: 'A'},
  }), vid => (vid === 'pX-b' ? 'Version 2 of 2' : ''));
  assert.deepEqual(row, {
    id: 'wit-a', date: '2015-03', kind: 'Note', relation: 'Before the text',
    version: 'Version 2 of 2', device: 'Phone model', place: 'A, C',
  });
  assert.equal(witnessRow(w('wit-u', null, 'unknown')).date, 'Undated');
  for (const [key] of COLUMNS) assert.ok(key in row);
});
