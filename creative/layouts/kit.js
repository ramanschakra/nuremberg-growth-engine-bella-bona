// Shared by all layouts. AD = {page, copy:{key:{text,...}}, data, pics} is set by render.py before this file runs.
// A page never contains ad text of its own: [data-t=key] is filled from AD.copy, so the checks see every word.
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const NB = '\u00a0', glue = s => s.replace(/(\d) (und|bis|km|Uhr|x|Euro|Minuten) ?(?=\d|)/g, (m, a, b) => a + NB + b + (m.endsWith(' ') ? NB : '')).replace(/ (\S{1,4}[.!?“]?)$/, NB + '$1');   // no lonely last word, no "12 und / 1"
const T = k => glue((AD.copy[k] || {}).text ?? '');
const pic = n => `../assets/pictures/${n}.png`;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = { out: x => 1 - (1 - x) ** 3, inOut: x => x < .5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2, back: x => 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2, line: x => x };
// value that goes from a to b between t0 and t1
const go = (t, t0, t1, a = 0, b = 1, e = 'out') => a + (b - a) * ease[e](clamp((t - t0) / (t1 - t0)));
function el(html, parent) { const d = document.createElement('div'); d.innerHTML = html.trim(); const n = d.firstChild; if (parent) parent.append(n); return n }

// Paper eyes. set({lid 0 open..1 shut, x -1..1, y -1..1})
function eyes(parent, { x, y, r = 95, gap = 330, lidColor = '#FE84B0' }) {
  const make = i => {
    const e = el(`<div style="position:absolute;left:${x + i * gap - r}px;top:${y - r}px;width:${2 * r}px;height:${2 * r}px;border-radius:50%;background:#F9FFE9;overflow:hidden;box-shadow:0 ${r * .06}px ${r * .1}px #000a">
      <i style="position:absolute;width:${r * .86}px;height:${r * .86}px;border-radius:50%;background:#1D0505"><b style="position:absolute;left:20%;top:16%;width:26%;height:26%;border-radius:50%;background:#F9FFE9"></b></i>
      <u style="position:absolute;left:-10%;width:120%;height:110%;background:${lidColor} url(../assets/grain.png);box-shadow:0 ${r * .05}px ${r * .06}px #0007"></u></div>`, parent);
    return e;
  };
  const both = [make(0), make(1)];
  const set = ({ lid = .45, x = 0, y = 0, tilt = 0 } = {}) => both.forEach((e, i) => {
    $('i', e).style.left = r * (.57 + x * .42) + 'px'; $('i', e).style.top = r * (.57 + y * .42) + 'px';
    $('u', e).style.top = `${-112 + lid * 104}%`; $('u', e).style.transform = `rotate(${(i ? 1 : -1) * tilt}deg)`;
  });
  set(); return { set, both };
}

// The microwave: one picture, taken apart in the browser. Door swings, eyes blink, the display shows text.
function microwave(parent, { x, y, w, face = true, faceY = 497 }) {
  const m = el(`<div class="mw" style="left:${x}px;top:${y}px;transform:scale(${w / 1536})">
    <div class="shell" style="left:0;top:0;width:1536px;height:1024px;background:url(${pic('microwave_closed')})"></div>
    <div class="inside" style="left:62px;top:140px;width:1092px;height:722px;border-radius:14px;background:#1D0505;box-shadow:inset 0 0 90px 30px #000,inset 0 14px 0 #0006;overflow:hidden">
      <div style="left:180px;top:560px;width:730px;height:120px;border-radius:50%;background:#cbe689;box-shadow:0 12px 0 #8fa85a,0 24px 30px #000"></div></div>
    <div class="slot" style="left:62px;top:140px;width:1092px;height:722px"></div>
    <div class="door" style="left:41px;top:118px;width:1127px;height:766px;transform-origin:0 50%;background:url(${pic('microwave_closed')}) -41px -118px;border-radius:14px;backface-visibility:visible"></div>
    <div class="display" data-art style="left:1207px;top:198px;width:232px;height:118px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:74px;letter-spacing:-.02em;color:#043020;font-variant-numeric:tabular-nums"></div>
  </div>`, parent);
  const f = face ? eyes($('.door', m), { x: 412, y: faceY - 118, r: 105, gap: 330 }) : null;
  return {
    el: m, face: f, slot: $('.slot', m), door: $('.door', m),
    open(k) { $('.door', m).style.transform = k ? `perspective(2600px) rotateY(${-k * 112}deg)` : 'none'; $('.door', m).style.boxShadow = k ? '20px 0 40px #0006' : 'none' },
    show(s) { $('.display', m).textContent = s },
    move(dx = 0, dy = 0, rot = 0) { m.style.transform = `translate(${dx}px,${dy}px) rotate(${rot}deg) scale(${w / 1536})` },
  };
}
const sprite = (parent, name, x, y, w, extra = '') => el(`<img class="sprite" src="${pic(name)}" style="left:${x}px;top:${y}px;width:${w}px;${extra}">`, parent);

// The four colour pairs of the brand. A brief picks one by name.
const PAIRS = { red: ['#8A1A12', '#FFFFFF', '#FEACCF'], pink: ['#FEACCF', '#8A1A12', '#8A1A12'], lime: ['#E5FFA6', '#024930', '#024930'], green: ['#024930', '#FFFFFF', '#E5FFA6'] };
function paint(s) { const [bg, fg, ac] = PAIRS[AD.data.palette] || PAIRS.green; s.style.setProperty('--bg', bg); s.style.setProperty('--fg', fg); s.style.setProperty('--ac', ac); const deep = fg === '#FFFFFF'; s.style.setProperty('--dark', deep ? bg : ac); s.style.setProperty('--on', deep ? bg : '#FFFFFF') }   // dark: readable on white, on: readable on the accent
// brand, one line about the company, AI label: the same place on every square and page
const foot = (s, line = 'fact_what') => el(`<div class="abs foot"><div><b>${T('brand')}</b>${line ? `<div class="fl">${T(line)}</div>` : ''}</div><span class="ai">${T('ai')}</span></div>`, s);
const top_ = s => el(`<div class="abs top"><b>${T('brand')}</b><span class="ai">${T('ai')}</span></div>`, s);
const fs = (text, px, n) => Math.round(px * Math.min(1, Math.sqrt(n / text.length)));   // px fits n letters, longer texts get smaller
const fit = (text, px, n, width) => Math.min(fs(text, px, n), Math.floor(width / (.6 * Math.max(...text.split(/[ -]/).map(w => w.length)))));   // also the longest German word fits; a short last word is tied to the one before it, so the two count as one
const PAGES = {};      // page name -> function(section) that draws it; may return a function(t) for moving pages
const page = (name, f) => { PAGES[name] = f };
async function start() {
  const s = $(`section[data-page="${AD.page}"]`); s.classList.add('on'); paint(s);
  $$('[data-t]', s).forEach(e => { e.textContent = T(e.dataset.t); if (AD.copy[e.dataset.t]) e.lang = 'de' });
  window.seek = (PAGES[AD.page] && PAGES[AD.page](s)) || (() => {});
  seek(AD.t ?? 0);
  await document.fonts.ready; await Promise.all([...document.images].map(i => i.decode().catch(() => { throw new Error('picture missing: ' + i.src) })));
  window.ready = true;
}
addEventListener('load', start);
