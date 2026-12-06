// Accessibility audit run inside a page (reader or Studio) by tests/a11y.test.mjs over the Chrome DevTools
// Protocol. No network: the caller serves the files locally. `pageAudit` is serialised with
// Function.prototype.toString and evaluated in the page, so it must not close over anything in this module.
//
// What it reports (each entry names the element by a short CSS path):
//   unnamed     visible interactive element with no accessible name
//   tabindex    positive tabindex (breaks the document focus order)
//   img-alt     visible <img> without an alt attribute
//   contrast    visible text below WCAG AA contrast (4.5:1, or 3:1 for large text)
//   overflow    the page scrolls sideways at the current width
//   motion      with prefers-reduced-motion: reduce, an animation or transition longer than 0.1 s is still set
//   no-label    form field (input/select/textarea) with no label, aria-label or aria-labelledby
// Focus visibility is checked separately (focusVisibleAudit), because it needs real key presses.

// Numeric WCAG 2.2 checks for the reader's opened menu (JHW #588). This deliberately returns both
// measurements and failures: the browser suite can enforce the thresholds while its verification
// receipt records the actual values per element. It is also used against a seeded bad fixture.
export function readerMenuAudit() {
  const root = document.querySelector('#ov') || document.querySelector('[data-reader-menu]');
  if (!root) return {measurements: [], failures: [{kind: 'menu', el: 'menu', value: 'not found'}]};
  const rgba = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const blend = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const lum = c => { const f = x => (x /= 255) <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const bg = el => { let out = [255, 255, 255, 1]; const layers = []; for (let e = el; e; e = e.parentElement) { const c = rgba(getComputedStyle(e).backgroundColor); if (c && c[3]) { layers.push(c); if (c[3] === 1) break; } } for (let i = layers.length - 1; i >= 0; i--) out = blend(layers[i], out); return out; };
  const visible = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden'; };
  const name = el => el.id ? '#' + el.id : el.getAttribute('aria-label') ? `[aria-label="${el.getAttribute('aria-label')}"]` : el.localName + (el.classList.length ? '.' + [...el.classList].join('.') : '');
  const round = n => Math.round(n * 100) / 100;
  const measurements = [], failures = [], textSeen = new Set();
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!n.nodeValue.trim() || !visible(el) || textSeen.has(el)) continue;
    textSeen.add(el);
    const cs = getComputedStyle(el), fg = rgba(cs.color), back = bg(el); if (!fg) continue;
    const value = round(ratio(blend(fg, back), back));
    const px = parseFloat(cs.fontSize), need = px >= 24 || (Number(cs.fontWeight) >= 700 && px >= 18.66) ? 3 : 4.5;
    measurements.push({kind: 'text-contrast', el: name(el), value, need});
    if (value + .005 < need) failures.push({kind: 'text-contrast', el: name(el), value, need});
  }
  const controls = [...root.querySelectorAll('a[href],button,input,select,textarea,[tabindex]:not([tabindex="-1"])')].filter(visible);
  for (const el of controls) {
    const r = el.getBoundingClientRect(), target = round(Math.min(r.width, r.height));
    measurements.push({kind: 'target', el: name(el), value: target, need: 24});
    if (target < 24) failures.push({kind: 'target', el: name(el), value: target, need: 24});
    el.focus();
    const cs = getComputedStyle(el), width = parseFloat(cs.outlineWidth) || 0, color = rgba(cs.outlineColor), value = color ? round(ratio(color, bg(el))) : 0;
    measurements.push({kind: 'focus-ring', el: name(el), value, need: 3, width: round(width)});
    if (cs.outlineStyle === 'none' || width < 1 || value < 3) failures.push({kind: 'focus-ring', el: name(el), value, need: 3, width: round(width)});
  }
  const order = controls.map(name);
  measurements.push({kind: 'focus-order', el: 'menu', value: order});
  if (new Set(order).size !== order.length) failures.push({kind: 'focus-order', el: 'menu', value: order});
  const secs = v => Math.max(0, ...v.split(',').map(x => x.trim().endsWith('ms') ? parseFloat(x) / 1000 : parseFloat(x) || 0));
  for (const el of [root, ...root.querySelectorAll('*')].filter(visible)) {
    const cs = getComputedStyle(el), value = Math.max(cs.animationName === 'none' ? 0 : secs(cs.animationDuration), cs.transitionProperty === 'none' ? 0 : secs(cs.transitionDuration));
    if (value > .1) failures.push({kind: 'reduced-motion', el: name(el), value: round(value), need: .1});
  }
  return {measurements, failures};
}

export function pageAudit(opts = {}) {
  const out = [];
  const where = el => {
    const parts = [];
    for (let e = el; e && e.nodeType === 1 && parts.length < 4; e = e.parentElement) {
      let s = e.localName;
      if (e.id) { parts.unshift(s + '#' + e.id); break; }
      if (e.classList.length) s += '.' + [...e.classList].slice(0, 2).join('.');
      parts.unshift(s);
    }
    return parts.join('>');
  };
  const visible = el => {
    if (!el.isConnected) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse' || Number(cs.opacity) === 0) return false;
    }
    return true;
  };
  const text = el => (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
  const byIds = ids => ids.split(/\s+/).map(id => document.getElementById(id)).filter(Boolean).map(text).join(' ').trim();
  const accName = el => {
    if (el.getAttribute('aria-labelledby')) { const t = byIds(el.getAttribute('aria-labelledby')); if (t) return t; }
    if ((el.getAttribute('aria-label') || '').trim()) return el.getAttribute('aria-label').trim();
    if (el.labels && el.labels.length) { const t = [...el.labels].map(text).join(' ').trim(); if (t) return t; }
    if (el.localName === 'img' || (el.localName === 'input' && el.type === 'image')) return (el.getAttribute('alt') || '').trim();
    if (el.localName === 'input' && ['button', 'submit', 'reset'].includes(el.type)) return (el.value || '').trim();
    const t = text(el); if (t) return t;
    const img = el.querySelector('img[alt]:not([alt=""]),svg[aria-label],[role=img][aria-label]');
    if (img) return (img.getAttribute('alt') || img.getAttribute('aria-label')).trim();
    if ((el.getAttribute('title') || '').trim()) return el.getAttribute('title').trim();
    if (el.localName === 'input' || el.localName === 'textarea') return (el.getAttribute('placeholder') || '').trim();
    return '';
  };
  const interactive = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=switch],[role=slider],[tabindex]:not([tabindex="-1"])';
  for (const el of document.querySelectorAll(interactive)) {
    if (!visible(el) || el.closest('[inert],[aria-hidden=true]')) continue;
    if (!accName(el)) out.push({kind: 'unnamed', el: where(el), html: el.outerHTML.slice(0, 160)});
    if (['input', 'select', 'textarea'].includes(el.localName) && !['button', 'submit', 'reset', 'image'].includes(el.type)) {
      const labelled = (el.labels && el.labels.length) || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.getAttribute('title');
      if (!labelled) out.push({kind: 'no-label', el: where(el), html: el.outerHTML.slice(0, 160)});
    }
  }
  for (const el of document.querySelectorAll('[tabindex]')) if (Number(el.getAttribute('tabindex')) > 0) out.push({kind: 'tabindex', el: where(el)});
  for (const el of document.querySelectorAll('img')) if (visible(el) && !el.hasAttribute('alt')) out.push({kind: 'img-alt', el: where(el), src: (el.getAttribute('src') || '').slice(0, 60)});

  // contrast: text nodes' parent elements, effective background found by walking up (images and gradients are skipped)
  const rgba = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = ([r, g, b]) => { const f = c => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const blend = (top, bottom) => { const a = top[3]; return [0, 1, 2].map(i => top[i] * a + bottom[i] * (1 - a)).concat(1); };
  const background = el => {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') return null;
      const c = rgba(cs.backgroundColor); if (c && c[3] > 0) { layers.push(c); if (c[3] >= 1) break; }
    }
    let bg = [255, 255, 255, 1];
    for (let i = layers.length - 1; i >= 0; i--) bg = blend(layers[i], bg);
    return bg;
  };
  const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!el || seen.has(el) || !n.nodeValue.trim()) continue;
    seen.add(el);
    if (!visible(el) || el.closest('[aria-hidden=true],[inert]') || ['script', 'style', 'noscript', 'option'].includes(el.localName)) continue;
    if (el.closest('button:disabled,input:disabled,select:disabled,textarea:disabled,[aria-disabled=true]')) continue; // WCAG 1.4.3 exempts inactive controls
    const cs = getComputedStyle(el), fg = rgba(cs.color), bg = background(el);
    if (!fg || !bg) continue;
    const a = Number(cs.opacity); const f = blend([fg[0], fg[1], fg[2], fg[3] * (isNaN(a) ? 1 : a)], bg);
    const L1 = lum(f), L2 = lum(bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const px = parseFloat(cs.fontSize), bold = Number(cs.fontWeight) >= 700;
    const need = (px >= 24 || (bold && px >= 18.66)) ? 3 : 4.5;
    if (ratio + 0.005 < need) out.push({kind: 'contrast', el: where(el), ratio: Math.round(ratio * 100) / 100, need, color: cs.color, sample: n.nodeValue.trim().slice(0, 20).replace(/\p{L}/gu, 'x')});
  }
  const se = document.scrollingElement;
  if (se.scrollWidth > innerWidth + 1) out.push({kind: 'overflow', el: 'document', scrollWidth: se.scrollWidth, width: innerWidth});
  if (opts.reducedMotion) {
    const secs = v => Math.max(0, ...v.split(',').map(x => x.trim().endsWith('ms') ? parseFloat(x) / 1000 : parseFloat(x) || 0));
    for (const el of document.querySelectorAll('*')) {
      if (!visible(el)) continue;
      const cs = getComputedStyle(el);
      const anim = cs.animationName !== 'none' && secs(cs.animationDuration) > 0.1;
      const trans = secs(cs.transitionDuration) > 0.1 && cs.transitionProperty !== 'none';
      if (anim || trans) out.push({kind: 'motion', el: where(el), animation: anim ? cs.animationName : '', transition: trans ? cs.transitionProperty + ' ' + cs.transitionDuration : ''});
    }
    if (document.documentElement.style.scrollBehavior === 'smooth' || getComputedStyle(document.documentElement).scrollBehavior === 'smooth') out.push({kind: 'motion', el: 'html', transition: 'scroll-behavior: smooth'});
  }
  return out;
}

// Called in the page after each Tab press: what has focus, and whether it is drawn differently from when it
// had no focus (outline, box-shadow, border or background). `before` is the snapshot taken with focus elsewhere.
export function focusSnapshot() {
  const one = e => { if (!e) return ''; const cs = e.ownerDocument.defaultView.getComputedStyle(e); return [cs.outlineStyle, cs.outlineWidth, cs.outlineColor, cs.boxShadow, cs.borderColor, cs.backgroundColor, cs.textDecorationLine].join('|'); };
  let el = document.activeElement;
  while (el && el.localName === 'iframe' && el.contentDocument && el.contentDocument.activeElement) el = el.contentDocument.activeElement; // same-origin frame: the control inside has focus
  if (!el || el === el.ownerDocument.body) return null;
  const cs = el.ownerDocument.defaultView.getComputedStyle(el), r = el.getBoundingClientRect();
  const where = []; for (let e = el; e && e.nodeType === 1 && where.length < 4; e = e.parentElement) { let s = e.localName; if (e.id) { where.unshift(s + '#' + e.id); break; } if (e.classList.length) s += '.' + [...e.classList].slice(0, 2).join('.'); where.unshift(s); }
  const tag = el.getAttribute('aria-label') || [...el.attributes].filter(a => a.name.startsWith('data-')).map(a => a.name + '=' + a.value).join(',');
  if (!el.__a11yKey) el.__a11yKey = (window.__a11yN = (window.__a11yN || 0) + 1);
  return {key: el.__a11yKey, el: where.join('>') + (tag ? '[' + tag + ']' : ''), visible: r.width > 0 && r.height > 0,
    ring: cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 ? 'outline' : '',
    style: one(el) + '#' + one(el.parentElement)};
}

// The same style string for the focused element with focus removed: blur it, read, focus it again. Visible
// focus means the two differ in the element's outline, shadow, border, background or underline, or the same
// on its immediate wrapper (a :focus-within indicator, as on the reader's search box). Evaluated in the page.
export function unfocusedStyle() {
  let el = document.activeElement;
  while (el && el.localName === 'iframe' && el.contentDocument && el.contentDocument.activeElement) el = el.contentDocument.activeElement; // same-origin frame: the control inside has focus
  const one = e => { if (!e) return ''; const cs = e.ownerDocument.defaultView.getComputedStyle(e); return [cs.outlineStyle, cs.outlineWidth, cs.outlineColor, cs.boxShadow, cs.borderColor, cs.backgroundColor, cs.textDecorationLine].join('|'); };
  el.blur();
  const s = one(el) + '#' + one(el.parentElement);
  el.focus();
  return s;
}

// An in-memory stand-in for the Studio's storage binding (window.claude.use('db'|'user'|'assets'), the same
// shape studio/cf-adapter.js provides), so the Studio can be audited in its editable state with no server.
// Injected before the page's own scripts; nothing is stored outside the page.
export function memoryStudioBinding() {
  if (window.claude) return;
  const store = new Map(), listeners = new Map();
  const coll = name => { if (!store.has(name)) store.set(name, new Map()); return store.get(name); };
  const snap = name => { const docs = [...coll(name)].map(([id, data]) => ({id, exists: true, data: () => structuredClone(data)}));
    return {docs, size: docs.length, empty: !docs.length, forEach: f => docs.forEach(f)}; };
  const notify = name => setTimeout(() => (listeners.get(name) || new Set()).forEach(cb => cb(snap(name))), 0);
  const db = {collection: name => ({id: name,
    doc: id => ({id,
      set: async data => { coll(name).set(id, structuredClone(data)); notify(name); },
      delete: async () => { coll(name).delete(id); notify(name); },
      get: async () => coll(name).has(id) ? {id, exists: true, data: () => structuredClone(coll(name).get(id))} : {id, exists: false, data: () => undefined}}),
    onSnapshot: cb => { if (!listeners.has(name)) listeners.set(name, new Set()); listeners.get(name).add(cb); setTimeout(() => cb(snap(name)), 0);
      return () => listeners.get(name).delete(cb); }})};
  const user = {can: async () => true};
  const assets = {upload: async () => ({id: 'memory-asset'})};
  window.claude = {use: async what => ({db, user, assets})[what] || null};
}
