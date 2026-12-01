// Headless Chrome test of the Studio's Verify tab: the real page, the real adapter,
// wrangler pages dev with a fresh local D1 (never a live database). Keys are sent as
// keyboard events, and the server's review documents are read back after each one.
// Same harness as browser-smoke.test.mjs; skipped (visibly) when Chrome is not installed.
// Only counters, ids, statuses and equality results are read; no line text is printed.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { makeKey, signRS256, claims, startJwks } from './helpers/jwt.mjs';
import { startPagesDev, freePort, SCRATCH, STUDIO_CF } from './helpers/wrangler.mjs';
import silentBrowser from '../../tools/silent_browser.cjs'; const { silentChromeArgs } = silentBrowser;

const CHROME = process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const HAVE_CHROME = fs.existsSync(CHROME);
const AUD = 'verify-aud';
const OWNER = 'owner@example.test';
const READER = 'reader@example.test';
const DATA = JSON.parse(fs.readFileSync(path.join(STUDIO_CF, '..', 'studio', 'data', 'review.json'), 'utf8'));
const MACHINE = new Map();
for (const p of DATA.pages) for (const b of p.blocks) for (const l of b.lines) MACHINE.set(l.id, l.tx);

let jwks, srv, key, iss, chrome, wsUrl, profile;
const tok = email => signRS256(key, claims({ iss, aud: AUD, email }));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const reviews = async () => (await fetch(srv.base + '/api/db/reviews', { headers: { 'Cf-Access-Jwt-Assertion': tok(OWNER) } })).json();

class Cdp {
  constructor(url) { this.ws = new WebSocket(url); this.id = 0; this.pending = new Map(); this.opened = new Promise((res, rej) => { this.ws.onopen = res; this.ws.onerror = rej; }); this.ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && this.pending.has(d.id)) { const { res, rej } = this.pending.get(d.id); this.pending.delete(d.id); d.error ? rej(new Error(JSON.stringify(d.error))) : res(d.result); } }; }
  send(method, params = {}, sessionId) { const id = ++this.id; return new Promise((res, rej) => { this.pending.set(id, { res, rej }); this.ws.send(JSON.stringify({ id, method, params, sessionId })); }); }
  close() { try { this.ws.close(); } catch { /* ignore */ } }
}
async function openPage(email) {
  const cdp = new Cdp(wsUrl); await cdp.opened;
  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
  const s = (m, p) => cdp.send(m, p, sessionId);
  await s('Page.enable'); await s('Runtime.enable'); await s('Network.enable');
  await s('Network.setExtraHTTPHeaders', { headers: { 'Cf-Access-Jwt-Assertion': tok(email) } });
  await s('Page.navigate', { url: srv.base + '/' });
  const ev = async expr => { const r = await s('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw new Error('page error: ' + JSON.stringify(r.exceptionDetails).slice(0, 300)); return r.result.value; };
  return { cdp, s, ev };
}
async function waitFor(ev, expr, ms = 15000) {
  const end = Date.now() + ms; let last;
  while (Date.now() < end) { try { last = await ev(expr); if (last) return last; } catch { /* page still loading */ } await sleep(150); }
  throw new Error('timed out waiting for: ' + expr + ' (last: ' + JSON.stringify(last) + ')');
}
// A keydown on the document (or on a given element), as a real key press delivers it.
const press = (p, k, { repeat = false, on = 'document' } = {}) =>
  p.ev(`(${on === 'document' ? 'document' : `document.querySelector(${JSON.stringify(on)})`}).dispatchEvent(new KeyboardEvent('keydown', { key: ${JSON.stringify(k)}, repeat: ${repeat}, bubbles: true, cancelable: true })), true`);
const num = (p, sel) => p.ev(`Number(document.querySelector(${JSON.stringify(sel)})?.textContent)`);
const curLine = p => p.ev(`document.querySelector('.vf-read')?.dataset.line || null`);

before(async () => {
  if (!HAVE_CHROME) return;
  key = makeKey('verify-kid');
  jwks = await startJwks({ keys: [key] });
  const team = `127.0.0.1:${jwks.port}`; iss = `https://${team}`;
  srv = await startPagesDev({ ACCESS_TEAM_DOMAIN: team, ACCESS_AUD: AUD, OWNER_EMAILS: OWNER, READONLY_EMAILS: READER, ACCESS_JWKS_URL_TEST: `http://${team}/cdn-cgi/access/certs` }, 'verify');
  profile = path.join(SCRATCH, `chrome-profile-verify-${process.pid}-${Date.now()}`);
  fs.mkdirSync(profile, { recursive: true });
  const port = await freePort();
  chrome = spawn(CHROME, silentChromeArgs(['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--disable-extensions', '--window-size=1200,900', 'about:blank']), { stdio: 'ignore' });
  for (let i = 0; i < 100 && !wsUrl; i++) {
    await sleep(200);
    try { wsUrl = (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).webSocketDebuggerUrl; } catch { /* not up yet */ }
  }
  if (!wsUrl) throw new Error('Chrome DevTools endpoint did not come up');
}, { timeout: 180000 });

after(async () => {
  if (chrome) { chrome.kill('SIGTERM'); setTimeout(() => chrome.kill('SIGKILL'), 3000).unref(); }
  if (srv) await srv.stop();
  if (jwks) await jwks.close();
});

test('owner: next-up order, one key per line, correction field, skip and step, counts', { skip: !HAVE_CHROME && 'Chrome not installed', timeout: 120000 }, async () => {
  const p = await openPage(OWNER);
  try {
    await waitFor(p.ev, `document.querySelector('#save')?.textContent === 'Synced'`);
    await p.ev(`document.querySelector('[data-view="verify"]').click(), true`);
    await waitFor(p.ev, `document.querySelectorAll('#v-verify .vf-list .qi').length > 0`);
    // Next up: every piece with lines (lines outside the pieces excluded), fewest left first.
    const lefts = await p.ev(`[...document.querySelectorAll('#v-verify .vf-list .qi')].map(b => Number(b.dataset.left))`);
    const pieces = DATA.items.filter(it => it.g !== 4 && it.versions.some(v => v.blocks.some(b => DATA.pages.find(pg => pg.id === v.page).blocks[b].lines.length)));
    assert.equal(lefts.length, pieces.length);
    for (let i = 1; i < lefts.length; i++) assert.ok(lefts[i - 1] <= lefts[i], 'list is ordered by lines left');
    const queue0 = lefts.reduce((a, b) => a + b, 0);
    assert.equal(await p.ev(`document.querySelector('#vf-sum').textContent.startsWith('${queue0} lines left')`), true);

    // Open a piece with at least three lines left: j moves the selection, Enter opens it.
    const target = lefts.findIndex(n => n >= 3);
    assert.ok(target >= 0);
    for (let i = 0; i < target; i++) await press(p, 'j');
    await press(p, 'Enter');
    await waitFor(p.ev, `!!document.querySelector('#vf-left')`);
    const left0 = await num(p, '#vf-left');
    assert.equal(left0, lefts[target]);
    assert.equal(await num(p, '#vf-queue'), queue0);

    // c confirms the line on screen, writes one confirmation, and moves to the next unverified line.
    const first = await curLine(p);
    await press(p, 'c');
    await waitFor(p.ev, `document.querySelector('#save').textContent === 'Saved'`);
    let body = await reviews();
    assert.equal(body.docs.length, 1, 'one keypress, one document');
    let doc = body.docs.find(d => d.id === first);
    assert.ok(doc, 'the document is for the line that was on screen');
    assert.deepEqual(Object.keys(doc.data).sort(), ['at', 'original', 'status']);
    assert.equal(doc.data.status, 'confirmed');
    assert.ok(doc.data.original === MACHINE.get(first), 'original is the machine reading');
    const second = await curLine(p);
    assert.notEqual(second, first);
    await waitFor(p.ev, `Number(document.querySelector('#vf-left').textContent) === ${left0 - 1} && Number(document.querySelector('#vf-queue').textContent) === ${queue0 - 1}`);

    // A held key (auto-repeat) never confirms another line.
    await press(p, 'c', { repeat: true });
    await sleep(600);
    assert.equal((await reviews()).docs.length, 1);
    assert.equal(await curLine(p), second);

    // e opens the correction field with the machine reading; Enter saves and advances.
    await press(p, 'e');
    await waitFor(p.ev, `!!document.querySelector('#vf-ta')`);
    assert.equal(await p.ev(`document.querySelector('#vf-ta').value === ${JSON.stringify(MACHINE.get(second))}`), true, 'field is pre-filled with the reading');
    // keys typed into the field are text, not commands
    await press(p, 'c', { on: '#vf-ta' });
    await sleep(300);
    assert.equal((await reviews()).docs.length, 1);
    await p.ev(`(() => { const t = document.querySelector('#vf-ta'); t.value = t.value + ' fixture'; t.dispatchEvent(new Event('input')); return true; })()`);
    await press(p, 'Enter', { on: '#vf-ta' });
    await waitFor(p.ev, `document.querySelector('#save').textContent === 'Saved' && !document.querySelector('#vf-ta')`);
    body = await reviews();
    assert.equal(body.docs.length, 2);
    doc = body.docs.find(d => d.id === second);
    assert.deepEqual(Object.keys(doc.data).sort(), ['at', 'original', 'status', 'text']);
    assert.equal(doc.data.status, 'corrected');
    assert.ok(doc.data.original === MACHINE.get(second) && doc.data.text === MACHINE.get(second) + ' fixture');
    const third = await curLine(p);
    assert.ok(third !== second && third !== first);

    // s skips (no write), k goes back to a reviewed line, j forward again; Escape returns to the list.
    if (left0 > 3) { await press(p, 's'); assert.notEqual(await curLine(p), third); await press(p, 'k'); }
    await press(p, 'k');
    assert.equal(await curLine(p), second);
    assert.equal(await p.ev(`document.querySelector('#vf-confirm').disabled`), true, 'a reviewed line cannot be confirmed again');
    await press(p, 'c');
    await press(p, 'j');
    assert.equal(await curLine(p), third);
    assert.equal((await reviews()).docs.length, 2, 'stepping and skipping write nothing');

    // A reload reopens the same piece with the same counts.
    await p.s('Page.navigate', { url: srv.base + '/' });
    await waitFor(p.ev, `document.querySelector('#save')?.textContent === 'Synced'`);
    await p.ev(`document.querySelector('[data-view="verify"]').click(), true`);
    await waitFor(p.ev, `Number(document.querySelector('#vf-left')?.textContent) === ${left0 - 2}`);
    assert.equal(await num(p, '#vf-queue'), queue0 - 2);
    await press(p, 'Escape');
    await waitFor(p.ev, `!!document.querySelector('#vf-sum')`);
    assert.equal(await p.ev(`document.querySelector('#vf-sum').textContent.startsWith('${queue0 - 2} lines left')`), true);
  } finally { p.cdp.close(); }
});

test('read-only email: Verify keys change nothing', { skip: !HAVE_CHROME && 'Chrome not installed', timeout: 60000 }, async () => {
  const p = await openPage(READER);
  try {
    await waitFor(p.ev, `document.querySelector('#save')?.textContent === 'Read-only'`);
    await p.ev(`document.querySelector('[data-view="verify"]').click(), true`);
    await waitFor(p.ev, `!!document.querySelector('#vf-sum') || !!document.querySelector('#vf-left')`);
    if (await p.ev(`!!document.querySelector('#vf-sum')`)) await press(p, 'Enter');
    await waitFor(p.ev, `!!document.querySelector('#vf-left')`);
    const before = (await reviews()).rev;
    for (const k of ['c', 'e', 'u']) await press(p, k);
    await sleep(800);
    assert.equal((await reviews()).rev, before);
    assert.equal(await p.ev(`!!document.querySelector('#vf-ta')`), false);
  } finally { p.cdp.close(); }
});
