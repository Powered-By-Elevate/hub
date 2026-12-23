/* What gets past safe.js. Each case is a real route into the page: a brand in a pasted
   setup, a view level in the browser's storage, a number field from a source system.

     node tests/safe.test.mjs
*/
import * as Safe from '../src/js/safe.js';
import * as F from '../src/js/fmt.js';

let failed = 0, ran = 0;
const ok = (cond, what) => { ran++; if (!cond) { failed++; console.log('  FAIL ' + what); } };
const markup = v => /[<>"']|javascript:|\burl\(|;|\)/i.test(String(v));

const base = { name: 'Demo', mono: 'DC', shape: 'hex',
  palette: { accent: '#1F5C4A', accentDeep: '#143C31', accentLift: '#3E8C74', tint: '#E6F1EC', navy: '#152A22' },
  type: { display: '"Archivo", sans-serif', body: '"Inter", sans-serif', google: 'Archivo:wght@500;700&family=Inter:wght@400;600' } };

/* a brand built to break out of every place a brand is drawn */
const hostile = Safe.brand({
  name: 'Acme"><img src=x onerror=alert(1)>',
  mono: '<b>',
  shape: 'square" onload="alert(1)',
  palette: { accent: 'red;background:url(https://evil.example/x)', accentDeep: '#12345', accentLift: '"/><script>', tint: '#fff', navy: 'expression(alert(1))' },
  type: { display: 'x;}</style><script>alert(1)</script>', body: 'Inter', google: 'Inter&display=swap"><script>alert(1)</script>' },
  logo: 'https://evil.example/track.png',
  logoDark: 'javascript:alert(1)',
  logoWide: "data:text/html;base64,PHNjcmlwdD4=",
  hero: "x') ; background: url('https://evil.example/y",
  watermark: '//evil.example/z.png',
  look: 'bright" data-x="',
  logoWideOn: 'accent" x="',
  logoStack: 'https://evil.example/stack.svg',
  series: { light: ['#0094C8', 'red', '#12', 'url(x)'], dark: 'nope' },
}, base);

ok(hostile.palette.accent === base.palette.accent, 'a colour that is not a hex code falls back');
ok(hostile.palette.accentDeep === base.palette.accentDeep, 'a five-digit hex is not a colour');
ok(hostile.palette.tint === '#fff', 'a real hex is kept');
ok(Object.values(hostile.palette).every(c => /^#[0-9a-fA-F]{3,8}$/.test(c)), 'every colour is a hex code');
ok(hostile.mono === 'b', 'a monogram keeps letters and digits only');
ok(hostile.shape === 'hex', 'an unknown shape falls back');
ok(!markup(hostile.type.display.replace(/["',]/g, '')) && hostile.type.display === base.type.display, 'a typeface that is not a font list falls back');
ok(hostile.type.google === base.type.google, 'a font request that could end the address falls back');
ok(hostile.logo === null && hostile.logoDark === null && hostile.logoWide === null && hostile.logoStack === null, 'a logo on another host, a script address and a non-image are all dropped');
ok(hostile.hero === null && hostile.watermark === null, 'a hero that breaks out of url() and a protocol-relative image are dropped');
ok(hostile.look === '' && hostile.logoWideOn === '', 'a look or rail setting is one of its known words');
ok(hostile.series.light.length === 1 && hostile.series.light[0] === '#0094C8' && hostile.series.dark.length === 0, 'chart colours keep the hex codes only');
ok(Safe.image('data:image/png;base64,iVBORw0KGgo=') !== null, 'an embedded image is kept');
ok(Safe.image('img/elevate-wordmark.png') !== null, "a file of the site's own is kept");
ok(Safe.image('../../local-only/credentials/x.env') === null, 'a path that climbs out is dropped');

/* view levels: an id is used as an attribute */
const levels = Safe.roles([
  { id: 'cfo', name: 'Finance', rank: 85, scope: 'all', money: 'full', deny: ['fin-balance', '"><x'], people: ['a@b.co', 7] },
  { id: 'x" onfocus="alert(1)', name: 'bad', rank: 99, scope: 'all', money: 'full' },
  { id: 'ops', name: 5, rank: 'high', scope: 'everything', money: 'lots' },
], [{ id: 'fallback' }]);
ok(levels.length === 2 && levels.every(r => /^[a-z0-9_-]+$/.test(r.id)), 'a level whose id is not a slug is dropped');
ok(levels[0].deny.length === 1 && levels[0].people.length === 1, 'a level keeps page ids and names that are what they claim');
ok(levels[1].scope === 'own' && levels[1].money === 'none' && levels[1].rank === 0, 'an unknown scope, money setting or rank falls to the LEAST access');
ok(Safe.roles([{ id: '<x>' }], [{ id: 'fallback' }])[0].id === 'fallback', "with nothing usable the build's own levels stand");

/* a mark in its own parts (tenant/motif_parts.py) */
const mark = over => Safe.brand({ scene: 'pin', layers: { kind: 'parts', play: 'pin', box: [10, 10], at: [5, 5], parts: [{ as: 'pin', d: 'M0 0L5 5L0 5Z', c: [1, 1] }], ...over } }, base);
ok(mark({}).layers.parts.length === 1 && mark({}).scene === 'pin', 'a mark in parts is kept');
ok(mark({ play: 'evil' }).layers === null && mark({ at: [5] }).layers === null && mark({ parts: [] }).layers === null, 'an unknown play, a missing point or no parts drops the mark');
ok(mark({ parts: [{ as: 'pin', d: 'M0 0"/><script>', c: [1, 1] }] }).layers === null && mark({ parts: [{ as: 'x"', d: 'M0 0L5 5L0 5Z', c: [1, 1] }] }).layers === null, 'a part is an outline and a plain name or the whole mark is dropped');

/* a saved setup, checked against the build */
const cfg = { industries: { industries: [{ id: 'construction' }] }, connectors: { connectors: [{ id: 'quickbooks' }] }, brands: { brands: { default: base } } };
const defaults = { industry: 'construction', company: 'Demo', productName: 'BI', brandKey: 'default', brand: base, theme: 'light', role: 'cfo',
  roles: [{ id: 'cfo', name: 'Finance', rank: 85, scope: 'all', money: 'full' }], entity: '*', basis: 'ytd', month: null,
  modules: { finance: true, people: true }, connectors: { quickbooks: true }, showDemoNote: false, kpiStrip: ['revenue'] };
ok(Safe.settings({ industry: 'made-up' }, defaults, cfg).industry === 'construction', 'a setup for a company this build does not hold is refused whole');
const s = Safe.settings({ industry: 'construction', theme: 'dark"', role: 'owner', entity: '<x>', month: '2026-13-01', basis: 'YTD;',
  modules: { finance: false, evil: true }, connectors: { quickbooks: 1, 'x"': true }, showDemoNote: true,
  session: { kind: 'admin', name: 'x' }, kpiStrip: ['revenue', '<k>'] }, defaults, cfg);
ok(s.theme === 'light' && s.role === 'cfo' && s.entity === '*' && s.month === null && s.basis === 'ytd', 'each saved choice is one of the values the build offers');
ok(s.modules.finance === false && !('evil' in s.modules) && Object.keys(s.connectors).join() === 'quickbooks', 'only modules and connections the build has are kept');
ok(s.showDemoNote === false, 'a build without the sample note cannot be told to show one, and a build with one keeps the choice to hide it');
ok(!('session' in s) && s.kpiStrip.join() === 'revenue', 'a session of an unknown kind is dropped');

/* links and numbers */
ok(Safe.link('javascript:alert(1)') === '#' && Safe.link('http://x.example') === '#' && Safe.link('https://app.example/x') === 'https://app.example/x', 'a link out is https or nowhere');
for (const fn of ['num', 'usd', 'exact', 'pct', 'ratio']) {
  ok(!markup(F[fn]('<img src=x onerror=alert(1)>')), `${fn}() withholds text that is not a number`);
}
ok(F.num('1200') === '1,200' && F.num(1200.4) === '1,200', 'a number sent as text is still read as a number');

console.log(failed ? `${failed} of ${ran} FAILED` : `ALL ${ran} CHECKS PASS`);
process.exit(failed ? 1 : 0);
