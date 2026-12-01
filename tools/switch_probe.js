/* Arrangement-switch probe for the reader (issue #13).
 *
 * Measures what a reader feels when switching content (lines, pages, unfold,
 * type) and arrangement (poem, scatter, spiral) on the canvas side:
 *   - applyMs: request to the new layout being applied
 *   - maxFrameGapMs / slowFrames: the longest gap between painted frames, and
 *     how many gaps exceeded the slow-frame limit, from the request until the
 *     move animation has finished
 *   - longestTaskMs: the longest main-thread task (Chromium only; null where the
 *     browser has no long-task timing, such as Safari)
 *   - syncLayouts / workerFallbacks: how many layouts were computed on the main
 *     thread during the switch, and how many of those were worker failures.
 *     After PR #178 both must be zero on every switch.
 *
 * Two ways to run it, same code:
 *   - lab: tools/measure_switches.mjs injects this file into headless Chromium.
 *   - real phone: paste this whole file into the Web Inspector console attached
 *     to the reader on the phone, then run
 *       __switchProbe.run().then(r => console.log(JSON.stringify(r, null, 1)))
 *     (see docs/switch-stutter.md).
 *
 * It reads only the reader's own test hooks (window.__jc) and changes nothing
 * but the arrangement on screen, exactly as tapping the switches would.
 */
(function (root) {
  'use strict';

  const CONTENTS = ['lines', 'pages', 'unfold', 'type'];
  const ARRS = ['poem', 'scatter', 'spiral'];
  const DEFAULTS = {passes: 2, tailMs: 1300, slowFrameMs: 50, timeoutMs: 15000, maxStallMs: null};

  /* The switches a reader would make to visit every content in every
   * arrangement, starting from `start` ({c, a}). A content switch keeps the
   * arrangement; an arrangement switch keeps the content (and rerolls poem and
   * scatter, as the arrangement buttons do). */
  function plan(start, passes) {
    if (!start || !CONTENTS.includes(start.c) || !ARRS.includes(start.a)) throw new Error('unknown start state');
    const n = passes === undefined ? DEFAULTS.passes : passes;
    if (!Number.isInteger(n) || n < 1) throw new Error('passes must be a positive integer');
    const ops = [];
    let cur = {c: start.c, a: start.a};
    for (let pass = 1; pass <= n; pass++) {
      for (const c of CONTENTS) {
        if (c !== cur.c) { ops.push({pass, kind: 'content', from: cur.c + '-' + cur.a, to: c + '-' + cur.a, c, a: cur.a}); cur = {c, a: cur.a}; }
        for (const a of ARRS) {
          if (a === cur.a) continue;
          ops.push({pass, kind: 'arrangement', from: cur.c + '-' + cur.a, to: cur.c + '-' + a, c: cur.c, a});
          cur = {c: cur.c, a};
        }
      }
    }
    return ops;
  }

  /* Frame gaps from a list of frame timestamps (ms, ascending). */
  function frameGaps(times, slowFrameMs) {
    let max = 0, slow = 0;
    for (let i = 1; i < times.length; i++) {
      const g = times[i] - times[i - 1];
      if (g > max) max = g;
      if (g > slowFrameMs) slow++;
    }
    return {maxFrameGapMs: round(max), slowFrames: slow};
  }

  function round(x) { return x === null || x === undefined ? null : Math.round(x * 10) / 10; }

  /* Pure summary of switch records: worst figures per target arrangement and
   * the list of failures. A failure is any main-thread layout, any worker
   * fallback, any switch that never applied, and (only when maxStallMs is set)
   * any frame gap above it. */
  function summarize(records, opts) {
    const o = Object.assign({}, DEFAULTS, opts || {});
    const byArr = {};
    const failures = [];
    let syncLayouts = 0, workerFallbacks = 0, worst = null;
    for (const r of records) {
      const a = r.to.split('-')[1];
      const s = byArr[a] || (byArr[a] = {switches: 0, worstFrameGapMs: 0, worstApplyMs: 0, slowFrames: 0});
      s.switches++;
      if (r.error) { failures.push({to: r.to, pass: r.pass, reason: r.error}); continue; }
      s.worstFrameGapMs = Math.max(s.worstFrameGapMs, r.maxFrameGapMs);
      s.worstApplyMs = Math.max(s.worstApplyMs, r.applyMs);
      s.slowFrames += r.slowFrames;
      syncLayouts += r.syncLayouts;
      workerFallbacks += r.workerFallbacks;
      if (!worst || r.maxFrameGapMs > worst.maxFrameGapMs) worst = {to: r.to, pass: r.pass, maxFrameGapMs: r.maxFrameGapMs};
      if (r.syncLayouts > 0) failures.push({to: r.to, pass: r.pass, reason: 'main-thread layout (' + r.syncLayouts + ')'});
      if (r.workerFallbacks > 0) failures.push({to: r.to, pass: r.pass, reason: 'worker fallback (' + r.workerFallbacks + ')'});
      if (o.maxStallMs !== null && r.maxFrameGapMs > o.maxStallMs) failures.push({to: r.to, pass: r.pass, reason: 'frame gap ' + r.maxFrameGapMs + ' ms > ' + o.maxStallMs + ' ms'});
    }
    return {ok: failures.length === 0, switches: records.length, syncLayouts, workerFallbacks, worst, byArrangement: byArr, failures};
  }

  /* Browser side: run every switch in plan() against window.__jc. */
  async function run(opts) {
    const o = Object.assign({}, DEFAULTS, opts || {});
    const w = root;
    const jc = w.__jc;
    if (!jc || typeof jc.setState !== 'function') throw new Error('reader hooks (window.__jc) not found: open the reader first');
    if (jc.booted === false) throw new Error('the reader is still loading: run the probe once the pages are on screen');
    if (jc.side !== 'canvas') throw new Error('close the book side first: the probe measures canvas switches');
    const raf = cb => w.requestAnimationFrame(cb);
    const sleep = ms => new Promise(r => w.setTimeout(r, ms));
    const counters = () => ({sync: jc.stats.syncLayouts || 0, fb: jc.stats.workerFallbacks || 0});
    const [c0, a0] = jc.state.split('-');
    const ops = plan({c: c0, a: a0}, o.passes);
    const hasLongTask = !!(w.PerformanceObserver && (w.PerformanceObserver.supportedEntryTypes || []).includes('longtask'));
    const records = [];
    for (const op of ops) {
      const before = counters();
      const frames = [];
      let watching = true;
      const tick = t => { frames.push(t); if (watching) raf(tick); };
      let longest = hasLongTask ? 0 : null, obs = null;
      if (hasLongTask) {
        obs = new w.PerformanceObserver(list => { for (const e of list.getEntries()) longest = Math.max(longest, e.duration); });
        obs.observe({entryTypes: ['longtask']});
      }
      // The baseline frame (the last one painted before the request) is always kept: a
      // stall at the start of the switch is the gap from it to the next frame.
      await new Promise(r => raf(t => { frames.push(t); raf(tick); r(); }));
      const t0 = w.performance.now();
      if (op.kind === 'content') jc.setState(op.c, op.a);
      else jc.setState(op.c, op.a, {reroll: true});
      let applied = null;
      while (w.performance.now() - t0 < o.timeoutMs) {
        if (jc.state === op.to) { applied = w.performance.now() - t0; break; }
        await new Promise(r => raf(r));
      }
      if (applied !== null) await sleep(o.tailMs);
      watching = false;
      await new Promise(r => raf(r));
      if (obs) obs.disconnect();
      const after = counters();
      const rec = {pass: op.pass, kind: op.kind, from: op.from, to: op.to};
      if (applied === null) { rec.error = 'not applied within ' + o.timeoutMs + ' ms'; records.push(rec); continue; }
      Object.assign(rec, {applyMs: round(applied)}, frameGaps(frames, o.slowFrameMs),
        {longestTaskMs: round(longest), syncLayouts: after.sync - before.sync, workerFallbacks: after.fb - before.fb});
      records.push(rec);
    }
    const env = {userAgent: w.navigator.userAgent, viewport: w.innerWidth + 'x' + w.innerHeight, dpr: w.devicePixelRatio, seed: jc.seed, longTaskTiming: hasLongTask};
    return {env, options: o, summary: summarize(records, o), records};
  }

  const api = {CONTENTS, ARRS, DEFAULTS, plan, frameGaps, summarize, run};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.__switchProbe = api;
})(typeof window !== 'undefined' ? window : globalThis);
