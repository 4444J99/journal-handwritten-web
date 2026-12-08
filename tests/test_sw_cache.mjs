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

function worker({online = true, network = {}, slowOpen = false, missing = []} = {}) {
  const handlers = {};
  const stores = new Map();
  const store = name => { if (!stores.has(name)) stores.set(name, new Map()); return stores.get(name); };
  const caches = {
    open: async name => (slowOpen && await new Promise(r => setTimeout(r, 5)), {
      put: async (req, res) => { store(name).set(req.url, res); },
      add: async path => {
        if (missing.includes(path)) throw new Error('404 ' + path);
        store(name).set(ORIGIN + '/' + path, new Response('installed ' + path));
      },
      match: async () => undefined,
      addAll: async paths => { for (const path of paths) await caches_add(name, path); },
    }),
    match: async req => { for (const s of stores.values()) if (s.has(req.url)) return s.get(req.url); return undefined; },
    keys: async () => [...stores.keys()],
    delete: async name => stores.delete(name),
  };
  const caches_add = async (name, path) => {
    if (missing.includes(path)) throw new Error('404 ' + path);
    store(name).set(ORIGIN + '/' + path, new Response('installed ' + path));
  };
  const fetched = [];
  const fetch = async req => {
    fetched.push(req.url);
    if (!online) throw new TypeError('offline');
    return new Response(network[new URL(req.url).pathname] ?? 'net', {status: 200});
  };
  const self = {location: {origin: ORIGIN}, registration: {scope: ORIGIN + '/'}, addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() {}, clients: {claim() {}}};
  vm.runInNewContext(SW, {self, caches, fetch, URL, Response, Request, Promise});
  const respond = async path => {
    let p = null;
    handlers.fetch({request: {method: 'GET', url: ORIGIN + path}, waitUntil() {}, respondWith: r => { p = r; }});
    if (!p) return undefined;
    const res = await p;
    await new Promise(r => setTimeout(r, 0)); // let the background cache.put settle
    return res;
  };
  // the page reads the body as soon as it has the response, before a slow cache has opened
  const read = async path => {
    let p = null;
    handlers.fetch({request: {method: 'GET', url: ORIGIN + path}, waitUntil() {}, respondWith: r => { p = r; }});
    const body = await (await p).text();
    await new Promise(r => setTimeout(r, 20));
    return body;
  };
  const install = async () => {
    let pending;
    handlers.install({waitUntil: promise => { pending = promise; }});
    await pending;
  };
  const activate = async () => {
    let pending;
    handlers.activate({waitUntil: promise => { pending = promise; }});
    await pending;
  };
  return {respond, read, install, activate, stores, fetched, setOnline: v => { online = v; }, network};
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

test('activating a changed cache version removes the old cache', async () => {
  const w = worker();
  w.stores.set('jhw-old', new Map());
  w.stores.set('jhw-v3', new Map());
  await w.activate();
  assert.deepEqual([...w.stores.keys()], ['jhw-v3']);
});

test('an outgoing worker does not recreate its cache after activate deleted it', async () => {
  const w = worker({network: {'/img/m/p001.jpg': 'scan'}});
  await w.install();
  await w.respond('/img/m/p001.jpg');
  assert.ok(w.stores.has('jhw-v3'));
  w.stores.set('jhw-v3-next', new Map());
  w.stores.delete('jhw-v3');
  await w.respond('/img/m/p001.jpg');
  await new Promise(r => setTimeout(r, 20));
  assert.equal(w.stores.has('jhw-v3'), false, 'store must not recreate the deleted cache');
  assert.ok(w.stores.has('jhw-v3-next'));
});

test('a response the page reads at once is still cached when the cache opens late', async () => {
  // Review finding on #475: res.clone() inside caches.open().then() ran after the body was consumed.
  const w = worker({slowOpen: true, network: {'/img/a/t0.jpg': 'atlas', '/img/m/p001.jpg': 'scan', '/fonts/handwriting.woff2': 'font'}});
  for (const path of ['/img/a/t0.jpg', '/img/m/p001.jpg', '/fonts/handwriting.woff2']) {
    assert.equal(await w.read(path), w.network[path]);
  }
  w.setOnline(false);
  assert.equal(await (await w.respond('/img/a/t0.jpg')).text(), 'atlas', 'the atlas was stored for offline use');
  assert.equal(await (await w.respond('/img/m/p001.jpg')).text(), 'scan');
  assert.equal(await (await w.respond('/fonts/handwriting.woff2')).text(), 'font');
});

test('install succeeds when the public build omits optional files, and still stores the ones it has', async () => {
  const w = worker({missing: ['img/a/k1.jpg', 'img/a/t1.jpg', 'data/dates.json', 'data/notes.json', 'data/pools.json', 'data/redirects.json', 'data/witnesses.json']});
  await w.install();
  await new Promise(r => setTimeout(r, 20)); // optional precache is fire-and-forget after the core
  const keys = [...w.stores.get('jhw-v3').keys()].map(k => new URL(k).pathname);
  assert.ok(keys.includes('/index.html') && keys.includes('/data/j.json') && keys.includes('/img/a/k0.jpg'));
  assert.ok(keys.includes('/piece-nav.mjs') && keys.includes('/search-layer.mjs') && keys.includes('/witnesses-layer.mjs'), 'reader modules are precached');
  assert.ok(!keys.includes('/img/a/k1.jpg'));
});

test('install skipWaiting runs after the core precache without waiting for optional files', async () => {
  const handlers = {};
  const stores = new Map();
  let optionalStarted = false;
  let skipAt = null;
  let release;
  const gate = new Promise(r => { release = r; });
  const caches = {
    open: async name => ({
      add: async path => {
        if (path === 'index.html' || path === 'data/j.json') {
          if (!stores.has(name)) stores.set(name, new Map());
          stores.get(name).set(ORIGIN + '/' + path, new Response('core'));
          return;
        }
        optionalStarted = true;
        await gate;
        if (!stores.has(name)) stores.set(name, new Map());
        stores.get(name).set(ORIGIN + '/' + path, new Response('optional'));
      },
      match: async () => undefined,
      addAll: async paths => {
        if (!stores.has(name)) stores.set(name, new Map());
        for (const path of paths) stores.get(name).set(ORIGIN + '/' + path, new Response('core'));
      },
    }),
    match: async () => undefined,
    keys: async () => [...stores.keys()],
    delete: async name => stores.delete(name),
  };
  const self = {
    location: {origin: ORIGIN},
    registration: {scope: ORIGIN + '/'},
    addEventListener: (t, f) => { handlers[t] = f; },
    skipWaiting() { skipAt = true; },
    clients: {claim() {}},
  };
  vm.runInNewContext(SW, {self, caches, fetch: async () => new Response('net'), URL, Response, Request, Promise});
  let pending;
  handlers.install({waitUntil: p => { pending = p; }});
  await pending;
  await new Promise(r => setTimeout(r, 5)); // the background fill starts a few async hops after install resolves
  assert.ok(skipAt !== null, 'skipWaiting ran while the optional adds were still held');
  assert.equal(optionalStarted, true, 'optional precache was kicked off');
  assert.deepEqual([...stores.get('jhw-v3').keys()].map(k => new URL(k).pathname).sort(), ['/data/j.json', '/index.html']);
  release();
  await new Promise(r => setImmediate(r));
});

test('install is refused when the shell itself cannot be fetched', async () => {
  const w = worker({missing: ['index.html']});
  await assert.rejects(w.install());
});

test('the shell and data are refreshed on every good fetch, so offline serves the newest copy', async () => {
  const w = worker({network: {'/index.html': 'shell-1', '/data/j.json': 'coords-1'}});
  await w.install();
  await w.respond('/index.html');
  await w.respond('/data/j.json');
  w.network['/index.html'] = 'shell-2';
  w.network['/data/j.json'] = 'coords-2';
  await w.respond('/index.html');
  await w.respond('/data/j.json');
  w.setOnline(false);
  assert.equal(await (await w.respond('/index.html')).text(), 'shell-2');
  assert.equal(await (await w.respond('/data/j.json')).text(), 'coords-2');
});

test('offline, the site root falls back to the stored index.html', async () => {
  const w = worker({network: {'/index.html': 'the shell'}});
  await w.install();
  await w.respond('/index.html');
  w.setOnline(false);
  assert.equal(await (await w.respond('/')).clone().text(), 'the shell');
  assert.equal(await (await w.respond('/some/dir/')).clone().text(), 'the shell');
});

test('a file that is neither cached nor reachable fails instead of returning the shell', async () => {
  const w = worker();
  await w.install();
  w.setOnline(false);
  const res = await w.respond('/data/unknown.json');
  assert.equal(res.type, 'error');
});

test('a version bump installs under a new cache name and activate deletes every other cache', async () => {
  const bumped = SW.replace("CACHE_VERSION = 'jhw-v3'", "CACHE_VERSION = 'jhw-v4'");
  assert.notEqual(bumped, SW);
  const keep = new Map();
  const stores = new Map([['jhw-v3', new Map([[ORIGIN + '/index.html', new Response('old')]])], ['unrelated', new Map()]]);
  const handlers = {};
  const caches = {
    open: async name => ({
      put: async (req, res) => { if (!stores.has(name)) stores.set(name, new Map()); stores.get(name).set(req.url, res); },
      add: async path => { if (!stores.has(name)) stores.set(name, new Map()); stores.get(name).set(ORIGIN + '/' + path, new Response('new ' + path)); },
      match: async () => undefined,
      addAll: async paths => { if (!stores.has(name)) stores.set(name, new Map()); for (const p of paths) stores.get(name).set(ORIGIN + '/' + p, new Response('new ' + p)); },
    }),
    match: async req => { for (const s of stores.values()) if (s.has(req.url)) return s.get(req.url); return undefined; },
    keys: async () => [...stores.keys()],
    delete: async name => stores.delete(name),
  };
  const self = {location: {origin: ORIGIN}, registration: {scope: ORIGIN + '/'}, addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() { keep.set('skipped', true); }, clients: {claim() { keep.set('claimed', true); }}};
  vm.runInNewContext(bumped, {self, caches, fetch: async () => new Response('net'), URL, Response, Request, Promise});
  let pending;
  handlers.install({waitUntil: p => { pending = p; }});
  await pending;
  assert.deepEqual([...stores.keys()].sort(), ['jhw-v3', 'jhw-v4', 'unrelated'], 'the new cache is built beside the old one');
  assert.equal(keep.get('skipped'), true, 'the new worker does not wait for tabs to close');
  handlers.activate({waitUntil: p => { pending = p; }});
  await pending;
  assert.deepEqual([...stores.keys()], ['jhw-v4'], 'only the new cache remains');
  assert.equal(keep.get('claimed'), true, 'open pages are controlled by the new worker at once');
  assert.equal(await (await caches.match(new Request(ORIGIN + '/index.html'))).text(), 'new index.html');
});

test('an update shows no text: the worker and the page registration have no prompt or banner', () => {
  assert.doesNotMatch(SW, /postMessage|showNotification|confirm\(|alert\(/);
  const html = readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
  const start = html.indexOf("navigator.serviceWorker.register");
  const block = html.slice(start - 200, start + 300);
  assert.doesNotMatch(block, /controllerchange|updatefound|confirm\(|alert\(|prompt\(|innerHTML|textContent/);
});

test('fetch events keep the worker alive for optional precache without delaying activate or responses', async () => {
  const handlers = {};
  let finished = 0;
  const caches = {
    open: async () => ({
      add: async path => { if (path !== 'index.html' && path !== 'data/j.json') { await new Promise(r => setTimeout(r, 40)); finished++; } },
      match: async () => undefined,
      addAll: async () => {},
      put: async () => {},
    }),
    match: async () => undefined,
    keys: async () => ['jhw-v3'],
    delete: async () => true,
  };
  const self = {location: {origin: ORIGIN}, registration: {scope: ORIGIN + '/'}, addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() {}, clients: {claim() {}}};
  vm.runInNewContext(SW, {self, caches, fetch: async () => new Response('net'), URL, Response, Request, Promise});
  let install; handlers.install({waitUntil: p => { install = p; }});
  await install;
  let activate; handlers.activate({waitUntil: p => { activate = p; }});
  await activate;
  assert.equal(finished, 0, 'activate did not wait for the optional adds');
  let lifetime = null, responded = null;
  handlers.fetch({request: {method: 'GET', url: ORIGIN + '/index.html'}, waitUntil: p => { lifetime = p; }, respondWith: r => { responded = r; }});
  assert.ok(lifetime, 'the fetch event extends the worker lifetime');
  await responded;
  assert.equal(finished, 0, 'the response was not held for the optional adds');
  await lifetime;
  assert.ok(finished > 0, 'the lifetime promise covers the optional adds');
});

test('a restarted worker refills only the optional files its cache lacks, on its first fetch', async () => {
  const handlers = {};
  const held = new Set(['index.html', 'data/j.json', 'reader-coords.js']);
  const added = [];
  const caches = {
    open: async () => ({
      match: async path => (held.has(path) ? new Response('held') : undefined),
      add: async path => { added.push(path); held.add(path); },
      addAll: async () => {},
      put: async () => {},
    }),
    match: async () => undefined,
    keys: async () => ['jhw-v3'],
    delete: async () => true,
  };
  const self = {location: {origin: ORIGIN}, registration: {scope: ORIGIN + '/'}, addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() {}, clients: {claim() {}}};
  vm.runInNewContext(SW, {self, caches, fetch: async () => new Response('net'), URL, Response, Request, Promise});
  let lifetime = null, responded = null;
  handlers.fetch({request: {method: 'GET', url: ORIGIN + '/index.html'}, waitUntil: p => { lifetime = p; }, respondWith: r => { responded = r; }});
  await responded;
  await lifetime;
  assert.ok(added.includes('data/search.json'), 'a missing optional file was fetched after restart');
  assert.equal(added.includes('reader-coords.js'), false, 'a file already cached was not fetched again');
  assert.equal(added.includes('index.html'), false);
});

test('a restarted outgoing worker does not recreate its deleted cache while refilling', async () => {
  const handlers = {};
  let opened = 0;
  const caches = {
    open: async () => { opened++; return {match: async () => undefined, add: async () => {}, addAll: async () => {}, put: async () => {}}; },
    match: async () => undefined,
    keys: async () => ['jhw-v4'],
    delete: async () => true,
  };
  const self = {location: {origin: ORIGIN}, registration: {scope: ORIGIN + '/'}, addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() {}, clients: {claim() {}}};
  vm.runInNewContext(SW, {self, caches, fetch: async () => new Response('net'), URL, Response, Request, Promise});
  let lifetime = null;
  handlers.fetch({request: {method: 'POST', url: ORIGIN + '/x'}, waitUntil: p => { lifetime = p; }, respondWith() {}});
  await lifetime;
  assert.equal(opened, 0);
});
