// In-page probes and their verdicts for two items of the "Merged piece v4 changes" list in docs/plan.md,
// used by tools/verify_site.mjs:
//
//   zoom-cap       "Closest zoom capped at about one line across the screen"
//   upright-close  "Close in, pages and lines turn upright; far views keep their angles; tap targets follow"
//
// The probes are plain functions whose source is sent to the page with Runtime.evaluate, so each one is
// self-contained: no closure over this module. They use only the page's own test hooks (window.__jc: cam,
// zoom, centerOn, quad, longPressAt, loupe) and put the camera back where they found it.
//
// The verdicts are pure functions of a probe's result, so tests/test_site_v4_probes.mjs can check them
// without a browser.

// Height in screen pixels at or above which the page turns a line crop fully upright
// (uprightAt() in site/index.html: sstep(60, 110, hpx) for line crops), and below which it keeps its angle.
export const UPRIGHT_FULL_PX = 110;
export const UPRIGHT_NONE_PX = 60;
// "About one line across the screen": the widest line at the closest zoom, as a fraction of the screen's longer
// side (the page sizes its cap from the longer side: maxS() in site/index.html).
export const ZOOM_CAP_RANGE = [0.6, 1.6];
// Candidates must be turned far enough that the upright and rotated probe points fall in different places.
export const MIN_TURN_SIN = 0.3;
export const UPRIGHT_TRIES = 10; // the ten tallest turned lines at the closest zoom

export async function zoomCapProbe() {
  const j = window.__jc, sleep = ms => new Promise(r => setTimeout(r, ms));
  const keys = [];
  for (let i = 0; i < 20000; i++) if (j.quad("s" + i)) keys.push("s" + i);
  // line crops are drawn (and hit) only in the Lines content; switch there for the probe and back afterwards
  const prior = j.state, arr = prior.split("-")[1];
  const settle = async want => { for (let i = 0; i < 100 && !(j.settled && j.state === want); i++) await sleep(50); };
  if (!prior.startsWith("lines-")) { j.setState("lines", arr); await settle("lines-" + arr); }
  const saved = { x: j.cam.x, y: j.cam.y, s: j.cam.s };
  try {
    for (let n = 0; n < 24; n++) j.zoom(4);
    await sleep(50);
    const s1 = j.cam.s;
    j.zoom(4); j.zoom(1e6);
    await sleep(50);
    const s2 = j.cam.s;
    const widths = keys.map(k => j.quad(k).w).sort((a, b) => a - b);
    return { vw: innerWidth, vh: innerHeight, state: j.state, s0: saved.s, s1, s2, lines: keys.length,
      widest: widths.length ? widths[widths.length - 1] : null, median: widths.length ? widths[widths.length >> 1] : null };
  } finally {
    j.cam.x = saved.x; j.cam.y = saved.y; j.cam.s = saved.s; j.drawNow();
    if (!prior.startsWith("lines-")) { j.setState(prior.split("-")[0], arr); await settle(prior); }
  }
}

export function judgeZoomCap(z) {
  if (!z || !z.lines || z.widest == null) return ["NOT-EXERCISED", "no line crops found through the page's quad() hook"];
  const long = Math.max(z.vw, z.vh);
  const rLong = z.widest / long, rWidth = z.widest / z.vw, rMed = z.median / z.vw;
  const grew = z.s1 > z.s0, held = z.s2 <= z.s1 * (1 + 1e-9);
  const [lo, hi] = ZOOM_CAP_RANGE, about = rLong >= lo && rLong <= hi;
  const ok = grew && held && about;
  const observed = `camera scale ${z.s0.toFixed(4)} at rest; ${z.s1.toFixed(4)} after 24 zoom-ins of x4 through the page's zoom() hook; ` +
    `${z.s2.toFixed(4)} after a further x4 and x1e6 (${held ? "cap held" : "cap NOT held"}). At the cap, across ${z.lines} line crops: ` +
    `widest ${Math.round(z.widest)}px = ${rLong.toFixed(2)} of the screen's longer side (${long}px; accepted ${lo}-${hi}) and ${rWidth.toFixed(2)} screen widths; ` +
    `median line ${rMed.toFixed(2)} screen widths. The page sizes the cap from the longer side, so on a portrait phone a full line is wider than the screen`;
  return [ok ? "EXERCISED-PASS" : "EXERCISED-FAIL", observed];
}

export async function uprightProbe() {
  const FULL = 110, NONE = 60, MIN_SIN = 0.3, TRIES = 10;
  const j = window.__jc, sleep = ms => new Promise(r => setTimeout(r, ms));
  // line crops are drawn (and hit) only in the Lines content; switch there for the probe and back afterwards
  const prior = j.state, arr = prior.split("-")[1];
  const settle = async want => { for (let i = 0; i < 100 && !(j.settled && j.state === want); i++) await sleep(50); };
  if (!prior.startsWith("lines-")) { j.setState("lines", arr); await settle("lines-" + arr); }
  const saved = { x: j.cam.x, y: j.cam.y, s: j.cam.s };
  const loupeEl = document.querySelector("#loupe");
  const esc = () => document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  // the page's long-press path: hit() picks the item under the point, the loupe opens on it; read it, close it
  const press = async (x, y) => {
    j.longPressAt(x, y); await sleep(30);
    const k = j.loupe();
    if (k !== null || (loupeEl && !loupeEl.hidden)) { esc(); await sleep(30); }
    return k;
  };
  const keys = [];
  for (let i = 0; i < 20000; i++) if (j.quad("s" + i)) keys.push("s" + i);
  const out = { vw: innerWidth, vh: innerHeight, state: j.state, lines: keys.length, tall: 0, turned: 0, samples: [] };
  try {
    for (let n = 0; n < 24; n++) j.zoom(4);
    await sleep(50);
    const cand = keys.map(k => ({ k, q: j.quad(k) })).filter(c => c.q.h >= FULL);
    out.tall = cand.length;
    const turned = cand.filter(c => Math.abs(Math.sin(c.q.r)) >= MIN_SIN && Math.abs(0.42 * c.q.w * Math.sin(c.q.r)) > 0.6 * c.q.h)
      .sort((a, b) => b.q.h - a.q.h);
    out.turned = turned.length;
    const capS = j.cam.s;
    for (const c of turned.slice(0, TRIES)) {
      const k = c.k;
      // close: at the cap, centred on the line
      j.cam.s = capS; j.centerOn(k); j.drawNow(); await sleep(40);
      let q = j.quad(k), d = 0.42 * q.w;
      const closeC = await press(q.cx, q.cy);
      const closeUp = await press(q.cx + d, q.cy);
      const closeRot = await press(q.cx + d * Math.cos(q.r), q.cy + d * Math.sin(q.r));
      const closeH = q.h, r = q.r;
      // far: same line, zoomed out until it is well below the height at which the page starts turning it
      j.zoom((NONE * 0.75) / q.h); j.centerOn(k); j.drawNow(); await sleep(40);
      q = j.quad(k); d = 0.42 * q.w;
      const farC = await press(q.cx, q.cy);
      const farUp = await press(q.cx + d, q.cy);
      const farRot = await press(q.cx + d * Math.cos(q.r), q.cy + d * Math.sin(q.r));
      out.samples.push({ k, r, closeH, farH: q.h, closeC, closeUp, closeRot, farC, farUp, farRot });
    }
    return out;
  } finally {
    if (loupeEl && !loupeEl.hidden) esc();
    j.cam.x = saved.x; j.cam.y = saved.y; j.cam.s = saved.s; j.drawNow();
    if (!prior.startsWith("lines-")) { j.setState(prior.split("-")[0], arr); await settle(prior); }
  }
}

// an angle in radians as whole degrees in (-180, 180]
export function turnDeg(r) {
  let d = Math.round((r * 180 / Math.PI) % 360);
  if (d > 180) d -= 360; else if (d <= -180) d += 360;
  return d;
}

// One sampled line. Where a probe point that should land on the line lands on another item instead, a neighbour
// may lie over the line there (the page hits the topmost item), so that sample cannot decide either way.
//   close: upright-axis point -> the line (else: nothing there = fail, another item = unclear);
//          turned-axis point  -> not the line (the line there = fail)
//   far:   turned-axis point  -> the line (nothing = fail, another item = unclear);
//          upright-axis point -> not the line (the line there = fail)
export function sampleVerdict(s) {
  // the line's centre is the same point whether it is turned or upright: a line that does not answer there is hidden
  // (a version layer under another, or a line the arrangement is not showing) or covered, and cannot decide
  if (s.closeC !== s.k || s.farC !== s.k) return "unclear";
  if (s.closeRot === s.k || s.farUp === s.k) return "fail";
  if (s.closeUp === null || s.farRot === null) return "fail";
  if (s.closeUp !== s.k || s.farRot !== s.k) return "unclear";
  return "pass";
}

export function judgeUpright(u) {
  if (!u || !u.lines) return ["NOT-EXERCISED", "no line crops found through the page's quad() hook"];
  const head = `${u.lines} line crops; ${u.tall} at least ${UPRIGHT_FULL_PX}px tall at the closest zoom; ${u.turned} of those turned enough to tell upright from turned`;
  if (!u.samples.length) return ["NOT-EXERCISED", `${head}; none could be sampled`];
  const v = u.samples.map(sampleVerdict), n = t => v.filter(x => x === t).length;
  const fmt = (s, i) => `${s.k} [${v[i]}] (turned ${turnDeg(s.r)}deg; close ${Math.round(s.closeH)}px tall: upright-axis point -> ${s.closeUp}, ` +
    `turned-axis point -> ${s.closeRot}; far ${Math.round(s.farH)}px tall: upright-axis point -> ${s.farUp}, turned-axis point -> ${s.farRot})`;
  const observed = `${head}. Long-press through the page's longPressAt() hook at points 0.42 of the line's length from its centre, ` +
    `along the upright axis and along the line's own turned axis, read back with loupe(); ${u.samples.length} sampled: ${n("pass")} pass, ${n("fail")} fail, ` +
    `${n("unclear")} unclear (the line not the item at its own centre, or another item on top at a probe point): ` + u.samples.map(fmt).join("; ") +
    `. This reads the page's hit test, which uses the same turn as drawing; no pixels are read`;
  if (n("fail")) return ["EXERCISED-FAIL", observed];
  return [n("pass") ? "EXERCISED-PASS" : "NOT-EXERCISED", observed];
}

// ------------------------------------------------------------------ stack-reading
// "Reading a version stack: a poem too long to read whole opens at reading size on its first lines; wheel, drag or
// arrows scroll it (clamped to the poem). On a tall poem a vertical drag scrolls instead of peeling; versions stay on
// the strip and [ ] keys." (docs/plan.md, Merged piece v4 changes)
//
// tools/verify_site.mjs opens the tallest multi-version stack with a real tap, then scrolls it with real input
// (a mouse wheel, the down arrow, a vertical drag, then the wheel far past each end), reading the camera and the
// stack through the page's hooks (cam, stack(), stackBounds()) after each step. This judges what it read.
//
// Tolerance for "at the first lines" / "at an end": one screen pixel, in world units 1 / scale.
export const STACK_END_PX = 1;
// The smallest scroll, in screen pixels, that counts as the poem having moved.
export const STACK_MOVE_PX = 8;

// Wait for an arrangement flight before the stack probe samples the camera.  Kept outside the
// browser driver so the timing contract can be tested without matching verify_site.mjs source.
export async function waitForStackReadingSettle(readSettled, sleep, { attempts = 100, intervalMs = 50 } = {}) {
  for (let attempt = 1; attempt <= attempts; attempt++) {
    if (await readSettled()) return { settled: true, attempts: attempt };
    if (attempt < attempts) await sleep(intervalMs);
  }
  return { settled: false, attempts };
}

export function judgeStackReading(r) {
  if (!r || !r.key) return ["NOT-EXERCISED", "no stack key found through the page's tallest() hook"];
  if (!r.open || !r.open.stack) return ["NOT-EXERCISED", `tapping ${r.key} did not open a version stack` + (r.open ? ` (focused: ${r.open.focus}; content-arrangement ${r.open.state}; controls ${r.open.ui ? "showing" : "hidden"})` : "")];
  const { stack, bounds, cam } = r.open;
  const head = `${r.key} (piece ${stack.piece}, ${stack.n} version(s), front ${stack.front})`;
  if (stack.n < 2) return ["NOT-EXERCISED", `${head}: a single version; the clause is about version stacks`];
  if (!bounds.tall) return ["NOT-EXERCISED", `${head}: not too tall to read whole at this screen size`];
  const s = cam.s, px = v => Math.round(v * s), tol = STACK_END_PX / s, moved = STACK_MOVE_PX / s;
  // the scale at which the whole sheet would fit (frameStack() in site/index.html); reading size is larger
  const fit = Math.min(r.vw * 0.88 / (bounds.width + 60), r.vh * 0.8 / (bounds.height + 60));
  const fails = [];
  if (r.settleTimeouts?.length) fails.push(`camera settle timed out: ${r.settleTimeouts.join(", ")}`);
  const atTop = Math.abs(cam.y - bounds.top) <= tol;
  if (!atTop) fails.push(`opened ${px(cam.y - bounds.top)}px from its first lines`);
  if (!(s > fit)) fails.push(`opened at scale ${s.toFixed(4)}, not above the whole-sheet fit ${fit.toFixed(4)}`);
  if (bounds.width * s > r.vw + 1) fails.push(`the sheet (${Math.round(bounds.width * s)}px) is wider than the screen`);
  const step = (name, y) => { if (!(y - cam.y >= moved)) fails.push(`${name} moved the poem ${px(y - cam.y)}px down (needs >= ${STACK_MOVE_PX})`); };
  step("one wheel notch", r.wheelY);
  step("the down arrow", r.arrowY);
  step("an upward drag", r.dragY);
  if (r.dragPt !== stack.pt || r.dragFront !== stack.front) fails.push(`the drag peeled the stack (front ${stack.front} -> ${r.dragFront}, pt ${stack.pt} -> ${r.dragPt})`);
  if (Math.abs(r.maxY - bounds.bottom) > tol) fails.push(`wheeling far down stopped ${px(r.maxY - bounds.bottom)}px from the poem's end`);
  if (Math.abs(r.minY - bounds.top) > tol) fails.push(`wheeling far up stopped ${px(r.minY - bounds.top)}px from the poem's first lines`);
  if (r.uiDuring) fails.push("the controls were showing while scrolling");
  if (fails.length && r.wheelDiag) fails.push(`wheel diagnostics: ${JSON.stringify(r.wheelDiag)}`);
  const observed = `${head}, opened by a tap: sheet ${Math.round(bounds.width * s)}x${Math.round(bounds.height * s)}px at scale ${s.toFixed(4)} ` +
    `(whole-sheet fit would be ${fit.toFixed(4)}), ${atTop ? "on its first lines" : "not on its first lines"}. ` +
    `Scrolled down by one wheel notch ${px(r.wheelY - cam.y)}px, by the down arrow ${px(r.arrowY - cam.y)}px, by an upward drag ` +
    `${px(r.dragY - cam.y)}px (front version after the drag: ${r.dragFront}); wheeling far down stopped ${px(r.maxY - bounds.bottom)}px ` +
    `from the end of a ${px(bounds.bottom - bounds.top)}px scroll range, far up ${px(r.minY - bounds.top)}px from the first lines` +
    (fails.length ? `. Failed: ${fails.join("; ")}` : "");
  return [fails.length ? "EXERCISED-FAIL" : "EXERCISED-PASS", observed];
}
