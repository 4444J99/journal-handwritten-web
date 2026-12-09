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

// Each mutation breaks the real worker; the verifier must fail in the browser, not in a text check.
async function mutated(replace, t) {
  const dir = await mkdtemp(join(tmpdir(), 'offline-reader-mutation-'));
  try {
    const site = join(dir, 'site');
    await cp(join(ROOT, 'site'), site, { recursive: true });
    const file = join(site, 'sw.js');
    const source = await readFile(file, 'utf8');
    const changed = replace(source);
    assert.notEqual(changed, source, 'the mutation must change sw.js');
    await writeFile(file, changed);
    const result = run(site);
    if (result.status === 3) return t.skip(result.stdout.trim());
    return result;
  } finally { await rm(dir, { recursive: true, force: true }); }
}

test('the browser check fails when the worker leaves index.html out of the precache', async t => {
  const result = await mutated(src => src.replace("  'index.html',\n", ''), t);
  if (!result) return;
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /FAIL offline reader desktop/);
});

test('the browser check fails when a reader module is missing from the precache', async t => {
  const result = await mutated(src => src.replace("  'piece-nav.mjs',\n", ''), t);
  if (!result) return;
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /same-origin requests failed offline: .*piece-nav\.mjs/);
});

// The optional precache fills in the background (#735). When it is slow, the verifier must wait for it before it goes
// offline; a wait that returns at once (an async predicate in page.waitForFunction, #744) reloads a half-filled cache.
test('the browser check waits for a slow optional precache before it goes offline', async t => {
  const result = await mutated(src => src.replace('(hit ? undefined : cache.add(file))',
    '(hit ? undefined : new Promise((resolve) => setTimeout(resolve, 1500)).then(() => cache.add(file)))'), t);
  if (!result) return;
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /PASS offline reader desktop/);
  assert.match(result.stdout, /PASS offline reader phone-390/);
});
