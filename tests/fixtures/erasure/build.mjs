// Fixture build with one erasure version (journal-handwritten-web #416).
//
//   node tests/fixtures/erasure/build.mjs OUT_DIR
//
// Writes a copy of site/ to OUT_DIR (files hard-linked where the file system
// allows, else copied) whose data/j.json carries the fixture erasure version
// from version.json. site/ itself is never written: data/j.json in OUT_DIR is
// unlinked before the fixture copy is written, so a hard link cannot carry the
// change back. Used by tests/reader-erasure.test.mjs (which routes the same
// JSON in the browser) and to run tools/verify_site.mjs --site OUT_DIR.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..', '..', '..');
export const FIXTURE = JSON.parse(fs.readFileSync(path.join(HERE, 'version.json'), 'utf8'));

// j.json with the fixture version appended to its piece; the input is not changed.
export function withErasure(j) {
  const out = structuredClone(j);
  const piece = out.pieces.find(p => p.id === FIXTURE.piece);
  if (!piece) throw new Error('fixture piece missing from j.json: ' + FIXTURE.piece);
  if (!piece.V.some(v => v.id === FIXTURE.version.sourceVersion)) throw new Error('fixture source version missing: ' + FIXTURE.version.sourceVersion);
  if (piece.V.some(v => v.id === FIXTURE.version.id)) throw new Error('fixture version already present: ' + FIXTURE.version.id);
  piece.V.push(structuredClone(FIXTURE.version));
  return out;
}

export function fixtureJSON(site = path.join(REPO, 'site')) {
  return JSON.stringify(withErasure(JSON.parse(fs.readFileSync(path.join(site, 'data', 'j.json'), 'utf8'))));
}

function copyTree(from, to) {
  fs.mkdirSync(to, { recursive: true });
  for (const e of fs.readdirSync(from, { withFileTypes: true })) {
    const a = path.join(from, e.name), b = path.join(to, e.name);
    if (e.isDirectory()) copyTree(a, b);
    else if (e.isFile()) { try { fs.linkSync(a, b); } catch { fs.copyFileSync(a, b); } }
  }
}

export function buildFixtureSite(out, site = path.join(REPO, 'site')) {
  const dest = path.resolve(out);
  if (dest === path.resolve(site) || dest.startsWith(path.resolve(site) + path.sep)) throw new Error('refusing to build inside site/');
  if (fs.existsSync(dest) && fs.readdirSync(dest).length) throw new Error('output directory is not empty: ' + dest);
  copyTree(site, dest);
  const j = path.join(dest, 'data', 'j.json');
  const body = fixtureJSON(site);
  fs.unlinkSync(j);
  fs.writeFileSync(j, body);
  return dest;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const out = process.argv[2];
  if (!out) { console.error('usage: node tests/fixtures/erasure/build.mjs OUT_DIR'); process.exit(2); }
  console.log('fixture site: ' + buildFixtureSite(out));
}
