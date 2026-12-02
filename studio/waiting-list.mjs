// The Studio's Waiting tab (issue #396): what waits on the author, read from
// studio/data/waiting.json, which tools/author_waiting.py bakes from the ledger
// comments on issues labelled `worked` (and docs/asks.md when it exists), plus the
// "Left open" items of docs/decisions.md (#422).
//
// Pure functions only; studio/index.html draws the screen. The list is read-only:
// nothing here can mark an item done. An item leaves the list only when a newer
// ledger stops listing it as waiting and the file is rebuilt.

export const SCHEMA = 'waiting/1';
export const KINDS = ['studio', 'sheet', 'command', 'issue'];
export const VIEWS = ['verify', 'decisions', 'release'];
export const RELEASE_SUBS = { sort: 'Sort', calendar: 'Calendar', tracker: 'Tracker', copyright: 'Copyright', exposure: 'Exposure', subs: 'Submissions' };

// Problems with a waiting file, as short strings; [] when it is usable.
export function validate(data) {
  const errs = [];
  if (!data || typeof data !== 'object') return ['not an object'];
  if (data.schema !== SCHEMA) errs.push('schema is not ' + SCHEMA);
  if (!Array.isArray(data.items)) return errs.concat('items is not a list');
  const ids = new Set();
  data.items.forEach((it, i) => {
    const at = 'item ' + i;
    if (!it || typeof it !== 'object') { errs.push(at + ': not an object'); return; }
    if (typeof it.id !== 'string' || !it.id) errs.push(at + ': no id');
    else if (ids.has(it.id)) errs.push(at + ': duplicate id ' + it.id);
    else ids.add(it.id);
    if (typeof it.needed !== 'string' || !it.needed) errs.push(at + ': nothing says what is needed');
    if (it.issue !== null && !Number.isInteger(it.issue)) errs.push(at + ': issue is not a number');
    if (!Array.isArray(it.where) || !it.where.length) { errs.push(at + ': no place to act'); return; }
    for (const w of it.where) {
      if (!w || !KINDS.includes(w.kind)) errs.push(at + ': unknown place ' + (w && w.kind));
      else if (w.kind === 'studio' && !VIEWS.includes(w.view)) errs.push(at + ': unknown Studio view ' + w.view);
      else if (w.kind === 'studio' && w.sub != null && !(w.sub in RELEASE_SUBS)) errs.push(at + ': unknown Release section ' + w.sub);
      else if ((w.kind === 'sheet' || w.kind === 'issue') && !/^https:\/\//.test(w.url || '')) errs.push(at + ': ' + w.kind + ' without an https address');
      else if (w.kind === 'command' && !(typeof w.command === 'string' && w.command)) errs.push(at + ': empty command');
    }
    if ('left_open' in it && !(Array.isArray(it.left_open) && it.left_open.every(lo => lo && Number.isInteger(lo.n) && typeof lo.text === 'string' && lo.text))) errs.push(at + ': left_open is not a list of numbered items');
    if (it.source && it.source.kind === 'decisions' && !(Array.isArray(it.left_open) && it.left_open.length === 1)) errs.push(at + ': a docs/decisions.md entry without its Left open item');
    if ('done' in it || 'status' in it) errs.push(at + ': carries a done/status field');
  });
  return errs;
}

// Text with `code` spans, as [{code, text}] in order. An unclosed backtick is literal.
export function segments(text) {
  const s = String(text == null ? '' : text);
  const out = [];
  let i = 0;
  while (i < s.length) {
    const a = s.indexOf('`', i);
    const b = a < 0 ? -1 : s.indexOf('`', a + 1);
    if (a < 0 || b < 0) { out.push({ code: false, text: s.slice(i) }); break; }
    if (a > i) out.push({ code: false, text: s.slice(i, a) });
    if (b > a + 1) out.push({ code: true, text: s.slice(a + 1, b) });
    i = b + 1;
  }
  return out.filter(x => x.text.length);
}

// The words on a control. ctx.verifyLeft: lines left to verify (a live count), when known.
export function controlLabel(w, ctx = {}) {
  if (w.kind === 'studio') {
    if (w.view === 'verify') return Number.isInteger(ctx.verifyLeft) ? `Verify next lines (${ctx.verifyLeft} left)` : 'Verify next lines';
    if (w.view === 'decisions') return w.card ? 'Open this decision' : 'Open Decisions';
    if (w.view === 'release') return 'Open Release' + (w.sub ? ' → ' + RELEASE_SUBS[w.sub] : '');
  }
  if (w.kind === 'sheet') return 'Open ' + String(w.path || '').replace(/^docs\//, '');
  if (w.kind === 'command') return 'Copy command';
  if (w.kind === 'issue') return w.issue != null ? 'Open #' + w.issue : 'Open the record';
  return 'Open';
}

// The words on the link to where an item came from: a ledger comment, docs/asks.md, or docs/decisions.md
// (a Left open item, #422, or a decided ask with a tool, #454).
export function sourceLabel(it) {
  const src = (it && it.source) || {};
  if (src.kind === 'asks') return 'docs/asks.md';
  if (src.kind === 'decisions') return 'docs/decisions.md' + (it.left_open && it.left_open[0] ? ', Left open ' + it.left_open[0].n : '');
  if (src.kind === 'decided') return 'docs/decisions.md' + (src.date ? ', ' + src.date : '');
  return 'Ledger' + (src.date ? ', ' + src.date : '');
}

// Items grouped by the record (issue) they come from, in issue order; items with no issue last.
export function groups(items) {
  const by = new Map();
  for (const it of items || []) {
    const k = it.issue == null ? 'x' : String(it.issue);
    if (!by.has(k)) by.set(k, { issue: it.issue == null ? null : it.issue, record: it.record || '', title: it.title || '', items: [] });
    by.get(k).items.push(it);
  }
  return [...by.values()].sort((a, b) => (a.issue == null) - (b.issue == null) || (a.issue || 0) - (b.issue || 0));
}

// Counts for the head of the screen.
export function counts(data) {
  const items = (data && data.items) || [];
  const gs = groups(items);
  const inStudio = items.filter(it => it.where.some(w => w.kind === 'studio')).length;
  return { items: items.length, records: gs.length, inStudio };
}

// Items whose controls include a given Studio view (for the filter row).
export function filterItems(items, filter) {
  if (!filter || filter === 'all') return items.slice();
  if (filter === 'studio') return items.filter(it => it.where.some(w => w.kind === 'studio'));
  if (filter === 'sheet') return items.filter(it => it.where.some(w => w.kind === 'sheet'));
  if (filter === 'command') return items.filter(it => it.where.some(w => w.kind === 'command'));
  if (filter === 'elsewhere') return items.filter(it => it.where.every(w => w.kind === 'issue'));
  return items.slice();
}
export const FILTERS = [['all', 'All'], ['studio', 'In the Studio'], ['sheet', 'Option sheets'], ['command', 'Commands'], ['elsewhere', 'Elsewhere']];
