#!/usr/bin/env node
// Lab measurement of arrangement switching in the reader (issue #13).
//
// Serves this checkout on loopback, opens site/index.html in headless Chromium, injects tools/switch_probe.js and
// runs every content and arrangement switch twice. Prints the probe's report as JSON.
//
//   node tools/measure_switches.mjs                         # desktop, 1280x800
//   node tools/measure_switches.mjs --phone --cpu 4         # 390x844 touch phone, CPU slowed 4x
//   node tools/measure_switches.mjs --max-stall-ms 100      # also fail on any frame gap over 100 ms
//   node tools/measure_switches.mjs --out report.json       # write the report to a file as well
//   options: --passes N  --html PATH (another reader shell)  --chrome PATH (or CHROME_BIN)
//
// Exit status: 0 every switch passed, 1 a switch failed (main-thread layout, worker fallback, never applied, or a
// frame gap over --max-stall-ms), 2 refused (bad arguments, no browser, reader did not start).
//
// This is lab evidence only. A real phone is measured with the same probe from the Web Inspector console:
// docs/switch-stutter.md.
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {CDP, withBrowser, writeThenExit} from './cdp_client.mjs';
import silentBrowser from './silent_browser.cjs';
const {silentChromeArgs} = silentBrowser;

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PROBE = path.join(root, 'tools', 'switch_probe.js');

export function parseArgs(argv) {
  const o = {phone: false, cpu: 1, passes: 2, maxStallMs: null, out: null, html: path.join(root, 'site', 'index.html'), chrome: null};
  const num = (name, v, min) => { const n = Number(v); if (!Number.isFinite(n) || n < min) throw new Error(`${name} needs a number >= ${min}`); return n; };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i], v = () => { if (i + 1 >= argv.length) throw new Error(`${a} needs a value`); return argv[++i]; };
    if (a === '--phone') o.phone = true;
    else if (a === '--cpu') o.cpu = num(a, v(), 1);
    else if (a === '--passes') { o.passes = num(a, v(), 1); if (!Number.isInteger(o.passes)) throw new Error('--passes needs a whole number'); }
    else if (a === '--max-stall-ms') o.maxStallMs = num(a, v(), 1);
    else if (a === '--out') o.out = path.resolve(v());
    else if (a === '--html') o.html = path.resolve(v());
    else if (a === '--chrome') o.chrome = v();
    else throw new Error(`unknown option ${a}`);
  }
  return o;
}

export function findChrome(explicit, env = process.env) {
  const candidates = [explicit, env.CHROME_BIN];
  for (const base of [path.join(os.homedir(), '.cache', 'ms-playwright'), '/opt/pw-browsers']) {
    try {
      for (const d of fs.readdirSync(base).filter(d => d.startsWith('chromium_headless_shell-')).sort().reverse())
        candidates.push(path.join(base, d, 'chrome-headless-shell-linux64', 'chrome-headless-shell'));
    } catch {}
  }
  candidates.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
  return candidates.find(c => c && fs.existsSync(c)) || null;
}

const TYPES = {'.html': 'text/html; charset=utf-8', '.json': 'application/json', '.js': 'text/javascript', '.mjs': 'text/javascript', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml', '.webp': 'image/webp', '.woff2': 'font/woff2', '.css': 'text/css'};

// dataDelayMs holds back the reader's data (site/data/j.json) to stand in for a slow phone connection.
function serve(html, dataDelayMs = 0) {
  const htmlBytes = fs.readFileSync(html);
  const server = http.createServer(async (req, res) => {
    const pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (dataDelayMs && pathname === '/site/data/j.json') await new Promise(r => setTimeout(r, dataDelayMs));
    const file = path.resolve(root, '.' + pathname);
    if (!file.startsWith(root + path.sep)) { res.writeHead(403); res.end(); return; }
    try {
      const body = pathname === '/site/index.html' ? htmlBytes : fs.readFileSync(file);
      res.setHeader('content-type', TYPES[path.extname(file)] || 'application/octet-stream');
      res.end(body);
    } catch { res.writeHead(404); res.end(); }
  });
  return new Promise(r => server.listen(0, '127.0.0.1', () => r(server)));
}

function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); });
    s.on('error', reject);
  });
}

// Open the reader in headless Chromium and run work(ev, pageErrors, send). ev evaluates an expression in the page and
// awaits it. o: {html, chrome, phone, cpu, dataDelayMs}. The reader is not waited for: use waitBooted(ev).
export async function withReader(o, work) {
  const chrome = findChrome(o.chrome);
  if (!chrome) throw Object.assign(new Error('no Chrome found: pass --chrome PATH or set CHROME_BIN'), {refused: true});
  const server = await serve(o.html, o.dataDelayMs || 0);
  const base = 'http://127.0.0.1:' + server.address().port;
  const profile = await fsp.mkdtemp(path.join(os.tmpdir(), 'measure-switches-'));
  try {
    return await withBrowser({connect: url => CDP.connect(url, {timeoutMs: 600000}), launch: async () => {
      const port = await freePort();
      const proc = spawn(chrome, silentChromeArgs(['--headless=new', '--no-sandbox', '--remote-debugging-port=' + port, '--user-data-dir=' + profile, '--no-first-run', '--disable-gpu', 'about:blank']), {stdio: 'ignore'});
      for (let i = 0; i < 100; i++) {
        try { const j = await (await fetch('http://127.0.0.1:' + port + '/json/version')).json(); return {proc, wsUrl: j.webSocketDebuggerUrl}; }
        catch { await new Promise(r => setTimeout(r, 100)); }
      }
      proc.kill(); throw Object.assign(new Error('Chrome did not start'), {refused: true});
    }}, async cdp => {
      const {targetId} = await cdp.send('Target.createTarget', {url: 'about:blank'});
      const {sessionId} = await cdp.send('Target.attachToTarget', {targetId, flatten: true});
      const send = (m, p = {}) => cdp.send(m, p, sessionId);
      const errors = [];
      cdp.on(m => { if (m.sessionId === sessionId && m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails?.exception?.description || m.params.exceptionDetails?.text || 'exception'); });
      await send('Page.enable'); await send('Runtime.enable');
      const viewport = o.phone ? {width: 390, height: 844, deviceScaleFactor: 3, mobile: true} : {width: 1280, height: 800, deviceScaleFactor: 1, mobile: false};
      await send('Emulation.setDeviceMetricsOverride', viewport);
      if (o.phone) await send('Emulation.setTouchEmulationEnabled', {enabled: true, maxTouchPoints: 5});
      if (o.cpu > 1) await send('Emulation.setCPUThrottlingRate', {rate: o.cpu});
      await send('Page.navigate', {url: base + '/site/index.html'});
      const ev = async expression => {
        const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
        if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text || expression);
        return r.result.value;
      };
      return await work(ev, errors, send);
    });
  } finally {
    server.close();
    await fsp.rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 200}).catch(() => {});
  }
}

// Wait until the reader has loaded its data and laid out its first arrangement on the canvas (__jc.booted). The
// `settled` flag alone is true before the data arrives, and a switch made then measures an empty reader.
export async function waitBooted(ev, timeoutMs = 120000) {
  const ok = await ev(`new Promise(r => { const t0 = Date.now(); const t = setInterval(() => { if (window.__jc && __jc.booted && __jc.settled && __jc.side === 'canvas') { clearInterval(t); r(true); } else if (Date.now() - t0 > ${timeoutMs}) { clearInterval(t); r(false); } }, 100); })`);
  if (!ok) throw Object.assign(new Error(`the reader did not finish booting on the canvas within ${timeoutMs / 1000} s`), {refused: true});
}

export async function measure(o) {
  const probe = await fsp.readFile(PROBE, 'utf8');
  return withReader(o, async (ev, errors) => {
    await waitBooted(ev);
    await ev(probe + '\n;true');
    const report = await ev(`__switchProbe.run(${JSON.stringify({passes: o.passes, maxStallMs: o.maxStallMs})})`);
    report.lab = {phone: o.phone, cpuThrottle: o.cpu, html: path.relative(root, o.html) || o.html, pageErrors: errors};
    if (errors.length) { report.summary.ok = false; report.summary.failures.push(...errors.map(e => ({to: null, pass: null, reason: 'page error: ' + e.split('\n')[0]}))); }
    return report;
  });
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  let o;
  try { o = parseArgs(process.argv.slice(2)); }
  catch (e) { writeThenExit(process.stderr, e.message + '\n', 2); }
  if (o) {
    measure(o).then(report => {
      const text = JSON.stringify(report, null, 1) + '\n';
      if (o.out) fs.writeFileSync(o.out, text);
      writeThenExit(process.stdout, text, report.summary.ok ? 0 : 1);
    }, e => writeThenExit(process.stderr, 'measure_switches: ' + e.message + '\n', e.refused ? 2 : 1));
  }
}
