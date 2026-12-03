// Speed budget logic (JHW #391): budget validation, comparison and the report table.
// No browser; the measurement itself is tests/speed-budget.test.mjs (ci_local.py suite "speed-budget").
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { failures, byteBreakdown, netBytes } from "../tools/perf_reader.mjs";
import { validateBudget, compare, table, loadBudget, BudgetError, METRICS, SCENARIOS, BUDGET_FILE, resolveExecutable, pythonBin } from "../tools/speed_budget.mjs";

const limits = over => Object.fromEntries(Object.keys(METRICS).map(m => [m, 100, ...[]]).map(([m, v]) => [m, over?.[m] ?? v]));
const budgetOf = (targets = { reader: { page: "diary1", scenarios: Object.fromEntries(SCENARIOS.map(s => [s, limits()])) } }) =>
  ({ format: "jhw-speed-budget", version: 1, targets });
const summary = over => ({ firstPaintMs: 50, readableMs: 50, bytesToReadable: 50, bytesTotal: 50, requests: 5, largestImage: { path: "/img/a.jpg", bytes: 50 },
  cls: 0, failed: [], upscaled: [], ...over });
const measuredAll = over => ({ reader: Object.fromEntries(SCENARIOS.map(s => [s, summary(over)])) });

test("the repository's budget is valid and covers both targets", async () => {
  const b = await loadBudget();
  assert.deepEqual(Object.keys(b.targets).sort(), ["public", "reader"]);
  assert.ok(b.targets.public.pieces.length > 0);
  for (const t of Object.values(b.targets)) {
    assert.deepEqual(Object.keys(t.scenarios).sort(), [...SCENARIOS].sort());
    for (const l of Object.values(t.scenarios)) {
      assert.equal(l.upscaledImages, 0, "a scan drawn above true size is never budgeted");
      assert.ok(l.cls <= 0.1, "layout shift stays within the 'good' threshold");
    }
  }
  assert.ok(fs.readFileSync(BUDGET_FILE, "utf8").endsWith("\n"));
});

test("a malformed budget is refused with a reason", () => {
  assert.throws(() => validateBudget({}), BudgetError);
  assert.throws(() => validateBudget(budgetOf({})), /no targets/);
  assert.throws(() => validateBudget(budgetOf({ other: { page: "x", scenarios: {} } })), /unknown target/);
  const missing = budgetOf(); delete missing.targets.reader.scenarios["page-scan"];
  assert.throws(() => validateBudget(missing), /scenarios must be exactly/);
  const noMetric = budgetOf(); delete noMetric.targets.reader.scenarios.constellation.cls;
  assert.throws(() => validateBudget(noMetric), /limits must be exactly/);
  const neg = budgetOf(); neg.targets.reader.scenarios.constellation.requests = -1;
  assert.throws(() => validateBudget(neg), /not a limit/);
  const pub = budgetOf({ public: { page: "diary1", pieces: [], scenarios: budgetOf().targets.reader.scenarios } });
  assert.throws(() => validateBudget(pub), /pieces must list/);
  const badPiece = budgetOf({ public: { page: "diary1", pieces: ["../x"], scenarios: budgetOf().targets.reader.scenarios } });
  assert.throws(() => validateBudget(badPiece), /pieces must list/);
  assert.doesNotThrow(() => validateBudget(budgetOf()));
});

test("within budget: every row ok", () => {
  const rows = compare(budgetOf(), measuredAll());
  assert.equal(rows.length, SCENARIOS.length * Object.keys(METRICS).length);
  assert.ok(rows.every(r => r.ok));
});

test("a value over its limit fails that row only; equal to the limit passes", () => {
  const rows = compare(budgetOf(), measuredAll({ bytesTotal: 101, requests: 100 }));
  const bad = rows.filter(r => !r.ok);
  assert.deepEqual([...new Set(bad.map(r => r.metric))], ["bytesTotal"]);
  assert.equal(bad.length, SCENARIOS.length);
  assert.equal(bad[0].value, 101);
});

test("failed requests, upscaled images and the largest image are counted from the summary", () => {
  const rows = compare(budgetOf(), measuredAll({ failed: Array(101).fill({ path: "/x" }), upscaled: [], largestImage: { path: "/a", bytes: 101 } }));
  const bad = new Set(rows.filter(r => !r.ok).map(r => r.metric));
  assert.deepEqual([...bad].sort(), ["failedRequests", "largestImageBytes"]);
  const none = compare(budgetOf(), measuredAll({ largestImage: null }));
  assert.equal(none.find(r => r.metric === "largestImageBytes").value, 0);
});

test("a scenario that never became readable, or was not measured, fails", () => {
  const never = compare(budgetOf(), measuredAll({ readableMs: null }));
  assert.ok(never.filter(r => r.metric === "readableMs").every(r => !r.ok && r.value === null));
  const absent = compare(budgetOf(), { reader: {} });
  assert.ok(absent.every(r => !r.ok));
  assert.ok(compare(budgetOf(), {}).every(r => !r.ok));
});

test("the table marks rows over budget and is the same for the same rows", () => {
  const rows = compare(budgetOf(), measuredAll({ readableMs: 150, bytesTotal: 2048 }));
  const t = table(rows);
  assert.equal(t, table(rows));
  assert.match(t, /\| reader \| constellation \| readable \| 0\.15 s \| 0\.10 s \| OVER \|/);
  assert.match(t, /\| reader \| constellation \| bytes total \| 2 KB \| 0 KB \| OVER \|/);
  assert.match(t, /\| reader \| constellation \| requests \| 5 \| 100 \| ok \|/);
  assert.match(table(compare(budgetOf(), measuredAll({ readableMs: null }))), /\| readable \| never \|/);
});

test("the interpreter handed to the public build is an absolute path, found on PATH", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "speed-budget-path-"));
  try {
    const exe = path.join(dir, "python3");
    fs.writeFileSync(exe, "#!/bin/sh\n"); fs.chmodSync(exe, 0o755);
    fs.writeFileSync(path.join(dir, "plain"), ""); // not executable
    assert.equal(resolveExecutable("python3", dir), exe);
    assert.equal(resolveExecutable("plain", dir), null);
    assert.equal(resolveExecutable("missing", dir), null);
    assert.equal(resolveExecutable("./rel/py", dir), path.resolve("./rel/py"));
    assert.equal(pythonBin("python3", dir), exe);  // --python python3 resolves too
    assert.ok(path.isAbsolute(pythonBin(undefined, dir)));
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

test("a failed request is a network failure or an HTTP error, not the browser's favicon probe", () => {
  const got = failures([
    { url: "http://h/data/j.json", type: "Fetch", status: 200 },
    { url: "http://h/data/search.json", type: "Fetch", status: 404 },
    { url: "http://h/notes-layer.mjs", type: "Script", failed: "net::ERR_ABORTED" },
    { url: "http://h/img/a.jpg", type: "Image", status: 500 },
    { url: "http://h/favicon.ico", type: "Other", status: 404 },
    { url: "http://h/favicon.ico", type: "Image", status: 404 },
    { url: "http://h/r.json", type: "Fetch", status: 304 },
  ]);
  assert.deepEqual(got, [
    { path: "/data/search.json", error: "HTTP 404" },
    { path: "/notes-layer.mjs", error: "net::ERR_ABORTED" },
    { path: "/img/a.jpg", error: "HTTP 500" },
    { path: "/favicon.ico", error: "HTTP 404" },  // asked for by the page itself: counted
  ]);
});

test("the byte breakdown by kind adds up to the total, partial transfers included", () => {
  const reqs = [
    { url: "http://x/index.html", mime: "text/html", bytes: 100, done: true },
    { url: "http://x/img/p/a.jpg", mime: "image/jpeg", bytes: 400, done: true },
    // an image that received bytes and then failed: counted in the total and so under its kind
    { url: "http://x/img/p/b.jpg", bytes: 250, done: true, failed: "net::ERR_ABORTED" },
    // still open when measured: its bytes so far count too
    { url: "http://x/data/j.json", mime: "application/json", bytes: 30, done: false },
    { url: "http://x/never.js", bytes: 0, done: false },
  ];
  const { received, byKind } = byteBreakdown(reqs);
  assert.equal(received, 780);
  assert.deepEqual(byKind, { document: 100, image: 650, data: 30 });
  assert.equal(Object.values(byKind).reduce((a, b) => a + b, 0), received);
});

test("an unfinished request counts the bytes that came with its headers, and a finished one is not counted twice", () => {
  // headers only, still open (or failed later): the header bytes count
  const open = netBytes({ bytes: 0, done: false }, "Network.responseReceived", { response: { encodedDataLength: 320 } });
  assert.equal(open.bytes, 320);
  // body chunks add their own lengths on top of the headers
  netBytes(open, "Network.dataReceived", { encodedDataLength: 1000 });
  netBytes(open, "Network.dataReceived", { encodedDataLength: 500 });
  assert.equal(open.bytes, 1820);
  // the final total (headers included) replaces the running count
  netBytes(open, "Network.loadingFinished", { encodedDataLength: 1820 });
  assert.equal(open.bytes, 1820);
  open.done = true;
  netBytes(open, "Network.dataReceived", { encodedDataLength: 99 });
  assert.equal(open.bytes, 1820, "nothing is added once the request is done");
});
