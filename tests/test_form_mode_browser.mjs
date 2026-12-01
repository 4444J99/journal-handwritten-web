// The Studio's form and mode of each page (issue #410) in a real browser.
// studio/index.html is served from the checkout; window.claude is an in-memory
// stand-in (as in test_waiting_browser.mjs), so every write the page makes is
// recorded. The author's entry saves decision form-<page> / mode-<page> as
// {choice, by: 'author'}; clearing a field deletes it; nothing is written on load.
// Skipped, visibly, when Playwright or its Chromium is missing.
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

let chromium = null;
try { ({ chromium } = require('playwright')); } catch { chromium = null; }
let browser = null, skip = chromium ? false : 'playwright not installed';
if (chromium) {
  try { browser = await silentLaunch(chromium, { headless: true }); }
  catch (e) { skip = 'Chromium did not launch: ' + String(e.message).split('\n')[0]; }
}
test.after(async () => { if (browser) await browser.close(); });

const WAITING = {
  schema: 'waiting/1',
  sources: { ledgers: [253], asks: null },
  items: [
    { id: 'w253-form', issue: 253, record: 'rec', title: 'Launch', ask: '', needed: 'the form of each page.', where: [{ kind: 'studio', view: 'decisions', card: 'sec-form' }], source: null },
  ],
};

// Seeded decisions arrive in window.__seed before the page boots.
const FAKE = String.raw`
(() => {
  const state = { decisions: JSON.parse(JSON.stringify(window.__seed || {})) };
  const subs = {};
  window.__writes = [];
  window.__state = state;
  const snap = name => ({ docs: Object.entries(state[name] || {}).map(([id, v]) => ({ id, exists: true, data: () => JSON.parse(JSON.stringify(v)) })) });
  const fire = name => setTimeout(() => (subs[name] || []).forEach(cb => cb(snap(name))), 0);
  const db = { collection: name => ({
    onSnapshot(cb) { (subs[name] = subs[name] || []).push(cb); fire(name); return () => {}; },
    doc: id => ({
      async set(v) { window.__writes.push({ coll: name, id, data: JSON.parse(JSON.stringify(v)) }); (state[name] = state[name] || {})[id] = v; fire(name); },
      async delete() { window.__writes.push({ coll: name, id, deleted: true }); if (state[name]) delete state[name][id]; fire(name); },
    }),
  }) };
  const user = { can: async () => true };
  window.claude = { use: async name => name === 'db' ? db : name === 'user' ? user : null };
})();`;

function serve() {
  const types = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css' };
  const server = http.createServer((req, res) => {
    const rel = decodeURIComponent(new URL(req.url, 'http://x').pathname).replace(/^\/+/, '') || 'index.html';
    if (rel === 'data/waiting.json') { res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify(WAITING)); }
    const file = rel.startsWith('img/spreads/') ? path.join(ROOT, 'site/img/s', path.basename(rel))
      : rel.startsWith('img/') && !rel.startsWith('img/thumbs/') ? path.join(ROOT, 'site/img/p', path.basename(rel))
      : path.join(STUDIO, rel);
    if (!file.startsWith(ROOT + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.statusCode = 404; return res.end(); }
    res.setHeader('content-type', types[path.extname(file)] || 'application/octet-stream');
    fs.createReadStream(file).pipe(res);
  });
  return new Promise(r => server.listen(0, '127.0.0.1', () => r(server)));
}

async function openStudio(t, { seed = {}, viewport = { width: 1100, height: 900 }, view = 'decisions' } = {}) {
  const server = await serve();
  const ctx = await browser.newContext({ viewport });
  t.after(async () => { await ctx.close(); server.close(); });
  const base = 'http://127.0.0.1:' + server.address().port;
  await ctx.route('**/*', route => (route.request().url().startsWith(base) ? route.continue() : route.abort()));
  await ctx.addInitScript(() => { try { localStorage.clear(); } catch (e) { /* none */ } });
  await ctx.addInitScript(s => { window.__seed = s; }, seed);
  await ctx.addInitScript(FAKE);
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, [], 'no uncaught page errors'));
  await page.goto(base + '/index.html');
  await page.waitForFunction(() => document.querySelector('#save')?.textContent === 'Synced');
  await page.locator(`[data-view="${view}"]`).click();
  return page;
}
const writes = page => page.evaluate(() => window.__writes);
const field = (page, key) => page.locator(`#v-decisions [data-jkey="${key}"]`);

test('every page has an empty form and mode field, and nothing is written on load', { skip, timeout: 60000 }, async t => {
  const page = await openStudio(t);
  await field(page, 'form-diary1').waitFor();
  const n = await page.evaluate(() => fetch('data/review.json').then(r => r.json()).then(d => d.pages.length));
  assert.equal(await page.locator('#v-decisions .jrow').count(), n, 'one row per page of the notebook');
  const values = await page.locator('#v-decisions [data-jkey]').evaluateAll(els => els.map(e => e.value));
  assert.equal(values.length, 2 * n);
  assert.ok(values.every(v => v === ''), 'nothing is prefilled');
  assert.deepEqual(await page.locator('#jf-form-list option').evaluateAll(els => els.map(e => e.value)), ['free verse', 'blank verse', 'iambic', 'stress']);
  assert.deepEqual(await page.locator('#jf-mode-list option').evaluateAll(els => els.map(e => e.value)), ['aphorism', 'romantic', 'expressionist', 'modernist']);
  assert.equal(await field(page, 'form-diary2').getAttribute('list'), 'jf-form-list');
  await page.locator('[data-view="review"]').click();
  await page.locator('[data-view="decisions"]').click();
  assert.deepEqual(await writes(page), []);
});

test('entering a form saves form-<page> by the author; clearing it removes it', { skip, timeout: 60000 }, async t => {
  const page = await openStudio(t);
  const f = field(page, 'form-diary2');
  await f.fill('free verse');
  await f.press('Tab');
  await page.waitForFunction(() => window.__writes.length === 1);
  const [w] = await writes(page);
  assert.equal(w.coll, 'decisions');
  assert.equal(w.id, 'form-diary2');
  assert.equal(w.data.choice, 'free verse');
  assert.equal(w.data.by, 'author');
  assert.deepEqual(Object.keys(w.data).sort(), ['at', 'by', 'choice']);
  assert.equal(await page.evaluate(() => window.__state.decisions['form-diary2'].choice), 'free verse');
  // Leaving the field again without a change writes nothing.
  await f.focus(); await f.press('Tab');
  assert.equal((await writes(page)).length, 1);
  // A mode on another page is its own decision.
  const m = field(page, 'mode-diary3');
  await m.fill('  aphorism ');
  await m.press('Enter');
  await page.waitForFunction(() => window.__writes.length === 2);
  assert.deepEqual((await writes(page))[1].data.choice, 'aphorism');
  // Clearing deletes the decision: empty means null.
  await f.fill('');
  await f.press('Tab');
  await page.waitForFunction(() => window.__writes.length === 3);
  assert.deepEqual((await writes(page))[2], { coll: 'decisions', id: 'form-diary2', deleted: true });
  assert.equal(await page.evaluate(() => 'form-diary2' in window.__state.decisions), false);
  assert.equal(await page.evaluate(() => window.__writes.filter(x => x.id !== 'form-diary2' && x.id !== 'mode-diary3').length), 0);
});

test('a stored form shows in its field and writes nothing', { skip, timeout: 60000 }, async t => {
  const page = await openStudio(t, { seed: { 'form-diary4': { choice: 'blank verse', by: 'author', at: '2026-12-01T00:00:00Z' } } });
  await page.waitForFunction(() => document.querySelector('#v-decisions [data-jkey="form-diary4"]')?.value === 'blank verse');
  assert.equal(await field(page, 'mode-diary4').inputValue(), '');
  assert.deepEqual(await writes(page), []);
});

test('the Waiting control for the form of each page opens the section', { skip, timeout: 60000 }, async t => {
  const page = await openStudio(t, { view: 'waiting' });
  await page.locator('.wl-item[data-id="w253-form"] [data-go="decisions:sec-form"]').click();
  assert.equal(await page.locator('#v-decisions').isVisible(), true);
  assert.equal(await page.locator('#v-decisions [data-card="sec-form"]').evaluate(e => e.classList.contains('wl-flash')), true);
  assert.deepEqual(await writes(page), []);
});

test('phone width: no sideways scroll, the fields are full size', { skip, timeout: 60000 }, async t => {
  const page = await openStudio(t, { viewport: { width: 360, height: 780 } });
  await field(page, 'form-diary1').waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
  const hs = await page.locator('.jrow').first().locator('input').evaluateAll(els => els.map(e => e.getBoundingClientRect().height));
  assert.ok(hs.every(x => x >= 40), hs.join(','));
});
