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
const sw = await fsp.readFile(path.join(SITE, 'sw.js'), 'utf8');
const block = sw.match(/const PRECACHE = \[([\s\S]*?)\];/);
const precache = block ? [...block[1].matchAll(/['"]([^'"]+)['"]/g)].map(m => '/' + m[1]) : [];
if (!precache.includes('/index.html')) {
  console.error('offline reader: sw.js PRECACHE must include index.html');
  process.exit(1);
}

let playwright;
try { playwright = createRequire(import.meta.url)('playwright'); }
catch { console.log('SKIP offline reader: the playwright package is not installed'); process.exit(3); }
let executable;
try { executable = playwright.chromium.executablePath(); } catch {}
if (!executable || !fs.existsSync(executable)) { console.log('SKIP offline reader: Playwright Chromium is not installed'); process.exit(3); }

const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml' };
const server = http.createServer(async (req, res) => {
  const pathname = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const file = path.resolve(SITE, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (file !== SITE && !file.startsWith(SITE + path.sep)) { res.writeHead(403).end(); return; }
  try { const body = await fsp.readFile(file); res.writeHead(200, { 'content-type': mime[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-store', 'service-worker-allowed': '/' }); res.end(body); }
  catch { res.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}`;
const firstPage = JSON.parse(await fsp.readFile(path.join(SITE, 'data/j.json'), 'utf8')).pages[0].id;
const failures = [];
let browser;
try {
  browser = await silentLaunch(playwright.chromium, { args: ['--no-sandbox'] });
  for (const viewport of [{ name: 'desktop', width: 1280, height: 900 }, { name: 'phone-390', width: 390, height: 844 }]) {
    const context = await browser.newContext({ viewport, isMobile: viewport.name === 'phone-390', hasTouch: viewport.name === 'phone-390' });
    const page = await context.newPage();
    const offlineFailed = [];
    let offline = false;
    page.on('requestfailed', request => { if (offline && precache.includes(new URL(request.url()).pathname)) offlineFailed.push(new URL(request.url()).pathname); });
    try {
      await page.goto(base + '/index.html');
      await page.waitForFunction(() => navigator.serviceWorker.controller !== null, null, { timeout: 30000 });
      await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 30000 });
      offline = true;
      await context.setOffline(true);
      await page.reload({ waitUntil: 'domcontentloaded', timeout: 30000 });
      await page.waitForFunction(pid => document.body.classList.contains('ready') && !!document.querySelector(`#book [data-pid="${pid}"]`), firstPage, { timeout: 30000 });
      if (offlineFailed.length) throw new Error(`cached requests failed offline: ${[...new Set(offlineFailed)].join(', ')}`);
      console.log(`PASS offline reader ${viewport.name}`);
    } catch (error) { failures.push(`${viewport.name}: ${String(error.message || error).split('\n')[0]}`); }
    await context.close();
  }
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
if (failures.length) { for (const failure of failures) console.error('FAIL offline reader ' + failure); process.exit(1); }
