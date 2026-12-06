// Reader coordinates (JHW #200): the JavaScript port in site/reader-coords.js
// is held to the merged Python tools.
//
// 1. Port parity: tools/variorum_ast.py and the port tokenize the same
//    strings to the same nodes -- every line of every version in
//    site/data/j.json plus an edge-case set.
// 2. Canonical parity: for every version the reader can address, the
//    reader's own AST equals the tool's AST built from source/canonical.json
//    (load_canonical_piece + build_piece_ast, no enrichment).
// 3. Address grammar: the port accepts and rejects exactly what
//    tools/validate_coord.py's parse_coord does.
// No poem text is written into this file: real lines are read at run time.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import * as C from '../site/reader-coords.js';

const root = fileURLToPath(new URL('..', import.meta.url));
const site = JSON.parse(fs.readFileSync(new URL('../site/data/j.json', import.meta.url), 'utf8'));
const pages = Object.fromEntries(site.pages.map(p => [p.id, p]));

function python(code, input) {
  const r = spawnSync(process.env.PYTHON || 'python3', ['-c', code, root + 'tools'], {input: JSON.stringify(input), encoding: 'utf8', maxBuffer: 1 << 28});
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}

const strip = w => ({id: w.id, sentence_id: w.sentence_id, coord: w.coord, text: w.text,
  punct: w.punct.map(p => ({id: p.id, g: p.g})), chars: w.chars});
const stripLine = l => ({id: l.id, stanza_id: l.stanza_id, text: l.text, leading_punct: l.leading_punct, words: l.words.map(strip)});

const EDGES = [
  'When is it for? Who is it', 'for—this unmasked iron', 'Gone ?', 'The walls —', '...', '?! wait... what?!',
  'café naïve résumé über', 'it’s don\'t self-made -dash- x', '', '   ', '— leading dash', '"quoted," she said.',
  'a [[struck: big]] dog [[ins: ran]] off', '[[?]] and [[? maybe]] so', '[[quoted passage: x]] after', 'nested [[ins: a [[struck: b]] c]] d',
  'numbers 1999 and 2,000.', 'emoji 😀 here. Next', 'tab\there em-space', 'under_score and_this', 'x́ combining', '¿Qué? ¡Sí!',
];

test('port parity: the JavaScript tokenizer equals tools/variorum_ast.py line by line', () => {
  const jobs = [EDGES];
  for (const pc of site.pieces) for (const v of pc.V) {
    const lines = C.versionLines(v, pages);
    if (lines) jobs.push(lines.map(l => l.text));
  }
  const py = python(`import json,sys
sys.path.insert(0, sys.argv[1])
import variorum_ast as va
out = []
for texts in json.load(sys.stdin):
    lines = [("P01", "L%02d" % (i + 1), t) for i, t in enumerate(texts)]
    ast = va.build_piece_ast("p000", lines, enricher=va.Enricher(enabled=False))
    out.append([{k: l[k] for k in ("id", "stanza_id", "text", "leading_punct")} | {"words": [{k: w[k] for k in ("id", "sentence_id", "coord", "text", "punct", "chars")} for w in l["words"]]} for l in ast["lines"]])
print(json.dumps(out, ensure_ascii=False))`, jobs);
  let lines = 0;
  for (const [i, texts] of jobs.entries()) {
    const js = C.buildAst(texts.map((t, k) => ({stanza_id: 'P01', line_id: 'L' + String(k + 1).padStart(2, '0'), text: t}))).lines.map(stripLine);
    assert.deepEqual(js, py[i], 'job ' + i);
    lines += texts.length;
  }
  assert.ok(lines > 1000, 'the corpus was read: ' + lines);
});

test('canonical parity: every addressable reader version equals the tool over source/canonical.json', () => {
  const jobs = [];
  for (const pc of site.pieces) for (const v of pc.V) {
    if (!C.addressable(v, pages, site.acceptedReadings)) continue;
    jobs.push({piece: pc.id, version: v.id, ast: C.buildAst(C.versionLines(v, pages)).lines.map(stripLine)});
  }
  assert.ok(jobs.length >= 100, 'addressable versions: ' + jobs.length);
  const py = python(`import json,sys
sys.path.insert(0, sys.argv[1])
import variorum_ast as va
out = []
for job in json.load(sys.stdin):
    lines, src = va.load_canonical_piece(sys.argv[1] + "/..", job["piece"], job["version"])
    ast = va.build_piece_ast(job["piece"], lines, enricher=va.Enricher(enabled=False), source=src)
    out.append([{k: l[k] for k in ("id", "stanza_id", "text", "leading_punct")} | {"words": [{k: w[k] for k in ("id", "sentence_id", "coord", "text", "punct", "chars")} for w in l["words"]]} for l in ast["lines"]])
print(json.dumps(out, ensure_ascii=False))`, jobs.map(j => ({piece: j.piece, version: j.version})));
  for (const [i, job] of jobs.entries()) assert.deepEqual(job.ast, py[i], job.piece + '/' + job.version);
  // A version is left without coordinates only for the stated reason: its
  // displayed text differs from the stored text the tools tokenize (an
  // accepted reading). Every other version in the reader data is addressable.
  const differs = v => (C.versionLines(v, pages) || []).some(l =>
    typeof site.acceptedReadings?.[l.sourceLineId] === 'string' && site.acceptedReadings[l.sourceLineId] !== l.text);
  const expected = site.pieces.reduce((n, pc) => n + pc.V.filter(v => !differs(v)).length, 0);
  assert.equal(jobs.length, expected);
});

test('address grammar: accepts and rejects exactly what validate_coord.parse_coord does', () => {
  const cases = ['P01.S01.L01.W01', 'P02.S03.L07.W04.m2', 'P02.S03.L07.W04.m2.C03', 'P01.S02.L02.W01.p1', 'P01.S01.L01.W01.C02',
    'P01.S01.L01.W01.s1.C01', 'JHW.042-C28.r1:P02.S03.L07.W04.m2', 'JHW.001-S01.r0:P01.S01.L01.W01', 'P1.S01.L01.W01', 'P01.S01.L01.W01.m0',
    'P01.S01.L01.W01.C00', 'P01.S01.L01.W01.p0', 'P01.S01.L01.W01.C2', 'P01.S01.L01', 'JHW.42-C28.r1:P01.S01.L01.W01', 'P01.S01.L01.W01.p1.C01', ''];
  const py = python(`import json,sys
sys.path.insert(0, sys.argv[1])
import validate_coord as vc
out = []
for c in json.load(sys.stdin):
    try: out.append(vc.parse_coord(c))
    except ValueError: out.append(None)
print(json.dumps(out))`, cases);
  for (const [i, c] of cases.entries()) {
    let js; try { js = C.parseCoord(c); } catch { js = null; }
    assert.deepEqual(js, py[i], c);
  }
});

test('reader addresses: parse, format and resolve against a built version', () => {
  for (const s of ['L03', 'P02', 'S04', 'part:refrain:2', 'P01.S01.L01.W02', 'P01.S01.L01.W02.C01', 'P01.S01.L01.W01.p1'])
    assert.equal(C.formatAddress(C.parseAddress(s)), s);
  for (const s of ['L00', 'L3', 'X01', 'part:bad id:1', 'part:x:0', 'JHW.001-C01.r0:P01.S01.L01.W01', '../etc', 'P01.S01.L01.W01.p1.C01'])
    assert.equal(C.parseAddress(s), null, s);
  const ast = C.buildAst([
    {stanza_id: 'P01', line_id: 'L01', text: 'one two? three', sourceLineId: 'a-0-0'},
    {stanza_id: 'P01', line_id: 'L02', text: 'four—five.', sourceLineId: 'a-0-1'},
    {stanza_id: 'P02', line_id: 'L03', text: 'six [[struck: seven]] eight', sourceLineId: 'a-1-0'}]);
  const r = a => C.resolveAddress(ast, C.parseAddress(a), {maps: {v: {segments: {x: [{occurrence: 1, lines: ['a-0-1', 'a-1-0']}]}}}}, {id: 'v'});
  assert.equal(r('P01.S02.L02.W01.p1').word.text, 'four');
  assert.deepEqual(r('P01.S02.L02.W01.p1').sub, {kind: 'p', n: 1});
  assert.equal(r('P01.S02.L02.W01.p2'), null, 'only one punctuation mark');
  assert.equal(r('P01.S01.L02.W01'), null, 'S must match the word');
  assert.equal(r('P01.S01.L01.W02.m1'), null, 'no morphemes in reader data');
  assert.deepEqual(r('S02').words.map(w => w.text), ['three', 'four', 'five']);
  assert.deepEqual(r('P02').lines, ['L03']);
  assert.deepEqual(r('part:x:1').lines, ['L02', 'L03']);
  assert.equal(r('part:x:2'), null);
  // Markup keywords are counted (W02 is the keyword) but never shown.
  assert.deepEqual(ast.lines[2].words.map(w => w.text), ['six', 'struck', 'seven', 'eight']);
  const parts = C.lineParts(ast.lines[2]);
  assert.deepEqual(parts.map(p => p.t === 'word' ? [p.w.id, p.style] : p.s), [['W01', null], ' ', ['W03', 'struck'], ' ', ['W04', null]]);
  assert.deepEqual(C.wordsForSelector(ast.lines[0], {start: 4, end: 10}).map(w => w.id), ['W02', 'W03']);
  // Selectors count code points: a character outside the BMP before the word
  // must not shift the match (the word spans count UTF-16 units).
  const astral = C.buildAst([{stanza_id: 'P01', line_id: 'L01', text: '\u{1F600} a b', sourceLineId: 'e'}]).lines[0];
  assert.deepEqual(C.wordsForSelector(astral, {start: 2, end: 3}).map(w => w.text), ['a']);
  assert.deepEqual(C.wordsForSelector(astral, {start: 4, end: 5}).map(w => w.text), ['b']);
  // Past two digits the grammar has no address: no coordinates at all.
  const many = n => Array.from({length: n}, (_, i) => ({stanza_id: 'P01', line_id: 'L' + String(i + 1).padStart(2, '0'), text: 'w.', sourceLineId: 'm' + i}));
  assert.equal(C.withinGrammar(C.buildAst(many(99))), true);
  assert.equal(C.withinGrammar(C.buildAst(many(100))), false, '100 lines');
  assert.equal(C.withinGrammar(C.buildAst([{stanza_id: 'P01', line_id: 'L01', text: 'w '.repeat(100), sourceLineId: 'x'}])), false, '100 words on a line');
  // Nested markup keeps the outer deletion: an insertion inside a struck
  // passage is both struck and inserted, as the reader's transcript shows it.
  const nested = C.buildAst([{stanza_id: 'P01', line_id: 'L01', text: 'a [[struck: b [[ins: c]] d]] e', sourceLineId: 'n'}]).lines[0];
  assert.deepEqual(C.lineParts(nested).filter(p => p.t === 'word').map(p => [p.w.text, p.style]),
    [['a', null], ['b', 'struck'], ['c', 'struck ins'], ['d', 'struck'], ['e', null]]);
  // Non-word text inside markup keeps its style: struck punctuation stays struck.
  const punct = C.buildAst([{stanza_id: 'P01', line_id: 'L01', text: 'a [[struck: ;]] b, [[ins: c!]]', sourceLineId: 'q'}]).lines[0];
  assert.deepEqual(C.lineParts(punct).filter(p => p.t === 'text' && p.s.trim()).map(p => [p.s, p.style]),
    [[';', 'struck'], [', ', null], ['!', 'ins']]);
  // [[struck: ?]] and [[ins: ?]] are the short form of an illegible struck or inserted
  // passage (docs/uncertain-readings.md): a gap, as the Studio shows them.
  const short = C.buildAst([{stanza_id: 'P01', line_id: 'L01', text: 'a [[struck: ?]] b [[ins: ?]] c', sourceLineId: 's'}]).lines[0];
  assert.deepEqual(C.lineParts(short).map(p => p.t === 'word' ? p.w.text : p.t === 'gap' ? 'gap' : p.s),
    ['a', ' ', 'gap', ' ', 'b', ' ', 'gap', ' ', 'c']);
  // An illegible passage shows as a gap; a guessed reading keeps its style.
  const unsure = C.buildAst([{stanza_id: 'P01', line_id: 'L01', text: 'a [[?]] b [[? c]] d', sourceLineId: 'u'}]).lines[0];
  assert.deepEqual(C.lineParts(unsure).map(p => p.t === 'word' ? [p.w.text, p.style] : p.t === 'gap' ? 'gap' : p.s),
    [['a', null], ' ', 'gap', ' ', ['b', null], ' ', ['c', 'guess'], ' ', ['d', null]]);
});

test('addressable: derived lines and differing accepted readings get no coordinates', () => {
  const pg = {a: {B: [{L: ['x y']}]}, d: {B: [{L: ['z']}], derivedRender: 'typeset', xv: true}};
  assert.equal(C.addressable({s: 'j', P: [['a', [0]]]}, pg, {}), true);
  assert.equal(C.addressable({s: 'j', P: [['a', [0]]]}, pg, {'a-0-0': 'x y'}), true);
  assert.equal(C.addressable({s: 'j', P: [['a', [0]]]}, pg, {'a-0-0': 'x z'}), false);
  assert.equal(C.addressable({s: 'j', P: [['d', [0]]], lines: [{lineId: 'q', text: 'z'}]}, pg, {}), false);
  assert.equal(C.addressable({s: 'j', P: [['missing', [0]]]}, pg, {}), false);
  assert.equal(C.addressable({s: 's', pg: 'a'}, pg, {}), false);
  // the public build's mark for a version whose published text differs from the stored line
  assert.equal(C.addressable({s: 'j', P: [['a', [0]]], noCoords: true}, pg, undefined), false);
  assert.equal(C.addressable({s: 'j', P: [['a', [0]]]}, pg, undefined), true);
});
