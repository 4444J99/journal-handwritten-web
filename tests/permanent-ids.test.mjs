// Permanent identifiers (JHW #224): the /id/ resolver and the reader's redirect forwarding.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {runInNewContext} from 'node:vm';
import {requestedId, readerBase, target} from '../site/id/resolve.mjs';

const registry = JSON.parse(await fs.readFile(new URL('../site/data/ids.json', import.meta.url), 'utf8'));
const redirects = JSON.parse(await fs.readFile(new URL('../site/data/redirects.json', import.meta.url), 'utf8'));

test('the identifier is read from the path, the query or the fragment, case-insensitively', () => {
  assert.equal(requestedId('/id/vf-0001', '', ''), 'vf-0001');
  assert.equal(requestedId('/id/VF-P001.2/', '', ''), 'vf-p001.2');
  assert.equal(requestedId('/id/', '?vf-p001', ''), 'vf-p001');
  assert.equal(requestedId('/id/VF-S21', '', ''), 'vf-s21');
  assert.equal(requestedId('/id/vf-s1', '', ''), null);
  assert.equal(requestedId('/id/index.html', '', '#vf-0121'), 'vf-0121');
  assert.equal(requestedId('/sub/dir/id/vf-0002', '', ''), 'vf-0002');
  assert.equal(requestedId('/id/', '', ''), null);
  assert.equal(requestedId('/id/diary1', '', ''), null);
  assert.equal(requestedId('/id/%E0%A4%A', '', ''), null);
});

test('the resolver sends every registered identifier to its current address', () => {
  for (const [id, e] of Object.entries(registry.ids)) {
    assert.equal(target(registry, '/id/' + id, '', ''), e.href, id);
    assert.equal(target(registry, '/id/', '?' + id.toUpperCase(), ''), e.href, id);
  }
  // Where vf-0001 leads now comes from the registry, so a forwarded page does not break this test.
  const page1 = registry.ids['vf-0001'].href;
  assert.match(page1, /^\/#read-[A-Za-z0-9]+$/);
  assert.equal(target(registry, '/id/vf-0001', '', ''), page1);
  assert.equal(readerBase('/reader/id/vf-0001'), '/reader/');
  assert.equal(target(registry, '/reader/id/vf-0001', '', ''), '/reader/' + page1.slice(1));
});

test('an unknown or malformed identifier, or a missing registry, opens the reader root', () => {
  assert.equal(target(registry, '/id/vf-9999', '', ''), '/');
  assert.equal(target(registry, '/id/constructor', '', ''), '/');
  assert.equal(target(registry, '/id/', '?__proto__', ''), '/');
  assert.equal(target(null, '/id/vf-0001', '', ''), '/');
  assert.equal(target({ids: {'vf-0001': {href: 'https://elsewhere.invalid/'}}}, '/id/vf-0001', '', ''), '/');
});

test('the resolver page loads the registry beside the reader and only replaces itself', async () => {
  const html = await fs.readFile(new URL('../site/id/index.html', import.meta.url), 'utf8');
  // Module and registry come from the reader root, so /id/<ID>/ (trailing slash) still loads them.
  assert.doesNotMatch(html, /from '\.\/resolve\.mjs'/);
  assert.match(html, /await import\(base \+ 'id\/resolve\.mjs'\)/);
  assert.match(html, /fetch\(base \+ 'data\/ids\.json'/);
  const baseCode = html.slice(html.indexOf('const at = '), html.indexOf('const {target}'));
  for (const [path, want] of [['/id/VF-P001.2/', '/'], ['/id/vf-0001', '/'], ['/id/', '/'], ['/reader/id/vf-0001/', '/reader/']]) {
    assert.equal(runInNewContext(baseCode + 'base', {pathname: path}), want, path);
    assert.equal(readerBase(path), want, path);
  }
  assert.match(html, /location\.replace\(target\(/);
  assert.match(html, /<meta name="robots" content="noindex">/);
  // No visible words: the body holds the script only.
  assert.equal(html.replace(/<script[\s\S]*?<\/script>/g, '').replace(/<head>[\s\S]*<\/head>/, '').replace(/<[^>]+>/g, '').trim(), '');
});

async function forwardHarness() {
  const source = await fs.readFile(new URL('../site/index.html', import.meta.url), 'utf8');
  const a = source.indexOf('let REDIRECTS = null;');
  const b = source.indexOf('/* ---------- notes (JHW #17)', a);
  assert.ok(a > 0 && b > a, 'forwarding block not found in site/index.html');
  return source.slice(a, b);
}

function run(code, hash, map, fetchImpl) {
  const location = {hash, pathname: '/', search: '?x=1'};
  const calls = [];
  const ctx = {location, console, fetch: fetchImpl || (async () => ({ok: true, json: async () => map})),
    history: {replaceState(_s, _t, url) { calls.push(url); location.hash = url.slice(url.indexOf('#')); }}};
  runInNewContext(code + '\nglobalThis.__f = {loadRedirects, forwardHash};', ctx);
  return {ctx, location, calls};
}

test('the reader forwards a listed address to where it lives now, before reading the hash', async () => {
  const code = await forwardHarness();
  const map = {addresses: {'/#read-old1': {id: 'vf-0001', to: '/#read-new1'}, '/#read-new1': {id: 'vf-0001', to: '/#read-new1'}, '/': {to: '/'}}};
  let h = run(code, '#read-old1', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, ['/?x=1#read-new1']);
  h = run(code, '#read-new1', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
  h = run(code, '', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
  h = run(code, '#__proto__', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
});

test('numbered links are never rewritten, so the reader\'s pool gate still runs on them', async () => {
  const code = await forwardHarness();
  const map = {addresses: {'/#p001': {id: 'vf-p001', to: '/#piece/p001/p001-diary1-0'}, '/#P001': {id: 'vf-p001', to: '/#piece/p001/p001-diary1-0'}}};
  for (const hash of ['#p001', '#P001']) {
    const h = run(code, hash, map);
    await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
    assert.deepEqual(h.calls, [], hash);
  }
  // The committed map does list #p001, and the reader still leaves it alone.
  const h = run(code, '#p001', redirects);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
});

test('version addresses are looked up exactly, never lowercased', async () => {
  const code = await forwardHarness();
  const map = {addresses: {'/#piece/p001/p001-a1-0': {id: 'vf-p001.1', to: '/#piece/p001/p001-b1-0'}}};
  let h = run(code, '#WORDS-A1', {addresses: {'/#words-a1': {id: 'vf-0001', to: '/#words-b1'}}});
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, ['/?x=1#words-b1']);
  h = run(code, '#piece/P001/P001-A1-0', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
  h = run(code, '#piece/p001/p001-a1-0', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, ['/?x=1#piece/p001/p001-b1-0']);
});

test('a Coordinates address follows its version and keeps the address part', async () => {
  const code = await forwardHarness();
  const map = {addresses: {'/#piece/p001/p001-a1-0': {id: 'vf-p001.1', to: '/#piece/p001/p001-b1-0'}}};
  let h = run(code, '#piece/p001/p001-a1-0/s2.l3.w1', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, ['/?x=1#piece/p001/p001-b1-0/s2.l3.w1']);
  h = run(code, '#piece/p001/p001-zz-0/s2', map);   // version not in the map: read as given
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
});

test('a focused page address follows its page and keeps the focus', async () => {
  const code = await forwardHarness();
  const map = {addresses: {'/#study-a1': {id: 'vf-0001', to: '/#study-b1'}, '/#read-b1': {id: 'vf-0002', to: '/#read-b1'}}};
  let h = run(code, '#study-a1-2-5', map);
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, ['/?x=1#study-b1-2-5']);
  h = run(code, '#read-b1-0-0', map);   // page did not move: nothing to do
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
  h = run(code, '#STUDY-A1-2-5', map);  // page hashes are case-insensitive, as in readHash()
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, ['/?x=1#study-b1-2-5']);
  h = run(code, '#Read-B1', map);       // same page, other case: nothing to forward
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
  h = run(code, '#study-zz-0-0', map);  // unknown page: read as given
  await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
  assert.deepEqual(h.calls, []);
});

test('without a map (the public build ships none) every hash is read as given', async () => {
  const code = await forwardHarness();
  for (const fetchImpl of [async () => ({ok: false, status: 404}), async () => { throw new Error('offline'); }, async () => ({ok: true, json: async () => ({nope: 1})})]) {
    const h = run(code, '#read-old1', null, fetchImpl);
    h.ctx.console = {warn() {}};
    await h.ctx.__f.loadRedirects(); h.ctx.__f.forwardHash();
    assert.deepEqual(h.calls, []);
  }
});

test('the reader wires forwarding into boot and hashchange', async () => {
  const source = await fs.readFile(new URL('../site/index.html', import.meta.url), 'utf8');
  assert.match(source, /addEventListener\("hashchange", \(\) => \{ forwardHash\(\); applyHash\(readHash\(\), true\); \}\);/);
  assert.match(source, /loadTranslations\(\), loadRedirects\(\),/);
  assert.match(source, /forwardHash\(\);\n\s*const h = readHash\(\);/);
});

test('every committed redirect leads somewhere the registry knows', () => {
  for (const [address, r] of Object.entries(redirects.addresses)) {
    assert.ok(r.to.startsWith('/'), address);
    const view = /^\/#(read|words|study)-/.exec(address);
    if (r.id && view) assert.ok(r.to.startsWith('/#' + view[1] + '-'), address + ' keeps its view');
    else if (r.id) assert.equal(registry.ids[r.id].href, r.to, address);
  }
  for (const id of Object.keys(registry.ids)) assert.ok(redirects.addresses['/id/' + id], id);
});
