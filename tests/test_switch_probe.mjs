// Arrangement-switch probe and its lab harness (issue #13): the pure parts always, the browser run when a Chrome exists.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {parseArgs, findChrome, measure, withReader, waitBooted} from '../tools/measure_switches.mjs';

const require = createRequire(import.meta.url);
const probe = require('../tools/switch_probe.js');

test('plan visits every content in every arrangement on each pass, one change per switch', () => {
  const ops = probe.plan({c: 'lines', a: 'poem'}, 2);
  for (const pass of [1, 2]) {
    const seen = new Set(ops.filter(o => o.pass === pass).map(o => o.to));
    for (const c of probe.CONTENTS) for (const a of probe.ARRS) {
      if (pass === 1 && c === 'lines' && a === 'poem') continue; // the start state itself
      assert.ok(seen.has(c + '-' + a), `pass ${pass} misses ${c}-${a}`);
    }
  }
  let cur = 'lines-poem';
  for (const o of ops) {
    assert.equal(o.from, cur, 'switches chain from the state the previous one reached');
    const [fc, fa] = o.from.split('-'), [tc, ta] = o.to.split('-');
    assert.equal(o.to, o.c + '-' + o.a);
    if (o.kind === 'content') { assert.notEqual(fc, tc); assert.equal(fa, ta); }
    else { assert.equal(o.kind, 'arrangement'); assert.equal(fc, tc); assert.notEqual(fa, ta); }
    cur = o.to;
  }
  assert.equal(ops.length, 30);
  assert.equal(probe.plan({c: 'type', a: 'spiral'}, 1).filter(o => o.kind === 'content').length, 4);
});

test('plan refuses an unknown start state or pass count', () => {
  assert.throws(() => probe.plan({c: 'words', a: 'poem'}, 1), /unknown start/);
  assert.throws(() => probe.plan({c: 'lines', a: 'grid'}, 1), /unknown start/);
  assert.throws(() => probe.plan(null, 1), /unknown start/);
  assert.throws(() => probe.plan({c: 'lines', a: 'poem'}, 0), /positive integer/);
  assert.throws(() => probe.plan({c: 'lines', a: 'poem'}, 1.5), /positive integer/);
});

test('frameGaps reports the longest gap and the gaps over the slow-frame limit', () => {
  assert.deepEqual(probe.frameGaps([0, 16, 33, 150, 166, 300], 50), {maxFrameGapMs: 134, slowFrames: 2});
  assert.deepEqual(probe.frameGaps([5], 50), {maxFrameGapMs: 0, slowFrames: 0});
  assert.deepEqual(probe.frameGaps([], 50), {maxFrameGapMs: 0, slowFrames: 0});
});

const rec = (to, extra = {}) => ({pass: 1, kind: 'arrangement', from: 'x-poem', to, applyMs: 10, maxFrameGapMs: 20, slowFrames: 0, longestTaskMs: null, syncLayouts: 0, workerFallbacks: 0, ...extra});

test('summarize passes clean switches and groups the worst figures by arrangement', () => {
  const s = probe.summarize([rec('lines-spiral', {maxFrameGapMs: 40, applyMs: 7}), rec('lines-spiral', {maxFrameGapMs: 25, slowFrames: 1}), rec('lines-poem')]);
  assert.equal(s.ok, true);
  assert.equal(s.switches, 3);
  assert.deepEqual(s.byArrangement.spiral, {switches: 2, worstFrameGapMs: 40, worstApplyMs: 10, slowFrames: 1});
  assert.deepEqual(s.worst, {to: 'lines-spiral', pass: 1, maxFrameGapMs: 40});
  assert.deepEqual(s.failures, []);
});

test('summarize fails on main-thread layouts, worker fallbacks, unapplied switches and, when asked, long frame gaps', () => {
  const records = [rec('type-spiral', {syncLayouts: 1}), rec('type-poem', {workerFallbacks: 2, syncLayouts: 2}), {pass: 2, kind: 'content', from: 'a-poem', to: 'pages-poem', error: 'not applied within 15000 ms'}, rec('unfold-scatter', {maxFrameGapMs: 120})];
  const loose = probe.summarize(records);
  assert.equal(loose.ok, false);
  assert.equal(loose.syncLayouts, 3);
  assert.equal(loose.workerFallbacks, 2);
  assert.deepEqual(loose.failures.map(f => f.reason), ['main-thread layout (1)', 'main-thread layout (2)', 'worker fallback (2)', 'not applied within 15000 ms']);
  const strict = probe.summarize(records, {maxStallMs: 100});
  assert.equal(strict.failures.at(-1).reason, 'frame gap 120 ms > 100 ms');
  assert.equal(probe.summarize([rec('unfold-scatter', {maxFrameGapMs: 120})], {maxStallMs: 200}).ok, true);
});

test('measure_switches parses its options and refuses bad ones', () => {
  const d = parseArgs([]);
  assert.equal(d.phone, false); assert.equal(d.cpu, 1); assert.equal(d.passes, 2); assert.equal(d.maxStallMs, null);
  assert.match(d.html, /site[\\/]index\.html$/);
  const o = parseArgs(['--phone', '--cpu', '4', '--passes', '1', '--max-stall-ms', '120']);
  assert.deepEqual([o.phone, o.cpu, o.passes, o.maxStallMs], [true, 4, 1, 120]);
  assert.throws(() => parseArgs(['--cpu', '0.5']), /--cpu needs a number >= 1/);
  assert.throws(() => parseArgs(['--passes', '1.5']), /whole number/);
  assert.throws(() => parseArgs(['--passes']), /needs a value/);
  assert.throws(() => parseArgs(['--fast']), /unknown option --fast/);
});

test('findChrome prefers an explicit path that exists and returns null when none does', () => {
  assert.equal(findChrome(process.execPath, {}), process.execPath);
  const none = findChrome('/nonexistent/chrome', {CHROME_BIN: '/nonexistent/too'});
  assert.ok(none === null || typeof none === 'string');
});

const chrome = findChrome(null);
test('every switch in the real reader is worker-made: no main-thread layout, no worker fallback (PR #178 guard)', {skip: chrome ? false : 'no Chrome found (set CHROME_BIN)', timeout: 240000}, async () => {
  const report = await measure({...parseArgs(['--passes', '1']), chrome});
  assert.deepEqual(report.lab.pageErrors, []);
  assert.equal(report.summary.switches, 14);
  assert.equal(report.records.filter(r => r.error).length, 0, JSON.stringify(report.summary.failures));
  assert.equal(report.summary.syncLayouts, 0, JSON.stringify(report.records.filter(r => r.syncLayouts)));
  assert.equal(report.summary.workerFallbacks, 0);
  assert.equal(report.summary.ok, true);
  for (const r of report.records) {
    assert.ok(r.applyMs >= 0 && r.maxFrameGapMs >= 0 && Number.isInteger(r.slowFrames));
    assert.equal(r.longestTaskMs === null || r.longestTaskMs >= 0, true);
  }
});

test('a switch made while the data is still loading is honoured at boot, not crashed on (empty cached layout)', {skip: chrome ? false : 'no Chrome found (set CHROME_BIN)', timeout: 120000}, async () => {
  const html = process.env.SWITCH_PROBE_HTML || parseArgs([]).html;
  await withReader({...parseArgs(['--phone']), html, chrome, dataDelayMs: 2500}, async (ev, errors) => {
    await ev(`new Promise(r => { const t = setInterval(() => window.__jc ? (clearInterval(t), r(1)) : 0, 20); })`);
    assert.notEqual(await ev('__jc.booted'), true, 'the data is held back, so the reader must not have booted yet');
    await ev(`__jc.setState('lines', 'scatter', {reroll: true}), true`);
    await waitBooted(ev, 60000);
    assert.deepEqual(errors, []);
    assert.equal(await ev('__jc.state'), 'lines-scatter', 'the early choice is kept');
    assert.notEqual(await ev('__jc.layoutSig()'), 0, 'the arrangement is laid out from the real items');
    assert.equal(await ev('Number.isFinite(__jc.cam.x) && Number.isFinite(__jc.cam.s) && __jc.cam.s > 0'), true, 'boot reached the camera');
  });
});

// Review finding on #320 (fixed by #385): the baseline frame painted before the request is kept, so a
// synchronous stall inside setState() is the gap from it to the next frame and cannot drop out of the record.
// The frames and the stall run on a controlled clock, so host timer delays cannot change the gaps.
test('run counts a stall at the very start of a switch', async () => {
  const g = globalThis;
  const perf = Object.getOwnPropertyDescriptor(g, 'performance');
  const saved = {raf: g.requestAnimationFrame, jc: g.__jc};
  let now = 1000, state = 'lines-poem', calls = 0;
  Object.defineProperty(g, 'performance', {value: {now: () => now}, configurable: true, writable: true});
  g.requestAnimationFrame = cb => setTimeout(() => { now += 16; cb(now); }, 0);
  g.__jc = {
    booted: true, side: 'canvas', seed: 1, stats: {syncLayouts: 0, workerFallbacks: 0},
    get state() { return state; },
    setState(c, a) { if (calls++ === 0) now += 150; state = c + '-' + a; },   // a 150 ms synchronous stall
  };
  try {
    const r = await probe.run({passes: 1, tailMs: 0, maxStallMs: 100});
    assert.equal(r.records.length, probe.plan({c: 'lines', a: 'poem'}, 1).length);
    assert.equal(r.records[0].maxFrameGapMs, 166, 'baseline frame to the next: the 150 ms stall plus one frame');
    assert.equal(r.summary.ok, false);
    assert.ok(r.summary.failures.some(f => f.to === r.records[0].to && /frame gap/.test(f.reason)));
    for (const x of r.records.slice(1)) assert.equal(x.maxFrameGapMs, 16, 'the other switches run at frame rate');
  } finally {
    Object.defineProperty(g, 'performance', perf);
    g.requestAnimationFrame = saved.raf;
    if (saved.jc === undefined) delete g.__jc; else g.__jc = saved.jc;
  }
});
