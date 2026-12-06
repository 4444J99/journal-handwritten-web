#!/usr/bin/env node
// Speed budget for the reader and the public site (JHW #391).
//
//   node tools/speed_budget.mjs [--budget FILE] [--json-out FILE] [--chrome PATH] [--python PATH] [--keep-build DIR]
//
// Measures each target in tools/speed-budget.json with tools/perf_reader.mjs (headless Chrome on the
// throttled "slow phone" profile: 390x844 @3x, CPU 4x slower, 150 ms round trip, 1.6 Mbit/s down, cache
// disabled) and compares every scenario with its limits. Prints one table; exits 1 when any measured
// value is over its limit (or a scenario never became readable), 0 when all are within budget, 2 when the
// budget file is malformed.
//
// Targets:
//   reader  site/ as it is in the repository (the private reader).
//   public  a public build made for the measurement only: tools/build_public.py into a temporary
//           directory, with a temporary release list naming the budget's pieces. Nothing is written to
//           the repository and release/public.json is not read or changed.
//
// Metrics per scenario (perf_reader's summary): firstPaintMs (first contentful paint), readableMs,
// bytesToReadable, bytesTotal, requests, largestImageBytes, cls, failedRequests, upscaledImages.
//
// The limits are set by hand in tools/speed-budget.json from a measured run (docs/performance.md
// says how); this tool never rewrites them.
//
// The gate runs it through tests/speed-budget.test.mjs (ci_local.py suite "speed-budget").

import fsp from "node:fs/promises";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { measureSite, PROFILE } from "./perf_reader.mjs";
import { removeDirRobust } from "./cdp_client.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const REPO = path.resolve(HERE, "..");
export const BUDGET_FILE = path.join(HERE, "speed-budget.json");

/** name -> [label, unit, read(summary)] in report order. */
export const METRICS = {
  firstPaintMs: ["first paint", "ms", s => s.firstPaintMs],
  readableMs: ["readable", "ms", s => s.readableMs],
  bytesToReadable: ["bytes to readable", "B", s => s.bytesToReadable],
  bytesTotal: ["bytes total", "B", s => s.bytesTotal],
  requests: ["requests", "", s => s.requests],
  largestImageBytes: ["largest image", "B", s => (s.largestImage ? s.largestImage.bytes : 0)],
  cls: ["layout shift", "", s => s.cls],
  failedRequests: ["failed requests", "", s => (s.failed || []).length],
  upscaledImages: ["images above true size", "", s => (s.upscaled || []).length],
};
export const SCENARIOS = ["constellation", "page-scan", "page-words", "page-study"];

export class BudgetError extends Error {}

/** Throws BudgetError unless the budget names every metric for every scenario of every target. */
export function validateBudget(budget) {
  if (!budget || budget.format !== "jhw-speed-budget" || budget.version !== 1) throw new BudgetError('budget: expected "format": "jhw-speed-budget", "version": 1');
  const targets = budget.targets;
  if (!targets || typeof targets !== "object" || !Object.keys(targets).length) throw new BudgetError("budget: no targets");
  for (const [name, t] of Object.entries(targets)) {
    if (!["reader", "public"].includes(name)) throw new BudgetError(`budget: unknown target ${name}`);
    if (typeof t.page !== "string" || !t.page) throw new BudgetError(`budget: ${name}: page must name a page id`);
    if (name === "public" && (!Array.isArray(t.pieces) || !t.pieces.length || !t.pieces.every(p => typeof p === "string" && /^[A-Za-z0-9_-]+$/.test(p))))
      throw new BudgetError("budget: public: pieces must list the piece ids to build");
    const sc = t.scenarios || {};
    if (Object.keys(sc).sort().join() !== [...SCENARIOS].sort().join()) throw new BudgetError(`budget: ${name}: scenarios must be exactly ${SCENARIOS.join(", ")}`);
    for (const [s, limits] of Object.entries(sc)) {
      if (Object.keys(limits).sort().join() !== Object.keys(METRICS).sort().join()) throw new BudgetError(`budget: ${name} ${s}: limits must be exactly ${Object.keys(METRICS).join(", ")}`);
      for (const [m, v] of Object.entries(limits)) if (typeof v !== "number" || !Number.isFinite(v) || v < 0) throw new BudgetError(`budget: ${name} ${s} ${m}: not a limit`);
    }
  }
  return budget;
}

/** -> one row per target, scenario and metric, in budget order: {target, scenario, metric, value, limit, ok}.
 *  A scenario that never became readable, or is missing from the measurement, fails every metric. */
export function compare(budget, measured) {
  const rows = [];
  for (const [target, t] of Object.entries(budget.targets)) {
    for (const scenario of SCENARIOS) {
      const limits = t.scenarios[scenario], s = measured?.[target]?.[scenario];
      for (const metric of Object.keys(METRICS)) {
        const limit = limits[metric];
        const value = s ? METRICS[metric][2](s) : null;
        const ok = value !== null && value !== undefined && value <= limit;
        rows.push({ target, scenario, metric, value: value ?? null, limit, ok });
      }
    }
  }
  return rows;
}

function fmt(v, unit) {
  if (v === null || v === undefined) return "never";
  if (unit === "ms") return (v / 1000).toFixed(2) + " s";
  if (unit === "B") return Math.round(v / 1024).toLocaleString("en-US") + " KB";
  return String(v);
}

/** Markdown table of the rows; over-budget rows are marked OVER. Same rows, same text. */
export function table(rows) {
  const L = ["| Target | Scenario | Metric | Measured | Limit | |", "|---|---|---|---|---|---|"];
  for (const r of rows) {
    const [label, unit] = METRICS[r.metric];
    L.push(`| ${r.target} | ${r.scenario} | ${label} | ${fmt(r.value, unit)} | ${fmt(r.limit, unit)} | ${r.ok ? "ok" : "OVER"} |`);
  }
  return L.join("\n") + "\n";
}

/** A command name looked up on PATH, as an absolute path; a name with a directory part is returned resolved.
 *  null when nothing executable is found. */
export function resolveExecutable(name, envPath = process.env.PATH || "") {
  if (name.includes("/")) return path.resolve(name);
  for (const dir of envPath.split(path.delimiter)) {
    if (!dir) continue;
    const cand = path.join(dir, name);
    try { fs.accessSync(cand, fs.constants.X_OK); if (fs.statSync(cand).isFile()) return cand; } catch {}
  }
  return null;
}

/** The interpreter for the public build, as an absolute path (build_public.py checks the font
 *  interpreter with os.path.isfile, so a bare name would be refused): --python, else this
 *  checkout's .venv, else python3 on PATH. */
export function pythonBin(flag, envPath = process.env.PATH || "") {
  if (flag) return resolveExecutable(flag, envPath) || flag;
  const venv = path.join(REPO, ".venv", "bin", "python");
  if (fs.existsSync(venv)) return venv;
  return resolveExecutable("python3", envPath) || "python3";
}

/** Build the public site for `pieces` into `out` with a temporary release list. Throws with the build's output on failure. */
export async function buildPublic(out, pieces, { python } = {}) {
  const dir = await fsp.mkdtemp(path.join(os.tmpdir(), "speed-budget-release-"));
  try {
    const release = path.join(dir, "public.json");
    await fsp.writeFile(release, JSON.stringify({ pieces }) + "\n");
    const env = { ...process.env };
    if (!env.VERSFORMS_FONT_PYTHON) env.VERSFORMS_FONT_PYTHON = pythonBin(python);
    const p = spawnSync(pythonBin(python), [path.join(REPO, "tools", "build_public.py"), out, "--release", release], { env, encoding: "utf8", timeout: 600000 });
    if (p.status !== 0) throw new Error(`public build failed (${p.status}):\n${(p.stdout || "") + (p.stderr || "")}`);
    if (/WARNING: the embedded font was not renamed/.test(p.stdout || "")) throw new Error("public build could not rename the font; set VERSFORMS_FONT_PYTHON to a python with fontTools and brotli");
    return p.stdout;
  } finally { await removeDirRobust(dir); }
}

/** Measure every target of the budget. -> {target: summary}. */
export async function measureBudget(budget, { chrome, python, keepBuild, log = () => {} } = {}) {
  const measured = {};
  for (const [target, t] of Object.entries(budget.targets)) {
    let site = path.join(REPO, "site"), tmp = null;
    if (target === "public") {
      tmp = keepBuild ? path.resolve(keepBuild) : await fsp.mkdtemp(path.join(os.tmpdir(), "speed-budget-public-"));
      site = path.join(tmp, "site");
      await fsp.rm(site, { recursive: true, force: true });
      log(`building the public site for ${t.pieces.join(", ")}`);
      await buildPublic(site, t.pieces, { python });
    }
    try {
      log(`measuring ${target} (${site})`);
      const res = await measureSite({ site, pageId: t.page, chrome, log: m => log(`  ${m}`) });
      measured[target] = res.summary;
    } finally { if (tmp && !keepBuild) await removeDirRobust(tmp, { log }); }
  }
  return measured;
}

export async function loadBudget(file = BUDGET_FILE) {
  let budget;
  try { budget = JSON.parse(await fsp.readFile(file, "utf8")); } catch (e) { throw new BudgetError(`budget: cannot read ${file}: ${e.message}`); }
  return validateBudget(budget);
}

async function main() {
  const argv = process.argv.slice(2);
  const opt = (n, d) => { const i = argv.indexOf(n); return i >= 0 && argv[i + 1] !== undefined ? argv[i + 1] : d; };
  let budget;
  try { budget = await loadBudget(opt("--budget", BUDGET_FILE)); } catch (e) { console.error(e.message); process.exit(e instanceof BudgetError ? 2 : 1); }
  const measured = await measureBudget(budget, { chrome: opt("--chrome"), python: opt("--python"), keepBuild: opt("--keep-build"), log: m => process.stderr.write(m + "\n") });
  const rows = compare(budget, measured);
  if (opt("--json-out")) await fsp.writeFile(opt("--json-out"), JSON.stringify({ profile: PROFILE, measured, rows }, null, 2) + "\n");
  process.stdout.write(table(rows));
  const over = rows.filter(r => !r.ok);
  process.stdout.write(over.length ? `\nOVER BUDGET: ${over.length} value(s)\n` : "\nwithin budget\n");
  process.exit(over.length ? 1 : 0);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) main().catch(e => { console.error(e.stack || String(e)); process.exit(1); });
