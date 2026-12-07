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

// A built site is checked with its own _headers, not with headers made fresh from its page.
async function built(headers, t, edit = s => s) {
  const dir = await mkdtemp(join(tmpdir(), 'public-headers-built-'));
  try {
    const site = join(dir, 'site');
    await cp(join(ROOT, 'site'), site, { recursive: true });
    const page = await readFile(join(site, 'index.html'), 'utf8');
    await writeFile(join(site, 'index.html'), edit(page));
    const own = spawnSync('python3', [join(ROOT, 'tools', 'public_headers.py'), join(site, 'index.html')], { encoding: 'utf8' }).stdout;
    await writeFile(join(site, '_headers'), headers(own));
    return run(site);
  } finally { await rm(dir, { recursive: true, force: true }); }
}

test('a built site passes with its own matching _headers', async t => {
  const result = await built(h => h, t);
  if (result.status === 3) return t.skip(result.stdout.trim());
  assert.equal(result.status, 0, result.stdout + result.stderr);
});

test('a built site with no _headers rules for the page fails', async t => {
  const result = await built(() => '/sw.js\n  Cache-Control: no-cache\n', t);
  if (result.status === 3) return t.skip(result.stdout.trim());
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /no Content-Security-Policy header/);
});

test('a built site whose _headers carry a stale script hash fails', async t => {
  const result = await built(h => h.replace(/'sha256-[^']+'/, "'sha256-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='"), t);
  if (result.status === 3) return t.skip(result.stdout.trim());
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /content-security-policy violation/);
});

test('the blank shell of a build with nothing released loads under its _headers', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'public-headers-shell-'));
  try {
    const shell = spawnSync('python3', ['-c', 'import sys; sys.path.insert(0, "tools"); import build_public, public_headers; open(sys.argv[1] + "/index.html", "w").write(build_public.SHELL); open(sys.argv[1] + "/_headers", "w").write(public_headers.render(build_public.SHELL))', dir], { cwd: ROOT, encoding: 'utf8' });
    assert.equal(shell.status, 0, shell.stderr);
    const result = run(dir);
    if (result.status === 3) return t.skip(result.stdout.trim());
    assert.equal(result.status, 0, result.stdout + result.stderr);
  } finally { await rm(dir, { recursive: true, force: true }); }
});
