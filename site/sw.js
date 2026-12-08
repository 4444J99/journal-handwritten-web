// Offline service worker for the journal reader (journal-handwritten-web #29).
//
// Cache policy, by design:
// - The handwriting font (fonts/handwriting.woff2) is immutable content:
//   cache-first, and a font change ships with a CACHE_VERSION bump, so a
//   stale font can never outlive its version.
// - Page scans (img/**) are content-stable (MANIFEST.sha256 checksums them):
//   stale-while-revalidate, so a held page stays readable offline and
//   refreshes in the background.
// - Except the atlases (img/a/**): every build repacks the selected pages into
//   the same atlas URLs and writes their new coordinates to data/j.json, which
//   is network-first. A stale atlas under fresh coordinates would show the
//   wrong handwriting, so atlases are network-first too, with the cached copy
//   only as the offline fallback. (Review finding on JHW #328.)
// - The shell (index.html, data/j.json) is installed as one atomic set; the reader's modules, data files
//   and atlases are installed best-effort. Every other same-origin file is network-first, and every
//   successful response is stored again, so the offline copy is the last one the network served and
//   never an older shell paired with newer atlases. The address '/' falls back to the stored index.html.
// - Only same-origin GET requests are handled. Cross-origin and non-GET
//   requests pass through untouched.
// The worker is best-effort: registration is guarded in site/index.html, and
// the reader works exactly as before when registration is refused.
// v3: adds the complete reader shell so a controlled reload works offline.
const CACHE_VERSION = 'jhw-v3';
const FONT_URL = 'fonts/handwriting.woff2';
// Installed as the atomic core: without these two the reader cannot start offline, so a worker that
// cannot fetch them must not install.
const PRECACHE = [
  'index.html',
  'data/j.json',
];
// Best-effort: each is fetched on its own, and one the build does not produce (the public build writes
// only the first atlas pair and only some data files) is skipped instead of rejecting the install.
const PRECACHE_OPTIONAL = [
  'cite-layer.mjs',
  'data/cards.json',
  'data/cite.json',
  'data/dates.json',
  'data/notes.json',
  'data/pools.json',
  'data/redirects.json',
  'data/scans.json',
  'data/search.json',
  'data/translations.json',
  'data/witnesses.json',
  'dates-layer.mjs',
  'img/a/k0.jpg',
  'img/a/k1.jpg',
  'img/a/t0.jpg',
  'img/a/t1.jpg',
  'notes-layer.mjs',
  'piece-nav.mjs',
  'read-progress.mjs',
  'reader-coords.js',
  'reader-facsimile.mjs',
  'reader-features.js',
  'reader-packages.js',
  'search-layer.mjs',
  'translations-layer.mjs',
  'witnesses-layer.mjs',
  FONT_URL,
];
const SHELL_URL = 'index.html';
// Settles when the background optional fills finish. Fetch events hand it to waitUntil, which keeps the worker
// alive for those downloads without delaying activation or any response (activate must stay quick, #735).
let optionalDone = Promise.resolve();
let optionalStarted = false;

// Fetch each optional file this version's cache does not hold yet. Install starts it, and the first fetch of
// every later worker lifetime starts it again: a worker that idled out before the background downloads
// finished loses that promise, and install never reruns, so the gap would otherwise stay until the next
// update. It skips cached entries, never blocks activate or responses, and never creates a cache that is not there.
function fillOptional() {
  optionalStarted = true;
  optionalDone = caches.keys().then((keys) => {
    if (keys.includes(CACHE_VERSION) === false) return undefined;
    return caches.open(CACHE_VERSION).then((cache) => Promise.all(PRECACHE_OPTIONAL.map((file) => cache.match(file)
      .then((hit) => (hit ? undefined : cache.add(file)))
      .catch(() => undefined))));
  }).catch(() => undefined);
}

self.addEventListener('install', (event) => {
  // Resolve install (and therefore activate + skipWaiting) after the atomic core only. Optional
  // entries keep filling B in the background: waiting for them delayed activate long enough that a
  // returning visitor could still see A beside B when the update check timed out (#734 / #735).
  event.waitUntil(
    caches.open(CACHE_VERSION).then((cache) => cache.addAll(PRECACHE).then(() => {
      fillOptional();
      return self.skipWaiting();
    })),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key !== CACHE_VERSION).map((key) => caches.delete(key)),
    )).then(() => self.clients.claim()),
  );
});

// Clone before the response goes back to the page: once the page reads the body, a clone made later,
// after caches.open() resolves, throws and the copy is never stored (review finding on #475).
// If activate already deleted this worker's cache while a newer version sits beside it, skip the write:
// an outgoing worker's in-flight fetch must not recreate the cache activate just removed (#735).
function store(request, res) {
  const copy = res.clone();
  caches.keys().then((keys) => {
    if (keys.includes(CACHE_VERSION) === false && keys.some((key) => key !== CACHE_VERSION)) return;
    return caches.open(CACHE_VERSION).then((cache) => cache.put(request, copy));
  });
}

function isFont(request) {
  return new URL(request.url).pathname.endsWith('/' + FONT_URL);
}

function isAtlas(request) {
  return new URL(request.url).pathname.includes('/img/a/');
}

function isScan(request) {
  return new URL(request.url).pathname.includes('/img/');
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (optionalStarted === false) fillOptional();
  event.waitUntil(optionalDone);
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (isFont(request)) {
    event.respondWith(
      caches.match(request).then((hit) => hit || fetch(request).then((res) => {
        if (res.ok) store(request, res);
        return res;
      })),
    );
    return;
  }
  if (isAtlas(request)) {
    event.respondWith(
      fetch(request).then((res) => {
        if (res.ok) store(request, res);
        return res;
      }).catch(() => caches.match(request).then((hit) => hit || Response.error())),
    );
    return;
  }
  if (isScan(request)) {
    event.respondWith(
      caches.match(request).then((hit) => {
        const network = fetch(request).then((res) => {
          if (res.ok) store(request, res);
          return res;
        }).catch(() => undefined);
        return hit || network;
      }),
    );
    return;
  }
  // Shell, modules and data are network-first. Each good response replaces the stored copy, so offline the
  // reader gets the newest shell and data it has seen (coordinates and atlases stay in step).
  event.respondWith(
    fetch(request).then((res) => {
      if (res.ok) store(request, res);
      return res;
    }).catch(() => caches.match(request).then((hit) => hit
      || (request.mode === 'navigate' || url.pathname.endsWith('/') ? caches.match(shellRequest()) : undefined))
      .then((hit) => hit || Response.error())),
  );
});

function shellRequest() {
  return new Request(new URL(SHELL_URL, self.registration.scope).href);
}
