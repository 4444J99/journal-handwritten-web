// Cite in the live page (journal-handwritten-web #394): the Cite control in
// site/index.html, driven in headless Chrome over the real site/ directory.
// The source tree's data/cite.json lists no pieces (only a public build lists
// released ones), so the server answers that path with a fixture record that releases one
// addressable piece; every other piece stays unreleased. Covers: the dock
// control only for a released version, both formats in the dialog, Copy
// through the clipboard and the selected-text fallback, the Cite button in
// Coordinates carrying the selected line and sub-word span, refusal for an
// unreleased piece, and no control at all without the record. No poem text is
// written into this file: the pieces are read from site/data/j.json at run time.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {existsSync, readdirSync, readFileSync} from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, withBrowser} from '../tools/cdp_client.mjs';
import {freePort} from '../studio-cf/tests/helpers/wrangler.mjs';
import silentBrowser from '../tools/silent_browser.cjs'; const {silentChromeArgs} = silentBrowser;
import * as C from '../site/reader-coords.js';
import {FORMAT, FORMAT_VERSION, stateOf} from '../site/cite-layer.mjs';

function chromeBin(){
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  for (const base of [path.join(os.homedir(), '.cache', 'ms-playwright'), '/opt/pw-browsers']) {
    try {
      const hits = readdirSync(base).filter(d => d.startsWith('chromium_headless_shell-')).sort();
      if (hits.length) return path.join(base, hits[hits.length - 1], 'chrome-headless-shell-linux64', 'chrome-headless-shell');
    } catch {}
  }
  return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
}
const CHROME = chromeBin();

const siteDir = fileURLToPath(new URL('../site/', import.meta.url));
const data = JSON.parse(readFileSync(path.join(siteDir, 'data', 'j.json'), 'utf8'));
const pages = Object.fromEntries(data.pages.map(p => [p.id, p]));

// The released piece: the first with an addressable version that has a word
// of three or more characters. The unreleased one: any other piece.
let target = null;
for (const pc of data.pieces) {
  if (target) break;
  for (const v of pc.V) {
    if (!C.addressable(v, pages, data.acceptedReadings)) continue;
    const ast = C.buildAst(C.versionLines(v, pages));
    const line = ast.lines.find(l => l.words.some(w => w.chars.length > 2));
    if (line) { target = {pc, version: v.id, line, word: line.words.find(w => w.chars.length > 2)}; break; }
  }
}
const other = target && data.pieces.find(pc => pc.id !== target.pc.id);
const BASE = 'https://cite.example.test';
const record = target && {
  _doc: 'fixture', format: FORMAT, formatVersion: FORMAT_VERSION, generator: 'fixture',
  credit: 'A. Fixture', site: 'versforms', base: BASE,
  pieces: [{pieceId: target.pc.id, vf: 'vf-' + target.pc.id, versions: target.pc.V.map((v, i) => ({
    versionId: v.id, vf: `vf-${target.pc.id}.${i + 1}`, address: `/#piece/${target.pc.id}/${v.id}`,
    earliest: '2014-01-01', latest: '2015-12-31', state: stateOf('2014-01-01', '2015-12-31')}))}],
};

const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
  '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml'};

test('cite: released versions only, both formats, copy and its fallback, coordinates', {timeout: 120000,
  skip: existsSync(CHROME) ? false : 'Chrome not found (set CHROME_BIN)'}, async () => {
  assert.ok(target && other, 'an addressable piece and a second piece exist in site/data/j.json');
  let serveRecord = 'fixture'; // 'fixture', 'source' (the committed file, no pieces) or 'none' (404)
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    if (url.pathname === '/data/cite.json') {
      if (serveRecord === 'none') { res.writeHead(404); res.end(); return; }
      if (serveRecord === 'source') { res.setHeader('content-type', 'application/json'); res.end(await fs.readFile(path.join(siteDir, 'data', 'cite.json'))); return; }
      res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(record)); return;
    }
    const file = path.normalize(path.join(siteDir, decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
    if (!file.startsWith(siteDir)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + server.address().port + '/';
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-cite-'));
  try {
    await withBrowser({connect: CDP.connect, launch: async () => {
      const port = await freePort();
      const proc = spawn(CHROME, silentChromeArgs(['--headless=new', '--no-sandbox', '--remote-debugging-port=' + port, '--user-data-dir=' + profile, '--no-first-run', '--disable-gpu', 'about:blank']), {stdio: 'ignore'});
      for (let i = 0; i < 60; i++) {
        try { const j = await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, wsUrl: j.webSocketDebuggerUrl}; }
        catch { await new Promise(r => setTimeout(r, 100)); }
      }
      proc.kill(); throw Error('Chrome did not start');
    }}, async cdp => {
      const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'}), {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
      const send = (m, p = {}) => cdp.send(m, p, sessionId);
      await send('Page.enable'); await send('Runtime.enable');
      try { await cdp.send('Browser.grantPermissions', {origin: base.slice(0, -1), permissions: ['clipboardReadWrite', 'clipboardSanitizedWrite']}); } catch {}
      const errors = [];
      cdp.on(m => { if (m.method === 'Runtime.exceptionThrown') errors.push(m.params?.exceptionDetails?.exception?.description || 'exception'); });
      const ev = async expression => {
        const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true, userGesture: true});
        if (r.exceptionDetails) throw new Error('eval failed: ' + (r.exceptionDetails.exception?.description || expression));
        return r.result.value;
      };
      const until = async (expression, what) => {
        for (let i = 0; i < 300; i++) { if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return; await new Promise(r => setTimeout(r, 50)); }
        throw new Error('timed out waiting for ' + what);
      };
      const key = async k => {
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: k, code: k, windowsVirtualKeyCode: {Escape: 27}[k] || 0});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, code: k});
      };
      const open = async (hash, width = 1280, height = 900) => {
        await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
        // A loaded runner can leave one Page.navigate unanswered (seen once: "no answer from Chrome within 30000 ms").
        // Navigation is idempotent, so wait a shorter time per try and ask again, then fail with the last error.
        const navigate = async url => {
          let last;
          for (let attempt = 0; attempt < 3; attempt++) {
            try { return await cdp.send('Page.navigate', {url}, sessionId, 15000); } catch (e) { last = e; if (!/no answer from Chrome/.test(e.message)) throw e; }
          }
          throw last;
        };
        await navigate('about:blank');
        await navigate(base + hash);
        // __jc and readyState arrive before boot() finishes loading data and applying the hash.
        await until('window.__jc?.booted && window.__jc.book && !window.__jc.xfer && document.readyState === "complete"', 'reader boot');
      };
      const shown = '(() => { const b = document.querySelector("#v-cite-btn"); return !!b && !b.hidden; })()';
      const dialogText = '[...document.querySelectorAll(".cite-dialog textarea")].map(t => t.value)';
      const versionHash = '#piece/' + target.pc.id + '/' + target.version;
      const n = target.pc.V.findIndex(v => v.id === target.version) + 1;
      const today = () => ev('(() => { const d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); })()');

      for (const [width, height] of [[1280, 900], [390, 844]]) {
        // 1. A released version: the dock control is there, and opens both formats.
        await open(versionHash, width, height);
        await until(shown, 'Cite control for a released version');
        assert.equal(await ev('document.body.classList.contains("hascite")'), true);
        await ev('document.querySelector("#v-cite-btn").click()');
        await until('document.querySelector(".cite-dialog[open]")', 'Cite dialog');
        const [prose, bib] = await ev(dialogText);
        const accessed = await today();
        assert.equal(prose, `A. Fixture. vf-${target.pc.id}, version vf-${target.pc.id}.${n}. Date of writing: 2014-01-01 to 2015-12-31. `
          + `versforms. ${BASE}/#piece/${target.pc.id}/${target.version}. Accessed ${accessed}.`);
        assert.ok(bib.startsWith(`@online{vf-${target.pc.id}.${n},\n  author = {A. Fixture},\n`));
        assert.ok(bib.includes(`  urldate = {${accessed}},\n`));
        assert.equal(await ev('document.activeElement && document.activeElement.textContent'), 'Close');
        assert.equal(await ev('document.documentElement.scrollWidth <= innerWidth'), true, 'no horizontal page scroll at ' + width);

        // 2. Copy: the clipboard holds exactly the prose citation, or (no
        // clipboard here) the fallback leaves it selected; either way it says so.
        await ev('document.querySelector(".cite-dialog [data-format=prose]").click()');
        await until('/^Prose: /.test(document.querySelector(".cite-dialog [role=status]").textContent)', 'copy status');
        const status = await ev('document.querySelector(".cite-dialog [role=status]").textContent');
        if (status === 'Prose: copied') {
          const clip = await ev('navigator.clipboard.readText().catch(() => null)');
          if (clip !== null) assert.equal(clip, prose);
        } else {
          assert.equal(status, 'Prose: not copied; the text is selected');
        }

        // 3. With neither clipboard nor copy command, the text is selected for a manual copy.
        await ev(`(() => { Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: () => Promise.reject(new Error('denied'))}});
          document.execCommand = () => false; })()`);
        await ev('document.querySelector(".cite-dialog [data-format=biblatex]").click()');
        await until('document.querySelector(".cite-dialog [role=status]").textContent === "BibLaTeX: not copied; the text is selected"', 'fallback status');
        assert.deepEqual(await ev('(() => { const a = document.activeElement; return [a.id, a.selectionStart, a.selectionEnd, a.value.length]; })()'),
          ['cite-biblatex', 0, bib.length, bib.length]);

        // 4. Escape closes the dialog.
        await key('Escape');
        assert.equal(await ev('document.querySelector(".cite-dialog")'), null);
      }

      // 5. In Coordinates, Cite carries the selected line, then a sub-word span.
      await open(versionHash + '/' + target.line.id);
      await until('window.__jc.coords() && window.__jc.coords().address', 'Coordinates at a line');
      await until('document.querySelector(".vc-bar [data-cite]")', 'Cite in Coordinates');
      await ev('document.querySelector(".vc-bar [data-cite]").click()');
      await until('document.querySelector(".cite-dialog[open]")', 'Cite dialog over Coordinates');
      let [lineProse, lineBib] = await ev(dialogText);
      assert.ok(lineProse.includes(`${BASE}/${versionHash}/${target.line.id} (coordinate ${target.line.id}).`), lineProse);
      assert.ok(lineBib.includes(`  addendum = {Coordinate ${target.line.id}},\n`));
      await key('Escape');
      assert.equal(await ev('document.querySelector(".cite-dialog")'), null);
      assert.ok(await ev('window.__jc.coords()'), 'Coordinates stays open under Cite');
      const span = target.word.coord + '.C02';
      await ev(`window.__jc.coords() && document.querySelector('.vc-w[data-coord="${target.word.coord}"]').click()`);
      await until(`document.querySelector(".vc-loupe [data-chip=C02]")`, 'loupe');
      await ev('document.querySelector(".vc-loupe [data-chip=C02]").click()');
      await until(`window.__jc.coords().address === ${JSON.stringify(span)}`, 'sub-word span selected');
      await ev('document.querySelector(".vc-bar [data-cite]").click()');
      await until('document.querySelector(".cite-dialog[open]")', 'Cite dialog for a span');
      [lineProse] = await ev(dialogText);
      assert.ok(lineProse.includes(`/${versionHash}/${span} (coordinate ${span}).`), lineProse);
      await key('Escape');

      // 6. An unreleased piece has no Cite control, and Coordinates offers none.
      const otherHash = '#piece/' + other.id + '/' + other.V[other.top].id;
      await open(otherHash);
      await until('window.__jc.book().pid', 'unreleased piece open');
      await new Promise(r => setTimeout(r, 300));
      assert.equal(await ev(shown), false, 'no Cite control for an unreleased piece');
      assert.equal(await ev('document.body.classList.contains("hascite")'), false);
      const addressable = other.V.find(v => C.addressable(v, pages, data.acceptedReadings));
      if (addressable) {
        await open('#piece/' + other.id + '/' + addressable.id + '/L01');
        await until('window.__jc.coords()', 'Coordinates for an unreleased piece');
        assert.equal(await ev('document.querySelector(".vc-bar [data-cite]")'), null);
      }

      // 7. With the source tree's record (no pieces), or with none, nothing is citable.
      for (const mode of ['source', 'none']) {
        serveRecord = mode;
        await open(versionHash);
        await until('window.__jc.book().pid', 'reader open (' + mode + ')');
        await new Promise(r => setTimeout(r, 300));
        assert.equal(await ev(shown), false, 'no Cite control: ' + mode);
      }
      assert.deepEqual(errors, []);
    });
  } finally {
    await new Promise(r => server.close(r));
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100}); // Chrome helpers can still be writing just after the browser exits
  }
});
