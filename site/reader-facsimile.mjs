/** Facsimile view (journal-handwritten-web #251).
 *
 * For a notebook page with a facsimile package, one dialog moves between three panels:
 * the scan, the typeset reading (only where an edition exists) and the catalogue card.
 * The card is rendered as text (a definition list per domain), never as an image, so it
 * can be searched, selected, copied and read by a screen reader.
 *
 * Data: site/data/cards.json, written by tools/build_edition.py --write. Nothing here adds
 * text of its own beyond the plain panel labels; every value comes from that file or from
 * the edition page it names. Docs: docs/integration/reader-facsimile.md.
 */

export const PANELS = ["scan", "reading", "card"];

/* Zoom on the scan (issue #315). The scan opens fitted to the panel width (never wider than its
 * pixel size). Pinch, double-tap, ctrl+wheel and the + - 0 keys enlarge it up to true size, one scan
 * pixel per CSS pixel, and never past it. These pure functions hold the arithmetic; attachZoom
 * below wires them to the panel. */
export const DOUBLE_TAP_MS = 300;
export const DOUBLE_TAP_PX = 30;
export const KEY_STEP = 1.5;

/** The largest zoom for a scan `naturalWidth` px wide shown `fitWidth` CSS px wide: true size, never below 1. */
export function maxZoom(naturalWidth, fitWidth) {
  if (!(naturalWidth > 0) || !(fitWidth > 0)) return 1;
  return Math.max(1, naturalWidth / fitWidth);
}

/** A zoom held between 1 (fitted) and `max` (true size); anything not a finite number is 1. */
export function clampZoom(scale, max) {
  const top = max >= 1 ? max : 1;
  if (!Number.isFinite(scale)) return 1;
  return Math.min(Math.max(scale, 1), top);
}

/** The zoom while pinching: the zoom at the start scaled by how far the fingers have spread. */
export function pinchZoom(start, startDistance, distance, max) {
  if (!(startDistance > 0) || !(distance >= 0)) return clampZoom(start, max);
  return clampZoom(start * distance / startDistance, max);
}

/** Two taps {t, x, y} make a double tap when the second comes within DOUBLE_TAP_MS and DOUBLE_TAP_PX. */
export function isDoubleTap(first, second) {
  if (!first || !second) return false;
  const dt = second.t - first.t;
  return dt >= 0 && dt <= DOUBLE_TAP_MS && Math.hypot(second.x - first.x, second.y - first.y) <= DOUBLE_TAP_PX;
}

/** A double tap toggles: enlarged goes back to fitted, fitted goes to true size. */
export function doubleTapZoom(current, max) {
  return current > 1 + 1e-6 ? 1 : clampZoom(max, max);
}
const PAGE_ID = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;
const SAFE_SRC = /^(img\/i\/|edition\/)[A-Za-z0-9_.-]+\.(jpg|html)$/;
const object = v => v !== null && typeof v === "object" && !Array.isArray(v);
const str = v => typeof v === "string";

/** A checked copy of one page entry, or null when anything is malformed. */
export function validEntry(entry) {
  if (!object(entry) || !str(entry.id) || !str(entry.alt)) return null;
  const s = entry.scan;
  if (!object(s) || !str(s.src) || !SAFE_SRC.test(s.src) || !s.src.endsWith(".jpg")) return null;
  if (!Number.isInteger(s.width) || !Number.isInteger(s.height) || s.width < 1 || s.height < 1) return null;
  if (!Array.isArray(entry.editions) || !Array.isArray(entry.card) || !entry.card.length) return null;
  const editions = [];
  for (const e of entry.editions) {
    if (!object(e) || !str(e.piece) || !str(e.href) || !SAFE_SRC.test(e.href) || !e.href.endsWith(".html")) return null;
    editions.push({piece: e.piece, href: e.href});
  }
  const card = [];
  for (const d of entry.card) {
    if (!object(d) || !str(d.domain) || !Array.isArray(d.rows)) return null;
    const rows = [];
    for (const r of d.rows) {
      if (!Array.isArray(r) || r.length !== 2 || !str(r[0]) || !str(r[1])) return null;
      rows.push([r[0], r[1]]);
    }
    card.push({domain: d.domain, rows});
  }
  return {id: entry.id, alt: entry.alt, scan: {src: s.src, width: s.width, height: s.height}, editions, card};
}

/** {page id: entry} from the parsed cards.json; malformed entries are dropped, never repaired. */
export function readIndex(doc) {
  const out = {};
  if (!object(doc) || !object(doc.pages)) return out;
  for (const [pid, entry] of Object.entries(doc.pages)) {
    if (!PAGE_ID.test(pid)) continue;
    const e = validEntry(entry);
    if (e) out[pid] = e;
  }
  return out;
}

export async function loadIndex(fetchImpl = fetch, url = "data/cards.json") {
  const r = await fetchImpl(url, {cache: "no-cache"});
  if (!r.ok) throw new Error("cards.json " + r.status);
  return readIndex(await r.json());
}

/** The panels a page offers, in order: reading only where an edition exists. */
export function panelsFor(entry) {
  return PANELS.filter(p => p !== "reading" || entry.editions.length > 0);
}

/** The card as text, the same `key  value` lines the caption and the edition page print. */
export function cardText(entry) {
  return entry.card.map(d => d.rows.map(([k, v]) => k + "  " + v).join("\n")).join("\n\n");
}

/** The card as a DOM tree: one section per domain, one dt/dd pair per field. */
export function renderCard(doc, entry) {
  const wrap = doc.createElement("div");
  wrap.className = "fx-card";
  for (const d of entry.card) {
    const sec = doc.createElement("section");
    sec.className = "fx-domain";
    sec.setAttribute("aria-label", d.domain);
    const dl = doc.createElement("dl");
    for (const [k, v] of d.rows) {
      const row = doc.createElement("div");
      const dt = doc.createElement("dt"), dd = doc.createElement("dd");
      dt.textContent = k; dd.textContent = v;
      row.append(dt, dd); dl.append(row);
    }
    sec.append(dl); wrap.append(sec);
  }
  return wrap;
}

/** Copy an edition's text into this document keeping only stanza and line divs, struck and
 * inserted words, and text. Everything else (attributes, other elements) is dropped. */
export function importReading(doc, editionHTML) {
  const parsed = new DOMParser().parseFromString(editionHTML, "text/html");
  const art = parsed.querySelector("article.text");
  if (!art) return null;
  const copy = node => {
    if (node.nodeType === 3) return doc.createTextNode(node.nodeValue);
    if (node.nodeType !== 1) return null;
    const tag = node.tagName.toLowerCase();
    let el;
    if (tag === "div" && (node.classList.contains("stanza") || node.classList.contains("line"))) {
      el = doc.createElement("div"); el.className = node.classList.contains("stanza") ? "stanza" : "line";
    } else if (tag === "del" || tag === "ins") el = doc.createElement(tag);
    else return doc.createTextNode(node.textContent);
    for (const c of node.childNodes) { const n = copy(c); if (n) el.append(n); }
    return el;
  };
  const out = doc.createElement("div");
  out.className = "fx-text";
  for (const c of art.children) { const n = copy(c); if (n && n.nodeType === 1) out.append(n); }
  return out;
}

const CSS = `
.fx-dialog{position:fixed;inset:0;width:100vw;max-width:none;height:100dvh;max-height:none;margin:0;box-sizing:border-box;padding:0;border:0;background:var(--sheet,#f7f4ec);color:var(--ink,#2b2a27);display:flex;flex-direction:column;font:14px -apple-system,BlinkMacSystemFont,sans-serif}
.fx-dialog:not([open]){display:none}
.fx-dialog::backdrop{background:var(--desk,#e6e0d2)}
.fx-bar{display:flex;align-items:center;gap:8px;padding:max(8px,env(safe-area-inset-top,0px)) max(12px,env(safe-area-inset-right,0px)) 8px max(12px,env(safe-area-inset-left,0px));border-bottom:1px solid var(--rule,#e2dac8);flex-wrap:wrap}
.fx-id{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--ink-2,#7a7262);margin:0 auto 0 0;font-size:13px;font-weight:400}
.fx-tabs{display:flex;gap:4px}
.fx-dialog button{font:inherit;min-height:44px;min-width:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--rule,#e2dac8);background:transparent;color:inherit;cursor:pointer}
.fx-dialog [role=tab][aria-selected=true]{background:var(--ink,#2b2a27);color:var(--sheet,#f7f4ec);border-color:var(--ink,#2b2a27)}
.fx-dialog button:focus-visible,.fx-dialog a:focus-visible,.fx-panel:focus-visible{outline:2px solid var(--ink-ins,#3d5a94);outline-offset:2px}
.fx-panel{flex:1;overflow:auto;padding:16px max(16px,env(safe-area-inset-right,0px)) max(16px,env(safe-area-inset-bottom,0px)) max(16px,env(safe-area-inset-left,0px));-webkit-overflow-scrolling:touch;overscroll-behavior:contain}
#fx-panel-scan{touch-action:pan-x pan-y}
.fx-panel[hidden]{display:none}
.fx-scan{display:block;max-width:100%;height:auto;margin:0 auto;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
.fx-zoomed .fx-scan{max-width:none}
.fx-scan.scan-err{position:absolute;opacity:0;pointer-events:none}
.fx-scan-frame{width:min(100%,var(--fx-w,100%));aspect-ratio:var(--fx-ar);margin:0 auto;background:var(--sheet,#f7f4ec);box-shadow:inset 0 0 0 1px var(--rule,#e2dac8),0 1px 2px var(--sh-1,rgba(60,48,30,.12)),0 14px 34px -14px var(--sh-2,rgba(60,48,30,.28))}
.fx-text{margin:0 auto;width:fit-content;max-width:34em;font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-size:clamp(17px,2.4vw,20px);line-height:1.5}
.fx-text .stanza{margin:0 0 1.5em}
.fx-text .line{white-space:pre-wrap;padding-left:2em;text-indent:-2em;overflow-wrap:anywhere}
.fx-text ins{text-decoration:none;vertical-align:.35em;font-size:.82em}
.fx-reading-piece{margin:0 auto 2em;max-width:34em}
.fx-reading-piece+.fx-reading-piece{border-top:1px solid var(--rule,#e2dac8);padding-top:2em}
.fx-more{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;color:var(--ink-2,#7a7262);margin-top:2em}
.fx-more a{color:inherit}
.fx-card{background:#0e0e0e;color:#f0f0f0;max-width:44em;margin:0 auto;padding:20px;border-radius:4px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:14px;line-height:1.6}
.fx-domain+.fx-domain{margin-top:1.2em}
.fx-card dl{margin:0}
.fx-card dl>div{display:grid;grid-template-columns:minmax(8em,max-content) 1fr;gap:0 1.5em}
.fx-card dt{color:#b8b8b8}
.fx-card dd{margin:0;overflow-wrap:anywhere}
@media (max-width:520px){.fx-card dl>div{grid-template-columns:1fr}.fx-card dd{padding-left:1em;margin-bottom:.3em}.fx-dialog button{padding:8px 10px}}
@media print{.fx-bar{display:none}}
`;

function ensureStyle(doc) {
  if (doc.getElementById("fx-style")) return;
  const st = doc.createElement("style"); st.id = "fx-style"; st.textContent = CSS;
  doc.head.append(st);
}

/** Wire zoom to the scan panel. Returns {scale(), max(), set(scale, x, y), destroy()}; x and y are
 * the viewport point that stays under the finger (default: the panel's centre). */
export function attachZoom(doc, panel, img, scan) {
  const win = doc.defaultView;
  const abort = new AbortController();
  const on = (target, type, fn, opts = {}) => target.addEventListener(type, fn, {...opts, signal: abort.signal});
  let scale = 1;

  // The fitted width: the panel's content box, never wider than the scan's own pixels.
  function fitWidth() {
    const cs = win.getComputedStyle(panel);
    const avail = panel.clientWidth - parseFloat(cs.paddingLeft || "0") - parseFloat(cs.paddingRight || "0");
    return Math.max(1, Math.min(scan.width, avail));
  }
  const max = () => maxZoom(scan.width, fitWidth());
  function centre() { const r = panel.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }

  function set(next, x, y) {
    if (x === undefined || y === undefined) [x, y] = centre();
    const fit = fitWidth();
    next = clampZoom(next, maxZoom(scan.width, fit));
    const before = img.getBoundingClientRect();
    const fx = before.width ? (x - before.left) / before.width : 0.5;
    const fy = before.height ? (y - before.top) / before.height : 0.5;
    scale = next;
    if (scale > 1 + 1e-6) {
      panel.classList.add("fx-zoomed");
      img.style.width = (fit * scale).toFixed(2) + "px";
    } else {
      scale = 1;
      panel.classList.remove("fx-zoomed");
      img.style.width = "";
    }
    img.dataset.zoom = String(Math.round(scale * 1000) / 1000);
    const after = img.getBoundingClientRect();
    panel.scrollLeft += after.left + fx * after.width - x;
    panel.scrollTop += after.top + fy * after.height - y;
    return scale;
  }

  // Pinch: two fingers on the scan. The panel allows only panning (touch-action), so the page
  // itself is never zoomed; while two fingers are down their movement is the pinch, not a scroll.
  let pinch = null, tap = null, lastTap = null, touchZoomAt = -1e9;
  const dist = ts => Math.hypot(ts[0].clientX - ts[1].clientX, ts[0].clientY - ts[1].clientY);
  const mid = ts => [(ts[0].clientX + ts[1].clientX) / 2, (ts[0].clientY + ts[1].clientY) / 2];
  on(panel, "touchstart", e => {
    if (e.touches.length >= 2) {
      tap = null; lastTap = null;
      pinch = {d: dist(e.touches), s: scale};
      if (e.cancelable) e.preventDefault();
    } else if (e.touches.length === 1) {
      const t = e.touches[0];
      tap = {t: e.timeStamp, x: t.clientX, y: t.clientY, moved: false};
    }
  }, {passive: false});
  on(panel, "touchmove", e => {
    if (pinch && e.touches.length >= 2) {
      if (e.cancelable) e.preventDefault();
      const [x, y] = mid(e.touches);
      set(pinchZoom(pinch.s, pinch.d, dist(e.touches), max()), x, y);
    } else if (tap && e.touches.length === 1) {
      const t = e.touches[0];
      if (Math.hypot(t.clientX - tap.x, t.clientY - tap.y) > 10) tap.moved = true;
    }
  }, {passive: false});
  const touchEnd = e => {
    if (pinch) { if (e.touches.length < 2) pinch = null; tap = null; return; }
    if (e.type !== "touchend" || !tap || tap.moved || e.touches.length || e.timeStamp - tap.t > DOUBLE_TAP_MS) { tap = null; return; }
    const now = {t: e.timeStamp, x: tap.x, y: tap.y};
    tap = null;
    if (isDoubleTap(lastTap, now)) {
      lastTap = null; touchZoomAt = e.timeStamp;
      if (e.cancelable) e.preventDefault();
      set(doubleTapZoom(scale, max()), now.x, now.y);
    } else lastTap = now;
  };
  on(panel, "touchend", touchEnd, {passive: false});
  on(panel, "touchcancel", touchEnd, {passive: false});
  // Mouse: double click; a touch double tap that already zoomed is not counted twice.
  on(img, "dblclick", e => {
    if (e.timeStamp - touchZoomAt < 600) return;
    e.preventDefault();
    set(doubleTapZoom(scale, max()), e.clientX, e.clientY);
  });
  // Trackpad pinch arrives as ctrl+wheel.
  on(panel, "wheel", e => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    set(scale * Math.exp(-e.deltaY * 0.01), e.clientX, e.clientY);
  }, {passive: false});
  on(panel, "keydown", e => {
    if (e.altKey || e.metaKey || e.ctrlKey) return;
    let next = null;
    if (e.key === "+" || e.key === "=") next = scale * KEY_STEP;
    else if (e.key === "-" || e.key === "_") next = scale / KEY_STEP;
    else if (e.key === "0") next = 1;
    if (next === null) return;
    e.preventDefault();
    set(next);
  });
  // A rotation or resize changes the fitted width: keep the zoom, held to the new true-size limit.
  on(win, "resize", () => { if (scale > 1) set(scale); });
  img.dataset.zoom = "1";
  return {scale: () => scale, max, set, destroy: () => abort.abort()};
}

/**
 * Open the facsimile view for one page.
 * options: {doc, pageId, entry, panel?, fetchImpl?, onChange?(panel), onClose?()}
 * Returns {close(), select(panel), state()}.
 */
export function openFacsimile(options) {
  const doc = options.doc || document;
  const entry = validEntry(options.entry);
  if (!entry) throw new Error("No facsimile package for this page.");
  const fetchImpl = options.fetchImpl || fetch;
  const panels = panelsFor(entry);
  let current = panels.includes(options.panel) ? options.panel : "scan";
  let closed = false;
  ensureStyle(doc);

  const origin = doc.activeElement;
  const dialog = doc.createElement("dialog");
  dialog.className = "fx-dialog"; dialog.id = "fx-dialog";
  dialog.setAttribute("aria-labelledby", "fx-id");
  const bar = doc.createElement("div"); bar.className = "fx-bar";
  const title = doc.createElement("h2"); title.className = "fx-id"; title.id = "fx-id"; title.textContent = entry.id;
  const tabs = doc.createElement("div"); tabs.className = "fx-tabs";
  tabs.setAttribute("role", "tablist"); tabs.setAttribute("aria-label", "facsimile");
  const closeBtn = doc.createElement("button"); closeBtn.type = "button"; closeBtn.className = "fx-close"; closeBtn.textContent = "close";
  bar.append(title, tabs, closeBtn);
  dialog.append(bar);

  const tabEls = {}, panelEls = {};
  for (const p of panels) {
    const t = doc.createElement("button");
    t.type = "button"; t.id = "fx-tab-" + p; t.textContent = p;
    t.setAttribute("role", "tab"); t.setAttribute("aria-controls", "fx-panel-" + p);
    t.dataset.panel = p;
    tabs.append(t); tabEls[p] = t;
    const el = doc.createElement("div");
    el.className = "fx-panel"; el.id = "fx-panel-" + p;
    el.setAttribute("role", "tabpanel"); el.setAttribute("aria-labelledby", t.id); el.tabIndex = 0;
    dialog.append(el); panelEls[p] = el;
  }

  // scan
  const img = doc.createElement("img");
  img.className = "fx-scan"; img.src = entry.scan.src; img.alt = entry.alt;
  img.width = entry.scan.width; img.height = entry.scan.height; img.decoding = "async";
  img.addEventListener("error", () => {
    img.classList.add("scan-err");
    panelEls.scan.classList.add("fx-scan-err");
    if (!panelEls.scan.querySelector(".fx-scan-frame")) {
      const frame = doc.createElement("div");
      frame.className = "fx-scan-frame";
      frame.setAttribute("aria-hidden", "true");
      frame.style.setProperty("--fx-w", entry.scan.width + "px");
      frame.style.setProperty("--fx-ar", `${entry.scan.width}/${entry.scan.height}`);
      panelEls.scan.append(frame);
    }
  }, {once: true});
  panelEls.scan.append(img);
  const zoom = attachZoom(doc, panelEls.scan, img, entry.scan);

  // card: text, never an image
  panelEls.card.append(renderCard(doc, entry));

  // reading: fetched on first view
  let readingLoaded = false;
  async function loadReading() {
    if (readingLoaded || !panelEls.reading) return;
    readingLoaded = true;
    const host = panelEls.reading;
    host.setAttribute("aria-busy", "true");
    for (const ed of entry.editions) {
      const block = doc.createElement("article");
      block.className = "fx-reading-piece"; block.setAttribute("aria-label", ed.piece);
      try {
        const r = await fetchImpl(ed.href, {cache: "no-cache"});
        if (!r.ok) throw new Error(String(r.status));
        const text = importReading(doc, await r.text());
        if (!text) throw new Error("no text");
        block.append(text);
      } catch (e) {
        console.warn("edition unavailable:", ed.href, e.message);
      }
      const more = doc.createElement("p"); more.className = "fx-more";
      const a = doc.createElement("a"); a.href = ed.href; a.textContent = "edition";
      more.append(a); block.append(more);
      if (closed) return;
      host.append(block);
    }
    host.removeAttribute("aria-busy");
  }

  function select(p, focusTab) {
    if (!panels.includes(p)) return;
    current = p;
    for (const q of panels) {
      const on = q === p;
      tabEls[q].setAttribute("aria-selected", on ? "true" : "false");
      tabEls[q].tabIndex = on ? 0 : -1;
      panelEls[q].hidden = !on;
    }
    if (p === "reading") loadReading();
    if (focusTab) tabEls[p].focus();
    options.onChange?.(p);
  }

  tabs.addEventListener("click", e => {
    const t = e.target.closest?.("[role=tab]");
    if (t) select(t.dataset.panel, true);
  });
  tabs.addEventListener("keydown", e => {
    const i = panels.indexOf(current);
    let n = null;
    if (e.key === "ArrowRight" || e.key === "ArrowDown") n = panels[(i + 1) % panels.length];
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") n = panels[(i - 1 + panels.length) % panels.length];
    else if (e.key === "Home") n = panels[0];
    else if (e.key === "End") n = panels[panels.length - 1];
    if (n) { e.preventDefault(); select(n, true); }
  });
  // The reader's own shortcuts (page turns, search) must not act behind the dialog.
  dialog.addEventListener("keydown", e => e.stopPropagation());
  dialog.addEventListener("cancel", e => { e.preventDefault(); close(); });
  closeBtn.addEventListener("click", () => close());

  function close() {
    if (closed) return;
    closed = true;
    zoom.destroy();
    try { dialog.close(); } catch (_) {}
    dialog.remove();
    options.onClose?.();
    if (origin && origin !== doc.body && origin.isConnected) origin.focus?.({preventScroll: true});
  }

  doc.body.append(dialog);
  select(current, false);
  if (dialog.showModal) dialog.showModal(); else dialog.setAttribute("open", "");
  tabEls[current].focus();
  return {close, select: p => select(p, true), state: () => ({open: !closed, panel: current, panels: [...panels], id: entry.id,
    zoom: Math.round(zoom.scale() * 1000) / 1000, zoomMax: Math.round(zoom.max() * 1000) / 1000})};
}
