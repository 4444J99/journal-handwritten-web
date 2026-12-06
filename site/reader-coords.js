// Reader coordinates: the Sub-Word Loupe and the notes drawer (JHW #200).
//
// Two halves in one file, so the public build copies one asset:
//
// 1. Pure functions (no DOM, no fetch), covered by node --test:
//    a JavaScript port of the canonical core of tools/variorum_ast.py
//    (tokenizer, poem-total L, poem-global S, chars, punctuation) and of the
//    frozen address grammar in tools/validate_coord.py. The port is held to
//    the Python tools by tests/test_reader_coords.mjs, which runs both over
//    every line of every version in site/data/j.json and over
//    source/canonical.json. A coordinate this file shows is one the tools
//    produce; nothing here invents a coordinate.
//
// 2. openCoordinates(): a modal dialog over the reader that shows one
//    version's lines as tappable words, a loupe for the selected word
//    (address, characters, punctuation) and a drawer for the author's notes
//    on that version. Labels are functional words only; the work's own text
//    is the only other text it shows. Enrichment (morphemes, syllables) is
//    not in the reader data, so the loupe does not show it.
//
// Docs: docs/integration/reader-coordinates.md.

/* ---------- canonical tokenizer (port of tools/variorum_ast.py) ---------- */

// Character classes, exactly as tools/variorum_ast.py's char_class():
// whitespace is Python's str.isspace() (listed out, because JavaScript's \s
// differs at U+0085 and U+FEFF), letters/digits are \p{L}\p{N}, combining
// marks \p{M}, joiners are the two apostrophes and the hyphen.
const SPACE_RE = /^[\t\n\v\f\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]$/u;
const ALNUM_RE = /^[\p{L}\p{N}]$/u;
const MARK_RE = /^\p{M}$/u;
const JOINERS = "'\u2019-";
const TERMINAL_PUNCT = ['.', '?', '!'];
const pad2 = n => String(n).padStart(2, '0');
const isTerminal = s => TERMINAL_PUNCT.some(t => s.includes(t));

export function charClass(ch) {
  if (SPACE_RE.test(ch)) return 'space';
  if (JOINERS.includes(ch)) return 'joiner';
  if (ALNUM_RE.test(ch)) return 'alnum';
  if (MARK_RE.test(ch)) return 'mark';
  return 'punct';
}

// Lossless segmentation of one line (port of line_segments): [{kind, text,
// start}] with start in UTF-16 units; the texts join back to the line. A
// word starts at a letter, digit or joiner and continues over those and
// combining marks; punctuation directly after a word also takes following
// joiners and marks; other punctuation runs take marks.
export function lineSegments(text) {
  const cps = Array.from(text);
  const cls = cps.map(charClass);
  const offs = [];
  let o = 0;
  for (const ch of cps) { offs.push(o); o += ch.length; }
  offs.push(o);
  const n = cps.length, segs = [];
  const run = (i, kinds) => { let j = i; while (j < n && kinds.includes(cls[j])) j += 1; return j; };
  const push = (kind, i, j) => segs.push({ kind, text: text.slice(offs[i], offs[j]), start: offs[i] });
  let i = 0;
  while (i < n) {
    const c = cls[i];
    let j, kind;
    if (c === 'space') { j = run(i, ['space']); kind = 'space'; }
    else if (c === 'alnum' || c === 'joiner') {
      j = run(i, ['alnum', 'joiner', 'mark']);
      push('word', i, j);
      i = j;
      if (i < n && cls[i] === 'punct') { j = run(i, ['punct', 'mark', 'joiner']); kind = 'punct'; }
      else continue;
    } else { j = run(i, ['punct', 'mark']); kind = 'punct'; }
    push(kind, i, j);
    i = j;
  }
  return segs;
}

// The .C units of a word (port of word_chars): a combining mark stays with
// the character before it.
export function wordChars(word) {
  const out = [];
  for (const ch of Array.from(word)) {
    if (out.length && MARK_RE.test(ch)) out[out.length - 1] += ch;
    else out.push(ch);
  }
  return out;
}

// One line -> word nodes. tracker is {current: int}, advanced poem-globally,
// at most once between two words (tracker.ended records it).
// Each word: id, sentence_id, coord, text, punct[{id, g, at}], chars[{id, g}],
// span [start, end) in UTF-16 units of the line. `at` and `span` are reader
// extras (offsets for rendering); every other field equals the Python node.
export function tokenizeLine(text, stanzaId, lineId, tracker) {
  const words = [];
  const leading = [];
  for (const seg of lineSegments(text)) {
    if (seg.kind === 'space') continue;
    if (seg.kind === 'punct') {
      if (!words.length) { leading.push(seg.text); continue; }
      const w = words[words.length - 1];
      let off = seg.start;
      for (const g of Array.from(seg.text)) {
        w.punct.push({ id: `p${w.punct.length + 1}`, g, at: off });
        off += g.length;
      }
      if (isTerminal(seg.text) && !tracker.ended) { tracker.current += 1; tracker.ended = true; }
      continue;
    }
    tracker.ended = false;
    const wIdx = words.length + 1;
    const sId = `S${pad2(tracker.current)}`;
    words.push({
      id: `W${pad2(wIdx)}`,
      sentence_id: sId,
      coord: `${stanzaId}.${sId}.${lineId}.W${pad2(wIdx)}`,
      text: seg.text,
      punct: [],
      chars: wordChars(seg.text).map((g, i) => ({ id: `C${pad2(i + 1)}`, g })),
      span: [seg.start, seg.start + seg.text.length],
    });
  }
  return { words, leading_punct: leading };
}

// Lines of one reader version, in the order tools/variorum_ast.py's
// load_canonical_piece reads them: each block is a stanza in document order,
// lines are poem-total. pages maps page id -> {B: [{L, lineIds?}]}.
export function versionLines(version, pages) {
  const out = [];
  const stanzas = new Set();
  let lineNo = 0;
  for (const [pageId, blocks] of version.P || []) {
    const page = pages[pageId];
    for (const bi of blocks) {
      const block = page?.B?.[bi];
      if (!block) return null;
      // The Python counts distinct stanzas already emitted, so a block with
      // no lines does not use up a stanza number. Mirror that exactly.
      const stanzaId = `P${pad2(stanzas.size + 1)}`;
      for (const [li, text] of block.L.entries()) {
        lineNo += 1;
        stanzas.add(stanzaId);
        out.push({ stanza_id: stanzaId, line_id: `L${pad2(lineNo)}`, text: text ?? '',
          sourceLineId: block.lineIds?.[li] || `${pageId}-${bi}-${li}`, pageId, block: bi, line: li });
      }
    }
  }
  return out;
}

// A version is addressable when its displayed text is exactly the text the
// tools tokenize: a journal version over transcribed pages, no derived
// (composite/supplement) lines, and no accepted reading that differs from the
// stored line. Anything else gets no coordinates rather than wrong ones.
// The public build carries no acceptedReadings; it marks such a version
// noCoords instead (tools/build_public.py), and the answer is the same.
export function addressable(version, pages, acceptedReadings = {}) {
  if (!version || version.noCoords || version.s !== 'j' || Array.isArray(version.lines) || !(version.P || []).length) return false;
  const lines = versionLines(version, pages);
  if (!lines || !lines.length) return false;
  for (const [pageId] of version.P) if (pages[pageId]?.derivedRender || pages[pageId]?.xv) return false;
  if (!lines.every(l => typeof acceptedReadings?.[l.sourceLineId] !== 'string' || acceptedReadings[l.sourceLineId] === l.text)) return false;
  return withinGrammar(buildAst(lines));
}

// The frozen grammar (tools/validate_coord.py) gives P, S, L, W and C two
// digits each. A version that would need a 100th of any of them gets no
// coordinates rather than ones the grammar rejects.
export function withinGrammar(ast) {
  const MAX = 99;
  if (ast.lines.length > MAX) return false;
  if (new Set(ast.lines.map(l => l.stanza_id)).size > MAX) return false;
  for (const l of ast.lines) {
    if (l.words.length > MAX) return false;
    for (const w of l.words) if (w.chars.length > MAX || parseInt(w.sentence_id.slice(1), 10) > MAX) return false;
  }
  return true;
}

export function buildAst(lines) {
  const tracker = { current: 1 };
  return {
    lines: lines.map(l => {
      const { words, leading_punct } = tokenizeLine(l.text, l.stanza_id, l.line_id, tracker);
      return { id: l.line_id, stanza_id: l.stanza_id, text: l.text, leading_punct, words, sourceLineId: l.sourceLineId };
    }),
  };
}

/* ---------- address grammar (port of tools/validate_coord.py) ---------- */

const CHAIN_RE = /^P(\d{2})\.S(\d{2})\.L(\d{2})\.W(\d{2})(?:\.(m|s)(\d+)(?:\.C(\d{2}))?|\.C(\d{2})|\.p(\d+))?$/;
const PIECE_RE = /^JHW\.(\d{3})-([CS])(\d+)\.r(\d+):/;

// Same result shape as validate_coord.parse_coord; throws on a non-address.
export function parseCoord(text) {
  let piece = null, rest = text;
  const pm = PIECE_RE.exec(text);
  if (pm) {
    piece = { slot: pm[1], genesis: pm[2], genesis_no: pm[3], stratum: 'r' + pm[4] };
    rest = text.slice(pm[0].length);
  }
  const m = CHAIN_RE.exec(rest);
  if (!m) throw new Error(`not a micro-address: ${text}`);
  const int = v => (v === undefined ? null : parseInt(v, 10));
  const subN = int(m[6]), c = int(m[7] ?? m[8]), p = int(m[9]);
  if ((subN !== null && subN < 1) || (c !== null && c < 1) || (p !== null && p < 1))
    throw new Error(`not a micro-address (indices are 1-based): ${text}`);
  return { piece, P: int(m[1]), S: int(m[2]), L: int(m[3]), W: int(m[4]),
    sub: m[5] ?? null, sub_n: subN, C: c, p };
}

const PART_ID = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/;

// The fourth segment of #piece/<piece>/<version>/<address>. One of:
//   P01.S02.L03.W04[.C02|.p1|.m1[.C01]|.s1[.C01]]   a word or a part of it
//   L03 | P02 | S04                                  a line, stanza, sentence
//   part:<partId>:<occurrence>                       a variorum part
// Returns a plain object, or null when the text is not an address.
export function parseAddress(text) {
  if (typeof text !== 'string' || text.length > 200) return null;
  let m;
  if ((m = /^([LPS])(\d{2})$/.exec(text))) {
    const n = parseInt(m[2], 10);
    if (n < 1) return null;
    return { kind: { L: 'line', P: 'stanza', S: 'sentence' }[m[1]], n };
  }
  if ((m = /^part:(.+):(\d{1,6})$/.exec(text))) {
    const occurrence = parseInt(m[2], 10);
    if (!PART_ID.test(m[1]) || occurrence < 1) return null;
    return { kind: 'part', partId: m[1], occurrence };
  }
  try {
    const c = parseCoord(text);
    if (c.piece) return null; // the version is already in the path
    return { kind: 'word', coord: c };
  } catch { return null; }
}

export function formatAddress(a) {
  if (!a) return '';
  if (a.kind === 'line') return `L${pad2(a.n)}`;
  if (a.kind === 'stanza') return `P${pad2(a.n)}`;
  if (a.kind === 'sentence') return `S${pad2(a.n)}`;
  if (a.kind === 'part') return `part:${a.partId}:${a.occurrence}`;
  const c = a.coord;
  let s = `P${pad2(c.P)}.S${pad2(c.S)}.L${pad2(c.L)}.W${pad2(c.W)}`;
  if (c.sub) s += `.${c.sub}${c.sub_n}` + (c.C ? `.C${pad2(c.C)}` : '');
  else if (c.C) s += `.C${pad2(c.C)}`;
  else if (c.p) s += `.p${c.p}`;
  return s;
}

// Resolve an address against a built AST (and the piece's public variorum
// projection, for parts). Returns {lines:[line ids], words:[word nodes],
// word, sub} or null when the address names nothing in this version.
export function resolveAddress(ast, address, variorum, version) {
  if (!ast || !address) return null;
  const allWords = ast.lines.flatMap(l => l.words.map(w => ({ w, l })));
  if (address.kind === 'line') {
    const l = ast.lines.find(x => x.id === `L${pad2(address.n)}`);
    return l ? { lines: [l.id], words: l.words } : null;
  }
  if (address.kind === 'stanza') {
    const ls = ast.lines.filter(x => x.stanza_id === `P${pad2(address.n)}`);
    return ls.length ? { lines: ls.map(l => l.id), words: ls.flatMap(l => l.words) } : null;
  }
  if (address.kind === 'sentence') {
    const hits = allWords.filter(x => x.w.sentence_id === `S${pad2(address.n)}`);
    return hits.length ? { lines: [...new Set(hits.map(x => x.l.id))], words: hits.map(x => x.w) } : null;
  }
  if (address.kind === 'part') {
    const occ = variorum?.maps?.[version?.id]?.segments?.[address.partId]?.find(o => o.occurrence === address.occurrence);
    if (!occ) return null;
    const ls = ast.lines.filter(l => occ.lines.includes(l.sourceLineId));
    return ls.length ? { lines: ls.map(l => l.id), words: ls.flatMap(l => l.words) } : null;
  }
  const c = address.coord;
  const line = ast.lines.find(l => l.id === `L${pad2(c.L)}` && l.stanza_id === `P${pad2(c.P)}`);
  const word = line?.words[c.W - 1];
  if (!word || word.sentence_id !== `S${pad2(c.S)}`) return null;
  // Sub-word ranges, as validate_coord checks them. The reader has no
  // morphemes or syllables (enrichment is not in its data), so .m / .s
  // never resolve here.
  if (c.sub) return null;
  if (c.C && c.C > word.chars.length) return null;
  if (c.p && c.p > word.punct.length) return null;
  return { lines: [line.id], words: [word], word, sub: c.C ? { kind: 'C', n: c.C } : c.p ? { kind: 'p', n: c.p } : null };
}

export function wordAddress(word, sub) {
  const c = parseCoord(word.coord);
  if (sub?.kind === 'C') c.C = sub.n;
  if (sub?.kind === 'p') c.p = sub.n;
  return { kind: 'word', coord: c };
}

/* ---------- transcript markup (same reading as the reader's parse()) ---------- */

// The tools tokenize markup literally (variorum-ast-store.md, known
// limitations), so the keyword of [[struck: x]] is a counted word. The
// reader counts it too, so later W and S match the tools, but never shows
// it: hide[i] marks the brackets, keywords and quoted passages, and
// style[i] marks struck / inserted / guessed text, and gaps lists the
// offsets where an illegible passage [[?]] was (shown as a dotted gap, as
// the reader's own transcript view does).
export function markup(text) {
  const n = text.length, hide = new Array(n).fill(false), style = new Array(n).fill(null), gaps = [];
  const fill = (a, b, v, arr) => { for (let k = a; k < b; k++) arr[k] = v; };
  // Styles nest as in the reader's transcript (<del> keeps its <ins>):
  // a space-separated set, outer first, e.g. 'struck ins'.
  const add = (st, k) => (st ? (st.split(' ').includes(k) ? st : st + ' ' + k) : k);
  function scan(from, to, st) {
    let i = from;
    while (i < to) {
      if (text.startsWith('[[', i)) {
        let j = i + 2, d = 1;
        while (j < to && d > 0) {
          if (text.startsWith('[[', j)) { d++; j += 2; }
          else if (text.startsWith(']]', j)) { d--; if (d === 0) break; j += 2; }
          else j++;
        }
        if (d !== 0 || j >= to) { fill(i, to, st, style); return; }
        fill(i, i + 2, true, hide); fill(j, j + 2, true, hide);
        const inner = text.slice(i + 2, j);
        let m;
        if ((m = /^(struck|ins):\s?/.exec(inner)) && inner.slice(m[0].length) === '?') { fill(i + 2, j, true, hide); gaps.push(i); } // struck or inserted '?' alone: illegible (short form)
        else if ((m = /^struck:\s?/.exec(inner))) { fill(i + 2, i + 2 + m[0].length, true, hide); scan(i + 2 + m[0].length, j, add(st, 'struck')); }
        else if ((m = /^ins:\s?/.exec(inner))) { fill(i + 2, i + 2 + m[0].length, true, hide); scan(i + 2 + m[0].length, j, add(st, 'ins')); }
        else if (inner.trim() === '?') { fill(i + 2, j, true, hide); gaps.push(i); }
        else if ((m = /^\?\s+/.exec(inner))) { fill(i + 2, i + 2 + m[0].length, true, hide); scan(i + 2 + m[0].length, j, add(st, 'guess')); }
        else if (/^quoted passage:/.test(inner)) fill(i + 2, j, true, hide);
        else scan(i + 2, j, st);
        i = j + 2;
      } else { style[i] = st; i++; }
    }
  }
  scan(0, n, null);
  return { hide, style, gaps };
}

// Display parts for one AST line: [{t:'text', s}], [{t:'word', w, style}]
// and [{t:'gap'}] (an illegible passage) in reading order. A word whose
// characters are all markup is counted but not shown.
export function lineParts(line) {
  const { hide, style, gaps } = markup(line.text);
  const gapAt = new Set(gaps);
  const parts = [];
  const starts = new Map(line.words.map(w => [w.span[0], w]));
  // Non-word text keeps its markup style too (struck punctuation stays
  // struck): a new text part starts wherever the style changes.
  let buf = '', bufStyle = null;
  const flush = () => { if (buf) parts.push({ t: 'text', s: buf, style: bufStyle }); buf = ''; };
  for (let i = 0; i < line.text.length;) {
    if (gapAt.has(i)) { flush(); parts.push({ t: 'gap' }); }
    const w = starts.get(i);
    if (w) {
      const shown = hide.slice(w.span[0], w.span[1]).some(h => !h);
      if (shown) { flush(); parts.push({ t: 'word', w, style: style[i] }); }
      i = w.span[1];
      continue;
    }
    if (!hide[i]) {
      if (buf && style[i] !== bufStyle) flush();
      if (!buf) bufStyle = style[i];
      buf += line.text[i];
    }
    i++;
  }
  flush();
  // Collapse whitespace the way cleanText does, and trim the ends.
  for (const p of parts) if (p.t === 'text') p.s = p.s.replace(/\s+/g, ' ');
  if (parts[0]?.t === 'text') parts[0].s = parts[0].s.replace(/^\s+/, '');
  const last = parts[parts.length - 1];
  if (last?.t === 'text') last.s = last.s.replace(/\s+$/, '');
  return parts.filter(p => p.t !== 'text' || p.s);
}

// Words a notes-sidecar word selector {start, end} covers in its line.
// Selectors count Unicode code points (studio/notes-model.mjs,
// tools/notes_sidecar.py); word spans count UTF-16 units, so convert first.
export function wordsForSelector(line, selector) {
  if (!selector) return [];
  const units = [0];
  for (const ch of line.text) units.push(units[units.length - 1] + ch.length);
  const at = cp => units[Math.min(Math.max(cp, 0), units.length - 1)];
  const start = at(selector.start), end = at(selector.end);
  return line.words.filter(w => w.span[0] < end && w.span[1] > start);
}

/* ---------- the dialog ---------- */

const CSS = `
.vc-dialog{width:calc(100vw - 24px);max-width:1100px;height:calc(100dvh - 24px);box-sizing:border-box;margin:auto;padding:0;background:var(--sheet,#fff);color:var(--ink,#000);border:1px solid var(--rule,#ccc);overflow:hidden}
.vc-dialog[open]{display:flex;flex-direction:column}
.vc-dialog::backdrop{background:var(--desk,rgba(0,0,0,.4))}
.vc-dialog button{font:13px var(--f-ui,system-ui,sans-serif);background:var(--sheet,#fff);color:var(--ink,#000);border:1px solid var(--rule,#ccc);border-radius:6px;padding:8px 10px;min-height:44px;min-width:44px;cursor:pointer;touch-action:manipulation}
.vc-dialog button[aria-pressed="true"]{background:var(--ink,#000);color:var(--sheet,#fff)}
.vc-dialog button:focus-visible{outline:2px solid var(--amber,#b67f14);outline-offset:2px}
.vc-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:8px 12px;border-bottom:1px solid var(--rule,#ccc)}
.vc-addr{font:12px ui-monospace,Menlo,Consolas,monospace;color:var(--ink-2,#555);overflow-wrap:anywhere;min-width:0}
.vc-body{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr);overflow:hidden}
.vc-body.vc-has-drawer{grid-template-columns:minmax(0,1fr) 320px}
.vc-plate{overflow:auto;padding:16px 16px 40vh;font-family:var(--f-hand,serif)}
.vc-stanza{margin:0 0 1.4em}
.vc-line{display:grid;grid-template-columns:0 minmax(0,1fr);align-items:baseline;border-radius:4px;padding:1px 4px}
.vc-labels .vc-line{grid-template-columns:2.6rem minmax(0,1fr)}
.vc-num{visibility:hidden;font:11px ui-monospace,Menlo,Consolas,monospace;color:var(--ink-2,#555);overflow:hidden}
.vc-labels .vc-num{visibility:visible}
.vc-text{font-size:1.3rem;line-height:1.9;overflow-wrap:anywhere}
.vc-dialog .vc-w{font:inherit;color:inherit;background:none;border:0;border-radius:3px;padding:0 1px;min-height:0;min-width:0;margin:0;cursor:pointer}
/* Markings combine: struck = line-through, guess = dotted border, noted =
   a dotted background line, so a noted deleted word keeps its strikethrough. */
.vc-dialog .vc-w.vc-struck,.vc-dialog .vc-t.vc-struck{text-decoration:line-through}
.vc-dialog .vc-t.vc-ins{color:var(--ink-ins,#3d5a94)}
.vc-dialog .vc-t.vc-guess{border-bottom:1.5px dotted var(--mark,#a59d8b)}
.vc-dialog .vc-w.vc-ins{color:var(--ink-ins,#3d5a94)}
.vc-dialog .vc-w.vc-guess{border-bottom:1.5px dotted var(--mark,#a59d8b);border-radius:0}
.vc-ill{display:inline-block;width:1.4em;height:.1em;border-bottom:1.5px dotted var(--mark,#a59d8b);vertical-align:.15em;margin:0 .1em}
.vc-dialog .vc-w.vc-noted{background-image:repeating-linear-gradient(90deg,currentColor 0 2px,transparent 2px 4px);background-size:100% 1px;background-position:left bottom;background-repeat:no-repeat}
.vc-dialog .vc-w.vc-peer{background-color:var(--hl-soft,rgba(226,156,0,.13))}
.vc-dialog .vc-w.vc-sel{background-color:var(--hl,rgba(226,156,0,.3));outline:1px solid var(--amber,#b67f14)}
.vc-line.vc-hit{background:var(--hl-soft,rgba(226,156,0,.13))}
.vc-loupe{position:fixed;z-index:5;width:340px;max-width:calc(100vw - 24px);max-height:60dvh;overflow:auto;box-sizing:border-box;background:var(--sheet,#fff);color:var(--ink,#000);border:1px solid var(--rule,#ccc);border-radius:8px;box-shadow:0 12px 32px var(--shadow,rgba(0,0,0,.25));padding:10px 12px;font:13px var(--f-ui,system-ui,sans-serif)}
.vc-loupe-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:6px}
.vc-loupe-word{font-family:var(--f-hand,serif);font-size:1.4rem;overflow-wrap:anywhere}
.vc-row{display:grid;grid-template-columns:6.5rem minmax(0,1fr);gap:6px;align-items:start;margin:6px 0}
.vc-key{color:var(--ink-2,#555);padding-top:10px}
.vc-chips{display:flex;flex-wrap:wrap;gap:4px}
.vc-dialog .vc-chip{display:inline-flex;flex-direction:column;align-items:center;font:13px ui-monospace,Menlo,Consolas,monospace;padding:4px 7px;min-width:44px}
.vc-chip small{font-size:10px;opacity:.75}
.vc-drawer{border-left:1px solid var(--rule,#ccc);overflow:auto;padding:10px 12px;font:13px var(--f-ui,system-ui,sans-serif)}
.vc-drawer h2{font-size:13px;margin:0 0 8px;color:var(--ink-2,#555)}
.vc-note{border-top:1px solid var(--rule,#ccc);padding:8px 0}
.vc-note.vc-target{background:var(--hl-soft,rgba(226,156,0,.13))}
.vc-note p{margin:4px 0;font-size:1rem;line-height:1.45;white-space:pre-wrap}
.vc-meta{color:var(--ink-2,#555);font-size:11px}
.vc-status{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
/* Phones (issue #315), portrait and landscape: the dialog fills the screen inside the safe area,
   and the bar (Close, Labels, Notes, Copy link) sits at the bottom where a thumb reaches it. The
   notes drawer opens as a bottom sheet above the bar in portrait and as a column on the right in
   landscape; the loupe rises from the bottom, above the bar. */
@media (max-width:767px),(max-height:500px){
 .vc-dialog{width:100vw;max-width:none;height:100dvh;max-height:none;margin:0;border:0;
  padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) env(safe-area-inset-bottom,0px) env(safe-area-inset-left,0px)}
 .vc-bar{order:2;border-bottom:0;border-top:1px solid var(--rule,#ccc)}
 .vc-body{order:1}
 .vc-plate{padding-bottom:24px}
 .vc-loupe{left:calc(env(safe-area-inset-left,0px))!important;right:env(safe-area-inset-right,0px);bottom:calc(var(--vc-bar,60px) + env(safe-area-inset-bottom,0px));top:auto!important;width:auto;max-width:none;max-height:min(60dvh,calc(100dvh - var(--vc-bar,60px) - env(safe-area-inset-bottom,0px) - env(safe-area-inset-top,0px)));border-radius:12px 12px 0 0}
 .vc-row{grid-template-columns:5rem minmax(0,1fr)}
}
@media (max-width:767px) and (min-height:501px){
 .vc-body.vc-has-drawer{grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr) minmax(0,45%)}
 .vc-drawer{border-left:0;border-top:1px solid var(--rule,#ccc)}
}
@media (max-height:500px){
 .vc-body.vc-has-drawer{grid-template-columns:minmax(0,1fr) min(320px,45%)}
}
`;

function ensureStyle(doc) {
  if (doc.getElementById('vc-style')) return;
  const style = doc.createElement('style');
  style.id = 'vc-style';
  style.textContent = CSS;
  doc.head.append(style);
}

// The layout the CSS above calls a phone; the loupe is then a bottom sheet, not placed by the word.
export const PHONE_QUERY = '(max-width: 767px), (max-height: 500px)';

const KIND_FILTERS = [['all', 'All'], ['footnote', 'Footnotes'], ['endnote', 'Endnotes'], ['critical-note', 'Critical notes']];

// opts: {piece, version, pages, acceptedReadings, address, notes:{index,
// numbers, layer}, onAddress(addressText|null), onClose()}. Returns a
// controller {close, select(addressText), state()} or null when the
// version is not addressable.
export function openCoordinates(opts) {
  const doc = opts.document || document;
  const { piece, version, pages } = opts;
  if (!addressable(version, pages, opts.acceptedReadings)) return null;
  ensureStyle(doc);
  const ast = buildAst(versionLines(version, pages));
  const make = (tag, cls, text) => { const n = doc.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const button = (text, cls) => { const b = make('button', cls, text); b.type = 'button'; return b; };

  const dialog = make('dialog', 'vc-dialog');
  dialog.setAttribute('aria-label', 'Coordinates');
  const bar = make('div', 'vc-bar'), body = make('div', 'vc-body'), plate = make('div', 'vc-plate');
  const closeBtn = button('Close'), labelsBtn = button('Labels'), notesBtn = button('Notes'), copyBtn = button('Copy link');
  labelsBtn.setAttribute('aria-pressed', 'false'); notesBtn.setAttribute('aria-pressed', 'false');
  const addr = make('span', 'vc-addr'), status = make('span', 'vc-status');
  status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
  bar.append(closeBtn, labelsBtn, notesBtn, copyBtn);
  // Cite (JHW #394): offered only when the reader says this version is
  // released; it is handed the selected address (or null for the version).
  if (typeof opts.onCite === 'function') {
    const citeBtn = button('Cite');
    citeBtn.dataset.cite = '';
    citeBtn.onclick = () => opts.onCite(current ? formatAddress(current.address) : null);
    bar.append(citeBtn);
  }
  bar.append(addr, status);
  const drawer = make('aside', 'vc-drawer'); drawer.hidden = true; drawer.setAttribute('aria-label', 'Notes');
  body.append(plate, drawer);
  const loupe = make('div', 'vc-loupe'); loupe.hidden = true; loupe.setAttribute('role', 'group'); loupe.setAttribute('aria-label', 'Word');
  dialog.append(bar, body, loupe);

  // Notes on this version, mapped to the AST lines and words they anchor.
  const layer = opts.notes?.layer, index = opts.notes?.index, numbers = opts.notes?.numbers || new Map();
  const notes = [];
  if (layer && index) {
    for (const line of ast.lines) {
      for (const rec of layer.marksForLine(index, piece.id, version.id, line.sourceLineId)) {
        notes.push({ rec, line, words: wordsForSelector(line, rec.word) });
      }
    }
    for (const rec of layer.apparatusForPiece(index, piece.id).piece) {
      if (rec.versionId === version.id || rec.versionId === null) notes.push({ rec, line: null, words: [] });
    }
  }
  notesBtn.textContent = `Notes (${notes.length})`;
  // No notes source (the public build ships no notes): no Notes button.
  notesBtn.hidden = !opts.notes;
  const notedWords = new Set(notes.flatMap(n => n.words));
  const notedLines = new Set(notes.filter(n => n.line && !n.words.length).map(n => n.line.id));

  // Plate: stanzas > lines > words. Words are one roving tab stop.
  const wordEls = new Map(), lineEls = new Map(), order = [];
  let stanzaEl = null, lastStanza = null;
  for (const line of ast.lines) {
    if (line.stanza_id !== lastStanza) { stanzaEl = make('div', 'vc-stanza'); stanzaEl.dataset.stanza = line.stanza_id; plate.append(stanzaEl); lastStanza = line.stanza_id; }
    const row = make('div', 'vc-line'); row.dataset.line = line.id;
    const num = make('span', 'vc-num', line.id); num.setAttribute('aria-hidden', 'true');
    const text = make('span', 'vc-text');
    for (const part of lineParts(line)) {
      if (part.t === 'text') {
        if (!part.style) { text.append(doc.createTextNode(part.s)); continue; }
        const t = make('span', 'vc-t' + part.style.split(' ').map(k => ' vc-' + k).join(''), part.s);
        if (part.style.split(' ').includes('guess')) t.setAttribute('aria-description', 'uncertain reading'); // docs/uncertain-readings.md
        text.append(t);
        continue;
      }
      if (part.t === 'gap') { const g = make('span', 'vc-ill'); g.setAttribute('role', 'img'); g.setAttribute('aria-label', 'illegible'); text.append(g); continue; }
      const w = part.w, b = button(w.text, 'vc-w' + (part.style ? part.style.split(' ').map(k => ' vc-' + k).join('') : '') + (notedWords.has(w) || notedLines.has(line.id) ? ' vc-noted' : ''));
      b.tabIndex = -1; b.dataset.coord = w.coord;
      b.setAttribute('aria-label', w.text + (part.style && part.style.split(' ').includes('guess') ? ', uncertain reading' : '') + ', ' + w.coord);
      b.setAttribute('aria-haspopup', 'dialog');
      wordEls.set(w, b); order.push({ w, line });
      text.append(b);
    }
    row.append(num, text); stanzaEl.append(row); lineEls.set(line.id, row);
  }
  if (order.length) wordEls.get(order[0].w).tabIndex = 0;

  let current = null; // {address, hit}
  let filter = 'all', focusWord = order[0]?.w || null;
  const addressText = () => current ? formatAddress(current.address) : '';

  function paint() {
    for (const [, el] of wordEls) el.classList.remove('vc-sel', 'vc-peer');
    for (const [, el] of lineEls) el.classList.remove('vc-hit');
    if (!current) { addr.textContent = ''; return; }
    addr.textContent = addressText();
    const hit = current.hit;
    if (hit.word) {
      wordEls.get(hit.word)?.classList.add('vc-sel');
      for (const { w } of order) if (w !== hit.word && w.sentence_id === hit.word.sentence_id) wordEls.get(w)?.classList.add('vc-peer');
    } else {
      for (const id of hit.lines) lineEls.get(id)?.classList.add('vc-hit');
      for (const w of hit.words) wordEls.get(w)?.classList.add('vc-peer');
    }
    for (const el of drawer.querySelectorAll('.vc-note')) {
      const n = notes[+el.dataset.i];
      // A note with a word selector matches only the words it covers; a
      // line note matches any selection on its line.
      const on = n && (n.words.length ? hit.words.some(w => n.words.includes(w)) : !!(n.line && hit.lines.includes(n.line.id)));
      el.classList.toggle('vc-target', !!on);
    }
  }

  function setRoving(w) {
    if (!w || !wordEls.has(w)) return;
    if (focusWord && wordEls.get(focusWord)) wordEls.get(focusWord).tabIndex = -1;
    focusWord = w; wordEls.get(w).tabIndex = 0;
  }

  function select(address, { announce = true, openLoupe = true, focus = false } = {}) {
    const hit = address ? resolveAddress(ast, address, piece.variorum, version) : null;
    if (!hit) { current = null; closeLoupe(false); paint(); opts.onAddress?.(null); return false; }
    current = { address, hit };
    paint();
    const target = hit.word || hit.words[0];
    if (target) { setRoving(target); const el = wordEls.get(target); el?.scrollIntoView?.({ block: 'nearest' }); if (focus) el?.focus(); }
    if (hit.word && openLoupe) showLoupe(hit.word, hit.sub);
    else closeLoupe(false);
    // Rebuilding the loupe can remove the focused control; never leave
    // focus outside the dialog, where Escape and Tab would stop working.
    if (!dialog.contains(doc.activeElement) && target) wordEls.get(target)?.focus();
    opts.onAddress?.(addressText());
    if (announce) status.textContent = addressText();
    return true;
  }

  function showLoupe(word, sub) {
    loupe.replaceChildren();
    const head = make('div', 'vc-loupe-head');
    const title = make('span', 'vc-loupe-word', word.text);
    const close = button('Close');
    close.onclick = () => closeLoupe(true);
    head.append(title, close);
    const code = make('code', 'vc-addr', addressText());
    loupe.append(head, code);
    const row = (key, chips) => { const r = make('div', 'vc-row'); r.append(make('span', 'vc-key', key)); const c = make('div', 'vc-chips'); c.append(...chips); r.append(c); loupe.append(r); };
    const chip = (glyph, id, active, onClick) => {
      const b = button('', 'vc-chip'); b.append(doc.createTextNode(glyph)); b.append(make('small', '', id));
      b.setAttribute('aria-pressed', String(active)); b.setAttribute('aria-label', id + ' ' + glyph); b.dataset.chip = id;
      // Selecting rebuilds the loupe; keep keyboard focus on this chip's replacement.
      b.onclick = () => { onClick(); loupe.querySelector(`[data-chip="${id}"]`)?.focus(); };
      return b;
    };
    row('Characters', word.chars.map((c, i) => chip(c.g, c.id, sub?.kind === 'C' && sub.n === i + 1,
      () => select(wordAddress(word, sub?.kind === 'C' && sub.n === i + 1 ? null : { kind: 'C', n: i + 1 }), { focus: false }))));
    if (word.punct.length) row('Punctuation', word.punct.map((p, i) => chip(p.g, p.id, sub?.kind === 'p' && sub.n === i + 1,
      () => select(wordAddress(word, sub?.kind === 'p' && sub.n === i + 1 ? null : { kind: 'p', n: i + 1 }), { focus: false }))));
    const parsed = parseCoord(word.coord);
    const levels = [['Sentence', { kind: 'sentence', n: parsed.S }], ['Line', { kind: 'line', n: parsed.L }], ['Stanza', { kind: 'stanza', n: parsed.P }]];
    row('Select', levels.map(([label, a]) => { const b = button(label + ' ' + formatAddress(a)); b.onclick = () => { select(a); wordEls.get(word)?.focus(); }; return b; }));
    const wordNotes = notes.filter(n => n.words.includes(word) || (n.line && !n.words.length && n.line.words.includes(word)));
    if (wordNotes.length) {
      const b = button(`Notes (${wordNotes.length})`);
      b.onclick = () => { openDrawer(true); };
      row('Notes', [b]);
    }
    loupe.hidden = false;
    place(word);
  }

  function place(word) {
    const el = wordEls.get(word);
    const view = doc.defaultView;
    if (!el || !view) return;
    if (view.matchMedia?.(PHONE_QUERY).matches) { loupe.style.left = ''; loupe.style.top = ''; return; }
    const r = el.getBoundingClientRect(), w = loupe.offsetWidth || 340, h = loupe.offsetHeight || 220;
    const left = Math.max(12, Math.min(r.left, view.innerWidth - w - 12));
    const below = r.bottom + 8, top = below + h > view.innerHeight - 12 ? Math.max(12, r.top - h - 8) : below;
    loupe.style.left = left + 'px'; loupe.style.top = top + 'px';
  }

  function closeLoupe(refocus) {
    if (loupe.hidden) return;
    loupe.hidden = true;
    if (refocus && focusWord) wordEls.get(focusWord)?.focus();
  }

  function drawNotes() {
    drawer.replaceChildren(make('h2', '', 'Notes'));
    const filters = make('div', 'vc-chips');
    filters.setAttribute('role', 'group'); filters.setAttribute('aria-label', 'Filter');
    for (const [kind, label] of KIND_FILTERS) {
      const b = button(label); b.setAttribute('aria-pressed', String(filter === kind)); b.dataset.filter = kind;
      // Redrawing replaces this button; keep keyboard focus on its replacement.
      b.onclick = () => { filter = kind; drawNotes(); paint(); drawer.querySelector(`[data-filter="${kind}"]`)?.focus(); };
      filters.append(b);
    }
    drawer.append(filters);
    const shown = notes.map((n, i) => ({ n, i })).filter(({ n }) => filter === 'all' || n.rec.kind === filter);
    if (!shown.length) drawer.append(make('p', 'vc-meta', 'No notes.'));
    for (const { n, i } of shown) {
      const art = make('article', 'vc-note'); art.dataset.i = String(i);
      const target = n.words.length ? { kind: 'word', coord: parseCoord(n.words[0].coord) }
        : n.line ? { kind: 'line', n: parseInt(n.line.id.slice(1), 10) } : null;
      const meta = make('div', 'vc-meta', layer.recordLabel(n.rec, numbers) + ' · ' + layer.dualDateText(n.rec));
      art.append(meta, make('p', '', n.rec.text));
      if (target) {
        const go = button('Go to ' + formatAddress(target));
        go.onclick = () => select(target, { focus: true, openLoupe: target.kind === 'word' });
        art.append(go);
      }
      drawer.append(art);
    }
  }

  function openDrawer(on) {
    drawer.hidden = !on;
    body.classList.toggle('vc-has-drawer', on);
    notesBtn.setAttribute('aria-pressed', String(on));
    if (on) { drawNotes(); paint(); }
  }

  // Keyboard: arrows walk words in reading order (up/down by line), Home/End,
  // Enter/Space open the loupe, Escape closes the loupe, then the drawer,
  // then the dialog. Keys never reach the reader underneath.
  function move(w, key) {
    const i = order.findIndex(o => o.w === w);
    if (i < 0) return null;
    if (key === 'ArrowRight') return order[Math.min(order.length - 1, i + 1)].w;
    if (key === 'ArrowLeft') return order[Math.max(0, i - 1)].w;
    if (key === 'Home') return order[0].w;
    if (key === 'End') return order[order.length - 1].w;
    const lineIdx = ast.lines.indexOf(order[i].line), col = order[i].line.words.indexOf(w);
    const step = key === 'ArrowDown' ? 1 : -1;
    for (let k = lineIdx + step; k >= 0 && k < ast.lines.length; k += step) {
      const ws = ast.lines[k].words.filter(x => wordEls.has(x));
      if (ws.length) return ws[Math.min(col, ws.length - 1)];
    }
    return w;
  }
  plate.addEventListener('click', e => {
    const el = e.target.closest?.('.vc-w');
    if (!el) return;
    const entry = order.find(o => wordEls.get(o.w) === el);
    if (entry) { setRoving(entry.w); select(wordAddress(entry.w)); }
  });
  plate.addEventListener('keydown', e => {
    const el = e.target.closest?.('.vc-w');
    if (!el) return;
    const entry = order.find(o => wordEls.get(o.w) === el);
    if (!entry) return;
    if (['ArrowRight', 'ArrowLeft', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(e.key)) {
      e.preventDefault();
      const next = move(entry.w, e.key);
      if (next) { setRoving(next); wordEls.get(next).focus(); }
    }
  });

  let closed = false;
  const abort = new AbortController();
  function close() {
    if (closed) return;
    closed = true; abort.abort();
    try { dialog.close(); } catch {}
    dialog.remove();
    opts.onAddress?.(null);
    opts.onClose?.();
  }
  dialog.addEventListener('keydown', e => {
    e.stopPropagation();
    if (e.key !== 'Escape') return;
    e.preventDefault();
    if (!loupe.hidden) closeLoupe(true);
    else if (!drawer.hidden) { openDrawer(false); notesBtn.focus(); }
    else close();
  }, { signal: abort.signal });
  dialog.addEventListener('cancel', e => { e.preventDefault(); }, { signal: abort.signal });
  closeBtn.onclick = close;
  labelsBtn.onclick = () => { const on = labelsBtn.getAttribute('aria-pressed') !== 'true'; labelsBtn.setAttribute('aria-pressed', String(on)); plate.classList.toggle('vc-labels', on); };
  notesBtn.onclick = () => openDrawer(drawer.hidden);
  copyBtn.onclick = async () => {
    const href = doc.defaultView?.location?.href || '';
    // Visible feedback: the button says Copied for a moment; if the
    // clipboard is unavailable, the link is shown, selected, in the bar.
    try {
      await doc.defaultView.navigator.clipboard.writeText(href);
      status.textContent = 'Copied'; copyBtn.textContent = 'Copied';
      doc.defaultView.setTimeout(() => { copyBtn.textContent = 'Copy link'; }, 1500);
    } catch {
      status.textContent = href; addr.textContent = href;
      const range = doc.createRange(); range.selectNodeContents(addr);
      const sel = doc.defaultView.getSelection(); sel?.removeAllRanges(); sel?.addRange(range);
    }
  };
  doc.defaultView?.addEventListener('resize', () => { if (!loupe.hidden && current?.hit.word) place(current.hit.word); }, { signal: abort.signal });
  // The loupe's bottom sheet sits just above the bar, whose height changes as its text wraps.
  const barHeight = () => dialog.style.setProperty('--vc-bar', bar.offsetHeight + 'px');
  if (doc.defaultView?.ResizeObserver) { const ro = new doc.defaultView.ResizeObserver(barHeight); ro.observe(bar); abort.signal.addEventListener('abort', () => ro.disconnect()); }

  doc.body.append(dialog);
  barHeight();
  dialog.showModal?.();
  if (!dialog.open) dialog.setAttribute('open', '');
  let ok = false;
  if (opts.address) {
    const a = parseAddress(opts.address);
    ok = a ? select(a, { focus: true }) : false;
  }
  if (!ok) { if (focusWord) wordEls.get(focusWord).focus(); else closeBtn.focus(); }

  return {
    close,
    select(text) { const a = parseAddress(text); return a ? select(a, { focus: true }) : false; },
    state() {
      return { address: addressText() || null, loupe: !loupe.hidden, drawer: !drawer.hidden, notes: notes.length,
        words: order.length, lines: ast.lines.length, focused: doc.activeElement?.dataset?.coord || null };
    },
    element: dialog,
  };
}
