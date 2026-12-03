#!/usr/bin/env node
// Live check of the public site in a headless browser (issue #413).
//
//   node tools/live_check.mjs --url https://versforms.pages.dev [--json-out FILE]
//                             [--chrome PATH] [--scratch DIR] [--ready-timeout MS] [--connect-timeout MS]
//
// Opens URL in headless Chromium, waits for the reader to be ready, and reports for every released piece (read from
// the site's own data/j.json, fetched by the page itself) whether its lines render, plus HTTP errors, failed
// requests, console errors and uncaught exceptions, the robots `noindex` tag, and whether the page title is exactly
// "versforms".
//
// Lines are compared by count and by the reader's line id (<page or version id>/<block>/<line>), which the reader
// reports through its read-only window.__jc.lines() hook (ids and flags, never text). An older engine without the
// hook is compared by the total number of line items it built. No line text is printed or written.
//
// The browser is --chrome PATH, else $CHROME_BIN, else /opt/pw-browsers/chromium, else the macOS Google Chrome (the
// verify_site.mjs rules, with the container's pre-installed Chromium added). Running as root adds --no-sandbox. When
// HTTPS_PROXY is set the browser is pointed at it (loopback addresses bypass it), so the check works behind an egress
// proxy; it never disables certificate checks.
//
// Exit status
//   0  the page loaded and every released piece's lines render; no HTTP or console errors; noindex present; title ok
//   1  the site was reached but something is missing or wrong (the report says what)
//   2  the site could not be reached (DNS, connection or proxy refusal: reported as such, not as a fault of the site),
//      or the check itself could not run (bad arguments, no browser)
//
// It only observes: it never writes to the site or to this repository (only to --json-out and the scratch folder).

import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CDP, withBrowser, writeThenExit } from "./cdp_client.mjs";
import silentBrowser from "./silent_browser.cjs";
const { silentChromeArgs } = silentBrowser;

export const EXPECTED_TITLE = "versforms";
export const EXIT = { OK: 0, MISSING: 1, UNREACHABLE: 2 };
const MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const CONTAINER_CHROMIUM = "/opt/pw-browsers/chromium";
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------------------------------------------------------------- pure helpers (unit-tested)

// Files the reader asks for and does without when they are absent (it catches the failure and carries on): the
// public build leaves them out on purpose (pools.json would name Reserve ids; the notes, dates and witnesses layers
// and read-progress are private-site features; redirects.json and translations.json are written only when there is
// something to put in them). A 404 for one of these is listed under optionalAbsent and does not fail the check; any
// other HTTP error does.
export const OPTIONAL_PATHS = ["/data/pools.json", "/data/redirects.json", "/data/translations.json",
  "/notes-layer.mjs", "/dates-layer.mjs", "/witnesses-layer.mjs", "/read-progress.mjs"];
export function isOptionalAbsent(url, status, base) {
  if (status !== 404) return false;
  try {
    const u = new URL(url), b = new URL(base);
    if (u.origin !== b.origin) return false;
    const root = b.pathname.replace(/[^/]*$/, "");
    return OPTIONAL_PATHS.some(p => u.pathname === root.replace(/\/$/, "") + p);
  } catch { return false; }
}

export function parseArgs(argv) {
  const known = new Set(["--url", "--json-out", "--chrome", "--scratch", "--ready-timeout", "--connect-timeout"]);
  const o = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "-h" || a === "--help") { o.help = true; continue; }
    if (!known.has(a)) throw new Error(`unknown argument: ${a}`);
    if (argv[i + 1] === undefined) throw new Error(`${a} needs a value`);
    o[a.slice(2).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = argv[++i];
  }
  if (!o.help) {
    if (!o.url) throw new Error("--url is required");
    let u;
    try { u = new URL(o.url); } catch { throw new Error(`--url is not a URL: ${o.url}`); }
    if (u.protocol !== "http:" && u.protocol !== "https:") throw new Error("--url must be http or https");
  }
  for (const k of ["readyTimeout", "connectTimeout"]) {
    if (o[k] === undefined) continue;
    const n = Number(o[k]);
    if (!Number.isFinite(n) || n <= 0) throw new Error(`--${k.replace(/[A-Z]/g, c => "-" + c.toLowerCase())} must be a positive number of ms`);
    o[k] = n;
  }
  return o;
}

export function chromePath({ flag, env = process.env, exists = p => fs.existsSync(p) } = {}) {
  if (flag) return flag;
  if (env.CHROME_BIN) return env.CHROME_BIN;
  if (exists(CONTAINER_CHROMIUM)) return CONTAINER_CHROMIUM;
  return MAC_CHROME;
}

// The proxy flags for the browser: HTTPS_PROXY (or https_proxy) when set, loopback always direct.
export function proxyArgs(env = process.env) {
  const p = env.HTTPS_PROXY || env.https_proxy;
  if (!p) return [];
  return [`--proxy-server=${p}`, "--proxy-bypass-list=<-loopback>;localhost;127.0.0.1;::1"];
}

// A proxy that refuses the host is a network refusal, not a fault of the site.
export function isProxyRefusal(errorText) { return /^net::ERR_(TUNNEL_CONNECTION_FAILED|PROXY_\w+|BLOCKED_BY_ADMINISTRATOR)$/.test(String(errorText || "")); }

// The lines each released piece should show, from the site's own data/j.json: every line of every block its versions
// name, keyed by the reader's line id (<page vid or id>/<block>/<line>). Text goes in, only ids come out.
export function expectedLines(data) {
  const pages = new Map((data.pages || []).map(p => [p.id, p]));
  return (data.pieces || []).map(pc => {
    const lines = [], problems = [], seen = new Set();
    for (const v of pc.V || []) {
      // a typeset or photo version has no source page; the reader lays its lines out on a derived page
      // "render-<version id>", one block, one line per entry (prepData in site/index.html); each has a box
      if (!(v.P || []).length && ["typeset", "photo"].includes(v.render)) {
        (v.lines || []).forEach((_, l) => {
          const id = `render-${v.id}/0/${l}`;
          if (!seen.has(id)) { seen.add(id); lines.push({ id, blank: false }); }
        });
        continue;
      }
    for (const [pid, blocks] of v.P || []) {
      const p = pages.get(pid);
      if (!p) { problems.push(`version ${v.id} names page ${pid}, which data/j.json does not hold`); continue; }
      for (const b of blocks === "all" ? (p.B || []).map((_, i) => i) : blocks) {
        const B = (p.B || [])[b];
        if (!B) { problems.push(`version ${v.id} names block ${pid}/${b}, which data/j.json does not hold`); continue; }
        const boxes = new Set((p.x || []).map(e => e[0] + "-" + e[1]));
        (B.L || []).forEach((t, l) => {
          const id = `${p.vid || p.id}/${b}/${l}`;
          if (seen.has(id)) return;
          seen.add(id);
          // likely blank: no scan box and no text, so the reader has nothing to draw (used only by the count fallback;
          // with the lines() hook the reader says itself)
          lines.push({ id, blank: !boxes.has(b + "-" + l) && !String(t ?? "").trim() });
        });
      }
    }
    }
    return { piece: pc.id, lines, problems };
  });
}

// Compares the expected lines with what the reader built. `rendered` is {pieceId: [{id, drawable, blank}]}: drawable
// when the reader built a scan crop or a typeset line for it; blank when the line has neither a scan box nor readable
// text, so there is nothing to draw (counted apart, not a failure).
export function comparePieces(expected, rendered) {
  return expected.map(e => {
    const got = new Map((rendered[e.piece] || []).map(r => [r.id, r]));
    const missing = [], notDrawable = [], blank = [];
    for (const l of e.lines) {
      const r = got.get(l.id);
      if (!r) missing.push(l.id);
      else if (r.drawable) continue;
      else if (r.blank) blank.push(l.id);
      else notDrawable.push(l.id);
    }
    const shown = e.lines.length - missing.length - notDrawable.length - blank.length;
    const ok = shown > 0 && !missing.length && !notDrawable.length && !e.problems.length;
    return { piece: e.piece, expected: e.lines.length, rendered: shown, blank: blank.length, ok, missing, notDrawable, problems: e.problems };
  });
}

// For an engine that keeps its line model private: only the total number of line items it built can be compared.
// The site carries released pieces only, so the total must equal the released lines that have something to draw
// (a scan box or text) exactly.
export function compareCounts(expected, built) {
  const drawableOf = e => e.lines.filter(l => !l.blank).length;
  const total = expected.reduce((n, e) => n + drawableOf(e), 0);
  const allOk = built === total;
  return {
    linesBuilt: built, linesExpected: total, unexpectedLines: built > total ? built - total : 0,
    pieces: expected.map(e => ({ piece: e.piece, expected: e.lines.length, rendered: allOk ? drawableOf(e) : null,
      blank: e.lines.length - drawableOf(e), countOnly: true,
      ok: allOk && drawableOf(e) > 0 && !e.problems.length, missing: [], notDrawable: [], problems: e.problems })),
  };
}

// The overall verdict from a finished observation (see the exit status above).
export function verdict(obs) {
  const findings = [];
  if (obs.unreachable) return { exit: EXIT.UNREACHABLE, findings: [obs.unreachable] };
  if (obs.documentStatus >= 400) findings.push(`the page answered HTTP ${obs.documentStatus}`);
  const released = (obs.pieces || []).length;
  if (!obs.ready && released) findings.push("the reader did not become ready within the time limit");
  if (released && !obs.model) findings.push("the reader's lines could not be read (no line model and no __jc.quad)");
  if (obs.linesBuilt != null && obs.linesBuilt !== obs.linesExpected) findings.push(`the reader built ${obs.linesBuilt} line items; the released pieces have ${obs.linesExpected} lines`);
  else if (obs.unexpectedLines) findings.push(`${obs.unexpectedLines} line(s) in the reader belong to no released piece`);
  if (obs.dataStatus !== 200) findings.push(`data/j.json answered ${obs.dataStatus ?? "nothing"}`);
  if (obs.title !== EXPECTED_TITLE) findings.push(`the page title does not match "${EXPECTED_TITLE}"; the report has the observed title`);
  if (!obs.noindex) findings.push("no robots noindex meta tag");
  for (const p of obs.pieces || []) if (!p.ok && !(p.countOnly && !p.problems.length)) findings.push(`${p.piece}: ${p.rendered} of ${p.expected} lines render` +
    (p.missing.length ? `; not in the reader: ${p.missing.length}` : "") +
    (p.notDrawable.length ? `; built but not drawable: ${p.notDrawable.length}` : "") + (p.problems.length ? `; ${p.problems.join("; ")}` : ""));
  if (obs.imagesFailed) findings.push(`${obs.imagesFailed} line image(s) failed to load in the reader`);
  if (obs.http?.length) findings.push(`${obs.http.length} HTTP error response(s)`);
  if (obs.failedRequests?.length) findings.push(`${obs.failedRequests.length} failed request(s)`);
  if (obs.console?.length) findings.push(`${obs.console.length} console error(s)`);
  if (obs.exceptions?.length) findings.push(`${obs.exceptions.length} uncaught exception(s)`);
  if (obs.logErrors?.length) findings.push(`${obs.logErrors.length} browser log error(s)`);
  return { exit: findings.length ? EXIT.MISSING : EXIT.OK, findings };
}

export function summary(report) {
  const out = [`live check: ${report.url}`, `  result: ${report.exit === 0 ? "PASS" : report.exit === 1 ? "FAIL" : "UNREACHABLE"} (exit ${report.exit})`];
  if (report.exit !== EXIT.UNREACHABLE) {
    out.push(`  title: ${JSON.stringify(report.title)}  noindex: ${report.noindex ? "yes" : "no"}  X-Robots-Tag: ${report.xRobotsTag ?? "none"}`);
    out.push(`  released pieces: ${(report.pieces || []).length}`);
    if (report.model === "count") out.push(`  no lines() hook in this engine; compared by total count (${report.linesBuilt} built, ${report.linesExpected} released)`);
    for (const p of report.pieces || []) out.push(`    ${p.ok ? "ok  " : "MISS"} ${p.piece}  ${p.rendered ?? "?"}/${p.expected} lines${p.blank ? ` (${p.blank} blank: no scan box, no text)` : ""}${p.countOnly ? " (count only)" : ""}`);
    if (report.optionalAbsent?.length) out.push(`  optional files absent (the reader does without them): ${report.optionalAbsent.map(e => new URL(e.url).pathname).join(" ")}`);
    for (const k of ["http", "failedRequests", "console", "exceptions", "logErrors"]) for (const e of report[k] || []) out.push(`  ${k}: ${typeof e === "string" ? e : JSON.stringify(e)}`);
  }
  for (const f of report.findings) out.push(`  - ${f}`);
  return out.join("\n") + "\n";
}

// ---------------------------------------------------------------- browser

async function launchChrome(chrome, scratch, url) {
  const profile = await fsp.mkdtemp(path.join(scratch, "profile-"));
  const host = new URL(url).hostname;
  const loopback = host === "localhost" || host === "127.0.0.1" || host === "[::1]";
  const args = silentChromeArgs(["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run",
    "--disable-extensions", "--disable-background-networking", "--disable-gpu", ...(loopback ? [] : proxyArgs()),
    ...(process.getuid && process.getuid() === 0 ? ["--no-sandbox"] : []), "about:blank"]);
  const proc = spawn(chrome, args, { stdio: ["ignore", "ignore", "pipe"] });
  let stderr = "", spawnError = null;
  proc.on("error", e => { spawnError = e; });
  proc.stderr.on("data", d => { stderr += d; });
  const portFile = path.join(profile, "DevToolsActivePort");
  const t0 = Date.now();
  while (Date.now() - t0 < 20000) {
    if (spawnError) throw new Error(`cannot start the browser ${chrome}: ${spawnError.message}`);
    try {
      const [port, wspath] = fs.readFileSync(portFile, "utf8").trim().split("\n");
      if (port && wspath) return { proc, wsUrl: `ws://127.0.0.1:${port}${wspath}`, profile };
    } catch {}
    const m = stderr.match(/DevTools listening on (ws:\/\/\S+)/);
    if (m) return { proc, wsUrl: m[1], profile };
    if (proc.exitCode !== null) throw new Error("the browser exited early: " + stderr.slice(0, 300));
    await sleep(100);
  }
  proc.kill();
  throw new Error("the browser did not publish a DevTools port");
}

// Runs in the page after the reader is ready. Returns the site's data file and the reader's own line model; the
// data file's text stays in memory in Node; only ids and counts are reported.
const PAGE_PROBE = `(async () => {
  let dataStatus = null, data = null;
  try { const r = await fetch("data/j.json", {cache: "no-store"}); dataStatus = r.status; if (r.ok) data = await r.json(); } catch (e) { dataStatus = String(e); }
  const reader = []; let model = null, built = null;
  const jc = window.__jc;
  if (jc && typeof jc.lines === "function") {
    model = "lines";
    for (const L of jc.lines()) if (L.piece) reader.push({piece: L.piece, id: L.id, drawable: !!L.drawable, blank: !L.box && !L.text});
  } else if (jc && typeof jc.quad === "function") {
    // an engine without the lines() hook: count the line items it built (scan "s<n>" or font "f<n>")
    model = "count"; built = 0;
    const has = k => { try { return !!jc.quad(k); } catch { return false; } };
    for (let i = 0, gap = 0; gap < 500 && i < 200000; i++) { if (has("s" + i) || has("f" + i)) { built++; gap = 0; } else gap++; }
  }
  let dead = null; try { if (jc && typeof jc.mem === "function") dead = jc.mem().dead ?? null; } catch {}
  return {dataStatus, data, model, built, reader, dead, ready: document.body.classList.contains("ready"), title: document.title,
    robots: [...document.querySelectorAll('meta[name="robots" i]')].map(m => m.getAttribute("content") || ""),
    drawn: window.__jc && window.__jc.stats ? window.__jc.stats.drawn : null};
})()`;

// The reader is ready when body.ready is set (its first frame drew with the line images loaded) and the scene settled.
// A site with no released pieces never draws a frame; the verdict does not require readiness then.
const READY_EXPR = `(() => { const j = window.__jc; if (!j) return false;
  if ("booted" in j && !j.booted) return false;
  return document.body.classList.contains("ready") && j.settled ? "ready" : false; })()`;

export async function observe(url, { chrome, scratch, readyTimeout = 60000, connectTimeout = CDP.DEFAULT_CONNECT_TIMEOUT_MS } = {}) {
  await fsp.mkdir(scratch, { recursive: true });
  const obs = { url, console: [], exceptions: [], logErrors: [], failedRequests: [], http: [], optionalAbsent: [], ignored: [] };
  let launched = null;
  try {
    await withBrowser({ connect: ws => CDP.connect(ws, { connectTimeoutMs: connectTimeout }), launch: async () => (launched = await launchChrome(chrome, scratch, url)) }, async cdp => {
      const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
      const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
      const S = (m, p) => cdp.send(m, p, sessionId);
      const reqUrl = new Map();
      let docRequest = null;
      cdp.on(m => {
        if (m.sessionId !== sessionId) return;
        const p = m.params;
        switch (m.method) {
          case "Runtime.consoleAPICalled": if (p.type === "error") obs.console.push(p.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 300)); break;
          case "Runtime.exceptionThrown": obs.exceptions.push((p.exceptionDetails.exception?.description || p.exceptionDetails.text || "").split("\n")[0].slice(0, 300)); break;
          case "Log.entryAdded": if (p.entry.level === "error") (/\/favicon\.ico$/.test(p.entry.url || "") || p.entry.source === "network" ? obs.ignored : obs.logErrors).push({ source: p.entry.source, text: p.entry.text.slice(0, 200), url: p.entry.url }); break;
          case "Network.requestWillBeSent": reqUrl.set(p.requestId, p.request.url); if (p.type === "Document" && !docRequest) docRequest = p.requestId; break;
          case "Network.loadingFailed": { const e = { url: reqUrl.get(p.requestId) || "?", error: p.errorText }; (p.canceled || /favicon\.ico$/.test(e.url) ? obs.ignored : obs.failedRequests).push(e); break; }
          case "Network.responseReceived":
            if (p.requestId === docRequest && p.type === "Document") {
              obs.documentStatus = p.response.status;
              const h = Object.fromEntries(Object.entries(p.response.headers || {}).map(([k, v]) => [k.toLowerCase(), v]));
              obs.xRobotsTag = h["x-robots-tag"] ?? null;
            }
            if (p.response.status >= 400) {
              const e = { url: p.response.url, status: p.response.status };
              (/\/favicon\.ico$/.test(e.url) ? obs.ignored : isOptionalAbsent(e.url, e.status, url) ? obs.optionalAbsent : obs.http).push(e);
            }
            break;
        }
      });
      for (const d of ["Runtime", "Log", "Network", "Page"]) await S(d + ".enable");
      await S("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
      const nav = await S("Page.navigate", { url });
      if (nav.errorText) {
        // a navigation error means no page from the site was loaded; only an HTTP error answer is the site's own fault
        if (/^net::ERR_HTTP_RESPONSE_CODE_FAILURE$/.test(nav.errorText)) obs.navigationError = nav.errorText;
        else {
          obs.unreachable = isProxyRefusal(nav.errorText) ? `the site could not be reached: the network refused the connection (${nav.errorText}); this is not a fault of the site`
            : `the site could not be reached (${nav.errorText})`;
          return;
        }
      }
      const ev = async expr => {
        const r = await S("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
        if (r.exceptionDetails) throw new Error("evaluate: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text).split("\n")[0]);
        return r.result.value;
      };
      const t0 = Date.now();
      obs.ready = false;
      while (Date.now() - t0 < readyTimeout) {
        let s = false;
        try { s = await ev(READY_EXPR); } catch {}
        if (s) { obs.ready = true; obs.readyState = s; break; }
        await sleep(200);
      }
      obs.readyMs = Date.now() - t0;
      await sleep(500); // late requests and console messages
      let probe;
      try { probe = await ev(PAGE_PROBE); } catch (e) { obs.probeError = e.message; probe = {}; }
      obs.title = probe.title ?? null;
      obs.noindex = (probe.robots || []).some(c => /\bnoindex\b/i.test(c));
      obs.drawn = probe.drawn ?? null;
      obs.imagesFailed = probe.dead ?? null; // images the reader gave up on (it fetches them in a worker the page session does not see)
      obs.dataStatus = probe.dataStatus ?? null;
      obs.model = probe.model ?? null;
      if (probe.data) {
        const expected = expectedLines(probe.data);
        if (probe.model === "lines") {
          const rendered = {};
          for (const r of probe.reader || []) (rendered[r.piece] ||= []).push({ id: r.id, drawable: r.drawable, blank: r.blank });
          obs.pieces = comparePieces(expected, rendered);
          const want = new Set(expected.flatMap(e => e.lines.map(l => l.id)));
          obs.unexpectedLines = (probe.reader || []).filter(r => !want.has(r.id)).length;
        } else if (probe.model === "count") {
          Object.assign(obs, compareCounts(expected, probe.built));
        } else obs.pieces = comparePieces(expected, {});
      } else obs.pieces = [];
    });
  } catch (e) {
    obs.unreachable = obs.unreachable || null;
    obs.error = `the check could not run: ${e.message}`;
  } finally {
    if (launched) await fsp.rm(launched.profile, { recursive: true, force: true }).catch(() => {});
  }
  return obs;
}

export async function run(o) {
  const chrome = chromePath({ flag: o.chrome });
  const scratch = path.resolve(o.scratch || process.env.LIVE_CHECK_SCRATCH || path.join(os.tmpdir(), "live-check"));
  const obs = await observe(o.url, { chrome, scratch, readyTimeout: o.readyTimeout, connectTimeout: o.connectTimeout });
  const v = obs.error ? { exit: EXIT.UNREACHABLE, findings: [obs.error] } : verdict(obs);
  if (obs.navigationError && v.exit !== EXIT.UNREACHABLE) {
    v.findings.unshift(`navigation failed: ${obs.navigationError}`);
    v.exit = EXIT.MISSING;
  }
  return { checkedAt: new Date().toISOString(), browser: chrome, ...obs, exit: v.exit, findings: v.findings };
}

async function main() {
  let o;
  try { o = parseArgs(process.argv.slice(2)); } catch (e) { return writeThenExit(process.stderr, `live_check: ${e.message}\n`, EXIT.UNREACHABLE); }
  if (o.help) return writeThenExit(process.stdout, fs.readFileSync(fileURLToPath(import.meta.url), "utf8").split("\n").slice(1, 27).map(l => l.replace(/^\/\/ ?/, "")).join("\n") + "\n", 0);
  const report = await run(o);
  if (o.jsonOut) await fsp.writeFile(o.jsonOut, JSON.stringify(report, null, 2) + "\n");
  writeThenExit(process.stdout, summary(report), report.exit);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main();
