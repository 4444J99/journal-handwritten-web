// An erasure version on the scan (journal-handwritten-web #416), in headless
// Chromium. site/ is served from the checkout; data/j.json is answered with
// the fixture build (tests/fixtures/erasure: site's j.json plus one erasure
// version of p001 that keeps blocks 0, 2, 4 of diary1). site/ is not written.
// Checks:
//   - with the erasure in view on the scan, every dropped line's box is
//     covered by a mask and no kept line's box is touched by one;
//   - the facsimile dialog's scan carries the same masks over the image;
//   - the canvas masks exactly the dropped lines, in the book and after it closes;
//   - switching to the original version removes every mask;
//   - the same holds on a phone and with reduced motion, with no script
//     error, failed request or error response.
// Ids and boxes only; no poem text is read or printed. Skipped, visibly,
// when Playwright or its Chromium is missing.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import silentBrowser from '../tools/silent_browser.cjs';
import { FIXTURE, fixtureJSON } from './fixtures/erasure/build.mjs';

const { silentLaunch } = silentBrowser;
const require = createRequire(import.meta.url);
const SITE = path.join(path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'), 'site') + path.sep;

let pw = null;
try { pw = require('playwright'); } catch { pw = null; }
let browser = null, skip = pw ? false : 'playwright not installed';
if (pw) {
  try { browser = await silentLaunch(pw.chromium, { headless: true }); }
  catch (e) { skip = 'Chromium did not launch: ' + String(e.message).split('\n')[0]; }
}

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json',
  '.css': 'text/css', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml', '.webp': 'image/webp' };
const J = fixtureJSON();
let server = null, base = '';
async function serve() {
  server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    if (url.pathname === '/data/j.json') { res.setHeader('content-type', 'application/json'); res.end(J); return; }
    const file = path.normalize(path.join(SITE, decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
    if (!file.startsWith(SITE)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  base = 'http://127.0.0.1:' + server.address().port + '/';
}
test.after(async () => {
  if (browser) await browser.close();
  if (server) await new Promise(r => server.close(r));
});

const PAGE = 'diary1';
const key = id => id.slice(PAGE.length + 1); // "diary1-1-0" -> "1-0"
const DROPPED = FIXTURE.dropped.map(key), KEPT = FIXTURE.kept.map(key);

// For the book leaf of the page: each line box (from the reader's own line
// rects) and whether a mask covers it, touches it, or neither. Boxes only.
function leafCoverage(pid) {
  const leaf = document.querySelector(`#book .leaf[data-pid="${pid}"]`);
  if (!leaf) return null;
  const masks = [...leaf.querySelectorAll('svg.erm rect.er-mask')].map(r => ({ k: r.dataset.erased, b: r.getBoundingClientRect() }));
  const lines = {};
  for (const r of leaf.querySelectorAll('svg:not(.erm) rect[data-k]')) {
    const b = r.getBoundingClientRect();
    const covered = masks.some(m => m.b.left <= b.left + .5 && m.b.top <= b.top + .5 && m.b.right >= b.right - .5 && m.b.bottom >= b.bottom - .5);
    // A kept line counts as touched when a mask overlaps its middle band (boxes of
    // neighbouring lines may share an edge, so the band is the centre 60%).
    const top = b.top + b.height * .2, bottom = b.bottom - b.height * .2;
    const touched = masks.some(m => m.b.left < b.right && m.b.right > b.left && m.b.top < bottom && m.b.bottom > top);
    lines[r.dataset.k] = { covered, touched, w: b.width, h: b.height };
  }
  const style = masks.length ? (() => { const r = leaf.querySelector('svg.erm rect.er-mask'); const cs = getComputedStyle(r); return { fill: cs.fill, opacity: cs.opacity }; })() : null;
  return { masks: masks.map(m => m.k), lines, style };
}

async function openErasure(page) {
  await page.goto(base + '#piece/' + FIXTURE.piece + '/' + FIXTURE.version.id, { waitUntil: 'networkidle' });
  await page.waitForFunction(pid => window.__jc?.booted && document.querySelector(`#book [data-pid="${pid}"]`), PAGE, { timeout: 30000 });
  await page.evaluate(() => document.querySelector('[data-v="scan"]').click());
  await page.waitForFunction(pid => document.querySelector(`#book .leaf[data-pid="${pid}"] svg.erm`), PAGE);
}

function checkMasked(cov) {
  assert.ok(cov, 'the scan leaf of the page is shown');
  assert.deepEqual([...cov.masks].sort(), [...DROPPED].sort(), 'one mask per dropped line, no others');
  for (const k of DROPPED) { assert.ok(cov.lines[k], 'dropped line ' + k + ' has a box'); assert.ok(cov.lines[k].covered, 'dropped line ' + k + ' is covered'); }
  for (const k of KEPT) { assert.ok(cov.lines[k], 'kept line ' + k + ' has a box'); assert.ok(!cov.lines[k].touched, 'kept line ' + k + ' is not masked'); }
  assert.notEqual(cov.style.fill, 'none'); assert.equal(cov.style.opacity, '1');
}

const CASES = [
  { name: 'desktop', ctx: { viewport: { width: 1280, height: 900 } } },
  { name: 'phone, reduced motion', ctx: { ...(pw ? pw.devices['iPhone 13'] : {}), reducedMotion: 'reduce' } },
];

for (const c of CASES) {
  test(`erasure masks on the scan (${c.name}): dropped lines covered, kept lines clear, original clears all`, { skip, timeout: 90000 }, async () => {
    if (!server) await serve();
    const context = await browser.newContext(c.ctx);
    const page = await context.newPage();
    const problems = [];
    page.on('pageerror', e => problems.push('page error: ' + String(e.message).split('\n')[0]));
    page.on('console', m => { if (m.type() === 'error') problems.push('console error: ' + m.text().split('\n')[0]); });
    page.on('requestfailed', r => problems.push('request failed: ' + new URL(r.url()).pathname));
    page.on('response', r => { if (r.status() >= 400) problems.push(r.status() + ': ' + new URL(r.url()).pathname); });
    try {
      await openErasure(page);
      checkMasked(await page.evaluate(leafCoverage, PAGE));
      assert.ok(await page.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth), 'nothing scrolls sideways');

      // Study view: the masks show there too and never take a tap from the line under them.
      await page.evaluate(() => document.querySelector('[data-v="study"]').click());
      await page.waitForFunction(() => document.querySelector('.study .leaf svg.erm rect.er-mask'), null, { timeout: 10000 });
      const hits = await page.evaluate(() => [...document.querySelectorAll('.study .leaf svg.erm rect.er-mask')].map(m => {
        const b = m.getBoundingClientRect(), el = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
        return { masked: m.dataset.erased, hit: el && el.closest('svg.erm') ? 'mask' : (el && el.dataset ? el.dataset.k || el.tagName : null) };
      }));
      assert.ok(hits.length > 0, 'the study scan carries masks');
      for (const h of hits) assert.notEqual(h.hit, 'mask', 'a tap on masked line ' + h.masked + ' reaches the page, not the mask');
      await page.evaluate(() => document.querySelector('[data-v="scan"]').click());
      await page.waitForFunction(pid => document.querySelector(`#book .leaf[data-pid="${pid}"] svg.erm`), PAGE);

      // The version control names the erasure as the version in view.
      const cur = await page.evaluate(() => document.querySelector('#vdots button[aria-current="true"]')?.getAttribute('aria-label') || '');
      assert.match(cur, /, erasure\b/, 'the current version control is the erasure');

      // The canvas draw path masks exactly the dropped lines.
      const er = await page.evaluate(() => window.__jc.erasure());
      assert.equal(er.versionId, FIXTURE.version.id);
      assert.deepEqual([...er.masked].sort(), [...FIXTURE.dropped].sort());

      // Facsimile dialog: the scan carries the masks over the image.
      if (await page.evaluate(() => window.__jc.facsReady())) {
        await page.evaluate(() => window.__jc.openFacsimile('scan'));
        await page.waitForFunction(() => document.querySelector('#fx-panel-scan svg.erm'), null, { timeout: 10000 });
        const fx = await page.evaluate(() => {
          const img = document.querySelector('#fx-panel-scan img.fx-scan'), svg = document.querySelector('#fx-panel-scan svg.erm');
          const a = img.getBoundingClientRect(), b = svg.getBoundingClientRect();
          return { n: svg.querySelectorAll('rect.er-mask').length, dx: Math.abs(a.left - b.left) + Math.abs(a.top - b.top), dw: Math.abs(a.width - b.width) + Math.abs(a.height - b.height) };
        });
        assert.equal(fx.n, DROPPED.length, 'one facsimile mask per dropped line');
        assert.ok(fx.dx < 1.5 && fx.dw < 1.5, 'the facsimile overlay lies over the scan image');
        await page.keyboard.press('Escape');
        await page.waitForFunction(() => !document.querySelector('.fx-dialog[open]'), null, { timeout: 5000 }).catch(() => {});
      }

      // Switch to the original version: every mask goes.
      // The source version is the piece's first (Version 1); its control is pressed as a reader would.
      await page.evaluate(() => document.querySelector('#vdots button[data-vi="0"]').click());
      await page.waitForFunction(() => !document.querySelector('svg.erm'));
      assert.doesNotMatch(await page.evaluate(() => document.querySelector('#vdots button[aria-current="true"]')?.getAttribute('aria-label') || ''), /erasure/);
      const after = await page.evaluate(leafCoverage, PAGE);
      assert.deepEqual(after.masks, [], 'no mask on the original version');
      assert.deepEqual((await page.evaluate(() => window.__jc.erasure())).masked, []);
      assert.ok(!await page.evaluate(() => document.body.classList.contains('erased')));

      // Back to the erasure by its link, then close the book: the canvas keeps masking the dropped lines.
      await page.evaluate(h => { location.hash = h; }, '#piece/' + FIXTURE.piece + '/' + FIXTURE.version.id);
      await page.waitForFunction(() => window.__jc.erasure().masked.length > 0, null, { timeout: 10000 });
      await page.evaluate(() => { window.__noDrift = true; document.getElementById('b-side-canvas').click(); });
      await page.waitForFunction(() => window.__jc.side === 'canvas', null, { timeout: 10000 });
      await page.waitForTimeout(1200);
      const cv = await page.evaluate(() => window.__jc.erasure());
      assert.equal(cv.versionId, FIXTURE.version.id, 'the canvas keeps the erasure in view');
      assert.deepEqual([...cv.masked].sort(), [...FIXTURE.dropped].sort(), 'the canvas masks exactly the dropped lines');

      assert.deepEqual(problems, [], 'no script error, failed request or error response');
    } finally {
      await context.close();
    }
  });
}

// Study view's original spread draws the page at its crop (sp.cb) inside the
// 3300 x 2550 spread; a mask must follow the page box there. The fixture page
// has no spread image, so this case serves one (an existing spread file) for it.
test('erasure masks follow the page crop on an original spread', { skip, timeout: 90000 }, async () => {
  if (!server) await serve();
  const j = JSON.parse(J), pg = j.pages.find(p => p.id === PAGE);
  pg.sp = { ...pg.sp, f: 'diary37' };
  const cb = pg.sp.cb;
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  await page.route('**/data/j.json', r => r.fulfill({ contentType: 'application/json', body: JSON.stringify(j) }));
  try {
    await openErasure(page);
    await page.evaluate(() => document.querySelector('[data-v="study"]').click());
    await page.evaluate(() => document.getElementById('b-spread').click());
    await page.waitForFunction(() => document.querySelector('.study .leaf[data-spread] svg.erm'), null, { timeout: 10000 });
    const got = await page.evaluate(() => {
      const leaf = document.querySelector('.study .leaf[data-spread]'), L = leaf.getBoundingClientRect();
      return [...leaf.querySelectorAll('svg.erm rect.er-mask')].map(m => { const b = m.getBoundingClientRect();
        return { k: m.dataset.erased, x: (b.left - L.left) / L.width, y: (b.top - L.top) / L.height, w: b.width / L.width, h: b.height / L.height }; });
    });
    assert.deepEqual(got.map(g => g.k).sort(), [...DROPPED].sort());
    for (const g of got) {
      const [b, l] = g.k.split('-').map(Number), e = pg.x.find(x => x[0] === b && x[1] === l);
      const ex = (cb[0] + e[2] * (cb[2] - cb[0])) / 3300, ey = (cb[1] + e[3] * (cb[3] - cb[1])) / 2550;
      const ew = (e[4] - e[2]) * (cb[2] - cb[0]) / 3300, eh = (e[5] - e[3]) * (cb[3] - cb[1]) / 2550;
      for (const [a, z] of [[g.x, ex], [g.y, ey], [g.w, ew], [g.h, eh]]) assert.ok(Math.abs(a - z) < 0.002, `mask ${g.k} sits on its page box in the spread`);
    }
  } finally {
    await context.close();
  }
});
