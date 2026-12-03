#!/usr/bin/env node
// Reader load on a slow phone (JHW #274): serves site/ the way a CDN would
// (gzip for text, no caching), drives headless Chrome over the DevTools
// Protocol with the repo's own CDP client, and measures each scenario cold on a
// throttled mobile profile.
//
//   node tools/perf_reader.mjs [--json-out FILE] [--md-out FILE] [--runs N] [--chrome PATH]
//                              [--site DIR] [--page ID] [--dpr N] [--scenario NAME]...
//
// Profile ("slow phone"): 390x844 CSS px at device scale 3 with touch, CPU
// slowed 4x, network 150 ms round trip, 1.6 Mbit/s down, 750 kbit/s up (the
// figures Lighthouse uses for its mobile run). The browser cache is disabled.
// --dpr changes the device scale (for example 2, a common cheaper phone).
//
// Scenarios:
//   constellation  /            the opening canvas; readable = body.ready
//   page-scan      #read-<p>    one page's scan in the book; readable = the
//                               page's scan image decoded and on screen
//   page-words     #words-<p>   the page's transcription; readable = its lines
//                               in the document and the handwriting font loaded
//   page-study     #study-<p>   scan beside transcription; readable = the scan
//                               decoded and on screen and the font loaded
//
// Per scenario it reports: bytes over the wire until readable and in total
// (until the network has been quiet for 2 s), request count, the largest
// image (URL and bytes), time to first readable page, cumulative layout shift,
// whether text was painted before the handwriting font arrived, and every
// <img> in the document whose drawn size in device pixels exceeds its file's
// natural size (scans are never shown above true size).
//
// Node >= 22, no npm packages. It only observes; it never edits site/.

import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import zlib from "node:zlib";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CDP, withBrowser } from "./cdp_client.mjs";
import silentBrowser from "./silent_browser.cjs"; const { silentChromeArgs } = silentBrowser;

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..");

export const PROFILE = ({
  name: "slow phone",
  width: 390, height: 844, deviceScaleFactor: 3, mobile: true,
  cpuSlowdown: 4,
  latencyMs: 150, downKbps: 1600, upKbps: 750,
});

export const MIME = {
  ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".jpg": "image/jpeg", ".png": "image/png",
  ".webp": "image/webp", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8",
};
const COMPRESS = new Set([".html", ".json", ".js", ".mjs", ".css", ".svg", ".txt"]);

/** A static server over `root` that gzips text like a CDN and never lets the browser cache. */
export function makeServer(root) {
  const base = path.resolve(root) + path.sep;
  return http.createServer(async (req, res) => {
    const url = new URL(req.url, "http://x");
    let rel; try { rel = decodeURIComponent(url.pathname === "/" ? "/index.html" : url.pathname); } catch { res.writeHead(400); res.end(); return; }
    const file = path.normalize(path.join(base, rel));
    if (!file.startsWith(base)) { res.writeHead(403); res.end(); return; }
    let body; try { body = await fsp.readFile(file); } catch { res.writeHead(404); res.end(); return; }
    const ext = path.extname(file).toLowerCase();
    const headers = { "content-type": MIME[ext] || "application/octet-stream", "cache-control": "no-store" };
    if (COMPRESS.has(ext) && /\bgzip\b/.test(req.headers["accept-encoding"] || "")) { body = zlib.gzipSync(body, { level: 9 }); headers["content-encoding"] = "gzip"; }
    headers["content-length"] = body.length;
    res.writeHead(200, headers); res.end(req.method === "HEAD" ? undefined : body);
  });
}

export function chromeBin(flag) {
  if (flag) return flag;
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  // The headless shell the browser tests use (Playwright's download), as tests/reader-phone-viewports.test.mjs finds it.
  for (const base of [path.join(os.homedir(), ".cache", "ms-playwright"), "/opt/pw-browsers"]) {
    try {
      const hits = fs.readdirSync(base).filter(d => d.startsWith("chromium_headless_shell-")).sort();
      if (hits.length) return path.join(base, hits[hits.length - 1], "chrome-headless-shell-linux64", "chrome-headless-shell");
    } catch {}
  }
  return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
}

// The handwriting font: "Etceter4 Diary" in site/, renamed "ajp-scribbles" by a public build.
const FONT_RE = "/Etceter4|ajp-scribbles/";

// Installed before any page script: layout shifts, LCP, and the moment the
// handwriting font finished loading (relative to navigation start).
const OBSERVE = `(() => {
  const P = window.__perf = {cls: 0, shifts: [], lcp: 0, fcp: null, fontAt: null};
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) if (e.name === "first-contentful-paint") P.fcp = e.startTime; }).observe({type: "paint", buffered: true}); } catch {}
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) { P.cls += e.value; P.shifts.push(+e.value.toFixed(4)); } }).observe({type: "layout-shift", buffered: true}); } catch {}
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) P.lcp = e.startTime; }).observe({type: "largest-contentful-paint", buffered: true}); } catch {}
  try { document.fonts.addEventListener("loadingdone", () => { for (const f of document.fonts) if (${FONT_RE}.test(f.family) && f.status === "loaded" && P.fontAt === null) P.fontAt = performance.now(); }); } catch {}
})();`;

// Every <img> drawn bigger (in device pixels) than its file: a scan shown
// above true size. An image chosen from srcset reports a density-adjusted
// naturalWidth, so each file's own pixel size is read from a fresh Image.
const UPSCALED = `(async () => { const d = devicePixelRatio, out = [];
  for (const im of document.images) { if (!im.complete || !im.naturalWidth) continue; const r = im.getBoundingClientRect(); if (r.width < 1) continue;
    const src = im.currentSrc || im.src, file = new Image(); file.src = src; try { await file.decode(); } catch { continue; }
    const w = r.width * d, h = r.height * d;
    if (w > file.naturalWidth * 1.01 && h > file.naturalHeight * 1.01) out.push({src: new URL(src).pathname, drawn: [Math.round(w), Math.round(h)], natural: [file.naturalWidth, file.naturalHeight]}); }
  return out; })()`;

export function scenarios(pageId) {
  // By the page's own box, not its file name: a public build serves scans as img/w/<hash>.webp (#29).
  const img = `document.querySelector('#bstage .view .leaf[data-pid="${pageId}"] img')`;
  const onScreen = `(im => !!im && im.complete && im.naturalWidth > 0 && (r => r.width > 0 && r.bottom > 0 && r.top < innerHeight)(im.getBoundingClientRect()))(${img})`;
  const font = `[...document.fonts].some(f => ${FONT_RE}.test(f.family) && f.status === "loaded")`;
  const words = `!!document.querySelector('#bstage .view .sheet[data-pid="${pageId}"] .wl')`;
  return [
    { name: "constellation", hash: "", readable: `document.body.classList.contains('ready')` },
    { name: "page-scan", hash: `#read-${pageId}`, readable: onScreen },
    { name: "page-words", hash: `#words-${pageId}`, readable: `${words} && ${font}` },
    { name: "page-study", hash: `#study-${pageId}`, readable: `${onScreen} && ${font}` },
  ];
}

const sleep = ms => new Promise(r => setTimeout(r, ms));

/** Requests that failed: network failures and HTTP errors alike (a 404 completes as a response, so its
 *  status decides; #391). The browser's own /favicon.ico probe is not a request the page makes and comes
 *  and goes between runs, so it is left out. records: [{url, type, status?, failed?}] -> [{path, error}]. */
export function failures(records) {
  return records
    .filter(r => (r.failed || r.status >= 400) && !(new URL(r.url).pathname === "/favicon.ico" && r.type === "Other"))
    .map(r => ({ path: new URL(r.url).pathname, error: r.failed || `HTTP ${r.status}` }));
}

/** Wire bytes of one request so far, from its Network events. responseReceived carries the bytes received
 *  with the headers (kept even when no body chunk follows, as for a request still open or failed later);
 *  each dataReceived adds its own chunk's encoded length (a decoded dataLength would overstate the wire);
 *  loadingFinished replaces the count with the request's final total, headers included, so nothing is
 *  counted twice. */
export function netBytes(r, method, p) {
  if (r.done) return r;
  if (method === "Network.responseReceived") r.bytes = Math.max(r.bytes, p.response?.encodedDataLength || 0);
  else if (method === "Network.dataReceived") r.bytes += p.encodedDataLength || 0;
  else if (method === "Network.loadingFinished") r.bytes = p.encodedDataLength;
  return r;
}

/** Wire bytes from one snapshot of the requests: the total received (finished, failed part-way, or still
 *  open) and the same total split by resource kind, so the kinds always add up to bytesTotal. */
export function kindOf(r) {
  let p = ""; try { p = new URL(r.url).pathname; } catch { p = r.url || ""; }
  return r.mime?.startsWith("image/") || /\.(jpe?g|png|webp)$/.test(p) ? "image" : /font/.test(r.mime || "") ? "font" : /json/.test(r.mime || "") ? "data" : /html/.test(r.mime || "") ? "document" : /javascript/.test(r.mime || "") ? "script" : "other";
}
export function byteBreakdown(reqs) {
  const byKind = {}; let received = 0;
  for (const r of reqs) { if (!r.bytes) continue; received += r.bytes; const k = kindOf(r); byKind[k] = (byKind[k] || 0) + r.bytes; }
  return { received, byKind };
}

async function runScenario(cdp, base, sc, { timeoutMs = 90000, quietMs = 2000 } = {}) {
  const { browserContextId } = await cdp.send("Target.createBrowserContext", { disposeOnDetach: true });
  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
  const send = (m, p = {}) => cdp.send(m, p, sessionId);
  const reqs = new Map(); let inflight = 0, lastNet = Date.now();
  const errors = [], sessions = new Set([sessionId]);
  const throttle = sid => Promise.all([
    cdp.send("Network.enable", {}, sid), cdp.send("Network.setCacheDisabled", { cacheDisabled: true }, sid),
    cdp.send("Network.emulateNetworkConditions", { offline: false, latency: PROFILE.latencyMs, downloadThroughput: PROFILE.downKbps * 1000 / 8, uploadThroughput: PROFILE.upKbps * 1000 / 8 }, sid),
  ]);
  // The reader decodes scans in a dedicated worker: its fetches travel on the
  // worker's own session, so each worker is attached paused, throttled the same
  // way, and counted with the page.
  const attachWorker = async p => {
    const sid = p.sessionId; sessions.add(sid);
    try { await throttle(sid); } catch {}
    try { await cdp.send("Target.setAutoAttach", { autoAttach: true, waitForDebuggerOnStart: true, flatten: true }, sid); } catch {}
    try { await cdp.send("Runtime.runIfWaitingForDebugger", {}, sid); } catch {}
  };
  const onEvent = m => {
    if (!sessions.has(m.sessionId)) return;
    const p = m.params || {}, key = m.sessionId + ":" + p.requestId;
    if (m.method === "Target.attachedToTarget") { attachWorker(p); return; }
    if (m.method === "Network.requestWillBeSent" && /^(blob|data):/.test(p.request.url)) return; // made in the page, never on the network, and never reported finished
    if (m.method === "Network.requestWillBeSent" && !reqs.has(key)) { reqs.set(key, { url: p.request.url, type: p.type, bytes: 0, done: false }); inflight++; lastNet = Date.now(); }
    else if (m.method === "Network.responseReceived") { const r = reqs.get(key); if (r) { r.type = p.type || r.type; r.status = p.response.status; r.mime = p.response.mimeType; netBytes(r, m.method, p); } }
    else if (m.method === "Network.dataReceived") { const r = reqs.get(key); if (r) netBytes(r, m.method, p); }
    else if (m.method === "Network.loadingFinished") { const r = reqs.get(key); if (r && !r.done) { netBytes(r, m.method, p); r.done = true; r.at = Date.now(); inflight--; lastNet = Date.now(); } }
    else if (m.method === "Network.loadingFailed") { const r = reqs.get(key); if (r && !r.done) { r.done = true; r.failed = p.errorText; inflight--; lastNet = Date.now(); } }
    else if (m.method === "Runtime.exceptionThrown") errors.push(p.exceptionDetails?.exception?.description || "exception");
  };
  cdp.on(onEvent);
  try {
    await send("Page.enable"); await send("Runtime.enable"); await throttle(sessionId);
    await send("Target.setAutoAttach", { autoAttach: true, waitForDebuggerOnStart: true, flatten: true });
    await send("Emulation.setDeviceMetricsOverride", { width: PROFILE.width, height: PROFILE.height, deviceScaleFactor: PROFILE.deviceScaleFactor, mobile: PROFILE.mobile });
    await send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
    await send("Emulation.setCPUThrottlingRate", { rate: PROFILE.cpuSlowdown });
    await send("Page.addScriptToEvaluateOnNewDocument", { source: OBSERVE });
    const ev = async expression => {
      const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
      return r.exceptionDetails ? undefined : r.result.value;
    };
    const t0 = Date.now();
    await send("Page.navigate", { url: base + sc.hash });
    let readableAt = null, readableBytes = null;
    while (Date.now() - t0 < timeoutMs) {
      if (await ev(`(() => { try { return !!(${sc.readable}); } catch { return false; } })()`)) {
        readableAt = await ev("performance.now()");
        readableBytes = byteBreakdown([...reqs.values()]).received;
        break;
      }
      await sleep(25);
    }
    while (Date.now() - t0 < timeoutMs && !(inflight <= 0 && Date.now() - lastNet >= quietMs)) await sleep(100);
    const perf = await ev("window.__perf") || {};
    const done = [...reqs.values()].filter(r => r.done && !r.failed); // before UPSCALED, whose fresh Images fetch again
    // every byte received, as bytesToReadable counts them: partial transfers of failed requests and of
    // requests still open at the timeout too (failed ones stay listed under `failed`); byKind splits the same total
    const { received, byKind } = byteBreakdown([...reqs.values()]);
    const upscaled = await ev(UPSCALED) || [];
    const fontDisplay = await ev(`(() => { for (const f of document.fonts) if (${FONT_RE}.test(f.family)) return f.display; return null; })()`);
    const images = done.filter(r => r.mime?.startsWith("image/") || /\.(jpe?g|png|webp)(\?|$)/.test(r.url));
    const largest = images.reduce((a, r) => (!a || r.bytes > a.bytes ? r : a), null);
    return {
      scenario: sc.name, hash: sc.hash,
      readableMs: readableAt === null ? null : Math.round(readableAt),
      bytesToReadable: readableBytes, bytesTotal: received, requests: done.length, byKind,
      largestImage: largest ? { path: new URL(largest.url).pathname, bytes: largest.bytes } : null,
      images: images.map(r => ({ path: new URL(r.url).pathname, bytes: r.bytes })).sort((a, b) => b.bytes - a.bytes),
      firstPaintMs: perf.fcp === null || perf.fcp === undefined ? null : Math.round(perf.fcp), cls: +(perf.cls || 0).toFixed(4), lcpMs: Math.round(perf.lcp || 0), fontLoadedMs: perf.fontAt === null || perf.fontAt === undefined ? null : Math.round(perf.fontAt), fontDisplay,
      upscaled, errors,
      failed: failures([...reqs.values()]),
    };
  } finally {
    const at = cdp.handlers ? cdp.handlers.indexOf(onEvent) : -1; if (at >= 0) cdp.handlers.splice(at, 1);
    try { await cdp.send("Target.closeTarget", { targetId }); } catch {}
    try { await cdp.send("Target.disposeBrowserContext", { browserContextId }); } catch {}
  }
}

const median = xs => { const s = xs.filter(x => x !== null).sort((a, b) => a - b); return s.length ? s[Math.floor((s.length - 1) / 2)] : null; };

export function summarize(runs) {
  const out = {};
  for (const name of [...new Set(runs.map(r => r.scenario))]) {
    const R = runs.filter(r => r.scenario === name), last = R[R.length - 1];
    out[name] = { runs: R.length, firstPaintMs: median(R.map(r => r.firstPaintMs)), readableMs: median(R.map(r => r.readableMs)), bytesToReadable: median(R.map(r => r.bytesToReadable)), bytesTotal: median(R.map(r => r.bytesTotal)),
      requests: last.requests, largestImage: last.largestImage, cls: Math.max(...R.map(r => r.cls)), fontDisplay: last.fontDisplay, fontLoadedMs: median(R.map(r => r.fontLoadedMs)),
      byKind: last.byKind, upscaled: last.upscaled, errors: [...new Set(R.flatMap(r => r.errors))], failed: last.failed };
  }
  return out;
}

const kb = n => n === null || n === undefined ? "—" : (n / 1024).toFixed(0) + " KB";
export function markdown(summary) {
  const L = [`Profile: ${PROFILE.width}x${PROFILE.height} @${PROFILE.deviceScaleFactor}x touch, CPU ${PROFILE.cpuSlowdown}x slower, ${PROFILE.latencyMs} ms RTT, ${PROFILE.downKbps} kbit/s down, ${PROFILE.upKbps} kbit/s up, cache disabled.`, "",
    "| Scenario | First paint | Readable | Bytes to readable | Bytes total | Requests | Largest image | CLS | Font display | Upscaled imgs |", "|---|---|---|---|---|---|---|---|---|---|"];
  for (const [name, s] of Object.entries(summary))
    L.push(`| ${name} | ${s.firstPaintMs === null || s.firstPaintMs === undefined ? "never" : (s.firstPaintMs / 1000).toFixed(2) + " s"} | ${s.readableMs === null ? "never" : (s.readableMs / 1000).toFixed(2) + " s"} | ${kb(s.bytesToReadable)} | ${kb(s.bytesTotal)} | ${s.requests} | ${s.largestImage ? `${s.largestImage.path} (${kb(s.largestImage.bytes)})` : "—"} | ${s.cls} | ${s.fontDisplay || "—"} | ${s.upscaled.length} |`);
  return L.join("\n") + "\n";
}

/** Measure one site directory: every scenario, `runs` times, cold, in one headless Chrome.
 *  -> {page, summary, runs}. `scenarioNames` limits the scenarios (default: all). */
export async function measureSite({ site, pageId, scenarioNames = [], runs = 1, chrome, log = () => {} }) {
  site = path.resolve(site);
  const data = JSON.parse(await fsp.readFile(path.join(site, "data", "j.json"), "utf8"));
  pageId = pageId || data.pages.find(p => !p.derivedRender && p.id.startsWith("diary"))?.id || data.pages[0].id;
  const list = scenarios(pageId).filter(s => !scenarioNames.length || scenarioNames.includes(s.name));
  const server = makeServer(site);
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const profileDir = await fsp.mkdtemp(path.join(os.tmpdir(), "perf-reader-"));
  const out = [];
  try {
    await withBrowser({ connect: CDP.connect, launch: async () => {
      const port = 9300 + Math.floor(Math.random() * 600);
      const proc = spawn(chromeBin(chrome), silentChromeArgs(["--headless=new", "--no-sandbox", `--remote-debugging-port=${port}`, `--user-data-dir=${profileDir}`, "--no-first-run", "--disable-gpu", "about:blank"]), { stdio: "ignore" });
      for (let i = 0; i < 100; i++) {
        try { const j = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); return { proc, wsUrl: j.webSocketDebuggerUrl }; }
        catch { await sleep(100); }
      }
      proc.kill(); throw new Error("Chrome did not start");
    } }, async cdp => {
      for (let i = 0; i < runs; i++) for (const sc of list) { const r = await runScenario(cdp, base, sc); out.push(r); log(`${sc.name} run ${i + 1}: ${r.readableMs} ms, ${kb(r.bytesTotal)}`); }
    });
  } finally { server.close(); await fsp.rm(profileDir, { recursive: true, force: true }); }
  return { page: pageId, summary: summarize(out), runs: out };
}

async function main() {
  const argv = process.argv.slice(2);
  const opt = (n, d) => { const i = argv.indexOf(n); return i >= 0 && argv[i + 1] !== undefined ? argv[i + 1] : d; };
  const many = n => argv.flatMap((a, i) => a === n && argv[i + 1] ? [argv[i + 1]] : []);
  if (opt("--dpr")) PROFILE.deviceScaleFactor = Number(opt("--dpr"));
  const { page, summary, runs } = await measureSite({
    site: opt("--site", path.join(REPO, "site")), pageId: opt("--page"), scenarioNames: many("--scenario"),
    runs: Math.max(1, Number(opt("--runs", "1"))), chrome: opt("--chrome"), log: m => process.stderr.write(m + "\n"),
  });
  const report = { profile: PROFILE, page, summary, runs };
  if (opt("--json-out")) await fsp.writeFile(opt("--json-out"), JSON.stringify(report, null, 2) + "\n");
  if (opt("--md-out")) await fsp.writeFile(opt("--md-out"), markdown(summary));
  process.stdout.write(markdown(summary));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main().catch(e => { console.error(e); process.exit(1); });
