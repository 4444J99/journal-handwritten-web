// site/search-layer.mjs (JHW #258): the pure search over the prebuilt index.
// Fixture entries use placeholder words, not poem text.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as S from '../site/search-layer.mjs';

const doc = entries => ({format: S.FORMAT, version: 1, entries});
const line = (t, page = 'diary1', b = 0, l = 0) => ({k: 'line', page, b, l, piece: 'p001', t, a: `#study-${page}-${b}-${l}`});
const card = (f, t, page = 'diary1') => ({k: 'card', page, id: 'vf-0001', f, t, a: `#read-${page}`});

test('normalize ignores case, accents, curly quotes and spacing', () => {
  assert.equal(S.normalize('  Café’s   ÉTÉ '), "cafe's ete");
  assert.equal(S.normalize(null), '');
});

test('prepare keeps only usable entries with an address inside the reader', () => {
  const p = S.prepare(doc([
    line('alpha beta'),
    {...line('x'), a: 'javascript:alert(1)'},
    {...line('x'), a: 'https://example.org/'},
    {...line('x'), a: '#study-diary1-0'},
    {...line(''), a: '#study-diary1-0-1'},
    {...card('time.written', 'v'), id: undefined},
    {k: 'other', page: 'diary1', t: 'x', a: '#read-diary1'},
    card('scan.date', '2015-09-17'),
  ]));
  assert.deepEqual(p.map(x => x.e.t), ['alpha beta', '2015-09-17']);
  assert.deepEqual(S.prepare({format: 'something else', entries: [line('a b')]}), []);
  assert.deepEqual(S.prepare(null), []);
});

test('search: every word must match; phrase first, lines before cards; at least two characters', () => {
  const p = S.prepare(doc([
    card('planets.sun', 'Virgo 24.65°'),
    line('gamma alpha delta', 'diary1', 0, 1),
    line('alpha gamma', 'diary1', 0, 0),
    line('delta', 'diary2', 1, 2),
  ]));
  assert.deepEqual(S.search(p, 'alpha gamma').map(e => e.a), ['#study-diary1-0-0', '#study-diary1-0-1']);
  assert.deepEqual(S.search(p, 'ALPHA').map(e => e.a), ['#study-diary1-0-1', '#study-diary1-0-0']);
  assert.deepEqual(S.search(p, 'a'), []);
  assert.deepEqual(S.search(p, 'zzz'), []);
  // a card matches on its field name as well as its value
  assert.deepEqual(S.search(p, 'sun virgo').map(e => e.k), ['card']);
  assert.deepEqual(S.search(p, 'virgo').map(e => e.k), ['card']);
  const many = S.prepare(doc(Array.from({length: 200}, (_, i) => line('same words', 'diary1', 0, i))));
  assert.equal(S.search(many, 'same').length, S.LIMIT);
  assert.equal(S.search(many, 'same', 5).length, 5);
});

test('matchSpan finds the phrase, else the first word, for highlighting', () => {
  assert.deepEqual(S.matchSpan('Gamma Alpha', 'alpha'), [6, 11]);
  assert.deepEqual(S.matchSpan('Gamma Alpha', 'alpha zeta'), [6, 11]);
  assert.equal(S.matchSpan('Gamma', 'zeta'), null);
  assert.equal(S.matchSpan('Gamma', ''), null);
});

test('the committed index is usable as a whole', () => {
  const committed = JSON.parse(readFileSync(new URL('../site/data/search.json', import.meta.url), 'utf8'));
  const p = S.prepare(committed);
  assert.equal(p.length, committed.entries.length, 'no entry of the committed index is dropped');
  // Short card values are found with their field name; longer values stand alone.
  for (const x of p) {
    const query = x.e.k === 'card' && S.normalize(x.e.t).length < 2 ? `${x.e.f.replaceAll('.', ' ')} ${x.e.t}` : x.e.t;
    assert.ok(S.search(p, query, Infinity).includes(x.e), x.e.a);
  }
});
