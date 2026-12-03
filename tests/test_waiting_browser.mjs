// The Studio's Waiting tab in a real browser (issue #396, docs/waiting.md).
// studio/index.html is served from the checkout with data/waiting.json replaced
// by a fixture; window.claude is an in-memory stand-in (as in
// test_verify_flow_browser.mjs), so every write the page makes is recorded.
// The tab must write nothing: it only takes the author to where things are done.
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

const R = 'https://github.com/4444J99/journal-handwritten-web';
const iss = n => ({ kind: 'issue', issue: n, url: `${R}/issues/${n}` });
const src = { kind: 'ledger', url: `${R}/issues/41#issuecomment-1`, date: '2026-12-01' };
const FIXTURE = {
  schema: 'waiting/1',
  sources: { ledgers: [14, 28, 41], asks: null },
  items: [
    { id: 'w14-verify', issue: 14, record: 'rec-a', title: 'Review page', ask: 'Verify transcripts', needed: 'confirming each line in the Verify tab.', where: [{ kind: 'studio', view: 'verify' }, iss(14)], source: src },
    { id: 'w28-card', issue: 28, record: 'rec-b', title: 'Release plan', ask: 'Numbering', needed: 'Studio → Decisions → "Release numbering".', where: [{ kind: 'studio', view: 'decisions', card: 'release-numbering' }, iss(28)], source: src },
    { id: 'w28-batch', issue: 28, record: 'rec-b', title: 'Release plan', ask: 'File the batch', needed: 'Decide in Release → Copyright, then run `python3 release/copyright/make_deposit.py ID`.', where: [{ kind: 'studio', view: 'release', sub: 'copyright' }, { kind: 'command', command: 'python3 release/copyright/make_deposit.py ID' }, iss(28)], source: src },
    { id: 'w41-sheet', issue: 41, record: '', title: 'Accounts', ask: '', needed: 'D03 in `docs/audience/decisions.md`.', where: [{ kind: 'sheet', path: 'docs/audience/decisions.md', url: `${R}/blob/main/docs/audience/decisions.md` }, iss(41)], source: src },
    { id: 'w41-elsewhere', issue: 41, record: '', title: 'Accounts', ask: 'Handles', needed: 'Creating accounts is his.', where: [iss(41)], source: src },
  ],
};

const FAKE = String.raw`
(() => {
  const state = {};
  const subs = {};
  window.__writes = [];
  const snap = name => ({ docs: Object.entries(state[name] || {}).map(([id, v]) => ({ id, exists: true, data: () => JSON.parse(JSON.stringify(v)) })) });
  const fire = name => setTimeout(() => (subs[name] || []).forEach(cb => cb(snap(name))), 0);
  window.__refire = () => Object.keys(subs).forEach(fire); // a remote snapshot arrives; nothing is written
  const db = { collection: name => ({
    onSnapshot(cb) { (subs[name] = subs[name] || []).push(cb); fire(name); return () => {}; },
    doc: id => ({
      async set(v) { window.__writes.push({ coll: name, id }); (state[name] = state[name] || {})[id] = v; fire(name); },
      async delete() { window.__writes.push({ coll: name, id, deleted: true }); if (state[name]) delete state[name][id]; fire(name); },
    }),
  }) };
  const user = { can: async () => true };
  window.claude = { use: async name => name === 'db' ? db : name === 'user' ? user : null };
})();`;

function serve(fixture, reviewFixture = null) {
  const types = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css' };
  const server = http.createServer((req, res) => {
    const rel = decodeURIComponent(new URL(req.url, 'http://x').pathname).replace(/^\/+/, '') || 'index.html';
    if (rel === 'data/waiting.json') {
      if (fixture === 404) { res.statusCode = 404; return res.end(); }
      res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify(fixture));
    }
    if (rel === 'data/review.json' && reviewFixture) {
      res.setHeader('content-type', 'application/json'); return res.end(JSON.stringify(reviewFixture));
    }
    const file = rel.startsWith('img/spreads/') ? path.join(ROOT, 'site/img/s', path.basename(rel))
      : rel.startsWith('img/') && !rel.startsWith('img/thumbs/') ? path.join(ROOT, 'site/img/p', path.basename(rel))
      : path.join(STUDIO, rel);
    if (!file.startsWith(ROOT + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.statusCode = 404; return res.end(); }
    res.setHeader('content-type', types[path.extname(file)] || 'application/octet-stream');
    fs.createReadStream(file).pipe(res);
  });
  return new Promise(r => server.listen(0, '127.0.0.1', () => r(server)));
}

async function openWaiting(t, { fixture = FIXTURE, reviewFixture = null, viewport = { width: 1100, height: 900 }, before = null } = {}) {
  const server = await serve(fixture, reviewFixture);
  const ctx = await browser.newContext({ viewport });
  t.after(async () => { await ctx.close(); server.close(); });
  const base = 'http://127.0.0.1:' + server.address().port;
  await ctx.route('**/*', route => (route.request().url().startsWith(base) ? route.continue() : route.abort()));
  await ctx.addInitScript(() => { try { localStorage.clear(); } catch (e) { /* none */ } });
  await ctx.addInitScript(FAKE);
  if (before) await before(ctx);
  const page = await ctx.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  t.after(() => assert.deepEqual(errors, [], 'no uncaught page errors'));
  await page.goto(base + '/index.html');
  await page.waitForFunction(() => document.querySelector('#save')?.textContent === 'Synced');
  await page.locator('[data-view="waiting"]').click();
  return page;
}
const writes = page => page.evaluate(() => window.__writes.length);
const visibleView = page => page.evaluate(() => [...document.querySelectorAll('.view')].filter(s => !s.hidden).map(s => s.id));

test('lists every waiting item by record, with what is needed and where to do it', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t);
  await page.locator('#wl-sum').waitFor();
  assert.equal(await page.locator('#wl-sum').textContent(), '5 waiting in 3 records · 3 in the Studio');
  assert.deepEqual(await page.locator('.wl-rec').evaluateAll(els => els.map(e => e.dataset.issue)), ['14', '28', '41']);
  assert.deepEqual(await page.locator('.wl-item').evaluateAll(els => els.map(e => e.dataset.id)), FIXTURE.items.map(i => i.id));
  const batch = page.locator('.wl-item[data-id="w28-batch"]');
  assert.equal(await batch.locator('.wl-need code').textContent(), 'python3 release/copyright/make_deposit.py ID');
  assert.deepEqual(await batch.locator('.wl-go > *').evaluateAll(els => els.map(e => e.textContent)), ['Open Release → Copyright', 'Copy command', 'Open #28']);
  const sheet = page.locator('.wl-item[data-id="w41-sheet"] a[data-link="sheet"]');
  assert.equal(await sheet.getAttribute('href'), `${R}/blob/main/docs/audience/decisions.md`);
  assert.equal(await sheet.getAttribute('target'), '_blank');
  assert.equal(await page.locator('.wl-item .wl-src a').first().getAttribute('href'), src.url);
  assert.equal(await page.locator("#v-waiting").evaluate(e => /\bdone\b/i.test(e.textContent)), false, 'nothing on the screen says done');
  assert.equal(await writes(page), 0);
});

test('the verify control opens the next piece with lines to verify', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t);
  const b = page.locator('.wl-item[data-id="w14-verify"] [data-go="verify"]');
  assert.match(await b.textContent(), /^Verify next lines \(\d+ left\)$/);
  await b.click();
  assert.deepEqual(await visibleView(page), ['v-verify']);
  await page.locator('#vf-read').waitFor();
  assert.ok(await page.locator('#vf-read').getAttribute('data-id'), 'a line is up for verification');
  assert.equal(await writes(page), 0, 'opening the line confirms nothing');
});

test('the decision control opens the card itself', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t);
  await page.locator('.wl-item[data-id="w28-card"] [data-go="decisions:release-numbering"]').click();
  assert.deepEqual(await visibleView(page), ['v-decisions']);
  const card = page.locator('#v-decisions [data-card="release-numbering"]');
  assert.equal(await card.evaluate(e => e.classList.contains('wl-flash')), true);
  // In view below the sticky header (the page may be too short to bring it to the very top).
  const [top, bottom, hdr, vh] = await card.evaluate(e => { const r = e.getBoundingClientRect(); return [r.top, r.bottom, document.querySelector('.top').getBoundingClientRect().bottom, innerHeight]; });
  assert.ok(top >= hdr && bottom <= vh, `the card is on screen below the header (top ${top}, bottom ${bottom}, header ${hdr}, viewport ${vh})`);
  assert.equal(await writes(page), 0);
});

test('the release control opens the right section', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t);
  await page.locator('.wl-item[data-id="w28-batch"] [data-go="release:copyright"]').click();
  assert.deepEqual(await visibleView(page), ['v-release']);
  assert.equal(await page.locator('#v-release .rnav button[aria-selected="true"]').textContent(), 'Copyright');
  assert.equal(await writes(page), 0);
});

test('filters narrow the list and are remembered', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t);
  await page.locator('.wl-filter [data-filter="elsewhere"]').click();
  assert.deepEqual(await page.locator('.wl-item').evaluateAll(els => els.map(e => e.dataset.id)), ['w41-elsewhere']);
  await page.locator('[data-view="review"]').click();
  await page.locator('[data-view="waiting"]').click();
  assert.equal(await page.locator('.wl-filter [aria-pressed="true"]').textContent(), 'Elsewhere');
  await page.locator('.wl-filter [data-filter="studio"]').click();
  assert.equal(await page.locator('.wl-item').count(), 3);
});

test('a missing or malformed file says so instead of showing a list', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t, { fixture: 404 });
  await page.locator('#v-waiting .err').waitFor();
  assert.equal(await page.locator('#v-waiting .err').textContent(), 'Could not load data/waiting.json');
  const bad = structuredClone(FIXTURE); bad.items[0].done = true;
  const page2 = await openWaiting(t, { fixture: bad });
  await page2.locator('#v-waiting .err').waitFor();
  assert.match(await page2.locator('#v-waiting .err').textContent(), /done\/status/);
});

test('phone width: no sideways scroll, controls are 44 px tall', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t, { viewport: { width: 360, height: 780 } });
  await page.locator('#wl-sum').waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
  const hs = await page.locator('.wl-go .btn').evaluateAll(els => els.map(e => e.getBoundingClientRect().height));
  assert.ok(hs.every(x => x >= 44), hs.join(','));
});

// JHW #409: the author lifts a copied-passage hold in Decisions (quoted-<page> = post).
test('Decisions lists the pages with copied passages, and Post writes quoted-<page>', { skip, timeout: 60000 }, async t => {
  const review = JSON.parse(fs.readFileSync(path.join(STUDIO, 'data', 'review.json'), 'utf8'));
  const expected = [];
  for (const pg of review.pages) {
    const sources = [];
    for (const b of pg.blocks) for (const l of b.lines || []) for (const m of String(l.tx).matchAll(/\[\[quoted passage:\s*([^\]]*?)\s*\]\]/g)) {
      const s = m[1].split(';')[0].trim(); if (s && !sources.includes(s)) sources.push(s);
    }
    if (sources.length) expected.push({ page: pg.id, sources });
  }
  assert.ok(expected.length > 0);
  const page = await openWaiting(t);
  await page.locator('[data-view="decisions"]').click();
  const sec = page.locator('#v-decisions [data-card="sec-quoted"]');
  await sec.waitFor();
  assert.deepEqual(await page.locator('#v-decisions .dbody[data-key^="quoted-"]').evaluateAll(els => els.map(e => e.dataset.key)),
    expected.map(q => 'quoted-' + q.page));
  const first = page.locator(`#v-decisions .vis[data-page="${expected[0].page}"]`);
  assert.deepEqual(await first.locator('.qsrc').allTextContents(), expected[0].sources);
  assert.equal(await writes(page), 0, 'nothing is written on load');
  assert.equal(await first.locator('.choice[aria-pressed="true"]').count(), 0, 'nothing is preselected');
  await first.locator('.choice[data-v="post"]').click();
  const w = await page.evaluate(() => window.__writes);
  assert.deepEqual(w, [{ coll: 'decisions', id: 'quoted-' + expected[0].page }]);
  await page.waitForFunction(k => document.querySelector(`.dbody[data-key="${k}"] .choice[data-v="post"]`)?.getAttribute('aria-pressed') === 'true',
    'quoted-' + expected[0].page);
});

test('copied passages show their own scan regions and line coordinates without choosing', { skip, timeout: 60000 }, async t => {
  const review = JSON.parse(fs.readFileSync(path.join(STUDIO, 'data', 'review.json'), 'utf8'));
  const pg = review.pages.find(p => p.id === 'diary2');
  pg.blocks[1].lines = [
    { id: 'diary2-1-0', tx: '[[quoted passage: Fixture source one]]', box: [.1, .2, .6, .3] },
    { id: 'diary2-1-1', tx: '[[quoted passage: Fixture source two]]', box: null,
      sourceAnchor: { status: 'unavailable', reason: 'no-source-line-geometry' } },
  ];
  const page = await openWaiting(t, { reviewFixture: review });
  await page.locator('[data-view="decisions"]').click();
  const row = page.locator('#v-decisions .vis[data-page="diary2"]');
  await row.waitFor();
  assert.deepEqual(await row.locator('.qpass').evaluateAll(els => els.map(e => ({ line: e.dataset.line, box: e.dataset.box }))), [
    { line: 'diary2-1-0', box: '0.1,0.2,0.6,0.3' },
    { line: 'diary2-1-1', box: '' },
  ]);
  assert.equal(await row.locator('.qcrop').count(), 2);
  assert.equal(await row.locator('.qcrop[data-box="0.1,0.2,0.6,0.3"]').count(), 1);
  assert.equal(await row.locator('.qcrop .zoomhint').textContent(), 'no region');
  assert.equal(await row.locator('.choice[aria-pressed="true"]').count(), 0);
  // Keyboard: Enter on the positioned region opens the scan with that region highlighted,
  // Space on the region-less crop opens the page.
  for (const [sel, key, hl] of [['.qcrop[data-box]', 'Enter', 1], ['.qcrop:not([data-box])', ' ', 0]]) {
    await row.locator(sel).focus();
    await page.keyboard.press(key === ' ' ? 'Space' : key);
    await page.locator('#viewer:not([hidden])').waitFor();
    assert.equal(await page.locator('#viewer-wrap .hl').count(), hl, `${key} on ${sel}`);
    await page.keyboard.press('Escape');
    await page.locator('#viewer').waitFor({ state: 'hidden' });
  }
  assert.equal(await writes(page), 0);
});

test('docs/decisions.md Left open items (#422): merged ones show the item, standalone ones link the digest', { skip, timeout: 60000 }, async t => {
  const fx = structuredClone(FIXTURE);
  fx.sources.decisions = 'docs/decisions.md';
  fx.items[4].left_open = [{ n: 22, text: 'Name, handles and domain beyond the account (#41, #51).', issues: [41, 51] }];
  fx.items[4].where.push({ ...iss(51), from: 'left_open' });
  const lo = { n: 9, text: 'Sharpness: one of three approaches (#207).', issues: [207] };
  fx.items.push({ id: 'd9-a', issue: 207, record: '', title: '', ask: 'Left open 9', needed: lo.text, left_open: [lo],
    where: [{ kind: 'sheet', path: 'tools/sharpness_options.py', url: `${R}/blob/main/tools/sharpness_options.py` }, iss(207)],
    source: { kind: 'decisions', url: `${R}/blob/main/docs/decisions.md`, date: '' } });
  const page = await openWaiting(t, { fixture: fx });
  await page.locator('#wl-sum').waitFor();
  const merged = page.locator('.wl-item[data-id="w41-elsewhere"]');
  assert.equal(await merged.locator('.wl-lo').textContent(), 'Left open 22: Name, handles and domain beyond the account (#41, #51).');
  assert.deepEqual(await merged.locator('.wl-go > *').evaluateAll(els => els.map(e => e.textContent)), ['Open #41', 'Open #51']);
  const own = page.locator('.wl-item[data-id="d9-a"]');
  assert.equal(await own.locator('.wl-ask').textContent(), 'Left open 9');
  assert.equal(await own.locator('.wl-lo').count(), 0, 'the item text is not shown twice');
  assert.deepEqual(await own.locator('.wl-go > *').evaluateAll(els => els.map(e => e.textContent)), ['Open tools/sharpness_options.py', 'Open #207']);
  assert.equal(await own.locator('.wl-src a').textContent(), 'docs/decisions.md, Left open 9');
  assert.equal(await own.locator('.wl-src a').getAttribute('href'), `${R}/blob/main/docs/decisions.md`);
  assert.equal(await writes(page), 0);
});

test('a refresh or a filter press keeps keyboard focus on the same Waiting control', { skip, timeout: 60000 }, async t => {
  const page = await openWaiting(t);
  await page.locator('#wl-sum').waitFor();
  const focused = () => page.evaluate(() => {
    const a = document.activeElement, box = a && a.closest('.wl-item');
    return { item: box ? box.dataset.id : null, filter: a && a.dataset ? a.dataset.filter || null : null, text: a ? a.textContent : null };
  });
  await page.locator('.wl-item[data-id="w28-batch"] .wl-go > *').nth(1).focus();
  const before = await focused();
  assert.deepEqual(before, { item: 'w28-batch', filter: null, text: 'Copy command' });
  const old = await page.evaluateHandle(() => document.activeElement);
  await page.evaluate(() => window.__refire()); // a remote snapshot update: the page schedules a refresh
  await page.waitForFunction(e => !e.isConnected, old); // the view was rebuilt
  assert.deepEqual(await focused(), before, 'focus is back on the matching control');
  const filter = page.locator('.wl-filter button').nth(1);
  const key = await filter.getAttribute('data-filter');
  await filter.focus();
  await page.keyboard.press('Enter');
  assert.deepEqual(await focused(), { item: null, filter: key, text: await page.locator(`.wl-filter [data-filter="${key}"]`).textContent() });
  assert.equal(await writes(page), 0);
});

test('a refresh during the first Waiting load waits on that load instead of fetching again', { skip, timeout: 60000 }, async t => {
  let fetches = 0;
  const page = await openWaiting(t, { before: ctx => ctx.route('**/data/waiting.json', async route => {
    // The first fetch is slow and succeeds; any second fetch would fail and, before the fix, replace the data with an error.
    if (++fetches === 1) { await new Promise(r => setTimeout(r, 800)); return route.fulfill({ contentType: 'application/json', body: JSON.stringify(FIXTURE) }); }
    return route.fulfill({ status: 500, body: '' });
  }) });
  await page.locator('#v-waiting .empty-note').waitFor(); // still loading
  for (let i = 0; i < 3; i++) { await page.evaluate(() => window.__refire()); await page.waitForTimeout(50); }
  await page.locator('#wl-sum').waitFor();
  await page.evaluate(() => window.__refire());
  await page.waitForTimeout(300);
  assert.equal(await page.locator('#v-waiting .err').count(), 0, 'no load error replaces the loaded data');
  assert.equal(await page.locator('#wl-sum').textContent(), '5 waiting in 3 records · 3 in the Studio');
  assert.equal(fetches, 1, 'one fetch of data/waiting.json');
  assert.equal(await writes(page), 0);
});
