// Reader fault-injection tests (issue #677): drive site/index.html in headless Chrome at desktop
// (1280x900) and phone (390x844) widths under four injected failures:
//   1. data/j.json returning HTTP 500 (including retry while failing and recovery on 200),
//   2. reader modules returning HTTP 404 (core navigation/progress and optional/feature layers),
//   3. a page scan image failing across all tiers (journal, study, facsimile frame preserved),
//   4. a slow network (pre-boot interaction, constellation and journal scan completion).
// No poem text is written into this file; page and piece ids come from site/data at runtime.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {existsSync, readdirSync, readFileSync} from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, stopBrowser, withBrowser} from '../tools/cdp_client.mjs';
import {freePort} from '../studio-cf/tests/helpers/wrangler.mjs';
import silentBrowser from '../tools/silent_browser.cjs';
import * as F from '../site/reader-facsimile.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const SITE_DIR = path.join(ROOT, 'site');
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.mjs': 'text/javascript',
  '.cjs': 'text/javascript',
  '.json': 'application/json',
  '.css': 'text/css',
  '.woff2': 'font/woff2',
  '.jpg': 'image/jpeg',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.webp': 'image/webp'
};

function chromeBin() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  for (const base of [path.join(os.homedir(), '.cache', 'ms-playwright'), '/opt/pw-browsers']) {
    try {
      const hit = readdirSync(base).filter(x => x.startsWith('chromium_headless_shell-')).sort().at(-1);
      if (hit) return path.join(base, hit, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
    } catch {}
  }
  return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
}

const CHROME = chromeBin();
const SKIP = existsSync(CHROME) ? false : `Chrome is not installed here (looked for ${CHROME}; set CHROME_BIN)`;
const VIEWPORTS = [[1280, 900], [390, 844]];
const sleep = ms => new Promise(r => setTimeout(r, ms));

const data = JSON.parse(readFileSync(path.join(SITE_DIR, 'data', 'j.json'), 'utf8'));
const cardsIndex = F.readIndex(JSON.parse(readFileSync(path.join(SITE_DIR, 'data', 'cards.json'), 'utf8')));
const notebookPages = data.pages.filter(p => !p.xv && !p.derivedRender);
const failPage = notebookPages.find(p => Object.hasOwn(cardsIndex, p.id))?.id || notebookPages[0].id;
const okPage = notebookPages.find(p => p.id !== failPage)?.id || notebookPages[1].id;
const firstPiece = data.pieces?.[0] || null;
// The last two notebook pages: from either, ArrowRight may have nowhere to go, so the test steps back with ArrowLeft.
const lastPages = notebookPages.slice(-2).map(p => p.id);
const stepKey = pid => (lastPages.includes(pid) ? 'ArrowLeft' : 'ArrowRight');

let derivedVersion = null;
for (const pc of data.pieces || []) {
  for (const v of pc.V || []) {
    if ((v.method === 'cut-up' || v.method === 'erasure') && Array.isArray(v.P) && v.P.length) {
      derivedVersion = {pieceId: pc.id, versionId: v.id};
      break;
    }
  }
  if (derivedVersion) break;
}

async function launchChromeWithPolling(profile) {
  const port = await freePort();
  const proc = spawn(
    CHROME,
    silentBrowser.silentChromeArgs(['--headless=new', '--no-sandbox', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run', '--disable-gpu', 'about:blank']),
    {stdio: 'ignore'}
  );
  try {
    for (let i = 0; i < 80; i++) {
      try {
        const res = await fetch(`http://127.0.0.1:${port}/json/version`);
        const v = await res.json();
        if (v && v.webSocketDebuggerUrl) return {proc, wsUrl: v.webSocketDebuggerUrl};
      } catch {}
      await sleep(100);
    }
    throw new Error('Chrome did not start');
  } catch (err) {
    await stopBrowser(proc);
    throw err;
  }
}

async function startServer() {
  let handler = null;
  const server = http.createServer(async (req, res) => {
    const rel = decodeURIComponent(new URL(req.url, 'http://x').pathname).replace(/^\/+/, '') || 'index.html';
    if (handler) {
      const handled = await handler(rel, req, res);
      if (handled) return;
    }
    const file = path.normalize(path.join(SITE_DIR, rel));
    if (!file.startsWith(SITE_DIR + path.sep)) {
      res.writeHead(403).end();
      return;
    }
    try {
      const body = await fs.readFile(file);
      res.writeHead(200, {'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-store'});
      res.end(body);
    } catch {
      res.writeHead(404).end();
    }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  return {
    base: `http://127.0.0.1:${server.address().port}/`,
    setHandler(fn) { handler = fn; },
    close: () => new Promise(r => server.close(r))
  };
}

async function withFaultBrowser(work) {
  const srv = await startServer();
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-fault-'));
  try {
    await withBrowser({connect: CDP.connect, launch: () => launchChromeWithPolling(profile)}, async cdp => {
      const runPage = async ([width, height], hash, body, setup) => {
        const {browserContextId} = await cdp.send('Target.createBrowserContext', {disposeOnDetach: true});
        const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank', browserContextId});
        const {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
        const send = (method, params = {}) => cdp.send(method, params, sessionId);
        const errors = [];
        const onEvent = m => {
          if (m.sessionId !== sessionId) return;
          if (m.method === 'Runtime.exceptionThrown') {
            errors.push(m.params?.exceptionDetails?.exception?.description || m.params?.exceptionDetails?.text || 'exception');
          }
        };
        cdp.on(onEvent);
        const ev = async expression => {
          const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
          if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || expression);
          return r.result.value;
        };
        const until = async (expression, what, tries = 400) => {
          for (let i = 0; i < tries; i++) {
            if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return;
            await sleep(50);
          }
          throw new Error('timed out waiting for ' + what);
        };
        try {
          await send('Page.enable');
          await send('Runtime.enable');
          await send('Network.enable');
          await send('Network.setCacheDisabled', {cacheDisabled: true});
          await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
          if (setup) await setup({send});
          await send('Page.navigate', {url: srv.base + hash});
          await body({send, ev, until, errors, width, height, tag: `${width}x${height}`});
        } finally {
          const idx = cdp.handlers.indexOf(onEvent);
          if (idx >= 0) cdp.handlers.splice(idx, 1);
          await cdp.send('Target.disposeBrowserContext', {browserContextId}).catch(() => {});
        }
      };
      await work(srv, runPage);
    });
  } finally {
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100});
    await srv.close();
  }
}

test('data/j.json 500 shows retry UI with no error text and recovers cleanly on 200', {skip: SKIP, timeout: 120000}, async () => {
  await withFaultBrowser(async (srv, runPage) => {
    for (const vp of VIEWPORTS) {
      let failJson = true;
      srv.setHandler(async (rel, _req, res) => {
        if (rel === 'data/j.json' && failJson) {
          res.writeHead(500, {'content-type': 'text/plain', 'cache-control': 'no-store'}).end('error');
          return true;
        }
        return false;
      });
      await runPage(vp, '', async ({ev, until, errors, width, height, tag}) => {
        await until('document.querySelector("#err") && !document.querySelector("#err").hidden', `${tag}: #err visible`);
        const errInfo = await ev(`(() => {
          const err = document.querySelector("#err");
          const btn = document.querySelector("#b-retry");
          const r = err.getBoundingClientRect();
          const b = btn.getBoundingClientRect();
          return {
            text: err.textContent.trim(),
            errW: r.width,
            errH: r.height,
            btnW: b.width,
            btnH: b.height,
            disabled: btn.disabled
          };
        })()`);
        assert.equal(errInfo.text, '', `${tag}: #err shows no explanatory text`);
        assert.ok(errInfo.errW >= width && errInfo.errH >= height, `${tag}: #err fills viewport`);
        assert.ok(errInfo.btnW >= 44 && errInfo.btnH >= 44, `${tag}: retry button meets 44px target`);
        assert.equal(errInfo.disabled, false, `${tag}: retry button enabled after failure`);
        assert.deepEqual(errors, [], `${tag}: no runtime exceptions on initial 500`);

        // Clicking retry while data/j.json still returns 500 keeps #err visible and produces no errors.
        await ev('document.querySelector("#b-retry").click()');
        await sleep(1600);
        await until('!document.querySelector("#err").hidden && !document.querySelector("#b-retry").disabled', `${tag}: #err stays visible after failed retry`);
        assert.deepEqual(errors, [], `${tag}: no runtime exceptions on failed retry`);

        // Restoring 200 and retrying boots the constellation cleanly.
        failJson = false;
        await ev('document.querySelector("#b-retry").click()');
        await until('document.body.classList.contains("ready") && window.__jc && window.__jc.booted', `${tag}: reader booted after retry`);
        assert.equal(await ev('document.querySelector("#err").hidden'), true, `${tag}: #err hides after recovery`);
        assert.ok((await ev('window.__jc.items()')) > 0, `${tag}: constellation items visible after recovery`);
        assert.deepEqual(errors, [], `${tag}: no runtime exceptions after recovery`);
      });
    }
  });
});

test('reader module 404 leaves the work visible and usable at desktop and 390px', {skip: SKIP, timeout: 120000}, async () => {
  await withFaultBrowser(async (srv, runPage) => {
    const coreMissing = new Set(['piece-nav.mjs', 'read-progress.mjs']);
    const optionalMissing = new Set([
      'notes-layer.mjs', 'translations-layer.mjs', 'search-layer.mjs',
      'witnesses-layer.mjs', 'dates-layer.mjs', 'cite-layer.mjs',
      'reader-coords.js', 'reader-facsimile.mjs', 'reader-features.js'
    ]);

    for (const vp of VIEWPORTS) {
      // Subcase A: core navigation and read-progress modules return 404.
      srv.setHandler(async (rel, _req, res) => {
        if (coreMissing.has(rel)) {
          res.writeHead(404, {'content-type': 'text/plain', 'cache-control': 'no-store'}).end('not found');
          return true;
        }
        return false;
      });
      await runPage(vp, '', async ({ev, until, errors, tag}) => {
        await until('document.body.classList.contains("ready") && window.__jc && window.__jc.booted && getComputedStyle(document.querySelector("#cv")).opacity === "1"', `${tag} core-404: constellation ready`);
        assert.ok((await ev('window.__jc.items()')) > 0, `${tag} core-404: constellation items visible`);
        assert.equal(await ev('getComputedStyle(document.querySelector("#cv")).opacity'), '1', `${tag} core-404: canvas visible`);

        await ev('document.querySelector("#b-menu").click()');
        await until('!document.querySelector("#ov").hidden', `${tag} core-404: menu opens`);
        await ev('document.querySelector("#b-side-book").click()');
        await until('document.querySelectorAll("#bstage .leaf[data-pid]").length > 0', `${tag} core-404: journal leaf rendered`);
        const firstPid = await ev('window.__jc.book().pid');
        const box = await ev('(() => { const r = document.querySelector("#bstage .leaf[data-pid]").getBoundingClientRect(); return {w: r.width, h: r.height}; })()');
        assert.ok(box.w > 50 && box.h > 50, `${tag} core-404: leaf has positive frame`);

        // Stepping to another page still works without piece-nav.mjs or read-progress.mjs. The journal opens on the
        // page nearest the middle of the drifting constellation, which can be the last one (issue #728).
        await ev(`document.dispatchEvent(new KeyboardEvent("keydown", {key: ${JSON.stringify(stepKey(firstPid))}, bubbles: true}))`);
        await until(`window.__jc.book().pid !== ${JSON.stringify(firstPid)}`, `${tag} core-404: stepped to another page`);
        assert.deepEqual(errors, [], `${tag} core-404: no runtime exceptions`);
      });

      // Subcase A2: the same, with the journal opened on the last page by its address, where only the left arrow can step.
      await runPage(vp, '#read-' + lastPages[1], async ({ev, until, errors, tag}) => {
        await until(`window.__jc && window.__jc.booted && window.__jc.book().pid === ${JSON.stringify(lastPages[1])} && document.querySelectorAll("#bstage .leaf[data-pid]").length > 0`, `${tag} core-404: journal opens on the last page`);
        await ev(`document.dispatchEvent(new KeyboardEvent("keydown", {key: ${JSON.stringify(stepKey(lastPages[1]))}, bubbles: true}))`);
        await until(`window.__jc.book().pid !== ${JSON.stringify(lastPages[1])}`, `${tag} core-404: stepped from the last page`);
        assert.deepEqual(errors, [], `${tag} core-404 (last page): no runtime exceptions`);
      });

      // Subcase B: optional feature and layer modules return 404.
      srv.setHandler(async (rel, _req, res) => {
        if (optionalMissing.has(rel)) {
          res.writeHead(404, {'content-type': 'text/plain', 'cache-control': 'no-store'}).end('not found');
          return true;
        }
        return false;
      });
      await runPage(vp, '#read-' + failPage, async ({ev, until, errors, tag}) => {
        await until(`window.__jc && window.__jc.booted && document.querySelector(${JSON.stringify(`#bstage .leaf[data-pid="${failPage}"]`)})`, `${tag} opt-404: journal page rendered`);

        // Switch to Text view and verify poem lines appear.
        await ev('document.querySelector("#b-menu").click()');
        await until('!document.querySelector("#ov").hidden', `${tag} opt-404: menu open`);
        await ev('document.querySelector("#ov [data-v=words]").click()');
        await until('document.querySelectorAll("#bstage .sheet .wl").length > 0', `${tag} opt-404: text lines visible`);

        // Open Search panel and type a query with search-layer.mjs missing.
        await ev('document.querySelector("#b-search").click()');
        await until('!document.querySelector("#searchp").hidden', `${tag} opt-404: search open`);
        await ev('(() => { const q = document.querySelector("#q"); q.value = "test"; q.dispatchEvent(new Event("input", {bubbles: true})); })()');
        await ev('document.querySelector("#q-x").click()');
        await ev('document.querySelector("#menu-close").click()');

        if (firstPiece && firstPiece.V && firstPiece.V[0]) {
          const opened = await ev(`window.__jc.openCoords(${JSON.stringify({pieceId: firstPiece.id, versionId: firstPiece.V[0].id})}, null)`);
          assert.equal(opened, false, `${tag} opt-404: openCoords fails soft`);
        }
        assert.equal(await ev('window.__jc.facsReady()'), false, `${tag} opt-404: facsReady fails soft`);

        if (derivedVersion) {
          await ev(`location.hash = ${JSON.stringify(`#piece/${derivedVersion.pieceId}/${derivedVersion.versionId}`)}`);
          await until('window.__jc.book().mode === "journal"', `${tag} opt-404: derived version opened`);
          await ev('document.querySelector("#b-menu").click()');
          await until('!document.querySelector("#ov").hidden', `${tag} opt-404: menu open for fold-in`);
          const canFold = await ev('(() => { const b = document.querySelector("#v-fold-btn"); return !!b && !b.hidden; })()');
          if (canFold) {
            await ev('document.querySelector("#v-fold-btn").click()');
            await sleep(200);
          }
        }
        assert.deepEqual(errors, [], `${tag} opt-404: no runtime exceptions`);
      });
    }
  });
});

test('failing scan image keeps its frame across views while other pages remain usable', {skip: SKIP, timeout: 120000}, async () => {
  await withFaultBrowser(async (srv, runPage) => {
    const failedPaths = new Set([
      `img/p/${failPage}.jpg`,
      `img/p480/${failPage}.jpg`,
      `img/p800/${failPage}.jpg`,
      `img/i/${failPage}.jpg`,
      `img/m/${failPage}.jpg`
    ]);
    srv.setHandler(async (rel, _req, res) => {
      if (failedPaths.has(rel)) {
        res.writeHead(500, {'content-type': 'text/plain', 'cache-control': 'no-store'}).end('scan error');
        return true;
      }
      return false;
    });

    for (const vp of VIEWPORTS) {
      await runPage(vp, '#read-' + failPage, async ({ev, until, errors, tag}) => {
        await until(`window.__jc && window.__jc.booted && document.querySelector(${JSON.stringify(`#bstage .leaf[data-pid="${failPage}"].scan-err`)})`, `${tag}: scan leaf marked scan-err`);
        const leafCheck = await ev(`(() => {
          const leaf = document.querySelector(${JSON.stringify(`#bstage .leaf[data-pid="${failPage}"]`)});
          const img = leaf.querySelector("img");
          const r = leaf.getBoundingClientRect();
          const cs = getComputedStyle(leaf);
          return {
            w: r.width,
            h: r.height,
            bg: cs.backgroundColor,
            imgOpacity: getComputedStyle(img).opacity,
            alt: img.getAttribute("alt"),
            text: leaf.textContent.trim()
          };
        })()`);
        assert.ok(leafCheck.w >= 100 && leafCheck.h >= 100, `${tag}: journal leaf keeps positive frame`);
        assert.notEqual(leafCheck.bg, 'rgba(0, 0, 0, 0)', `${tag}: journal leaf keeps paper background`);
        assert.equal(leafCheck.imgOpacity, '0', `${tag}: failed journal img hides broken icon/alt visually`);
        assert.ok(leafCheck.alt && leafCheck.alt.length > 0, `${tag}: img retains alt attribute`);
        assert.equal(leafCheck.text, '', `${tag}: journal leaf adds no text`);

        // Switch to Study view: scan frame stays intact and transcribed lines remain readable.
        await ev('document.querySelector("#b-menu").click()');
        await until('!document.querySelector("#ov").hidden', `${tag}: menu open`);
        await ev('document.querySelector("#ov [data-v=study]").click()');
        await ev('document.querySelector("#menu-close").click()');
        await until(`document.querySelector(${JSON.stringify(`#bstage .study .leaf[data-pid="${failPage}"].scan-err`)})`, `${tag}: study leaf marked scan-err`);
        const studyCheck = await ev(`(() => {
          const leaf = document.querySelector(${JSON.stringify(`#bstage .study .leaf[data-pid="${failPage}"]`)});
          const img = leaf.querySelector("img");
          const r = leaf.getBoundingClientRect();
          return {
            w: r.width,
            h: r.height,
            imgOpacity: getComputedStyle(img).opacity,
            lines: document.querySelectorAll("#bstage .study .sheet .ln").length
          };
        })()`);
        assert.ok(studyCheck.w >= 80 && studyCheck.h >= 80, `${tag}: study leaf keeps positive frame`);
        assert.equal(studyCheck.imgOpacity, '0', `${tag}: failed study img hidden visually`);
        assert.ok(studyCheck.lines > 0, `${tag}: study text lines remain visible`);

        // Facsimile dialog: failed scan preserves .fx-scan-frame and Card tab stays usable.
        assert.equal(await ev('window.__jc.facsReady()'), true, `${tag}: facsimile module loaded`);
        await ev('window.__jc.openFacsimile("scan")');
        await until('document.querySelector("#fx-panel-scan.fx-scan-err .fx-scan-frame")', `${tag}: facsimile frame fallback rendered`);
        const facsCheck = await ev(`(() => {
          const frame = document.querySelector("#fx-panel-scan .fx-scan-frame");
          const img = document.querySelector("#fx-panel-scan img.fx-scan");
          const r = frame.getBoundingClientRect();
          return {w: r.width, h: r.height, imgOpacity: getComputedStyle(img).opacity};
        })()`);
        assert.ok(facsCheck.w >= 100 && facsCheck.h >= 100, `${tag}: facsimile frame keeps positive dimensions`);
        assert.equal(facsCheck.imgOpacity, '0', `${tag}: failed facsimile img hidden visually`);
        await ev('document.querySelector("#fx-tab-card").click()');
        await until('!document.querySelector("#fx-panel-card").hidden && document.querySelectorAll("#fx-panel-card .fx-card dt").length > 0', `${tag}: facsimile card visible`);
        await ev('document.querySelector("#fx-dialog .fx-close").click()');

        // Another page without scan faults loads normally.
        await ev(`location.hash = ${JSON.stringify('#read-' + okPage)}`);
        await until(`(() => {
          const leaf = document.querySelector(${JSON.stringify(`#bstage .leaf[data-pid="${okPage}"]`)});
          const img = leaf && leaf.querySelector("img");
          return !!(img && img.complete && img.naturalWidth > 0);
        })()`, `${tag}: unaffected page scan loaded`);
        assert.equal(await ev(`document.querySelector(${JSON.stringify(`#bstage .leaf[data-pid="${okPage}"]`)}).classList.contains("scan-err")`), false, `${tag}: unaffected page has no scan-err`);
        assert.deepEqual(errors, [], `${tag}: no runtime exceptions`);
      });
    }
  });
});

test('slow network loads constellation and journal scans without blank screen or errors', {skip: SKIP, timeout: 120000}, async () => {
  await withFaultBrowser(async (srv, runPage) => {
    srv.setHandler(async (rel, _req, _res) => {
      if (rel === 'data/j.json') await sleep(350);
      else if (rel.endsWith('.mjs') || rel.endsWith('.js') || rel.endsWith('.json')) await sleep(120);
      else if (rel.startsWith('img/')) await sleep(180);
      return false;
    });

    for (const vp of VIEWPORTS) {
      // 1. Open constellation on slow network, interact before boot completes, then verify canvas & journal work.
      await runPage(vp, '', async ({ev, until, errors, tag}) => {
        await until('document.querySelector("#b-menu") && document.querySelector("#ov [data-a=scatter]")', `${tag} slow-constellation: menu DOM ready`);
        const bootedYet = await ev('!!(window.__jc && window.__jc.booted)');
        if (!bootedYet) {
          await ev('document.querySelector("#b-menu").click()');
          await ev('document.querySelector("#ov [data-a=scatter]").click()');
          await ev('document.querySelector("#menu-close").click()');
        }
        await until('document.body.classList.contains("ready") && window.__jc && window.__jc.booted && getComputedStyle(document.querySelector("#cv")).opacity === "1"', `${tag} slow-constellation: ready`, 600);
        assert.equal(await ev('getComputedStyle(document.querySelector("#cv")).opacity'), '1', `${tag} slow-constellation: canvas visible`);
        assert.ok((await ev('window.__jc.items()')) > 0, `${tag} slow-constellation: items drawn`);

        await ev('document.querySelector("#b-menu").click()');
        await until('!document.querySelector("#ov").hidden', `${tag} slow-constellation: menu open`);
        await ev('document.querySelector("#b-side-book").click()');
        await until('(() => { const im = document.querySelector("#bstage .leaf img"); return !!(im && im.complete && im.naturalWidth > 0); })()', `${tag} slow-constellation: journal scan loaded`, 600);
        assert.deepEqual(errors, [], `${tag} slow-constellation: no runtime exceptions`);
      }, async ({send}) => {
        await send('Network.emulateNetworkConditions', {
          offline: false,
          latency: 150,
          downloadThroughput: 384 * 1024,
          uploadThroughput: 128 * 1024
        });
      });

      // 2. Open deep-linked journal page directly on slow network.
      await runPage(vp, '#read-' + okPage, async ({ev, until, errors, tag}) => {
        await until(`window.__jc && window.__jc.booted && (() => {
          const leaf = document.querySelector(${JSON.stringify(`#bstage .leaf[data-pid="${okPage}"]`)});
          const img = leaf && leaf.querySelector("img");
          return !!(img && img.complete && img.naturalWidth > 0);
        })()`, `${tag} slow-page: deep-linked scan loaded`, 600);
        assert.equal(await ev(`document.querySelector(${JSON.stringify(`#bstage .leaf[data-pid="${okPage}"]`)}).classList.contains("scan-err")`), false, `${tag} slow-page: scan loaded without scan-err`);
        assert.deepEqual(errors, [], `${tag} slow-page: no runtime exceptions`);
      }, async ({send}) => {
        await send('Network.emulateNetworkConditions', {
          offline: false,
          latency: 150,
          downloadThroughput: 384 * 1024,
          uploadThroughput: 128 * 1024
        });
      });
    }
  });
});
