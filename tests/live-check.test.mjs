// Live check (issue #413): tools/live_check.mjs.
// Unit tests of the pure helpers use invented fixtures. The offline test builds the public site for a fixture release
// list with tools/build_public.py, serves it on 127.0.0.1 and runs the check against it in headless Chromium, so no
// network is needed. No poem text is written into this file; the built site's lines are read at run time only to
// assert that none of them reaches the check's output.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import fsp from "node:fs/promises";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import * as LC from "../tools/live_check.mjs";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const TOOL = path.join(ROOT, "tools", "live_check.mjs");

// ---------------------------------------------------------------- helpers (invented data)

const page = (id, blocks, extra = {}) => ({ id, B: blocks.map(L => ({ t: 0, L, g: [0, 0, 0], v: 0 })), ...extra });
const DATA = {
  pages: [page("pa", [["one", "two"], ["three"]]), page("pb", [["four"]], { vid: "pb-v2" })],
  pieces: [
    { id: "x001", V: [{ id: "x001-a", P: [["pa", [0]]] }, { id: "x001-b", P: [["pa", [0, 1]]] }] },
    { id: "x002", V: [{ id: "x002-a", P: [["pb", "all"]] }] },
  ],
};

test("parseArgs: --url is required and must be http(s); numbers are checked; unknown flags refused", () => {
  assert.throws(() => LC.parseArgs([]), /--url is required/);
  assert.throws(() => LC.parseArgs(["--url", "ftp://x"]), /http or https/);
  assert.throws(() => LC.parseArgs(["--url", "not a url"]), /not a URL/);
  assert.throws(() => LC.parseArgs(["--url", "https://x", "--bogus", "1"]), /unknown argument/);
  assert.throws(() => LC.parseArgs(["--url", "https://x", "--ready-timeout", "-5"]), /positive/);
  assert.throws(() => LC.parseArgs(["--url"]), /needs a value/);
  assert.deepEqual(LC.parseArgs(["--url", "https://x.test", "--json-out", "r.json", "--ready-timeout", "5000"]),
    { url: "https://x.test", jsonOut: "r.json", readyTimeout: 5000 });
  assert.equal(LC.parseArgs(["--help"]).help, true);
});

test("chromePath: --chrome, then $CHROME_BIN, then the container Chromium, then macOS Chrome", () => {
  assert.equal(LC.chromePath({ flag: "/a", env: { CHROME_BIN: "/b" } }), "/a");
  assert.equal(LC.chromePath({ env: { CHROME_BIN: "/b" } }), "/b");
  assert.equal(LC.chromePath({ env: {}, exists: p => p === "/opt/pw-browsers/chromium" }), "/opt/pw-browsers/chromium");
  assert.match(LC.chromePath({ env: {}, exists: () => false }), /Google Chrome/);
});

test("proxyArgs: the browser uses HTTPS_PROXY when set, loopback always direct", () => {
  assert.deepEqual(LC.proxyArgs({}), []);
  const a = LC.proxyArgs({ HTTPS_PROXY: "http://127.0.0.1:1234" });
  assert.equal(a[0], "--proxy-server=http://127.0.0.1:1234");
  assert.match(a[1], /<-loopback>/);
  assert.ok(!a.some(x => /ignore-certificate/.test(x)));
});

test("isProxyRefusal: tunnel and proxy errors are network refusals", () => {
  assert.ok(LC.isProxyRefusal("net::ERR_TUNNEL_CONNECTION_FAILED"));
  assert.ok(LC.isProxyRefusal("net::ERR_PROXY_CONNECTION_FAILED"));
  assert.ok(!LC.isProxyRefusal("net::ERR_CONNECTION_REFUSED"));
});

test("expectedLines: ids follow the reader (<vid or id>/<block>/<line>), versions de-duplicated, ids only", () => {
  const e = LC.expectedLines(DATA);
  assert.deepEqual(e.map(x => x.piece), ["x001", "x002"]);
  assert.deepEqual(e[0].lines.map(l => l.id), ["pa/0/0", "pa/0/1", "pa/1/0"]);
  assert.deepEqual(e[1].lines.map(l => l.id), ["pb-v2/0/0"]);
  assert.ok(!JSON.stringify(e).includes("three"), "no line text in the result");
  // a typeset or photo version has no source page: its lines sit on the derived page render-<version id>
  const typeset = LC.expectedLines({ pages: [], pieces: [{ id: "x3", V: [{ id: "x3-t", P: [], render: "typeset", lines: [{ lineId: "a" }, { lineId: "b" }] }] }] });
  assert.deepEqual(typeset[0].lines.map(l => l.id), ["render-x3-t/0/0", "render-x3-t/0/1"]);
  assert.deepEqual(typeset[0].problems, []);
  // a line with no scan box and no text is marked blank (nothing to draw)
  const withBlank = LC.expectedLines({ pages: [{ id: "pc", x: [[0, 0, 0, 0, 1, 1]], B: [{ L: ["seen", " "] }] }],
    pieces: [{ id: "x4", V: [{ id: "x4-a", P: [["pc", [0]]] }] }] });
  assert.deepEqual(withBlank[0].lines.map(l => l.blank), [false, true]);
  const bad = LC.expectedLines({ pages: [], pieces: [{ id: "x9", V: [{ id: "x9-a", P: [["gone", [0]]] }] }] });
  assert.equal(bad[0].lines.length, 0);
  assert.match(bad[0].problems[0], /page gone/);
});

test("comparePieces: missing and undrawable lines fail; blank lines are counted apart", () => {
  const e = LC.expectedLines(DATA);
  const all = {
    x001: [{ id: "pa/0/0", drawable: true }, { id: "pa/0/1", drawable: true }, { id: "pa/1/0", drawable: true }],
    x002: [{ id: "pb-v2/0/0", drawable: true }],
  };
  assert.ok(LC.comparePieces(e, all).every(p => p.ok));
  const withBlank = { ...all, x001: [...all.x001.slice(0, 2), { id: "pa/1/0", drawable: false, blank: true }] };
  const [w] = LC.comparePieces(e, withBlank);
  assert.deepEqual([w.ok, w.rendered, w.blank, w.expected], [true, 2, 1, 3]);
  const broken = { x001: [{ id: "pa/0/0", drawable: true }, { id: "pa/0/1", drawable: false, blank: false }] };
  const [a, b] = LC.comparePieces(e, broken);
  assert.deepEqual([a.ok, a.rendered, a.expected, a.missing, a.notDrawable], [false, 1, 3, ["pa/1/0"], ["pa/0/1"]]);
  assert.deepEqual([b.ok, b.rendered, b.missing], [false, 0, ["pb-v2/0/0"]]);
  // a piece whose every line is blank shows nothing: not ok
  assert.equal(LC.comparePieces(e, { x002: [{ id: "pb-v2/0/0", drawable: false, blank: true }] })[1].ok, false);
});

test("compareCounts: an engine with a private line model is compared by total", () => {
  const e = LC.expectedLines(DATA);
  const ok = LC.compareCounts(e, 4);
  assert.ok(ok.pieces.every(p => p.ok && p.countOnly));
  assert.equal(ok.linesExpected, 4);
  const short = LC.compareCounts(e, 3);
  assert.ok(short.pieces.every(p => !p.ok && p.rendered === null));
  assert.equal(LC.compareCounts(e, 6).unexpectedLines, 2);
  // blank lines have no item in the engine, so the fallback does not expect them
  const blanky = [{ piece: "x5", lines: [{ id: "a", blank: false }, { id: "b", blank: true }], problems: [] }];
  const r = LC.compareCounts(blanky, 1);
  assert.deepEqual([r.linesExpected, r.pieces[0].ok, r.pieces[0].rendered, r.pieces[0].blank], [1, true, 1, 1]);
});

test("verdict: exit 0 when all is present, 1 for anything missing, 2 when unreachable", () => {
  const good = { ready: true, model: "lines", dataStatus: 200, title: "versforms", noindex: true,
    pieces: LC.comparePieces([{ piece: "x", lines: [{ id: "a" }], problems: [] }], { x: [{ id: "a", drawable: true }] }),
    http: [], failedRequests: [], console: [], exceptions: [], logErrors: [] };
  assert.deepEqual(LC.verdict(good), { exit: 0, findings: [] });
  const cases = [
    [{ title: "versforms x" }, /title/], [{ noindex: false }, /noindex/], [{ ready: false }, /ready/], [{ model: null }, /could not be read/],
    [{ http: [{ url: "u", status: 404 }] }, /HTTP error/], [{ console: ["e"] }, /console/], [{ exceptions: ["e"] }, /exception/],
    [{ failedRequests: [{}] }, /failed request/], [{ dataStatus: 404 }, /j\.json answered 404/], [{ documentStatus: 500 }, /HTTP 500/],
    [{ unexpectedLines: 2 }, /belong to no released piece/], [{ imagesFailed: 2 }, /line image/],
  ];
  for (const [patch, rx] of cases) {
    const v = LC.verdict({ ...good, ...patch });
    assert.equal(v.exit, 1, JSON.stringify(patch));
    assert.match(v.findings.join("\n"), rx);
  }
  const privateTitle = "invented private page text";
  const titleVerdict = LC.verdict({ ...good, title: privateTitle });
  assert.match(titleVerdict.findings.join("\n"), /title/);
  assert.ok(!titleVerdict.findings.join("\n").includes(privateTitle), "the observed title stays out of issue findings");
  assert.equal(LC.verdict({ ...good, unreachable: "the site could not be reached (x)" }).exit, 2);
  // a site with nothing released need not draw anything
  assert.equal(LC.verdict({ ...good, ready: false, pieces: [] }).exit, 0);
});

test("isOptionalAbsent: only a 404 for a file the reader does without, on the same site", () => {
  const base = "https://h.test/";
  assert.ok(LC.isOptionalAbsent("https://h.test/data/pools.json", 404, base));
  assert.ok(LC.isOptionalAbsent("https://h.test/sub/notes-layer.mjs", 404, "https://h.test/sub/index.html"));
  assert.ok(!LC.isOptionalAbsent("https://h.test/data/pools.json", 500, base));
  assert.ok(!LC.isOptionalAbsent("https://h.test/data/j.json", 404, base));
  assert.ok(!LC.isOptionalAbsent("https://other.test/data/pools.json", 404, base));
});

test("summary: ids and counts only", () => {
  const s = LC.summary({ url: "http://h", exit: 1, title: "versforms", noindex: true, xRobotsTag: "noindex",
    pieces: [{ piece: "x001", ok: false, rendered: 1, expected: 2 }], findings: ["x001: 1 of 2 lines render"] });
  assert.match(s, /FAIL \(exit 1\)/);
  assert.match(s, /MISS x001 {2}1\/2 lines/);
});

// ---------------------------------------------------------------- offline end-to-end

const chrome = LC.chromePath();
const haveChrome = fs.existsSync(chrome);
const venvPython = path.join(ROOT, ".venv", "bin", "python");
const python = process.env.PYTHON || (fs.existsSync(venvPython) ? venvPython : "python3");
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json",
  ".css": "text/css", ".woff2": "font/woff2", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml",
  ".webmanifest": "application/manifest+json", ".xml": "application/xml" };

function serve(dir, { breakIt = false } = {}) {
  const real = fs.realpathSync(dir);
  const server = http.createServer(async (req, res) => {
    let rel = decodeURIComponent(new URL(req.url, "http://x").pathname);
    if (rel.endsWith("/")) rel += "index.html";
    const file = path.resolve(real, "." + rel);
    if (!file.startsWith(real + path.sep)) { res.writeHead(403); return res.end(); }
    // the broken copy: the line images are gone and the page has lost its noindex tag and its title
    if (breakIt && /\/img\/a\//.test(rel)) { res.writeHead(404); return res.end(); }
    try {
      let body = await fsp.readFile(file);
      if (breakIt && rel === "/index.html") body = Buffer.from(body.toString("utf8")
        .replace(/<meta name="robots" content="noindex">/g, "").replace(/<title>[^<]*<\/title>/, "<title>something else</title>"));
      res.writeHead(200, { "content-type": MIME[path.extname(file)] || "application/octet-stream", "cache-control": "no-store" });
      res.end(body);
    } catch { res.writeHead(404); res.end(); }
  });
  return new Promise(r => server.listen(0, "127.0.0.1", () => r(server)));
}

function runCheck(url, scratch, jsonOut) {
  return new Promise(resolve => {
    const p = spawn(process.execPath, [TOOL, "--url", url, "--json-out", jsonOut, "--scratch", scratch, "--ready-timeout", "60000"],
      { env: { ...process.env, CHROME_BIN: chrome }, stdio: ["ignore", "pipe", "pipe"] });
    let out = "", err = "";
    p.stdout.on("data", d => { out += d; }); p.stderr.on("data", d => { err += d; });
    p.on("exit", code => resolve({ code, out, err, report: fs.existsSync(jsonOut) ? JSON.parse(fs.readFileSync(jsonOut, "utf8")) : null }));
  });
}

test("offline: a local build of a fixture release passes; a broken copy fails; a closed port is unreachable",
  { timeout: 600000, skip: haveChrome ? false : `no Chromium at ${chrome} (set CHROME_BIN)` }, async () => {
    const tmp = await fsp.mkdtemp(path.join(os.tmpdir(), "live-check-"));
    try {
      const release = path.join(tmp, "release.json");
      // fixture release list: the first piece in notebook data; ids only
      const data = JSON.parse(fs.readFileSync(path.join(ROOT, "site", "data", "j.json"), "utf8"));
      const piece = data.pieces[0].id;
      fs.writeFileSync(release, JSON.stringify({ pieces: [piece] }));
      const out = path.join(tmp, "public");
      const b = spawnSync(python, [path.join(ROOT, "tools", "build_public.py"), out, "--release", release, "--no-webp"],
        { cwd: ROOT, encoding: "utf8", maxBuffer: 1 << 26 });
      assert.equal(b.status, 0, "build_public.py failed:\n" + (b.stderr || "").slice(-2000));
      const built = JSON.parse(fs.readFileSync(path.join(out, "data", "j.json"), "utf8"));
      assert.deepEqual(built.pieces.map(p => p.id), [piece]);
      const want = LC.expectedLines(built)[0].lines.length;
      assert.ok(want > 0, "the fixture piece has lines");
      const texts = built.pages.flatMap(p => p.B.flatMap(B => B.L || [])).filter(t => typeof t === "string" && t.trim().length >= 6);

      // 1. the good build
      const good = await serve(out);
      try {
        const r = await runCheck(`http://127.0.0.1:${good.address().port}/`, path.join(tmp, "s1"), path.join(tmp, "good.json"));
        assert.equal(r.code, 0, r.out + r.err);
        assert.match(r.out, /PASS \(exit 0\)/);
        assert.equal(r.report.title, "versforms");
        assert.equal(r.report.noindex, true);
        assert.equal(r.report.model, "lines");
        assert.deepEqual(r.report.pieces.map(p => [p.piece, p.ok, p.rendered + p.blank, p.expected]), [[piece, true, want, want]]);
        assert.ok(r.report.pieces[0].rendered > 0);
        assert.deepEqual(r.report.http, []);
        const written = r.out + r.err + fs.readFileSync(path.join(tmp, "good.json"), "utf8");
        for (const t of texts) assert.ok(!written.includes(t), "no line text in the output or the report");
      } finally { good.close(); }

      // 2. the broken copy: atlas images 404, noindex and title gone
      const bad = await serve(out, { breakIt: true });
      try {
        const r = await runCheck(`http://127.0.0.1:${bad.address().port}/`, path.join(tmp, "s2"), path.join(tmp, "bad.json"));
        assert.equal(r.code, 1, r.out + r.err);
        const f = r.report.findings.join("\n");
        assert.match(f, /title/);
        assert.match(f, /noindex/);
        assert.match(f, /line image\(s\) failed to load/);
      } finally { bad.close(); }

      // 3. nothing listening: unreachable, exit 2
      const closed = await serve(out);
      const port = closed.address().port;
      await new Promise(r => closed.close(r));
      const r = await runCheck(`http://127.0.0.1:${port}/`, path.join(tmp, "s3"), path.join(tmp, "closed.json"));
      assert.equal(r.code, 2, r.out + r.err);
      assert.match(r.out, /could not be reached \(net::ERR_CONNECTION_REFUSED\)/);
    } finally {
      await fsp.rm(tmp, { recursive: true, force: true });
    }
  });
