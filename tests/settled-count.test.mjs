// The settled-count wait helper (issue #620), driven by an injected sequence of counts; no browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import {settledCount} from '../tools/settled_count.mjs';

const seq = counts => { let i = 0; return () => { const count = counts[Math.min(i++, counts.length - 1)]; return {count, names: Array.from({length: count}, (_, k) => 'control-' + k)}; }; };
const noSleep = () => Promise.resolve();

test('3, 3, 4, 4 settles at 4 when 4 are required', async () => {
  const r = await settledCount(seq([3, 3, 4, 4]), {min: 4, sleep: noSleep});
  assert.equal(r.count, 4);
});

test('a count that is always 3 fails and lists the controls found', async () => {
  await assert.rejects(settledCount(seq([3]), {min: 4, sleep: noSleep, what: 'the menu'}), e => {
    assert.match(e.message, /the menu did not settle at 4 or more within 5000 ms/);
    assert.match(e.message, /last count 3/);
    assert.match(e.message, /control-0; control-1; control-2/);
    return true;
  });
});

test('two equal reads that meet the minimum return at once', async () => {
  let sleeps = 0;
  const r = await settledCount(seq([5, 5]), {min: 4, sleep: () => { sleeps++; return Promise.resolve(); }});
  assert.equal(r.count, 5);
  assert.equal(sleeps, 1);
});

test('the limit is measured in the injected sleeps (100 ms apart, 5 s)', async () => {
  let slept = 0;
  await assert.rejects(settledCount(seq([0]), {min: 1, sleep: ms => { slept += ms; return Promise.resolve(); }}), /last count 0; found: none/);
  assert.equal(slept, 5000);
});

test('a count still changing never settles', async () => {
  let n = 0;
  await assert.rejects(settledCount(() => ({count: n++, names: []}), {min: 1, sleep: noSleep}), /did not settle/);
});
