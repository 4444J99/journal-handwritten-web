// Facsimile view module (JHW #251): site/reader-facsimile.mjs, without a browser.
// The browser behaviour is in tests/reader-facsimile.test.mjs.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as F from '../site/reader-facsimile.mjs';

const site = new URL('../site/', import.meta.url);
const raw = JSON.parse(readFileSync(new URL('data/cards.json', site), 'utf8'));
const index = F.readIndex(raw);
const good = () => ({id: 'vf-0001', alt: 'a', scan: {src: 'img/i/diary1.jpg', width: 10, height: 20},
  editions: [{piece: 'p001', href: 'edition/p001.html'}], card: [{domain: 'object', rows: [['domain', 'object'], ['id', 'vf-0001']]}]});

test('every entry in site/data/cards.json is accepted as it is', () => {
  assert.deepEqual(Object.keys(index), Object.keys(raw.pages));
  for (const [pid, e] of Object.entries(raw.pages)) assert.deepEqual(index[pid], e, pid);
});

test('a malformed entry is dropped, never repaired', () => {
  assert.ok(F.validEntry(good()));
  const bad = [
    e => { e.scan.src = 'https://elsewhere.example/x.jpg'; },
    e => { e.scan.src = '../secret/x.jpg'; },
    e => { e.scan.src = 'edition/p001.html'; },
    e => { e.scan.width = 0; },
    e => { e.editions[0].href = 'javascript:alert(1)'; },
    e => { e.editions[0].href = 'img/i/diary1.jpg'; },
    e => { e.card = []; },
    e => { e.card[0].rows[0] = ['domain']; },
    e => { e.card[0].rows[1][1] = 3; },
    e => { delete e.alt; },
  ];
  for (const f of bad) { const e = good(); f(e); assert.equal(F.validEntry(e), null, f.toString()); }
  assert.deepEqual(Object.keys(F.readIndex({pages: {'../x': good(), ok: good(), broken: {}}})), ['ok']);
  assert.deepEqual(F.readIndex(null), {});
});

test('panels: reading only where an edition exists', () => {
  assert.deepEqual(F.panelsFor(F.validEntry(good())), ['scan', 'reading', 'card']);
  assert.deepEqual(F.panelsFor(F.validEntry({...good(), editions: []})), ['scan', 'card']);
});

test('the card text is the edition page card, line for line', () => {
  let checked = 0;
  for (const e of Object.values(index)) for (const ed of e.editions) {
    const html = readFileSync(new URL(ed.href, site), 'utf8');
    const cards = [...html.matchAll(/<pre class="card">([\s\S]*?)<\/pre>/g)].map(m => m[1].replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&'));
    assert.ok(cards.includes(F.cardText(e)), e.id);
    checked++;
  }
  assert.ok(checked > 0);
});

test('loadIndex fetches data/cards.json and refuses a failed response', async () => {
  let asked = null;
  const ok = await F.loadIndex(async url => { asked = url; return {ok: true, json: async () => ({pages: {diary1: good()}})}; });
  assert.equal(asked, 'data/cards.json');
  assert.deepEqual(Object.keys(ok), ['diary1']);
  await assert.rejects(F.loadIndex(async () => ({ok: false, status: 404})));
});
