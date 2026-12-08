#!/usr/bin/env node
// Verify the service-worker update path in a real browser (#676).
// Installs release A, then serves release B (a new CACHE_VERSION in sw.js and a changed reader module),
// and checks that the page picks B up, that A's cache is deleted, and that the reader still opens
// offline from B's cache. Usage: node tools/verify_sw_update.mjs [--site DIR]
// Exit 0 on success, 1 on a failed check, and 3 when Playwright/Chromium is unavailable.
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
const value = (name, fallback) => { const i = argv.indexOf(name); return i < 0 ? fallback : argv[i + 1]; };
const SITE = path.resolve(value('--site', path.join(HERE, '..', 'site')));
let playwright;
try { playwright = createRequire(import.meta.url)('playwright'); }
catch { console.log('SKIP sw update: the playwright package is not installed'); process.exit(3); }
let executable;
try { executable = playwright.chromium.executablePath(); } catch {}
if (!executable || !fs.existsSync(executable)) { console.log('SKIP sw update: Playwright Chromium is not installed'); process.exit(3); }

const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml' };
const PROBE_PATH = '/__sw_update_probe__.html';
const PROBE = `<!doctype html><meta charset="utf-8"><title>Update probe</title><script>
navigator.serviceWorker.register('/sw.js');
</script>`;
const MODULE = '/piece-nav.mjs';
const MARK = 'globalThis.__jhwRelease';
const overrides = new Map(); // pathname -> replacement source (release B)
const server = http.createServer(async (req, res) => {
  const pathname = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (pathname === PROBE_PATH) { res.writeHead(200, { 'content-type': mime['.html'], 'cache-control': 'no-store' }); res.end(PROBE); return; }
  const file = path.resolve(SITE, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (file !== SITE && !file.startsWith(SITE + path.sep)) { res.writeHead(403).end(); return; }
  try {
    const body = overrides.has(pathname) ? overrides.get(pathname) : await fsp.readFile(file);
    res.writeHead(200, { 'content-type': mime[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-store', 'service-worker-allowed': '/' });
    res.end(body);
  } catch { res.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}`;
const failures = [];
const check = (ok, message) => { if (!ok) throw new Error(message); };
let browser;
try {
  const swSource = await fsp.readFile(path.join(SITE, 'sw.js'), 'utf8');
  const versionA = (swSource.match(/CACHE_VERSION = '([^']+)'/) || [])[1];
  check(versionA, 'sw.js has no CACHE_VERSION');
  const versionB = versionA + '-next';
  const moduleSource = await fsp.readFile(path.join(SITE, MODULE.slice(1)), 'utf8');
  browser = await silentLaunch(playwright.chromium, { args: ['--no-sandbox'] });
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  try {
    // Release A: install from a probe page, then open the reader once so a visitor has A in the cache.
    await page.goto(base + PROBE_PATH);
    await page.waitForFunction(() => navigator.serviceWorker.controller !== null, null, { timeout: 30000 });
    await page.goto(base + '/', { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 30000 });
    await page.waitForLoadState('networkidle', { timeout: 30000 });
    let keys = await page.evaluate(() => caches.keys());
    check(keys.length === 1 && keys[0] === versionA, `release A should hold exactly ${versionA}, found ${keys.join(', ')}`);
    check(await page.evaluate(m => globalThis.__jhwRelease === undefined, MARK), 'release A must not carry the release marker');

    // Release B: a new cache name and a changed module. The browser fetches sw.js on the reload.
    // Do not treat "B exists + some activated controller" as done: install opens B beside A while the
    // old controller is still activated, and that old worker's in-flight store() can recreate A until
    // activate finishes deletes and claim. Poll until only B remains and the registration is settled
    // (no installing/waiting worker). controllerchange may already have fired during goto/update, so
    // the poll is the source of truth; the event only wakes the loop early.
    overrides.set('/sw.js', swSource.replace(`CACHE_VERSION = '${versionA}'`, `CACHE_VERSION = '${versionB}'`));
    overrides.set(MODULE, moduleSource + `\n${MARK} = 'B';\n`);
    await page.goto(base + '/', { waitUntil: 'domcontentloaded' });
    keys = await page.evaluate(async (versionB) => {
      const reg = await navigator.serviceWorker.getRegistration();
      if (!reg) throw new Error('no service worker registration after release A');
      let changed = false;
      navigator.serviceWorker.addEventListener('controllerchange', () => { changed = true; }, { once: true });
      await reg.update();
      const deadline = Date.now() + 30000;
      while (Date.now() < deadline) {
        const current = await navigator.serviceWorker.getRegistration();
        const names = await caches.keys();
        if (
          names.length === 1
          && names[0] === versionB
          && navigator.serviceWorker.controller
          && current
          && current.active
          && current.active.state === 'activated'
          && !current.installing
          && !current.waiting
        ) {
          return names;
        }
        await new Promise(r => setTimeout(r, changed ? 50 : 200));
        changed = false;
      }
      const names = await caches.keys();
      throw new Error(`after the update only ${versionB} may remain, found ${names.join(', ')}`);
    }, versionB);
    check(keys.length === 1 && keys[0] === versionB, `after the update only ${versionB} may remain, found ${keys.join(', ')}`);

    // The next navigation uses the new files, online and then offline.
    for (const offline of [false, true]) {
      await context.setOffline(offline);
      await page.goto(base + '/', { waitUntil: 'domcontentloaded', timeout: 30000 });
      await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 30000 });
      await page.waitForFunction(m => globalThis.__jhwRelease === 'B', MARK, { timeout: 30000 });
      const stored = await page.evaluate(async name => (await (await caches.open(name)).keys()).length, versionB);
      check(stored > 0, `${versionB} holds no files`);
      console.log(`PASS sw update ${offline ? 'offline' : 'online'}`);
    }
  } catch (error) {
    // Playwright prefixes page.evaluate failures as "page.evaluate: Error: …"; keep the inner check text
    // so mutation tests can match /FAIL sw update after the update only/.
    const raw = String(error.message || error).split('\n')[0];
    const inner = raw.match(/after the update only .*$/);
    failures.push(inner ? inner[0] : raw);
  }
  await context.close();
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
if (failures.length) { for (const failure of failures) console.error('FAIL sw update ' + failure); process.exit(1); }
