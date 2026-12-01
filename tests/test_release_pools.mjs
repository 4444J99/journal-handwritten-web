// Logic test for the Release tab pool helpers (JHW #28, #207). No DOM, no browser.
// It slices the real helper block out of studio/index.html and runs it in a vm,
// so the test exercises the code the page ships, not a copy.
//
//   node --test tests/test_release_pools.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(here, '..', 'studio', 'index.html'), 'utf8');
const begin = '/* release pool helpers begin */';
const end = '/* release pool helpers end */';
const i = html.indexOf(begin), j = html.indexOf(end);
assert.ok(i >= 0 && j > i, 'helper block markers not found in studio/index.html');
assert.equal(html.indexOf(begin, i + 1), -1, 'helper block appears more than once');

// POOLS is declared just above the block; take the page's own declaration.
const poolsLine = html.split('\n').find(l => l.startsWith('const POOLS = '));
assert.ok(poolsLine, 'POOLS declaration not found');

const ctx = vm.createContext({});
vm.runInContext(poolsLine + '\n' + html.slice(i + begin.length, j) +
  '\nthis.RESERVE_DROPPED = RESERVE_DROPPED; this.sortPoolChoices = sortPoolChoices; this.sortFilters = sortFilters;' +
  ' this.legacyReserveNote = legacyReserveNote; this.submissionEligible = submissionEligible;', ctx);
const { RESERVE_DROPPED, sortPoolChoices, sortFilters, legacyReserveNote, submissionEligible } = ctx;
const keys = list => [...list].map(([k]) => k);

test('the drop date is the decision date recorded in #207', () => {
  assert.equal(RESERVE_DROPPED, '2026-11-29');
});

test('new sorting offers Series and Archive only', () => {
  for (const cur of [undefined, '', 'unassigned', 'series', 'archive']) {
    assert.deepEqual(keys(sortPoolChoices(cur)), ['series', 'archive'], String(cur));
  }
});

test('a piece already in the Reserve keeps a visible Reserve button so it can be cleared', () => {
  assert.deepEqual(keys(sortPoolChoices('reserve')), ['series', 'reserve', 'archive']);
});

test('the Reserve filter appears only while some piece is still in it', () => {
  assert.deepEqual(keys(sortFilters(0)), ['unsorted', 'series', 'archive', 'all']);
  assert.deepEqual(keys(sortFilters(2)), ['unsorted', 'series', 'archive', 'reserve', 'all']);
  assert.match(sortFilters(1).find(([k]) => k === 'reserve')[1], /dropped/);
});

test('legacy Reserve pieces get a note saying they remain withheld', () => {
  const note = legacyReserveNote('reserve');
  assert.match(note, /2026-11-29/);
  assert.match(note, /withheld/);
  for (const p of ['series', 'archive', '', undefined]) assert.equal(legacyReserveNote(p), null);
});

test('submissions accept Series pieces and legacy Reserve pieces, not Archive or unsorted', () => {
  assert.equal(submissionEligible('series'), true);
  assert.equal(submissionEligible('reserve'), true);
  for (const p of ['archive', '', undefined, 'unassigned']) assert.equal(submissionEligible(p), false);
});

test('the page no longer asks for a Reserve quota or the Reserve-count decision', () => {
  assert.doesNotMatch(html, /aim 15/);
  assert.doesNotMatch(html, /dcard\('release-reserve-count'/);
  assert.doesNotMatch(html, /Track Reserve poems/);
});
