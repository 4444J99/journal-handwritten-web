// The reader on a phone (issue #315): site/index.html in headless Chrome over the real site/
// directory, emulated as a touch phone at 360, 390 and 430 px wide, each in portrait and landscape,
// with the safe-area insets of a notched phone (portrait: status bar and home bar; landscape: the
// notch on both sides and the home bar). For every viewport:
//   - the journal page, the open menu, the facsimile view, a revealed note and the coordinates
//     dialog with its notes drawer: no horizontal page scroll, every visible control at least
//     44 x 44 px, and nothing a reader can tap inside the notch or home-bar area;
//   - the facsimile scan: pinch and double-tap zoom work, the page itself never zooms, and the scan
//     never grows past true size (one scan pixel per CSS pixel); + - 0 keys do the same;
//   - the revealed note and the coordinates dialog's Notes control and drawer sit in the lower part
//     of the screen, where the thumb reaches.
// Run by tools/ci_local.py as the `phone-viewports` suite. Skipped, with the reason, when no
// Chrome binary is available. No poem text is written into this file: pages, lines and words are
// read from site/data at run time, and the one fixture note carries a fixed technical label.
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
import {settledCount} from '../tools/settled_count.mjs';
import silentBrowser from '../tools/silent_browser.cjs'; const {silentChromeArgs} = silentBrowser;
import * as F from '../site/reader-facsimile.mjs';
import * as C from '../site/reader-coords.js';

export const WIDTHS = [360, 390, 430];
// The height each width has on a common phone; landscape swaps the two.
const HEIGHT = {360: 780, 390: 844, 430: 932};
export const VIEWPORTS = WIDTHS.flatMap(w => [
  {name: `${w} portrait`, width: w, height: HEIGHT[w], insets: {top: 47, bottom: 34, left: 0, right: 0}},
  {name: `${w} landscape`, width: HEIGHT[w], height: w, insets: {top: 0, bottom: 21, left: 47, right: 47}},
]);

function chromeBin() {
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
const SKIP = existsSync(CHROME) ? false : `Chrome is not installed here (looked for ${CHROME}; set CHROME_BIN)`;

// The reader's data answers this late, so a test that acts before boot has finished fails every run, not now and then.
const BOOT_DELAY_MS = 300;
const siteDir = fileURLToPath(new URL('../site/', import.meta.url));
const data = JSON.parse(readFileSync(path.join(siteDir, 'data', 'j.json'), 'utf8'));
const pages = Object.fromEntries(data.pages.map(p => [p.id, p]));
const index = F.readIndex(JSON.parse(readFileSync(path.join(siteDir, 'data', 'cards.json'), 'utf8')));
// The widest scan in the facsimile index, so that zoom has room to grow on every phone width.
const facsPage = Object.keys(index).sort((a, b) => index[b].scan.width - index[a].scan.width || (a < b ? -1 : 1))[0];

// The first addressable version, its first line and word, and the journal page that line is on.
let target = null;
for (const pc of data.pieces) {
  for (const v of pc.V) {
    if (target || !C.addressable(v, pages, data.acceptedReadings)) continue;
    const line = C.buildAst(C.versionLines(v, pages)).lines.find(l => l.words.length);
    const page = line && data.pages.find(p => line.sourceLineId.startsWith(p.id + '-') && /^\d+-\d+$/.test(line.sourceLineId.slice(p.id.length + 1)));
    if (page) target = {piece: pc.id, version: v.id, line, page: page.id};
  }
}

function notesFixture() {
  return {format: 'versforms-notes-sidecar', version: 1, records: [{
    id: 'fixture-phone-1', revisionId: 'fixture-phone-1-r1', family: 'note', kind: 'footnote',
    pieceId: target.piece, versionId: target.version, lineId: target.line.sourceLineId,
    word: null, text: 'fixture note', citations: [],
    credit: 'test', poemDate: {certainty: 'unknown', value: null}, noteDate: '2026-12-01', fixture: false}]};
}

const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.css': 'text/css',
  '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml'};

// In the page: every visible control in the top layer (an open dialog, else the document), with the
// part of it that is actually on screen (clipped by every scrolling ancestor). Inline word buttons in
// running text are left out, as inline targets are in WCAG 2.5.8: they are words of the poem, not controls.
const AUDIT = `((ins) => {
  const W = innerWidth, H = innerHeight;
  const root = document.querySelector('dialog[open]') || document;
  const out = {scrollWidth: document.documentElement.scrollWidth, bodyScrollWidth: document.body.scrollWidth, W, H,
    pageScale: visualViewport ? visualViewport.scale : 1, small: [], unsafe: [], count: 0, names: []};
  for (const el of root.querySelectorAll('button, a[href], input, select, textarea, [role=tab], [role=slider], summary, [data-note-mark]')) {
    if (el.closest('.vc-w') || el.matches('.vc-w')) continue;
    const box = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    // Not a tap target: hidden, or drawn as a pointer only (pointer-events: none, as the marks over a scan are).
    if (box.width === 0 || box.height === 0 || cs.visibility === 'hidden' || cs.pointerEvents === 'none' || el.closest('[hidden]')) continue;
    let r = {left: box.left, top: box.top, right: box.right, bottom: box.bottom};
    for (let a = el.parentElement; a; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
      const q = a.getBoundingClientRect();
      r = {left: Math.max(r.left, q.left), top: Math.max(r.top, q.top), right: Math.min(r.right, q.right), bottom: Math.min(r.bottom, q.bottom)};
    }
    r = {left: Math.max(r.left, 0), top: Math.max(r.top, 0), right: Math.min(r.right, W), bottom: Math.min(r.bottom, H)};
    if (r.right - r.left < 1 || r.bottom - r.top < 1) continue;
    out.count++;
    const name = (el.id ? '#' + el.id : el.className && typeof el.className === 'string' ? '.' + el.className.split(' ')[0] : el.tagName.toLowerCase())
      + ' ' + JSON.stringify((el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 24));
    out.names.push(name);
    // A tap target is the element plus any ::after hit area it draws (note marks).
    let tw = box.width, th = box.height;
    const after = getComputedStyle(el, '::after');
    if (after.content !== 'none' && after.position === 'absolute') { tw = Math.max(tw, parseFloat(after.width) || 0); th = Math.max(th, parseFloat(after.height) || 0); }
    if (tw < 43.5 || th < 43.5) out.small.push(name + ' ' + Math.round(tw) + 'x' + Math.round(th));
    if (r.top < ins.top - 0.5 || r.bottom > H - ins.bottom + 0.5 || r.left < ins.left - 0.5 || r.right > W - ins.right + 0.5)
      out.unsafe.push(name + ' at ' + [r.left, r.top, r.right, r.bottom].map(Math.round).join(','));
  }
  return out;
})`;

test('zoom arithmetic: fitted to true size, never past it', () => {
  assert.equal(F.maxZoom(1200, 400), 3);
  assert.equal(F.maxZoom(300, 400), 1, 'a scan narrower than the panel is already at true size');
  assert.equal(F.maxZoom(0, 400), 1);
  assert.equal(F.maxZoom(1200, 0), 1);
  assert.equal(F.clampZoom(5, 3), 3);
  assert.equal(F.clampZoom(0.2, 3), 1);
  assert.equal(F.clampZoom(NaN, 3), 1);
  assert.equal(F.clampZoom(2, 0.5), 1, 'a limit below 1 is 1');
  assert.equal(F.pinchZoom(1, 100, 200, 3), 2);
  assert.equal(F.pinchZoom(2, 100, 400, 3), 3, 'a wide pinch stops at true size');
  assert.equal(F.pinchZoom(2, 100, 10, 3), 1, 'a pinch closed stops at fitted');
  assert.equal(F.pinchZoom(2, 0, 50, 3), 2, 'no start distance keeps the zoom');
  assert.equal(F.isDoubleTap({t: 0, x: 10, y: 10}, {t: 250, x: 30, y: 20}), true);
  assert.equal(F.isDoubleTap({t: 0, x: 10, y: 10}, {t: F.DOUBLE_TAP_MS + 1, x: 10, y: 10}), false, 'too slow');
  assert.equal(F.isDoubleTap({t: 0, x: 10, y: 10}, {t: 100, x: 10 + F.DOUBLE_TAP_PX + 1, y: 10}), false, 'too far apart');
  assert.equal(F.isDoubleTap(null, {t: 0, x: 0, y: 0}), false);
  assert.equal(F.isDoubleTap({t: 100, x: 0, y: 0}, {t: 50, x: 0, y: 0}), false, 'out of order');
  assert.equal(F.doubleTapZoom(1, 2.5), 2.5, 'fitted goes to true size');
  assert.equal(F.doubleTapZoom(1.7, 2.5), 1, 'enlarged goes back to fitted');
  assert.equal(F.doubleTapZoom(1, 1), 1, 'nothing to enlarge');
});

test('the coordinates dialog treats short landscape screens as phones', () => {
  assert.equal(C.PHONE_QUERY, '(max-width: 767px), (max-height: 500px)');
  for (const v of VIEWPORTS) assert.ok(v.width <= 767 || v.height <= 500, v.name + ' is a phone layout');
});

test('the reader on a phone: safe areas, tap targets, zoom, thumb reach, no sideways scroll', {skip: SKIP, timeout: 300000}, async () => {
  assert.ok(facsPage, 'site/data/cards.json has a facsimile page');
  assert.ok(target, 'an addressable version with a line on a journal page exists in site/data/j.json');
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    // A phone on a slow network: the page is "complete" before its data has arrived (issue #728).
    if (url.pathname === '/data/j.json') await new Promise(r => setTimeout(r, BOOT_DELAY_MS));
    if (url.pathname === '/data/notes.json') { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify(notesFixture())); return; }
    const file = path.normalize(path.join(siteDir, decodeURIComponent(url.pathname === '/' ? '/index.html' : url.pathname)));
    if (!file.startsWith(siteDir)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + server.address().port + '/';
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-phone-'));
  try {
    await withBrowser({connect: CDP.connect, launch: async () => {
      const port = await freePort();
      const proc = spawn(CHROME, silentChromeArgs(['--headless=new', '--no-sandbox', '--remote-debugging-port=' + port, '--user-data-dir=' + profile, '--no-first-run', '--disable-gpu', 'about:blank']), {stdio: 'ignore'});
      for (let i = 0; i < 80; i++) {
        try { const j = await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, wsUrl: j.webSocketDebuggerUrl}; }
        catch { await new Promise(r => setTimeout(r, 100)); }
      }
      proc.kill(); throw Error('Chrome did not start');
    }}, async cdp => {
      // Each viewport gets its own tab: Chrome keeps touch emulation state per tab, and a second
      // metrics override on the same tab stops touch events reaching the page.
      const errors = [];
      for (const vp of VIEWPORTS) {
        const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'}), {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
        const send = (m, p = {}) => cdp.send(m, p, sessionId);
        await send('Page.enable'); await send('Runtime.enable');
        cdp.on(m => { if (m.method === 'Runtime.exceptionThrown' && m.sessionId === sessionId) errors.push(vp.name + ': ' + (m.params?.exceptionDetails?.exception?.description || 'exception')); });
        const ev = async expression => {
          const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
          if (r.exceptionDetails) throw new Error('eval failed: ' + (r.exceptionDetails.exception?.description || expression));
          return r.result.value;
        };
        const until = async (expression, what) => {
          for (let i = 0; i < 300; i++) { if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return; await new Promise(r => setTimeout(r, 50)); }
          throw new Error('timed out waiting for ' + what);
        };
        const settle = () => new Promise(r => setTimeout(r, 150));
        const touch = (type, points) => send('Input.dispatchTouchEvent', {type, touchPoints: points.map(([x, y], id) => ({x, y, id}))});
        // Safe-area insets need Chrome's Emulation.setSafeAreaInsetsOverride (Chrome 136 and later).
        await send('Emulation.setSafeAreaInsetsOverride', {insets: vp.insets}).catch(e => {
          throw new Error('this Chrome cannot emulate safe-area insets (' + e.message + '); update Chrome or set CHROME_BIN to a newer one');
        });
        await send('Emulation.setTouchEmulationEnabled', {enabled: true, maxTouchPoints: 5});
        const ins = vp.insets;
        const where = ' at ' + vp.name;
        await send('Emulation.setDeviceMetricsOverride', {width: vp.width, height: vp.height, deviceScaleFactor: 3, mobile: true});
        const open = async hash => {
          await send('Page.navigate', {url: 'about:blank'});
          await send('Page.navigate', {url: base + hash});
          await until('window.__jc && window.__jc.book && window.__jc.booted && document.readyState === "complete"', 'reader boot' + where);
          await settle();
        };
        const audit = async (state, extra = {}) => {
          const read = () => ev(AUDIT + '(' + JSON.stringify(ins) + ')');
          // The controls of an opened menu are counted only once the count has settled (issue #620).
          const a = extra.min ? await settledCount(read, {min: extra.min, what: `${state}${where}: at least ${extra.min} controls checked`}) : await read();
          assert.ok(a.scrollWidth <= a.W && a.bodyScrollWidth <= a.W, `no horizontal page scroll in ${state}${where} (${a.scrollWidth} > ${a.W})`);
          assert.equal(a.pageScale, 1, `the page itself is not zoomed in ${state}${where}`);
          assert.deepEqual(a.small, [], `tap targets of at least 44 px in ${state}${where}`);
          assert.deepEqual(a.unsafe, [], `nothing under the notch or home bar in ${state}${where}`);
          if (extra.min) assert.ok(a.count >= extra.min, `${state}${where}: at least ${extra.min} controls checked, found ${a.count}`);
          return a;
        };

        // 1. A journal page as a visitor lands on it: the work alone, nothing scrolls sideways.
        await open('#read-' + target.page);
        await audit('the journal page');

        // 2. The menu: every control reachable is big enough and clear of the notch and home bar.
        await ev('window.__jc.ui(true)');
        await settle();
        await audit('the menu', {min: 4});
        // The text view, where each note mark is a button on its line.
        await ev('document.querySelector("[data-v=words]").click()');
        await ev('window.__jc.ui(false)');
        await settle();

        // 3. A note mark: a 44 px tap area; the revealed note rises from the bottom within thumb reach.
        await until('document.querySelector("[data-note-mark]")', 'a note mark on the journal page' + where);
        const mark = await ev(`(() => { const m = [...document.querySelectorAll('button.note-mark')].find(b => b.getClientRects().length); if (!m) return null;
          m.scrollIntoView({block: 'center'}); const r = m.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()`);
        assert.ok(mark, 'the text view shows the note mark as a button' + where);
        // The tap area reaches 20 px out from the mark's centre on each side.
        for (const [dx, dy] of [[-20, 0], [20, 0], [0, -20], [0, 20]]) {
          assert.equal(await ev(`(document.elementFromPoint(${mark.x + dx}, ${mark.y + dy})?.closest('[data-note-mark]')?.dataset.noteMark) || null`),
            'fixture-phone-1', `a tap ${dx},${dy} px from the mark's centre lands on it${where}`);
        }
        await touch('touchStart', [[mark.x + 18, mark.y]]);
        await touch('touchEnd', []);
        await until('!document.querySelector("#notes-panel").hidden', 'the note panel' + where);
        await settle();
        await audit('the revealed note');
        const note = await ev(`(() => { const p = document.querySelector('#notes-panel').getBoundingClientRect(), x = document.querySelector('#notes-x').getBoundingClientRect();
          return {top: p.top, bottom: p.bottom, closeY: x.top + x.height / 2}; })()`);
        assert.ok(vp.height - note.bottom <= Math.max(8, ins.bottom) + 1,
          `the revealed note sits on the bottom edge${where} (bottom ${Math.round(note.bottom)} of ${vp.height})`);
        if (vp.width < vp.height) assert.ok(note.top >= vp.height * 0.38, `the revealed note stays in the lower part of the screen${where} (top ${Math.round(note.top)})`);
        await ev('document.querySelector("#notes-x").click()');
        await until('document.querySelector("#notes-panel").hidden', 'the note panel closes' + where);

        // 4. The facsimile view: controls, safe areas, zoom by double tap, pinch and keys.
        await open('#read-' + facsPage);
        assert.equal(await ev('window.__jc.facsReady()'), true, 'facsimile module and index load' + where);
        await ev('window.__jc.ui(true)');
        await until('!document.querySelector("#b-facs").hidden', 'facsimile button' + where);
        await ev('window.__jc.openFacsimile("scan")');
        await until('window.__jc.facsimile() && document.querySelector("#fx-panel-scan img").complete && document.querySelector("#fx-panel-scan img").naturalWidth > 0', 'facsimile scan' + where);
        await settle();
        for (const p of ['scan', 'reading', 'card']) {
          if (!(await ev(`!!document.querySelector("#fx-tab-${p}")`))) continue;
          await ev(`document.querySelector("#fx-tab-${p}").click()`);
          await settle();
          await audit('the facsimile ' + p, {min: 2});
        }
        await ev('document.querySelector("#fx-tab-scan").click()');
        await settle();
        const scanW = index[facsPage].scan.width;
        const img = () => ev(`(() => { const r = document.querySelector('#fx-panel-scan img').getBoundingClientRect(); return {w: r.width, x: r.left + r.width / 2, y: r.top + Math.min(r.height, 200) / 2}; })()`);
        let st = await ev('window.__jc.facsimile()');
        assert.equal(st.zoom, 1, 'the scan opens fitted' + where);
        const fitted = await img();
        assert.ok(fitted.w <= scanW + 0.5, 'fitted is never wider than true size' + where);
        assert.ok(Math.abs(st.zoomMax - scanW / fitted.w) < 0.01, `the zoom limit is true size${where} (${st.zoomMax} vs ${scanW / fitted.w})`);
        // Double tap: to true size, centred where the finger was; again: back to fitted.
        const tapAt = async (x, y) => { await touch('touchStart', [[x, y]]); await touch('touchEnd', []); };
        await tapAt(fitted.x, fitted.y); await new Promise(r => setTimeout(r, 60)); await tapAt(fitted.x, fitted.y);
        await settle();
        st = await ev('window.__jc.facsimile()');
        assert.equal(st.zoom, st.zoomMax, 'a double tap goes to true size' + where);
        let w = (await img()).w;
        assert.ok(Math.abs(w - Math.min(scanW, fitted.w * st.zoomMax)) < 1 && w <= scanW + 0.5, `true size is the scan's own width${where} (${w} vs ${scanW})`);
        await audit('the zoomed scan');
        await new Promise(r => setTimeout(r, F.DOUBLE_TAP_MS + 50));
        const z = await img();
        const cx = Math.min(Math.max(z.x, 60), vp.width - 60), cy = Math.round(vp.height / 2);
        await tapAt(cx, cy); await new Promise(r => setTimeout(r, 60)); await tapAt(cx, cy);
        await settle();
        assert.equal((await ev('window.__jc.facsimile()')).zoom, 1, 'a second double tap goes back to fitted' + where);
        // Pinch open far past the limit: it stops at true size; the page is never zoomed.
        const mx = Math.round(vp.width / 2), my = Math.round(vp.height / 2);
        await new Promise(r => setTimeout(r, F.DOUBLE_TAP_MS + 50));
        await touch('touchStart', [[mx - 20, my], [mx + 20, my]]);
        for (let i = 1; i <= 8; i++) await touch('touchMove', [[mx - 20 - i * 20, my], [mx + 20 + i * 20, my]]);
        st = await ev('window.__jc.facsimile()');
        w = (await img()).w;
        assert.equal(st.zoom, st.zoomMax, 'a wide pinch stops at true size' + where);
        assert.ok(w <= scanW + 0.5, `a pinch never enlarges past true size${where} (${w} > ${scanW})`);
        // Close the fingers: back to fitted.
        for (let i = 7; i >= 0; i--) await touch('touchMove', [[mx - 4 - i * 2, my], [mx + 4 + i * 2, my]]);
        await touch('touchEnd', []);
        await settle();
        assert.equal((await ev('window.__jc.facsimile()')).zoom, 1, 'a closing pinch goes back to fitted' + where);
        assert.equal(await ev('visualViewport.scale'), 1, 'the page itself never zooms' + where);
        // Keys: + enlarges, never past true size; 0 fits.
        await ev('document.querySelector("#fx-panel-scan").focus()');
        for (let i = 0; i < 6; i++) {
          await send('Input.dispatchKeyEvent', {type: 'keyDown', key: '+', code: 'Equal', text: '+'});
          await send('Input.dispatchKeyEvent', {type: 'keyUp', key: '+', code: 'Equal'});
        }
        st = await ev('window.__jc.facsimile()');
        assert.equal(st.zoom, st.zoomMax, '+ stops at true size' + where);
        assert.ok((await img()).w <= scanW + 0.5, '+ never enlarges past true size' + where);
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: '0', code: 'Digit0', text: '0'});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: '0', code: 'Digit0'});
        assert.equal((await ev('window.__jc.facsimile()')).zoom, 1, '0 fits the scan' + where);
        await ev('document.querySelector(".fx-close").click()');

        // 5. The coordinates dialog and its notes drawer: the bar with Notes at the bottom, the drawer
        //    in the lower part (portrait) or a right-hand column (landscape), all inside the safe area.
        await open('#piece/' + target.piece + '/' + target.version + '/' + target.line.words[0].coord);
        await until('window.__jc.coords()', 'the coordinates dialog' + where);
        await ev('[...document.querySelectorAll(".vc-bar button")].find(b => b.textContent.startsWith("Notes")).click()');
        await until('window.__jc.coords().drawer', 'the notes drawer' + where);
        await settle();
        await audit('the coordinates dialog with its notes drawer', {min: 6});
        const co = await ev(`(() => { const r = e => { const q = document.querySelector(e).getBoundingClientRect(); return {left: q.left, top: q.top, right: q.right, bottom: q.bottom}; };
          const n = [...document.querySelectorAll('.vc-bar button')].find(b => b.textContent.startsWith('Notes')).getBoundingClientRect();
          return {bar: r('.vc-bar'), notes: {y: n.top + n.height / 2}, drawer: r('.vc-drawer'), plate: r('.vc-plate'), notesShown: document.querySelectorAll('.vc-drawer .vc-note').length}; })()`);
        assert.ok(Math.abs(co.bar.bottom - (vp.height - ins.bottom)) <= 1, `the bar sits on the bottom edge, above the home bar${where} (bar ${JSON.stringify(co.bar)})`);
        assert.ok(co.notes.y >= vp.height * 0.5, `the Notes button is in the lower half${where}`);
        assert.equal(co.notesShown, 1, 'the drawer lists the note' + where);
        if (vp.width < vp.height) {
          assert.ok(co.drawer.top >= vp.height * 0.4, `the drawer opens in the lower part of the screen${where} (top ${Math.round(co.drawer.top)})`);
          assert.ok(co.drawer.bottom <= co.bar.top + 1, 'the drawer sits above the bar' + where);
        } else {
          assert.ok(co.drawer.left >= co.plate.right - 1 && co.drawer.right <= vp.width - ins.right + 1, 'the drawer is a right-hand column inside the safe area' + where);
        }
        // The loupe rises above the bar and inside the safe area.
        await ev(`document.querySelector('.vc-w').click()`);
        await until('window.__jc.coords().loupe', 'the loupe' + where);
        await settle();
        const lo = await ev(`(() => { const l = document.querySelector('.vc-loupe').getBoundingClientRect(), b = document.querySelector('.vc-bar').getBoundingClientRect(); return {l: [l.left, l.top, l.right, l.bottom], barTop: b.top}; })()`);
        assert.ok(lo.l[3] <= lo.barTop + 1, `the loupe sits above the bar${where}`);
        assert.ok(lo.l[0] >= ins.left - 0.5 && lo.l[2] <= vp.width - ins.right + 0.5 && lo.l[1] >= ins.top - 0.5, `the loupe stays inside the safe area${where}`);
        await audit('the loupe');
        await cdp.send('Target.closeTarget', {targetId});
      }
      assert.deepEqual(errors, [], 'no script errors');
    });
  } finally {
    await new Promise(r => server.close(r));
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 200});
  }
});
