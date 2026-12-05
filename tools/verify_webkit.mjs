#!/usr/bin/env node
// A WebKit pass of the reader on phone viewports (issue #555). A stand-in for Safari on an iPhone, not a
// replacement for the author's own device check (docs/plan.md keeps "tested on a real iPhone" as the author's).
//
//   node tools/verify_webkit.mjs [--engine webkit|chromium] [--json-out FILE] [--site DIR]
//
// Serves site/ on 127.0.0.1, opens the reader with Playwright in each of the six phone viewports of
// tests/reader-phone-viewports.test.mjs (360, 390, 430 px wide, portrait and landscape; touch, 3x) and, for each,
// in light and dark. It records, per cell: that the reader booted, console errors, page errors and failed requests,
// sideways page scroll, the controls smaller than 44 px (journal page, open menu, facsimile tabs), the launcher
// opening and closing by tap and Esc, and the page's own scale. --engine chromium runs the same cells in Chromium so
// the two can be compared (tools/verify_webkit.mjs --engine chromium).
//
// What it cannot do: safe-area insets (no WebKit or Playwright emulation), real pinch (the phone-viewports suite
// drives Chrome's touch protocol), Safari's own chrome. Those stay with the phone-viewports suite and the author's device.
//
// Exit status: 0 every cell clean, 1 a cell failed, 3 skipped (Playwright or the engine's browser is missing; the
// reason is printed and written to --json-out). No poem text is read or written: only layout facts.
import http from 'node:http';
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import silentBrowser from './silent_browser.cjs';
const { silentLaunch } = silentBrowser;

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = (n, d) => { const i = argv.indexOf(n); return i >= 0 && argv[i + 1] !== undefined ? argv[i + 1] : d; };
const ENGINE = opt('--engine', 'webkit');
const OUT = opt('--json-out', null);
const SITE = path.resolve(opt('--site', path.join(HERE, '..', 'site')));

export const WIDTHS = [360, 390, 430];
const HEIGHT = { 360: 780, 390: 844, 430: 932 };
export const VIEWPORTS = WIDTHS.flatMap(w => [
  { name: `${w} portrait`, width: w, height: HEIGHT[w] },
  { name: `${w} landscape`, width: HEIGHT[w], height: w },
]);
const SCHEMES = ['light', 'dark'];
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
  '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml' };

async function finish(report, code) {
  if (OUT) await fsp.writeFile(OUT, JSON.stringify(report, null, 2) + '\n');
  process.stdout.write(JSON.stringify({ engine: report.engine, skipped: report.skipped || null, ok: report.ok, cells: (report.cells || []).length }) + '\n');
  process.exit(code);
}
const skip = reason => finish({ engine: ENGINE, skipped: reason, ok: null, cells: [] }, 3);

let playwright;
try { playwright = createRequire(import.meta.url)('playwright'); }
catch { await skip('the playwright package is not installed (npm install --no-save playwright)'); }
if (!['webkit', 'chromium'].includes(ENGINE)) { process.stderr.write(`unknown engine ${ENGINE} (webkit or chromium)\n`); process.exit(2); }
const type = playwright[ENGINE];
let exe = null;
try { exe = type.executablePath(); } catch {}
if (!exe || !fs.existsSync(exe)) await skip(`${ENGINE} is not installed here (npx playwright install ${ENGINE})`);

// In the page: the controls a reader taps (as tests/reader-phone-viewports.test.mjs counts them: inline poem words excluded).
const AUDIT = `(() => {
  const W = innerWidth, root = document.querySelector('dialog[open]') || document;
  const out = { W, scrollWidth: document.documentElement.scrollWidth, bodyScrollWidth: document.body.scrollWidth,
    pageScale: visualViewport ? visualViewport.scale : 1, small: [], count: 0 };
  for (const el of root.querySelectorAll('button, a[href], input, select, textarea, [role=tab], [role=slider], summary, [data-note-mark]')) {
    if (el.closest('.vc-w') || el.matches('.vc-w')) continue;
    const b = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (b.width === 0 || b.height === 0 || cs.visibility === 'hidden' || cs.pointerEvents === 'none' || el.closest('[hidden]')) continue;
    let r = { left: b.left, top: b.top, right: b.right, bottom: b.bottom };
    for (let a = el.parentElement; a; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
      const q = a.getBoundingClientRect();
      r = { left: Math.max(r.left, q.left), top: Math.max(r.top, q.top), right: Math.min(r.right, q.right), bottom: Math.min(r.bottom, q.bottom) };
    }
    r = { left: Math.max(r.left, 0), top: Math.max(r.top, 0), right: Math.min(r.right, innerWidth), bottom: Math.min(r.bottom, innerHeight) };
    if (r.right - r.left < 1 || r.bottom - r.top < 1) continue;
    out.count++;
    let tw = b.width, th = b.height;
    const after = getComputedStyle(el, '::after');
    if (after.content !== 'none' && after.position === 'absolute') { tw = Math.max(tw, parseFloat(after.width) || 0); th = Math.max(th, parseFloat(after.height) || 0); }
    if (tw < 43.5 || th < 43.5) out.small.push((el.id ? '#' + el.id : el.tagName.toLowerCase()) + ' ' + Math.round(tw) + 'x' + Math.round(th));
  }
  return out;
})()`;

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://x');
  const file = path.normalize(path.join(SITE, decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
  if (file !== SITE && !file.startsWith(SITE + path.sep)) { res.writeHead(403); res.end(); return; }
  try { const body = await fsp.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
  catch { res.writeHead(404); res.end(); }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}/`;

const data = JSON.parse(fs.readFileSync(path.join(SITE, 'data', 'j.json'), 'utf8'));
const cards = JSON.parse(fs.readFileSync(path.join(SITE, 'data', 'cards.json'), 'utf8'));
const journalPage = data.pages[0].id;
// The widest scan in the facsimile index (as the phone-viewports suite picks it); the page id is the key of cards.pages.
const scanWidth = k => cards.pages[k]?.scan?.width || 0;
const facsPage = Object.keys(cards.pages).sort((x, y) => scanWidth(y) - scanWidth(x) || (x < y ? -1 : 1))[0];

const browser = await silentLaunch(type, ENGINE === 'chromium' ? { args: ['--no-sandbox'] } : {});
const cells = [];
for (const vp of VIEWPORTS) for (const scheme of SCHEMES) {
  const cell = { id: `${vp.name} ${scheme}`, errors: [], failed: [], checks: {}, reasons: [] };
  const ctx = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, colorScheme: scheme });
  const page = await ctx.newPage();
  page.on('console', m => { if (m.type() === 'error') cell.errors.push(m.text().slice(0, 200)); });
  page.on('pageerror', e => cell.errors.push(String(e.message || e).slice(0, 200)));
  page.on('requestfailed', r => cell.failed.push(r.url().replace(base, '/') + ' ' + (r.failure()?.errorText || '')));
  page.on('response', r => { if (r.status() >= 400 && !r.url().endsWith('/favicon.ico')) cell.failed.push(r.url().replace(base, '/') + ' HTTP ' + r.status()); });
  const settle = () => page.waitForTimeout(250);
  const audit = async (state, min = 1) => {
    const a = await page.evaluate(AUDIT);
    cell.checks[state] = { count: a.count, scrollWidth: a.scrollWidth, W: a.W, pageScale: a.pageScale, small: a.small };
    if (a.scrollWidth > a.W || a.bodyScrollWidth > a.W) cell.reasons.push(`sideways scroll in ${state} (${a.scrollWidth} > ${a.W})`);
    if (a.count < min) cell.reasons.push(`only ${a.count} controls found in ${state}, at least ${min} expected`);
    if (a.pageScale !== 1) cell.reasons.push(`page scale ${a.pageScale} in ${state}`);
    if (a.small.length) cell.reasons.push(`controls under 44 px in ${state}: ${a.small.join(', ')}`);
  };
  try {
    await page.goto(base + '#read-' + journalPage);
    await page.waitForFunction(pid => window.__jc && window.__jc.booted && document.querySelector(`#book [data-pid="${pid}"]`), journalPage, { timeout: 30000 });
    await settle();
    cell.checks.scheme = await page.evaluate(`matchMedia('(prefers-color-scheme: ${scheme})').matches`);
    if (!cell.checks.scheme) cell.reasons.push('prefers-color-scheme did not follow the context');
    await audit('journal page', 1);
    // The launcher: one tap opens the menu, the close control and Esc shut it.
    const state = () => page.evaluate(`(() => { const ov = document.querySelector('#ov'), b = document.querySelector('#b-menu');
      const vis = e => !!e && !e.hidden && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden';
      return vis(ov) && document.body.classList.contains('ui') && !!b && b.getAttribute('aria-expanded') === 'true'; })()`);
    await page.tap('#b-menu'); await settle();
    cell.checks.menuOpensTap = await state();
    if (!cell.checks.menuOpensTap) cell.reasons.push('the launcher did not open the menu by tap');
    else {
      await audit('menu', 4);
      await page.tap('#menu-close'); await settle();
      cell.checks.menuClosesTap = !(await state());
      if (!cell.checks.menuClosesTap) cell.reasons.push('the menu did not close by tap on Close');
      await page.tap('#b-menu'); await settle();
      await page.keyboard.press('Escape'); await settle();
      cell.checks.menuClosesEsc = !(await state());
      if (!cell.checks.menuClosesEsc) cell.reasons.push('Esc did not close the menu');
    }
    // The facsimile view: its tabs are controls too.
    await page.goto(base + '#read-' + facsPage);
    await page.waitForFunction(pid => window.__jc && window.__jc.booted && document.querySelector(`#book [data-pid="${pid}"]`), facsPage, { timeout: 30000 });
    const hasFacs = await page.evaluate('window.__jc.facsReady()');
    if (hasFacs) {
      await page.evaluate('window.__jc.ui(true)'); await settle();
      await page.evaluate('window.__jc.openFacsimile("scan")');
      await page.waitForSelector('#fx-panel-scan img', { timeout: 15000 });
      await settle();
      await audit('facsimile', 2);
      cell.checks.pageScaleAfterFacsimile = await page.evaluate('visualViewport ? visualViewport.scale : 1');
    } else { cell.checks.facsimile = 'not exercised'; cell.reasons.push('the facsimile module did not load, so its controls were not audited'); }
  } catch (e) {
    cell.reasons.push('did not complete: ' + String(e.message || e).split('\n')[0].slice(0, 200));
  }
  if (cell.errors.length) cell.reasons.push('console or page errors: ' + cell.errors.join(' | '));
  if (cell.failed.length) cell.reasons.push('failed requests: ' + cell.failed.join(' | '));
  cells.push(cell);
  await ctx.close();
}
const version = browser.version();
await browser.close();
await new Promise(r => server.close(r));
const ok = cells.every(c => c.reasons.length === 0);
await finish({ engine: ENGINE, browserVersion: version, playwright: playwright.chromium ? 'present' : '', ok, cells }, ok ? 0 : 1);
