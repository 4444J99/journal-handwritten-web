import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  validateSidecar, indexSidecar, translationsFor, translationLabel, pairRows,
  SIDECAR_FORMAT, SIDECAR_VERSION, alignedRows, selectTranslations, translationAttribution, COMPARE_MAX,
} from '../site/translations-layer.mjs';

// journal-handwritten-web #227: the reader half of the translations sidecar.
// Every translation below is an obvious placeholder; source text is synthetic.

const FP = 'sha256:' + 'a'.repeat(64);
const OTHER = 'sha256:' + 'b'.repeat(64);

function record(over = {}) {
  return {
    id: 'p001-v.zxx.literal.placeholder', pieceId: 'p001', versionId: 'p001-v', sourceFingerprint: FP,
    language: 'zxx', direction: 'ltr', type: 'literal', date: '2026-12-01', status: 'public',
    translator: {name: 'Placeholder Translator', role: 'collaborator'},
    lines: [
      {source: ['L01'], lineIds: ['pg-0-0'], text: '[placeholder L01]'},
      {source: ['L02'], lineIds: ['pg-0-1'], text: '[placeholder L02]'},
    ],
    ...over,
  };
}
const sidecar = translations => ({format: SIDECAR_FORMAT, formatVersion: SIDECAR_VERSION, translations});
const SOURCE = [
  {lineId: 'pg-0-0', text: 'source one'}, {lineId: 'pg-0-1', text: 'source two'},
  {lineId: 'pg-0-2', text: 'source three'}, {lineId: 'pg-1-0', text: 'source four'},
];

test('a valid sidecar keeps every record', () => {
  const {records, errors} = validateSidecar(sidecar([record(), record({id: 'p001-v.zxx.creative.placeholder', type: 'creative', status: 'preview'})]));
  assert.equal(errors.length, 0);
  assert.equal(records.length, 2);
});

test('the wrong format or shape yields nothing, never a throw', () => {
  for (const bad of [null, [], {}, {format: 'x', formatVersion: 1, translations: []}, {format: SIDECAR_FORMAT, formatVersion: 2, translations: []}, {format: SIDECAR_FORMAT, formatVersion: 1}]) {
    const {records, errors} = validateSidecar(bad);
    assert.deepEqual(records, []);
    assert.equal(errors.length, 1);
  }
});

test('invalid records are dropped with their reasons', () => {
  const cases = [
    [{status: 'draft'}, 'status'], [{type: 'loose'}, 'type'], [{language: 'Greek'}, 'language'],
    [{direction: 'ttb'}, 'direction'], [{sourceFingerprint: 'x'}, 'sourceFingerprint'],
    [{translator: {name: '', role: 'author'}}, 'translator'], [{translator: {name: 'x', role: 'editor'}}, 'translator'],
    [{lines: []}, 'lines'], [{lines: [{source: ['L01'], lineIds: [], text: 'x'}]}, 'line 1'],
    [{lines: [{source: ['P01.S01.L01.W01'], lineIds: ['a'], text: 'x'}]}, 'line 1'],
    [{lines: [{source: ['L01'], lineIds: ['a'], text: ' '}]}, 'line 1'], [{date: '1 Dec'}, 'date'],
  ];
  for (const [over, field] of cases) {
    const {records, errors} = validateSidecar(sidecar([record(over)]));
    assert.equal(records.length, 0, JSON.stringify(over));
    assert.match(errors[0], new RegExp(field), JSON.stringify(over));
  }
  const dup = validateSidecar(sidecar([record(), record()]));
  assert.equal(dup.records.length, 1);
  assert.match(dup.errors[0], /duplicate id/);
});

test('translations are offered only for the exact version and current fingerprint', () => {
  const index = indexSidecar(validateSidecar(sidecar([record(), record({id: 'other', versionId: 'p001-w'})])).records);
  assert.equal(translationsFor(index, 'p001', 'p001-v', FP).length, 1);
  assert.deepEqual(translationsFor(index, 'p001', 'p001-v', OTHER), []);
  assert.deepEqual(translationsFor(index, 'p001', 'p001-v', undefined), []);
  assert.deepEqual(translationsFor(index, 'p001', 'p001-x', FP), []);
  assert.deepEqual(translationsFor(index, 'p002', 'p001-v', FP), []);
  assert.deepEqual(translationsFor(null, 'p001', 'p001-v', FP), []);
});

test('the label is the language tag and the type', () => {
  assert.equal(translationLabel(record()), 'zxx literal');
  assert.equal(translationLabel(record({language: 'ja-Jpan', type: 'creative'})), 'ja-Jpan creative');
});

test('literal rows pair line by line; untranslated source lines get an empty cell in place', () => {
  const rows = pairRows(SOURCE, record());
  assert.deepEqual(rows.map(r => [r.source.map(s => s.text), r.text]), [
    [['source one'], '[placeholder L01]'],
    [['source two'], '[placeholder L02]'],
    [['source three'], ''],
    [['source four'], ''],
  ]);
});

test('creative rows keep merged, added and reordered lines and every source line once', () => {
  const t = record({type: 'creative', lines: [
    {source: ['L01', 'L02'], lineIds: ['pg-0-0', 'pg-0-1'], text: '[placeholder L01+L02]'},
    {source: [], lineIds: [], text: '[placeholder added]'},
    {source: ['L04'], lineIds: ['pg-1-0'], text: '[placeholder L04]'},
  ]});
  const rows = pairRows(SOURCE, t);
  assert.deepEqual(rows.map(r => [r.source.map(s => s.lineId), r.text]), [
    [['pg-0-0', 'pg-0-1'], '[placeholder L01+L02]'],
    [[], '[placeholder added]'],
    [['pg-0-2'], ''],
    [['pg-1-0'], '[placeholder L04]'],
  ]);
  const reordered = record({type: 'creative', lines: [
    {source: ['L04'], lineIds: ['pg-1-0'], text: '[placeholder L04]'},
    {source: ['L01'], lineIds: ['pg-0-0'], text: '[placeholder L01]'},
  ]});
  const ids = pairRows(SOURCE, reordered).flatMap(r => r.source.map(s => s.lineId)).sort();
  assert.deepEqual(ids, SOURCE.map(s => s.lineId).sort());
});

test('source text comes from the reader lines, not the sidecar', () => {
  const t = record({lines: [{source: ['L01'], lineIds: ['gone-0-0'], text: '[placeholder L01]'}]});
  const rows = pairRows(SOURCE, t);
  assert.deepEqual(rows[0].source, []);
  assert.equal(rows.length, 1 + SOURCE.length);
});

test('the shipped sidecar is valid and holds no placeholder', () => {
  const data = JSON.parse(readFileSync(new URL('../site/data/translations.json', import.meta.url), 'utf8'));
  const {errors} = validateSidecar(data);
  assert.deepEqual(errors, []);
  assert.doesNotMatch(JSON.stringify(data), /placeholder|zxx/);
});

test('the reader hides the control unless a current translation exists', () => {
  const html = readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
  assert.match(html, /translationButton\.hidden=true/);
  assert.match(html, /button\.hidden = !has;/);
  // verUI's early return (no version stack: a piece with one version) still updates the control.
  assert.match(html, /verKey = ""; updateTranslationControl\(\); return;/);
  assert.match(html, /body\.hastrans #dock-ver\{display:flex\}/);
});


test('several translations share one coordinate grid and expose alignment drift', () => {
  const a = record();
  const b = record({id: 'p001-v.zxx.creative.second', type: 'creative', lines: [
    {source: ['L02'], lineIds: ['pg-0-1'], text: '[placeholder second L02]'},
    {source: [], lineIds: [], text: '[placeholder added]'},
  ]});
  const rows = alignedRows(SOURCE, [a, b]);
  assert.deepEqual(rows.map(r => [r.source?.lineId || null, ...r.translations.map(x => x.length)]), [
    ['pg-0-0', 1, 0], ['pg-0-1', 1, 1], [null, 0, 1], ['pg-0-2', 0, 0], ['pg-1-0', 0, 0],
  ]);
});

test('reader renders every available translation beside the original only after opening', () => {
  const html = readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
  assert.match(html, /alignedRows\(versionSourceLines\(version\),shown\)/);
  assert.match(html, /translationButton.hidden=true/);
  assert.match(html, /gridTemplateColumns/);
});

test('zero, one and two translations show exactly as before; more compare two chosen ones', () => {
  const t = (id, over = {}) => record({id, ...over});
  const a = t('a'), b = t('b', {type: 'creative'}), c = t('c', {language: 'zzz'});
  assert.equal(COMPARE_MAX, 2);
  assert.deepEqual(selectTranslations([], ['a']), []);
  assert.deepEqual(selectTranslations([a], ['zzz']), [a]);
  assert.deepEqual(selectTranslations([a, b], ['b']), [a, b]);
  assert.deepEqual(selectTranslations([a, b, c]), [a, b]);
  assert.deepEqual(selectTranslations([a, b, c], ['c', 'a']), [a, c]);
  assert.deepEqual(selectTranslations([a, b, c], ['c', 'c']), [c]);
  assert.deepEqual(selectTranslations([a, b, c], ['nope']), [a, b]);
});

test('a chosen pair keeps its attribution, exact or creative, and the source grid', () => {
  const a = record({id: 'a', translator: {name: 'Placeholder One', role: 'author'}});
  const b = record({id: 'b', type: 'creative', translator: {name: 'Placeholder Two', role: 'collaborator'}});
  const c = record({id: 'c', language: 'zzz'});
  assert.equal(translationAttribution(a), 'zxx literal · Placeholder One · author');
  assert.equal(translationAttribution(b), 'zxx creative · Placeholder Two · collaborator');
  const shown = selectTranslations([a, b, c], ['a', 'b']);
  const rows = alignedRows(SOURCE, shown);
  assert.equal(rows.length, SOURCE.length);
  assert.ok(rows.every(r => r.translations.length === 2));
  assert.deepEqual(alignedRows(SOURCE, selectTranslations([a], ['a'])), alignedRows(SOURCE, [a]));
});

test('the reader offers two choosers only when more than two translations exist', () => {
  const html = readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
  assert.match(html, /list\.length>TRANSLATIONS_LAYER\.COMPARE_MAX/);
  assert.match(html, /TRANSLATIONS_LAYER\.selectTranslations\(list,chosen\)/);
  assert.match(html, /translationAttribution\(t\)/);
});

test('the reader starts its chosen pair from the translations that exist (a single one included)', () => {
  const html = readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
  assert.match(html, /const chosen=list\.slice\(0,TRANSLATIONS_LAYER\.COMPARE_MAX\)\.map\(t=>t\.id\)/);
  assert.doesNotMatch(html, /list\[1\]\.id/);
});
