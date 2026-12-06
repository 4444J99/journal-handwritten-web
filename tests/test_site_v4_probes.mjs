// The zoom-cap, upright-close and stack-reading checks of tools/verify_site.mjs (tools/site_v4_probes.mjs).
//
// The verdicts are tested on hand-made probe results; the probes themselves run here against a small stand-in for
// the page's test hooks (window.__jc), one that turns close lines upright as site/index.html does and one that does
// not, so a page that lost either v4 change would be reported.
//
//   node --test tests/test_site_v4_probes.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  zoomCapProbe, judgeZoomCap, uprightProbe, judgeUpright, sampleVerdict, turnDeg, judgeStackReading,
  UPRIGHT_FULL_PX, ZOOM_CAP_RANGE, STACK_MOVE_PX,
} from '../tools/site_v4_probes.mjs';

// ------------------------------------------------------------------ verdicts
test('zoom cap: passes when the cap holds and the widest line is about the longer side', () => {
  const [st, obs] = judgeZoomCap({ vw: 1280, vh: 900, s0: 0.2, s1: 2.048, s2: 2.048, lines: 841, widest: 1379, median: 815 });
  assert.equal(st, 'EXERCISED-PASS');
  assert.match(obs, /1\.08 of the screen's longer side/);
});

test('zoom cap: fails when zooming goes on past the cap', () => {
  assert.equal(judgeZoomCap({ vw: 1280, vh: 900, s0: 0.2, s1: 2, s2: 8, lines: 9, widest: 1300, median: 800 })[0], 'EXERCISED-FAIL');
});

test('zoom cap: fails when the closest view is far deeper than one line', () => {
  const [st, obs] = judgeZoomCap({ vw: 1280, vh: 900, s0: 0.2, s1: 7.68, s2: 7.68, lines: 841, widest: 5171, median: 3000 });
  assert.equal(st, 'EXERCISED-FAIL');
  assert.match(obs, /4\.04 of the screen's longer side/);
});

test('zoom cap: fails when the cap leaves a line far narrower than the screen', () => {
  const w = 1280 * (ZOOM_CAP_RANGE[0] - 0.1);
  assert.equal(judgeZoomCap({ vw: 1280, vh: 900, s0: 0.2, s1: 1, s2: 1, lines: 3, widest: w, median: w / 2 })[0], 'EXERCISED-FAIL');
});

test('zoom cap: fails when zooming in does nothing at all', () => {
  assert.equal(judgeZoomCap({ vw: 1280, vh: 900, s0: 2, s1: 2, s2: 2, lines: 3, widest: 1300, median: 700 })[0], 'EXERCISED-FAIL');
});

test('zoom cap: no lines is not exercised', () => {
  assert.equal(judgeZoomCap({ vw: 1, vh: 1, s0: 1, s1: 1, s2: 1, lines: 0, widest: null, median: null })[0], 'NOT-EXERCISED');
});

const S = (o) => ({ k: 's1', r: 1, closeH: 150, farH: 45, closeC: 's1', farC: 's1', closeUp: 's1', closeRot: null, farUp: null, farRot: 's1', ...o });

test('upright sample: pass, fail and unclear', () => {
  assert.equal(sampleVerdict(S({})), 'pass');
  assert.equal(sampleVerdict(S({ closeRot: 's1' })), 'fail', 'close, the line still answers on its turned axis');
  assert.equal(sampleVerdict(S({ farUp: 's1' })), 'fail', 'far, the line answers on the upright axis');
  assert.equal(sampleVerdict(S({ closeUp: null })), 'fail', 'close, nothing on the upright axis');
  assert.equal(sampleVerdict(S({ farRot: null })), 'fail', 'far, nothing on the turned axis');
  assert.equal(sampleVerdict(S({ closeUp: 's9' })), 'unclear', 'a neighbour on top cannot decide');
  assert.equal(sampleVerdict(S({ farRot: 's9' })), 'unclear');
  assert.equal(sampleVerdict(S({ closeRot: 's9', farUp: 's8' })), 'pass', 'other items where the line must not be are fine');
  assert.equal(sampleVerdict(S({ closeC: null, closeUp: null })), 'unclear', 'a line that does not answer at its own centre is hidden or covered');
  assert.equal(sampleVerdict(S({ farC: 's4', farRot: null })), 'unclear');
});

test('upright verdict: any fail fails; only unclear samples are not exercised', () => {
  const base = { lines: 10, tall: 5, turned: 4 };
  assert.equal(judgeUpright({ ...base, samples: [S({}), S({ k: 's2', closeUp: 's2', farRot: 's2' })] })[0], 'EXERCISED-PASS');
  assert.equal(judgeUpright({ ...base, samples: [S({}), S({ closeRot: 's1' })] })[0], 'EXERCISED-FAIL');
  assert.equal(judgeUpright({ ...base, samples: [S({ closeUp: 's9' })] })[0], 'NOT-EXERCISED');
  assert.equal(judgeUpright({ ...base, samples: [] })[0], 'NOT-EXERCISED');
  assert.equal(judgeUpright({ lines: 0, samples: [] })[0], 'NOT-EXERCISED');
});

test('turn shown in whole degrees between -180 and 180', () => {
  assert.equal(turnDeg(Math.PI / 2), 90);
  assert.equal(turnDeg(4.3237), -112);
  assert.equal(turnDeg(-Math.PI), 180);
  assert.equal(turnDeg(2 * Math.PI + 0.1), 6);
});

// ------------------------------------------------------------------ probes against a stand-in page
// Lines laid far apart in world units, each turned; the camera, quad(), zoom() and the long-press hit test follow
// site/index.html: quad() reports the arrangement's turn, while the hit test turns a line upright once it is at
// least 110px tall on screen (when `upright` is on).
function standIn({ upright = true, capFactor = 1.6, vw = 1280, vh = 900, startState = 'lines-poem' } = {}) {
  const lines = [];
  for (let i = 0; i < 12; i++) lines.push({ k: 's' + (i * 3), x: i * 5000, y: (i % 3) * 4000, w: 300 + 20 * i, h: 40 + 5 * i, r: 0.5 + 0.2 * i });
  const BY = Object.fromEntries(lines.map(l => [l.k, l]));
  const cam = { x: 0, y: 0, s: 0.1 };
  const cap = Math.max(vw, vh) * capFactor / 1000;
  let loupeK = null, state = startState;
  const loupeEl = { get hidden() { return loupeK === null; } };
  const turnOf = l => (upright && l.h * cam.s >= UPRIGHT_FULL_PX ? 0 : l.r);
  const jc = {
    cam, settled: true,
    get state() { return state; },
    setState(c, a) { state = c + '-' + a; },
    quad(k) { const l = BY[k]; return l ? { cx: vw / 2 + (l.x - cam.x) * cam.s, cy: vh / 2 + (l.y - cam.y) * cam.s, w: l.w * cam.s, h: l.h * cam.s, r: l.r } : null; },
    zoom(f) { cam.s = Math.min(cap, Math.max(0.001, cam.s * f)); },
    centerOn(k) { const l = BY[k]; cam.x = l.x; cam.y = l.y; },
    drawNow() {},
    loupe() { return loupeK; },
    longPressAt(sx, sy) {
      const wx = cam.x + (sx - vw / 2) / cam.s, wy = cam.y + (sy - vh / 2) / cam.s;
      for (const l of lines) {
        if (state.split('-')[0] !== 'lines') continue;
        const rr = turnOf(l), dx = wx - l.x, dy = wy - l.y, c = Math.cos(-rr), s = Math.sin(-rr);
        const lx = dx * c - dy * s, ly = dx * s + dy * c;
        if (Math.abs(lx) < l.w / 2 && Math.abs(ly) < l.h / 2 * 0.8) { loupeK = l.k; return; }
      }
    },
  };
  return {
    window: { __jc: jc }, innerWidth: vw, innerHeight: vh,
    KeyboardEvent: class { constructor(type, init) { this.type = type; Object.assign(this, init); } },
    document: { querySelector: sel => (sel === '#loupe' ? loupeEl : null), dispatchEvent: e => { if (e.key === 'Escape') loupeK = null; } },
    jc,
  };
}

async function inPage(page, probe) {
  const saved = {};
  const names = ['window', 'innerWidth', 'innerHeight', 'document', 'KeyboardEvent'];
  for (const n of names) saved[n] = Object.getOwnPropertyDescriptor(globalThis, n);
  try {
    for (const n of names) Object.defineProperty(globalThis, n, { value: page[n], configurable: true, writable: true });
    return await probe();
  } finally {
    for (const n of names) { if (saved[n]) Object.defineProperty(globalThis, n, saved[n]); else delete globalThis[n]; }
  }
}

test('probes: a page that turns close lines upright and caps its zoom passes, and the camera is put back', async () => {
  const page = standIn();
  page.jc.cam.x = 123; page.jc.cam.y = 456;
  const z = await inPage(page, zoomCapProbe);
  assert.equal(z.lines, 12);
  assert.equal(judgeZoomCap(z)[0], 'EXERCISED-PASS', judgeZoomCap(z)[1]);
  const u = await inPage(page, uprightProbe);
  assert.ok(u.samples.length > 0);
  const [st, obs] = judgeUpright(u);
  assert.equal(st, 'EXERCISED-PASS', obs);
  assert.deepEqual([page.jc.cam.x, page.jc.cam.y, page.jc.cam.s], [123, 456, 0.1]);
  assert.equal(page.jc.loupe(), null, 'no loupe left open');
});

test('probes: a page that keeps lines turned when close fails upright-close', async () => {
  const u = await inPage(standIn({ upright: false }), uprightProbe);
  const [st, obs] = judgeUpright(u);
  assert.equal(st, 'EXERCISED-FAIL', obs);
});

test('probes: a page whose closest zoom is far deeper than one line fails zoom-cap', async () => {
  const z = await inPage(standIn({ capFactor: 6 }), zoomCapProbe);
  assert.equal(judgeZoomCap(z)[0], 'EXERCISED-FAIL');
});

test('probes: run in the Lines content and return the page to the content it was showing', async () => {
  const page = standIn({ startState: 'pages-scatter' });
  const u = await inPage(page, uprightProbe);
  assert.equal(u.state, 'lines-scatter');
  assert.equal(judgeUpright(u)[0], 'EXERCISED-PASS');
  assert.equal(page.jc.state, 'pages-scatter');
  await inPage(page, zoomCapProbe);
  assert.equal(page.jc.state, 'pages-scatter');
});

// ------------------------------------------------------------------ stack-reading verdict
// A run as tools/verify_site.mjs records it at 1280x900 (shape of the real desktop run, values rounded).
const stackRun = (over = {}) => {
  const top = 904, bottom = 1633, s = 0.9;
  const base = {
    key: 's385', vw: 1280, vh: 900,
    open: { stack: { piece: 'p020', n: 2, pt: 0, front: 'p020-a' }, bounds: { width: 655, height: 1538, top, bottom, tall: true }, cam: { x: 0, y: top, s }, ui: false },
    wheelY: top + 120 / s, arrowY: top + 162 / s, dragY: top + 500 / s, dragPt: 0, dragFront: 'p020-a',
    maxY: bottom, minY: top, uiDuring: false,
  };
  return { ...base, ...over, open: { ...base.open, ...(over.open || {}) } };
};

test('stack reading: passes when the poem opens on its first lines at reading size and every input scrolls it, clamped', () => {
  const [st, obs] = judgeStackReading(stackRun());
  assert.equal(st, 'EXERCISED-PASS', obs);
  assert.match(obs, /on its first lines/);
  assert.match(obs, /by an upward drag 500px/);
});

test('stack reading: fails when the poem opens away from its first lines', () => {
  const r = stackRun(); r.open = { ...r.open, cam: { ...r.open.cam, y: r.open.bounds.top + 200 } };
  r.wheelY += 200; r.arrowY += 200; r.dragY += 200;
  const [st, obs] = judgeStackReading(r);
  assert.equal(st, 'EXERCISED-FAIL');
  assert.match(obs, /opened 180px from its first lines/);
});

test('stack reading: fails when the poem opens whole (at the fit scale) instead of at reading size', () => {
  const r = stackRun(); r.open = { ...r.open, cam: { ...r.open.cam, s: 0.4 } };
  const [st, obs] = judgeStackReading(r);
  assert.equal(st, 'EXERCISED-FAIL');
  assert.match(obs, /not above the whole-sheet fit/);
});

test('stack reading: fails when a vertical drag peels the stack instead of scrolling', () => {
  const r = stackRun({ dragY: stackRun().open.cam.y, dragPt: 1, dragFront: 'p020-b' });
  const [st, obs] = judgeStackReading(r);
  assert.equal(st, 'EXERCISED-FAIL');
  assert.match(obs, /the drag peeled the stack/);
  assert.match(obs, /an upward drag moved the poem 0px down/);
});

test('stack reading: fails when the wheel or the arrow does not scroll', () => {
  const y = stackRun().open.cam.y;
  assert.match(judgeStackReading(stackRun({ wheelY: y }))[1], /one wheel notch moved the poem 0px/);
  assert.match(judgeStackReading(stackRun({ arrowY: y + (STACK_MOVE_PX - 2) / 0.9 }))[1], /the down arrow moved the poem 6px/);
  assert.equal(judgeStackReading(stackRun({ arrowY: y }))[0], 'EXERCISED-FAIL');
});

test('stack reading: fails when scrolling is not clamped to the poem', () => {
  const r = stackRun();
  assert.match(judgeStackReading({ ...r, maxY: r.open.bounds.bottom + 300 })[1], /wheeling far down stopped 270px from the poem's end/);
  assert.match(judgeStackReading({ ...r, minY: r.open.bounds.top - 100 })[1], /wheeling far up stopped -90px from the poem's first lines/);
});

test('stack reading: fails when the controls show while scrolling', () => {
  assert.match(judgeStackReading(stackRun({ uiDuring: true }))[1], /controls were showing/);
});

test('stack reading: fails with the recorded camera settle timeout', () => {
  const [status, observed] = judgeStackReading(stackRun({
    settleTimeouts: ['opening arrangement (lines-poem, 100 samples)'],
  }));
  assert.equal(status, 'EXERCISED-FAIL');
  assert.match(observed, /camera settle timed out: opening arrangement \(lines-poem, 100 samples\)/);
});

test('stack reading: a failure carries the wheel diagnostics, a pass does not', () => {
  const diag = { seen: 0, target: 'CANVAS#cv.', body: '' };
  const failed = judgeStackReading(stackRun({ uiDuring: true, wheelDiag: diag }));
  assert.match(failed[1], /wheel diagnostics: \{"seen":0,"target":"CANVAS#cv\."/);
  assert.doesNotMatch(judgeStackReading(stackRun({ wheelDiag: diag }))[1], /wheel diagnostics/);
});

test('stack reading: not exercised without a key, an opened stack, several versions or a tall poem', () => {
  assert.equal(judgeStackReading(null)[0], 'NOT-EXERCISED');
  assert.equal(judgeStackReading({ key: null })[0], 'NOT-EXERCISED');
  const none = judgeStackReading({ key: 's1', open: { focus: null, state: 'pages-poem', stack: null, ui: false } });
  assert.equal(none[0], 'NOT-EXERCISED');
  assert.match(none[1], /focused: null; content-arrangement pages-poem/);
  const one = stackRun(); one.open = { ...one.open, stack: { ...one.open.stack, n: 1 } };
  assert.match(judgeStackReading(one)[1], /a single version/);
  const short = stackRun(); short.open = { ...short.open, bounds: { ...short.open.bounds, tall: false } };
  assert.match(judgeStackReading(short)[1], /not too tall/);
});

test('stack reading: same run, same verdict text', () => {
  assert.deepEqual(judgeStackReading(stackRun()), judgeStackReading(stackRun()));
});
