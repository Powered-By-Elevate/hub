/* The attacks a security audit described, run against a built Hub in a real browser.
   A planted setup that tries to inject script and call an outside host, a message from a
   stranger's page to a framed copy, and the three things the page's policy must refuse.
   Every line reads "held" on a build that is safe.

     node tests/attack.js http://127.0.0.1:8000/dist/         (the address of a build, ending in /)
*/
const { chromium } = require('playwright');

(async () => {
  const base = process.argv[2];
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  const problems = [], csp = [];
  page.on('console', m => { if (m.type() === 'error') (/(Content Security Policy|Refused to)/.test(m.text()) ? csp : problems).push(m.text().slice(0, 160)); });
  page.on('pageerror', e => problems.push(String(e).slice(0, 160)));
  page.on('dialog', d => { problems.push('A DIALOG OPENED: ' + d.message()); d.dismiss(); });
  const requests = new Set();
  page.on('request', r => { const h = new URL(r.url()).host; if (h !== new URL(base).host) requests.add(h); });
  const report = (name, ok, detail) => console.log((ok ? 'held  ' : 'BROKE ') + name + (detail ? '  (' + detail + ')' : ''));
  const boot = async (url) => { await page.goto(url, { waitUntil: 'load' }); await page.waitForFunction(() => window.__hub, null, { timeout: 20000 }); await page.waitForTimeout(900); };

  await boot(base + 'index.html');
  report('the page starts under its policy with no blocked request of its own', csp.length === 0, csp[0] || 'no policy violations');
  report('the only other hosts contacted are Google Fonts', [...requests].every(h => /^fonts\.(googleapis|gstatic)\.com$/.test(h)), [...requests].join(', ') || 'none');

  /* 1. a hostile setup pasted into "Load a setup" */
  const ids = await page.evaluate(async () => {
    const product = await (await fetch('config/product.json')).json(), inds = await (await fetch('config/industries.json')).json();
    return { key: 'hub.settings.v2' + (product.tenant ? '.' + product.tenant.id : ''), industry: inds.industries[0].id };
  });
  const key = ids.key;
  await page.evaluate(() => { window.__pwned = 0; });
  const hostile = { industry: ids.industry,
    company: 'Acme', theme: 'light', role: 'owner',
    brand: { name: 'x"><img src=x onerror="window.__pwned=1">', mono: '<img src=x onerror="window.__pwned=2">',
      palette: { accent: 'red" onmouseover="window.__pwned=3', accentDeep: '"/><script>window.__pwned=4</script>', accentLift: '#33ABD6', tint: '#E6F4FA', navy: '#003649' },
      type: { display: 'x;}</style><img src=x onerror="window.__pwned=5">', body: 'Inter', google: 'Inter"><img src=x onerror="window.__pwned=6">' },
      logo: 'https://evil.example/track.png', hero: "x'); background-image: url('https://evil.example/hero.png", watermark: '//evil.example/w.png' },
    roles: [{ id: 'owner" onfocus="window.__pwned=7" x="', name: '<img src=x onerror="window.__pwned=8">', rank: 100, scope: 'all', money: 'full' },
            { id: 'owner', name: 'Owner', rank: 100, scope: 'all', money: 'full' }] };
  await page.evaluate(([k, v]) => localStorage.setItem(k, JSON.stringify(v)), [key, hostile]);
  requests.clear();
  await boot(base + 'index.html');
  for (const id of ['home', 'settings', 'ops-home', 'fin-dash']) { await page.evaluate(h => { location.hash = '#/' + h; }, id); await page.waitForTimeout(350); }
  const after = await page.evaluate(() => ({ pwned: window.__pwned || 0, imgs: [...document.images].map(i => i.src).filter(s => /evil\.example/.test(s)).length,
    bad: document.querySelectorAll('[onerror],[onfocus],[onmouseover]').length, accent: document.documentElement.style.getPropertyValue('--accent') }));
  report('a hostile brand and level planted in storage run no script', after.pwned === 0 && after.bad === 0, 'handlers on the page: ' + after.bad + ', accent in use: ' + after.accent);
  report('it makes the browser call no outside host', ![...requests].some(h => /evil\.example/.test(h)) && after.imgs === 0, [...requests].join(', ') || 'no outside request');
  await page.evaluate(k => localStorage.removeItem(k), key);

  /* 1b. a build that carries its own font files (a client's) is asked for a family it does not hold */
  if (await page.evaluate(() => !!document.querySelector('#brand-fonts[data-own]'))) {
    const asks = { ...hostile, brand: { ...hostile.brand, type: { display: 'Lobster, cursive', body: 'Inter', google: 'Lobster' } } };
    await page.evaluate(([k, v]) => localStorage.setItem(k, JSON.stringify(v)), [key, asks]);
    requests.clear(); csp.length = 0;
    await boot(base + 'index.html');
    const sheet = await page.evaluate(() => document.getElementById('brand-fonts').getAttribute('href'));
    report('a planted setup cannot make a client build ask a font host', requests.size === 0 && csp.length === 0 && sheet.startsWith('fonts/'), 'sheet in use: ' + sheet + ([...requests].length ? ', asked ' + [...requests].join(', ') : '') + (csp[0] ? ', ' + csp[0] : ''));
    await page.evaluate(k => localStorage.removeItem(k), key);
  }

  /* 2. a made-up company sent to a framed copy from a stranger's page */
  await boot(base + 'index.html?embed');
  const before = await page.evaluate(k => JSON.parse(localStorage.getItem(k) || '{}').industry, key);
  await page.evaluate(() => window.dispatchEvent(new MessageEvent('message', { origin: 'https://evil.example', data: { type: 'bi-show', industry: 'made-up', page: 'home' } })));
  await page.waitForTimeout(500);
  const stored = await page.evaluate(k => JSON.parse(localStorage.getItem(k) || '{}').industry, key);
  report('a message from a strange site does not steer a framed copy', stored === before, 'company stayed ' + stored);
  await page.evaluate(() => window.dispatchEvent(new MessageEvent('message', { origin: location.origin, data: { type: 'bi-show', industry: 'made-up' } })));
  await page.waitForTimeout(500);
  const stored2 = await page.evaluate(k => JSON.parse(localStorage.getItem(k) || '{}').industry, key);
  await boot(base + 'index.html');
  report('even an allowed sender cannot save a company the build does not hold', stored2 === before, 'and the page still starts afterwards');

  /* 3. the page refuses to run text as code */
  /* from the page's own timer, because a debugger's own evaluation is exempt from the policy */
  const evalBlocked = await page.evaluate(() => new Promise(done => setTimeout(() => { try { done((0, eval)('1+1') === 2 ? 'ran' : 'odd'); } catch (e) { done('blocked'); } }, 0)));
  report('the page refuses to run a string as code (eval)', evalBlocked === 'blocked', evalBlocked);
  const inlineRan = await page.evaluate(() => new Promise(done => { window.__inline = 0; const s = document.createElement('script'); s.textContent = 'window.__inline = 1'; document.head.appendChild(s); setTimeout(() => done(window.__inline), 150); }));
  report('a script written into the page does not run', inlineRan === 0, 'inline script ' + (inlineRan ? 'RAN' : 'refused'));
  const outside = await page.evaluate(() => fetch('https://example.com/', { mode: 'no-cors' }).then(() => 'sent', () => 'blocked'));
  report('the page cannot send anything to another host', outside === 'blocked', 'fetch to another host ' + outside);

  if (problems.length) console.log('other errors:', problems.slice(0, 4));
  await browser.close();
})();
