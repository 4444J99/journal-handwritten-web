// Reader coordinates in the live page (JHW #216): the Coordinates dialog in
// site/index.html, driven in headless Chrome over the real site/ directory.
// Covers the stable address #piece/<piece>/<version>/<address> (open, write
// back, close), keyboard use, the notes drawer, the hidden dock button for a
// version without coordinates, and phone width. The only change to what the
// page loads is data/notes.json, replaced by one fixture note so the drawer
// has something to show. No poem text is written into this file: the target
// version and word are read from site/data/j.json at run time.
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
import * as C from '../site/reader-coords.js';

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
const data = JSON.parse(readFileSync(path.join(siteDir, 'data', 'j.json'), 'utf8'));
const pages = Object.fromEntries(data.pages.map(p => [p.id, p]));

// First addressable version with a word that has punctuation and three or
// more characters, and its next word on the same line; and one version the
// reader cannot address, if the data has one.
let target = null, refused = null, single = null;
for (const pc of data.pieces) if (!single && pc.V.length === 1 && C.addressable(pc.V[0], pages, data.acceptedReadings)) single = {piece: pc.id, version: pc.V[0].id};
for (const pc of data.pieces) for (const v of pc.V) {
  if (!C.addressable(v, pages, data.acceptedReadings)) { refused ||= {piece: pc.id, version: v.id}; continue; }
  if (target) continue;
  const ast = C.buildAst(C.versionLines(v, pages));
  for (const line of ast.lines) {
    const shown = C.lineParts(line).filter(p => p.t === 'word').map(p => p.w);
    const i = shown.findIndex(w => w.punct.length && w.chars.length > 2);
    if (i >= 0 && i + 1 < shown.length) { target = {piece: pc.id, version: v.id, line, word: shown[i], next: shown[i + 1]}; break; }
  }
}

const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
  '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml'};

function notesFixture(){
  // One footnote on the target word's line, with a word selector over the
  // target word. Text is a fixed technical label, not writing about a poem.
  // Selector offsets are code points, as the studio stores them.
  const cp = n => Array.from(target.line.text.slice(0, n)).length;
  const start = cp(target.word.span[0]), end = cp(target.word.span[1]);
  return {format: 'versforms-notes-sidecar', version: 1, records: [{
    id: 'fixture-coords-1', revisionId: 'fixture-coords-1-r1', family: 'note', kind: 'footnote',
    pieceId: target.piece, versionId: target.version, lineId: target.line.sourceLineId,
    word: {quote: target.line.text.slice(...target.word.span), start, end}, text: 'fixture note', citations: [],
    credit: 'test', poemDate: {certainty: 'unknown', value: null}, noteDate: '2026-12-01', fixture: false}]};
}

test('reader coordinates: stable addresses, keyboard, notes drawer and phone width in the live page', {timeout: 90000}, async () => {
  assert.ok(target, 'an addressable version with a punctuated word exists in site/data/j.json');
  let delayModule = 0; // ms; holds back reader-coords.js to test a pending open
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    if (delayModule && url.pathname === '/reader-coords.js') await new Promise(r => setTimeout(r, delayModule));
    if (url.pathname === '/data/notes.json') { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(notesFixture())); return; }
    const file = path.normalize(path.join(siteDir, decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
    if (!file.startsWith(siteDir)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + server.address().port + '/';
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-coords-'));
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
      const key = async (k, code = k) => {
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: k, code, windowsVirtualKeyCode: {Enter: 13, Escape: 27, ArrowRight: 39}[k] || 0, ...(k === 'Enter' ? {text: '\r'} : {})});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, code});
      };
      const open = async (hash, width, height) => {
        await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
        await send('Page.navigate', {url: 'about:blank'});
        await send('Page.navigate', {url: base + hash});
        // __jc and readyState arrive before boot() finishes loading data and applying the hash.
        await until('window.__jc?.booted && window.__jc.book && !window.__jc.xfer && document.readyState === "complete"', 'reader boot');
      };
      const versionHash = '#piece/' + target.piece + '/' + target.version;
      const charAddress = target.word.coord + '.C02';

      for (const [width, height] of [[1280, 900], [390, 844]]) {
        // 1. An address in the URL opens the dialog with that part selected.
        await open(versionHash + '/' + charAddress, width, height);
        await until('window.__jc.coords() && window.__jc.coords().address', 'dialog at address');
        let st = await ev('window.__jc.coords()');
        assert.equal(st.address, charAddress);
        assert.equal(st.loupe, true);
        assert.equal(st.focused, target.word.coord, 'the addressed word has focus');
        assert.equal(await ev('location.hash'), versionHash + '/' + charAddress);
        assert.equal(await ev('document.querySelector(".vc-loupe .vc-chip[aria-pressed=true] small").textContent'), 'C02');
        assert.equal(st.notes, 1, 'the fixture note is mapped to this version');

        // 2. Keyboard: Escape closes the loupe, ArrowRight walks to the next
        // word, Enter opens the loupe there and the URL follows.
        await key('Escape');
        assert.equal((await ev('window.__jc.coords()')).loupe, false);
        await key('ArrowRight');
        assert.equal((await ev('window.__jc.coords()')).focused, target.next.coord);
        await key('Enter');
        await until(`window.__jc.coords().address === ${JSON.stringify(target.next.coord)}`, 'next word selected');
        assert.equal(await ev('location.hash'), versionHash + '/' + target.next.coord);

        // 3. Line, stanza and sentence each have their own address.
        await ev('[...document.querySelectorAll(".vc-loupe button")].find(b => b.textContent.startsWith("Line ")).click()');
        assert.equal(await ev('location.hash'), versionHash + '/' + target.line.id);

        // 4. The notes drawer lists the note; its button selects the word.
        await ev('[...document.querySelectorAll(".vc-bar button")].find(b => b.textContent.startsWith("Notes")).click()');
        assert.equal((await ev('window.__jc.coords()')).drawer, true);
        assert.equal(await ev('document.querySelectorAll(".vc-drawer .vc-note").length'), 1);
        await ev('document.querySelector(".vc-drawer .vc-note button").click()');
        assert.equal((await ev('window.__jc.coords()')).address, target.word.coord);
        assert.equal(await ev('document.querySelector(".vc-drawer .vc-note").classList.contains("vc-target")'), true);
        assert.equal(await ev(`document.querySelector('.vc-w[data-coord="${target.word.coord}"]').classList.contains("vc-noted")`), true);

        // 4a. Activating a notes filter from the keyboard keeps focus on it.
        await ev('document.querySelector(".vc-drawer [data-filter=footnote]").focus()');
        await key('Enter');
        assert.equal(await ev('document.activeElement && document.activeElement.dataset.filter'), 'footnote');
        await ev('document.querySelector(".vc-drawer [data-filter=all]").click()');

        // 4a2. Markings combine: a struck word that carries a note keeps its
        // strikethrough, and the note mark stays (a background line).
        assert.deepEqual(await ev(`(() => { const b = document.querySelector('.vc-w[data-coord="${target.word.coord}"]'); b.classList.add('vc-struck');
          const cs = getComputedStyle(b), out = [cs.textDecorationLine, cs.backgroundImage !== 'none']; b.classList.remove('vc-struck'); return out; })()`), ['line-through', true]);

        // 4b. A word-specific note is not highlighted for another word on its line.
        await ev(`document.querySelector('.vc-w[data-coord="${target.next.coord}"]').click()`);
        assert.equal(await ev('document.querySelector(".vc-drawer .vc-note").classList.contains("vc-target")'), false);
        // 4c. Activating a character chip from the keyboard keeps focus on that chip.
        await ev('document.querySelector(".vc-loupe [data-chip=C02]").focus()');
        await key('Enter');
        assert.equal(await ev('document.activeElement && document.activeElement.dataset.chip'), 'C02');
        assert.equal((await ev('window.__jc.coords()')).address, target.next.coord + '.C02');
        await ev(`document.querySelector('.vc-w[data-coord="${target.word.coord}"]').click()`);

        // 4d. Copy link gives visible feedback: the button says Copied, or,
        // without clipboard access, the bar shows the link itself.
        await ev('[...document.querySelectorAll(".vc-bar button")].find(b => b.textContent === "Copy link").click()');
        await until('[...document.querySelectorAll(".vc-bar button")].some(b => b.textContent === "Copied") || document.querySelector(".vc-bar .vc-addr").textContent === location.href', 'copy feedback');

        // 5. Phone width and desktop: nothing scrolls sideways.
        assert.equal(await ev('document.documentElement.scrollWidth <= innerWidth'), true, 'no horizontal page scroll at ' + width);
        assert.equal(await ev('(() => { const d = document.querySelector(".vc-dialog"); return d.scrollWidth <= d.clientWidth + 1; })()'), true, 'no horizontal dialog scroll at ' + width);

        // 6. Escape closes loupe, then drawer, then the dialog; the URL goes
        // back to the version's own address.
        for (let i = 0; i < 3; i++) await key('Escape');
        assert.equal(await ev('window.__jc.coords()'), null);
        assert.equal(await ev('document.querySelector(".vc-dialog")'), null);
        assert.equal(await ev('location.hash'), versionHash);

        // 7. The dock button opens it again for the same version.
        await until('document.querySelector("#v-coords") && !document.querySelector("#v-coords").hidden', 'dock button shown');
        await ev('document.querySelector("#v-coords").click()');
        await until('window.__jc.coords()', 'dialog from dock button');
        await key('Escape');
        assert.equal(await ev('window.__jc.coords()'), null);
      }

      // 8. A well-formed address that names nothing opens the dialog with no
      // selection; a malformed one is ignored the same way. Neither crashes.
      await open(versionHash + '/P99.S01.L01.W01', 1280, 900);
      await until('window.__jc.coords()', 'dialog for unknown address');
      assert.equal((await ev('window.__jc.coords()')).address, null);
      await open(versionHash + '/not-an-address', 1280, 900);
      await until('window.__jc.coords()', 'dialog for malformed address');
      assert.equal((await ev('window.__jc.coords()')).address, null);

      // 8b. A single-version piece has no version controls, but its
      // Coordinates button is still shown (alone in the Versions dock).
      assert.ok(single, 'a single-version addressable piece exists');
      await open('#piece/' + single.piece + '/' + single.version, 1280, 900);
      await until('document.querySelector("#v-coords") && !document.querySelector("#v-coords").hidden', 'single-version button');
      await ev('window.__jc.ui && window.__jc.ui(true)');
      assert.equal(await ev('document.body.classList.contains("hascoords")'), true);
      assert.notEqual(await ev('getComputedStyle(document.querySelector("#dock-ver")).display'), 'none');
      assert.equal(await ev('getComputedStyle(document.querySelector("#v-old").parentElement).display'), 'none', 'no version controls for one version');
      await ev('document.querySelector("#v-coords").click()');
      await until('window.__jc.coords()', 'dialog for single-version piece');
      await key('Escape');

      // 8c. A deep-link open still waiting on the module is cancelled when
      // the reader changes source (a page turn) before the module arrives.
      delayModule = 1500;
      await send('Network.enable'); await send('Network.setCacheDisabled', {cacheDisabled: true});
      await send('Page.navigate', {url: 'about:blank'});
      await send('Page.navigate', {url: base + versionHash + '/' + target.word.coord});
      await until('window.__jc && window.__jc.book && window.__jc.book().pid', 'reader boot (delayed module)');
      await ev('window.__jc.setMode && (document.dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowRight", bubbles: true})), 1)');
      await new Promise(r => setTimeout(r, 2500));
      const turned = await ev('location.hash');
      assert.equal(await ev('window.__jc.coords()'), null, 'no stale dialog after a page turn: ' + turned);
      // Tapping a different line on the same page (a different focused
      // block, and possibly a different source) also cancels it.
      await send('Page.navigate', {url: 'about:blank'});
      await send('Page.navigate', {url: base + versionHash + '/' + target.word.coord});
      await until('window.__jc && window.__jc.book && window.__jc.book().focus && document.querySelectorAll(".wl[data-k], .ln.has[data-k]").length > 1', 'reader boot (delayed module, lines)');
      const tapped = await ev(`(() => { const f = window.__jc.book().focus; const el = [...document.querySelectorAll(".wl[data-k], .ln.has[data-k]")].find(e => e.dataset.k !== f.k && e.closest("[data-pid]")?.dataset.pid === f.pid); if (!el) return null; el.click(); return el.dataset.k; })()`);
      assert.ok(tapped, 'another line on the page to tap');
      await new Promise(r => setTimeout(r, 2500));
      assert.equal(await ev('window.__jc.coords()'), null, 'no stale dialog after tapping another line');
      // Tapping away and back to the original line before the module
      // arrives leaves the reader where it was, but still cancels the open.
      await send('Page.navigate', {url: 'about:blank'});
      await send('Page.navigate', {url: base + versionHash + '/' + target.word.coord});
      await until('window.__jc && window.__jc.book && window.__jc.book().focus && document.querySelectorAll(".wl[data-k], .ln.has[data-k]").length > 1', 'reader boot (delayed module, away and back)');
      const back = await ev(`(() => { const f = window.__jc.book().focus, all = [...document.querySelectorAll(".wl[data-k], .ln.has[data-k]")].filter(e => e.closest("[data-pid]")?.dataset.pid === f.pid);
        const other = all.find(e => e.dataset.k !== f.k); if (!other) return null; other.click();
        const again = [...document.querySelectorAll(".wl[data-k], .ln.has[data-k]")].find(e => e.dataset.k === f.k && e.closest("[data-pid]")?.dataset.pid === f.pid); again?.click();
        const g = window.__jc.book().focus; return g && g.pid === f.pid && g.k === f.k; })()`);
      assert.equal(back, true, 'focus returned to the original line');
      await new Promise(r => setTimeout(r, 2500));
      assert.equal(await ev('window.__jc.coords()'), null, 'no stale dialog after tapping away and back');
      // Without a source change the same delayed deep link still opens.
      await send('Page.navigate', {url: 'about:blank'});
      await send('Page.navigate', {url: base + versionHash + '/' + target.word.coord});
      await until('window.__jc.coords() && window.__jc.coords().address', 'delayed deep link opens');
      delayModule = 0;
      await send('Network.setCacheDisabled', {cacheDisabled: false});

      // 9. A version the reader cannot address gets no button and no dialog.
      if (refused) {
        await open('#piece/' + refused.piece + '/' + refused.version + '/L01', 1280, 900);
        await new Promise(r => setTimeout(r, 500));
        assert.equal(await ev('window.__jc.coords()'), null);
        assert.equal(await ev('!!document.querySelector("#v-coords") && document.querySelector("#v-coords").hidden'), true);
      }
      assert.deepEqual(errors, []);
    });
  } finally {
    await new Promise(r => server.close(r));
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100}); // Chrome helpers can still be writing just after the browser exits
  }
});
