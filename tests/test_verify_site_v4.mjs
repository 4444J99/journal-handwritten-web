// The site verifier (tools/verify_site.mjs) run against the real site/ in headless Chrome.
//
// It checks the merged-piece v4 fixes (docs/plan.md, "Merged piece v4 changes") as the reader is built now:
// the v4 toolbar items were replaced by the 2026-11-06 reader-menu decision and must be reported SUPERSEDED,
// never failed, and the menu that replaced them must pass. Every check the verifier exercises must pass, and
// the page must load without console errors, failed requests or wrong MIME types (.mjs layers included).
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

const here = dirname(fileURLToPath(import.meta.url));
const VERIFIER = join(here, '..', 'tools', 'verify_site.mjs');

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

const MUST_PASS = ['controls-hidden-rest', 'menu-opens', 'menu-esc', 'focus-exit-esc', 'focus-exit-tap',
  'buttons-pressed', 'zoom-cap', 'upright-close', 'strip-labels', 'theme-switch'];
const SUPERSEDED = ['controls-pointer-rest', 'controls-pointer-elsewhere', 'controls-margin', 'controls-autohide', 'controls-open-poem-hides'];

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
      assert.deepEqual(c.reasons, [], `${c.id}: ${c.reasons.join('; ')}`);
      assert.equal(c.facts.ready, true, `${c.id} never became ready`);
      assert.deepEqual(c.logErrors, [], `${c.id}: Log errors (wrong MIME type?)`);
      for (const k of MUST_PASS) assert.equal(c.checks[k]?.status, 'EXERCISED-PASS', `${c.id} ${k}: ${c.checks[k]?.observed}`);
      for (const k of SUPERSEDED) assert.equal(c.checks[k]?.status, 'SUPERSEDED', `${c.id} ${k}`);
      for (const [k, v] of Object.entries(c.checks)) assert.notEqual(v.status, 'EXERCISED-FAIL', `${c.id} ${k}: ${v.observed}`);
    }
    assert.equal(rep.ok, true);
    assert.equal(run.status, 0, run.err.slice(0, 800));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
