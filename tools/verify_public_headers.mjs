#!/usr/bin/env node
// Load the reader in headless Chromium under the public _headers (JHW #674) and fail on any
// content-security-policy violation, at desktop and 390 px.
// Usage: node tools/verify_public_headers.mjs [--site DIR]
// DIR/_headers is served as written when it is a built file; otherwise it is rendered by tools/public_headers.py.
// Exit 0 on success, 1 on a violation or a missing header, 3 when Playwright/Chromium is unavailable.
import http from 'node:http';
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import silentBrowser from './silent_browser.cjs';
const { silentLaunch } = silentBrowser;

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const value = (name, fallback) => { const i = argv.indexOf(name); return i < 0 ? fallback : argv[i + 1]; };
const SITE = path.resolve(value('--site', path.join(HERE, '..', 'site')));
let playwright;
try { playwright = createRequire(import.meta.url)('playwright'); }
catch { console.log('SKIP public headers: the playwright package is not installed'); process.exit(3); }
let executable;
try { executable = playwright.chromium.executablePath(); } catch {}
if (!executable || !fs.existsSync(executable)) { console.log('SKIP public headers: Playwright Chromium is not installed'); process.exit(3); }

// A public build carries its own _headers: verify that file as written. The private site/ carries only the
// template (it holds a placeholder), so the headers are rendered from its index.html the way the build does.
let headersText;
const own = path.join(SITE, '_headers');
const ownText = fs.existsSync(own) ? fs.readFileSync(own, 'utf8') : null;
if (ownText !== null && !ownText.includes('{SCRIPT_HASHES}')) headersText = ownText;
else {
  const rendered = spawnSync('python3', [path.join(HERE, 'public_headers.py'), path.join(SITE, 'index.html')], { encoding: 'utf8' });
  if (rendered.status !== 0) { console.error('FAIL public headers: ' + rendered.stderr.trim()); process.exit(1); }
  headersText = rendered.stdout;
}
// _headers: a path line, then indented "Name: value" lines; a trailing * matches any suffix.
const rules = [];
for (const line of headersText.split('\n')) {
  if (!line.trim() || line.startsWith('#')) continue;
  if (!line.startsWith(' ')) rules.push({ pattern: line.trim(), headers: {} });
  else { const i = line.indexOf(':'); rules.at(-1).headers[line.slice(0, i).trim()] = line.slice(i + 1).trim(); }
}
const headersFor = pathname => {
  const out = {};
  for (const r of rules) {
    const hit = r.pattern.endsWith('*') ? pathname.startsWith(r.pattern.slice(0, -1)) : pathname === r.pattern;
    if (hit) Object.assign(out, r.headers);
  }
  return out;
};

const mime = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.png': 'image/png', '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json' };
const server = http.createServer(async (req, res) => {
  const pathname = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const file = path.resolve(SITE, '.' + (pathname === '/' ? '/index.html' : pathname));
  if (file !== SITE && !file.startsWith(SITE + path.sep)) { res.writeHead(403).end(); return; }
  try {
    const body = await fsp.readFile(file);
    res.writeHead(200, { 'content-type': mime[path.extname(file)] || 'application/octet-stream', 'service-worker-allowed': '/', ...headersFor(pathname) });
    res.end(body);
  } catch { res.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const base = `http://127.0.0.1:${server.address().port}`;
const failures = [];
let browser;
try {
  browser = await silentLaunch(playwright.chromium, { args: ['--no-sandbox'] });
  for (const viewport of [{ name: 'desktop', width: 1280, height: 900 }, { name: 'phone-390', width: 390, height: 844 }]) {
    const context = await browser.newContext({ viewport, isMobile: viewport.name === 'phone-390', hasTouch: viewport.name === 'phone-390' });
    await context.addInitScript(() => {
      window.__csp = [];
      document.addEventListener('securitypolicyviolation', e => window.__csp.push(`${e.violatedDirective} ${e.blockedURI || 'inline'}`));
    });
    const page = await context.newPage();
    const consoleViolations = [];
    page.on('console', m => { if (/content security policy|refused to (execute|load|apply|connect|create)/i.test(m.text())) consoleViolations.push(m.text().split('\n')[0]); });
    try {
      const response = await page.goto(base + '/', { waitUntil: 'domcontentloaded', timeout: 30000 });
      const csp = response.headers()['content-security-policy'];
      if (!csp) throw new Error('index.html carries no Content-Security-Policy header');
      for (const name of ['x-content-type-options', 'referrer-policy']) if (!response.headers()[name]) throw new Error(`index.html carries no ${name} header`);
      // The blank shell of a build with nothing released has no reader: loading it under the headers is the whole check.
      if (await page.evaluate(() => !!document.getElementById('b-side-book'))) {
        await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 30000 });
        await page.evaluate(() => document.getElementById('b-side-book').click());
        await page.waitForFunction(() => document.querySelectorAll('#bstage [data-pid]').length > 0, null, { timeout: 30000 });
      }
      await page.waitForLoadState('networkidle', { timeout: 30000 });
      const events = await page.evaluate(() => window.__csp);
      const all = [...new Set([...events, ...consoleViolations])];
      if (all.length) throw new Error(`content-security-policy violation: ${all.join('; ')}`);
      console.log(`PASS public headers ${viewport.name}`);
    } catch (error) {
      // a blocked script usually stops the page from starting: report the violation, not only the timeout
      const seen = [...new Set([...(await page.evaluate(() => window.__csp || []).catch(() => [])), ...consoleViolations])];
      failures.push(seen.length ? `${viewport.name}: content-security-policy violation: ${seen.join('; ')}` : `${viewport.name}: ${String(error.message || error).split('\n')[0]}`);
    }
    await context.close();
  }
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
if (failures.length) { for (const failure of failures) console.error('FAIL public headers ' + failure); process.exit(1); }
