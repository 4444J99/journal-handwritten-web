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
// - Everything else (index.html, site/data/j.json, studio data): network-first
//   and never cached by this worker, so a stale app shell or stale readings
//   can never be served from the offline cache.
// - Only same-origin GET requests are handled. Cross-origin and non-GET
//   requests pass through untouched.
// The worker is best-effort: registration is guarded in site/index.html, and
// the reader works exactly as before when registration is refused.
// v2: drops the atlases v1 cached stale-while-revalidate.
const CACHE_VERSION = 'jhw-v2';
const FONT_URL = 'fonts/handwriting.woff2';

self.addEventListener('install', (event) => {
  event.waitUntil(
    // The public build embeds the font in index.html, so the file may be absent there;
    // a missing font must not stop the worker installing (JHW #40).
    caches.open(CACHE_VERSION).then((cache) => cache.add(FONT_URL).catch(() => undefined)).then(() => self.skipWaiting()),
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
  // Everything else: network-first, never cached here.
});
