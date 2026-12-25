// Reader on a slow phone (JHW #274), in the live page: site/index.html in
// headless Chrome over the real site/ directory. Covers the narrower scan
// copies offered by srcset (never drawn above their true size), the image
// size attributes that keep the layout still, the hidden canvas's atlases
// waiting until a deep-linked page's scan has arrived (and arriving once the
// book closes), thumbnails that fetch nothing until they come near the
// screen, and the handwriting font preloaded without blocking text.
// No poem text is read or written here.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {readFileSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, withBrowser} from '../tools/cdp_client.mjs';
import {freePort} from '../studio-cf/tests/helpers/wrangler.mjs';
import {makeServer} from '../tools/perf_reader.mjs';
import silentBrowser from '../tools/silent_browser.cjs'; const {silentChromeArgs} = silentBrowser;

const chromeBin = () => process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const siteDir = fileURLToPath(new URL('../site/', import.meta.url));
const data = JSON.parse(readFileSync(path.join(siteDir, 'data', 'j.json'), 'utf8'));
const html = readFileSync(path.join(siteDir, 'index.html'), 'utf8');
const SIZE_W = JSON.parse(html.match(/const SIZE_W = (\[[^\]]*\])/)[1]);
const byId = Object.fromEntries(data.pages.map(p => [p.id, p]));
// A notebook page that shares a poem with another page (so the study view links to it).
const grouped = (data.groups || []).flat().find(id => byId[id] && !byId[id].derivedRender && SIZE_W.every(w => w < byId[id].iw));

test('page and the font are declared for a slow connection', () => {
  assert.match(html, /<link rel="preload" href="fonts\/handwriting\.woff2" as="font" type="font\/woff2" crossorigin>/);
  assert.match(html, /@font-face\{font-family:"Etceter4 Diary";src:url\("fonts\/handwriting\.woff2"\) format\("woff2"\);font-display:swap\}/);
});

test('reader on a phone: scan sizes, still layout, held atlases, lazy thumbnails', {timeout: 180000}, async () => {
  assert.ok(grouped, 'the data has a grouped page wider than every size');
  const server = makeServer(siteDir);
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + server.address().port + '/';
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-sizes-'));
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
      const errors = [];
      const open = async (hash, dpr) => {
        const {browserContextId} = await cdp.send('Target.createBrowserContext', {disposeOnDetach: true});
        const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank', browserContextId});
        const {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
        const sessions = new Set([sessionId]), net = [];
        cdp.on(m => {
          if (!sessions.has(m.sessionId)) return;
          const p = m.params || {};
          if (m.method === 'Target.attachedToTarget') {
            sessions.add(p.sessionId);
            cdp.send('Network.enable', {}, p.sessionId).catch(() => {}).then(() => cdp.send('Runtime.runIfWaitingForDebugger', {}, p.sessionId).catch(() => {}));
          }
          else if (m.method === 'Network.requestWillBeSent') net.push({ev: 'start', id: m.sessionId + p.requestId, url: p.request.url, t: Date.now()});
          else if (m.method === 'Network.loadingFinished') net.push({ev: 'done', id: m.sessionId + p.requestId, t: Date.now()});
          else if (m.method === 'Runtime.exceptionThrown' && m.sessionId === sessionId) errors.push(p.exceptionDetails?.exception?.description || 'exception');
        });
        const send = (meth, params = {}) => cdp.send(meth, params, sessionId);
        await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
        await send('Network.setCacheDisabled', {cacheDisabled: true});
        await send('Target.setAutoAttach', {autoAttach: true, waitForDebuggerOnStart: true, flatten: true});
        await send('Emulation.setDeviceMetricsOverride', {width: 390, height: 844, deviceScaleFactor: dpr, mobile: true});
        await send('Page.navigate', {url: base + hash});
        const ev = async expression => {
          const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
          if (r.exceptionDetails) throw new Error('eval failed: ' + (r.exceptionDetails.exception?.description || expression));
          return r.result.value;
        };
        const until = async (expression, what, tries = 400) => {
          for (let i = 0; i < tries; i++) { if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return; await new Promise(r => setTimeout(r, 50)); }
          throw new Error('timed out waiting for ' + what);
        };
        // __jc and readyState arrive before boot() finishes loading data and applying the hash.
        await until('window.__jc?.booted && window.__jc.book && !window.__jc.xfer && document.readyState === "complete"', 'reader boot');
        return {ev, until, net, close: () => cdp.send('Target.disposeBrowserContext', {browserContextId}).catch(() => {})};
      };
      const pg = byId[grouped];
      // The file's own pixel size: an image chosen from srcset reports a density-adjusted naturalWidth.
      const scanCheck = sel => `(async () => { const im = document.querySelector(${JSON.stringify(sel)}); await im.decode();
        const f = new Image(); f.src = im.currentSrc; await f.decode(); const r = im.getBoundingClientRect();
        return {src: new URL(im.currentSrc).pathname, srcset: im.getAttribute('srcset'), w: im.getAttribute('width'), h: im.getAttribute('height'),
          drawn: r.width * devicePixelRatio, file: f.naturalWidth, master: ${pg.iw}}; })()`;

      for (const dpr of [1, 2, 3]) {
        // 1. Study view: the scan offers every narrower copy and the master, keeps its box from the start,
        //    and the chosen file covers the drawn size (or is the master itself).
        const s = await open('#study-' + grouped, dpr);
        await s.until('document.querySelector("#bstage .view .sscan img")', 'study scan');
        const st = await s.ev(scanCheck('#bstage .view .sscan img'));
        const want = SIZE_W.filter(w => w < pg.iw).map(w => `img/p${w}/${grouped}.jpg ${w}w`).concat(`img/p/${grouped}.jpg ${pg.iw}w`).join(', ');
        assert.equal(st.srcset, want);
        assert.deepEqual([+st.w, +st.h], [pg.iw, pg.ih], 'width and height attributes hold the scan size');
        assert.ok(st.file >= Math.floor(st.drawn) || st.src === `/img/p/${grouped}.jpg`, `dpr ${dpr}: ${st.src} (${st.file}px) is not drawn above true size (${st.drawn}px)`);
        if (dpr === 1) assert.notEqual(st.src, `/img/p/${grouped}.jpg`, 'a narrow screen gets a narrower copy');
        // The link thumbnail paints the page's own small scan once it is near the screen.
        await s.ev('document.querySelector("#bstage .view .tb i").scrollIntoView()');
        await s.until('document.querySelector("#bstage .view .tb i").style.backgroundImage === "var(--tb)"', 'link thumbnail painted');
        const linkStyle = await s.ev('document.querySelector("#bstage .view .tb i").getAttribute("style")');
        const [, linked] = linkStyle.match(/--tb: ?url\(img\/m\/([^)]+)\.jpg\)/) || [];
        assert.ok(linked, 'the link thumbnail names the linked page\'s small scan alone');
        assert.match(linkStyle, new RegExp(`--tbf: ?url\\(img/p/${linked}\\.jpg\\)`), 'and its full scan as the fallback');
        // The fallback is a fallback: with the small scan present, the full scan is never fetched for the thumbnail.
        assert.ok(s.net.some(e => e.ev === 'start' && new URL(e.url).pathname === `/img/m/${linked}.jpg`), 'small scan fetched');
        if (linked !== grouped) assert.ok(!s.net.some(e => e.ev === 'start' && new URL(e.url).pathname === `/img/p/${linked}.jpg`), 'full scan not fetched for a thumbnail whose small scan loads');
        // A page without a small scan: the thumbnail switches to the full scan and paints it.
        await s.ev(`(() => { const i = document.createElement('i'); i.id = 'tb-miss';
          i.setAttribute('style', 'display:block;width:40px;height:40px;--tb:url(img/m/no-such-page.jpg);--tbf:url(img/p/${linked}.jpg)');
          document.body.prepend(i); })()`);
        await s.until('document.getElementById("tb-miss").style.backgroundImage === "var(--tb)"', 'fallback thumbnail painted');
        assert.match(await s.ev('document.getElementById("tb-miss").style.getPropertyValue("--tb")'), new RegExp(`^ ?url\\(img/p/${linked}\\.jpg\\)$`));
        await s.close();
      }

      // 2. Book scan by deep link: no atlas is requested before the page's scan has arrived;
      //    closing the book brings the constellation (which needs the atlases) up.
      const b = await open('#read-' + grouped, 3);
      await b.until('(im => im && im.complete && im.naturalWidth > 0)(document.querySelector("#bstage .view .leaf img"))', 'book scan');
      const bs = await b.ev(scanCheck('#bstage .view .leaf img'));
      assert.ok(bs.file >= Math.floor(bs.drawn) || bs.src === `/img/p/${grouped}.jpg`, `${bs.src} is not drawn above true size`);
      // Strip thumbnails are off screen until the controls open: none has fetched its image.
      assert.equal(await b.ev('[...document.querySelectorAll("#strip i")].filter(i => i.style.backgroundImage).length'), 0);
      await b.ev('window.__jc.close()');
      await b.until('document.body.classList.contains("ready")', 'constellation ready after the book closes', 600);
      const scanDone = b.net.find(e => e.ev === 'done' && b.net.some(s => s.ev === 'start' && s.id === e.id && s.url.endsWith(new URL(bs.src, base).pathname)));
      const firstAtlas = b.net.find(e => e.ev === 'start' && /\/img\/a\/[kt]\d\.jpg$/.test(e.url));
      assert.ok(scanDone && firstAtlas, 'both the scan and an atlas were fetched');
      assert.ok(firstAtlas.t >= scanDone.t, 'the atlases wait for the page scan');
      await b.close();

      // 3. Controls open: the strip's thumbnails near the screen paint.
      const u = await open('#read-' + grouped, 2);
      await u.until('window.__jc.side === "book" && document.querySelector("#bstage .view .leaf img")', 'book open'); // boot hides the controls as it opens the book
      await u.ev('window.__jc.ui(true)');
      await u.until('[...document.querySelectorAll("#strip i")].some(i => i.style.backgroundImage === "var(--tb)")', 'strip thumbnails painted');
      await u.close();
      assert.deepEqual(errors, []);
    });
  } finally {
    await new Promise(r => server.close(r));
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 200});
  }
});
