import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, cp, readFile, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const TOOL = join(ROOT, 'tools', 'verify_public_headers.mjs');
const run = site => spawnSync(process.execPath, [TOOL, '--site', site], { cwd: ROOT, encoding: 'utf8' });

test('the reader loads under the public headers with no content-security-policy violation at desktop and 390px', t => {
  const result = run(join(ROOT, 'site'));
  if (result.status === 3) return t.skip(result.stdout.trim());
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /PASS public headers desktop/);
  assert.match(result.stdout, /PASS public headers phone-390/);
});

// The headers are rendered from the page, so a new <script> would get its own hash; an inline event handler is
// never covered by a script hash, so it is the injected code the policy must refuse and the verifier must report.
test('a disallowed inline script is reported', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'public-headers-mutation-'));
  try {
    const site = join(dir, 'site');
    await cp(join(ROOT, 'site'), site, { recursive: true });
    const file = join(site, 'index.html');
    const source = await readFile(file, 'utf8');
    const changed = source.replace('<body', '<body onload="window.__injected=1"');
    assert.notEqual(changed, source, 'the mutation must change index.html');
    await writeFile(file, changed);
    const result = run(site);
    if (result.status === 3) return t.skip(result.stdout.trim());
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(result.stderr, /content-security-policy violation: script-src/);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
