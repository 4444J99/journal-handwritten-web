// The reader on a phone, in headless Chrome, offline (JHW #315). Run by tools/ci_local.py as the
// `phone-viewports` suite (and directly: node --test tests/phone/).
//
// At 360, 390 and 430 px wide, each in portrait and in landscape, with the notch / rounded-corner /
// home-bar areas emulated as safe-area insets (Emulation.setSafeAreaInsetsOverride) and touch input on:
//   - no horizontal page scroll, and no control drawn under an inset or pushed off screen
//     (tools/phone_audit.mjs phoneAudit), on the first screen, in the menu, in the journal, in the
//     notes drawer and in the facsimile view;
//   - every control's tap area is at least 44 x 44 CSS px, measured by hit testing (phoneAudit);
//   - the notes drawer, opened by a real tap on a note mark, sits on the bottom edge of the screen
//     above the home bar, and its close control is in the lower two thirds of the screen (the
//     reach of a thumb holding the phone);
//   - the facsimile scan zooms by pinch and by double tap, and never past true size: one scan pixel
//     per CSS pixel, the scan's own width from site/data/cards.json; a double tap at true size
//     returns to the whole page.
// The notes drawer needs a note, and the public sidecar ships empty, so this test serves a one-record
// technical fixture in place of data/notes.json; the fixture exists only in this file.
// Skipped, with the reason, when no Chrome binary is available.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {existsSync, readdirSync, readFileSync} from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, withBrowser} from '../../tools/cdp_client.mjs';
import {freePort} from '../../studio-cf/tests/helpers/wrangler.mjs';
import silentBrowser from '../../tools/silent_browser.cjs'; const {silentChromeArgs} = silentBrowser;
import {phoneAudit, rectOf} from '../../tools/phone_audit.mjs';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
const SITE = path.join(ROOT, 'site');
const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json',
  '.css': 'text/css', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml'};

function chromeBin() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  const base = path.join(os.homedir(), '.cache', 'ms-playwright');
  try {
    const hits = readdirSync(base).filter(d => d.startsWith('chromium_headless_shell-')).sort();
    if (hits.length) return path.join(base, hits[hits.length - 1], 'chrome-headless-shell-linux64', 'chrome-headless-shell');
  } catch {}
  return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
}
const CHROME = chromeBin();
const SKIP = existsSync(CHROME) ? false : `Chrome is not installed here (looked for ${CHROME}; set CHROME_BIN)`;

// Portrait sizes are common phone viewports at each width; landscape is the same phone turned. The insets
// are those of a phone with a notch and a home bar: at the top in portrait, at both sides in landscape.
const PORTRAIT_INSETS = {top: 47, right: 0, bottom: 34, left: 0};
const LANDSCAPE_INSETS = {top: 0, right: 47, bottom: 21, left: 47};
const VIEWPORTS = [[360, 780], [390, 844], [430, 932]].flatMap(([w, h]) => [
  {name: `${w} portrait`, width: w, height: h, insets: PORTRAIT_INSETS},
  {name: `${w} landscape`, width: h, height: w, insets: LANDSCAPE_INSETS},
]);

const CARDS = JSON.parse(readFileSync(path.join(SITE, 'data', 'cards.json'), 'utf8')).pages;
const FIXTURE_PAGE = 'diary1';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fmt = list => list.map(x => JSON.stringify(x)).join('\n  ');

// A one-record notes sidecar for the drawer, anchored to the first line of FIXTURE_PAGE. Its text is
// technical filler, long enough that the drawer reaches its height limit and must scroll.
function fixtureSidecar(anchor) {
  return {
    format: 'versforms-notes-sidecar', version: 1, generatedAt: '2026-01-01T00:00:00.000Z',
    provenance: {kind: 'test-fixture', note: 'tests/phone/reader-phone.test.mjs', sources: []},
    records: [{
      id: 'phone-fixture-note', revisionId: 'phone-fixture-r1', family: 'note', kind: 'footnote',
      pieceId: anchor.pieceId, versionId: anchor.versionId, lineId: anchor.lineId, word: null,
      text: Array.from({length: 40}, (_, i) => `TECHNICAL FIXTURE line ${i + 1}`).join('\n'),
      citations: [{label: 'Fixture citation', url: 'https://example.invalid/fixture', locator: 'one'}],
      credit: 'Fixture', poemDate: {certainty: 'unknown', value: null}, noteDate: '2026-01-01', fixture: false,
    }],
  };
}

async function serve() {
  const state = {notes: null};
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    if (!url.pathname.startsWith('/site/')) { res.writeHead(404); res.end(); return; }
    const rel = decodeURIComponent(url.pathname.slice('/site/'.length)) || 'index.html';
    if (rel === 'data/notes.json' && state.notes) {
      res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(state.notes)); return;
    }
    const file = path.normalize(path.join(SITE, rel));
    if (!file.startsWith(SITE + path.sep)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  return {base: 'http://127.0.0.1:' + server.address().port, state, close: () => new Promise(r => server.close(r))};
}

async function browse(work) {
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'phone-'));
  try {
    await withBrowser({connect: CDP.connect, launch: async () => {
      const port = await freePort();
      const proc = spawn(CHROME, silentChromeArgs(['--headless=new', '--no-sandbox', '--remote-debugging-port=' + port, '--user-data-dir=' + profile, '--no-first-run', '--disable-gpu', 'about:blank']), {stdio: 'ignore'});
      for (let i = 0; i < 60; i++) {
        try { const j = await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, wsUrl: j.webSocketDebuggerUrl}; }
        catch { await sleep(100); }
      }
      proc.kill(); throw Error('Chrome did not start');
    }}, async cdp => {
      // One tab per viewport: after a tab's emulated screen turns from portrait to landscape, Chrome stops
      // delivering emulated touches to it, so every viewport starts in a tab of its own.
      let targetId = null, sessionId = null, tabFor = null;
      const send = (m, p = {}) => cdp.send(m, p, sessionId);
      const newTab = async () => {
        if (targetId) await cdp.send('Target.closeTarget', {targetId});
        ({targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'}));
        ({sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true}));
        await send('Page.enable'); await send('Runtime.enable');
      };
      const errors = [];
      cdp.on(m => { if (m.sessionId === sessionId && m.method === 'Runtime.exceptionThrown') errors.push(m.params?.exceptionDetails?.exception?.description || 'exception'); });
      const ev = async expression => {
        const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
        if (r.exceptionDetails) throw new Error('eval failed: ' + (r.exceptionDetails.exception?.description || expression));
        return r.result.value;
      };
      const until = async (expression, what) => {
        for (let i = 0; i < 300; i++) { if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return; await sleep(50); }
        throw new Error('timed out waiting for ' + what);
      };
      const touch = (type, points) => send('Input.dispatchTouchEvent', {type, touchPoints: points.map(([x, y], id) => ({x, y, id, radiusX: 1, radiusY: 1}))});
      const tap = async (x, y) => { await touch('touchStart', [[x, y]]); await sleep(30); await touch('touchEnd', []); };
      const doubleTap = async (x, y) => { await tap(x, y); await sleep(90); await tap(x, y); await sleep(400); };
      // Two fingers from d0 apart to d1 apart, centred on (x, y), horizontally.
      const pinch = async (x, y, d0, d1, steps = 12) => {
        await touch('touchStart', [[x - d0 / 2, y], [x + d0 / 2, y]]);
        for (let i = 1; i <= steps; i++) { const d = d0 + (d1 - d0) * i / steps; await touch('touchMove', [[x - d / 2, y], [x + d / 2, y]]); await sleep(16); }
        await touch('touchEnd', []); await sleep(300);
      };
      const tapOn = async selector => {
        const r = await ev(`(${rectOf})(${JSON.stringify(selector)})`);
        assert.ok(r, `${selector} is on screen to be tapped`);
        await tap((r.left + r.right) / 2, (r.top + r.bottom) / 2); await sleep(350);
      };
      const open = async (url, vp) => {
        if (tabFor !== vp) { await newTab(); tabFor = vp; }
        await send('Emulation.setDeviceMetricsOverride', {width: vp.width, height: vp.height, deviceScaleFactor: 1, mobile: true,
          screenOrientation: vp.width > vp.height ? {type: 'landscapePrimary', angle: 90} : {type: 'portraitPrimary', angle: 0}});
        await send('Emulation.setSafeAreaInsetsOverride', {insets: vp.insets});
        await send('Emulation.setTouchEmulationEnabled', {enabled: true, maxTouchPoints: 5});
        await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'reduce'}]});
        await send('Page.navigate', {url: 'about:blank'});
        await send('Page.navigate', {url});
        await until('document.readyState === "complete"', 'page load');
        await until('document.querySelector("#b-menu") && window.__jc', 'reader boot');
        await sleep(600);
      };
      const audit = async (where, vp, scope) => {
        const found = await ev(`(${phoneAudit})(${JSON.stringify({insets: vp.insets, scope})})`);
        assert.deepEqual(found, [], `${where}: phone layout findings:\n  ${fmt(found)}`);
      };
      // Audit a scrolling container a screenful at a time, and require every control in it to have been
      // measured at one of those scroll positions.
      const auditScrolled = async (where, vp, scope) => {
        await ev(`document.querySelector(${JSON.stringify(scope)}).scrollTop = 0`);
        const seen = new Set(); let total = 0;
        for (let i = 0; i < 40; i++) {
          const r = await ev(`(${phoneAudit})(${JSON.stringify({insets: vp.insets, scope, report: true})})`);
          assert.deepEqual(r.findings, [], `${where} (scrolled ${i}): phone layout findings:\n  ${fmt(r.findings)}`);
          r.measured.forEach(n => seen.add(n)); total = r.total;
          const more = await ev(`(() => { const e = document.querySelector(${JSON.stringify(scope)}); const before = e.scrollTop; e.scrollTop += Math.max(40, e.clientHeight - 120); return e.scrollTop > before; })()`);
          if (!more) break;
          await sleep(60);
        }
        const missed = Array.from({length: total}, (_, n) => n).filter(n => !seen.has(n));
        assert.deepEqual(missed, [], `${where}: every control was measured at some scroll position`);
      };
      await work({send, ev, until, tap, doubleTap, pinch, tapOn, open, audit, auditScrolled, errors});
    });
  } finally {
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100});
  }
}

test('reader on a phone: insets, tap targets, no sideways scroll, thumb-reach notes drawer, facsimile zoom capped at true size', {skip: SKIP, timeout: 600000}, async () => {
  const srv = await serve();
  try {
    await browse(async ({ev, until, tap, doubleTap, pinch, tapOn, open, audit, auditScrolled, errors}) => {
      // The fixture note's anchor comes from the reader's own line index, so it is the line the reader draws.
      await open(srv.base + `/site/index.html#words-${FIXTURE_PAGE}`, VIEWPORTS[0]);
      const anchor = await ev(`window.__jc.noteAnchor(${JSON.stringify(FIXTURE_PAGE)}, "0-0")`);
      assert.ok(anchor && anchor.versionId, `the first line of ${FIXTURE_PAGE} belongs to a piece version`);
      srv.state.notes = fixtureSidecar(anchor);
      const scan = CARDS[FIXTURE_PAGE].scan;
      assert.ok(scan.width > 0, `${FIXTURE_PAGE} has a facsimile package with a scan width`);

      for (const vp of VIEWPORTS) {
        const at = s => `reader ${vp.name} (${vp.width}x${vp.height}): ${s}`;

        // first screen
        await open(srv.base + '/site/index.html', vp);
        await audit(at('first screen'), vp);

        // the menu, opened by a tap
        await tapOn('#b-menu');
        assert.equal(await ev('document.querySelector("#ov").hidden'), false, at('a tap on the menu button opens the menu'));
        await auditScrolled(at('menu'), vp, '#ov');
        await tapOn('#menu-close');
        assert.equal(await ev('document.querySelector("#ov").hidden'), true, at('a tap on Close closes the menu'));

        // the journal, with the fixture note on its first line
        await open(srv.base + `/site/index.html#words-${FIXTURE_PAGE}`, vp);
        await until('window.__jc.side === "book" && document.querySelector("#book .note-mark")', 'journal with the note mark');
        await sleep(300);
        await audit(at('journal'), vp);
        await tapOn('#book .note-mark');
        await until('!document.querySelector("#notes-panel").hidden', 'notes drawer open');
        await sleep(300);
        await auditScrolled(at('notes drawer'), vp, '#notes-panel');
        const drawer = await ev(`(${rectOf})("#notes-panel")`), close = await ev(`(${rectOf})("#notes-x")`);
        assert.ok(drawer.bottom >= vp.height - vp.insets.bottom - 16 && drawer.bottom <= vp.height - vp.insets.bottom + 0.5,
          at(`the notes drawer sits on the bottom edge above the home bar (bottom ${drawer.bottom}, safe edge ${vp.height - vp.insets.bottom})`));
        assert.ok((close.top + close.bottom) / 2 >= vp.height / 3,
          at(`the drawer's close control is in thumb reach, the lower two thirds (centre ${(close.top + close.bottom) / 2} of ${vp.height})`));
        assert.ok(drawer.left >= vp.insets.left && drawer.right <= vp.width - vp.insets.right, at('the drawer clears the side insets'));
        await tapOn('#notes-x');
        assert.equal(await ev('document.querySelector("#notes-panel").hidden'), true, at('a tap on Close closes the drawer'));
        if (!(await ev('document.querySelector("#ov").hidden'))) await tapOn('#menu-close');

        // the facsimile view, opened from the menu by taps
        await ev('window.__jc.facsReady()');
        await tapOn('#b-menu');
        await until('!document.querySelector("#b-facs").hidden', 'facsimile button');
        await ev('document.querySelector("#b-facs").scrollIntoView({block: "center"})'); await sleep(100);
        await tapOn('#b-facs');
        await until('document.querySelector("#fx-dialog .fx-scan") && document.querySelector("#fx-dialog .fx-scan").complete', 'facsimile scan');
        await sleep(300);
        assert.equal(await ev('document.querySelector("#fx-dialog .fx-scan").naturalWidth'), scan.width, at('the scan file is as wide as cards.json says, so true size is that width'));
        await audit(at('facsimile scan'), vp, '#fx-dialog');
        const z0 = await ev('window.__jc.facsimile().zoom');
        assert.ok(z0 && z0.scale === 1, at('the scan opens fitted, unzoomed'));
        const fitted = await ev(`(${rectOf})("#fx-dialog .fx-scan")`);
        const panel = await ev(`(${rectOf})("#fx-panel-scan")`);
        assert.ok(fitted.width <= panel.width + 0.5 && fitted.height <= panel.height + 0.5, at('fitted, the whole scan is in view'));
        assert.ok(Math.abs(z0.max - Math.max(1, scan.width / fitted.width)) < 0.02, at(`the zoom limit is true size (max ${z0.max}, scan ${scan.width} px over ${fitted.width} px)`));
        const cx = (panel.left + panel.right) / 2, cy = (panel.top + panel.bottom) / 2;

        // pinch out far past the limit: the scan stops at true size and the page itself does not zoom
        await pinch(cx, cy, 60, Math.min(vp.width, vp.height) * 2);
        await pinch(cx, cy, 60, Math.min(vp.width, vp.height) * 2);
        const big = await ev(`(${rectOf})("#fx-dialog .fx-scan")`);
        assert.ok(big.width > fitted.width * 1.2 || z0.max === 1, at('a pinch enlarges the scan'));
        assert.ok(big.width <= scan.width + 0.5, at(`a pinch never enlarges past true size (${big.width} > ${scan.width})`));
        assert.equal(await ev('window.visualViewport.scale'), 1, at('the pinch zooms the scan, not the page'));
        await audit(at('facsimile zoomed'), vp, '#fx-dialog');
        // pinch in past the fitted size: back to the whole page, never smaller
        await pinch(cx, cy, Math.min(vp.width, vp.height) * 0.8, 30);
        await pinch(cx, cy, Math.min(vp.width, vp.height) * 0.8, 30);
        const back = await ev(`(${rectOf})("#fx-dialog .fx-scan")`);
        assert.ok(Math.abs(back.width - fitted.width) < 1, at('a pinch in returns to the whole page and no smaller'));
        // double tap: to true size at the tapped point, then back to the whole page
        await doubleTap(cx, cy);
        const z1 = await ev('window.__jc.facsimile().zoom');
        const one = await ev(`(${rectOf})("#fx-dialog .fx-scan")`);
        assert.ok(Math.abs(one.width - Math.max(fitted.width, scan.width)) < 1, at(`a double tap shows true size (${one.width} vs ${scan.width})`));
        assert.ok(Math.abs(z1.scale - z1.max) < 1e-6, at('a double tap goes to the zoom limit'));
        await doubleTap(cx, cy);
        const two = await ev(`(${rectOf})("#fx-dialog .fx-scan")`);
        assert.ok(Math.abs(two.width - fitted.width) < 1, at('a second double tap returns to the whole page'));
        assert.equal(await ev('window.visualViewport.scale'), 1, at('a double tap never zooms the page'));

        await tapOn('#fx-dialog [data-panel=card]');
        await auditScrolled(at('facsimile card'), vp, '#fx-panel-card');
        await tapOn('#fx-dialog .fx-close');
        assert.equal(await ev('!!document.querySelector("#fx-dialog")'), false, at('a tap on close closes the facsimile'));
      }
      assert.deepEqual(errors, [], 'no page errors');
    });
  } finally { await srv.close(); }
});
