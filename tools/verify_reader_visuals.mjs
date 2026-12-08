#!/usr/bin/env node
// Headless reader checks for the visual states the verifier still does not exercise
// (docs/asks.md #19, workforce issue #721): unfold dimming, the theme-switch frame,
// version-strip labels and version-stack peel. Runs a synthetic placeholder fixture
// with zero poem text and launches only through tools/silent_browser.cjs.
//
//    node tools/verify_reader_visuals.mjs          # Chromium, evidence dir reader-visual-evidence
//    node tools/verify_reader_visuals.mjs --engine webkit --out /tmp/evidence
//    node tools/verify_reader_visuals.mjs --json-out report.json
//
// Exits 0 when every check passes, 1 on any failure. Skips (exit 0, report.skipped)
// when Playwright or its Chromium is unavailable, like the other optional browser suites.

import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import silentBrowser from './silent_browser.cjs';
const {silentLaunch} = silentBrowser;
const require = createRequire(import.meta.url);
const crypto = require('node:crypto');

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const arg = name => { const i = process.argv.indexOf(name); return i < 0 ? null : process.argv[i + 1]; };
const engine = arg('--engine') || 'chromium';
if (!['chromium', 'webkit', 'firefox'].includes(engine)) throw new Error('Unknown browser engine.');
const outDir = path.resolve(arg('--out') || path.join(root, 'reader-visual-evidence'));
if (fs.existsSync(outDir) && fs.readdirSync(outDir).length) throw new Error('Evidence directory must be new or empty.');
fs.mkdirSync(outDir, {recursive: true});
const jsonOut = arg('--json-out');
const html = arg('--html') ? path.resolve(arg('--html')) : path.join(root, 'site/index.html');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(root, 'tests', 'fixtures', 'reader-visuals-data.json'), 'utf8'));
const htmlBytes = fs.readFileSync(html);
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const report = {engine, reader: path.relative(root, html), readerSha256: sha(htmlBytes), fixture: 'tests/fixtures/reader-visuals-data.json', checks: [], pageErrors: [], assetErrors: [], skipped: null, pass: false};
const types = {'.html':'text/html; charset=utf-8', '.json':'application/json', '.js':'text/javascript', '.mjs':'text/javascript', '.cjs':'text/javascript', '.css':'text/css', '.woff2':'font/woff2', '.png':'image/png', '.jpg':'image/jpeg', '.webp':'image/webp', '.svg':'image/svg+xml'};
const pass = (name, details) => { report.checks.push({name, pass: true, ...(details ? {details} : {})}); console.log('PASS ' + name); };

function writeReport() {
  const target = jsonOut ? path.resolve(jsonOut) : path.join(outDir, 'results.json');
  fs.writeFileSync(target, JSON.stringify(report, null, 2) + '\n');
}

async function run() {
  let server;
  try {
    server = http.createServer((req, res) => {
      const pathname = new URL(req.url, 'http://localhost').pathname;
      if (pathname === '/data/j.json') {
        res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(FIXTURE)); return;
      }
      if (pathname.startsWith('/data/') || pathname.startsWith('/img/') || pathname.startsWith('/fonts/')) {
        // The fixture carries every datum the reader needs; scans, atlases, sidecars
        // and the font are synthetic-by-omission here: no real text, no real media.
        res.writeHead(204); res.end(); return;
      }
      const file = path.resolve(root, '.' + pathname);
      if (!file.startsWith(root + path.sep)) { res.writeHead(403); res.end(); return; }
      try { res.setHeader('content-type', types[path.extname(file)] || 'application/octet-stream'); res.end(fs.readFileSync(file)); }
      catch { res.writeHead(404); res.end(); }
    });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const base = 'http://127.0.0.1:' + server.address().port;

    let playwright;
    try { playwright = require(arg('--playwright') || path.join(process.env.CODEX_PRIMARY_RUNTIME_NODE_MODULES || '', 'playwright')); }
    catch { playwright = null; }
    if (!playwright) { report.skipped = 'playwright not installed'; report.pass = true; console.log('SKIP ' + report.skipped); writeReport(); return; }
    const browserEngine = playwright[engine];
    if (!browserEngine) { report.skipped = engine + ' not available in playwright'; report.pass = true; console.log('SKIP ' + report.skipped); writeReport(); return; }

    let browser, activePage;
    try {
      browser = await silentLaunch(browserEngine, {headless: true});
      const context = await browser.newContext({viewport:{width:1280, height:900}, hasTouch:false, isMobile:false, reducedMotion:'reduce', colorScheme:'light'});
      const page = activePage = await context.newPage();
      page.setDefaultTimeout(15000);
      page.on('pageerror', e => report.pageErrors.push({message: e.message}));
      page.on('response', r => { if (r.status() >= 400) report.assetErrors.push({status: r.status(), url: r.url().replace(base, '')}); });
      await page.goto(base + '/site/index.html');
      await page.waitForFunction(() => window.__jc && window.__jc.booted);
      pass('reader boots on the synthetic fixture', {items: await page.evaluate(() => __jc.items())});

      // 1. Unfold control: activating the dimming state, then collapsing back.
      const unfold = page.locator('button[data-c="unfold"]');
      const lines = page.locator('button[data-c="lines"]');
      await unfold.click();
      await page.waitForFunction(() => window.__jc.state === 'unfold-poem');
      assert.equal(await unfold.getAttribute('aria-pressed'), 'true', 'the unfold button must read pressed while the dimming state is active');
      pass('unfold activates: state unfolds and the control reads pressed', await page.evaluate(() => ({state: __jc.state, pressed: document.querySelector('button[data-c="unfold"]').getAttribute('aria-pressed')})));

      await lines.click();
      await page.waitForFunction(() => window.__jc.state === 'lines-poem');
      assert.equal(await unfold.getAttribute('aria-pressed'), 'false', 'collapse restores the lines control');
      pass('unfold collapse restores the lines state', await page.evaluate(() => ({state: __jc.state, pressed: document.querySelector('button[data-c="unfold"]').getAttribute('aria-pressed')})));

      // 2. Theme toggle: frame/theme attribute and contrasting styles.
      const theme = page.locator('#b-theme');
      const bgBefore = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      await theme.click();
      await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
      assert.equal(await theme.getAttribute('aria-pressed'), 'true');
      const bgDark = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      assert.ok(/^rgb\(\s*18/.test(bgDark), 'dark theme paints the contrasting canvas colour, got ' + bgDark);
      assert.notStrictEqual(bgBefore, bgDark, 'theme switch must change the computed style');
      pass('theme switch sets data-theme=dark and contrasting styles', {before: bgBefore, dark: bgDark});

      await theme.click();
      await page.waitForFunction(() => document.documentElement.dataset.theme === 'light');
      assert.equal(await theme.getAttribute('aria-pressed'), 'false');
      const bgLight = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      assert.ok(/^rgb\(\s*230/.test(bgLight), 'light theme restores the canvas colour, got ' + bgLight);
      pass('theme switch restores data-theme=light', {light: bgLight});

      // 3. Multi-version piece: version-strip labels and version-stack peel.
      const multi = await page.evaluate(() => __jc.pieces().find(p => p.n >= 2));
      assert.ok(multi, 'the fixture must contain a multi-version piece');
      assert.ok(multi.n >= 2, 'fixture piece must carry at least two versions');
      await page.evaluate(pid => __jc.focusOn(__jc.pieceItem(pid, 's')), multi.id);
      await page.waitForFunction(() => { const s = window.__jc.stack(); return s && s.n >= 2; });
      assert.ok(await page.evaluate(() => __jc.stack().front), 'the stack exposes its front version');
      const labels = await page.locator('#vdots button.chip .vn').evaluateAll(els => els.map(e => e.textContent.trim()));
      assert.ok(labels.length >= 2, 'version-strip labels render for every version, got ' + labels.length);
      assert.deepEqual(labels.filter(x => x), labels, 'every version-strip label has text');
      pass('version-strip labels render for the multi-version piece', {count: labels.length, labels});

      const currentOf = () => page.evaluate(() => { const b = document.querySelector('#vdots button[aria-current="true"]'); return b ? b.dataset.vi : null; });
      const pt0 = await page.evaluate(() => __jc.stack().pt);
      const cur0 = await currentOf();
      assert.ok(cur0 !== null, 'the version strip marks its current version');
      await page.keyboard.press(']');
      await page.waitForFunction(() => { const s = window.__jc.stack(); return s && s.pt !== pt0; });
      const pt1 = await page.evaluate(() => __jc.stack().pt);
      assert.ok(pt1 > pt0, 'peel later moves the stack target');
      assert.equal(await currentOf(), String(Math.round(pt1)), 'the version-strip current mark follows the peel target');
      pass('version-stack peel moves the stack and the strip mark', {pt0, pt1});

      await page.keyboard.press('[');
      await page.waitForFunction(() => { const s = window.__jc.stack(); return s && s.pt === pt0; });
      assert.equal(await page.evaluate(() => __jc.stack().pt), pt0);
      assert.equal(await currentOf(), cur0);
      pass('version-stack peel returns to the front version', {pt: pt0});

      await page.keyboard.press('Escape');
      await page.waitForFunction(() => window.__jc.stack() === null);
      pass('dismissing focus clears the version stack');

      assert.deepEqual(report.pageErrors, [], 'No browser script errors.');
      assert.deepEqual(report.assetErrors, [], 'No missing reader assets.');
      assert.equal(sha(htmlBytes), report.readerSha256, 'The reader source must remain unchanged throughout verification.');
      report.pass = true;
      console.log('OK: ' + report.checks.length + ' reader visual-state checks');
    } catch (error) {
      report.pass = false; report.error = error.stack || String(error);
      if (activePage) { await page.screenshot({path: path.join(outDir, 'failure.png')}).catch(() => {}); }
      console.error(report.error); process.exitCode = 1;
    } finally {
      await browser?.close();
      await new Promise(resolve => server.close(resolve));
    }
  } catch (error) {
    report.pass = false; report.error = error.stack || String(error);
    console.error(report.error); process.exitCode = 1;
  } finally {
    writeReport();
  }
}

run();
