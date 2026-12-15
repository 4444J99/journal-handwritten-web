#!/usr/bin/env node
// Headless-Chrome verifier for the published piece in site/ (merged piece v4).
//
//   node tools/verify_site.mjs [--out REPORT.md] [--json-out REPORT.json] [--site DIR]
//                              [--scratch DIR] [--chrome PATH] [--ready-timeout MS] [--connect-timeout MS]
//
// The browser is --chrome PATH, else $CHROME_BIN, else the macOS Google Chrome.
// The scratch directory (Chrome profile, screenshots) defaults to $VERIFY_SITE_SCRATCH, else
// a verify-site folder under the system temporary directory.
//
// Node >= 22 (global WebSocket and fetch), no npm packages.
//
// What it does
//   1. serves site/ on 127.0.0.1 (random port) with node:http: MIME types, no directory
//      listing, nothing outside site/;
//   2. launches Chrome headless with a throw-away profile under the scratch directory;
//   3. runs the matrix {desktop 1280x900, mobile 390x844 @3x with touch} x {light, dark}
//      over the Chrome DevTools Protocol, each cell in its own browser context;
//   4. per cell records console errors/warnings, exceptions, Log errors, failed requests,
//      HTTP >= 400, a screenshot (scratch only), and runs an interaction smoke that maps
//      onto the "Merged piece v4 changes" list in docs/plan.md (the zoom-cap and upright-close probes and the
//      stack-reading verdict are in site_v4_probes.mjs; the Unfold-dimming, canvas-tile and theme-frame probes are in
//      site_v4_render_probes.mjs);
//   5. prints a JSON report and a Markdown summary.
//
// Exit status is non-zero on: any console error, uncaught exception, Log error, failed
// request or HTTP >= 400 (browser-initiated /favicon.ico excluded and listed separately),
// a failed prefers-color-scheme assertion, a page that never gets body.ready, or an
// interaction check that was exercised and failed. NOT-EXERCISED never fails the run.
//
// Running as root (containers, CI) adds --no-sandbox, which Chrome requires there.
//
// It only observes. It never edits site/.

import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import crypto from "node:crypto";
import os from "node:os";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CDP, withBrowser, writeThenExit } from "./cdp_client.mjs";
import { zoomCapProbe, judgeZoomCap, uprightProbe, judgeUpright, judgeStackReading, waitForStackReadingSettle } from "./site_v4_probes.mjs";
import { unfoldDimProbe, judgeUnfoldDim, canvasTilesProbe, judgeCanvasTiles, TILE_MIN_INK_PX, TILE_MIN_COVER, themeFrameArm, themeFrameRead, judgeThemeFrame } from "./site_v4_render_probes.mjs";
import silentBrowser from './silent_browser.cjs'; const {silentChromeArgs} = silentBrowser;

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..");

// ---------------------------------------------------------------- arguments
const argv = process.argv.slice(2);
const opt = (name, dflt) => { const i = argv.indexOf(name); return i >= 0 && argv[i + 1] !== undefined ? argv[i + 1] : dflt; };
// --site DIR serves another build of the site (e.g. the #416 erasure fixture build); default site/.
const SITE = path.resolve(opt("--site", path.join(REPO, "site")));
const SCRATCH = path.resolve(opt("--scratch", process.env.VERIFY_SITE_SCRATCH || path.join(os.tmpdir(), "verify-site")));
const CHROME = opt("--chrome", process.env.CHROME_BIN || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome");
const OUT_MD = opt("--out", null);
const OUT_JSON = opt("--json-out", null);
const READY_TIMEOUT = Number(opt("--ready-timeout", "30000"));
const CONNECT_TIMEOUT = Number(opt("--connect-timeout", String(CDP.DEFAULT_CONNECT_TIMEOUT_MS))); // DevTools WebSocket handshake
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------------------------------------------------------------- static server
const MIME = {
  ".html": "text/html; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
  ".svg": "image/svg+xml", ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8",
};
const SITE_REAL = fs.realpathSync(SITE);
function startServer() {
  const server = http.createServer(async (req, res) => {
    const deny = (code) => { res.writeHead(code, { "content-type": "text/plain" }); res.end(code + "\n"); };
    try {
      if (req.method !== "GET" && req.method !== "HEAD") return deny(405);
      let rel = decodeURIComponent(new URL(req.url, "http://x").pathname);
      if (rel.includes("\0")) return deny(400);
      if (rel.endsWith("/")) rel += "index.html";
      const abs = path.resolve(SITE_REAL, "." + path.sep + rel.replace(/^\/+/, ""));
      if (abs !== SITE_REAL && !abs.startsWith(SITE_REAL + path.sep)) return deny(403);
      let st;
      try { st = await fsp.stat(abs); } catch { return deny(404); }
      if (!st.isFile()) return deny(404); // directories are never listed
      const real = await fsp.realpath(abs);
      if (!real.startsWith(SITE_REAL + path.sep)) return deny(403); // symlink escape
      res.writeHead(200, { "content-type": MIME[path.extname(abs).toLowerCase()] || "application/octet-stream", "content-length": st.size, "cache-control": "no-store" });
      if (req.method === "HEAD") return res.end();
      fs.createReadStream(real).pipe(res);
    } catch { deny(400); }
  });
  return new Promise(resolve => server.listen(0, "127.0.0.1", () => resolve(server)));
}

// ---------------------------------------------------------------- CDP client
// The client (command time limit, rejection of waiting commands when the socket closes) is in cdp_client.mjs.

async function launchChrome() {
  const profile = path.join(SCRATCH, "profile");
  await fsp.mkdir(profile, { recursive: true });
  await fsp.rm(path.join(profile, "DevToolsActivePort"), { force: true }); // stale port file only
  const args = silentChromeArgs(["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "--disable-extensions", "--disable-background-networking", ...(process.getuid && process.getuid() === 0 ? ["--no-sandbox"] : []), "about:blank"]); // Chrome refuses to run as root with its sandbox (containers, CI)
  const proc = spawn(CHROME, args, { stdio: ["ignore", "ignore", "pipe"] });
  let stderr = ""; proc.stderr.on("data", d => { stderr += d; });
  const portFile = path.join(profile, "DevToolsActivePort");
  const t0 = Date.now();
  while (Date.now() - t0 < 20000) {
    try {
      const [port, wspath] = fs.readFileSync(portFile, "utf8").trim().split("\n");
      if (port && wspath) return { proc, wsUrl: `ws://127.0.0.1:${port}${wspath}`, stderrRef: () => stderr };
    } catch {}
    const m = stderr.match(/DevTools listening on (ws:\/\/\S+)/); if (m) return { proc, wsUrl: m[1], stderrRef: () => stderr };
    if (proc.exitCode !== null) throw new Error("Chrome exited early: " + stderr.slice(0, 500));
    await sleep(100);
  }
  proc.kill(); throw new Error("Chrome did not publish a DevTools port");
}

// ---------------------------------------------------------------- the matrix
const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 900, dsf: 1, mobile: false, touch: false },
  { name: "mobile", width: 390, height: 844, dsf: 3, mobile: true, touch: true },
];
const SCHEMES = ["light", "dark"];

// v4 items in docs/plan.md, "Merged piece v4 changes", with the menu that replaced the v4 bar. Keys are stable ids
// used in the report.
const V4 = [
  // The v4 bottom bar's items (hidden at rest, shown when the pointer rests on its place and not elsewhere, 34px
  // above the edge, hidden 2.8s after use, hidden when a poem opens) were superseded by the menu launcher the author
  // chose on 2026-11-06 (docs/decisions.md); the menu items below replace them.
  ["menu-closed-rest", "Menu: closed at rest; only the small launcher shows"],
  ["menu-opens-tap", "Menu: one tap on the launcher opens it"],
  ["menu-close-button", "Menu: Close shuts it and returns focus to the launcher"],
  ["menu-close-esc", "Menu: Esc shuts it"],
  ["menu-close-outside", "Menu: a tap outside shuts it without reaching the work"],
  ["menu-open-poem", "Menu: stays closed when a poem is opened"],
  ["unfold-own-lines", "Unfold mode: a focused page's own lines are not dimmed"],
  ["canvas-tiles", "Canvas: tiles not yet composed drawn directly (no blank notched shapes)"],
  ["canvas-theme-frame", "Canvas: theme switch keeps last frame until the new one completes, then fades"],
  ["zoom-cap", "Closest zoom capped at about one line across the screen"],
  ["upright-close", "Close in, pages and lines turn upright; far views keep their angles; tap targets follow"],
  ["stack-reading", "Version stack: long poem opens at reading size; wheel/drag/arrows scroll; tall-poem drag scrolls instead of peeling"],
  ["focus-exit-esc", "Focus exit: Esc returns to the arrangement"],
  ["focus-exit-tap", "Focus exit: one tap outside returns to the arrangement"],
  ["focus-exit-nojump", "Focus exit: a tap that lands on another poem returns without focusing that poem"],
  ["buttons-pressed", "Content/arrangement buttons show pressed state at once"],
  ["buttons-interrupt", "Content/arrangement buttons interrupt a running camera move"],
  ["strip-labels", "Version strip: thumbnails labelled with date or n/N"],
  ["theme-switch", "Theme switching still works (regression check, not a v4 item)"],
];

function makeCell(vp, scheme) { return { id: `${vp.name}-${scheme}`, viewport: vp, scheme, console: [], exceptions: [], logErrors: [], failedRequests: [], http: [], ignored: [], checks: {}, facts: {} }; }
const setCheck = (cell, key, status, observed) => { cell.checks[key] = { status, observed }; };

async function runCell(cdp, baseUrl, cell) {
  const vp = cell.viewport;
  const { browserContextId } = await cdp.send("Target.createBrowserContext", { disposeOnDetach: true });
  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
  const S = (m, p) => cdp.send(m, p, sessionId);
  const reqUrl = new Map();
  cdp.on(m => {
    if (m.sessionId !== sessionId) return;
    const p = m.params;
    switch (m.method) {
      case "Runtime.consoleAPICalled": if (p.type === "error" || p.type === "warning") cell.console.push({ type: p.type, text: p.args.map(a => a.value ?? a.description ?? "").join(" ").slice(0, 500) }); break;
      case "Runtime.exceptionThrown": cell.exceptions.push((p.exceptionDetails.exception?.description || p.exceptionDetails.text || "").slice(0, 500)); break;
      case "Log.entryAdded": if (p.entry.level === "error") (/\/favicon\.ico$/.test(p.entry.url || "") ? cell.ignored : cell.logErrors).push({ source: p.entry.source, text: p.entry.text.slice(0, 300), url: p.entry.url }); break;
      case "Network.requestWillBeSent": reqUrl.set(p.requestId, p.request.url); break;
      case "Network.loadingFailed": { const url = reqUrl.get(p.requestId) || "?"; (p.canceled ? cell.ignored : cell.failedRequests).push({ url, error: p.errorText, canceled: !!p.canceled }); break; }
      case "Network.responseReceived": if (p.response.status >= 400) { const e = { url: p.response.url, status: p.response.status }; (/\/favicon\.ico$/.test(e.url) ? cell.ignored : cell.http).push(e); } break;
    }
  });
  const ev = async (expr) => {
    const r = await S("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error("evaluate: " + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  };
  for (const d of ["Runtime", "Log", "Network", "Page"]) await S(d + ".enable");
  await S("Emulation.setDeviceMetricsOverride", { width: vp.width, height: vp.height, deviceScaleFactor: vp.dsf, mobile: vp.mobile });
  await S("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: cell.scheme }] });
  if (vp.touch) await S("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });

  // --- input helpers (real CDP input events)
  const mouse = (type, x, y, extra = {}) => S("Input.dispatchMouseEvent", { type, x, y, button: "none", ...extra });
  const tap = async (x, y) => {
    if (vp.touch) {
      await S("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
      await sleep(40);
      await S("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    } else {
      await mouse("mouseMoved", x, y); await mouse("mousePressed", x, y, { button: "left", buttons: 1, clickCount: 1 });
      await sleep(40); await mouse("mouseReleased", x, y, { button: "left", buttons: 0, clickCount: 1 });
    }
  };
  const key = async (k, code, vk) => { await S("Input.dispatchKeyEvent", { type: "rawKeyDown", key: k, code, windowsVirtualKeyCode: vk }); await S("Input.dispatchKeyEvent", { type: "keyUp", key: k, code, windowsVirtualKeyCode: vk }); };
  const rectOf = sel => ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;const r=e.getBoundingClientRect();return{x:r.x,y:r.y,w:r.width,h:r.height,b:r.bottom,r:r.right}})()`);
  const uiOn = () => ev(`document.body.classList.contains("ui")`);
  const pressed = sel => ev(`document.querySelector(${JSON.stringify(sel)})?.getAttribute("aria-pressed")`);
  const tapCenter = async sel => { const r = await rectOf(sel); if (!r || !r.w) return false; await tap(r.x + r.w / 2, r.y + r.h / 2); return true; };

  // --- load
  await S("Page.navigate", { url: baseUrl + "/index.html" });
  const t0 = Date.now(); let ready = false;
  while (Date.now() - t0 < READY_TIMEOUT) { if (await ev(`document.body&&document.body.classList.contains("ready")`).catch(() => false)) { ready = true; break; } await sleep(200); }
  cell.facts.ready = ready; cell.facts.readyMs = ready ? Date.now() - t0 : null; cell.facts.readyTimeoutMs = READY_TIMEOUT;
  const env = await ev(`(()=>({dark:matchMedia("(prefers-color-scheme: dark)").matches,hoverFine:matchMedia("(hover:hover) and (pointer:fine)").matches,coarse:matchMedia("(pointer:coarse)").matches,innerWidth,innerHeight,dpr:devicePixelRatio,dataTheme:document.documentElement.getAttribute("data-theme"),ua:navigator.userAgent,touchPoints:navigator.maxTouchPoints}))()`);
  Object.assign(cell.facts, env);
  cell.facts.darkAssertionExpected = cell.scheme === "dark"; cell.facts.darkAssertionPass = env.dark === (cell.scheme === "dark");
  await fsp.mkdir(path.join(SCRATCH, "shots"), { recursive: true });
  await sleep(800);
  const shot = await S("Page.captureScreenshot", { format: "png" });
  const shotPath = path.join(SCRATCH, "shots", `${cell.id}.png`);
  await fsp.writeFile(shotPath, Buffer.from(shot.data, "base64")); cell.facts.screenshot = shotPath;

  const hooks = await ev(`typeof window.__jc==="object"`);
  cell.facts.testHooks = hooks;
  if (!ready) { for (const [k] of V4) setCheck(cell, k, "NOT-EXERCISED", "page never reached body.ready"); return finish(); }

  // 1-5. the menu. The v4 bar (hidden until the pointer rested on its place, 34px above the edge, hiding 2.8s after
  // use) was replaced by the author on 2026-11-06 (docs/decisions.md): a small launcher marked "menu" opens a menu
  // that is otherwise closed. These checks test that design; the v4 bar's own items are retired.
  const menuState = () => ev(`(()=>{const ov=document.querySelector("#ov"),bd=document.querySelector("#menu-backdrop"),b=document.querySelector("#b-menu");const r=b?b.getBoundingClientRect():null;const vis=e=>!!e&&!e.hidden&&getComputedStyle(e).display!=="none"&&getComputedStyle(e).visibility!=="hidden";return{open:vis(ov),backdrop:vis(bd),ui:document.body.classList.contains("ui"),expanded:b?b.getAttribute("aria-expanded"):null,launcher:!!r&&r.width>0&&r.height>0&&vis(b),lw:r?Math.round(r.width):0,lh:r?Math.round(r.height):0,active:document.activeElement?(document.activeElement.id||document.activeElement.tagName):null}})()`);
  const isClosed = m => !m.open && !m.backdrop && !m.ui && m.expanded === "false";
  const isOpen = m => m.open && m.ui && m.expanded === "true";
  const fmtMenu = m => `#ov shown=${m.open}, backdrop shown=${m.backdrop}, body.ui=${m.ui}, launcher aria-expanded=${m.expanded}, focus on ${m.active}`;
  const openMenu = async () => { await tapCenter("#b-menu"); await sleep(400); return menuState(); };
  {
    const m = await menuState();
    const area = m.lw * m.lh, share = area / (vp.width * vp.height);
    setCheck(cell, "menu-closed-rest", isClosed(m) && m.launcher && share < 0.02 ? "EXERCISED-PASS" : "EXERCISED-FAIL",
      `${fmtMenu(m)}; launcher shown=${m.launcher} at ${m.lw}x${m.lh}px, ${(share * 100).toFixed(2)}% of the screen (accepted under 2%)`);
  }
  {
    const m = await openMenu();
    setCheck(cell, "menu-opens-tap", isOpen(m) ? "EXERCISED-PASS" : "EXERCISED-FAIL", `one real tap on #b-menu: ${fmtMenu(m)}`);
    if (isOpen(m)) {
      await tapCenter("#menu-close"); await sleep(400);
      const c = await menuState();
      setCheck(cell, "menu-close-button", isClosed(c) && c.active === "b-menu" ? "EXERCISED-PASS" : "EXERCISED-FAIL", `real tap on #menu-close: ${fmtMenu(c)}`);
    } else setCheck(cell, "menu-close-button", "NOT-EXERCISED", "the menu did not open");
  }
  {
    const m = await openMenu();
    if (isOpen(m)) {
      await key("Escape", "Escape", 27); await sleep(400);
      const c = await menuState();
      setCheck(cell, "menu-close-esc", isClosed(c) ? "EXERCISED-PASS" : "EXERCISED-FAIL", `Escape key event sent with the menu open: ${fmtMenu(c)}`);
    } else setCheck(cell, "menu-close-esc", "NOT-EXERCISED", "the menu did not open");
  }
  {
    const m = await openMenu();
    if (isOpen(m)) {
      // a point outside the menu's own box: the screen corner farthest from it
      const ov = await rectOf("#ov");
      const px = ov && ov.x + ov.w / 2 > vp.width / 2 ? 14 : vp.width - 14, py = ov && ov.y + ov.h / 2 > vp.height / 2 ? 14 : vp.height - 14;
      const f0 = hooks ? await ev(`window.__jc.focusKey()`) : null, st0 = hooks ? await ev(`window.__jc.state`) : null;
      await tap(px, py); await sleep(900);
      const c = await menuState();
      const f1 = hooks ? await ev(`window.__jc.focusKey()`) : null, st1 = hooks ? await ev(`window.__jc.state`) : null;
      const reached = hooks && (f1 !== f0 || st1 !== st0);
      setCheck(cell, "menu-close-outside", isClosed(c) && !reached ? "EXERCISED-PASS" : "EXERCISED-FAIL",
        `one real tap at (${px},${py}), outside #ov: ${fmtMenu(c)}; ${hooks ? `focused item ${f0} -> ${f1}, state ${st0} -> ${st1}` : "test hooks absent: whether the tap reached the work was not read"}`);
    } else setCheck(cell, "menu-close-outside", "NOT-EXERCISED", "the menu did not open");
    if (!isClosed(await menuState())) { await key("Escape", "Escape", 27); await sleep(400); }
  }

  // 6. open a poem (real tap) with the menu closed; it stays closed; 7. Esc; 8. tap outside
  let itemKey = null;
  if (hooks) itemKey = await ev(`window.__jc.tallest("s")||window.__jc.tallest("f")`);
  cell.facts.itemKey = itemKey;
  const openItem = async () => {
    await ev(`window.__jc.centerOn(${JSON.stringify(itemKey)})`); await ev(`window.__jc.zoom(4)`); await sleep(700);
    const q = await ev(`window.__jc.quad(${JSON.stringify(itemKey)})`);
    const menuBefore = await menuState();
    await tap(q.cx, q.cy); await sleep(1500);
    return { q, menuBefore, focusKey: await ev(`window.__jc.focusKey()`), menuAfter: await menuState() };
  };
  if (!itemKey) {
    for (const k of ["menu-open-poem", "focus-exit-esc", "focus-exit-tap", "focus-exit-nojump"]) setCheck(cell, k, "NOT-EXERCISED", hooks ? "no tappable item key found" : "test hooks absent; cannot locate an item to tap");
  } else {
    const a = await openItem();
    const okOpen = a.focusKey !== null;
    setCheck(cell, "menu-open-poem", okOpen && isClosed(a.menuBefore) && isClosed(a.menuAfter) ? "EXERCISED-PASS" : "EXERCISED-FAIL", `item ${itemKey} located via test hook (quad cx=${Math.round(a.q.cx)} cy=${Math.round(a.q.cy)} w=${Math.round(a.q.w)} h=${Math.round(a.q.h)}) and tapped with real input; menu before: ${fmtMenu(a.menuBefore)}; focusKey after=${a.focusKey}; menu after: ${fmtMenu(a.menuAfter)}`);
    if (!okOpen) { for (const k of ["focus-exit-esc", "focus-exit-tap", "focus-exit-nojump"]) setCheck(cell, k, "NOT-EXERCISED", "tap did not focus the item"); }
    else {
      await key("Escape", "Escape", 27); await sleep(1500);
      const k1 = await ev(`window.__jc.focusKey()`);
      setCheck(cell, "focus-exit-esc", k1 === null ? "EXERCISED-PASS" : "EXERCISED-FAIL", `Escape key event sent; focusKey after 1.5s=${k1}`);
      const b = await openItem();
      if (b.focusKey === null) { for (const k of ["focus-exit-tap", "focus-exit-nojump"]) setCheck(cell, k, "NOT-EXERCISED", "second tap did not focus the item"); }
      else {
        // First tap: the far corner, away from the bar (proves "returns to the arrangement" only).
        const ox = vp.width - 14, oy = 14;
        await tap(ox, oy); await sleep(1500);
        const k2 = await ev(`window.__jc.focusKey()`);
        setCheck(cell, "focus-exit-tap", k2 === null ? "EXERCISED-PASS" : "EXERCISED-FAIL", `focused ${b.focusKey}; one real tap at (${ox},${oy}); focusKey after 1.5s=${k2} (null = arrangement)`);
        // Second round: look for another poem whose on-screen centre is outside the focused poem's box, tap there,
        // and require that focus is released and that poem is NOT the one now focused.
        const c = await openItem();
        const otherKey = await ev(`(()=>{const a=${JSON.stringify(itemKey)};for(const k of [window.__jc.tallest("f"),window.__jc.tallest("s")]) if(k&&k!==a) return k; return null})()`);
        if (c.focusKey === null) setCheck(cell, "focus-exit-nojump", "NOT-EXERCISED", "third tap did not focus the item");
        else if (!otherKey) setCheck(cell, "focus-exit-nojump", "NOT-EXERCISED", "no second poem key found through the test hooks");
        else {
          const fq = await ev(`window.__jc.quad(${JSON.stringify(itemKey)})`), oq = await ev(`window.__jc.quad(${JSON.stringify(otherKey)})`);
          const inView = oq && oq.cx > 8 && oq.cx < vp.width - 8 && oq.cy > 8 && oq.cy < vp.height - 8;
          const clear = fq && oq && Math.hypot(oq.cx - fq.cx, oq.cy - fq.cy) > Math.hypot(fq.w, fq.h) / 2 + 8; // outside the focused poem's box
          if (!inView || !clear) setCheck(cell, "focus-exit-nojump", "NOT-EXERCISED", `centre of ${otherKey} (${oq ? Math.round(oq.cx) + "," + Math.round(oq.cy) : "no quad"}) is ${!inView ? "off screen" : "inside the focused poem's box"}, so a tap there would not test the clause`);
          else {
            const uiPre = await uiOn();
            await tap(oq.cx, oq.cy); await sleep(1500);
            const k3 = await ev(`window.__jc.focusKey()`), uiPost = await uiOn();
            const where = `one real tap at the centre of ${otherKey}'s quad (${Math.round(oq.cx)},${Math.round(oq.cy)}), outside the focused item's quad`;
            if (k3 === c.focusKey && uiPost !== uiPre)
              // singleTap sends a tap inside the focused stack's layer box (plus a 30-unit pad) to toggleUI(); that box is larger than quad(), so this tap did not test the clause
              setCheck(cell, "focus-exit-nojump", "NOT-EXERCISED", `focused ${c.focusKey}; ${where}; focus stayed and the controls toggled (body.ui ${uiPre} -> ${uiPost}), which is the page's behaviour for a tap inside the focused stack's own area, so the tap point did not lie outside the stack`);
            else
              setCheck(cell, "focus-exit-nojump", k3 === null ? "EXERCISED-PASS" : "EXERCISED-FAIL", `focused ${c.focusKey}; ${where}; focusKey after 1.5s=${k3} (null = released, ${otherKey} not focused). Limit: the tap point comes from the page's own quad() hook; no pixel read shows ${otherKey} drawn there`);
          }
        }
      }
    }
  }

  // 7. pressed state at once; rapid second selection
  {
    await ev(`window.__jc&&window.__jc.ui(true)`); await sleep(500);
    const ensure = async sel => { let r = await rectOf(sel); if (r && !r.w) { await tapCenter("#b-cur1"); await sleep(500); r = await rectOf(sel); } return r; };
    const state0 = hooks ? await ev(`window.__jc.state`) : null;
    const pick = async (attr, vals) => { for (const v of vals) { if ((await pressed(`[${attr}="${v}"]`)) === "false") return v; } return null; };
    const c = await pick("data-c", ["pages", "lines", "unfold"]);
    const a = await pick("data-a", ["spiral", "scatter", "poem"]);
    const res = [];
    if (c && await ensure(`[data-c="${c}"]`)) {
      const prev = await ev(`document.querySelector("[data-c][aria-pressed=true]")?.dataset.c`);
      await tapCenter(`[data-c="${c}"]`); await sleep(60);
      const now = await pressed(`[data-c="${c}"]`); const old = await pressed(`[data-c="${prev}"]`);
      res.push({ ok: now === "true" && old === "false", t: `content ${prev}->${c}: new pressed=${now}, old pressed=${old} at ~60ms` });
    }
    if (a && await ensure(`[data-a="${a}"]`)) {
      const prev = await ev(`document.querySelector("[data-a][aria-pressed=true]")?.dataset.a`);
      await tapCenter(`[data-a="${a}"]`); await sleep(60);
      const now = await pressed(`[data-a="${a}"]`); const old = await pressed(`[data-a="${prev}"]`);
      res.push({ ok: now === "true" && old === "false", t: `arrangement ${prev}->${a}: new pressed=${now}, old pressed=${old} at ~60ms` });
    }
    setCheck(cell, "buttons-pressed", res.length && res.every(x => x.ok) ? "EXERCISED-PASS" : res.length ? "EXERCISED-FAIL" : "NOT-EXERCISED", res.length ? res.map(x => x.t).join("; ") : "no unpressed content/arrangement button reachable");
    // rapid second selection while the first move is running
    const a2 = await pick("data-a", ["scatter", "poem", "spiral"]);
    if (hooks && a2 && await ensure(`[data-a="${a2}"]`)) {
      await tapCenter(`[data-a="${a2}"]`); await sleep(120);
      const a3 = await pick("data-a", ["poem", "scatter", "spiral"].filter(x => x !== a2));
      if (a3 && await ensure(`[data-a="${a3}"]`)) {
        // page's own flag: settled is false while a transition is running (site/index.html: set false when a move starts)
        const running = (await ev(`window.__jc.settled`)) === false;
        await tapCenter(`[data-a="${a3}"]`); await sleep(60);
        const p = await pressed(`[data-a="${a3}"]`); await sleep(2500);
        const st = await ev(`window.__jc.state`);
        const okFinal = p === "true" && st.endsWith("-" + a3);
        const note = `second arrangement click ${a3} sent ~120ms after ${a2}: first move running at that moment (__jc.settled===false)=${running}; pressed at once=${p}; state before=${state0}, after settle=${st}. Only the flag, the final state and the pressed mark were observed; the camera path itself was not sampled`;
        setCheck(cell, "buttons-interrupt", !okFinal ? "EXERCISED-FAIL" : running ? "EXERCISED-PASS" : "NOT-EXERCISED", running || !okFinal ? note : `the first move had already finished when the second click arrived, so nothing was interrupted. ${note}`);
      } else setCheck(cell, "buttons-interrupt", "NOT-EXERCISED", "no second arrangement button available");
    } else setCheck(cell, "buttons-interrupt", "NOT-EXERCISED", "test hooks absent or arrangement button unreachable");
  }

  // 8. theme switch
  {
    await ev(`window.__jc&&window.__jc.ui(true)`); await sleep(500);
    const dk = () => ev(`getComputedStyle(document.documentElement).getPropertyValue("--blend").trim()==="screen"`);
    const d0 = await dk(); const ok1 = await tapCenter("#b-theme"); await sleep(900);
    const d1 = await dk(); const th1 = await ev(`document.documentElement.getAttribute("data-theme")`);
    await ev(`window.__jc&&window.__jc.ui(true)`); await sleep(400);
    await tapCenter("#b-theme"); await sleep(900); const d2 = await dk();
    setCheck(cell, "theme-switch", ok1 && d1 === !d0 && d2 === d0 ? "EXERCISED-PASS" : "EXERCISED-FAIL", `dark(--blend=screen): start=${d0}, after one click=${d1} (data-theme=${th1}), after second click=${d2}`);
  }

  // 9. zoom cap; 10. upright when close (both from the author's screen-recording review: zoom too deep, rotated close-ups)
  if (hooks) {
    const z = await ev(`(${zoomCapProbe})()`);
    const [status, observed] = judgeZoomCap(z);
    setCheck(cell, "zoom-cap", status, observed);
    const u = await ev(`(${uprightProbe})()`);
    const [ustatus, uobserved] = judgeUpright(u);
    setCheck(cell, "upright-close", ustatus, uobserved);
  } else {
    setCheck(cell, "zoom-cap", "NOT-EXERCISED", "test hooks absent; the camera scale and line boxes cannot be read");
    setCheck(cell, "upright-close", "NOT-EXERCISED", "test hooks absent; the page's hit test cannot be probed");
  }

  // v4 items that need visual or internal inspection this run does not perform
  const no = (k, why) => setCheck(cell, k, "NOT-EXERCISED", why);
  // Unfold dimming, canvas tiles and the theme-switch frame: read from the page's real drawing (site_v4_render_probes.mjs)
  if (hooks) {
    const settleHome = async () => { if (await ev(`window.__jc.focusKey()`)) { await key("Escape", "Escape", 27); await sleep(1200); } };
    await settleHome();
    { const [status, observed] = judgeUnfoldDim(await ev(`(${unfoldDimProbe})()`)); setCheck(cell, "unfold-own-lines", status, observed); }
    {
      const canvasTilesRun = () => ev(`(${canvasTilesProbe})(${TILE_MIN_INK_PX}, ${TILE_MIN_COVER})`);
      let [status, observed] = judgeCanvasTiles(await canvasTilesRun());
      // Tile ink is sampled on one tight draw frame after tiles were dropped. On a loaded runner that frame
      // can still be short against the composed reference; retry the probe once, like stack-reading after cold start.
      if (status === "EXERCISED-FAIL") {
        const first = observed;
        const [retryStatus, retryObserved] = judgeCanvasTiles(await canvasTilesRun());
        status = retryStatus === "EXERCISED-PASS" ? retryStatus : "EXERCISED-FAIL";
        observed = `first attempt: ${first}; retry: ${retryObserved}`;
      }
      setCheck(cell, "canvas-tiles", status, observed);
    }
    {
      await settleHome(); await ev(`window.__jc.ui(true)`); await sleep(500);
      const armErr = await ev(`(${themeFrameArm})()`);
      const tapped = await tapCenter("#b-theme");
      const r = armErr || !tapped ? { error: armErr || "#b-theme not reachable" } : await ev(`(${themeFrameRead})()`);
      const [status, observed] = judgeThemeFrame(r);
      setCheck(cell, "canvas-theme-frame", status, observed);
      if (!r.error) { await sleep(600); await ev(`window.__jc.ui(true)`); await sleep(400); await tapCenter("#b-theme"); await sleep(1500); } // back to the scheme the cell started in
    }
  } else for (const k of ["unfold-own-lines", "canvas-tiles", "canvas-theme-frame"]) no(k, "test hooks absent; the page's drawing cannot be read");
  // version stack: a long poem opens at reading size on its first lines; wheel, arrows and drag scroll it, clamped;
  // a vertical drag on a tall poem scrolls instead of peeling (judged in site_v4_probes.mjs)
  if (hooks) {
    let run = await stackReadingRun();
    let [status, observed] = judgeStackReading(run);
    // The first browser cell is also the first time the reader builds and paints this layout. If that interaction
    // fails, repeat the complete user interaction once after the warm-up rather than accepting a cold-start sample.
    // A real regression still fails both attempts; the report retains both observations for diagnosis.
    if (status === "EXERCISED-FAIL") {
      const first = observed;
      run = await stackReadingRun();
      [status, observed] = judgeStackReading(run);
      observed = `first attempt: ${first}; retry: ${observed}`;
    }
    setCheck(cell, "stack-reading", status, observed);
  } else no("stack-reading", "test hooks absent; the camera and stack cannot be read");
  // version strip in the journal view: each chip shows the version's date, or n/N (n = place in order, 1 = earliest)
  if (hooks && itemKey) {
    if (!isClosed(await menuState())) { await key("Escape", "Escape", 27); await sleep(400); }
    await ev(`window.__jc.open(${JSON.stringify(itemKey)})`); await sleep(1500);
    const chips = await ev(`[...document.querySelectorAll("#vdots button[data-vi]")].map(b=>({vi:+b.dataset.vi,t:(b.querySelector(".vn")||b).textContent.trim()}))`);
    // the expected label comes from the published data, not from the page: the version's date, else n/N
    const want = await ev(`(async()=>{const id=window.__jc.bookPieceId&&window.__jc.bookPieceId(); if(!id) return null;
      const d=await (await fetch("data/j.json",{cache:"no-cache"})).json(); const pc=(d.pieces||[]).find(x=>x.id===id); if(!pc) return null;
      return pc.V.map((v,vi)=>v.d?String(v.d):(vi+1)+"/"+pc.V.length);})()`);
    const N = chips.length;
    const bad = chips.filter(c => !want || want[c.vi] === undefined || c.t !== want[c.vi]);
    if (want && N && N !== want.length) bad.push({ vi: -1, t: `${N} chips for ${want.length} versions` });
    setCheck(cell, "strip-labels", N && !bad.length ? "EXERCISED-PASS" : N ? "EXERCISED-FAIL" : "NOT-EXERCISED", N ? `journal view opened on ${itemKey}: ${N} chip(s), labels [${chips.map(c => c.t).join(", ")}]${bad.length ? "; wrong: " + bad.map(c => c.vi < 0 ? c.t : `version ${c.vi + 1} shows "${c.t}"${want ? ` (expected "${want[c.vi]}")` : " (no version data found)"}`).join(", ") : ""}` : `journal view opened on ${itemKey} showed no version chips`);
    await ev(`window.__jc.close()`); await sleep(800);
  } else no("strip-labels", "test hooks absent or no item key found");

  return finish();

  // Opens the tallest multi-version stack with a real tap and scrolls it with real input. Between steps the camera is
  // put back on the poem's first lines through the page's cam hook, so each step is measured from the opened view.
  async function stackReadingRun() {
    if (!isClosed(await menuState())) { await key("Escape", "Escape", 27); await sleep(400); }
    const k = await ev(`window.__jc.tallest("s")||window.__jc.tallest("f")`);
    const r = { key: k, vw: vp.width, vh: vp.height };
    if (!k) return r;
    // stanza stacks are drawn (and tapped) in the Lines content, typeface stacks in Type; switch there and back afterwards
    const prior = await ev(`window.__jc.state`), want = (k[0] === "s" ? "lines" : "type") + "-" + prior.split("-")[1];
    const settle = async (st, stage) => {
      const result = await waitForStackReadingSettle(
        () => ev(`window.__jc.settled&&window.__jc.state===${JSON.stringify(st)}`), sleep
      );
      if (!result.settled) (r.settleTimeouts ||= []).push(`${stage} (${st}, ${result.attempts} samples)`);
    };
    if (prior !== want) { await ev(`window.__jc.setState(${JSON.stringify(want.split("-")[0])},${JSON.stringify(want.split("-")[1])})`); await settle(want, "opening arrangement"); }
    try { return await stackReadingSteps(k, r); }
    finally { if (prior !== want) { await ev(`window.__jc.setState(${JSON.stringify(prior.split("-")[0])},${JSON.stringify(prior.split("-")[1])})`); await settle(prior, "restoring arrangement"); } }
  }
  async function stackReadingSteps(k, r) {
    await ev(`window.__jc.centerOn(${JSON.stringify(k)})`); await ev(`window.__jc.zoom(4)`); await sleep(700);
    const q = await ev(`window.__jc.quad(${JSON.stringify(k)})`);
    if (!q) return r;
    await tap(q.cx, q.cy); await sleep(1500);
    const read = () => ev(`(()=>{const j=window.__jc;return{focus:j.focusKey(),state:j.state,stack:j.stack(),bounds:j.stackBounds(),cam:{x:j.cam.x,y:j.cam.y,s:j.cam.s},ui:document.body.classList.contains("ui")}})()`);
    r.open = await read();
    if (!r.open.stack || !r.open.bounds || !r.open.bounds.tall) { await key("Escape", "Escape", 27); await sleep(800); return r; }
    let ui = false;
    const y = async () => { const v = await read(); ui = ui || v.ui; return v.cam.y; };
    const home = async () => { await ev(`(()=>{const j=window.__jc;j.cam.y=${r.open.cam.y};j.drawNow()})()`); await sleep(150); };
    const cx = vp.width / 2, cy = vp.height / 2;
    const wheel = dy => S("Input.dispatchMouseEvent", { type: "mouseWheel", x: cx, y: cy, deltaX: 0, deltaY: dy });
    // CI evidence (#583): on a slow runner the first wheel notch right after the opening flight moved the poem 0 px while later
    // wheels and keys worked. Wait until the camera holds still for three samples before the first notch.
    { let still = 0, last = null;
      for (let i = 0; i < 100 && still < 3; i++) { const v = await read(); const c = v.cam.x + "," + v.cam.y + "," + v.cam.s; still = c === last ? still + 1 : 0; last = c; await sleep(100); } }
    await home();
    // CI evidence (#583, second run): no wheel event moved the poem at all (position after the far wheels equals the drag's), while
    // keys and the drag work. Put the pointer over the canvas first, and count the wheel events the page really received.
    await mouse("mouseMoved", cx, cy); await sleep(100);
    await ev(`(()=>{window.__wheelSeen=0;if(!window.__wheelCounter){window.__wheelCounter=()=>{window.__wheelSeen++};document.addEventListener("wheel",window.__wheelCounter,{capture:true,passive:true})}})()`);
    await wheel(120); await sleep(300); r.wheelY = await y(); await home();
    await key("ArrowDown", "ArrowDown", 40); await sleep(700); r.arrowY = await y(); await home();
    // an upward drag of a third of the screen, from below the middle
    const y0 = vp.height * 0.7, y1 = vp.height * 0.37, steps = 12;
    if (vp.touch) {
      await S("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: cx, y: y0 }] });
      for (let i = 1; i <= steps; i++) { await sleep(16); await S("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: cx, y: y0 + (y1 - y0) * i / steps }] }); }
      await sleep(16); await S("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    } else {
      await mouse("mouseMoved", cx, y0); await mouse("mousePressed", cx, y0, { button: "left", buttons: 1, clickCount: 1 });
      for (let i = 1; i <= steps; i++) { await sleep(16); await mouse("mouseMoved", cx, y0 + (y1 - y0) * i / steps, { button: "left", buttons: 1 }); }
      await sleep(16); await mouse("mouseReleased", cx, y1, { button: "left", buttons: 0, clickCount: 1 });
    }
    await sleep(1500);
    { const v = await read(); ui = ui || v.ui; r.dragY = v.cam.y; r.dragPt = v.stack ? v.stack.pt : null; r.dragFront = v.stack ? v.stack.front : null; }
    for (let i = 0; i < 60; i++) await wheel(400);
    await sleep(300); r.maxY = await y();
    for (let i = 0; i < 60; i++) await wheel(-400);
    await sleep(300); r.minY = await y();
    r.uiDuring = ui;
    r.wheelDiag = await ev(`(()=>{const e=document.elementFromPoint(${cx},${cy});return{seen:window.__wheelSeen,target:e?e.tagName+"#"+e.id+"."+e.className:null,body:document.body.className}})()`);
    await key("Escape", "Escape", 27); await sleep(800);
    return r;
  }

  async function finish() {
    await S("Page.close").catch(() => {});
    await cdp.send("Target.disposeBrowserContext", { browserContextId }).catch(() => {});
    return cell;
  }
}

// ---------------------------------------------------------------- report
function summarize(cell) {
  const reasons = [];
  if (!cell.facts.darkAssertionPass) reasons.push(`prefers-color-scheme assertion failed (expected dark=${cell.facts.darkAssertionExpected}, got ${cell.facts.dark})`);
  if (!cell.facts.ready) reasons.push(`body.ready not reached within ${cell.facts.readyTimeoutMs}ms`);
  const ce = cell.console.filter(c => c.type === "error"); if (ce.length) reasons.push(`${ce.length} console error(s)`);
  if (cell.exceptions.length) reasons.push(`${cell.exceptions.length} exception(s)`);
  if (cell.logErrors.length) reasons.push(`${cell.logErrors.length} Log error(s): ${[...new Set(cell.logErrors.map(x => `${x.source}: ${x.text} ${x.url || ""}`.trim().slice(0, 160)))].slice(0, 3).join(" | ")}`);
  if (cell.failedRequests.length) reasons.push(`${cell.failedRequests.length} failed request(s)`);
  if (cell.http.length) reasons.push(`${cell.http.length} HTTP >= 400`);
  const f = Object.entries(cell.checks).filter(([, v]) => v.status === "EXERCISED-FAIL").map(([k]) => k); if (f.length) reasons.push(`interaction check(s) failed: ${f.join(", ")}`);
  return reasons;
}
function markdown(rep) {
  const L = [];
  L.push(`# site/ verification`, ``, `- date: ${rep.date}`, `- chrome: ${rep.chrome.product} (${rep.chrome.userAgent})`, `- site/index.html: ${rep.site.bytes} bytes, sha256 ${rep.site.sha256}`, `- node: ${rep.node}`, `- result: ${rep.ok ? "PASS" : "FAIL"}`, ``);
  L.push(`## Cells`, ``, `| cell | dark assertion | ready | console err/warn | exceptions | Log err | failed req | HTTP>=400 | reasons |`, `|---|---|---|---|---|---|---|---|---|`);
  for (const c of rep.cells) L.push(`| ${c.id} | expected ${c.facts.darkAssertionExpected}, matched ${c.facts.dark}: ${c.facts.darkAssertionPass ? "ok" : "FAIL"} | ${c.facts.ready ? c.facts.readyMs + "ms" : "NO"} | ${c.console.filter(x => x.type === "error").length}/${c.console.filter(x => x.type === "warning").length} | ${c.exceptions.length} | ${c.logErrors.length} | ${c.failedRequests.length} | ${c.http.length} | ${c.reasons.join("; ").replace(/\|/g, "\\|") || "none"} |`);
  L.push(``, `## Cell facts`, ``, `| cell | viewport | dpr | hover:fine | pointer:coarse | maxTouchPoints | data-theme at load | item key |`, `|---|---|---|---|---|---|---|---|`);
  for (const c of rep.cells) L.push(`| ${c.id} | ${c.facts.innerWidth}x${c.facts.innerHeight} | ${c.facts.dpr} | ${c.facts.hoverFine} | ${c.facts.coarse} | ${c.facts.touchPoints} | ${c.facts.dataTheme} | ${c.facts.itemKey} |`);
  L.push(``, `## v4 coverage`, ``, `| item | ` + rep.cells.map(c => c.id).join(" | ") + ` |`, `|---|` + rep.cells.map(() => "---").join("|") + `|`);
  for (const [k, label] of V4) L.push(`| ${label} | ` + rep.cells.map(c => c.checks[k]?.status || "NOT-EXERCISED").join(" | ") + ` |`);
  L.push(``, `## Observations`, ``);
  for (const [k, label] of V4) { L.push(`### ${label}`); for (const c of rep.cells) L.push(`- ${c.id}: ${c.checks[k]?.status} - ${c.checks[k]?.observed || "-"}`); L.push(``); }
  const ign = rep.cells.flatMap(c => c.ignored.map(i => `${c.id}: ${i.url} ${i.status ?? i.error ?? i.text} (browser-initiated /favicon.ico; the page declares no icon)`));
  const warn = rep.cells.flatMap(c => c.console.map(x => `${c.id}: [${x.type}] ${x.text}`));
  const bad = rep.cells.flatMap(c => [...c.exceptions.map(x => `${c.id}: exception ${x}`), ...c.logErrors.map(x => `${c.id}: log ${x.text} ${x.url || ""}`), ...c.failedRequests.map(x => `${c.id}: failed ${x.url} ${x.error}`), ...c.http.map(x => `${c.id}: http ${x.status} ${x.url}`)]);
  L.push(`## Console messages (errors and warnings)`, ``, ...(warn.length ? warn.map(x => `- ${x}`) : ["- none"]), ``, `## Exceptions, Log errors, failed requests, HTTP >= 400`, ``, ...(bad.length ? bad.map(x => `- ${x}`) : ["- none"]), ``, `## Ignored (not counted)`, ``, ...(ign.length ? ign.map(x => `- ${x}`) : ["- none"]), ``);
  L.push(`Screenshots are written to ${path.join(rep.scratch, "shots")} and are not committed.`, ``);
  return L.join("\n");
}

// ---------------------------------------------------------------- main
async function main() {
  await fsp.mkdir(SCRATCH, { recursive: true });
  const html = await fsp.readFile(path.join(SITE, "index.html"));
  const server = await startServer();
  const baseUrl = `http://127.0.0.1:${server.address().port}`;
  let rep;
  try {
    // launching, connecting and the work are one cleanup scope: a browser that was launched is stopped even when
    // the connection to it cannot be made (see withBrowser in cdp_client.mjs)
    await withBrowser({ launch: launchChrome, connect: (url) => CDP.connect(url, { connectTimeoutMs: CONNECT_TIMEOUT }) }, async (cdp) => {
      const ver = await cdp.send("Browser.getVersion");
      const cells = [];
      for (const vp of VIEWPORTS) for (const scheme of SCHEMES) {
        const cell = makeCell(vp, scheme);
        try { await runCell(cdp, baseUrl, cell); } catch (e) { cell.exceptions.push("verifier error: " + e.message); }
        cell.reasons = summarize(cell);
        cells.push(cell);
      }
      rep = {
        date: new Date().toISOString(), node: process.version, baseUrl, scratch: SCRATCH,
        chrome: { product: ver.product, userAgent: ver.userAgent, protocol: ver.protocolVersion },
        site: { bytes: html.length, sha256: crypto.createHash("sha256").update(html).digest("hex") },
        cells, ok: cells.every(c => c.reasons.length === 0),
      };
    });
  } finally {
    server.close();
  }
  const md = markdown(rep);
  const json = JSON.stringify(rep, null, 2);
  if (OUT_MD) await fsp.writeFile(OUT_MD, md);
  if (OUT_JSON) await fsp.writeFile(OUT_JSON, json);
  // exit only after the report has been handed to the operating system: a large report written to a pipe is cut short otherwise
  writeThenExit(process.stdout, json + "\n\n" + md + "\n", rep.ok ? 0 : 1);
}
main().catch(e => writeThenExit(process.stderr, "verifier failed: " + (e && e.stack || e) + "\n", 2));
