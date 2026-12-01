// Accessibility of the reader (site/) and the Studio (studio/) in headless Chrome, offline (JHW #252).
// The pages are served from this checkout on 127.0.0.1; nothing is fetched from the network (the Studio's
// web-font @import fails closed and the page falls back to system fonts). The Studio runs with an in-memory
// storage binding (tools/a11y_audit.mjs memoryStudioBinding) so its editable controls are present.
//
// For each page and state, at desktop and phone width, light and dark, with prefers-reduced-motion: reduce:
//   - tools/a11y_audit.mjs pageAudit finds nothing: every visible control has a name, form fields are
//     labelled, no positive tabindex, every image has alt, text meets WCAG AA contrast, no sideways scroll,
//     no animation or transition left running under reduced motion;
//   - every Tab stop is visible and drawn differently while focused (visible focus);
//   - reader keyboard paths: Tab reaches the menu, Enter opens it with focus inside, Escape closes it and
//     returns focus; arrow keys turn journal pages;
//   - every scan image's alt text is the uniform template filled from metadata (author decision #207; the
//     templates are from #231 and also enforced on the source by tools/public_audit.py), recomputed here
//     from site/data/j.json: "Page <label>" for a page scan, "Spread, page <label>" for a spread.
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
import {CDP, withBrowser} from '../tools/cdp_client.mjs';
import {freePort} from '../studio-cf/tests/helpers/wrangler.mjs';
import silentBrowser from '../tools/silent_browser.cjs'; const {silentChromeArgs} = silentBrowser;
import {pageAudit, focusSnapshot, unfocusedStyle, memoryStudioBinding} from '../tools/a11y_audit.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const SERVED = {'/site/': path.join(ROOT, 'site'), '/studio/': path.join(ROOT, 'studio')};
const MIME = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.cjs': 'text/javascript', '.json': 'application/json',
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

const data = JSON.parse(readFileSync(path.join(ROOT, 'site', 'data', 'j.json'), 'utf8'));
const PAGES = Object.fromEntries(data.pages.map(p => [p.id, p]));
const label = id => id.replace(/^diary/, '');
const expectedAlt = (p, dir) => (dir === 'img/s/' ? 'Spread, page ' : 'Page ') + label(p.id);

const VIEWPORTS = [[1280, 900], [375, 740]];
const THEMES = ['light', 'dark'];
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fmt = list => list.map(x => JSON.stringify(x)).join('\n  ');

async function serve() {
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x');
    const prefix = Object.keys(SERVED).find(p => url.pathname.startsWith(p));
    if (!prefix) { res.writeHead(404); res.end(); return; }
    const dir = SERVED[prefix];
    const rel = decodeURIComponent(url.pathname.slice(prefix.length)) || 'index.html';
    const file = path.normalize(path.join(dir, rel));
    if (!file.startsWith(dir + path.sep)) { res.writeHead(403); res.end(); return; }
    try { const body = await fs.readFile(file); res.setHeader('content-type', MIME[path.extname(file)] || 'application/octet-stream'); res.end(body); }
    catch { res.writeHead(404); res.end(); }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  return {base: 'http://127.0.0.1:' + server.address().port, close: () => new Promise(r => server.close(r))};
}

async function browse(work) {
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'a11y-'));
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
      const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'});
      const {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
      const send = (m, p = {}) => cdp.send(m, p, sessionId);
      await send('Page.enable'); await send('Runtime.enable');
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
      const VK = {Tab: 9, Enter: 13, Escape: 27, ArrowLeft: 37, ArrowRight: 39};
      const key = async k => {
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: k, code: k, windowsVirtualKeyCode: VK[k] || 0, ...(k === 'Enter' ? {text: '\r'} : {})});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, code: k, windowsVirtualKeyCode: VK[k] || 0});
      };
      const click = async sel => { await ev(`document.querySelector(${JSON.stringify(sel)}).click()`); await sleep(350); };
      let initScript = null;
      const open = async (url, [width, height], theme, {binding = false} = {}) => {
        await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
        await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-color-scheme', value: theme}, {name: 'prefers-reduced-motion', value: 'reduce'}]});
        if (initScript) { await send('Page.removeScriptToEvaluateOnNewDocument', {identifier: initScript}); initScript = null; }
        if (binding) initScript = (await send('Page.addScriptToEvaluateOnNewDocument', {source: `(${memoryStudioBinding})()`})).identifier;
        await send('Page.navigate', {url: 'about:blank'});
        await send('Page.navigate', {url});
        await until('document.readyState === "complete"', 'page load');
        await sleep(600);
      };
      const audit = async where => {
        const found = await ev(`(${pageAudit})({reducedMotion: true})`);
        assert.deepEqual(found, [], `${where}: accessibility findings:\n  ${fmt(found)}`);
      };
      // Tab through the page from where focus is now; every stop must be visible and drawn differently while focused.
      const focusWalk = async (where, max = 400) => {
        const keys = [], bad = [];
        for (let i = 0; i < max; i++) {
          await key('Tab');
          const f = await ev(`(${focusSnapshot})()`);
          if (!f) continue;
          if (keys.includes(f.key)) break;
          keys.push(f.key);
          const unfocused = await ev(`(${unfocusedStyle})()`);
          if (!f.visible || unfocused === f.style) bad.push(f.el + (f.visible ? ' (no visible focus)' : ' (focused but not visible)'));
        }
        assert.ok(keys.length > 0, `${where}: Tab reaches at least one control`);
        assert.deepEqual(bad, [], `${where}: focus is not visible on:\n  ${bad.join('\n  ')}`);
        return keys.length;
      };
      await work({ev, until, key, click, open, audit, focusWalk, errors});
    });
  } finally {
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100});
  }
}

test('reader: names, contrast, motion, focus, keyboard paths and metadata alt text at desktop and phone width', {skip: SKIP, timeout: 300000}, async () => {
  const srv = await serve();
  try {
    await browse(async ({ev, until, key, click, open, audit, focusWalk, errors}) => {
      for (const vp of VIEWPORTS) for (const theme of THEMES) {
        const at = s => `reader ${vp[0]}px ${theme}: ${s}`;
        await open(srv.base + '/site/index.html', vp, theme);
        await until('document.querySelector("#b-menu")', 'reader boot');
        await audit(at('first screen'));
        await focusWalk(at('first screen'));

        // keyboard: Tab to the menu button, Enter opens the menu with focus inside, Escape closes and returns focus
        await ev('document.activeElement && document.activeElement.blur()');
        for (let i = 0; i < 5 && await ev('document.activeElement.id') !== 'b-menu'; i++) await key('Tab');
        assert.equal(await ev('document.activeElement.id'), 'b-menu', at('Tab reaches the menu button'));
        await key('Enter'); await sleep(350);
        assert.equal(await ev('document.querySelector("#ov").hidden'), false, at('Enter opens the menu'));
        assert.equal(await ev('document.querySelector("#ov").contains(document.activeElement)'), true, at('focus moves into the menu'));
        await audit(at('menu'));
        await focusWalk(at('menu'));
        await key('Escape'); await sleep(350);
        assert.equal(await ev('document.querySelector("#ov").hidden'), true, at('Escape closes the menu'));
        assert.equal(await ev('document.activeElement.id'), 'b-menu', at('focus returns to the menu button'));

        for (const [button, panel] of [['#b-help', '#helpp'], ['#b-info', '#infop'], ['#b-search', '#searchp']]) {
          await click('#b-menu'); await click(button);
          assert.equal(await ev(`document.querySelector(${JSON.stringify(panel)}).hidden`), false, at(button + ' opens its panel'));
          if (panel === '#searchp') { await ev('const q = document.querySelector("#q"); q.value = "a"; q.dispatchEvent(new Event("input", {bubbles: true}))'); await sleep(400); }
          await audit(at(panel));
          await focusWalk(at(panel));
          await key('Escape'); await sleep(300);
          if (!(await ev('document.querySelector("#ov").hidden'))) { await key('Escape'); await sleep(300); }
        }

        // journal: scan view, page turning by keyboard, alt text from metadata, then the other views and modes
        await click('#b-menu'); await click('#b-side-book');
        await until('!document.querySelector("#book").hidden && document.querySelector("#book img")', 'journal open');
        await sleep(400);
        const alts = () => ev('[...document.querySelectorAll("#book img")].map(i => ({src: i.getAttribute("src"), alt: i.alt}))');
        const checkAlts = async where => {
          const imgs = await alts();
          assert.ok(imgs.length > 0, at(where + ': scan images present'));
          for (const {src, alt} of imgs) {
            const m = src.match(/^(img\/[phs]\/)(.+)\.jpg$/);
            assert.ok(m, at(`${where}: scan image path ${src}`));
            if (m[1] === 'img/s/') { assert.match(alt, /^Spread, page \S+$/, at(where)); continue; }
            assert.ok(PAGES[m[2]], at(`${where}: ${m[2]} is a page in j.json`));
            assert.equal(alt, expectedAlt(PAGES[m[2]], m[1]), at(`${where}: alt text of ${m[2]} is the metadata template`));
          }
          return imgs.map(i => i.src).join(' ');
        };
        const first = await checkAlts('journal scan');
        const firstHash = await ev('location.hash');
        await audit(at('journal scan'));
        // The journal opens where the reader last was, which can be the last piece; there ArrowRight has
        // nowhere to go, so ArrowLeft must move and ArrowRight must come back. Moving between two pieces
        // on the same notebook page keeps the scan image while changing the piece address (#294).
        const stateAfter = async where => ({img: await checkAlts(where), hash: await ev('location.hash')});
        const moved = (a, b) => a.img !== b.img || a.hash !== b.hash;
        const start = {img: first, hash: firstHash};
        await key('ArrowRight'); await sleep(600);
        const afterRight = await stateAfter('journal after ArrowRight');
        if (moved(afterRight, start)) {
          await key('ArrowLeft'); await sleep(600);
          assert.deepEqual(await stateAfter('journal after ArrowLeft'), start, at('ArrowLeft turns back'));
        } else {
          await key('ArrowLeft'); await sleep(600);
          assert.ok(moved(await stateAfter('journal after ArrowLeft'), start), at('at the last piece, ArrowLeft moves back'));
          await key('ArrowRight'); await sleep(600);
          assert.deepEqual(await stateAfter('journal after ArrowRight'), start, at('ArrowRight moves forward again'));
        }
        await focusWalk(at('journal scan'));

        for (const sel of ['[data-v=words]', '[data-v=study]', '[data-m=rev]', '[data-m=hf]']) {
          await click('#b-menu'); await click(sel);
          if (!(await ev('document.querySelector("#ov").hidden'))) { await key('Escape'); await sleep(300); }
          await audit(at('journal ' + sel));
          await focusWalk(at('journal ' + sel));
        }

        await open(srv.base + '/site/edition/p001.html', vp, theme);
        await audit(at('edition page'));
        await focusWalk(at('edition page'));
      }
      assert.deepEqual(errors, [], 'no page errors');
    });
  } finally { await srv.close(); }
});

test('studio: names, contrast, motion and focus in every view, editable, at desktop and phone width', {skip: SKIP, timeout: 300000}, async () => {
  const srv = await serve();
  try {
    await browse(async ({ev, until, click, open, audit, focusWalk, errors}) => {
      for (const vp of VIEWPORTS) for (const theme of THEMES) {
        const at = s => `studio ${vp[0]}px ${theme}: ${s}`;
        await open(srv.base + '/studio/index.html', vp, theme, {binding: true});
        await until('document.querySelector("#piece-body button")', 'studio boot');
        assert.equal(await ev('document.querySelector("#save").dataset.k'), '', at('the in-memory binding makes the Studio editable'));
        await audit(at('review'));
        const stops = await focusWalk(at('review'));
        assert.ok(stops > 20, at('the review controls are reachable by Tab'));
        // every tab the Studio offers, read from the page, so a new view is covered without editing this test
        const views = await ev('[...document.querySelectorAll("header .tabs button[data-view]")].map(b => b.dataset.view).filter(v => v !== "review")');
        assert.ok(views.length >= 6, at('the Studio tabs are found'));
        for (const view of views) {
          await click(`[data-view=${view}]`);
          await audit(at(view));
          await focusWalk(at(view));
        }
        await click('[data-view=review]');
        await click('#piece-body .line .btn:not(.confirm)');
        await audit(at('line editor open'));
        for (const page of ['notes.html', 'artifact-preview.html']) {
          await open(srv.base + '/studio/' + page, vp, theme, {binding: true});
          await audit(at(page));
          await focusWalk(at(page));
        }
      }
      assert.deepEqual(errors, [], 'no page errors');
    });
  } finally { await srv.close(); }
});
