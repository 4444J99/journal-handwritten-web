import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, cp, readFile, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const TOOL = join(ROOT, 'tools', 'verify_sw_update.mjs');
const run = site => spawnSync(process.execPath, [TOOL, '--site', site], { cwd: ROOT, encoding: 'utf8' });

test('a returning visitor gets the new release and the old cache is deleted, online and offline', t => {
  const result = run(join(ROOT, 'site'));
  if (result.status === 3) return t.skip(result.stdout.trim());
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /PASS sw update online/);
  assert.match(result.stdout, /PASS sw update offline/);
});

test('the browser check fails when activate keeps the old cache', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'sw-update-mutation-'));
  try {
    const site = join(dir, 'site');
    await cp(join(ROOT, 'site'), site, { recursive: true });
    const file = join(site, 'sw.js');
    const source = await readFile(file, 'utf8');
    const changed = source.replace('keys.filter((key) => key !== CACHE_VERSION)', 'keys.filter(() => false)');
    assert.notEqual(changed, source, 'the mutation must change sw.js');
    await writeFile(file, changed);
    const result = run(site);
    if (result.status === 3) return t.skip(result.stdout.trim());
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(result.stderr, /FAIL sw update after the update only .*may remain/);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
