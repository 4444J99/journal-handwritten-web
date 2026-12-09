// Reader visual-state checks (workforce issue #721, docs/asks.md #19): unfold dimming,
// the theme-switch frame, version-strip labels and version-stack peel, run headless
// against a synthetic placeholder fixture with zero poem text. Spawns
// tools/verify_reader_visuals.mjs in headless Chromium. Skipped, with the reason,
// when Playwright or its Chromium is missing.
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { createVisualsServer } from '../tools/verify_reader_visuals.mjs';

const require = createRequire(import.meta.url);
const TOOL = join(dirname(fileURLToPath(import.meta.url)), '..', 'tools', 'verify_reader_visuals.mjs');

let chromium = null;
try { ({ chromium } = require('playwright')); } catch { chromium = null; }

test('visuals verifier server returns 204 for /favicon.ico and serves synthetic reader assets', async () => {
  const server = createVisualsServer();
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = 'http://127.0.0.1:' + server.address().port;
  try {
    const fav = await fetch(base + '/favicon.ico');
    assert.equal(fav.status, 204);

    const html = await fetch(base + '/site/index.html');
    assert.equal(html.status, 200);
    assert.match(html.headers.get('content-type') || '', /text\/html/);

    const data = await fetch(base + '/site/data/j.json');
    assert.equal(data.status, 200);
    const json = await data.json();
    assert.equal(json.prov?.commit, 'synthetic');

    const atlas = await fetch(base + '/site/img/a/k0.jpg');
    assert.equal(atlas.status, 200);
    assert.equal(atlas.headers.get('content-type'), 'image/png');

    const scans = await fetch(base + '/site/data/scans.json');
    assert.equal(scans.status, 204);

    const missing = await fetch(base + '/site/nonexistent-visuals-check.js');
    assert.equal(missing.status, 404);
  } finally {
    await new Promise(resolve => server.close(resolve));
  }
});

test('reader visual-state checks: unfold dimming, theme switch, version-strip labels, version-stack peel (issue #721)', { timeout: 300000 }, t => {
  if (!chromium) return t.skip('playwright not installed');
  const dir = mkdtempSync(join(tmpdir(), 'reader-visual-'));
  try {
    const out = join(dir, 'report.json');
    const run = spawnSync(process.execPath, [TOOL, '--engine', 'chromium', '--out', join(dir, 'evidence'), '--json-out', out], { encoding: 'utf8', timeout: 240000 });
    if (run.status !== 0) {
      let reason = '';
      if (existsSync(out)) {
        try {
          const rep = JSON.parse(readFileSync(out, 'utf8'));
          reason = (rep.error || '').split('\n').map(s => s.trim()).find(Boolean) || '';
        } catch {}
      }
      if (!reason && run.stderr) reason = run.stderr.split('\n').map(s => s.trim()).find(Boolean) || '';
      if (!reason && run.error) reason = run.error.message;
      assert.fail('verifier exited ' + run.status + (reason ? ': ' + reason : '') + (run.stderr ? '\n' + run.stderr.slice(0, 1200) : ''));
    }
    const rep = JSON.parse(readFileSync(out, 'utf8'));
    if (rep.skipped) return t.skip(rep.skipped);
    assert.equal(rep.pass, true, rep.error || 'verifier did not pass');
    for (const c of rep.checks) assert.ok(c.pass, c.name + ': ' + (c.detail || ''));
    assert.deepEqual(rep.pageErrors, [], 'browser script errors: ' + JSON.stringify(rep.pageErrors));
    assert.deepEqual(rep.assetErrors, [], 'missing reader assets: ' + JSON.stringify(rep.assetErrors));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
