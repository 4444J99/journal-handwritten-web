import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, cp, readFile, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const TOOL = join(ROOT, 'tools', 'verify_offline_reader.mjs');
const run = site => spawnSync(process.execPath, [TOOL, '--site', site], { cwd: ROOT, encoding: 'utf8' });

test('reader reloads offline at desktop and 390px phone sizes', t => {
  const result = run(join(ROOT, 'site'));
  if (result.status === 3) return t.skip(result.stdout.trim());
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /PASS offline reader desktop/);
  assert.match(result.stdout, /PASS offline reader phone-390/);
});

test('verifier rejects a worker that omits index.html from its precache', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'offline-reader-mutation-'));
  try {
    const site = join(dir, 'site');
    await cp(join(ROOT, 'site'), site, { recursive: true });
    const file = join(site, 'sw.js');
    await writeFile(file, (await readFile(file, 'utf8')).replace("  'index.html',\n", ''));
    const result = run(site);
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(result.stderr, /PRECACHE must include index\.html/);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
