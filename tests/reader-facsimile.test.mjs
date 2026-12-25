// Reader facsimile view (JHW #251) in the live page: site/index.html driven in
// headless Chrome over the real site/ directory, with the real
// site/data/cards.json. Covers the menu button (shown only for a page with a
// facsimile package), the three panels (scan, reading where an edition
// exists, card), the card rendered as text, keyboard use (tabs, arrows,
// Home/End, Escape, focus return), the reader's own keys held off while the
// dialog is open, and phone width. No poem text is written into this file:
// the pages, line counts and card rows are read from the data at run time.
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
import * as F from '../site/reader-facsimile.mjs';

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
const index = F.readIndex(JSON.parse(readFileSync(path.join(siteDir, 'data', 'cards.json'), 'utf8')));
// A page with an edition, a page with a package but no edition, and a reader page with no package.
const withEdition = Object.keys(index).find(p => index[p].editions.length);
const noEdition = Object.keys(index).find(p => !index[p].editions.length);
const noPackage = data.pages.map(p => p.id).find(p => !(p in index));
const editionLines = withEdition ? index[withEdition].editions.reduce((n, e) =>
  n + (readFileSync(path.join(siteDir, e.href), 'utf8').match(/<div class="line"/g) || []).length, 0) : 0;

const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
  '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml'};

test('reader facsimile view: scan, reading and card, keyboard and phone width in the live page', {timeout: 120000}, async () => {
  assert.ok(withEdition && noEdition && noPackage, 'the data has a page with an edition, one without, and one with no package');
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    const file = path.normalize(path.join(siteDir, decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
    if (!file.startsWith(siteDir)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + server.address().port + '/';
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-facsimile-'));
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
      const VK = {Enter: 13, Escape: 27, ArrowLeft: 37, ArrowRight: 39, Home: 36, End: 35, Tab: 9};
      const key = async (k, code = k) => {
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: k, code, windowsVirtualKeyCode: VK[k] || 0, ...(k === 'Enter' ? {text: '\r'} : {})});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, code});
      };
      const open = async (hash, width, height) => {
        await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
        await send('Page.navigate', {url: 'about:blank'});
        await send('Page.navigate', {url: base + hash});
        // __jc and readyState arrive before boot() has its data. For a #read- page boot
        // then opens the book, which closes the menu, so wait before a step opens the menu.
        const side = hash.startsWith('#read-') ? 'book' : 'canvas';
        await until(`window.__jc?.booted && window.__jc.side === "${side}" && !window.__jc.xfer`, 'reader boot');
        assert.equal(await ev('window.__jc.facsReady()'), true, 'facsimile module and index load');
      };
      const state = () => ev('window.__jc.facsimile()');
      const entry = index[withEdition];

      for (const [width, height] of [[1280, 900], [390, 844]]) {
        // 1. A page with a package: the menu offers the view; the button opens it on the scan.
        await open('#read-' + withEdition, width, height);
        await ev('window.__jc.ui(true)');
        await until('!document.querySelector("#b-facs").hidden', 'facsimile button shown');
        await ev('document.querySelector("#b-facs").focus()');
        assert.equal(await ev('document.activeElement.id'), 'b-facs', 'the menu is open and its button holds focus');
        await ev('document.querySelector("#b-facs").click()');
        await until('window.__jc.facsimile()', 'dialog open');
        let st = await state();
        assert.deepEqual(st.panels, ['scan', 'reading', 'card']);
        assert.equal(st.panel, 'scan');
        assert.equal(st.id, entry.id);
        assert.equal(await ev('document.querySelector("#fx-dialog").open'), true);
        assert.equal(await ev('document.activeElement.id'), 'fx-tab-scan', 'focus starts on the selected tab');
        assert.equal(await ev('document.querySelector("#fx-panel-scan img").getAttribute("alt")'), entry.alt);
        assert.equal(await ev('new URL(document.querySelector("#fx-panel-scan img").src).pathname'), '/' + entry.scan.src);
        await until('document.querySelector("#fx-panel-scan img").complete && document.querySelector("#fx-panel-scan img").naturalWidth > 0', 'scan loaded');
        assert.equal(await ev('document.querySelector("#ov").hidden'), true, 'the menu closes behind the dialog');

        // 2. The reader's own keys do not act behind the dialog.
        const pid = (await ev('window.__jc.book()')).pid;
        // 3. ArrowRight moves to the reading: the edition's lines, as text.
        await key('ArrowRight');
        st = await state();
        assert.equal(st.panel, 'reading');
        assert.equal(await ev('document.activeElement.id'), 'fx-tab-reading');
        assert.equal(await ev('document.querySelector("#fx-panel-scan").hidden'), true);
        await until(`document.querySelectorAll("#fx-panel-reading .fx-text .line").length === ${editionLines}`, 'edition lines');
        assert.equal(await ev('document.querySelectorAll("#fx-panel-reading script, #fx-panel-reading [id], #fx-panel-reading img").length'), 0, 'only text is imported');
        assert.equal(await ev('new URL(document.querySelector("#fx-panel-reading .fx-more a").href).pathname'), '/' + entry.editions[0].href);
        assert.equal((await ev('window.__jc.book()')).pid, pid, 'the page did not turn behind the dialog');

        // 4. ArrowRight again: the card, rendered as text (dt/dd), never as an image.
        await key('ArrowRight');
        assert.equal((await state()).panel, 'card');
        const rows = entry.card.reduce((n, d) => n + d.rows.length, 0);
        assert.equal(await ev('document.querySelectorAll("#fx-panel-card dd").length'), rows);
        assert.equal(await ev('document.querySelectorAll("#fx-panel-card img, #fx-panel-card canvas, #fx-panel-card svg").length'), 0);
        assert.equal(await ev('[...document.querySelectorAll("#fx-panel-card section")].map(s => [...s.querySelectorAll("dt,dd")].map(e => e.textContent).reduce((a, t, i) => a + (i % 2 ? "  " + t + "\\n" : t), "")).join("\\n").trimEnd()'),
          F.cardText(entry), 'the card text is the card, row for row');
        assert.equal(await ev(`document.querySelector("#fx-panel-card").innerText.includes(${JSON.stringify(entry.id)})`), true, 'the card is searchable text');
        assert.equal(await ev('[...document.querySelectorAll("#fx-panel-card section")].map(s => s.getAttribute("aria-label")).join(",")'), entry.card.map(d => d.domain).join(','));

        // 5. Wraps, Home and End; tab semantics.
        await key('ArrowRight'); assert.equal((await state()).panel, 'scan');
        await key('ArrowLeft'); assert.equal((await state()).panel, 'card');
        await key('Home'); assert.equal((await state()).panel, 'scan');
        await key('End'); assert.equal((await state()).panel, 'card');
        assert.equal(await ev('[...document.querySelectorAll("#fx-dialog [role=tab]")].filter(t => t.tabIndex === 0).length'), 1, 'roving tab stop');
        assert.equal(await ev('document.querySelector("#fx-tab-card").getAttribute("aria-selected")'), 'true');
        assert.equal(await ev('document.querySelector("#fx-panel-card").getAttribute("aria-labelledby")'), 'fx-tab-card');
        // Mouse or touch: a tap on a tab selects it.
        await ev('document.querySelector("#fx-tab-reading").click()');
        assert.equal((await state()).panel, 'reading');

        // 6. Phone and desktop: nothing scrolls sideways, tap targets are at least 44 px.
        for (const p of ['scan', 'reading', 'card']) {
          await ev(`document.querySelector("#fx-tab-${p}").click()`);
          assert.equal(await ev('document.documentElement.scrollWidth <= innerWidth'), true, 'no horizontal page scroll at ' + width + ' on ' + p);
          assert.equal(await ev(`(() => { const d = document.querySelector("#fx-panel-${p}"); return d.scrollWidth <= d.clientWidth + 1; })()`), true, 'no horizontal panel scroll at ' + width + ' on ' + p);
        }
        assert.equal(await ev('[...document.querySelectorAll("#fx-dialog button")].every(b => { const r = b.getBoundingClientRect(); return r.width >= 44 && r.height >= 44; })'), true, 'tap targets at ' + width);
        assert.equal(await ev('(() => { const r = document.querySelector("#fx-dialog").getBoundingClientRect(); return r.width <= innerWidth && r.height <= innerHeight; })()'), true);

        // 7. Escape closes it and focus returns to the menu button.
        await key('Escape');
        assert.equal(await state(), null);
        assert.equal(await ev('document.querySelector("#fx-dialog")'), null);
        assert.equal(await ev('document.activeElement && document.activeElement.id'), 'b-menu');

        // 8. The close button closes it too.
        await ev('window.__jc.openFacsimile("card")');
        assert.equal((await state()).panel, 'card');
        await ev('document.querySelector(".fx-close").click()');
        assert.equal(await state(), null);
      }

      // 9. A page with a package and no edition offers scan and card only.
      await open('#read-' + noEdition, 1280, 900);
      await ev('window.__jc.ui(true)');
      await until('!document.querySelector("#b-facs").hidden', 'button for a page without an edition');
      await ev('window.__jc.openFacsimile("reading")');
      assert.deepEqual((await state()).panels, ['scan', 'card']);
      assert.equal((await state()).panel, 'scan', 'an unavailable panel falls back to the scan');
      assert.equal(await ev('document.querySelector("#fx-tab-reading")'), null);
      await key('Escape');

      // 10. A page with no package: no button, and the view does not open.
      await open('#read-' + noPackage, 1280, 900);
      await ev('window.__jc.ui(true)');
      await new Promise(r => setTimeout(r, 300));
      assert.equal(await ev('document.querySelector("#b-facs").hidden'), true);
      assert.equal(await ev('window.__jc.openFacsimile("scan")'), null);
      assert.equal(await state(), null);

      // 10b. Turning the page with the menu open re-reads the button (#267): from the page strip,
      // a page with no package hides it and a page with one shows it, without reopening the menu.
      {
        await open('#read-' + withEdition, 390, 844);
        await ev('window.__jc.ui(true)');
        await until('!document.querySelector("#b-facs").hidden', 'button on a page with a package');
        const turnTo = async want => ev(`(() => {
          const pkg = new Set(window.__jc.facsPages());
          for (const b of document.querySelectorAll("#strip button[data-i]")) {
            b.click();
            if (pkg.has(window.__jc.book().pid) === ${want}) return window.__jc.book().pid;
          }
          return null;
        })()`);
        const bare = await turnTo(false);
        assert.ok(bare, 'the strip reaches a page with no package');
        await until('document.querySelector("#b-facs").hidden', 'button hidden after the turn');
        const packaged = await turnTo(true);
        assert.ok(packaged, 'the strip reaches a page with a package');
        await until('!document.querySelector("#b-facs").hidden', 'button shown again after the turn');
      }

      // 11. The constellation side never offers it.
      await open('#lines-poem', 1280, 900);
      await ev('window.__jc.ui(true)');
      assert.equal(await ev('document.querySelector("#b-facs").hidden'), true);
      assert.deepEqual(errors, []);
    });
  } finally {
    await new Promise(r => server.close(r));
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 200});
  }
});
