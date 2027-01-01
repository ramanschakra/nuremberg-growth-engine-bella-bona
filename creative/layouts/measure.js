// Runs in the page after it is drawn: every visible piece of text, its size, and whether it fits.
(() => {
  const S = document.querySelector('section.on'), sr = S.getBoundingClientRect(), out = [];
  const walk = document.createTreeWalker(S, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const n = walk.currentNode; if (!n.textContent.trim()) continue;
    const e = n.parentElement, cs = getComputedStyle(e);
    let o = 1, hidden = cs.visibility === 'hidden' || cs.display === 'none', clip = null;
    for (let q = e; q && q !== S; q = q.parentElement) { const c = getComputedStyle(q); o *= +c.opacity; if (c.clipPath.startsWith('circle(0')) hidden = true; if (c.overflow === 'hidden' && !clip) clip = q.getBoundingClientRect() }
    if (hidden || o < .5) continue;
    const g = document.createRange(); g.selectNodeContents(n); const r = g.getBoundingClientRect(); if (!r.width || r.right <= sr.left || r.left >= sr.right || r.bottom <= sr.top || r.top >= sr.bottom) continue;   // nothing there, or completely off stage
    let scale = 1; for (let q = e; q && q !== S; q = q.parentElement) { const m = new DOMMatrix(getComputedStyle(q).transform); scale *= Math.hypot(m.a, m.b) }
    const lim = clip || sr, box = e.closest('[data-box]') || e.closest('.abs') || e, br = box.getBoundingClientRect();
    out.push({ text: n.textContent.trim(), px: Math.round(parseFloat(cs.fontSize) * scale * 10) / 10, weight: +cs.fontWeight, color: cs.color, x: r.x, y: r.y, w: r.width, h: r.height, lines: [...g.getClientRects()].map(q => [q.x, q.y, q.width, q.height]), joke: !!e.closest('[data-art]'),
      over: Math.round(Math.max(sr.left - r.left, r.right - sr.right, sr.top - r.top, r.bottom - sr.bottom, lim.left - r.left, r.right - lim.right, r.bottom - lim.bottom, r.right - br.right, 0)) });
  }
  return out;
})()
