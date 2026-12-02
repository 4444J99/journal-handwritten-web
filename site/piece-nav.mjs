/**
 * Notebook-order navigation across released pieces only (journal-handwritten-web #294).
 *
 * Pure module: no DOM, no fetch, no storage access. Both site/index.html and the
 * Node/browser test suites import it directly.
 *
 * Never admits unreleased, Reserve/Archive/unknown-pool, or flagged pieces or
 * pages into the navigation order or the runtime reader data.
 */

const UNRELEASED_STATUSES = new Set([
  "unreleased",
  "draft",
  "withheld",
  "held",
  "private",
  "flagged",
  "reserve",
  "archive",
]);

/** Canonical stable hash address for a piece's version. */
export function pieceHash(pieceId, versionId) {
  return "#piece/" + encodeURIComponent(pieceId) + "/" + encodeURIComponent(versionId);
}

function parseReleasedSet(raw) {
  if (Array.isArray(raw)) {
    return new Set(raw.filter((x) => typeof x === "string" && x.length > 0));
  }
  if (raw && typeof raw === "object" && Array.isArray(raw.pieces)) {
    return new Set(raw.pieces.filter((x) => typeof x === "string" && x.length > 0));
  }
  return null;
}

function collectFlags(raw, flaggedPages, flaggedPieces, knownPageIds, knownPieceIds) {
  if (!Array.isArray(raw)) return;
  for (const item of raw) {
    if (typeof item === "string") {
      if (knownPageIds.has(item)) flaggedPages.add(item);
      if (knownPieceIds.has(item)) flaggedPieces.add(item);
      if (!knownPageIds.has(item) && !knownPieceIds.has(item)) flaggedPages.add(item);
    } else if (item && typeof item === "object") {
      if (typeof item.page === "string" && item.page) flaggedPages.add(item.page);
      if (typeof item.piece === "string" && item.piece) flaggedPieces.add(item.piece);
      if (typeof item.id === "string" && item.id) {
        if (knownPageIds.has(item.id)) flaggedPages.add(item.id);
        if (knownPieceIds.has(item.id)) flaggedPieces.add(item.id);
      }
    }
  }
}

function poolEntry(pools, id) {
  const map = pools && typeof pools === "object" ? pools.pools : null;
  if (!map || typeof map !== "object") return null;
  return Object.prototype.hasOwnProperty.call(map, id) ? map[id] : null;
}

function poolOf(pools, id) {
  const entry = poolEntry(pools, id);
  if (!entry) return "unsorted";
  return typeof entry.pool === "string" ? entry.pool : "unknown";
}

function isPoolWithheld(pools, id) {
  const entry = poolEntry(pools, id);
  const pool = poolOf(pools, id);
  if (pool !== "series" && pool !== "unsorted") return true;
  if (entry && (entry.released === false || entry.flagged === true)) return true;
  return false;
}

function topVersion(piece) {
  if (!piece || typeof piece !== "object" || typeof piece.id !== "string") return null;
  if (!Array.isArray(piece.V) || piece.V.length === 0) return null;
  const vi = Number.isInteger(piece.top) && piece.top >= 0 && piece.top < piece.V.length ? piece.top : 0;
  const v = piece.V[vi];
  if (!v || typeof v !== "object" || typeof v.id !== "string") return null;
  return { vi, v };
}

function versionEntries(v) {
  if (!v || typeof v !== "object") return [];
  if (v.s === "j") {
    if (!Array.isArray(v.P)) return [];
    return v.P.filter((m) => Array.isArray(m) && typeof m[0] === "string" && Array.isArray(m[1]));
  }
  if (typeof v.pg === "string" && v.pg) return [[v.pg, [0]]];
  return [];
}

function versionPageIds(v) {
  const out = [];
  const seen = new Set();
  for (const [pid] of versionEntries(v)) {
    if (!seen.has(pid)) {
      seen.add(pid);
      out.push(pid);
    }
  }
  return out;
}

function buildContext(data, pools, opts = {}) {
  const pages = Array.isArray(data?.pages) ? data.pages : [];
  const pieces = Array.isArray(data?.pieces) ? data.pieces : [];
  const notebookPages = pages.filter((p) => p && typeof p.id === "string" && !p.xv);
  // Notebook order covers notebook pages only, as in the reader (site/index.html
  // keeps supplemental `xv` scans out of page order). Supplemental pages are
  // still known here, so pieces on them stay public and readable.
  const pageOrder = new Map(notebookPages.map((p, i) => [p.id, i]));
  const pagesById = new Map(pages.filter((p) => p && typeof p.id === "string").map((p) => [p.id, p]));
  const knownPageIds = new Set(pages.filter((p) => p && typeof p.id === "string").map((p) => p.id));
  const knownPieceIds = new Set(pieces.filter((p) => p && typeof p.id === "string").map((p) => p.id));

  const releasedSet = parseReleasedSet(opts.released !== undefined ? opts.released : data?.released);
  const hasExplicitRelease = releasedSet !== null || pieces.some((pc) => typeof pc?.released === "boolean");

  const flaggedPages = new Set();
  const flaggedPieces = new Set();
  for (const p of pages) {
    if (!p || typeof p.id !== "string") continue;
    if (p.flagged === true || (Array.isArray(p.flags) && p.flags.length > 0)) flaggedPages.add(p.id);
  }
  for (const pc of pieces) {
    if (!pc || typeof pc.id !== "string") continue;
    if (pc.flagged === true || (Array.isArray(pc.flags) && pc.flags.length > 0)) flaggedPieces.add(pc.id);
  }
  collectFlags(data?.flagged, flaggedPages, flaggedPieces, knownPageIds, knownPieceIds);
  collectFlags(opts.flagged, flaggedPages, flaggedPieces, knownPageIds, knownPieceIds);

  return {
    pages,
    pieces,
    notebookPages,
    pageOrder,
    pagesById,
    releasedSet,
    hasExplicitRelease,
    flaggedPages,
    flaggedPieces,
    pools,
  };
}

/** True only when `piece` is released, unflagged, and its source references (if any) are valid. */
export function isPieceReleased(piece, ctx) {
  const top = topVersion(piece);
  if (!top) return false;
  const { v } = top;

  if (piece.released === false) return false;
  if (typeof piece.status === "string" && UNRELEASED_STATUSES.has(piece.status.toLowerCase())) return false;
  if (ctx.flaggedPieces.has(piece.id)) return false;
  if (isPoolWithheld(ctx.pools, piece.id)) return false;
  if (ctx.releasedSet !== null) {
    if (!ctx.releasedSet.has(piece.id)) return false;
  } else if (ctx.hasExplicitRelease && piece.released !== true) {
    return false;
  }

  const refs = versionEntries(v);
  // Typeset/photo versions get derived reader pages in prepData(), after this
  // public filter runs. They are valid public content without notebook refs.
  if (refs.length === 0) return ["typeset", "photo"].includes(v.render) && Array.isArray(v.lines);
  const [firstPageId, firstBlocks] = refs[0];
  if (!Array.isArray(firstBlocks) || firstBlocks.length === 0) return false;
  const firstBlock = firstBlocks[0];
  const firstPage = ctx.pagesById.get(firstPageId);
  if (!firstPage || firstPage.sourceStatus === "staged-untranscribed") return false;
  const blocks = Array.isArray(firstPage.B) ? firstPage.B : [];
  if (!Number.isInteger(firstBlock) || firstBlock < 0 || firstBlock >= blocks.length) return false;

  for (const [pid, blkIdxs] of refs) {
    if (ctx.flaggedPages.has(pid)) return false;
    const pg = ctx.pagesById.get(pid);
    if (!pg || pg.sourceStatus === "staged-untranscribed") return false;
    const pgBlocks = Array.isArray(pg.B) ? pg.B : [];
    if (!blkIdxs.length || blkIdxs.some((bi) => !Number.isInteger(bi) || bi < 0 || bi >= pgBlocks.length)) {
      return false;
    }
  }
  return true;
}

function versionCleanForAllowedPages(v, ctx) {
  if (!v || typeof v !== "object" || typeof v.id !== "string") return false;
  const refs = versionEntries(v);
  if (!refs.length) return ["typeset", "photo"].includes(v.render) && Array.isArray(v.lines);
  for (const [pid, blkIdxs] of refs) {
    if (ctx.flaggedPages.has(pid)) return false;
    const pg = ctx.pagesById.get(pid);
    if (!pg || pg.sourceStatus === "staged-untranscribed") return false;
    const pgBlocks = Array.isArray(pg.B) ? pg.B : [];
    if (!blkIdxs.length || blkIdxs.some((bi) => !Number.isInteger(bi) || bi < 0 || bi >= pgBlocks.length)) {
      return false;
    }
  }
  return true;
}

/**
 * Compute the deterministic notebook-order sequence of released pieces.
 *
 * Returns:
 *   entries: sorted [{pieceId, versionId, pageId, block, pages, pageIndex, hash}]
 *   byPieceId: Map<pieceId, {entry, index}>
 *   byPageId: Map<pageId, entry[]>
 *   allowedPieceIds, allowedPageIds, excludedPieceIds, excludedPageIds, flaggedPages
 *   hasRestrictions: boolean
 */
export function buildReleasedOrder(data, pools = null, opts = {}) {
  const ctx = buildContext(data, pools, opts);
  const entries = [];
  const allowedPieceIds = new Set();
  const excludedPieceIds = new Set();

  for (const pc of ctx.pieces) {
    if (!pc || typeof pc.id !== "string") continue;
    if (!isPieceReleased(pc, ctx)) {
      excludedPieceIds.add(pc.id);
      continue;
    }
    const { v } = topVersion(pc);
    allowedPieceIds.add(pc.id);
    const refs = versionEntries(v);
    // Public content without a notebook-navigation position: typeset/photo
    // versions (no page refs) and pieces that open on a supplemental page.
    if (!refs.length || !ctx.pageOrder.has(refs[0][0])) continue;
    const [pageId, blkIdxs] = refs[0];
    const block = blkIdxs[0];
    const pages = versionPageIds(v);
    entries.push({
      pieceId: pc.id,
      versionId: v.id,
      pageId,
      block,
      pages,
      pageIndex: ctx.pageOrder.get(pageId),
      hash: pieceHash(pc.id, v.id),
    });
  }

  entries.sort((a, b) => {
    if (a.pageIndex !== b.pageIndex) return a.pageIndex - b.pageIndex;
    if (a.block !== b.block) return a.block - b.block;
    return a.pieceId < b.pieceId ? -1 : a.pieceId > b.pieceId ? 1 : 0;
  });

  const allowedPageIds = new Set();
  for (const pc of ctx.pieces) {
    if (!pc || !allowedPieceIds.has(pc.id)) continue;
    for (const v of pc.V || []) {
      if (!versionCleanForAllowedPages(v, ctx)) continue;
      for (const pid of versionPageIds(v)) allowedPageIds.add(pid);
    }
  }

  const excludedPageIds = new Set();
  for (const p of ctx.pages) {
    if (p && typeof p.id === "string" && !allowedPageIds.has(p.id)) {
      excludedPageIds.add(p.id);
    }
  }

  const byPieceId = new Map();
  const byPageId = new Map();
  entries.forEach((entry, index) => {
    byPieceId.set(entry.pieceId, { entry, index });
    for (const pid of entry.pages) {
      if (!byPageId.has(pid)) byPageId.set(pid, []);
      byPageId.get(pid).push(entry);
    }
  });

  const hasRestrictions =
    excludedPieceIds.size > 0 ||
    ctx.flaggedPages.size > 0 ||
    ctx.releasedSet !== null ||
    ctx.hasExplicitRelease;

  return {
    entries,
    byPieceId,
    byPageId,
    allowedPieceIds,
    allowedPageIds,
    excludedPieceIds,
    excludedPageIds,
    flaggedPages: ctx.flaggedPages,
    hasRestrictions,
  };
}

/**
 * Filter reader data to released, unflagged, non-withheld pieces and pages.
 * When no restrictions apply (unrestricted archive data), returns `data` unchanged.
 */
export function filterPublicData(data, pools = null, opts = {}) {
  const order = buildReleasedOrder(data, pools, opts);
  if (!order.hasRestrictions) {
    return { data, order };
  }

  const ctx = buildContext(data, pools, opts);
  const filtered = JSON.parse(JSON.stringify(data));
  delete filtered.flagged;
  delete filtered.released;

  const keptPieces = [];
  const owner = new Map();

  for (const pc of filtered.pieces || []) {
    if (!pc || !order.allowedPieceIds.has(pc.id)) continue;
    const origTop = Number.isInteger(pc.top) && pc.top >= 0 && pc.top < (pc.V || []).length ? pc.top : 0;
    const oldToNew = new Map();
    const keptV = [];

    (pc.V || []).forEach((v, oldIdx) => {
      if (!versionCleanForAllowedPages(v, ctx)) return;
      oldToNew.set(oldIdx, keptV.length);
      keptV.push(v);
    });
    if (!keptV.length) continue;

    const origSt = Array.isArray(pc.st) ? pc.st : keptV.map((_, i) => i);
    let st = origSt.filter((i) => oldToNew.has(i)).map((i) => oldToNew.get(i));
    if (!st.length) st = keptV.map((_, i) => i);
    const top = oldToNew.has(origTop) ? oldToNew.get(origTop) : st[0];

    const npi = keptPieces.length;
    const projected = { ...pc, V: keptV, st, top };
    keptPieces.push(projected);

    keptV.forEach((v, newIdx) => {
      const rank = st.indexOf(newIdx);
      for (const [pg, blocks] of versionEntries(v)) {
        for (const bi of blocks) {
          owner.set(`${pg}:${bi}`, { pieceIndex: npi, versionIndex: newIdx, rank: rank >= 0 ? rank : newIdx });
        }
      }
    });
  }

  const keptPages = [];
  for (const p of filtered.pages || []) {
    if (!p || !order.allowedPageIds.has(p.id)) continue;
    const blocks = Array.isArray(p.B) ? p.B : [];
    for (let bi = 0; bi < blocks.length; bi++) {
      const b = blocks[bi];
      const own = owner.get(`${p.id}:${bi}`);
      if (!own) {
        b.L = [];
        delete b.g;
        delete b.v;
        delete b.u;
        delete b.lineIds;
        delete b.transcriptionStatus;
        delete b.sourceAnchor;
        continue;
      }
      if (Array.isArray(b.g)) {
        b.g = [own.pieceIndex, own.rank, ...b.g.slice(2)];
      }
      if ("v" in b) {
        b.v = own.versionIndex;
      }
    }
    if (Array.isArray(p.x)) {
      p.x = p.x.filter((e) => Array.isArray(e) && owner.has(`${p.id}:${e[0]}`));
    }
    keptPages.push(p);
  }

  filtered.pieces = keptPieces;
  filtered.pages = keptPages;
  filtered.groups = (filtered.groups || [])
    .map((g) => (Array.isArray(g) ? g.filter((id) => order.allowedPageIds.has(id)) : []))
    .filter((g) => g.length > 0);

  if (filtered.sourceBindings && typeof filtered.sourceBindings === "object") {
    const nextBindings = {};
    for (const [key, val] of Object.entries(filtered.sourceBindings)) {
      const pieceId = key.split("/")[0];
      if (order.allowedPieceIds.has(pieceId)) nextBindings[key] = val;
    }
    filtered.sourceBindings = nextBindings;
  }

  return { data: filtered, order };
}

/** Pure navigator over a computed released-piece order. Stops at both ends without wrapping. */
export function createPieceNavigator(order) {
  const entries = (order?.entries || []).slice();
  const byPieceId = order?.byPieceId || new Map();
  const byPageId = order?.byPageId || new Map();
  const allowedPieceIds = order?.allowedPieceIds || new Set();
  const allowedPageIds = order?.allowedPageIds || new Set();
  const excludedPieceIds = order?.excludedPieceIds || new Set();
  const excludedPageIds = order?.excludedPageIds || new Set();
  const hasRestrictions = !!order?.hasRestrictions;

  function indexOf({ pieceId = null, pageId = null } = {}) {
    if (pieceId && byPieceId.has(pieceId)) {
      return byPieceId.get(pieceId).index;
    }
    if (pageId && byPageId.has(pageId)) {
      const list = byPageId.get(pageId);
      if (list && list.length && byPieceId.has(list[0].pieceId)) {
        return byPieceId.get(list[0].pieceId).index;
      }
    }
    return -1;
  }

  function current(state) {
    const i = indexOf(state);
    return i >= 0 ? entries[i] : null;
  }

  function adjacent(state, delta) {
    const d = delta > 0 ? 1 : delta < 0 ? -1 : 0;
    if (!d) return null;
    const i = indexOf(state);
    if (i < 0) return null;
    const j = i + d;
    if (j < 0 || j >= entries.length) return null;
    return entries[j];
  }

  return {
    entries,
    hasRestrictions,
    count: () => entries.length,
    first: () => entries[0] || null,
    last: () => (entries.length ? entries[entries.length - 1] : null),
    indexOf,
    current,
    adjacent,
    prev: (state) => adjacent(state, -1),
    next: (state) => adjacent(state, 1),
    canPrev: (state) => !!adjacent(state, -1),
    canNext: (state) => !!adjacent(state, 1),
    isReachablePiece: (pieceId) => allowedPieceIds.has(pieceId),
    isReachablePage: (pageId) => allowedPageIds.has(pageId),
    isExcludedPiece: (pieceId) => excludedPieceIds.has(pieceId),
    isExcludedPage: (pageId) => excludedPageIds.has(pageId),
    addressOf: (entry) => (entry ? entry.hash : null),
  };
}
