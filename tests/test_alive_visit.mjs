// The alive prototype's permission-free visit variation (proto/alive/visit.mjs, README "Every visit different").
// Unit tests for the pure mapping, then the prototype in headless Chromium: a seeded load keeps the neutral
// parameters, a free load varies with clock, calendar and return visits, a tap on a word releases that word's own
// crops outside the column, and opt-in tilt stays inside half the keep-out margin. No poem text is read or printed.
// The browser part is skipped, visibly, when Playwright or its Chromium is missing.
import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import silentBrowser from '../tools/silent_browser.cjs';
import * as V from '../proto/alive/visit.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(import.meta.url);

function memStore(init = {}) {
  const m = new Map(Object.entries(init));
  return { m, get: k => (m.has(k) ? m.get(k) : null), set: (k, v) => { m.set(k, v); } };
}
const q = s => new URLSearchParams(s);

// ------------------------------------------------------------------ unit
test('neutral context gives exactly the prototype\'s earlier constants', () => {
  const p = V.params(V.contextFrom());
  assert.deepEqual(p, { cap: 400, ramp: 12, mix: { line: 0.18, word: 1 - 0.18 - 0.30, glyph: 0.30 }, lifeScale: 1, tilt: 0.9 });
  // the kind split is the old one at its boundaries
  assert.equal(V.pickKind(p.mix, 0.1799), 'line');
  assert.equal(V.pickKind(p.mix, 0.18), 'word');
  assert.equal(V.pickKind(p.mix, 0.6999), 'word');
  assert.equal(V.pickKind(p.mix, 0.70), 'glyph');
});

test('clock: denser and quicker by day, sparser and slower at night, within bounds', () => {
  const day = V.params(V.contextFrom({ hour: 13 })), night = V.params(V.contextFrom({ hour: 1 }));
  assert.equal(day.cap, 480); assert.equal(night.cap, 320);
  assert.ok(day.ramp < 12 && night.ramp > 12);
  assert.ok(Math.abs(day.lifeScale - 0.8) < 1e-12 && Math.abs(night.lifeScale - 1.2) < 1e-12);
  for (let h = 0; h <= 24; h += 0.25) {
    const p = V.params(V.contextFrom({ hour: h }));
    assert.ok(p.cap >= 320 && p.cap <= 480, `cap at ${h}`);
  }
});

test('calendar: wider rotation in summer than in winter', () => {
  assert.ok(Math.abs(V.seasonPhase(172) - 1) < 1e-12);
  assert.ok(V.seasonPhase(355) < -0.99);
  const summer = V.params(V.contextFrom({ doy: 172 })), winter = V.params(V.contextFrom({ doy: 355 }));
  assert.ok(summer.tilt > 0.9 && winter.tilt < 0.9);
  assert.ok(summer.tilt <= 0.9 * 1.3 + 1e-12 && winter.tilt >= 0.9 * 0.7 - 1e-12);
});

test('return visits shift weight from whole lines toward glyphs; the mix always sums to one', () => {
  let prev = null;
  for (const visit of [1, 2, 5, 13, 40]) {
    const m = V.params(V.contextFrom({ visit })).mix;
    assert.ok(Math.abs(m.line + m.word + m.glyph - 1) < 1e-12);
    assert.ok(m.line > 0 && m.glyph < 1);
    if (prev) { assert.ok(m.line <= prev.line); assert.ok(m.glyph >= prev.glyph); }
    prev = m;
  }
  const far = V.params(V.contextFrom({ visit: 13 })).mix;
  assert.ok(Math.abs(far.line - 0.09) < 1e-12 && Math.abs(far.glyph - 0.39) < 1e-12);
  assert.deepEqual(V.params(V.contextFrom({ visit: 13 })).mix, V.params(V.contextFrom({ visit: 500 })).mix);
});

test('dwell leaves the first minute untouched and then calms the field up to 1.5x lifetime', () => {
  assert.equal(V.dwellFactor(0), 1);
  assert.equal(V.dwellFactor(59.9), 1);
  assert.ok(V.dwellFactor(120) > 1 && V.dwellFactor(120) < 1.5);
  assert.equal(V.dwellFactor(V.DWELL_START + V.DWELL_SPAN), 1.5);
  assert.equal(V.dwellFactor(10000), 1.5);
});

test('countVisit: a new visit only after the gap; corrupt, missing or throwing storage is survived', () => {
  const st = memStore();
  const t0 = Date.UTC(2026, 11, 1, 12);
  assert.equal(V.countVisit(st, t0), 1);
  assert.equal(V.countVisit(st, t0 + 60 * 1000), 1, 'a reload within the gap is the same visit');
  assert.equal(V.countVisit(st, t0 + 60 * 1000 + V.VISIT_GAP_MS), 2);
  assert.equal(V.countVisit(st, t0 + 3 * V.VISIT_GAP_MS), 3);
  assert.equal(V.countVisit(st, t0), 4, 'a clock that moved backwards counts as a new visit');
  assert.equal(V.countVisit(memStore({ [V.STORE_KEY]: '{not json' }), t0), 1);
  assert.equal(V.countVisit(memStore({ [V.STORE_KEY]: '{"n":-3,"last":0}' }), t0), 1);
  const throwing = { get() { throw new Error('denied'); }, set() { throw new Error('denied'); } };
  assert.equal(V.countVisit(throwing, t0), 1);
});

test('resolveVisit: seed or t makes a load deterministic and neutral, and touches no storage', () => {
  const st = memStore();
  const now = new Date(2026, 6, 1, 13, 0);
  for (const s of ['seed=7', 't=10', 'seed=7&t=10&view=reading']) {
    const v = V.resolveVisit(q(s), now, st, () => 0.5);
    assert.equal(v.deterministic, true);
    assert.deepEqual(v.params, V.params(V.contextFrom()));
    assert.equal(v.seed, s.includes('seed') ? 7 : 1);
  }
  assert.equal(st.m.size, 0);
  const o = V.resolveVisit(q('seed=3&hour=1&doy=355&visit=13'), now, st, () => 0.5);
  assert.equal(o.params.cap, 320);
  assert.ok(o.params.tilt < 0.9);
  assert.equal(o.visit, 13);
  assert.equal(V.resolveVisit(q('seed=3&hour=99'), now, st, Math.random).hour, 24, 'overrides are clamped');
});

test('resolveVisit: a free load takes the viewer\'s clock, calendar and visit count, and a fresh seed', () => {
  const st = memStore();
  const now = new Date(2026, 11, 21, 23, 30);
  const a = V.resolveVisit(q(''), now, st, () => 0.25), b = V.resolveVisit(q(''), now, st, () => 0.75);
  assert.equal(a.deterministic, false);
  assert.equal(a.hour, 23.5);
  assert.equal(a.doy, V.dayOfYear(now));
  assert.equal(a.visit, 1);
  assert.notEqual(a.seed, b.seed, 'two loads at the same minute still differ');
  assert.ok(a.params.cap < 400, 'late evening is sparser');
  assert.ok(a.params.tilt < 0.9, 'December is narrower');
  assert.ok(st.m.has(V.STORE_KEY));
  assert.equal(V.resolveVisit(q(''), now, null, Math.random).visit, 1, 'no storage: first visit');
});

test('dayOfYear and hash32', () => {
  assert.equal(V.dayOfYear(new Date(2026, 0, 1, 23)), 1);
  assert.equal(V.dayOfYear(new Date(2026, 11, 31)), 365);
  assert.equal(V.dayOfYear(new Date(2024, 11, 31)), 366);
  assert.equal(V.hash32(''), 0x811c9dc5);
  assert.notEqual(V.hash32('bloom:0'), V.hash32('bloom:1'));
});

test('motionOffset is bounded by half the margin; upright-ish centre is zero', () => {
  assert.deepEqual(V.motionOffset(45, 0, 40), { x: 0, y: 0 });
  assert.deepEqual(V.motionOffset(180, 90, 40), { x: 20, y: 20 });
  assert.deepEqual(V.motionOffset(-90, -90, 40), { x: -20, y: -20 });
  assert.deepEqual(V.motionOffset(null, undefined, 40), { x: 0, y: 0 });
  assert.deepEqual(V.motionOffset(90, 90, -5), { x: 0, y: 0 });
});

test('hitUnit: word first, then line, else nothing', () => {
  const rg = { ox: 100, oy: 50, k: 0.5 }, pb = [40, 10, 1000, 1000];
  const L = { box: [40, 10, 640, 110] };
  const words = [{ box: [40, 10, 240, 110], ln: L }, { box: [300, 10, 640, 110], ln: L }];
  assert.deepEqual(V.boxToScreen(words[1].box, rg, pb), [230, 50, 400, 100]);
  assert.equal(V.hitUnit(300, 70, words, [L], rg, pb).unit, words[1]);
  const gap = V.hitUnit(215, 70, words, [L], rg, pb);
  assert.equal(gap.kind, 'line');
  assert.equal(V.hitUnit(600, 70, words, [L], rg, pb), null);
});

// ------------------------------------------------------------------ browser
let chromium = null;
try { ({ chromium } = require('playwright')); } catch { chromium = null; }
let browser = null, skip = chromium ? false : 'playwright not installed';
if (chromium) {
  try { browser = await silentBrowser.silentLaunch(chromium, { headless: true }); }
  catch (e) { skip = 'Chromium did not launch: ' + String(e.message).split('\n')[0]; }
}

async function startServer() {
  const child = spawn(process.execPath, [path.join(ROOT, 'proto/alive/serve.mjs'), '--port', '0'], { stdio: ['ignore', 'pipe', 'pipe'] });
  const url = await new Promise((resolve, reject) => {
    let out = '';
    const t = setTimeout(() => reject(new Error('server did not start')), 10000);
    child.stdout.on('data', d => { out += d; const m = /http:\/\/127\.0\.0\.1:\d+\//.exec(out); if (m) { clearTimeout(t); resolve(m[0]); } });
    child.on('exit', c => { clearTimeout(t); reject(new Error('server exited ' + c)); });
  });
  return { child, url };
}

async function openPage(ctx, url) {
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e.message)));
  await page.goto(url);
  await page.waitForFunction(() => window.__alive && window.__alive.ready, null, { timeout: 30000 });
  return { page, errors };
}

test('browser: the prototype varies per visit and blooms on a tapped word', { skip, timeout: 120000 }, async t => {
  const { child, url } = await startServer();
  t.after(() => child.kill());
  t.after(() => browser && browser.close());

  const r = await fetch(url + 'visit.mjs');
  assert.equal(r.status, 200);
  assert.match(r.headers.get('content-type'), /javascript/);

  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, timezoneId: 'America/New_York' });

  // a seeded, frozen load keeps the neutral parameters and is identical twice
  const runs = [];
  for (let i = 0; i < 2; i++) {
    const { page, errors } = await openPage(ctx, url + '?view=reading&seed=7&t=10');
    const st = await page.evaluate(() => window.__alive.state());
    assert.deepEqual(errors, []);
    assert.deepEqual(st.failed, []);
    assert.equal(st.visit.deterministic, true);
    assert.equal(st.visit.seed, 7);
    assert.deepEqual(st.visit.params, V.params(V.contextFrom()));
    runs.push(st.sprites);
    await page.close();
  }
  assert.deepEqual(runs[0], runs[1]);
  assert.ok(runs[0].length > 0);

  // past the dwell threshold a seeded, frozen load still has the neutral lifetimes (5 to 11 s, lifeScale 1), so a
  // frame named by seed and t is the one it was before dwell existed (review finding on #344)
  {
    const tLate = V.DWELL_START + V.DWELL_SPAN;
    const { page: late, errors: lateErr } = await openPage(ctx, url + `?view=reading&seed=7&t=${tLate}`);
    const g = await late.evaluate(() => window.__alive.spriteGeoms());
    assert.deepEqual(lateErr, []);
    const spawned = g.filter(s => !s.bloom);
    assert.ok(spawned.some(s => s.born > V.DWELL_START), 'sprites spawned after the dwell threshold are on screen');
    for (const s of spawned) assert.ok(s.life >= 5 - 1e-9 && s.life <= 11 + 1e-9, `neutral lifetime, got ${s.life}`);
    await late.close();
  }

  // two free loads: different seeds; a load after the gap counts a return visit
  const free1 = await openPage(ctx, url + '?view=reading');
  const s1 = await free1.page.evaluate(() => window.__alive.state().visit);
  await free1.page.evaluate(([k]) => localStorage.setItem(k, JSON.stringify({ n: 4, last: Date.now() - 2 * 3600 * 1000 })), [V.STORE_KEY]);
  await free1.page.close();
  const free2 = await openPage(ctx, url + '?view=reading');
  const s2 = await free2.page.evaluate(() => window.__alive.state().visit);
  assert.equal(s1.deterministic, false);
  assert.equal(s2.visit, 5);
  assert.notEqual(s1.seed, s2.seed);
  assert.ok(s2.params.mix.glyph > 0.30);
  assert.deepEqual(free2.errors, []);
  await free2.page.close();

  // tap on a word in the column: its own crops appear outside the keep-out, on the tapped side
  const { page, errors } = await openPage(ctx, url + '?view=reading&seed=7&t=10');
  const rects = await page.evaluate(() => window.__alive.wordRects());
  assert.ok(rects.length > 10);
  const w = rects[3], cx = (w[0] + w[2]) / 2, cy = (w[1] + w[3]) / 2;
  const before = await page.evaluate(() => window.__alive.state());
  await page.evaluate(([x, y]) => window.__alive.tap(x, y), [cx, cy]);
  const after = await page.evaluate(() => window.__alive.state());
  assert.equal(after.view, 'reading', 'a tap on the column does not leave reading');
  assert.equal(after.blooms, 1);
  assert.ok(after.bloomSprites > 0 && after.bloomSprites <= V.BLOOM_SIZE);
  const geoms = await page.evaluate(() => window.__alive.spriteGeoms());
  const K = after.keepOut;
  for (const g of geoms) assert.ok(g.aabb[2] <= K.x0 || g.aabb[0] >= K.x1 || g.aabb[3] <= K.y0 || g.aabb[1] >= K.y1, 'sprite clear of the column');
  const bloomLines = new Set(geoms.slice(-after.bloomSprites).map(g => g.line));
  assert.equal(bloomLines.size, 1, 'a word bloom draws only from the tapped word\'s line');
  const reads = await page.evaluate(() => window.__alive.regionsRead().length);
  assert.ok(reads > 0);
  assert.ok(before.blooms === 0);

  // a tap in the gutter of the keep-out (outside any word) does nothing; a tap far outside leaves reading
  await page.evaluate(([x, y]) => window.__alive.tap(x, y), [K.x0 + 2, K.y0 + 2]);
  assert.equal(await page.evaluate(() => window.__alive.state().blooms), 1);

  // tilt without opt-in is still bounded (the hook drives the same handler)
  const m = await page.evaluate(() => window.__alive.tilt(180, 90));
  const margin = Math.max(22, 0.04 * 800);                 // README: keep-out margin max(22 px, 4% of the short side)
  assert.ok(Math.abs(m.x - margin / 2) < 1e-6 && Math.abs(m.y - margin / 2) < 1e-6);
  assert.deepEqual(errors, []);

  // reduced motion: no bloom
  const rctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' });
  const red = await openPage(rctx, url + '?view=reading&seed=7');
  const rr = await red.page.evaluate(() => window.__alive.wordRects()[3]);
  await red.page.evaluate(([x, y]) => window.__alive.tap(x, y), [(rr[0] + rr[2]) / 2, (rr[1] + rr[3]) / 2]);
  assert.equal(await red.page.evaluate(() => window.__alive.state().blooms), 0);
  // reduced motion with tilt opted in: tilt moves nothing, and nothing is drawn offset (review finding on #344)
  const tilted = await openPage(rctx, url + '?view=reading&seed=7&motion=1');
  assert.deepEqual(await tilted.page.evaluate(() => window.__alive.tilt(180, 90)), { x: 0, y: 0 });
  assert.deepEqual(await tilted.page.evaluate(() => window.__alive.state().motion), { optIn: true, x: 0, y: 0 });
  assert.deepEqual(tilted.errors, []);
  await rctx.close();

  // the preference turning on after tilt moved the field puts it back and stops following tilt
  const mctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const moving = await openPage(mctx, url + '?view=reading&seed=7&motion=1');
  const moved = await moving.page.evaluate(() => window.__alive.tilt(180, 90));
  assert.ok(moved.x > 0 && moved.y > 0);
  await moving.page.emulateMedia({ reducedMotion: 'reduce' });
  await moving.page.waitForFunction(() => window.__alive.state().reduced === true);
  assert.deepEqual(await moving.page.evaluate(() => { const m = window.__alive.state().motion; return [m.x, m.y]; }), [0, 0]);
  assert.deepEqual(await moving.page.evaluate(() => window.__alive.tilt(180, 90)), { x: 0, y: 0 });
  assert.deepEqual(moving.errors, []);
  await mctx.close();

  await page.evaluate(() => window.__alive.tap(5, 5));
  assert.equal(await page.evaluate(() => window.__alive.state().view), 'architecture');
  await ctx.close();
});
