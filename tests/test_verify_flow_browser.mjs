// The Studio's Verify tab in a real browser (docs/verify-flow.md).
// studio/index.html is served from the checkout; window.claude is an in-memory
// stand-in installed before the page's scripts, so cf-adapter.js steps aside
// and every write the page makes is recorded. Nothing leaves this process.
// Assertions compare page text with review.json by equality only; no line text
// is printed. Skipped, visibly, when Playwright or its Chromium is missing.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import silentBrowser from '../tools/silent_browser.cjs';

const { silentLaunch } = silentBrowser;
const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const STUDIO = path.join(ROOT, 'studio');
const DATA = JSON.parse(fs.readFileSync(path.join(STUDIO, 'data/review.json'), 'utf8'));

let chromium = null;
try { ({ chromium } = require('playwright')); } catch { chromium = null; }
let browser = null, skip = chromium ? false : 'playwright not installed';
if (chromium) {
  try { browser = await silentLaunch(chromium, { headless: true }); }
  catch (e) { skip = 'Chromium did not launch: ' + String(e.message).split('\n')[0]; }
}

const TX = new Map();
for (const p of DATA.pages) for (const b of p.blocks) for (const l of b.lines) TX.set(l.id, l.tx);
const lineIds = it => it.versions.flatMap(v => { const p = DATA.pages.find(x => x.id === v.page); return v.blocks.flatMap(b => p.blocks[b].lines.map(l => l.id)); });
const BLOCK = new Map();
for (const p of DATA.pages) p.blocks.forEach(b => b.lines.forEach(l => BLOCK.set(l.id, b.t)));
const plainLine = id => BLOCK.get(id) !== 'quotation' && !/\[\[quoted passage:/.test(TX.get(id));
const owners = new Map();
for (const it of DATA.items) for (const id of lineIds(it)) owners.set(id, (owners.get(id) || 0) + 1);
const pieces = DATA.items.filter(it => it.g !== 4 && lineIds(it).length >= 3 && lineIds(it).every(id => owners.get(id) === 1) && lineIds(it).slice(0, 3).every(plainLine));

// Every piece fully reviewed except: A has 2 lines left, B has 1, C has 3.
// A stale review (original differs from the current reading) counts as left.
const [A, B, C] = [pieces[0], pieces[1], pieces[2]];
function seed() {
  const reviews = {};
  for (const it of DATA.items) if (it.g !== 4) for (const id of lineIds(it)) reviews[id] = { status: 'confirmed', original: TX.get(id), at: '2026-01-01T00:00:00.000Z' };
  const open = { [A.id]: lineIds(A).slice(1, 3), [B.id]: lineIds(B).slice(0, 1), [C.id]: lineIds(C).slice(0, 3) };
  for (const ids of Object.values(open)) for (const id of ids) delete reviews[id];
  reviews[open[A.id][1]] = { status: 'confirmed', original: 'stale fixture', at: '2026-01-01T00:00:00.000Z' };
  return { reviews, open };
}

const FAKE = String.raw`
(() => {
  const state = window.__seed;
  const subs = {};
  window.__writes = [];
  const snap = name => ({ docs: Object.entries(state[name] || {}).map(([id, v]) => ({ id, exists: true, data: () => JSON.parse(JSON.stringify(v)) })) });
  const fire = name => setTimeout(() => (subs[name] || []).forEach(cb => cb(snap(name))), 0);
  const db = { collection: name => ({
    onSnapshot(cb) { (subs[name] = subs[name] || []).push(cb); fire(name); return () => {}; },
    doc: id => ({
      async set(v) { window.__writes.push({ coll: name, id, data: JSON.parse(JSON.stringify(v)) }); (state[name] = state[name] || {})[id] = v; fire(name); },
      async delete() { window.__writes.push({ coll: name, id, data: null }); if (state[name]) delete state[name][id]; fire(name); },
    }),
  }) };
  const user = { can: async () => window.__canWrite };
  window.claude = { use: async name => name === 'db' ? db : name === 'user' ? user : null };
})();`;

function serve() {
  const types = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css' };
  const server = http.createServer((req, res) => {
    const rel = decodeURIComponent(new URL(req.url, 'http://x').pathname).replace(/^\/+/, '') || 'index.html';
    // Full scans live under site/img (tools/check.py studio_source); thumbnails under studio/.
    const file = rel.startsWith('img/spreads/') ? path.join(ROOT, 'site/img/s', path.basename(rel))
      : rel.startsWith('img/') && !rel.startsWith('img/thumbs/') ? path.join(ROOT, 'site/img/p', path.basename(rel))
      : path.join(STUDIO, rel);
    if (!file.startsWith(ROOT + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.statusCode = 404; return res.end(); }
    res.setHeader('content-type', types[path.extname(file)] || 'application/octet-stream');
    fs.createReadStream(file).pipe(res);
  });
  return new Promise(r => server.listen(0, '127.0.0.1', () => r(server)));
}

async function openStudio(t, { canWrite = true, viewport = { width: 1100, height: 900 }, colorScheme = 'light' } = {}) {
  const server = await serve();
  const ctx = await browser.newContext({ viewport, colorScheme });
  t.after(async () => { await ctx.close(); server.close(); });
  const base = 'http://127.0.0.1:' + server.address().port;
  await ctx.route('**/*', route => (route.request().url().startsWith(base) ? route.continue() : route.abort()));
  const { reviews, open } = seed();
  await ctx.addInitScript(([seedData, can]) => { window.__seed = { reviews: seedData }; window.__canWrite = can; }, [reviews, canWrite]);
  await ctx.addInitScript(FAKE);
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, [], 'no uncaught page errors'));
  await page.goto(base + '/index.html');
  await page.waitForFunction(() => ['Synced', 'Read-only'].includes(document.querySelector('#save')?.textContent));
  await page.locator('[data-view="verify"]').click();
  await page.locator('#vf-list .qi').first().waitFor();
  await page.waitForFunction(() => document.activeElement?.matches('#vf-list .qi'));
  return { page, open };
}

const writes = page => page.evaluate(() => window.__writes);
const shownId = page => page.locator('#vf-read').getAttribute('data-id');
const SHOTS = process.env.VERIFY_FLOW_SHOTS; // optional local screenshots; never committed
const shot = async (page, name) => { if (SHOTS) await page.screenshot({ path: path.join(SHOTS, name + '.png') }); };
const key = (page, k, repeat = false) => page.evaluate(([k, repeat]) => document.dispatchEvent(new KeyboardEvent('keydown', { key: k, repeat, bubbles: true, cancelable: true })), [k, repeat]);

test('next up lists pieces by fewest lines left, with queue totals', { skip, timeout: 60000 }, async t => {
  const { page } = await openStudio(t);
  const order = await page.locator('#vf-list .qi').evaluateAll(els => els.map(e => [e.dataset.item, e.querySelector('.n').textContent]));
  assert.deepEqual(order, [[B.id, '1 left'], [A.id, '2 left'], [C.id, '3 left']]);
  const sum = await page.locator('#vf-sum').textContent();
  assert.match(sum, /^6 lines left in 3 pieces · /);
  await shot(page, 'list');
  assert.equal(await page.evaluate(() => document.activeElement?.dataset.item), B.id, 'the quickest piece has focus, so Enter opens it');
});

test('one key confirms one line and advances; a held key confirms nothing more', { skip, timeout: 60000 }, async t => {
  const { page, open } = await openStudio(t);
  await key(page, 'ArrowDown'); // focus A
  await page.keyboard.press('Enter');
  const ids = open[A.id];
  assert.equal(await shownId(page), ids[0]);
  assert.match(await page.locator('#vf-count').textContent(), /Line 1 of 2 in this session.*2 of \d+ left in this piece.*6 left in queue \(3 pieces\)/);
  await shot(page, 'line');
  const reading = await page.locator('#vf-read .tx').textContent();
  assert.ok(reading.length > 0);

  await key(page, 'c', true); // auto-repeat of a held key
  assert.equal((await writes(page)).length, 0, 'a repeated keydown never confirms');
  await key(page, 'c');
  let w = await writes(page);
  assert.equal(w.length, 1, 'exactly one write');
  assert.equal(w[0].coll, 'reviews'); assert.equal(w[0].id, ids[0]);
  assert.deepEqual(Object.keys(w[0].data), ['status', 'original', 'at']);
  assert.equal(w[0].data.status, 'confirmed');
  assert.ok(w[0].data.original === TX.get(ids[0]), 'original is the current machine reading');
  assert.match(w[0].data.at, /^\d{4}-\d\d-\d\dT/);

  assert.equal(await shownId(page), ids[1], 'advanced to the stale line');
  assert.equal(await page.locator('#vf-read').getAttribute('data-state'), 'stale');
  for (let i = 0; i < 5; i++) await key(page, 'c', true);
  assert.equal((await writes(page)).length, 1, 'holding the key writes nothing');
  await key(page, 'c');
  w = await writes(page);
  assert.equal(w.length, 2); assert.equal(w[1].id, ids[1]); assert.ok(w[1].data.original === TX.get(ids[1]));
  await page.locator('#vf-done').waitFor();
  await key(page, 'c');
  assert.equal((await writes(page)).length, 2, 'nothing to confirm once the piece is done');
  assert.equal(await page.locator('#vf-next-piece').count(), 1);
  await shot(page, 'done');

  // Back from the done screen shows the line just confirmed; Undo removes only that review.
  await key(page, 'ArrowLeft');
  assert.equal(await shownId(page), ids[1]);
  await key(page, 'u', true);
  assert.equal((await writes(page)).length, 2, 'a repeated keydown never undoes');
  await key(page, 'u');
  w = await writes(page);
  assert.equal(w.length, 3); assert.equal(w[2].id, ids[1]); assert.equal(w[2].data, null);
  assert.equal(await page.locator('#vf-read').getAttribute('data-state'), 'open');
  await key(page, 'c');
  w = await writes(page);
  assert.equal(w.length, 4); assert.equal(w[3].id, ids[1]); assert.equal(w[3].data.status, 'confirmed');
  await page.locator('#vf-done').waitFor();
  await page.waitForFunction(() => document.activeElement?.id === 'vf-next-piece'); // focused on the next frame
  await page.keyboard.press('Enter');
  assert.equal(await shownId(page), open[B.id][0], 'Next piece opens the quickest remaining piece');
});

test('correction field opens with the reading; Enter saves one correction and advances', { skip, timeout: 60000 }, async t => {
  const { page, open } = await openStudio(t);
  await key(page, 'ArrowDown'); await key(page, 'ArrowDown'); // focus C
  await page.keyboard.press('Enter');
  const ids = open[C.id];
  // Skip and Next/Previous move without writing.
  await key(page, 's');
  assert.equal(await shownId(page), ids[1]);
  await key(page, 'ArrowLeft');
  assert.equal(await shownId(page), ids[0]);
  await key(page, 'ArrowRight');
  assert.equal(await shownId(page), ids[1]);
  assert.equal((await writes(page)).length, 0);

  await key(page, 'e');
  const ta = page.locator('#vf-ta');
  await ta.waitFor();
  assert.ok((await ta.inputValue()) === TX.get(ids[1]), 'pre-filled with the machine reading');
  await ta.press('End');
  await ta.type(' x');
  await shot(page, 'correct');
  await ta.press('Enter');
  const w = await writes(page);
  assert.equal(w.length, 1);
  assert.equal(w[0].id, ids[1]);
  assert.deepEqual(Object.keys(w[0].data), ['status', 'text', 'original', 'at']);
  assert.equal(w[0].data.status, 'corrected');
  assert.ok(w[0].data.text === TX.get(ids[1]) + ' x');
  assert.ok(w[0].data.original === TX.get(ids[1]));
  assert.equal(await shownId(page), ids[2], 'advanced to the next unverified line');

  // Esc in the field cancels without writing; Esc again returns to the list.
  await key(page, 'e'); await page.locator('#vf-ta').press('Escape');
  assert.equal(await page.locator('#vf-ta').count(), 0);
  assert.equal((await writes(page)).length, 1);
  await key(page, 'Escape');
  await page.locator('#vf-list').waitFor();
});

test('touch: the done screen has a Last line button that returns to the line just confirmed', { skip, timeout: 60000 }, async t => {
  const { page, open } = await openStudio(t, { viewport: { width: 390, height: 844 } });
  await page.locator('#vf-list .qi').first().click();
  const id = open[B.id][0];
  assert.equal(await shownId(page), id);
  await page.locator('[data-act="confirm"]').click();
  await page.locator('#vf-done').waitFor();
  await page.locator('#vf-done [data-act="prev"]').click();
  assert.equal(await shownId(page), id);
  assert.equal(await page.locator('#vf-read').getAttribute('data-state'), 'confirmed');
  await page.locator('[data-act="undo"]').click();
  const w = await writes(page);
  assert.equal(w.length, 2); assert.equal(w[1].id, id); assert.equal(w[1].data, null, 'undo by touch deletes only that review');
});

test('read-only: keys and buttons write nothing', { skip, timeout: 60000 }, async t => {
  const { page } = await openStudio(t, { canWrite: false });
  await page.keyboard.press('Enter');
  await page.locator('#vf-read').waitFor();
  await key(page, 'c'); await key(page, 'e'); await key(page, 'u');
  assert.equal(await page.locator('[data-act="confirm"]').isDisabled(), true);
  assert.equal(await page.locator('#vf-ta').count(), 0);
  assert.equal((await writes(page)).length, 0);
});

test('phone width, light and dark: no horizontal scroll in the list, a line, or the correction field', { skip, timeout: 60000 }, async t => {
  for (const colorScheme of ['light', 'dark']) {
    const { page } = await openStudio(t, { viewport: { width: 390, height: 844 }, colorScheme });
    const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
    assert.ok(await fits(), 'list');
    await page.keyboard.press('Enter');
    await page.locator('#vf-read').waitFor();
    await page.evaluate(() => new Promise(r => requestAnimationFrame(() => r())));
    assert.ok(await fits(), 'line');
    await shot(page, 'phone-' + colorScheme);
    await key(page, 'e');
    await page.locator('#vf-ta').waitFor();
    assert.ok(await fits(), 'correction field');
    assert.equal((await writes(page)).length, 0);
  }
});

test('stopping shows the session summary; it is keyboard reachable and writes nothing', { skip, timeout: 60000 }, async t => {
  const { page, open } = await openStudio(t);
  // The seeded reviews form the earlier session; one confirmation now starts a new one.
  assert.equal(await page.locator('#vf-session').count(), 1);
  await page.keyboard.press('Enter'); // B, the quickest piece
  assert.equal(await shownId(page), open[B.id][0]);
  await key(page, 'c');
  await page.locator('#vf-done').waitFor();
  assert.equal((await writes(page)).length, 1);
  await key(page, 'Escape'); // stop
  await page.locator('#vf-session').waitFor();
  assert.equal(await page.locator('#vf-session h2').textContent(), 'Last session');
  assert.equal(await page.locator('#vf-session [data-k="confirmed"] b').textContent(), '1');
  assert.equal(await page.locator('#vf-session [data-k="corrected"] b').textContent(), '0');
  assert.deepEqual(await page.locator('#vf-s-done li').evaluateAll(els => els.map(e => e.dataset.item)), [B.id]);
  assert.deepEqual(await page.locator('#vf-s-near li').evaluateAll(els => els.map(e => e.dataset.item)), [A.id, C.id]);
  assert.match(await page.locator('#vf-s-near li').first().textContent(), / · 2 of \d+ left$/);
  assert.match(await page.locator('#vf-s-span').textContent(), /^\d{4}-\d\d-\d\d \d\d:\d\d–\d\d:\d\d$/);
  const next = page.locator('#vf-s-next');
  assert.equal(await next.getAttribute('data-item'), A.id);
  await shot(page, 'summary');
  // Keyboard: Tab reaches the Start button, Enter opens the piece at its first open line.
  let reached = false;
  for (let i = 0; i < 40 && !reached; i++) { await page.keyboard.press('Shift+Tab'); reached = await page.evaluate(() => document.activeElement?.id === 'vf-s-next'); }
  assert.ok(reached, 'Start is reachable by keyboard');
  assert.equal((await writes(page)).length, 1, 'viewing the summary writes nothing');
  await page.keyboard.press('Enter');
  assert.equal(await shownId(page), open[A.id][0]);
  assert.equal((await writes(page)).length, 1);
});

test.after(async () => { if (browser) await browser.close(); });
