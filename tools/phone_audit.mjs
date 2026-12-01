// Phone-layout audit run inside the reader by tests/phone/reader-phone.test.mjs over the Chrome DevTools
// Protocol (JHW #315). `phoneAudit` is serialised with Function.prototype.toString and evaluated in the page,
// so it must not close over anything in this module.
//
// opts: {insets: {top, right, bottom, left} in CSS px (the emulated notch / home-bar areas),
//        scope: CSS selector of the region to audit (default: the whole document)}
//
// What it reports (each entry names the element by a short CSS path):
//   hscroll   the page scrolls sideways at the current width
//   inset     a visible control (or the part of it that is not clipped by a scrolling ancestor) lies
//             under a safe-area inset: the notch, the rounded corners or the home bar
//   offscreen a visible control sticks out of the viewport where no scrolling ancestor can bring it back
//   target    a control's tap area is smaller than 44 x 44 CSS px. The tap area is measured by hit
//             testing, not by the box: a point 21.5 px left, right, above and below the control's centre
//             must each land on the control (so an enlarged ::before / ::after hit area counts, and a
//             neighbour drawn on top of the control does not). Inline links inside running text are
//             exempt, as WCAG 2.5.8 exempts them.
// A surface that fills the screen (the constellation canvas: pan and zoom drawing whose edges are cropped by
// design) is not a control and is not checked against the insets or the tap size.
// The caller scrolls nothing; a control scrolled out of its container, or partly under that container's
// own sticky heading, is skipped by the tap-size check at this scroll position. With opts.report the
// result is {findings, measured, total}: the indexes (in document order within the scope) of the controls
// whose tap size was measured, so a caller that scrolls through a container can prove each one was.

export function phoneAudit(opts = {}) {
  const ins = Object.assign({top: 0, right: 0, bottom: 0, left: 0}, opts.insets || {});
  const root = opts.scope ? document.querySelector(opts.scope) : document.documentElement;
  const out = [];
  if (!root) return [{rule: 'scope', el: String(opts.scope), detail: 'scope element not found'}];
  const vw = window.innerWidth, vh = window.innerHeight;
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
  const shown = el => {
    if (!el.isConnected) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse' || Number(cs.opacity) === 0) return false;
      if (e.inert) return false;
    }
    return getComputedStyle(el).pointerEvents !== 'none';
  };
  const round = n => Math.round(n * 10) / 10;

  const doc = document.scrollingElement || document.documentElement;
  if (doc.scrollWidth > vw + 1) out.push({rule: 'hscroll', el: 'html', detail: `scrollWidth ${doc.scrollWidth} > ${vw}`});

  // The part of el that can be seen: its box cut by every clipping ancestor and the viewport.
  // `scrollable` is true when some clipping ancestor could scroll the rest into view.
  const visibleRect = el => {
    const r = el.getBoundingClientRect();
    let x0 = r.left, y0 = r.top, x1 = r.right, y1 = r.bottom, scrollable = false;
    for (let e = el.parentElement; e && e !== document.documentElement; e = e.parentElement) {
      const cs = getComputedStyle(e);
      const clipX = cs.overflowX !== 'visible', clipY = cs.overflowY !== 'visible';
      if (clipX || clipY) {
        const c = e.getBoundingClientRect();
        if (clipX) { x0 = Math.max(x0, c.left); x1 = Math.min(x1, c.right); }
        if (clipY) { y0 = Math.max(y0, c.top); y1 = Math.min(y1, c.bottom); }
        if ((cs.overflowX === 'auto' || cs.overflowX === 'scroll') && e.scrollWidth > e.clientWidth + 1) scrollable = true;
        if ((cs.overflowY === 'auto' || cs.overflowY === 'scroll') && e.scrollHeight > e.clientHeight + 1) scrollable = true;
      }
      if (cs.position === 'fixed') break;
    }
    return {x0: Math.max(x0, 0), y0: Math.max(y0, 0), x1: Math.min(x1, vw), y1: Math.min(y1, vh), box: r, scrollable};
  };
  const inlineLink = el => {
    if (el.localName !== 'a') return false;
    if (getComputedStyle(el).display !== 'inline') return false;
    const parent = el.parentElement;
    return !!parent && (parent.textContent || '').trim().length > (el.textContent || '').trim().length;
  };
  const hits = (el, x, y) => {
    if (x < 0 || y < 0 || x >= vw || y >= vh) return false;
    const h = document.elementFromPoint(x, y);
    return !!h && (h === el || el.contains(h));
  };

  // True when (x, y) lands on a sticky element of the scrolling container el sits in (a menu's own heading):
  // el is then partly scrolled out of view, and is measured at another scroll position.
  const underOwnSticky = (el, x, y) => {
    if (x < 0 || y < 0 || x >= vw || y >= vh) return false;
    const h = document.elementFromPoint(x, y);
    if (!h || h === el || el.contains(h)) return false;
    let scroller = el.parentElement;
    while (scroller && !['auto', 'scroll'].includes(getComputedStyle(scroller).overflowY)) scroller = scroller.parentElement;
    if (!scroller) return false;
    for (let e = h; e && e !== scroller; e = e.parentElement) {
      if (getComputedStyle(e).position === 'sticky' && scroller.contains(e) && !e.contains(el)) return true;
    }
    return false;
  };

  const sel = 'button, a[href], input:not([type=hidden]), select, textarea, summary, [role=tab], [role=button], [tabindex]:not([tabindex="-1"])';
  const controls = [...root.querySelectorAll(sel)].filter(el => !el.closest('svg') || el.localName === 'svg');
  if (root.matches && root.matches(sel)) controls.unshift(root);
  const measured = [];
  for (const [index, el] of controls.entries()) {
    if (!shown(el)) { measured.push(index); continue; } // not shown: nothing to tap
    // A whole scrolling region made focusable (tabindex=0 so it can be scrolled by keyboard) is a region, and a
    // surface that fills the screen is a surface: neither is a tap target.
    const full = el.getBoundingClientRect();
    if (el.getAttribute('role') === 'tabpanel' || el.getAttribute('role') === 'dialog' || (full.width >= vw * 0.9 && full.height >= vh * 0.9)) { measured.push(index); continue; }
    const v = visibleRect(el);
    const vis = v.x1 - v.x0 > 0.5 && v.y1 - v.y0 > 0.5;
    const b = v.box;
    if (!v.scrollable && (b.left < -0.5 || b.top < -0.5 || b.right > vw + 0.5 || b.bottom > vh + 0.5) && !(b.right <= 0 || b.bottom <= 0 || b.left >= vw || b.top >= vh)) {
      out.push({rule: 'offscreen', el: where(el), detail: `box ${round(b.left)},${round(b.top)} to ${round(b.right)},${round(b.bottom)} in ${vw}x${vh}`});
    }
    if (!vis) continue;
    const under = [];
    if (ins.top && v.y0 < ins.top - 0.5) under.push('top');
    if (ins.bottom && v.y1 > vh - ins.bottom + 0.5) under.push('bottom');
    if (ins.left && v.x0 < ins.left - 0.5) under.push('left');
    if (ins.right && v.x1 > vw - ins.right + 0.5) under.push('right');
    if (under.length) out.push({rule: 'inset', el: where(el), detail: `under the ${under.join(' and ')} inset: visible ${round(v.x0)},${round(v.y0)} to ${round(v.x1)},${round(v.y1)}`});
    if (inlineLink(el)) { measured.push(index); continue; }
    // Hit-test only a control whose whole 44 px square around the centre can be seen; one clipped by its
    // scrolling container is measured when it is scrolled into view (the test does that for the menus).
    const cx = (b.left + b.right) / 2, cy = (b.top + b.bottom) / 2, d = 21.5;
    if (cx - d < v.x0 - 0.5 && v.x0 > b.left + 0.5) continue;
    if (cx + d > v.x1 + 0.5 && v.x1 < b.right - 0.5) continue;
    if (cy - d < v.y0 - 0.5 && v.y0 > b.top + 0.5) continue;
    if (cy + d > v.y1 + 0.5 && v.y1 < b.bottom - 0.5) continue;
    if (!hits(el, cx, cy)) continue; // covered at its centre: not a tap target in this state (behind a modal)
    const probes = [[-d, 0, 'left'], [d, 0, 'right'], [0, -d, 'above'], [0, d, 'below']];
    if (probes.some(([dx, dy]) => underOwnSticky(el, cx + dx, cy + dy))) continue; // partly scrolled under its container's sticky heading
    const miss = probes.filter(([dx, dy]) => !hits(el, cx + dx, cy + dy)).map(m => m[2]);
    measured.push(index);
    if (miss.length) out.push({rule: 'target', el: where(el), detail: `tap area under 44 px (box ${round(b.width)}x${round(b.height)}; misses ${miss.join(', ')})`});
  }
  return opts.report ? {findings: out, measured, total: controls.length} : out;
}

// Rectangle of an element in CSS px, or null when it is not rendered. Serialised into the page like phoneAudit.
export function rectOf(selector) {
  const el = document.querySelector(selector);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  if (r.width < 1 || r.height < 1) return null;
  return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height};
}
