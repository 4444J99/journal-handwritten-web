// The reader on emulated iPhones (issue #14, "real-iPhone test of the merged
// piece"). site/index.html is served from the checkout and opened in headless
// Chromium under Playwright's iPhone descriptors (viewport, device pixel ratio,
// touch, coarse pointer, mobile user agent). This covers what emulation can
// establish; docs/phone-acceptance.md lists what only a physical iPhone can.
// Checks, on each device:
//   - the page loads with no script error, failed request or error response;
//   - nothing scrolls sideways and the canvas fills the screen;
//   - the work is shown alone: the only visible DOM text is the menu
//     launcher's own label, and the menu dialog is hidden (CLAUDE.md);
//   - the launcher sits wholly on screen and is at least 44 by 44 CSS pixels;
//   - a tap opens the menu wholly on screen, a tap on its close button hides
//     it again and returns focus to the launcher.
// No poem text is read or printed. Skipped, visibly, when Playwright or its
// Chromium is missing.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import http from 'node:http';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import silentBrowser from '../tools/silent_browser.cjs';

const { silentLaunch } = silentBrowser;
const require = createRequire(import.meta.url);
const SITE = path.join(path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'), 'site') + path.sep;

// Smallest current screen, the common size, landscape, and the largest.
export const DEVICES = ['iPhone SE', 'iPhone 13', 'iPhone 13 landscape', 'iPhone 15 Pro Max'];
export const MIN_TARGET = 44; // Apple's minimum comfortable touch target, in points (= CSS pixels).

let pw = null;
try { pw = require('playwright'); } catch { pw = null; }
let browser = null, skip = pw ? false : 'playwright not installed';
if (pw) {
  try { browser = await silentLaunch(pw.chromium, { headless: true }); }
  catch (e) { skip = 'Chromium did not launch: ' + String(e.message).split('\n')[0]; }
}

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json',
  '.css': 'text/css', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml', '.webp': 'image/webp' };

let server = null, base = '';
async function serve() {
  server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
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

// Rectangle of an element, and whether it lies wholly inside the viewport.
function boxOf(selector) {
  const el = document.querySelector(selector);
  if (!el) return null;
  const b = el.getBoundingClientRect(), cs = getComputedStyle(el);
  return { x: b.x, y: b.y, w: b.width, h: b.height, hidden: el.hidden, display: cs.display,
    inside: b.width > 0 && b.height > 0 && b.left >= 0 && b.top >= 0 && b.right <= innerWidth + 0.5 && b.bottom <= innerHeight + 0.5 };
}

// Every text node a viewer can see: non-empty, laid out on screen, visible and not transparent.
// Returns only the owning element's id or tag and the text length, never the text.
function visibleText() {
  const out = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.textContent.trim()) continue;
    const el = n.parentElement;
    if (!el || el.closest('script,style,svg,template')) continue;
    const range = document.createRange(); range.selectNodeContents(n);
    const onScreen = [...range.getClientRects()].some(r => r.width > 0 && r.height > 0 && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight);
    if (!onScreen) continue;
    let hidden = false;
    for (let e = el; e; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.visibility !== 'visible' || Number(cs.opacity) === 0) { hidden = true; break; } }
    if (!hidden) out.push({ owner: el.id || el.className || el.tagName, closest: el.closest('#b-menu') ? 'b-menu' : '', length: n.textContent.trim().length });
  }
  return out;
}

for (const name of DEVICES) {
  test(`reader on ${name}: loads clean, shows the work alone, menu opens and closes by tap`, { skip, timeout: 60000 }, async () => {
    if (!server) await serve();
    const device = pw.devices[name];
    assert.ok(device, `Playwright knows the device ${name}`);
    const context = await browser.newContext({ ...device });
    const page = await context.newPage();
    const problems = [];
    page.on('pageerror', e => problems.push('page error: ' + String(e.message).split('\n')[0]));
    page.on('console', m => { if (m.type() === 'error') problems.push('console error: ' + m.text().split('\n')[0]); });
    page.on('requestfailed', r => problems.push('request failed: ' + new URL(r.url()).pathname));
    page.on('response', r => { if (r.status() >= 400) problems.push(r.status() + ': ' + new URL(r.url()).pathname); });
    try {
      await page.goto(base, { waitUntil: 'networkidle' });
      await page.waitForFunction(() => document.readyState === 'complete');
      await page.waitForTimeout(800);

      const env = await page.evaluate(() => ({ coarse: matchMedia('(pointer: coarse)').matches, touch: navigator.maxTouchPoints > 0,
        iw: innerWidth, ih: innerHeight, sw: document.scrollingElement.scrollWidth }));
      assert.ok(env.coarse && env.touch, 'the page sees a touch screen with a coarse pointer');
      assert.ok(env.sw <= env.iw, `nothing scrolls sideways (scroll width ${env.sw}, viewport ${env.iw})`);

      const canvas = await page.evaluate(boxOf, '#cv');
      assert.ok(canvas && canvas.w >= env.iw - 1 && canvas.h >= env.ih - 1, 'the canvas fills the screen');

      const text = await page.evaluate(visibleText);
      assert.deepEqual(text.filter(t => t.closest !== 'b-menu'), [], 'no text is visible at rest except the menu launcher label');

      const closed = await page.evaluate(boxOf, '#ov');
      assert.ok(closed.hidden && closed.display === 'none', 'the menu is hidden until tapped');

      const launcher = await page.evaluate(boxOf, '#b-menu');
      assert.ok(launcher.inside, 'the menu launcher is wholly on screen');
      assert.ok(launcher.w >= MIN_TARGET && launcher.h >= MIN_TARGET, `the launcher is a ${MIN_TARGET}px touch target (${launcher.w}x${launcher.h})`);

      await page.tap('#b-menu');
      await page.waitForFunction(() => !document.querySelector('#ov').hidden);
      const open = await page.evaluate(boxOf, '#ov');
      assert.ok(open.inside, 'the open menu lies wholly on screen');
      assert.equal(await page.getAttribute('#b-menu', 'aria-expanded'), 'true');
      const closeButton = await page.evaluate(boxOf, '#menu-close');
      assert.ok(closeButton.inside, 'the close button is on screen');
      assert.ok(await page.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth), 'the open menu does not scroll sideways');

      await page.tap('#menu-close');
      await page.waitForFunction(() => document.querySelector('#ov').hidden);
      assert.equal(await page.getAttribute('#b-menu', 'aria-expanded'), 'false');
      assert.equal(await page.evaluate(() => document.activeElement && document.activeElement.id), 'b-menu', 'focus returns to the launcher');

      assert.deepEqual(problems, [], 'no script error, failed request or error response');
    } finally {
      await context.close();
    }
  });
}
