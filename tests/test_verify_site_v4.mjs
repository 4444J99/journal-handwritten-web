// The site verifier (tools/verify_site.mjs) run against the real site/ in headless Chrome.
//
// It checks the merged-piece v4 fixes (docs/plan.md, "Merged piece v4 changes") as the reader is built now,
// with the menu that replaced the v4 bar (2026-11-06 decision). The listed checks must be exercised and pass,
// no check may fail, and the page must load without console errors, failed requests or wrong MIME types.
//
// Needs a Chrome or Chromium: CHROME_BIN, else the pre-installed /opt/pw-browsers/chromium, else the newest
// headless shell in the Playwright cache. Without one the test is skipped and says so.
//
//   node --test tests/test_verify_site_v4.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { judgeUnfoldDim, judgeCanvasTiles, judgeThemeFrame } from '../tools/site_v4_render_probes.mjs';
import { waitForStackReadingSettle } from '../tools/site_v4_probes.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const VERIFIER = join(here, '..', 'tools', 'verify_site.mjs');
const SITE = join(here, '..', 'site', 'index.html');

test('the stack-reading probe retries the complete interaction after a cold-cell failure', () => {
  const verifier = readFileSync(VERIFIER, 'utf8');
  const runCalls = verifier.match(/await stackReadingRun\(\)/g) || [];
  assert.equal(runCalls.length, 2, 'the probe must make one initial attempt and one failure retry');
  assert.match(verifier, /if \(status === "EXERCISED-FAIL"\)[\s\S]*await stackReadingRun\(\)[\s\S]*first attempt:/);
});

test('the canvas-tiles probe retries once after an exercised failure', () => {
  const verifier = readFileSync(VERIFIER, 'utf8');
  const runCalls = verifier.match(/await canvasTilesRun\(\)/g) || [];
  assert.equal(runCalls.length, 2, 'the probe must make one initial attempt and one failure retry');
  assert.match(verifier, /canvasTilesRun[\s\S]*if \(status === "EXERCISED-FAIL"\)[\s\S]*await canvasTilesRun\(\)[\s\S]*first attempt:/);
  assert.match(verifier, /status = retryStatus === "EXERCISED-PASS" \? retryStatus : "EXERCISED-FAIL"/, 'an inconclusive retry must not replace the first exercised failure');
});

test('the stack-reading probe waits for the opening camera flight to settle and reports a timeout', async () => {
  let reads = 0;
  const sleeps = [];
  const settled = await waitForStackReadingSettle(
    async () => ++reads === 3,
    async ms => { sleeps.push(ms); },
    { attempts: 5, intervalMs: 17 }
  );
  assert.deepEqual(settled, { settled: true, attempts: 3 });
  assert.deepEqual(sleeps, [17, 17]);

  reads = 0;
  sleeps.length = 0;
  const timedOut = await waitForStackReadingSettle(
    async () => { reads++; return false; },
    async ms => { sleeps.push(ms); },
    { attempts: 4, intervalMs: 11 }
  );
  assert.deepEqual(timedOut, { settled: false, attempts: 4 });
  assert.equal(reads, 4);
  assert.deepEqual(sleeps, [11, 11, 11]);
});

// Issue #583: a touch drag that begins while the browser is already scrolling gives a non-cancelable touchmove; calling
// preventDefault on it makes Chrome log "Ignored attempt to cancel a touchmove event", which the verifier counts as a Log error.
test('the canvas touchmove guard only cancels cancelable events', () => {
  const site = readFileSync(join(here, '..', 'site', 'index.html'), 'utf8');
  const line = site.split('\n').find(l => l.startsWith('document.addEventListener("touchmove"'));
  assert.ok(line, 'touchmove guard not found');
  assert.match(line, /e\.cancelable && \(e\.touches\.length > 1 \|\| e\.target === cv\)/);
});

// Review findings on #592: the retry must not add a second wheel counter, and a pipe in a reason must not split a table cell.
test('the wheel counter is installed once and reasons are pipe-escaped in the Cells table', () => {
  const v = readFileSync(VERIFIER, 'utf8');
  assert.match(v, /if\(!window\.__wheelCounter\)\{window\.__wheelCounter=/);
  assert.equal((v.match(/addEventListener\("wheel"/g) || []).length, 1);
  assert.match(v, /c\.reasons\.join\("; "\)\.replace\(\/\\\|\/g, "\\\\\|"\)/);
});

function chromeBin() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  if (existsSync('/opt/pw-browsers/chromium')) return '/opt/pw-browsers/chromium';
  const base = join(homedir(), '.cache', 'ms-playwright');
  try {
    const hits = readdirSync(base).filter(d => d.startsWith('chromium_headless_shell-')).sort();
    if (hits.length) {
      const bin = join(base, hits[hits.length - 1], 'chrome-headless-shell-linux64', 'chrome-headless-shell');
      if (existsSync(bin)) return bin;
    }
  } catch {}
  const mac = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  return existsSync(mac) ? mac : null;
}

const MUST_PASS = ['menu-closed-rest', 'menu-opens-tap', 'menu-close-button', 'menu-close-esc', 'menu-close-outside',
  'menu-open-poem', 'focus-exit-esc', 'focus-exit-tap', 'buttons-pressed', 'zoom-cap', 'upright-close', 'stack-reading', 'strip-labels',
  'theme-switch', 'unfold-own-lines', 'canvas-tiles', 'canvas-theme-frame'];

test('the v4 site verifier passes on site/ at desktop and phone sizes, light and dark', { timeout: 600000 }, async (t) => {
  const chrome = chromeBin();
  if (!chrome) return t.skip('no Chrome or Chromium here; set CHROME_BIN');
  const dir = mkdtempSync(join(tmpdir(), 'verify-site-v4-'));
  try {
    const jsonOut = join(dir, 'report.json');
    const run = await new Promise((resolve, reject) => {
      const child = spawn(process.execPath, [VERIFIER, '--scratch', join(dir, 'scratch'), '--chrome', chrome, '--json-out', jsonOut],
        { stdio: ['ignore', 'ignore', 'pipe'] });
      let err = '';
      child.stderr.on('data', d => { err += d; });
      child.on('close', status => resolve({ status, err }));
      child.on('error', reject);
    });
    assert.ok(existsSync(jsonOut), 'no report written: ' + run.err.slice(0, 800));
    const rep = JSON.parse(readFileSync(jsonOut, 'utf8'));
    assert.deepEqual(rep.cells.map(c => c.id), ['desktop-light', 'desktop-dark', 'mobile-light', 'mobile-dark']);
    for (const c of rep.cells) {
      // Name each failed check with the verifier's own observation, so a CI log shows why (issue #583), not just which check.
      const failed = Object.entries(c.checks).filter(([, v]) => v.status === 'EXERCISED-FAIL').map(([k, v]) => `${k}: ${v.observed}`);
      assert.deepEqual(c.reasons, [], `${c.id}: ${c.reasons.join('; ')}` + (failed.length ? ` | observed: ${failed.join(' | ')}` : ''));
      assert.equal(c.facts.ready, true, `${c.id} never became ready`);
      assert.deepEqual(c.logErrors, [], `${c.id}: Log errors (wrong MIME type?)`);
      for (const k of MUST_PASS) assert.equal(c.checks[k]?.status, 'EXERCISED-PASS', `${c.id} ${k}: ${c.checks[k]?.observed}`);
      for (const [k, v] of Object.entries(c.checks)) assert.notEqual(v.status, 'EXERCISED-FAIL', `${c.id} ${k}: ${v.observed}`);
    }
    assert.equal(rep.ok, true);
    assert.equal(run.status, 0, run.err.slice(0, 800));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// The verdicts of tools/site_v4_render_probes.mjs on made-up probe results: each pass and each failure it must tell apart.
test('the frame probes judge dimmed own lines, blank tiles and a missing held frame', () => {
  const unfold = { error: null, focusKind: 'p', focusPi: 3, focusF: 1, zoomBack: 1 };
  assert.equal(judgeUnfoldDim({ ...unfold, own: [1, 1], other: [0.22] })[0], 'EXERCISED-PASS');
  assert.equal(judgeUnfoldDim({ ...unfold, own: [0.22, 1], other: [0.22] })[0], 'EXERCISED-FAIL');
  assert.equal(judgeUnfoldDim({ ...unfold, own: [1], other: [] })[0], 'NOT-EXERCISED');
  assert.equal(judgeUnfoldDim({ ...unfold, own: [], other: [0.22] })[0], 'NOT-EXERCISED');
  assert.equal(judgeUnfoldDim({ error: 'no page' })[0], 'NOT-EXERCISED');

  const tiles = { error: null, state: 'lines-poem', camS: 0.24, tileMaxS: 0.3, cells: 30, inked: 20, short: [], blankTiles: [], tilesChecked: 50, composedInFirstFrame: 2, pendingAfter: false };
  assert.equal(judgeCanvasTiles(tiles)[0], 'EXERCISED-PASS');
  assert.equal(judgeCanvasTiles({ ...tiles, short: [{ tx: 0, ty: 0, ref: 900, drawn: 0 }] })[0], 'EXERCISED-FAIL');
  assert.equal(judgeCanvasTiles({ ...tiles, blankTiles: ['1,1: composed 0px, drawn 500px'] })[0], 'EXERCISED-FAIL');
  assert.equal(judgeCanvasTiles({ ...tiles, camS: 0.9 })[0], 'NOT-EXERCISED');
  assert.equal(judgeCanvasTiles({ ...tiles, inked: 0 })[0], 'NOT-EXERCISED');

  const theme = { error: null, before: { dark: false, side: 'canvas', motion: true }, n: 40, veilSeen: true, gone: true, switched: true, fadeSeen: true,
    pendingWithoutFullVeil: 0, pendingSamples: 12, veilVsBefore: 1.2, canvasVsBefore: 140 };
  assert.equal(judgeThemeFrame(theme)[0], 'EXERCISED-PASS');
  assert.equal(judgeThemeFrame({ ...theme, veilSeen: false })[0], 'EXERCISED-FAIL');
  assert.equal(judgeThemeFrame({ ...theme, veilVsBefore: 60 })[0], 'EXERCISED-FAIL');
  assert.equal(judgeThemeFrame({ ...theme, pendingWithoutFullVeil: 3 })[0], 'EXERCISED-FAIL');
  assert.equal(judgeThemeFrame({ ...theme, fadeSeen: false })[0], 'EXERCISED-FAIL');
  assert.equal(judgeThemeFrame({ ...theme, switched: false })[0], 'NOT-EXERCISED');
});
