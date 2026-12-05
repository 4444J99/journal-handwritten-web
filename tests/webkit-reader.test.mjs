// The reader in WebKit on phone viewports (issue #555): runs tools/verify_webkit.mjs with the webkit engine.
// Optional suite `webkit` of tools/ci_local.py (python3 tools/ci_local.py --only webkit). Skipped, with the reason,
// when Playwright or its WebKit build is missing (npm install --no-save playwright; npx playwright install webkit).
// A stand-in for Safari, not for the author's own iPhone check.
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const TOOL = join(dirname(fileURLToPath(import.meta.url)), '..', 'tools', 'verify_webkit.mjs');

test('the reader in WebKit: six phone viewports, light and dark, no sideways scroll, 44 px controls, menu by tap and Esc', { timeout: 600000 }, t => {
  const dir = mkdtempSync(join(tmpdir(), 'verify-webkit-'));
  try {
    const out = join(dir, 'report.json');
    const run = spawnSync(process.execPath, [TOOL, '--engine', 'webkit', '--json-out', out], { encoding: 'utf8', timeout: 540000 });
    const rep = JSON.parse(readFileSync(out, 'utf8'));
    if (run.status === 3) return t.skip(rep.skipped);
    assert.equal(rep.engine, 'webkit');
    assert.equal(rep.cells.length, 12, 'three widths x portrait and landscape x light and dark');
    for (const c of rep.cells) assert.deepEqual(c.reasons, [], c.id);
    assert.equal(rep.ok, true);
    assert.equal(run.status, 0, run.stderr.slice(0, 800));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
