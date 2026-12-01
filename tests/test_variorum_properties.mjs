// Property tests for the reader's port of the variorum tokenizer and
// coordinates (JHW #395), alongside tests/test_variorum_properties.py.
//
// Generated lines (odd punctuation, hyphenation across lines, empty lines,
// mixed scripts, combining marks, very long lines, repeated words, unusual
// whitespace) must:
// - segment losslessly in site/reader-coords.js (segments join to the line;
//   word spans and punctuation offsets point at their own text);
// - tokenize exactly as tools/variorum_ast.py does (port parity);
// - round-trip addresses: every word / .C / .p address the AST gives parses,
//   formats back to itself and resolves to that node;
// - stay stable when an unrelated version is added to the reader data.
// The generator is a seeded PRNG: every run tests the same cases. The text is
// synthetic; real lines are read only to compare builds, never written here.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import * as C from '../site/reader-coords.js';

const root = fileURLToPath(new URL('..', import.meta.url));
const SEED = 395;
const CASES = 250;

function mulberry32(a) {
  return () => {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const ASCII_WORDS = ['a', 'I', 'iron', 'for', 'is', 'it', 'who', 'when', 'stone', 'x', 'Q', '1999', '2nd', 'ok'];
const SCRIPT_WORDS = ['café', 'naïve', 'über', '¿Qué', 'железо',
  'λόγος', 'שלום', 'سلام', '水と石',
  'हिन्दी', 'ไทย', '١٢٣', 'Ⅳ'];
const COMBINING = ['é', 'ä', 'ç', 'ñ', 'ộ', 'x́', '́', '̈̈'];
const JOINED = ['half-masked', "don't", 'it’s', '-dash-', "'tis", "o'er-", '--', '-', "'", '’', 're-élu'];
const PUNCT = ['.', '?', '!', ',', ';', ':', '...', '?!', '…', '—', '–', '"', '“', '”',
  '«', '»', '¡', '¿', '(', ')', '[', ']', '/', '#', '_', '__', '*', '&', '%', '•',
  '→', '·', '[[', ']]', '\u{1F600}', '❤️', '\u{1F469}‍\u{1F52C}', '﻿', '​'];
const MARKUP = ['[[struck: big]]', '[[ins: ran]]', '[[?]]', '[[? maybe]]', '[[quoted passage: x]]'];
const SPACES = [' ', ' ', ' ', '  ', '\t', ' ', ' ', '　', '\x85', '\x1c', ' '];

function genLine(rng, long = false) {
  const pick = a => a[Math.floor(rng() * a.length)];
  const int = (lo, hi) => lo + Math.floor(rng() * (hi - lo + 1));
  const shape = rng();
  if (!long) {
    if (shape < 0.05) return '';
    if (shape < 0.08) return Array.from({length: int(1, 4)}, () => pick(SPACES)).join('');
    if (shape < 0.12) return Array.from({length: int(1, 4)}, () => pick(PUNCT)).join('');
  }
  const n = long ? int(120, 260) : int(1, 12);
  const repeated = pick(ASCII_WORDS);
  let line = '';
  for (let i = 0; i < n; i++) {
    const r = rng();
    let tok = r < 0.35 ? pick(ASCII_WORDS) : r < 0.45 ? repeated : r < 0.55 ? pick(SCRIPT_WORDS)
      : r < 0.65 ? pick(ASCII_WORDS) + pick(COMBINING) + pick(['', 's', 'é'])
      : r < 0.75 ? pick(JOINED) : r < 0.82 ? pick(MARKUP) : pick(PUNCT);
    if (rng() < 0.25) tok += pick(PUNCT);
    if (rng() < 0.1) tok = pick(PUNCT) + tok;
    line += tok + (rng() < 0.85 ? pick(SPACES) : '');
  }
  return rng() < 0.2 ? pick(SPACES) + line : line;
}

function genPoem(rng) {
  const lines = [];
  const stanzas = 1 + Math.floor(rng() * 8);
  for (let p = 1; p <= stanzas; p++) {
    const n = 1 + Math.floor(rng() * 6);
    for (let i = 0; i < n; i++) {
      let text = genLine(rng, rng() < 0.03);
      if (lines.length && rng() < 0.15) {
        const prev = lines[lines.length - 1];
        prev.text = prev.text.trimEnd() + ' ' + ASCII_WORDS[Math.floor(rng() * ASCII_WORDS.length)] + '-';
        text = ['ated', 'ing', 'ée', 'ness'][Math.floor(rng() * 4)] + ' ' + text;
      }
      lines.push({stanza_id: 'P' + String(p).padStart(2, '0'), line_id: 'L' + String(lines.length + 1).padStart(2, '0'),
        text, sourceLineId: 'g' + lines.length});
    }
  }
  return lines;
}

const rng = mulberry32(SEED);
const POEMS = Array.from({length: CASES}, () => genPoem(rng));

const strip = w => ({id: w.id, sentence_id: w.sentence_id, coord: w.coord, text: w.text,
  punct: w.punct.map(p => ({id: p.id, g: p.g})), chars: w.chars});
const stripLine = l => ({id: l.id, stanza_id: l.stanza_id, text: l.text, leading_punct: l.leading_punct, words: l.words.map(strip)});

test('segments join back to the exact line, and offsets point at their own text', () => {
  for (const [i, poem] of POEMS.entries()) {
    const ast = C.buildAst(poem);
    for (const line of ast.lines) {
      const segs = C.lineSegments(line.text);
      assert.equal(segs.map(s => s.text).join(''), line.text, `seed ${SEED} case ${i} ${line.id}`);
      for (const w of line.words) {
        assert.equal(line.text.slice(w.span[0], w.span[1]), w.text);
        assert.equal(w.chars.map(c => c.g).join(''), w.text);
        for (const p of w.punct) assert.equal(line.text.slice(p.at, p.at + p.g.length), p.g);
      }
      // The non-space segments are exactly the AST's tokens, in order.
      const tokens = [...line.leading_punct, ...line.words.flatMap(w => [w.text, ...w.punct.map(p => p.g)])].join('');
      assert.equal(tokens, segs.filter(s => s.kind !== 'space').map(s => s.text).join(''), `case ${i} ${line.id}`);
    }
  }
});

test('port parity on generated lines: the reader tokenizes exactly as tools/variorum_ast.py', () => {
  const jobs = POEMS.map(p => p.map(l => [l.stanza_id, l.line_id, l.text]));
  // Whitespace the two languages' regex classes disagree on, one per line.
  jobs.push([['P01', 'L01', 'a\x85b'], ['P01', 'L02', 'a﻿b'], ['P01', 'L03', 'a\x1cb c'], ['P01', 'L04', 'x́ ́y']]);
  const r = spawnSync(process.env.PYTHON || 'python3', ['-c', `import json,sys
sys.path.insert(0, sys.argv[1])
import variorum_ast as va
out = []
for lines in json.load(sys.stdin):
    ast = va.build_piece_ast("p000", [tuple(l) for l in lines], enricher=va.Enricher(enabled=False))
    out.append([{k: l[k] for k in ("id", "stanza_id", "text", "leading_punct")} | {"words": [{k: w[k] for k in ("id", "sentence_id", "coord", "text", "punct", "chars")} for w in l["words"]]} for l in ast["lines"]])
print(json.dumps(out, ensure_ascii=False))`, root + 'tools'], {input: JSON.stringify(jobs), encoding: 'utf8', maxBuffer: 1 << 28});
  assert.equal(r.status, 0, r.stderr);
  const py = JSON.parse(r.stdout);
  for (const [i, lines] of jobs.entries()) {
    const js = C.buildAst(lines.map(([stanza_id, line_id, text]) => ({stanza_id, line_id, text}))).lines.map(stripLine);
    assert.deepEqual(js, py[i], `seed ${SEED} case ${i}`);
  }
});

test('every word, character and punctuation address round-trips', () => {
  let checked = 0;
  for (const [i, poem] of POEMS.entries()) {
    const ast = C.buildAst(poem);
    if (!C.withinGrammar(ast)) continue;
    checked += 1;
    for (const line of ast.lines) for (const w of line.words) {
      const subs = [null, ...w.chars.map((_, k) => ({kind: 'C', n: k + 1})), ...w.punct.map((_, k) => ({kind: 'p', n: k + 1}))];
      for (const sub of subs) {
        const addr = C.wordAddress(w, sub);
        const text = C.formatAddress(addr);
        assert.deepEqual(C.parseAddress(text), addr, text);
        const hit = C.resolveAddress(ast, C.parseAddress(text));
        assert.ok(hit, `case ${i} ${text}`);
        assert.equal(hit.word, w);
        assert.deepEqual(hit.sub, sub);
      }
      assert.equal(C.resolveAddress(ast, C.parseAddress(C.formatAddress(C.wordAddress(w, {kind: 'p', n: w.punct.length + 1})))), null);
    }
  }
  assert.ok(checked > CASES / 2, 'poems inside the grammar: ' + checked);
});

test('adding an unrelated version leaves every reader version\'s coordinates alone', () => {
  const site = JSON.parse(fs.readFileSync(new URL('../site/data/j.json', import.meta.url), 'utf8'));
  const build = data => {
    const pages = Object.fromEntries(data.pages.map(p => [p.id, p]));
    const out = {};
    for (const pc of data.pieces) for (const v of pc.V) {
      const lines = C.versionLines(v, pages);
      out[v.id] = {addressable: C.addressable(v, pages, data.acceptedReadings), ast: lines && C.buildAst(lines).lines.map(stripLine)};
    }
    return out;
  };
  const before = build(site);
  const grown = structuredClone(site);
  const g = mulberry32(SEED + 2);
  const page = {...structuredClone(site.pages[0]), id: 'zz-test-page',
    B: [{L: genPoem(g).map(l => l.text)}, {L: genPoem(g).map(l => l.text)}]};
  delete page.derivedRender; delete page.xv;
  grown.pages.push(page);
  const v = {...structuredClone(site.pieces[0].V[0]), id: 'zz-test-0', P: [['zz-test-page', [0, 1]]]};
  grown.pieces[0].V.push(v);
  grown.pieces.push({...structuredClone(site.pieces[0]), id: 'pzz', V: [{...v, id: 'zz-test-1'}]});
  const after = build(grown);
  for (const [id, b] of Object.entries(before)) assert.deepEqual(after[id], b, id);
  assert.ok(after['zz-test-0'].ast.length > 0);
});
