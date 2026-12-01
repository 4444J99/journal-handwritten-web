// site/puzzle-lock.mjs opens what tools/book_cipher.py lock seals (#53). Synthetic content only.
//
//   node --test tests/test_puzzle_lock.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { normalizeAnswer, unlock, unlockText, isLock } from '../site/puzzle-lock.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const venv = join(root, '.venv', 'bin', 'python');
const python = existsSync(venv) ? venv : 'python3';

function py(code) {
  const r = spawnSync(python, ['-c', code], { cwd: root, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout;
}

const SEAL = `
import sys, json; sys.path.insert(0, 'tools'); import book_cipher as bc
print(json.dumps(bc.lock('synthetic extra é'.encode(), "  You’ve  GOT—it! ", iterations=100000)))
`;

test('opens an envelope the Python tool sealed', async () => {
  const env = JSON.parse(py(SEAL));
  assert.ok(isLock(env));
  assert.equal(await unlockText(env, "you've got it"), 'synthetic extra é');
  assert.equal(await unlock(env, 'something else'), null);
  assert.equal(await unlock(env, '  '), null);
});

test('normalisation matches the Python rule', () => {
  const samples = ["  The Right  ANSWER! ", "You’ve  GOT—it", "ＡＢＣ 12", "Straße café", "ΟΔΟΣ"];
  const want = JSON.parse(py(`import sys, json; sys.path.insert(0, 'tools'); import book_cipher as bc; print(json.dumps([bc.norm_answer(s) for s in ${JSON.stringify(samples)}]))`));
  assert.deepEqual(samples.map(normalizeAnswer), want);
});

test('refuses what is not a lock', async () => {
  assert.equal(isLock({ v: 1, kdf: 'PBKDF2-SHA256', aead: 'AES-256-GCM', iter: 10, salt: '', iv: '', ct: '' }), false);
  await assert.rejects(unlock({ v: 2 }, 'x'));
});
