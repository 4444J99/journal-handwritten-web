// Cache policy of the reader's service worker (site/sw.js), run against fake caches and fetch.
// Review finding on JHW #328: every build repacks the selected pages into the same atlas URLs
// (img/a/t0.jpg, img/a/k0.jpg) and writes their new coordinates to data/j.json, so an atlas served
// stale-while-revalidate would put a previous release's handwriting under fresh coordinates.
// Atlases are network-first with the cache as the offline fallback; other scans keep
// stale-while-revalidate.
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const SW = readFileSync(new URL('../site/sw.js', import.meta.url), 'utf8');
const ORIGIN = 'https://reader.example';

function worker({online = true, network = {}} = {}) {
  const handlers = {};
  const stores = new Map();
  const store = name => { if (!stores.has(name)) stores.set(name, new Map()); return stores.get(name); };
  const caches = {
    open: async name => ({
      put: async (req, res) => { store(name).set(req.url, res); },
      add: async () => { throw new Error('no font'); },
    }),
    match: async req => { for (const s of stores.values()) if (s.has(req.url)) return s.get(req.url); return undefined; },
    keys: async () => [...stores.keys()],
    delete: async name => stores.delete(name),
  };
  const fetched = [];
  const fetch = async req => {
    fetched.push(req.url);
    if (!online) throw new TypeError('offline');
    return new Response(network[new URL(req.url).pathname] ?? 'net', {status: 200});
  };
  const self = {location: {origin: ORIGIN}, addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() {}, clients: {claim() {}}};
  vm.runInNewContext(SW, {self, caches, fetch, URL, Response, Promise});
  const respond = async path => {
    let p = null;
    handlers.fetch({request: {method: 'GET', url: ORIGIN + path}, respondWith: r => { p = r; }});
    if (!p) return undefined;
    const res = await p;
    await new Promise(r => setTimeout(r, 0)); // let the background cache.put settle
    return res;
  };
  return {respond, stores, fetched, setOnline: v => { online = v; }, network};
}

test('an atlas is fetched from the network even when an older copy is cached', async () => {
  const w = worker({network: {'/img/a/t0.jpg': 'release-1'}});
  assert.equal(await (await w.respond('/img/a/t0.jpg')).text(), 'release-1');
  w.network['/img/a/t0.jpg'] = 'release-2';
  assert.equal(await (await w.respond('/img/a/t0.jpg')).text(), 'release-2', 'the new release atlas, not the cached one');
});

test('an atlas falls back to the cached copy offline', async () => {
  const w = worker({network: {'/img/a/k0.jpg': 'held'}});
  await w.respond('/img/a/k0.jpg');
  w.setOnline(false);
  assert.equal(await (await w.respond('/img/a/k0.jpg')).text(), 'held');
  const missing = await w.respond('/img/a/t1.jpg');
  assert.equal(missing.type, 'error', 'an atlas never cached is a network error offline, not a hang');
});

test('page scans outside the atlases stay stale-while-revalidate', async () => {
  const w = worker({network: {'/img/m/p001.jpg': 'first'}});
  await w.respond('/img/m/p001.jpg');
  w.network['/img/m/p001.jpg'] = 'second';
  assert.equal(await (await w.respond('/img/m/p001.jpg')).text(), 'first', 'served from cache at once');
  assert.equal(await (await w.respond('/img/m/p001.jpg')).text(), 'second', 'refreshed in the background');
});

test('the cache version moved past the one that held atlases stale', () => {
  assert.doesNotMatch(SW, /CACHE_VERSION = 'jhw-v1'/);
});
