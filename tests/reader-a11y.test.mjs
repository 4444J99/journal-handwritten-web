// Verified WCAG 2.2 AA reader-menu audit at the issue #588 desktop/phone viewports and both schemes.
// The second test uses a deterministic failing page so every enforced rule is proved live.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {existsSync, readdirSync} from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, withBrowser} from '../tools/cdp_client.mjs';
import {freePort} from '../studio-cf/tests/helpers/wrangler.mjs';
import silentBrowser from '../tools/silent_browser.cjs';
import {readerMenuAudit} from '../tools/a11y_audit.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const chromeBin = () => {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  const base = path.join(os.homedir(), '.cache', 'ms-playwright');
  try { const hit = readdirSync(base).filter(x => x.startsWith('chromium_headless_shell-')).sort().at(-1); if (hit) return path.join(base, hit, 'chrome-headless-shell-linux64', 'chrome-headless-shell'); } catch {}
  return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
};
const CHROME = chromeBin();
const SKIP = existsSync(CHROME) ? false : `Chrome is not installed here (looked for ${CHROME}; set CHROME_BIN)`;
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function serve() {
  const server = http.createServer(async (req, res) => {
    const rel = decodeURIComponent(new URL(req.url, 'http://x').pathname).replace(/^\/+/, '') || 'index.html';
    const file = path.normalize(path.join(ROOT, 'site', rel));
    if (!file.startsWith(path.join(ROOT, 'site') + path.sep)) { res.writeHead(403).end(); return; }
    try { res.end(await fs.readFile(file)); } catch { res.writeHead(404).end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  return {url: `http://127.0.0.1:${server.address().port}/index.html`, close: () => new Promise(r => server.close(r))};
}

async function browser(work) {
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-a11y-'));
  try {
    await withBrowser({connect: CDP.connect, launch: async () => {
      const port = await freePort();
      const proc = spawn(CHROME, silentBrowser.silentChromeArgs(['--headless=new', '--no-sandbox', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, 'about:blank']), {stdio: 'ignore'});
      for (let i = 0; i < 80; i++) { try { const v = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); return {proc, wsUrl: v.webSocketDebuggerUrl}; } catch { await sleep(100); } }
      throw Error('Chrome did not start');
    }}, async cdp => {
      const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'});
      const {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
      const send = (method, params = {}) => cdp.send(method, params, sessionId);
      const ev = async expression => { const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true}); if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || expression); return r.result.value; };
      await send('Page.enable'); await send('Runtime.enable');
      await work({send, ev});
    });
  } finally { await fs.rm(profile, {recursive: true, force: true, maxRetries: 5}); }
}

test('reader opened menu has measured AA contrast, focus rings, 24px targets and reduced motion', {skip: SKIP, timeout: 120000}, async () => {
  const srv = await serve();
  try {
    await browser(async ({send, ev}) => {
      for (const [width, height] of [[1280, 900], [390, 844]]) for (const theme of ['light', 'dark']) {
        await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
        await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-color-scheme', value: theme}, {name: 'prefers-reduced-motion', value: 'reduce'}]});
        await send('Page.navigate', {url: srv.url}); await sleep(900);
        await ev('document.querySelector("#b-menu").click()'); await sleep(200);
        const result = await ev(`(${readerMenuAudit})()`);
        assert.ok(result.measurements.length > 10, `${width}x${height} ${theme}: measurements exist`);
        assert.deepEqual(result.failures, [], `${width}x${height} ${theme}: ${JSON.stringify(result.failures)}`);
        const minimum = kind => Math.min(...result.measurements.filter(x => x.kind === kind).map(x => x.value));
        console.log(`READER_A11Y ${width}x${height} ${theme} text=${minimum('text-contrast').toFixed(2)} focus=${minimum('focus-ring').toFixed(2)} target=${minimum('target').toFixed(2)} elements=${result.measurements.filter(x => x.kind === 'target').length}`);
        console.log(`READER_A11Y_ELEMENTS ${width}x${height} ${theme} ${JSON.stringify(result.measurements)}`);
      }
    });
  } finally { await srv.close(); }
});

test('seeded failing fixture trips every reader rule', {skip: SKIP, timeout: 120000}, async () => {
  await browser(async ({send, ev}) => {
    const fixture = '<!doctype html><style>@media(prefers-reduced-motion:reduce){#m{transition:opacity 1s}}body{background:white}#m{color:#aaa}button{width:20px;height:20px;padding:0;outline:none}</style><div id=m data-reader-menu><span>Fixture label</span><button aria-label=fixture>x</button></div>';
    await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'reduce'}]});
    await send('Page.navigate', {url: `data:text/html,${encodeURIComponent(fixture)}`}); await sleep(100);
    const result = await ev(`(${readerMenuAudit})()`), kinds = new Set(result.failures.map(x => x.kind));
    for (const kind of ['text-contrast', 'focus-ring', 'target', 'reduced-motion']) assert.ok(kinds.has(kind), `fixture detects ${kind}`);
  });
});
