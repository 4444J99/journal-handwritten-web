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
import {unfoldDimProbe, judgeUnfoldDim, themeFrameArm, themeFrameRead, judgeThemeFrame} from './site_v4_render_probes.mjs';
const {silentLaunch} = silentBrowser;
const require = createRequire(import.meta.url);
const crypto = require('node:crypto');

const DEFAULT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
// Synthetic atlas: a solid light-grey PNG of the fixture's declared size (zero real media), so line sprites can load and draw.
function solidPng(w, h) {
  const crc = buf => { let c, n, t = []; for (n = 0; n < 256; n++) { c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } let x = 0xffffffff; for (const b of buf) x = t[(x ^ b) & 255] ^ (x >>> 8); return (x ^ 0xffffffff) >>> 0; };
  const chunk = (type, data) => { const out = Buffer.alloc(12 + data.length); out.writeUInt32BE(data.length, 0); out.write(type, 4, 'ascii'); data.copy(out, 8); out.writeUInt32BE(crc(out.subarray(4, 8 + data.length)), 8 + data.length); return out; };
  const head = Buffer.alloc(13); head.writeUInt32BE(w, 0); head.writeUInt32BE(h, 4); head[8] = 8; head[9] = 0;
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(w, 200)]);
  const raw = Buffer.concat(Array.from({length: h}, () => row));
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk('IHDR', head), chunk('IDAT', require('node:zlib').deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}
const types = {'.html':'text/html; charset=utf-8', '.json':'application/json', '.js':'text/javascript', '.mjs':'text/javascript', '.cjs':'text/javascript', '.css':'text/css', '.woff2':'font/woff2', '.png':'image/png', '.jpg':'image/jpeg', '.webp':'image/webp', '.svg':'image/svg+xml'};

export function createVisualsServer({
  root = DEFAULT_ROOT,
  htmlBytes = fs.readFileSync(path.join(root, 'site/index.html')),
  fixture = JSON.parse(fs.readFileSync(path.join(root, 'tests', 'fixtures', 'reader-visuals-data.json'), 'utf8')),
  atlasPng = solidPng(fixture.atlas[0][0], fixture.atlas[0][1]),
} = {}) {
  return http.createServer((req, res) => {
    const raw = new URL(req.url, 'http://localhost').pathname;
    // Chromium's automatic /favicon.ico probe logs a console 404 error not seen by page.on('response');
    // answer 204 so console and response error checks stay strict for all reader assets.
    if (raw === '/favicon.ico') { res.writeHead(204); res.end(); return; }
    // The reader is served at /site/index.html, so its relative fetches arrive under /site/.
    const pathname = raw.startsWith('/site/') && /^\/site\/(data|img|fonts)\//.test(raw) ? raw.slice(5) : raw;
    if (raw === '/site/index.html') { res.setHeader('content-type', types['.html']); res.end(htmlBytes); return; }
    if (pathname === '/data/j.json') {
      res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(fixture)); return;
    }
    if (/^\/img\/a\/[^/]+\.jpg$/.test(pathname)) { res.writeHead(200, {'content-type': 'image/png'}); res.end(atlasPng); return; }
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
}

async function run() {
  const root = DEFAULT_ROOT;
  const arg = name => { const i = process.argv.indexOf(name); return i < 0 ? null : process.argv[i + 1]; };
  const engine = arg('--engine') || 'chromium';
  if (!['chromium', 'webkit', 'firefox'].includes(engine)) throw new Error('Unknown browser engine.');
  const outDir = path.resolve(arg('--out') || path.join(root, 'reader-visual-evidence', new Date().toISOString().replace(/[:.]/g, '-')));
  if (fs.existsSync(outDir) && fs.readdirSync(outDir).length) throw new Error('Evidence directory must be new or empty.');
  fs.mkdirSync(outDir, {recursive: true});
  const jsonOut = arg('--json-out');
  const html = arg('--html') ? path.resolve(arg('--html')) : path.join(root, 'site/index.html');
  const fixture = JSON.parse(fs.readFileSync(path.join(root, 'tests', 'fixtures', 'reader-visuals-data.json'), 'utf8'));
  const htmlBytes = fs.readFileSync(html);
  const atlasPng = solidPng(fixture.atlas[0][0], fixture.atlas[0][1]);
  const report = {engine, reader: path.relative(root, html), readerSha256: sha(htmlBytes), fixture: 'tests/fixtures/reader-visuals-data.json', checks: [], pageErrors: [], assetErrors: [], skipped: null, pass: false};
  const pass = (name, details) => { report.checks.push({name, pass: true, ...(details ? {details} : {})}); console.log('PASS ' + name); };

  function writeReport() {
    const target = jsonOut ? path.resolve(jsonOut) : path.join(outDir, 'results.json');
    fs.writeFileSync(target, JSON.stringify(report, null, 2) + '\n');
  }

  let server;
  try {
    server = createVisualsServer({ root, htmlBytes, fixture, atlasPng });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const base = 'http://127.0.0.1:' + server.address().port;

    let playwright;
    const skip = reason => { report.skipped = reason; report.pass = true; console.log('SKIP ' + reason); writeReport(); };
    try { playwright = require(arg('--playwright') || 'playwright'); }
    catch { playwright = null; }
    if (!playwright) return skip('playwright not installed');
    const browserEngine = playwright[engine];
    if (!browserEngine) return skip(engine + ' not available in playwright');
    let executable = null;
    try { executable = browserEngine.executablePath(); } catch {}
    if (!executable || !fs.existsSync(executable)) return skip(engine + ' browser executable is not installed');

    let browser, activePage;
    try {
      browser = await silentLaunch(browserEngine, {headless: true, ...(engine === 'chromium' ? {args: ['--no-sandbox']} : {})});
      const context = await browser.newContext({viewport:{width:1280, height:900}, hasTouch:false, isMobile:false, reducedMotion:'reduce', colorScheme:'light'});
      const page = activePage = await context.newPage();
      page.setDefaultTimeout(15000);
      page.on('pageerror', e => report.pageErrors.push({message: e.message}));
      page.on('console', m => { if (m.type() === 'error') report.pageErrors.push({console: m.text()}); });
      page.on('response', r => { if (r.status() >= 400) report.assetErrors.push({status: r.status(), url: r.url().replace(base, '')}); });
      await page.goto(base + '/site/index.html');
      await page.waitForFunction(() => window.__jc && window.__jc.booted);
      pass('reader boots on the synthetic fixture', {items: await page.evaluate(() => __jc.items())});

      // The controls live in the menu dialog, which starts hidden: open it through its button before using one.
      const press = async selector => {
        if (await page.locator('#ov').isHidden()) await page.locator('#b-menu').click();
        await page.locator(selector).click();
      };
      const closeMenu = async () => { await page.evaluate(() => window.__jc.ui(false)); await page.waitForFunction(() => document.querySelector('#ov').hidden); };
      const settled = () => page.waitForFunction(() => window.__jc.settled);

      // 1. Unfold control: the state toggles, then the real frame is read (the focused page's own lines stay undimmed).
      await press('button[data-c="unfold"]');
      await page.waitForFunction(() => window.__jc.state === 'unfold-poem');
      assert.equal(await page.locator('button[data-c="unfold"]').getAttribute('aria-pressed'), 'true', 'the unfold button must read pressed while the dimming state is active');
      pass('unfold activates: state unfolds and the control reads pressed', await page.evaluate(() => ({state: __jc.state, pressed: document.querySelector('button[data-c="unfold"]').getAttribute('aria-pressed')})));
      await closeMenu(); await settled();
      const [dimStatus, dimObserved] = judgeUnfoldDim(await page.evaluate(`(${unfoldDimProbe})()`));
      assert.equal(dimStatus, 'EXERCISED-PASS', 'unfold dimming: ' + dimObserved);
      pass('unfold dimming: focused page lines undimmed, other pages dimmed in a real draw frame', dimObserved);

      await press('button[data-c="lines"]');
      await page.waitForFunction(() => window.__jc.state === 'lines-poem');
      assert.equal(await page.locator('button[data-c="unfold"]').getAttribute('aria-pressed'), 'false', 'collapse restores the lines control');
      pass('unfold collapse restores the lines state', await page.evaluate(() => ({state: __jc.state, pressed: document.querySelector('button[data-c="unfold"]').getAttribute('aria-pressed')})));
      await closeMenu(); await settled();

      // 2. Theme switch on the canvas: the held frame (#veil) goes up, matches the frame before the tap, then lifts.
      await page.evaluate(() => window.__jc.ui(true));
      assert.equal(await page.evaluate(() => window.__jc.side), 'canvas', 'the theme-frame check runs on the canvas');
      const armError = await page.evaluate(`(${themeFrameArm})()`);
      assert.ok(!armError, 'theme frame probe armed: ' + armError);
      await page.locator('#b-theme').click();
      const [frameStatus, frameObserved] = judgeThemeFrame(await page.evaluate(`(${themeFrameRead})()`));
      assert.equal(frameStatus, 'EXERCISED-PASS', 'theme-switch frame: ' + frameObserved);
      pass('theme switch holds the last canvas frame, then lifts it', frameObserved);
      const theme = page.locator('#b-theme');
      assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), 'dark');
      assert.equal(await theme.getAttribute('aria-pressed'), 'true');
      await page.waitForFunction(() => !document.querySelector('#veil'));
      await page.evaluate(() => window.__jc.ui(true));
      await theme.click();
      await page.waitForFunction(() => document.documentElement.dataset.theme === 'light' && !document.querySelector('#veil'));
      assert.equal(await theme.getAttribute('aria-pressed'), 'false');
      pass('theme switch restores data-theme=light');
      await closeMenu();

      // 3. Multi-version piece: version-strip labels and version-stack peel.
      const multi = await page.evaluate(() => __jc.pieces().find(p => p.n >= 2));
      assert.ok(multi, 'the fixture must contain a multi-version piece');
      assert.ok(multi.n >= 2, 'fixture piece must carry at least two versions');
      await page.evaluate(pid => __jc.focusOn(__jc.pieceItem(pid, 's')), multi.id);
      // focusOn exposes the stack before drawBook has necessarily committed the version strip. On a
      // loaded CI runner, reading the buttons as soon as stack() became non-null raced that render and
      // intermittently observed no labels. Wait for the UI state this check actually needs instead.
      await page.waitForFunction(() => {
        const stack = window.__jc.stack();
        if (!stack || stack.n < 2) return false;
        const buttons = [...document.querySelectorAll('#vdots button.chip')];
        return buttons.length === stack.n
          && buttons.every(button => button.querySelector('.vn')?.textContent.trim())
          && buttons.filter(button => button.getAttribute('aria-current') === 'true').length === 1;
      });
      assert.ok(await page.evaluate(() => __jc.stack().front), 'the stack exposes its front version');
      const labels = await page.locator('#vdots button.chip .vn').evaluateAll(els => els.map(e => e.textContent.trim()));
      assert.ok(labels.length >= 2, 'version-strip labels render for every version, got ' + labels.length);
      assert.deepEqual(labels.filter(x => x), labels, 'every version-strip label has text');
      pass('version-strip labels render for the multi-version piece', {count: labels.length, labels});

      const currentOf = () => page.evaluate(() => { const b = document.querySelector('#vdots button[aria-current="true"]'); return b ? b.dataset.vi : null; });
      const pt0 = await page.evaluate(() => __jc.stack().pt);
      const cur0 = await currentOf();
      assert.ok(cur0 !== null, 'the version strip marks its current version');
      await page.keyboard.press('[');
      await page.waitForFunction(pt => {
        const s = window.__jc.stack();
        const current = document.querySelector('#vdots button[aria-current="true"]');
        return s && s.pt !== pt && current?.dataset.vi === String(Math.round(s.pt));
      }, pt0);
      const pt1 = await page.evaluate(() => __jc.stack().pt);
      assert.ok(pt1 > pt0, 'peel later moves the stack target');
      assert.equal(await currentOf(), String(Math.round(pt1)), 'the version-strip current mark follows the peel target');
      pass('version-stack peel moves the stack and the strip mark', {pt0, pt1});

      await page.keyboard.press(']');
      await page.waitForFunction(pt => {
        const s = window.__jc.stack();
        const current = document.querySelector('#vdots button[aria-current="true"]');
        return s && s.pt === pt && current?.dataset.vi === String(Math.round(s.pt));
      }, pt0);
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
      if (activePage) { await activePage.screenshot({path: path.join(outDir, 'failure.png')}).catch(() => {}); }
      console.error(report.error); process.exitCode = 1;
    } finally {
      await browser?.close();
    }
  } catch (error) {
    report.pass = false; report.error = error.stack || String(error);
    console.error(report.error); process.exitCode = 1;
  } finally {
    if (server) await new Promise(resolve => server.close(resolve));
    writeReport();
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) run();
