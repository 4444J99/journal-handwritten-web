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

// Scan zoom (JHW #315): from the fitted page to true size, one scan pixel per CSS pixel, never past it.
test('zoomLimits: from fitted to true size, and no zoom for a scan already at or above true size', () => {
  assert.deepEqual(F.zoomLimits(851, 328), {min: 1, max: 851 / 328});
  assert.deepEqual(F.zoomLimits(851, 851), {min: 1, max: 1});
  assert.deepEqual(F.zoomLimits(851, 900), {min: 1, max: 1});
  for (const bad of [[0, 100], [851, 0], [NaN, 100], [851, -1], [undefined, undefined]]) assert.deepEqual(F.zoomLimits(...bad), {min: 1, max: 1});
});

test('clampZoom holds a scale inside [1, max]', () => {
  assert.equal(F.clampZoom(2, 3), 2);
  assert.equal(F.clampZoom(9, 3), 3);
  assert.equal(F.clampZoom(0.2, 3), 1);
  assert.equal(F.clampZoom(NaN, 3), 1);
  assert.equal(F.clampZoom(Infinity, 3), 1);
  assert.equal(F.clampZoom(2, 0.5), 1, 'a limit below 1 is read as 1');
});

test('fitSize puts the whole scan in the box and never above true size', () => {
  const near = (got, want) => { for (const k of ['width', 'height']) assert.ok(Math.abs(got[k] - want[k]) < 1e-9, `${k} ${got[k]} vs ${want[k]}`); };
  near(F.fitSize(851, 1200, 328, 680), {width: 328, height: 1200 * 328 / 851});
  near(F.fitSize(851, 1200, 748, 267), {width: 851 * 267 / 1200, height: 267});
  assert.deepEqual(F.fitSize(851, 1200, 4000, 4000), {width: 851, height: 1200});
  assert.deepEqual(F.fitSize(851, 1200, 0, 680), {width: 0, height: 0});
  // the fitted width and the limit together reach true size exactly
  const f = F.fitSize(851, 1200, 328, 680);
  assert.ok(Math.abs(f.width * F.zoomLimits(851, f.width).max - 851) < 1e-9);
});

test('doubleTapZoom: below the limit goes to the limit, at the limit returns to the whole page', () => {
  assert.equal(F.doubleTapZoom(1, 2.5), 2.5);
  assert.equal(F.doubleTapZoom(1.7, 2.5), 2.5);
  assert.equal(F.doubleTapZoom(2.5, 2.5), 1);
  assert.equal(F.doubleTapZoom(1, 1), 1, 'a scan that cannot zoom stays fitted');
});
