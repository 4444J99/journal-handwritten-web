// Reader search in the live page (JHW #258): site/index.html over the real
// site/ directory in headless Chrome. The search reads only the prebuilt
// index data/search.json (verified readings and posted cards). Covers results,
// keyboard use, opening a result at its address, searching with the network
// gone, an unverified line finding nothing, and a missing index. No poem text
// is written into this file: queries are read from the data at run time.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {readdirSync, readFileSync} from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, withBrowser} from '../tools/cdp_client.mjs';
import {freePort} from '../studio-cf/tests/helpers/wrangler.mjs';
import silentBrowser from '../tools/silent_browser.cjs'; const {silentChromeArgs} = silentBrowser;
import * as S from '../site/search-layer.mjs';

function chromeBin(){
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  const base = path.join(os.homedir(), '.cache', 'ms-playwright');
  try {
    const hits = readdirSync(base).filter(d => d.startsWith('chromium_headless_shell-')).sort();
    if (hits.length) return path.join(base, hits[hits.length - 1], 'chrome-headless-shell-linux64', 'chrome-headless-shell');
  } catch {}
  return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
}

const siteDir = fileURLToPath(new URL('../site/', import.meta.url));
const BOOT_DELAY_MS = 300;
const index = JSON.parse(readFileSync(path.join(siteDir, 'data', 'search.json'), 'utf8'));
const data = JSON.parse(readFileSync(path.join(siteDir, 'data', 'j.json'), 'utf8'));
const prepared = S.prepare(index);

// A query with more than one hit: the first word of four or more letters that
// two entries share. And a line the index does not hold, long enough to be
// unique: its text must find nothing.
const words = new Map();
for (const x of prepared) for (const w of new Set(x.n.split(/[^a-z']+/).filter(w => w.length >= 4))) words.set(w, (words.get(w) || 0) + 1);
const query = [...words].find(([, n]) => n >= 2)?.[0];
const indexed = prepared.map(x => x.n);
let unverified = null;
for (const p of data.pages) for (const b of p.B) for (const l of b.L || []) {
  const n = S.normalize(l.replace(/\[\[[^\]]*\]\]/g, ' '));
  if (!unverified && n.length >= 16 && /^[a-z ]+$/.test(n) && !indexed.some(t => t.includes(n))) unverified = n;
}

const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
  '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml'};

test('reader search: verified index only, keyboard, addresses, offline, missing index', {timeout: 120000}, async () => {
  assert.ok(query, 'the committed index has a word two entries share');
  assert.ok(unverified, 'the reader data has a line the index does not hold');
  const state = {offline: false, noIndex: false, served: 0};
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    // Counted on arrival: a request already in flight when the test goes offline (a page image from the
    // step before) must not look like a fetch made while searching.
    if (state.offline) { res.writeHead(503); res.end(); return; }
    state.served++;
    // A slow network: the page is "complete" before its data has arrived, so the test must wait for boot (issue #728).
    if (url.pathname === '/data/search.json' && !state.noIndex) await new Promise(r => setTimeout(r, BOOT_DELAY_MS));
    if (state.noIndex && url.pathname === '/data/search.json') { res.writeHead(404); res.end(); return; }
    const file = path.normalize(path.join(siteDir, decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
    if (!file.startsWith(siteDir)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + server.address().port + '/';
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-search-'));
  try {
    await withBrowser({connect: CDP.connect, launch: async () => {
      const port = await freePort();
      const proc = spawn(chromeBin(), silentChromeArgs(['--headless=new', '--no-sandbox', '--remote-debugging-port=' + port, '--user-data-dir=' + profile, '--no-first-run', '--disable-gpu', 'about:blank']), {stdio: 'ignore'});
      for (let i = 0; i < 60; i++) {
        try { const j = await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, wsUrl: j.webSocketDebuggerUrl}; }
        catch { await new Promise(r => setTimeout(r, 100)); }
      }
      proc.kill(); throw Error('Chrome did not start');
    }}, async cdp => {
      const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'}), {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
      const send = (m, p = {}) => cdp.send(m, p, sessionId);
      await send('Page.enable'); await send('Runtime.enable');
      const errors = [];
      cdp.on(m => { if (m.method === 'Runtime.exceptionThrown') errors.push(m.params?.exceptionDetails?.exception?.description || 'exception'); });
      const ev = async expression => {
        const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
        if (r.exceptionDetails) throw new Error('eval failed: ' + (r.exceptionDetails.exception?.description || expression));
        return r.result.value;
      };
      const until = async (expression, what) => {
        for (let i = 0; i < 300; i++) { if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return; await new Promise(r => setTimeout(r, 50)); }
        throw new Error('timed out waiting for ' + what);
      };
      const CODES = {Enter: 13, ArrowDown: 40, ArrowUp: 38, Escape: 27};
      const key = async k => {
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: k, code: k, windowsVirtualKeyCode: CODES[k] || 0, ...(k === 'Enter' ? {text: '\r'} : {})});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, code: k});
      };
      const open = async (width, height) => {
        await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
        await send('Page.navigate', {url: 'about:blank'});
        await send('Page.navigate', {url: base});
        await until('window.__jc && window.__jc.book && window.__jc.booted && document.readyState === "complete"', 'reader boot');
      };
      const openSearch = async () => {
        if (await ev('document.querySelector("#searchp").hidden')) {
          await ev('document.querySelector("#b-menu").click()');
          await ev('document.querySelector("#b-search").click()');
        }
        await until('document.activeElement && document.activeElement.id === "q"', 'search field focused');
      };
      const type = async text => {
        await ev('(() => { const q = document.querySelector("#q"); q.value = ""; q.dispatchEvent(new Event("input")); })()');
        await send('Input.insertText', {text});
      };
      const shown = () => ev('[...document.querySelectorAll("#results a.go")].map(a => a.getAttribute("href"))');

      for (const [width, height] of [[1280, 900], [390, 844]]) {
        await open(width, height);
        await openSearch();

        // 1. Results are the index's own results for the query, as links.
        const want = S.search(prepared, query).map(e => e.a);
        await type(query);
        await until(`document.querySelectorAll("#results a.go").length === ${want.length}`, 'results');
        assert.deepEqual(await shown(), want);
        assert.equal(await ev('document.querySelector("#results .cnt").textContent'), String(want.length));
        assert.equal(await ev('document.querySelectorAll("#results mark").length > 0'), true, 'the match is marked');
        assert.equal(await ev('document.documentElement.scrollWidth <= innerWidth'), true, 'no horizontal page scroll at ' + width);
        // Each result names its kind and page to a screen reader only (#260): the suffix is in the
        // link's text but takes no room on screen, so the results show the work alone.
        assert.equal(await ev(`[...document.querySelectorAll("#results a.go")].every(a => {
          const s = a.lastElementChild; if (!s || !/^, (line|card), page \\S/.test(s.textContent)) return false;
          const r = s.getBoundingClientRect(), c = getComputedStyle(s);
          return c.position === "absolute" && r.width <= 1 && r.height <= 1 && c.overflow === "hidden";
        })`), true, 'the result label is visually hidden');

        // 2. Keyboard: down into the list, down and up through it, up back to the field.
        await key('ArrowDown');
        assert.equal(await ev('document.activeElement.getAttribute("href")'), want[0]);
        await key('ArrowDown');
        assert.equal(await ev('document.activeElement.getAttribute("href")'), want[1]);
        await key('ArrowUp');
        await key('ArrowUp');
        assert.equal(await ev('document.activeElement.id'), 'q');

        // 3. Enter opens the first result at its address: the search closes and
        // the reader shows that page with that line in focus.
        const [, page, b, l] = /^#study-([a-z0-9]+)-(\d+)-(\d+)$/.exec(want[0]);
        await key('Enter');
        await until('document.querySelector("#searchp").hidden', 'search closed');
        await until(`document.querySelector('.sheet[data-pid="${page}"] [data-k="${b}-${l}"].on')`, 'the line in focus');
        assert.equal(await ev('window.__jc.side'), 'book');

        // 4. With the network gone, search still works from the loaded index.
        // Let loads the navigation above started (the facsimile index, data/cards.json, is fetched
        // lazily) finish first: one in flight when the count is taken lands after it (seen on main).
        for (let last = -1; last !== state.served;) { last = state.served; await new Promise(r => setTimeout(r, 300)); }
        state.offline = true;
        const before = state.served;
        await openSearch();
        await type(query.slice(0, -1));
        const wantOffline = S.search(prepared, query.slice(0, -1)).map(e => e.a);
        await until(`document.querySelectorAll("#results a.go").length === ${wantOffline.length}`, 'offline results');
        assert.deepEqual(await shown(), wantOffline);
        assert.equal(state.served, before, 'nothing was fetched while searching');
        state.offline = false;

        // 5. A machine reading no author review settles finds nothing.
        await type(unverified);
        await until('document.querySelector("#results .cnt")', 'count');
        assert.equal(await ev('document.querySelector("#results .cnt").textContent'), '0');
        assert.deepEqual(await shown(), []);

        // 6. One character finds nothing; Escape closes the search.
        await type(query[0]);
        assert.equal(await ev('document.querySelector("#results").textContent'), '');
        await key('Escape');
        assert.equal(await ev('document.querySelector("#searchp").hidden'), true);
      }

      // 7. Without an index the search finds nothing, quietly.
      state.noIndex = true;
      await open(1280, 900);
      await openSearch();
      await type(query);
      await until('document.querySelector("#results .cnt")', 'count without an index');
      assert.equal(await ev('document.querySelector("#results .cnt").textContent'), '0');
      assert.deepEqual(errors, []);
    });
  } finally {
    server.close();
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100}); // Chrome helpers can still be writing just after the browser exits
  }
});
