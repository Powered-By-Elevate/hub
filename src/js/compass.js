/* The compass: a mark made of equal blades round a centre, drawn from its own traced outlines and set in motion.
   brand.layers of kind "compass" (tenant/motif_compass.py) carries one blade, how many there are, the centre, and
   the star the blades leave between them. When the page opens the blades come in one after another, each turning
   into its place, and lock into the ring. The star is the needle: it swings wide, overshoots, and settles where
   the mark has it, then drifts a degree or two, and every so often is knocked and finds its place again. The ring
   itself breathes very slightly. (Matt, 2026-12-14, on the first version, one flat stamp that swung once: "i feel
   like the true north one is kinda lacking".) Every value is an SVG attribute set from one clock. For someone who
   asked for less motion the mark is drawn once, whole and still. */
const NS = 'http://www.w3.org/2000/svg';
let L = null;
export const set = layers => { L = layers || null; };

const el = (name, attrs, parent) => { const n = document.createElementNS(NS, name); for (const k in attrs) n.setAttribute(k, attrs[k]); if (parent) parent.appendChild(n); return n; };
const clamp = x => Math.min(1, Math.max(0, x));
const out3 = x => 1 - Math.pow(1 - clamp(x), 3);
const back = x => { const t = clamp(x) - 1, s = 1.4; return 1 + t * t * ((s + 1) * t + s); };   // arrives a touch past, then seats

export function mount(host) {
  if (!L || host.querySelector('svg.t-mark')) return;
  const [W, H] = L.box, [cx, cy] = L.c, N = L.n;
  const svg = el('svg', { class: 't-mark', viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true', focusable: 'false' });
  const star = el('path', { d: L.star, fill: '#fff', 'fill-opacity': '0' }, svg);   // under the blades, as a needle sits under its glass
  const ring = el('g', {}, svg);
  const blades = [];
  for (let i = 0; i < N; i++) blades.push(el('path', { d: L.blade, fill: '#fff' }, el('g', { transform: `rotate(${i * 360 / N} ${cx} ${cy})` }, ring)));
  host.appendChild(svg);

  const place = (node, deg, k, dx, dy) => node.setAttribute('transform', `translate(${(cx + dx).toFixed(2)} ${(cy + dy).toFixed(2)}) rotate(${deg.toFixed(2)}) scale(${k.toFixed(4)}) translate(${-cx} ${-cy})`);
  const whole = () => { blades.forEach(b => { b.removeAttribute('transform'); b.setAttribute('fill-opacity', '1'); }); star.setAttribute('fill-opacity', '.4'); star.removeAttribute('transform'); ring.removeAttribute('transform'); };
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { whole(); return; }

  /* the needle's angle: a swing that dies away, then a slow drift, and a knock every so often */
  const swing = (s, from, life) => from * Math.exp(-s / life) * Math.cos(s * 4.6);
  function needle(t) {
    const s = t - .9;
    if (s < 0) return -118;
    let a = swing(s, -118, .95) + 1.6 * Math.sin(t * .42) + .7 * Math.sin(t * 1.13);
    const k = (t - 9) % 13;                       // from nine seconds in, a knock every thirteen
    if (t > 9 && k < 5) a += swing(k, 24, .8) * Math.min(1, k / .12);
    return a;
  }
  let t0 = 0, last = 0;
  function draw(t) {
    for (let i = 0; i < N; i++) {
      const u = (t - .1 - i * .13) / 1.05, e = back(u), o = out3(u * 1.6);
      const far = (1 - out3(u)) * L.r * .34, a = (i * 360 / N - 45) * Math.PI / 180;   // each comes in along its own diagonal
      place(blades[i], (1 - e) * -96, .72 + .28 * e, 0, 0);
      blades[i].parentNode.setAttribute('transform', `rotate(${i * 360 / N} ${cx} ${cy}) translate(${(Math.cos(a) * far * 0).toFixed(2)} ${(-far).toFixed(2)})`);
      blades[i].setAttribute('fill-opacity', o.toFixed(3));
    }
    star.setAttribute('fill-opacity', (.4 * out3((t - .9) / .8)).toFixed(3));
    place(star, needle(t), 1, 0, 0);
    place(ring, t > 2 ? .9 * Math.sin((t - 2) * .31) : 0, 1 + (t > 2 ? .006 * Math.sin((t - 2) * .5) : 0), 0, 0);
  }
  const tick = now => {
    if (!svg.isConnected) return;
    if (!t0) t0 = now;
    if (!document.hidden && now - last > 30) { last = now; draw((now - t0) / 1000); }
    requestAnimationFrame(tick);
  };
  draw(0); requestAnimationFrame(tick);
}
