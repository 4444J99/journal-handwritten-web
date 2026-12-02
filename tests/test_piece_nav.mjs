import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {
  buildReleasedOrder,
  filterPublicData,
  createPieceNavigator,
  pieceHash,
} from "../site/piece-nav.mjs";

function makeMixedFixture() {
  const pages = [
    { id: "diary1", iw: 100, ih: 120, W: 100, H: 120, c: [0, 0, 1, 1], u: [], x: [[0, 0, 0.1, 0.1, 0.9, 0.2]], B: [{ t: 0, L: ["alpha line"], g: [0, 0, 0], v: 0 }] },
    { id: "diary2", iw: 100, ih: 120, W: 100, H: 120, c: [0, 0, 1, 1], u: [], x: [[0, 0, 0.1, 0.1, 0.9, 0.2]], B: [{ t: 0, L: ["beta withheld"], g: [1, 0, 0], v: 0 }] },
    {
      id: "diary3",
      iw: 100,
      ih: 120,
      W: 100,
      H: 120,
      c: [0, 0, 1, 1],
      u: [],
      x: [
        [0, 0, 0.1, 0.1, 0.9, 0.2],
        [1, 0, 0.1, 0.3, 0.9, 0.4],
        [2, 0, 0.1, 0.5, 0.9, 0.6],
      ],
      B: [
        { t: 0, L: ["gamma first"], g: [2, 0, 0], v: 0 },
        { t: 0, L: ["delta unreleased"], g: [3, 0, 0], v: 0 },
        { t: 0, L: ["epsilon second"], g: [4, 0, 0], v: 0 },
      ],
    },
    { id: "diary4", iw: 100, ih: 120, W: 100, H: 120, c: [0, 0, 1, 1], u: [], x: [[0, 0, 0.1, 0.1, 0.9, 0.2]], B: [{ t: 0, L: ["zeta flagged page"], g: [5, 0, 0], v: 0 }] },
    { id: "diary5", flagged: true, iw: 100, ih: 120, W: 100, H: 120, c: [0, 0, 1, 1], u: [], x: [[0, 0, 0.1, 0.1, 0.9, 0.2]], B: [{ t: 0, L: ["eta flagged prop"], g: [6, 0, 0], v: 0 }] },
    { id: "diary6", iw: 100, ih: 120, W: 100, H: 120, c: [0, 0, 1, 1], u: [], x: [[0, 0, 0.1, 0.1, 0.9, 0.2]], B: [{ t: 0, L: ["theta last"], g: [7, 0, 0], v: 0 }] },
  ];
  // Deliberately out of notebook order to verify notebook-order sorting (pageIndex, then block).
  const pieces = [
    { id: "p005", released: true, top: 0, st: [0], V: [{ id: "p005-diary6-0", s: "j", P: [["diary6", [0]]] }] },
    { id: "p009", released: true, top: 0, st: [0], V: [{ id: "p009-diary3-2", s: "j", P: [["diary3", [2]]] }] },
    { id: "p003", released: true, status: "draft", top: 0, st: [0], V: [{ id: "p003-diary2-0", s: "j", P: [["diary2", [0]]] }] },
    { id: "p004", released: true, top: 0, st: [0], V: [{ id: "p004-diary3-1", s: "j", P: [["diary3", [1]]] }] },
    { id: "p002", released: true, top: 0, st: [0], V: [{ id: "p002-diary3-0", s: "j", P: [["diary3", [0]]] }] },
    { id: "p007", released: true, top: 0, st: [0], V: [{ id: "p007-diary4-0", s: "j", P: [["diary4", [0]]] }] },
    { id: "p008", released: true, flagged: true, top: 0, st: [0], V: [{ id: "p008-diary5-0", s: "j", P: [["diary5", [0]]] }] },
    { id: "p010", released: true, top: 0, st: [0], V: [{ id: "p010-diary1-0", s: "j", P: [["diary1", [0]]] }] },
  ];
  const data = {
    v: 1,
    pages,
    pieces,
    groups: [["diary1", "diary2"], ["diary3"], ["diary4", "diary5"], ["diary6"]],
    flagged: [{ page: "diary4", key: "flag-diary4" }],
    sourceBindings: {
      "p010/p010-diary1-0": { pieceId: "p010", versionId: "p010-diary1-0", sourceFingerprint: "sha256:" + "a".repeat(64) },
      "p003/p003-diary2-0": { pieceId: "p003", versionId: "p003-diary2-0", sourceFingerprint: "sha256:" + "b".repeat(64) },
    },
  };
  const pools = {
    pools: {
      p010: { pool: "series", num: 1, order: 0 },
      p002: { pool: "series", num: 2, order: 1 },
      p004: { pool: "reserve", num: 3 },
      p009: { pool: "series", num: 4, order: 2 },
      p005: { pool: "series", num: 5, order: 3 },
    },
  };
  return { data, pools };
}

test("released pieces sort strictly in notebook order and exclude unreleased, reserve and flagged", () => {
  const { data, pools } = makeMixedFixture();
  const order = buildReleasedOrder(data, pools);
  assert.deepEqual(
    order.entries.map((e) => [e.pieceId, e.pageId, e.block]),
    [
      ["p010", "diary1", 0],
      ["p002", "diary3", 0],
      ["p009", "diary3", 2],
      ["p005", "diary6", 0],
    ],
  );
  assert.deepEqual([...order.excludedPieceIds].sort(), ["p003", "p004", "p007", "p008"]);
  assert.equal(order.entries[0].hash, pieceHash("p010", "p010-diary1-0"));
});

test("navigator walks prev and next across released pieces and stops at ends without wrapping", () => {
  const { data, pools } = makeMixedFixture();
  const nav = createPieceNavigator(buildReleasedOrder(data, pools));
  assert.equal(nav.count(), 4);
  assert.equal(nav.first().pieceId, "p010");
  assert.equal(nav.last().pieceId, "p005");

  assert.equal(nav.prev({ pieceId: "p010" }), null);
  assert.equal(nav.canPrev({ pieceId: "p010" }), false);
  assert.equal(nav.canNext({ pieceId: "p010" }), true);

  assert.equal(nav.next({ pieceId: "p010" }).pieceId, "p002");
  assert.equal(nav.next({ pieceId: "p002" }).pieceId, "p009");
  assert.equal(nav.next({ pieceId: "p009" }).pieceId, "p005");
  assert.equal(nav.next({ pieceId: "p005" }), null);
  assert.equal(nav.canNext({ pieceId: "p005" }), false);
  assert.equal(nav.prev({ pieceId: "p005" }).pieceId, "p009");

  // Falls back to page lookup when no pieceId is given.
  assert.equal(nav.current({ pageId: "diary1" }).pieceId, "p010");
  assert.equal(nav.next({ pageId: "diary1" }).pieceId, "p002");
  // Excluded pieces/pages are never reachable.
  assert.equal(nav.isExcludedPiece("p003"), true);
  assert.equal(nav.isExcludedPiece("p004"), true);
  assert.equal(nav.isExcludedPiece("p007"), true);
  assert.equal(nav.isExcludedPiece("p008"), true);
  assert.equal(nav.isReachablePage("diary2"), false);
  assert.equal(nav.isReachablePage("diary4"), false);
  assert.equal(nav.isReachablePage("diary5"), false);
});

test("filterPublicData removes unreleased/flagged pages and strips unreleased blocks on shared pages", () => {
  const { data, pools } = makeMixedFixture();
  const first = filterPublicData(data, pools);
  const second = filterPublicData(data, pools);
  // Deterministic: same inputs produce identical JSON bytes.
  assert.equal(JSON.stringify(first.data), JSON.stringify(second.data));

  assert.deepEqual(first.data.pages.map((p) => p.id), ["diary1", "diary3", "diary6"]);
  assert.deepEqual(first.data.pieces.map((p) => p.id), ["p005", "p009", "p002", "p010"]);
  assert.equal("flagged" in first.data, false);
  assert.deepEqual(first.data.groups, [["diary1"], ["diary3"], ["diary6"]]);
  assert.deepEqual(Object.keys(first.data.sourceBindings), ["p010/p010-diary1-0"]);

  const shared = first.data.pages.find((p) => p.id === "diary3");
  assert.deepEqual(shared.B[0].L, ["gamma first"]);
  assert.deepEqual(shared.B[1].L, []);
  assert.equal("g" in shared.B[1], false);
  assert.deepEqual(shared.B[2].L, ["epsilon second"]);
  assert.deepEqual(shared.x.map((row) => row[0]), [0, 2]);
});

test("released whitelist array and empty fixture behave fail-closed", () => {
  const { data, pools } = makeMixedFixture();
  const clean = { ...data, pieces: data.pieces.map((p) => ({ id: p.id, top: p.top, st: p.st, V: p.V })) };
  const byList = buildReleasedOrder(clean, pools, { released: ["p010", "p004", "p005"] });
  // p004 is withheld by reserve pool even if named in released list; diary4/diary5 are flagged.
  assert.deepEqual(byList.entries.map((e) => e.pieceId), ["p010", "p005"]);

  const empty = filterPublicData({ v: 1, pages: [], pieces: [], groups: [] }, { pools: {} });
  assert.equal(empty.order.entries.length, 0);
  const nav = createPieceNavigator(empty.order);
  assert.equal(nav.count(), 0);
  assert.equal(nav.first(), null);
  assert.equal(nav.last(), null);
  assert.equal(nav.next({ pieceId: "p001" }), null);
});

test("public filtering keeps typeset-only and supplemental-page releases", () => {
  const typeset = {id:"p100", released:true, top:0, st:[0], V:[{id:"v100", render:"typeset", lines:[{text:"neutral fixture"}], P:[]}]};
  const supplementalPage = {id:"supp", xv:true, B:[{L:["fixture"], g:[1,0,0]}], x:[]};
  const supplemental = {id:"p101", released:true, top:0, st:[0], V:[{id:"v101", s:"j", P:[["supp",[0]]]}]};
  const data = {pages:[supplementalPage], pieces:[typeset, supplemental], groups:[["supp"]]};
  const out = filterPublicData(data, {pools:{}}, {released:["p100","p101"]});
  assert.deepEqual(out.data.pieces.map(p=>p.id), ["p100","p101"]);
  assert.deepEqual(out.data.pages.map(p=>p.id), ["supp"]);
  assert.equal(out.order.entries.length, 1);
});

test("build_public.py includes piece-nav.mjs in READER_ASSETS", () => {
  const src = fs.readFileSync(new URL("../tools/build_public.py", import.meta.url), "utf8");
  assert.match(src, /"piece-nav\.mjs"/);
});

test("reader targets the requested piece on shared pages and resyncs after line focus", () => {
  const src = fs.readFileSync(new URL("../site/index.html", import.meta.url), "utf8");
  const item = src.slice(src.indexOf("function itemForPiece"), src.indexOf("function prepData"));
  assert.match(item, /P\[pi\]\?\.B\?\.\[x\.bi\]\?\.g\?\.\[0\] === pc\.g/);
  const click = src.slice(src.indexOf('const ln = e.target.closest(".wl'), src.indexOf('if \(B.mode !== "journal"\)', src.indexOf('const ln = e.target.closest(".wl')));
  assert.match(click, /applyFocus[\s\S]*syncPieceNav\(\)/);
});
