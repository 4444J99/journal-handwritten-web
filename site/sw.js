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
// - The app shell below is installed as one atomic set. HTML and JSON are
//   network-first after that, with the installed copy as the offline fallback.
// - Only same-origin GET requests are handled. Cross-origin and non-GET
//   requests pass through untouched.
// The worker is best-effort: registration is guarded in site/index.html, and
// the reader works exactly as before when registration is refused.
// v3: adds the complete reader shell so a controlled reload works offline.
const CACHE_VERSION = 'jhw-v3';
const FONT_URL = 'fonts/handwriting.woff2';
const PRECACHE = [
  'index.html',
  'data/cite.json',
  'data/dates.json',
  'data/j.json',
  'data/notes.json',
  'data/pools.json',
  'data/redirects.json',
  'data/scans.json',
  'data/search.json',
  'data/translations.json',
  'data/witnesses.json',
  'img/a/k0.jpg',
  'img/a/k1.jpg',
  'img/a/t0.jpg',
  'img/a/t1.jpg',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_VERSION).then((cache) => cache.addAll(PRECACHE)
      // Public builds embed the font and may omit this separate file.
      .then(() => cache.add(FONT_URL).catch(() => undefined))).then(() => self.skipWaiting()),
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
function store(request, res) {
  const copy = res.clone();
  caches.open(CACHE_VERSION).then((cache) => cache.put(request, copy));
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
  // Shell documents and data are network-first, but their install-time copy
  // makes a reload possible when the device has lost its connection.
  event.respondWith(
    fetch(request).catch(() => caches.match(request).then((hit) => hit || Response.error())),
  );
});
