// studio/waiting-list.mjs: the pure half of the Studio's Waiting tab (issue #396).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as WL from '../studio/waiting-list.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const issue = n => ({ kind: 'issue', issue: n, url: 'https://github.com/o/r/issues/' + n });
const item = (id, n, where, extra = {}) => ({ id, issue: n, record: 'rec-' + n, title: 'T' + n, ask: 'a', needed: 'n', where: where.concat(n == null ? [] : [issue(n)]), source: { kind: 'ledger', url: 'https://x', date: '2026-12-01' }, ...extra });
const DATA = {
  schema: 'waiting/1',
  sources: { ledgers: [3, 9], asks: null },
  items: [
    item('w9-a', 9, [{ kind: 'studio', view: 'verify' }]),
    item('w3-a', 3, [{ kind: 'sheet', path: 'docs/audio/author-decisions.md', url: 'https://x/blob/main/docs/audio/author-decisions.md' }]),
    item('w3-b', 3, [{ kind: 'command', command: 'python3 tools/x.py' }]),
    item('w9-b', 9, []),
    item('wx-a', null, [{ kind: 'studio', view: 'release', sub: 'copyright' }, { kind: 'sheet', path: 'docs/asks.md', url: 'https://x/blob/main/docs/asks.md' }], { issue: null }),
  ],
};

test('a well-formed file validates', () => {
  assert.deepEqual(WL.validate(DATA), []);
});

test('the committed studio/data/waiting.json validates', () => {
  const d = JSON.parse(fs.readFileSync(path.join(ROOT, 'studio/data/waiting.json'), 'utf8'));
  assert.deepEqual(WL.validate(d), []);
});

test('validation names each problem', () => {
  const bad = structuredClone(DATA);
  bad.schema = 'other';
  bad.items[1].id = 'w9-a';
  bad.items[2].where = [];
  bad.items[0].where.unshift({ kind: 'studio', view: 'cut' });
  bad.items[3].where.unshift({ kind: 'sheet', path: 'x', url: 'javascript:alert(1)' });
  bad.items[4].where[0].sub = 'nowhere';
  bad.items.push(item('w1-z', 1, [], { done: true }));
  const errs = WL.validate(bad);
  for (const re of [/schema/, /duplicate id w9-a/, /item 2: no place/, /unknown Studio view cut/, /sheet without an https/, /unknown Release section nowhere/, /done\/status/]) assert.ok(errs.some(e => re.test(e)), re + ' in ' + errs.join('; '));
  assert.deepEqual(WL.validate(null), ['not an object']);
});

test('segments: code spans in order, an unclosed backtick stays literal', () => {
  assert.deepEqual(WL.segments('run `a b` then `c`.'), [{ code: false, text: 'run ' }, { code: true, text: 'a b' }, { code: false, text: ' then ' }, { code: true, text: 'c' }, { code: false, text: '.' }]);
  assert.deepEqual(WL.segments('x `y'), [{ code: false, text: 'x `y' }]);
  assert.deepEqual(WL.segments(''), []);
  assert.deepEqual(WL.segments(null), []);
});

test('control labels', () => {
  assert.equal(WL.controlLabel({ kind: 'studio', view: 'verify' }, { verifyLeft: 12 }), 'Verify next lines (12 left)');
  assert.equal(WL.controlLabel({ kind: 'studio', view: 'verify' }), 'Verify next lines');
  assert.equal(WL.controlLabel({ kind: 'studio', view: 'decisions', card: 'release-numbering' }), 'Open this decision');
  assert.equal(WL.controlLabel({ kind: 'studio', view: 'decisions' }), 'Open Decisions');
  assert.equal(WL.controlLabel({ kind: 'studio', view: 'release', sub: 'copyright' }), 'Open Release → Copyright');
  assert.equal(WL.controlLabel({ kind: 'sheet', path: 'docs/audio/author-decisions.md' }), 'Open audio/author-decisions.md');
  assert.equal(WL.controlLabel({ kind: 'command', command: 'x' }), 'Copy command');
  assert.equal(WL.controlLabel(issue(41)), 'Open #41');
});

test('groups by issue in issue order, unattached last, items in file order', () => {
  const g = WL.groups(DATA.items);
  assert.deepEqual(g.map(x => x.issue), [3, 9, null]);
  assert.deepEqual(g[1].items.map(i => i.id), ['w9-a', 'w9-b']);
  assert.equal(g[0].title, 'T3');
});

test('counts and filters', () => {
  assert.deepEqual(WL.counts(DATA), { items: 5, records: 3, inStudio: 2 });
  assert.deepEqual(WL.filterItems(DATA.items, 'studio').map(i => i.id), ['w9-a', 'wx-a']);
  assert.deepEqual(WL.filterItems(DATA.items, 'sheet').map(i => i.id), ['w3-a', 'wx-a']);
  assert.deepEqual(WL.filterItems(DATA.items, 'command').map(i => i.id), ['w3-b']);
  assert.deepEqual(WL.filterItems(DATA.items, 'elsewhere').map(i => i.id), ['w9-b']);
  assert.equal(WL.filterItems(DATA.items, 'all').length, 5);
  assert.equal(WL.filterItems(DATA.items, 'unknown').length, 5);
  assert.deepEqual(WL.FILTERS.map(f => f[0]), ['all', 'studio', 'sheet', 'command', 'elsewhere']);
});

test('docs/decisions.md entries (#422): left_open is checked and the source is labelled', () => {
  const lo = { n: 5, text: 'Tags: the form of each page.', issues: [253] };
  const d = structuredClone(DATA);
  d.items.push(item('d5-a', 253, [], { ask: 'Left open 5', needed: lo.text, left_open: [lo], source: { kind: 'decisions', url: 'https://x/blob/main/docs/decisions.md', date: '' } }));
  d.items[0].left_open = [{ n: 22, text: 'Name and domain.', issues: [41] }];
  assert.deepEqual(WL.validate(d), []);
  assert.equal(WL.sourceLabel(d.items[5]), 'docs/decisions.md, Left open 5');
  assert.equal(WL.sourceLabel(d.items[0]), 'Ledger, 2026-12-01');
  assert.equal(WL.sourceLabel({ source: { kind: 'asks' } }), 'docs/asks.md');
  const bad = structuredClone(d);
  bad.items[0].left_open = [{ n: 'x', text: '' }];
  delete bad.items[5].left_open;
  const errs = WL.validate(bad);
  assert.ok(errs.some(e => /item 0: left_open is not a list/.test(e)), errs.join('; '));
  assert.ok(errs.some(e => /item 5: a docs\/decisions.md entry without/.test(e)), errs.join('; '));
});

test('the committed file lists docs/decisions.md as a source', () => {
  const d = JSON.parse(fs.readFileSync(path.join(ROOT, 'studio/data/waiting.json'), 'utf8'));
  assert.equal(d.sources.decisions, 'docs/decisions.md');
  assert.ok(d.items.some(it => it.source.kind === 'decisions'));
});

test('a decided ask with a tool (#454): the profile entry has its Copy command and a dated source', () => {
  const d = JSON.parse(fs.readFileSync(path.join(ROOT, 'studio/data/waiting.json'), 'utf8'));
  assert.deepEqual(WL.validate(d), []);
  const it = d.items.find(i => i.source.kind === 'decided' && i.ask === 'Profile Name, Bio and Links');
  assert.ok(it, 'the profile ask is listed');
  assert.equal(it.issue, 253);
  assert.ok(it.where.some(w => w.kind === 'command' && w.command === 'python3 tools/profile_check.py'));
  assert.equal(WL.controlLabel(it.where[0]), 'Copy command');
  assert.ok(it.where.some(w => w.kind === 'sheet' && w.path === 'docs/profile.md'));
  assert.equal(WL.sourceLabel(it), 'docs/decisions.md, ' + it.source.date);
  assert.ok(WL.filterItems(d.items, 'command').includes(it));
});
