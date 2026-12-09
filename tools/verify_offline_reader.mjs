#!/usr/bin/env node
// Verify the installed reader reloads from its real service worker while offline (#645).
// Usage: node tools/verify_offline_reader.mjs [--site DIR]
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
catch { console.log('SKIP offline reader: the playwright package is not installed'); process.exit(3); }
let executable;
try { executable = playwright.chromium.executablePath(); } catch {}
if (!executable || !fs.existsSync(executable)) { console.log('SKIP offline reader: Playwright Chromium is not installed'); process.exit(3); }

const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml' };
const PROBE_PATH = '/__offline_service_worker_probe__.html';
const PROBE = `<!doctype html><meta charset="utf-8"><title>Offline worker probe</title><script>
navigator.serviceWorker.register('/sw.js');
</script>`;
// context.setOffline() does not reach fetches the service worker makes (Chromium 143, Playwright 1.57): a
// network-first worker still got the file from this server, so a module missing from the precache loaded
// "offline". While a reload is offline the server drops every request, so only the worker's cache can answer.
let serverOffline = false;
const server = http.createServer(async (req, res) => {
  if (serverOffline) { req.socket.destroy(); return; }
  const pathname = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  // Install from a page that cannot load reader assets. Otherwise clients.claim() can take control
  // during the first online reader load and runtime-cache a module omitted from the precache.
  if (pathname === PROBE_PATH) {
    res.writeHead(200, { 'content-type': mime['.html'], 'cache-control': 'no-store' });
    res.end(PROBE);
    return;
  }
  const file = path.resolve(SITE, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (file !== SITE && !file.startsWith(SITE + path.sep)) { res.writeHead(403).end(); return; }
  try { const body = await fsp.readFile(file); res.writeHead(200, { 'content-type': mime[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-store', 'service-worker-allowed': '/' }); res.end(body); }
  catch { res.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}`;
const failures = [];
// Every optional precache entry the build actually ships must be cached before going offline.
const swSource = fs.readFileSync(path.join(SITE, 'sw.js'), 'utf8');
const optionalBlock = (swSource.match(/PRECACHE_OPTIONAL = \[([\s\S]*?)\];/) || [, ''])[1];
const fontUrl = (swSource.match(/FONT_URL = '([^']+)'/) || [, ''])[1];
const EXPECTED_CACHED = [...optionalBlock.matchAll(/'([^']+)'|\bFONT_URL\b/g)]
  .map(m => m[1] || fontUrl).filter(f => f && fs.existsSync(path.join(SITE, f))).map(f => '/' + f);
// page.waitForFunction does not await an async predicate: the returned Promise is truthy, so the wait ends at once
// (#744). Poll from here instead, so going offline really waits for the background precache to finish (#735).
async function untilInPage(page, predicate, arg, timeout, what) {
  const deadline = Date.now() + timeout;
  for (;;) {
    if (await page.evaluate(predicate, arg)) return;
    if (Date.now() > deadline) throw new Error(`timed out waiting for ${what}`);
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
}
let browser;
try {
  browser = await silentLaunch(playwright.chromium, { args: ['--no-sandbox'] });
  for (const viewport of [{ name: 'desktop', width: 1280, height: 900 }, { name: 'phone-390', width: 390, height: 844 }]) {
    const context = await browser.newContext({ viewport, isMobile: viewport.name === 'phone-390', hasTouch: viewport.name === 'phone-390' });
    const page = await context.newPage();
    const offlineFailed = [];
    let offline = false;
    // Every same-origin request the reload makes counts (except page scans under img/, which are cached only once viewed), not only the ones the worker claims to cache:
    // a reader file missing from the precache list must show up here.
    page.on('requestfailed', request => { const u = new URL(request.url()); if (offline && u.origin === base && u.pathname !== '/favicon.ico' && !(u.pathname.startsWith('/img/') && !u.pathname.startsWith('/img/a/'))) offlineFailed.push(u.pathname); });
    // Some Chromium builds report a worker-synthesised network error only as a console message for a failed module import, not as requestfailed;
    // count a same-origin script URL named in such a message so the verdict does not depend on the browser version.
    page.on('console', message => {
      if (!offline || !['warning', 'error'].includes(message.type())) return;
      for (const raw of message.text().match(/https?:\/\/[^\s'")]+\.m?js\b/g) || []) { const u = new URL(raw); if (u.origin === base) offlineFailed.push(u.pathname); }
    });
    try {
      await page.goto(base + PROBE_PATH);
      await page.waitForFunction(() => navigator.serviceWorker.controller !== null, null, { timeout: 30000 });
      // Install resolves after the atomic core; optional precache keeps filling in the background (#735).
      // Wait until that cache stops growing before going offline so a reload exercises the full set.
      await untilInPage(page, async (expected) => {
        const names = await caches.keys();
        if (!names.length) return false;
        const cache = await caches.open(names[0]);
        const have = new Set((await cache.keys()).map((req) => new URL(req.url).pathname));
        return expected.every((p) => have.has(p));
      }, EXPECTED_CACHED, 60000, 'every optional precache entry in the cache');
      offline = true;
      serverOffline = true;
      await context.setOffline(true);
      await page.goto(base + '/', { waitUntil: 'domcontentloaded', timeout: 30000 });
      await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 30000 });
      // The reader opens on the constellation canvas; open the journal itself and wait for its pages, which
      // are built from data/j.json and the atlases, so a missing shell or data file shows up here.
      await page.evaluate(() => document.getElementById('b-side-book').click());
      await page.waitForFunction(() => document.querySelectorAll('#bstage [data-pid]').length > 0, null, { timeout: 30000 });
      // Reader modules are imported asynchronously after 'ready'; let every request settle so a late failure is counted, not missed.
      await page.waitForLoadState('networkidle', { timeout: 30000 });
      if (offlineFailed.length) throw new Error(`same-origin requests failed offline: ${[...new Set(offlineFailed)].join(', ')}`);
      console.log(`PASS offline reader ${viewport.name}`);
    } catch (error) { failures.push(`${viewport.name}: ${String(error.message || error).split('\n')[0]}`); }
    serverOffline = false;
    await context.close();
  }
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
if (failures.length) { for (const failure of failures) console.error('FAIL offline reader ' + failure); process.exit(1); }
