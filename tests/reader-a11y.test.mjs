// Verified WCAG 2.2 AA reader-menu audit at the issue #588 desktop/phone viewports and both schemes.
// Additional tests use deterministic fixtures and unit fakes so every enforced rule and cleanup path is proved live.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {existsSync, readdirSync} from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, stopBrowser, withBrowser} from '../tools/cdp_client.mjs';
import {freePort} from '../studio-cf/tests/helpers/wrangler.mjs';
import silentBrowser from '../tools/silent_browser.cjs';
import {checkFocusOrder, readerMenuAudit, readerMenuFocusSnapshot} from '../tools/a11y_audit.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const MIME = {
  '.html': 'text/html',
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

const chromeBin = () => {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  for (const base of [path.join(os.homedir(), '.cache', 'ms-playwright'), '/opt/pw-browsers']) {
    try {
      const hit = readdirSync(base).filter(x => x.startsWith('chromium_headless_shell-')).sort().at(-1);
      if (hit) return path.join(base, hit, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
    } catch {}
  }
  return '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
};
const CHROME = chromeBin();
const SKIP = existsSync(CHROME) ? false : `Chrome is not installed here (looked for ${CHROME}; set CHROME_BIN)`;
const sleep = ms => new Promise(r => setTimeout(r, ms));

export async function launchChromeWithPolling({spawnFn, fetchFn = fetch, stopFn = stopBrowser, retries = 80, delayMs = 100}) {
  const {proc, port} = await spawnFn();
  try {
    for (let i = 0; i < retries; i++) {
      try {
        const res = await fetchFn(`http://127.0.0.1:${port}/json/version`);
        const v = await res.json();
        if (v && v.webSocketDebuggerUrl) return {proc, wsUrl: v.webSocketDebuggerUrl};
      } catch {}
      await sleep(delayMs);
    }
    throw new Error('Chrome did not start');
  } catch (err) {
    await stopFn(proc);
    throw err;
  }
}

async function serve() {
  const served = [];
  const server = http.createServer(async (req, res) => {
    const rel = decodeURIComponent(new URL(req.url, 'http://x').pathname).replace(/^\/+/, '') || 'index.html';
    const file = path.normalize(path.join(ROOT, 'site', rel));
    if (!file.startsWith(path.join(ROOT, 'site') + path.sep)) {
      res.writeHead(403).end();
      served.push({rel, status: 403, contentType: ''});
      return;
    }
    try {
      const body = await fs.readFile(file);
      const contentType = MIME[path.extname(file)] || 'application/octet-stream';
      res.setHeader('content-type', contentType);
      res.end(body);
      served.push({rel, status: 200, contentType});
    } catch {
      res.writeHead(404).end();
      served.push({rel, status: 404, contentType: ''});
    }
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  return {
    url: `http://127.0.0.1:${server.address().port}/index.html`,
    served,
    close: () => new Promise(r => server.close(r))
  };
}

async function browser(work) {
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'reader-a11y-'));
  try {
    await withBrowser({
      connect: CDP.connect,
      launch: () => launchChromeWithPolling({
        spawnFn: async () => {
          const port = await freePort();
          const proc = spawn(
            CHROME,
            silentBrowser.silentChromeArgs(['--headless=new', '--no-sandbox', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, 'about:blank']),
            {stdio: 'ignore'}
          );
          return {proc, port};
        }
      })
    }, async cdp => {
      const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'});
      const {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
      const send = (method, params = {}) => cdp.send(method, params, sessionId);
      const errors = [];
      const warnings = [];
      cdp.on(m => {
        if (m.sessionId !== sessionId) return;
        if (m.method === 'Runtime.exceptionThrown') {
          errors.push(m.params?.exceptionDetails?.exception?.description || m.params?.exceptionDetails?.text || 'exception');
        } else if (m.method === 'Runtime.consoleAPICalled' && (m.params?.type === 'warning' || m.params?.type === 'error')) {
          const text = (m.params?.args || []).map(a => a.value ?? a.description ?? '').join(' ');
          warnings.push({type: m.params.type, text});
        }
      });
      const ev = async expression => {
        const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
        if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || expression);
        return r.result.value;
      };
      const until = async (expression, what) => {
        for (let i = 0; i < 300; i++) {
          if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return;
          await sleep(50);
        }
        throw new Error('timed out waiting for ' + what);
      };
      const pressTab = async () => {
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9});
      };
      await send('Page.enable');
      await send('Runtime.enable');
      await work({send, ev, until, pressTab, errors, warnings});
    });
  } finally {
    await fs.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100});
  }
}

async function walkMenuFocus({ev, pressTab, expectedControls, expectWrap}) {
  await ev('document.activeElement && typeof document.activeElement.blur === "function" && document.activeElement.blur()');
  const visited = [];
  const seenIds = new Set();
  const measurements = [];
  const failures = [];
  let wrapped = false;
  let escaped = false;
  const maxTabs = Math.max(expectedControls.length + 5, 40);
  for (let i = 0; i < maxTabs; i++) {
    await pressTab();
    const stop = await ev(`(${readerMenuFocusSnapshot})()`);
    if (!stop.inMenu) {
      escaped = true;
      break;
    }
    if (seenIds.has(stop.id)) {
      wrapped = stop.id === visited[0]?.id;
      break;
    }
    seenIds.add(stop.id);
    visited.push(stop);
    const entry = {kind: 'focus-ring', el: stop.el, value: stop.value, need: 3, width: stop.width, indicator: stop.indicator};
    measurements.push(entry);
    if (!stop.visible || stop.width < 1 || stop.value < 3) failures.push(entry);
  }
  const order = checkFocusOrder(expectedControls, visited, {expectWrap, wrapped, escaped});
  measurements.push(order.measurement);
  failures.push(...order.failures);
  return {measurements, failures, visited, wrapped, escaped};
}

test('reader opened menu has measured AA contrast, focus rings, 24px targets and reduced motion', {skip: SKIP, timeout: 120000}, async () => {
  const srv = await serve();
  try {
    await browser(async ({send, ev, until, pressTab, errors, warnings}) => {
      for (const [width, height] of [[1280, 900], [390, 844]]) for (const theme of ['light', 'dark']) {
        srv.served.length = 0;
        errors.length = 0;
        warnings.length = 0;
        await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: width < 600});
        await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-color-scheme', value: theme}, {name: 'prefers-reduced-motion', value: 'reduce'}]});
        await send('Page.navigate', {url: 'about:blank'});
        await send('Page.navigate', {url: srv.url});
        await until('document.readyState === "complete" && document.body && document.body.classList.contains("ready") && Boolean(window.__jhwRead && typeof window.__jhwRead.readCount === "function")', 'reader modules and ready state');
        for (const mod of ['read-progress.mjs', 'piece-nav.mjs']) {
          const hit = srv.served.find(x => x.rel === mod);
          assert.ok(hit, `${width}x${height} ${theme}: ${mod} requested`);
          assert.equal(hit.status, 200, `${width}x${height} ${theme}: ${mod} status 200`);
          assert.equal(hit.contentType, 'text/javascript', `${width}x${height} ${theme}: ${mod} MIME text/javascript`);
        }
        assert.deepEqual(errors, [], `${width}x${height} ${theme}: no runtime exceptions`);
        assert.equal(warnings.some(w => w.text.includes('piece-nav unavailable')), false, `${width}x${height} ${theme}: piece-nav loaded cleanly`);

        await ev('document.querySelector("#b-menu").click()');
        await until('!document.querySelector("#ov").hidden', 'menu open');
        const readCount = await ev('(document.querySelector("#read-count")?.textContent || "").trim()');
        assert.ok(readCount.length > 0, `${width}x${height} ${theme}: read-count text rendered`);

        const domResult = await ev(`(${readerMenuAudit})()`);
        const focusResult = await walkMenuFocus({ev, pressTab, expectedControls: domResult.expectedControls, expectWrap: true});
        const measurements = [...domResult.measurements, ...focusResult.measurements];
        const failures = [...domResult.failures, ...focusResult.failures];
        assert.ok(measurements.length > 10, `${width}x${height} ${theme}: measurements exist`);
        assert.deepEqual(failures, [], `${width}x${height} ${theme}: ${JSON.stringify(failures)}`);
        const minimum = kind => Math.min(...measurements.filter(x => x.kind === kind).map(x => x.value));
        console.log(
          `READER_A11Y ${width}x${height} ${theme} text=${minimum('text-contrast').toFixed(2)} focus=${minimum('focus-ring').toFixed(2)} target=${minimum('target').toFixed(2)} stops=${focusResult.visited.length} wrapped=${focusResult.wrapped}`
        );
        console.log(`READER_A11Y_ELEMENTS ${width}x${height} ${theme} ${JSON.stringify(measurements)}`);
      }
    });
  } finally {
    await srv.close();
  }
});

test('seeded failing fixture trips every reader rule', {skip: SKIP, timeout: 120000}, async () => {
  await browser(async ({send, ev, pressTab}) => {
    const fixture = [
      '<!doctype html><style>',
      '@media(prefers-reduced-motion:reduce){#m{transition:opacity 1s}}',
      'body{background:white}#m{color:#aaa}',
      '.grid{display:flex;gap:8px}',
      'button{width:20px;height:20px;padding:0;outline:none;background:#fff;color:#111}',
      '#first-dom{order:2}#second-dom{order:1}',
      '</style>',
      '<div id=m data-reader-menu>',
      '<span>Fixture label</span>',
      '<div class=grid><button id=first-dom type=button>A</button><button id=second-dom type=button>B</button></div>',
      '</div>'
    ].join('');
    await send('Emulation.setDeviceMetricsOverride', {width: 800, height: 600, deviceScaleFactor: 1, mobile: false});
    await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'reduce'}]});
    await send('Page.navigate', {url: `data:text/html,${encodeURIComponent(fixture)}`});
    await sleep(100);
    const domResult = await ev(`(${readerMenuAudit})()`);
    const focusResult = await walkMenuFocus({ev, pressTab, expectedControls: domResult.expectedControls, expectWrap: false});
    const kinds = new Set([...domResult.failures, ...focusResult.failures].map(x => x.kind));
    for (const kind of ['text-contrast', 'focus-ring', 'target', 'reduced-motion', 'focus-order']) {
      assert.ok(kinds.has(kind), `fixture detects ${kind}`);
    }
  });
});

test('focus-ring backdrop, box-shadow, disabled controls and duplicate labels are handled accurately', {skip: SKIP, timeout: 120000}, async () => {
  await browser(async ({send, ev, pressTab}) => {
    const badRingFixture = [
      '<!doctype html><style>',
      'body,#m{background:#fff;color:#111}',
      'button{min-width:48px;min-height:48px;background:#000;color:#fff;border:0}',
      'button:focus-visible{outline:2px solid #eee;outline-offset:2px}',
      '</style>',
      '<div id=m data-reader-menu><button id=dark-btn type=button>Dark</button></div>'
    ].join('');
    await send('Emulation.setDeviceMetricsOverride', {width: 800, height: 600, deviceScaleFactor: 1, mobile: false});
    await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'reduce'}]});
    await send('Page.navigate', {url: `data:text/html,${encodeURIComponent(badRingFixture)}`});
    await sleep(100);
    const badDom = await ev(`(${readerMenuAudit})()`);
    const badFocus = await walkMenuFocus({ev, pressTab, expectedControls: badDom.expectedControls, expectWrap: false});
    assert.ok(
      badFocus.failures.some(f => f.kind === 'focus-ring' && f.el === '#dark-btn' && f.value < 3),
      `outer outline measured against white menu fails contrast: ${JSON.stringify(badFocus.failures)}`
    );

    const goodFixture = [
      '<!doctype html><style>',
      'body,#m{background:#fff;color:#111}',
      '#m{display:flex;flex-direction:column;gap:8px;align-items:flex-start}',
      '.sbox{background:#fff;padding:2px}',
      '.sbox input{min-width:120px;min-height:48px;border:0;outline:none;background:transparent;color:#111}',
      '.sbox:focus-within{box-shadow:inset 0 -2px 0 #1d5fd6}',
      'button.b{min-width:48px;min-height:48px;background:#fff;color:#111;border:1px solid #ccc}',
      'button.b:focus-visible{outline:2px solid #1d5fd6;outline-offset:2px}',
      'button:disabled{outline:none;color:#999}',
      '</style>',
      '<div id=m data-reader-menu>',
      '<div class=sbox><input aria-label="Search"></div>',
      '<button id=off type=button disabled style="min-width:48px;min-height:48px">Disabled</button>',
      '<button class=b type=button>One</button>',
      '<button class=b type=button>Two</button>',
      '</div>'
    ].join('');
    await send('Page.navigate', {url: `data:text/html,${encodeURIComponent(goodFixture)}`});
    await sleep(100);
    const goodDom = await ev(`(${readerMenuAudit})()`);
    const goodFocus = await walkMenuFocus({ev, pressTab, expectedControls: goodDom.expectedControls, expectWrap: false});
    const allFailures = [...goodDom.failures, ...goodFocus.failures];
    assert.deepEqual(allFailures, [], `valid fixture has no failures: ${JSON.stringify(allFailures)}`);
    assert.ok(
      goodFocus.visited.some(s => s.indicator === 'focus-within-box-shadow' && s.value >= 3),
      `focus-within box-shadow detected: ${JSON.stringify(goodFocus.visited)}`
    );
    assert.equal(goodFocus.visited.some(s => s.el === '#off'), false, 'disabled control is excluded from focus walk');
    assert.equal(goodFocus.visited.filter(s => s.el === 'button.b').length, 2, 'duplicate display-name controls both visited');
  });
});

test('launchChromeWithPolling stops the spawned browser process when polling times out', async () => {
  const fakeProc = {pid: 99999};
  let stoppedWith = null;
  let stopFinished = false;
  await assert.rejects(
    launchChromeWithPolling({
      spawnFn: async () => ({proc: fakeProc, port: 41234}),
      fetchFn: async () => { throw new Error('ECONNREFUSED'); },
      stopFn: async proc => {
        stoppedWith = proc;
        await sleep(5);
        stopFinished = true;
        return true;
      },
      retries: 2,
      delayMs: 1
    }),
    /Chrome did not start/
  );
  assert.equal(stoppedWith, fakeProc);
  assert.equal(stopFinished, true);
});
