// Permanent identifiers (docs/contracts/permanent-ids.md): resolve /id/<ID> to where the
// object lives now. Pure functions; site/id/index.html wires them to the page, and
// tests/permanent-ids.test.mjs checks them against the committed registry.

const FORM = /^vf-(?:\d{4,}|s(?:0[1-9]|[1-9]\d+)|[a-rt-z]\d{3,}(?:\.[1-9]\d*)?)$/;

// The identifier asked for, from /id/<ID>, /id/?<ID> or /id/#<ID>. Case and slashes are ignored.
export function requestedId(pathname, search, hash) {
  const at = pathname.lastIndexOf('/id/');
  const tail = at >= 0 ? pathname.slice(at + 4) : '';
  for (const raw of [tail, (search || '').replace(/^\?/, ''), (hash || '').replace(/^#/, '')]) {
    let s;
    try { s = decodeURIComponent(raw); } catch { continue; }
    s = s.replace(/^\/+|\/+$/g, '').replace(/^index\.html$/i, '').trim().toLowerCase();
    if (s) return FORM.test(s) ? s : null;
  }
  return null;
}

// The reader root this resolver sits under: everything before the last "/id/".
export function readerBase(pathname) {
  const at = pathname.lastIndexOf('/id/');
  return at >= 0 ? pathname.slice(0, at + 1) : '/';
}

// The address to replace the resolver with. An unknown or malformed identifier opens the reader root.
export function target(registry, pathname, search, hash) {
  const base = readerBase(pathname);
  const id = requestedId(pathname, search, hash);
  const entry = id && registry && registry.ids && Object.prototype.hasOwnProperty.call(registry.ids, id) ? registry.ids[id] : null;
  const href = entry && typeof entry.href === 'string' && entry.href.startsWith('/') ? entry.href : '/';
  return base + href.slice(1);
}

