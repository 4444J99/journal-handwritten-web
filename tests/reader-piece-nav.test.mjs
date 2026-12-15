// Reader piece navigation in notebook order (JHW #294) in the live page:
// site/index.html driven in headless Chrome against a synthetic fixture mixing
// released, unreleased, reserve-pool and flagged pieces. Covers:
// - arrow keys (ArrowLeft, ArrowRight, Home, End) skipping unreleased/flagged;
// - touch swipe on phone viewport;
// - visible controls (#b-prev-piece, #b-next-piece and menu buttons) with accessible names;
// - stable address updates and browser back/forward history;
// - unreleased and flagged pieces never reachable and never preloaded.
// Synthetic fixture only: no real poem text.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { readdirSync } from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { CDP, withBrowser } from "../tools/cdp_client.mjs";
import { freePort } from "../studio-cf/tests/helpers/wrangler.mjs";
import silentBrowser from "../tools/silent_browser.cjs"; const { silentChromeArgs } = silentBrowser;

function chromeBin() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  const base = path.join(os.homedir(), ".cache", "ms-playwright");
  try {
    const hits = readdirSync(base).filter((d) => d.startsWith("chromium_headless_shell-")).sort();
    if (hits.length) {
      return path.join(base, hits[hits.length - 1], "chrome-headless-shell-linux64", "chrome-headless-shell");
    }
  } catch {}
  return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
}

function tmpBase() {
  return process.env.TMPDIR || os.tmpdir();
}

// Valid 1x1 JPEG bytes so image requests succeed without referencing real scans.
const TINY_JPEG = Buffer.from(
  "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=",
  "base64",
);

function syntheticFixture() {
  const page = (id, line, pieceIdx, extra = {}) => ({
    id,
    iw: 100,
    ih: 120,
    W: 100,
    H: 120,
    c: [0, 0, 1, 1],
    u: [],
    x: [[0, 0, 0.1, 0.1, 0.8, 0.2]],
    B: [{ t: 0, L: [line], g: [pieceIdx, 0, 0], v: 0 }],
    ...extra,
  });
  const j = {
    v: 1,
    prov: { tdate: "2026-12-01", verified: false },
    atlas: [],
    groups: [["diary1"], ["diary2"], ["diary3"], ["diary4"], ["diary5"], ["diary6"]],
    flagged: [{ page: "diary5", key: "vis-diary5" }],
    pages: [
      page("diary1", "synthetic line alpha", 0),
      page("diary2", "synthetic line unreleased", 1),
      page("diary3", "synthetic line reserve", 2),
      page("diary4", "synthetic line beta", 3),
      page("diary5", "synthetic line flagged", 4, { flagged: true }),
      page("diary6", "synthetic line gamma", 5),
    ],
    pieces: [
      { id: "p001", released: true, top: 0, st: [0], V: [{ id: "p001-diary1-0", s: "j", P: [["diary1", [0]]] }] },
      { id: "p002", released: false, top: 0, st: [0], V: [{ id: "p002-diary2-0", s: "j", P: [["diary2", [0]]] }] },
      { id: "p003", released: true, top: 0, st: [0], V: [{ id: "p003-diary3-0", s: "j", P: [["diary3", [0]]] }] },
      { id: "p004", released: true, top: 0, st: [0], V: [{ id: "p004-diary4-0", s: "j", P: [["diary4", [0]]] }] },
      { id: "p005", released: true, flagged: true, top: 0, st: [0], V: [{ id: "p005-diary5-0", s: "j", P: [["diary5", [0]]] }] },
      { id: "p006", released: true, top: 0, st: [0], V: [{ id: "p006-diary6-0", s: "j", P: [["diary6", [0]]] }] },
    ],
  };
  const pools = {
    generated_from: "synthetic-fixture",
    pools: {
      p001: { pool: "series", num: 1, order: 0 },
      p002: { pool: "series", num: 2 },
      p003: { pool: "reserve", num: 3 },
      p004: { pool: "series", num: 4, order: 1 },
      p005: { pool: "series", num: 5 },
      p006: { pool: "series", num: 6, order: 2 },
    },
  };
  return { j, pools };
}

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".woff2": "font/woff2",
  ".jpg": "image/jpeg",
};

// node:test on Node 22 ignores a `retry` option, so the one retry for a loaded CI runner is explicit.
async function readerPieceNavigation() {
  const siteDir = fileURLToPath(new URL("../site/", import.meta.url));
  const fixture = syntheticFixture();
  const requestedPaths = [];

  const server = http.createServer(async (req, res) => {
    const pathname = new URL(req.url, "http://127.0.0.1").pathname;
    requestedPaths.push(pathname);
    if (pathname === "/data/j.json") {
      res.setHeader("content-type", MIME[".json"]);
      res.end(JSON.stringify(fixture.j));
      return;
    }
    if (pathname === "/data/pools.json") {
      res.setHeader("content-type", MIME[".json"]);
      res.end(JSON.stringify(fixture.pools));
      return;
    }
    if (pathname.startsWith("/data/")) {
      res.writeHead(404);
      res.end();
      return;
    }
    if (pathname.startsWith("/img/")) {
      res.setHeader("content-type", MIME[".jpg"]);
      res.end(TINY_JPEG);
      return;
    }
    const file = path.normalize(path.join(siteDir, decodeURIComponent(pathname === "/" ? "/index.html" : pathname)));
    if (!file.startsWith(siteDir)) {
      res.writeHead(403);
      res.end();
      return;
    }
    try {
      const body = await fs.readFile(file);
      res.setHeader("content-type", MIME[path.extname(file)] || "application/octet-stream");
      res.end(body);
    } catch {
      res.writeHead(404);
      res.end();
    }
  });

  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = "http://127.0.0.1:" + server.address().port + "/";
  const profile = await fs.mkdtemp(path.join(tmpBase(), "reader-piece-nav-"));

  try {
    await withBrowser({
      connect: CDP.connect,
      launch: async () => {
        const port = await freePort();
        const proc = spawn(
          chromeBin(),
          silentChromeArgs([
            "--headless=new",
            "--no-sandbox",
            "--remote-debugging-port=" + port,
            "--user-data-dir=" + profile,
            "--no-first-run",
            "--disable-gpu",
            "about:blank",
          ]),
          { stdio: "ignore" },
        );
        for (let i = 0; i < 60; i++) {
          try {
            const j = await (await fetch("http://127.0.0.1:" + port + "/json/version")).json();
            return { proc, wsUrl: j.webSocketDebuggerUrl };
          } catch {
            await new Promise((r) => setTimeout(r, 100));
          }
        }
        proc.kill();
        throw Error("Chrome did not start");
      },
    }, async (cdp) => {
      const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
      const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
      const send = (m, p = {}) => cdp.send(m, p, sessionId);
      await send("Page.enable");
      await send("Runtime.enable");
      const errors = [];
      cdp.on((m) => {
        if (m.method === "Runtime.exceptionThrown") {
          errors.push(m.params?.exceptionDetails?.exception?.description || "exception");
        }
      });
      const ev = async (expression) => {
        const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
        if (r.exceptionDetails) {
          throw new Error("eval failed: " + (r.exceptionDetails.exception?.description || expression));
        }
        return r.result.value;
      };
      const until = async (expression, what) => {
        for (let i = 0; i < 300; i++) {
          if (await ev(`(() => { try { return !!(${expression}); } catch { return false; } })()`)) return;
          await new Promise((r) => setTimeout(r, 50));
        }
        throw new Error("timed out waiting for " + what);
      };
      const VK = { ArrowLeft: 37, ArrowRight: 39, Home: 36, End: 35 };
      const key = async (k) => {
        await send("Input.dispatchKeyEvent", { type: "keyDown", key: k, code: k, windowsVirtualKeyCode: VK[k] || 0 });
        await send("Input.dispatchKeyEvent", { type: "keyUp", key: k, code: k });
      };
      const swipe = async (x0, x1, y = 400) => {
        await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: x0, y, id: 1 }] });
        const steps = 5;
        for (let s = 1; s <= steps; s++) {
          const x = Math.round(x0 + ((x1 - x0) * s) / steps);
          await send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x, y, id: 1 }] });
        }
        await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
      };
      const open = async (hash, width, height, mobile) => {
        await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile });
        await send("Emulation.setTouchEmulationEnabled", { enabled: mobile });
        await send("Page.navigate", { url: "about:blank" });
        await send("Page.navigate", { url: base + hash });
        await until('window.__jc && window.__jc.book && window.__jc.pieceNav().order.length === 3', "reader boot");
      };

      // 1. Desktop: keyboard navigation, visible controls, and browser Back/Forward.
      await open("#piece/p001/p001-diary1-0", 1280, 900, false);
      assert.deepEqual(
        await ev("window.__jc.pieceNav().order.map(e => e.pieceId)"),
        ["p001", "p004", "p006"],
        "only released, unflagged, non-withheld pieces appear in notebook order",
      );
      assert.equal(await ev("document.querySelector('#piece-nav').hidden"), false);
      assert.equal(await ev("document.querySelector('#b-prev-piece').getAttribute('aria-label')"), "Previous piece");
      assert.equal(await ev("document.querySelector('#b-next-piece').getAttribute('aria-label')"), "Next piece");
      assert.equal(await ev("document.querySelector('#b-prev-piece').disabled"), true);
      assert.equal(await ev("document.querySelector('#b-next-piece').disabled"), false);
      assert.equal(
        await ev("[...document.querySelectorAll('#piece-nav button')].every(b => { const r = b.getBoundingClientRect(); return r.width >= 44 && r.height >= 44; })"),
        true,
      );

      // ArrowRight skips unreleased p002 and reserve p003 -> lands on p004.
      await key("ArrowRight");
      await until("location.hash === '#piece/p004/p004-diary4-0'", "ArrowRight to p004");
      assert.equal(await ev("window.__jc.book().pid"), "diary4");
      assert.equal(await ev("document.querySelector('#b-prev-piece').disabled"), false);
      assert.equal(await ev("document.querySelector('#b-next-piece').disabled"), false);

      // ArrowRight skips flagged p005 -> lands on p006.
      await key("ArrowRight");
      await until("location.hash === '#piece/p006/p006-diary6-0'", "ArrowRight to p006");
      assert.equal(await ev("window.__jc.book().pid"), "diary6");
      assert.equal(await ev("document.querySelector('#b-next-piece').disabled"), true);

      // ArrowRight at the end stops without wrapping.
      await key("ArrowRight");
      assert.equal(await ev("location.hash"), "#piece/p006/p006-diary6-0");

      // Back button walks back through history: p006 -> p004 -> p001, then forward -> p004.
      await ev("history.back()");
      await until("location.hash === '#piece/p004/p004-diary4-0' && window.__jc.book().pid === 'diary4'", "Back to p004");
      await ev("history.back()");
      await until("location.hash === '#piece/p001/p001-diary1-0' && window.__jc.book().pid === 'diary1'", "Back to p001");
      assert.equal(await ev("document.querySelector('#b-prev-piece').disabled"), true);
      await ev("history.forward()");
      await until("location.hash === '#piece/p004/p004-diary4-0' && window.__jc.book().pid === 'diary4'", "Forward to p004");

      // Visible controls click navigation and Home/End keys.
      await ev("document.querySelector('#b-next-piece').click()");
      await until("location.hash === '#piece/p006/p006-diary6-0'", "click next piece button");
      await ev("document.querySelector('#b-prev-piece').click()");
      await until("location.hash === '#piece/p004/p004-diary4-0'", "click prev piece button");
      await key("Home");
      await until("location.hash === '#piece/p001/p001-diary1-0'", "Home to first piece");
      await key("End");
      await until("location.hash === '#piece/p006/p006-diary6-0'", "End to last piece");

      // Menu controls work and have visible text labels.
      await ev("window.__jc.ui(true)");
      assert.equal(await ev("document.querySelector('#b-prev-poem .control-label').textContent"), "Previous piece");
      assert.equal(await ev("document.querySelector('#b-next-poem .control-label').textContent"), "Next piece");
      await ev("document.querySelector('#b-prev-poem').click()");
      await until("location.hash === '#piece/p004/p004-diary4-0' && document.querySelector('#ov').hidden", "menu Previous piece");

      // 2. Phone touch screen: swipe left / right moves across released pieces only.
      await open("#piece/p001/p001-diary1-0", 390, 844, true);
      assert.equal(await ev("document.documentElement.scrollWidth <= innerWidth"), true);
      await swipe(320, 60, 400);
      await until("location.hash === '#piece/p004/p004-diary4-0' && window.__jc.book().pid === 'diary4'", "swipe left to p004");
      await swipe(320, 60, 400);
      await until("location.hash === '#piece/p006/p006-diary6-0' && window.__jc.book().pid === 'diary6'", "swipe left to p006");
      await swipe(60, 320, 400);
      await until("location.hash === '#piece/p004/p004-diary4-0' && window.__jc.book().pid === 'diary4'", "swipe right to p004");

      // 3. Unreleased, reserve, and flagged pieces are never reachable by direct address or preloaded.
      for (const badHash of [
        "#piece/p002/p002-diary2-0",
        "#piece/p003/p003-diary3-0",
        "#piece/p005/p005-diary5-0",
        "#p002",
        "#p003",
        "#p005",
        "#read-diary2",
        "#read-diary3",
        "#read-diary5",
      ]) {
        await ev(`location.hash = ${JSON.stringify(badHash)}`);
        await until("document.querySelector('#bstage [role=status]') && document.querySelector('#piece-nav').hidden", "unavailable " + badHash);
      }

      const leaked = requestedPaths.filter((p) => /diary(?:2|3|5)\b|p00(?:2|3|5)\b/.test(p));
      assert.deepEqual(leaked, [], "no unreleased or flagged asset was ever requested or preloaded");
      assert.deepEqual(errors, [], "no runtime browser exceptions");
    });
  } finally {
    await new Promise((r) => server.close(r));
    await fs.rm(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
}

test("reader piece navigation: keyboard, swipe, controls, back button, and unreleased exclusion", { timeout: 180000 }, async () => {
  try {
    await readerPieceNavigation();
  } catch (firstAttempt) {
    console.error(`reader piece navigation: retrying once after: ${firstAttempt && firstAttempt.message}`);
    await readerPieceNavigation();
  }
});
