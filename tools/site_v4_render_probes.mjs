// Frame-level probes for the three v4 items that need more than a state read (docs/plan.md, "Merged piece v4
// changes"): Unfold line dimming, canvas tile composition, and the theme-switch frame. Each probe function is
// serialised and run inside the page by tools/verify_site.mjs (`(${probe})()`), so it must not use anything outside
// its own body. Each judge runs in Node on the probe's result and returns [status, observed].
//
// What the probes read is the page's real drawing: the arguments of every drawItem call in one real draw() frame,
// the pixels of the 2D canvases the page composed, and the #veil element the page puts up on a theme switch.
// They never edit site/.

export const TILE_MIN_COVER = 0.6;   // share of a reference cell's ink that a directly drawn cell must reproduce
export const VEIL_MAX_DIFF = 8;      // mean channel difference (0..255) allowed between the held frame and the frame read just before the tap
export const TILE_MIN_INK_PX = 40;   // a cell with fewer non-desk pixels than this in the reference has no ink to compare

// ---------------------------------------------------------------- 1. Unfold: a focused page's own lines
export async function unfoldDimProbe() {
  const j = window.__jc, e = j.probeEnv(), sleep = ms => new Promise(r => setTimeout(r, ms));
  const settle = async want => { for (let i = 0; i < 100 && !(j.settled && j.state === want); i++) await sleep(50); };
  const prior = j.state, [pc, pa] = prior.split("-");
  const out = { zoomBack: 1, state: null, focusKind: null, focusPi: null, own: [], other: [], focusF: null, error: null };
  try {
    if (j.focusKey()) { e.releaseFocus(false); await sleep(900); }
    j.setState("unfold", pa, { animate: false }); await settle("unfold-" + pa); await sleep(300);
    // a page that has lines of its own, nearest the camera
    let pages = [];
    for (let i = 0; i < 40 && !pages.length; i++) { pages = e.ITEMS.filter(it => it.kind === "p" && e.ITEMS.some(l => l.kind === "s" && l.pi === it.pi)); if (!pages.length) await sleep(100); }
    if (!pages.length) { out.error = `no page with lines of its own in Unfold (state ${j.state}, side ${e.side}, ${e.ITEMS.filter(it => it.kind === "p").length} pages, ${e.ITEMS.filter(it => it.kind === "s").length} lines, settled ${j.settled})`; return out; }
    // nearest first; whatever camera the earlier probes left, focusOn frames the page itself
    pages.sort((a, b) => ((a.dx - e.cam.x) ** 2 + (a.dy - e.cam.y) ** 2) - ((b.dx - e.cam.x) ** 2 + (b.dy - e.cam.y) ** 2));
    // the focused page fills the view, so its neighbours are culled; step back until other pages' lines are drawn too.
    // Far views are blitted from tiles composed undimmed (the dimming is applied once at the blit), so only frames drawn item by item count.
    for (const pg of pages.slice(0, 6)) {
      e.focusOn(pg, true); await sleep(900);
      out.state = j.state; out.focusKind = e.focus && e.focus.it ? e.focus.it.kind : null; out.focusPi = pg.pi; out.focusF = e.focus ? e.focus.f : null;
      const s0 = e.cam.s;
      for (const f of [1, .7, .6, .5, .45, .4]) {
        e.cam.s = s0 * f; if (e.cam.s <= e.tileMaxS()) break;
        e.setDirty(); await sleep(250);
        const calls = [], undo = e.traceDrawItem((g, it, am) => calls.push({ kind: it.kind, pi: it.pi, am }));
        try { j.drawNow(); } finally { undo(); }
        out.own = []; out.other = []; out.zoomBack = f;
        for (const c of calls) if (c.kind === "s") (c.pi === pg.pi ? out.own : out.other).push(c.am);
        if (out.own.length && out.other.length) break;
      }
      if (out.own.length && out.other.length) break;
    }
    return out;
  } catch (e) { out.error = String(e && e.message || e); return out; }
  finally {
    try { if (j.focusKey()) { e.releaseFocus(false); await sleep(900); } j.setState(pc, pa, { animate: false }); await settle(prior); } catch (e) {}
  }
}

export function judgeUnfoldDim(r) {
  if (!r || r.error) return ["NOT-EXERCISED", r ? r.error : "no probe result"];
  const f = `Unfold, page ${r.focusPi} focused (focus ${r.focusF}), camera at ${r.zoomBack} of its focus zoom; one real draw() frame: ${r.own.length} lines of the focused page and ${r.other.length} lines of other pages passed to drawItem`;
  if (r.focusKind !== "p") return ["NOT-EXERCISED", `${f}; the focused item is not a page, so the clause does not apply`];
  if (!r.own.length) return ["NOT-EXERCISED", `${f}; none of the focused page's lines was drawn in this frame`];
  const ownMin = Math.min(...r.own), ownMax = Math.max(...r.own);
  if (!r.other.length) return ownMin === 1 ? ["NOT-EXERCISED", `${f}; the focused page's lines were drawn at alpha ${ownMin} but no other line was drawn to compare against`] : ["EXERCISED-FAIL", `${f}; own-line alpha ${ownMin}..${ownMax}`];
  const otherMax = Math.max(...r.other);
  if (!(otherMax < 1)) return ["NOT-EXERCISED", `${f}; the other lines were not dimmed in this frame (alpha ${otherMax}), so there is nothing to tell apart`];
  const ok = ownMin === 1 && ownMax === 1;
  return [ok ? "EXERCISED-PASS" : "EXERCISED-FAIL", `${f}; own-line alpha ${ownMin}..${ownMax}, other-line alpha at most ${otherMax.toFixed(2)}`];
}

// ---------------------------------------------------------------- 2. Canvas tiles
export async function canvasTilesProbe(minInk, minCover) {
  const j = window.__jc, e = j.probeEnv(), sleep = ms => new Promise(r => setTimeout(r, ms));
  const settle = async want => { for (let i = 0; i < 100 && !(j.settled && j.state === want); i++) await sleep(50); };
  const prior = j.state, [pc, pa] = prior.split("-");
  const saved = { x: e.cam.x, y: e.cam.y, s: e.cam.s };
  const out = { state: null, camS: null, tileMaxS: null, cells: 0, inked: 0, short: [], blankTiles: [], tilesChecked: 0, composedInFirstFrame: null, pendingAfter: null, error: null };
  const hex = e.TH.desk, dr = parseInt(hex.slice(1, 3), 16), dg = parseInt(hex.slice(3, 5), 16), db = parseInt(hex.slice(5, 7), 16);
  const ink = (data, n) => { let c = 0; for (let i = 0; i < n; i += 4) if (Math.abs(data[i] - dr) + Math.abs(data[i + 1] - dg) + Math.abs(data[i + 2] - db) > 24) c++; return c; };
  try {
    if (j.focusKey()) { e.releaseFocus(false); await sleep(900); }
    if (pc === "unfold" || pc === "type") { j.setState("pages", pa, { animate: false }); await settle("pages-" + pa); }
    await sleep(300);
    e.cam.s = Math.min(e.cam.s, e.tileMaxS() * 0.8); e.setDirty();
    for (let i = 0; i < 80; i++) { j.drawNow(); if (!e.tilePending && e.settled) break; await sleep(50); }
    out.state = j.state; out.camS = e.cam.s; out.tileMaxS = e.tileMaxS();
    // reference: every tile composed
    for (let i = 0; i < 200; i++) { j.drawNow(); if (!e.tilePending) break; await sleep(20); }
    out.pendingAfter = e.tilePending;
    const { cv, ctx, TS } = e, W = cv.width, H = cv.height, S = e.cam.s * e.DPR;
    const ref = ctx.getImageData(0, 0, W, H);
    // a tile cell as the page cuts it: floor(view / wsz); its pixel box in the frame
    const L = Math.ceil(Math.log2(S) * 2 - 1e-6), sq = Math.pow(2, L / 2), wsz = TS / sq;
    const ox = e.cam.x - W / 2 / S, oy = e.cam.y - H / 2 / S;
    const cells = [];
    for (let ty = Math.floor(oy / wsz); ty <= Math.floor((oy + H / S) / wsz); ty++) for (let tx = Math.floor(ox / wsz); tx <= Math.floor((ox + W / S) / wsz); tx++) {
      const X0 = Math.max(0, Math.round((tx * wsz - ox) * S)), Y0 = Math.max(0, Math.round((ty * wsz - oy) * S)), X1 = Math.min(W, Math.round(((tx + 1) * wsz - ox) * S)), Y1 = Math.min(H, Math.round(((ty + 1) * wsz - oy) * S));
      if (X1 - X0 >= 8 && Y1 - Y0 >= 8) cells.push({ tx, ty, X0, Y0, X1, Y1 });
    }
    const inkOf = (img, c) => { const d = ctx.createImageData(c.X1 - c.X0, c.Y1 - c.Y0); for (let y = 0; y < c.Y1 - c.Y0; y++) { const s = ((c.Y0 + y) * W + c.X0) * 4; d.data.set(img.data.subarray(s, s + (c.X1 - c.X0) * 4), y * (c.X1 - c.X0) * 4); } return ink(d.data, d.data.length); };
    const refInk = cells.map(c => inkOf(ref, c));
    out.cells = cells.length; out.inked = refInk.filter(n => n >= minInk).length;
    out.tilesChecked = [...e.TILES.keys()].filter(k => Number(k.split(":")[0]) === e.tileGen).length;
    // directly drawn: drop the tiles and the stand-in frame, draw one frame (what the 6 ms budget does not compose is drawn
    // straight into it), and compare each cell's ink with the composed frame in both directions
    // the page composes tiles only while it is within a few milliseconds; make every clock read cost 2 ms so most cells stay uncomposed
    e.clearTiles(); e.dropSnapshot(); e.setDirty();
    const realNow = performance.now.bind(performance); let ticks = 0;
    performance.now = () => realNow() + 2 * ticks++;
    try { j.drawNow(); } finally { delete performance.now; }
    out.composedInFirstFrame = [...e.TILES.keys()].filter(k => Number(k.split(":")[0]) === e.tileGen).length;
    const one = ctx.getImageData(0, 0, W, H);
    const oneInk = cells.map(c => inkOf(one, c));
    cells.forEach((c, i) => {
      if (refInk[i] >= minInk && oneInk[i] < refInk[i] * minCover) out.short.push({ tx: c.tx, ty: c.ty, ref: refInk[i], drawn: oneInk[i] });
      if (oneInk[i] >= minInk && refInk[i] < oneInk[i] * minCover) out.blankTiles.push(`${c.tx},${c.ty}: composed ${refInk[i]}px, drawn ${oneInk[i]}px`);
    });
    for (let i = 0; i < 200; i++) { j.drawNow(); if (!e.tilePending) break; await sleep(20); }
    return out;
  } catch (e) { out.error = String(e && e.message || e); return out; }
  finally {
    try { e.cam.x = saved.x; e.cam.y = saved.y; e.cam.s = saved.s; e.setDirty(); if (j.state !== prior) { j.setState(pc, pa, { animate: false }); await settle(prior); } } catch (e) {}
  }
}

export function judgeCanvasTiles(r) {
  if (!r || r.error) return ["NOT-EXERCISED", r ? r.error : "no probe result"];
  const f = `${r.state}, camera ${r.camS && r.camS.toFixed(3)} (tile views are at or below ${r.tileMaxS}); ${r.cells} tile cells in view, ${r.inked} with ink; ${r.tilesChecked} tiles composed (${r.composedInFirstFrame} in the first frame after they were dropped)`;
  if (r.camS > r.tileMaxS || r.pendingAfter) return ["NOT-EXERCISED", `${f}; tile composition did not finish or the view is not a tile view (pending=${r.pendingAfter})`];
  if (r.tilesChecked === 0 || r.inked === 0) return ["NOT-EXERCISED", `${f}; no tile with items to look at`];
  const bad = [];
  if (r.blankTiles.length) bad.push(`${r.blankTiles.length} cell(s) of the composed frame are blank where the items drawn directly leave ink (${r.blankTiles.slice(0, 3).join("; ")})`);
  if (r.short.length) bad.push(`${r.short.length} cell(s) of the first frame after the tiles were dropped (drawn straight, no tile composed) are short of ink against the composed frame (${r.short.slice(0, 3).map(s => `${s.tx},${s.ty}: ${s.drawn}/${s.ref}px`).join("; ")})`);
  return [bad.length ? "EXERCISED-FAIL" : "EXERCISED-PASS", bad.length ? `${f}; ${bad.join("; ")}` : `${f}; no composed cell is blank and the first frame drawn with no tile composed reproduces every cell's ink`];
}

// ---------------------------------------------------------------- 3. Theme switch: the last frame stays
// The caller taps #b-theme with a real input event after this has armed; the probe samples once per animation frame.
export function themeFrameArm() {
  const e = window.__jc.probeEnv(), { cv } = e, rec = { before: null, samples: [], t0: null, done: false, error: null };
  try {
    const sm = c => { const t = document.createElement("canvas"); t.width = 48; t.height = 48; const g = t.getContext("2d"); g.drawImage(c, 0, 0, 48, 48); return Array.from(g.getImageData(0, 0, 48, 48).data); };
    window.__themeRec = rec; rec.sm = sm;
    rec.before = { px: sm(cv), dark: e.TH.dark, side: e.side, motion: e.motion, pending: e.tilePending };
    // "before" is the canvas at the tap itself: it can still be drawing between arming and the tap, so read it
    // again in the capture phase, ahead of the page's own handler (#800).
    const atTap = ev => { if (ev.target && ev.target.closest && ev.target.closest("#b-theme")) { rec.before.px = sm(cv); window.removeEventListener("click", atTap, true); } };
    window.addEventListener("click", atTap, true);
    // The fade is 320 ms and a loaded runner can draw one frame over all of it, so also record that the page
    // asked the held frame to fade, not only that a sample caught it half way.
    const animate = Element.prototype.animate;
    Element.prototype.animate = function (frames, options) {
      if (this.id === "veil" && Array.isArray(frames) && frames.some(f => Number(f.opacity) === 0)) rec.fadeStarted = true;
      return animate.call(this, frames, options);
    };
    rec.restore = () => { Element.prototype.animate = animate; window.removeEventListener("click", atTap, true); };
    const tick = () => {
      const v = document.querySelector("#veil");
      rec.samples.push({ t: performance.now(), veil: !!v, op: v ? Number(getComputedStyle(v).opacity) : null, pending: e.tilePending, dark: e.TH.dark, px: v && !rec.veilPx ? (rec.veilPx = sm(v), null) : null });
      // The sampler is armed before the tap, and on a loaded runner the tap can land many frames later. Count the
      // sampling budget from the first frame that shows the switch (a veil, or a changed theme), not from arming,
      // so the window cannot close before the tap; if the switch never comes, give up after a long idle wait.
      if (rec.triggered === undefined && (v || e.TH.dark !== rec.before.dark)) rec.triggered = rec.samples.length;
      const sinceTrigger = rec.triggered === undefined ? 0 : rec.samples.length - rec.triggered;
      const lifted = rec.samples.length > 12 && !v && rec.samples.some(s => s.veil);
      if (sinceTrigger < 400 && rec.samples.length < 6000 && !lifted) requestAnimationFrame(tick); else rec.done = true;
    };
    requestAnimationFrame(tick);
  } catch (e) { rec.error = String(e && e.message || e); }
  return rec.error;
}
export async function themeFrameRead() {
  const rec = window.__themeRec; const sleep = ms => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 400 && !rec.done; i++) await sleep(50);
  if (rec.restore) rec.restore();
  const diff = (a, b) => { if (!a || !b) return null; let s = 0; for (let i = 0; i < a.length; i++) s += Math.abs(a[i] - b[i]); return s / a.length; };
  const after = rec.sm(window.__jc.probeEnv().cv);
  return { error: rec.error, before: { dark: rec.before.dark, side: rec.before.side, motion: rec.before.motion }, n: rec.samples.length,
    first: rec.samples[0] || null, veilSeen: rec.samples.some(s => s.veil), gone: rec.done && rec.samples.length > 0 && !rec.samples[rec.samples.length - 1].veil,
    // the new frame is incomplete from the first sample with tilePending set until the first later sample without it
    // (the veil lifts on that frame; a sprite arriving later can set the flag again, which is a new redraw, not the switch)
    ...(() => { const i0 = rec.samples.findIndex(s => s.veil); let k = i0 < 0 ? -1 : rec.samples.findIndex((s, i) => i >= i0 && s.pending); if (k < 0) return { pendingWithoutFullVeil: 0, pendingSamples: 0 };
      let m = rec.samples.findIndex((s, i) => i > k && !s.pending); if (m < 0) m = rec.samples.length;
      const win = rec.samples.slice(k, m); return { pendingWithoutFullVeil: win.filter(s => !(s.veil && s.op === 1)).length, pendingSamples: win.length }; })(),
    fadeSeen: !!rec.fadeStarted || rec.samples.some(s => s.veil && s.op > 0 && s.op < 1),
    switched: rec.samples.some(s => s.dark !== rec.before.dark),
    veilVsBefore: diff(rec.veilPx, rec.before.px), canvasVsBefore: diff(after, rec.before.px) };
}

export function judgeThemeFrame(r) {
  if (!r || r.error) return ["NOT-EXERCISED", r ? r.error : "no probe result"];
  const f = `real tap on #b-theme in the canvas (dark ${r.before.dark} -> switched=${r.switched}); ${r.n} animation frames sampled`;
  if (r.before.side !== "canvas") return ["NOT-EXERCISED", `${f}; the page is not on the canvas, where the frame is held`];
  if (!r.switched) return ["NOT-EXERCISED", `${f}; the theme did not change`];
  const bad = [];
  if (!r.veilSeen) bad.push("no #veil was ever put over the canvas");
  else {
    if (r.veilVsBefore === null || r.veilVsBefore > VEIL_MAX_DIFF) bad.push(`the held frame differs from the frame before the tap (limit ${VEIL_MAX_DIFF}; mean channel difference ${r.veilVsBefore === null ? "n/a" : r.veilVsBefore.toFixed(2)})`);
    if (r.pendingWithoutFullVeil) bad.push(`${r.pendingWithoutFullVeil} frame(s) were drawn while the new frame was incomplete without the held frame fully opaque over them`);
    if (!r.gone) bad.push("the held frame was never removed");
    if (r.before.motion && !r.fadeSeen) bad.push("the held frame was removed without a fade");
  }
  if (r.canvasVsBefore !== null && r.canvasVsBefore < 1) bad.push("the finished canvas does not differ from the frame before the switch");
  return [bad.length ? "EXERCISED-FAIL" : "EXERCISED-PASS", `${f}; held frame vs frame before tap: ${r.veilVsBefore === null ? "n/a" : r.veilVsBefore.toFixed(2)}, frames drawn while incomplete: ${r.pendingSamples}${r.pendingSamples ? "" : " (the new frame completed within the first frame)"}, fade seen: ${r.fadeSeen}, held frame removed: ${r.gone}; finished canvas vs before: ${r.canvasVsBefore === null ? "n/a" : r.canvasVsBefore.toFixed(2)}${bad.length ? "; " + bad.join("; ") : ""}`];
}
