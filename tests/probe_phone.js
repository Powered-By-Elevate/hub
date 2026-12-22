#!/usr/bin/env node
/*
 * The phone gate. It opens the build at phone sizes and presses everything the phone view draws:
 * every tab, both periods, every rental card and its sheet, the account sheet, the way out to the
 * full version and the way back, in every industry at every view level, light and dark, at four
 * phone widths, then hammers the tab bar and the sheets and turns the phone on its side.
 *
 *   node tests/probe_phone.js                       # the demo build in dist/
 *   node tests/probe_phone.js --site <dir> [...]    # also a client's own build (a folder with index.html)
 *
 * One Chromium, as in probe.js.
 */
const http = require('http');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const DIST = path.resolve(__dirname, '..', 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'application/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.woff2': 'font/woff2' };
const WIDTHS = [[320, 568], [375, 667], [390, 844], [430, 932]];

let failures = 0, checks = 0;
function ok(cond, what, detail = '') { checks++; if (!cond) { failures++; console.log(`  FAIL  ${what}${detail ? ' — ' + detail : ''}`); } return !!cond; }

function serve(root) {
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split('?')[0]);
    const file = path.join(root, url === '/' ? 'index.html' : url);
    if (!file.startsWith(root)) { res.writeHead(403).end(); return; }
    fs.readFile(file, (err, body) => {
      if (err) { res.writeHead(404).end('not found'); return; }
      res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' }); res.end(body);
    });
  });
  return new Promise(r => server.listen(0, '127.0.0.1', () => r(server)));
}

/* everything measurable about the phone screen as it stands, read inside the page */
const AUDIT = () => {
  const out = [];
  const vw = window.innerWidth, vh = window.innerHeight;
  const root = document.querySelector('.ph'), sheet = document.querySelector('.ph-sheet'), bar = document.getElementById('ptabs');
  if (!document.documentElement.hasAttribute('data-phone')) out.push('phone layout is off');
  if (!root) { out.push('no .ph drawn'); return out; }
  if (document.querySelectorAll('.ph').length !== 1) out.push('more than one .ph');
  if (document.querySelectorAll('#ptabs').length !== 1) out.push('tab bar count ' + document.querySelectorAll('#ptabs').length);
  if (document.documentElement.scrollWidth > vw + 1) out.push('sideways scroll ' + (document.documentElement.scrollWidth - vw) + 'px');
  const scopes = [root, sheet, bar].filter(Boolean);
  const seen = el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const name = el => (el.className && typeof el.className === 'string' ? '.' + el.className.split(' ')[0] : el.tagName.toLowerCase()) + ' "' + (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 28) + '"';
  for (const sc of scopes) {
    for (const el of sc.querySelectorAll('*')) {
      if (!seen(el)) continue;
      const r = el.getBoundingClientRect();
      /* a light drawn inside the masthead mark is cut by the masthead, and the sideways scroll check above still guards it */
      if (el.ownerSVGElement && el.closest('.t-mark')) continue;
      if (r.right > vw + 1 || r.left < -1) out.push('off the side: ' + name(el));
    }
    for (const el of sc.querySelectorAll('button, a[href], select, input:not([type=hidden]):not([type=file]), textarea, [role=button], label[for]')) {
      if (!seen(el)) continue;
      const r = el.getBoundingClientRect();
      if (r.height < 43.5 || r.width < 43.5) out.push(`tap target ${Math.round(r.width)}x${Math.round(r.height)}: ` + name(el));
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) && el.type !== 'file' && el.type !== 'checkbox' && parseFloat(getComputedStyle(el).fontSize) < 16) out.push('input under 16px (iOS zooms): ' + name(el));
    }
    const text = sc.innerText || '';
    const bad = text.match(/undefined|NaN|\[object|\bnull\b|Infinity/);
    if (bad) out.push('bad token "' + bad[0] + '" in ' + (sc.id || sc.className));
    /* text cut off with no ellipsis, and text too faint to read */
    const lum = c => { const v = c.map(x => { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
    const rgb = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[, /]+/).map(Number); return { c: p.slice(0, 3), a: p.length > 3 ? p[3] : 1 }; };
    const w = document.createTreeWalker(sc, NodeFilter.SHOW_TEXT);
    const done = new Set();
    while (w.nextNode()) {
      const el = w.currentNode.parentElement;
      if (!w.currentNode.nodeValue.trim() || done.has(el) || !seen(el)) continue;
      done.add(el);
      const cs = getComputedStyle(el);
      if (el.scrollWidth > el.clientWidth + 1 && cs.overflowX === 'hidden' && cs.textOverflow !== 'ellipsis') out.push('text cut off: ' + name(el));
      let bg = null, painted = false;
      for (let a = el; a && a !== document.documentElement; a = a.parentElement) {
        const s = getComputedStyle(a);
        if (s.backgroundImage !== 'none') { painted = true; break; }
        const b = rgb(s.backgroundColor);
        if (b && b.a >= .95) { bg = b.c; break; }
        if (b && b.a > 0.05) { painted = true; break; }
      }
      const fg = rgb(cs.color);
      if (!painted && bg && fg && fg.a >= .95) {
        const a = lum(fg.c), b = lum(bg), ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
        const size = parseFloat(cs.fontSize), big = size >= 24 || (size >= 18.66 && parseInt(cs.fontWeight, 10) >= 700);
        if (ratio < (big ? 3 : 4.5)) out.push(`contrast ${ratio.toFixed(2)}: ` + name(el));
      }
    }
  }
  if (!sheet && bar) {
    const last = root.lastElementChild.getBoundingClientRect(), b = bar.getBoundingClientRect();
    const end = last.bottom + window.scrollY, room = document.documentElement.scrollHeight - end;
    if (room < vh - b.top - 1) out.push(`the tab bar covers the last card (room ${Math.round(room)}px, bar needs ${Math.round(vh - b.top)}px)`);
  }
  if (sheet) { const r = sheet.getBoundingClientRect(); if (r.bottom > vh + 1 || r.top < 0) out.push('sheet runs off the screen'); }
  for (const img of root.querySelectorAll('img')) if (img.complete && !img.naturalWidth) out.push('broken image ' + img.src.slice(-40));
  return [...new Set(out)];
};

async function audit(page, label) {
  await page.waitForTimeout(520);                       /* the cards finish arriving */
  const issues = await page.evaluate(AUDIT);
  ok(issues.length === 0, label, issues.slice(0, 6).join(' | '));
}

const tabsNow = page => page.$$eval('#ptabs button', els => els.map(e => e.dataset.arg));

async function walk(page, label, { deep = false } = {}) {
  const tabs = await tabsNow(page);
  ok(tabs.length >= 2 && tabs[0] === 'home', `${label}: tab bar`, tabs.join(','));
  for (const t of tabs) {
    await page.evaluate(() => window.scrollTo(0, 400));
    await page.click(`#ptabs [data-arg="${t}"]`);
    await page.waitForTimeout(60);
    ok(await page.evaluate(t => document.querySelector(`#ptabs [data-arg="${t}"]`).classList.contains('on') && document.querySelector('.ph').dataset.ptab === t, t), `${label}: ${t} tab opens`);
    ok(await page.evaluate(() => window.scrollY) === 0, `${label}: ${t} opens at the top`);
    await audit(page, `${label}: ${t}`);
    if (await page.$('.ph-seg')) {
      const seen = {};
      for (const b of ['month', 'ytd']) {
        await page.click(`.ph-seg [data-arg="${b}"]`);
        await page.waitForTimeout(60);
        ok(await page.evaluate(b => document.querySelector(`.ph-seg [data-arg="${b}"]`).classList.contains('on'), b), `${label}: ${t} ${b} is picked`);
        seen[b] = await page.evaluate(() => document.querySelector('.ph').innerText);
        if (deep || b === 'month') await audit(page, `${label}: ${t} ${b}`);
      }
      ok(seen.month !== seen.ytd, `${label}: ${t} month and year read differently`);
    }
    if (t === 'stays') {
      const n = await page.$$eval('.ph-prop', e => e.length);
      ok(n > 0, `${label}: rental cards`, String(n));
      for (let i = 0; i < n; i++) {
        const card = (await page.$$('.ph-prop'))[i];
        const title = await card.$eval('h3', e => e.textContent.trim());
        await card.scrollIntoViewIfNeeded(); await card.click(); await page.waitForTimeout(420);
        ok(await page.evaluate(t => { const h = document.querySelector('.ph-sheet h2'); return !!h && h.textContent.trim() === t; }, title), `${label}: sheet for ${title}`);
        if (deep || i === 0) await audit(page, `${label}: sheet ${title}`);
        if (i % 2) await page.click('.ph-grab'); else await page.click('.ph-back', { position: { x: 10, y: 10 } });
        ok(!(await page.$('#psheet')), `${label}: sheet ${i} closes`);
      }
      await page.click('.ph-prop'); await page.click('#ptabs [data-arg="home"]', { force: true }).catch(() => {});
      /* the sheet covers the bar, so a tab can only be reached after it closes: closing by its backdrop then */
      if (await page.$('#psheet')) await page.click('.ph-back', { position: { x: 10, y: 10 } });
      ok(!(await page.$('#psheet')), `${label}: no sheet left open`);
    }
  }
  /* the account sheet, the way out and the way back */
  await page.click('#ptabs [data-arg="home"]');
  await page.click('.ph-me'); await page.waitForTimeout(400);
  ok(await page.evaluate(() => { const s = document.querySelector('.ph-sheet'); return !!s && /Sign out/.test(s.innerText) ; }), `${label}: account sheet`);
  await audit(page, `${label}: account sheet`);
  ok(await page.evaluate(() => !document.querySelector('[data-act="pfull"]')), `${label}: no full version button`);
  await page.click('.ph-grab'); await page.waitForTimeout(200);
  ok(await page.evaluate(() => document.documentElement.hasAttribute('data-phone') && !!document.querySelector('.ph')), `${label}: phone view comes back`);
  const nudge = await page.$('.ph-nudge');
  if (nudge) { await nudge.click(); ok(await page.evaluate(() => document.querySelector('.ph').dataset.ptab === 'todo'), `${label}: the nudge opens To do`); await page.click('#ptabs [data-arg="home"]'); }
}

async function stress(page, label) {
  const tabs = await tabsNow(page);
  await page.evaluate(async tabs => {
    for (let i = 0; i < 80; i++) document.querySelector(`#ptabs [data-arg="${tabs[i % tabs.length]}"]`).click();
    for (let i = 0; i < 30; i++) { const b = document.querySelectorAll('.ph-seg button')[i % 2]; if (b) b.click(); }
    for (let i = 0; i < 20; i++) { document.querySelector('.ph-me').click(); const x = document.querySelector('.ph-back'); if (i % 3 && x) x.click(); }
    const x = document.querySelector('.ph-back'); if (x) x.click();
  }, tabs);
  await audit(page, `${label}: after 130 rapid presses`);
  ok(!(await page.$('#psheet')), `${label}: no sheet left after the presses`);
  const ms = await page.evaluate(() => { const t = performance.now(); for (let i = 0; i < 10; i++) window.__hub.render(); return (performance.now() - t) / 10; });
  ok(ms < 120, `${label}: a redraw is quick`, ms.toFixed(1) + ' ms');
}

async function turn(page, label, [w, h]) {
  await page.setViewportSize({ width: h, height: w }); await page.waitForTimeout(250);
  ok(await page.evaluate(() => document.documentElement.hasAttribute('data-phone') && !!document.getElementById('ptabs')
    && document.documentElement.scrollWidth <= window.innerWidth + 1), `${label}: on its side, still the phone layout and no sideways scroll`);
  await page.setViewportSize({ width: w, height: h }); await page.waitForTimeout(250);
  ok(await page.evaluate(() => document.documentElement.hasAttribute('data-phone') && !!document.getElementById('ptabs')), `${label}: upright again, the phone layout`);
}

async function desk(page, label) {
  if (!(await tabsNow(page)).includes('todo')) return;
  await page.click('#ptabs [data-arg="todo"]'); await page.waitForTimeout(300);
  const open = await page.$$('.ph-desk [data-q]:not(.is-done)');
  if (!open.length) { ok(true, `${label}: desk has nothing open`); return; }
  const q = open[0], id = await q.getAttribute('data-q');
  const save = await q.$('button[data-act]');
  if (!save) { ok(false, `${label}: a question has no save button`); return; }
  await save.scrollIntoViewIfNeeded(); await save.click(); await page.waitForTimeout(150);
  ok(await page.evaluate(id => document.querySelector(`[data-q="${id}"]`).classList.contains('bad'), id), `${label}: an empty answer is refused`);
  await page.selectOption(`[data-q="${id}"] [data-bk="cat"]`, { index: 1 });
  await page.click(`[data-q="${id}"] button[data-act]`); await page.waitForTimeout(300);
  ok(await page.evaluate(id => { const x = document.querySelector(`[data-q="${id}"]`); return !x || x.classList.contains('is-done'); }, id), `${label}: an answer saves`);
  ok(await page.evaluate(() => document.querySelector('.ph').dataset.ptab === 'todo'), `${label}: answering stays on To do`);
  await audit(page, `${label}: desk after an answer`);
}

async function open(browser, base, size) {
  const ctx = await browser.newContext({ viewport: { width: size[0], height: size[1] }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1' });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message.slice(0, 160)));
  page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(m.text().slice(0, 160)); });
  await page.goto(base + '/index.html?phone=1', { waitUntil: 'load' });
  await page.waitForFunction(() => !!window.__hub, null, { timeout: 20000, polling: 100 });
  await page.evaluate(() => { try { window.__hub.chooser(false); } catch (e) { /* a client build has none */ } });
  await page.waitForTimeout(400);
  ok(!(await page.$('#hub-tour')), `${base}: no setup walkthrough on a phone`);
  return { ctx, page, errors };
}

async function main() {
  const sites = [];
  process.argv.forEach((a, i) => { if (a === '--site' && process.argv[i + 1]) sites.push(path.resolve(process.argv[i + 1])); });
  /* the rentals sample is a public build of its own: walked in its own phone view with every other site */
  const rentals = path.join(DIST, 'harborlight');
  if (!process.argv.includes('--sites-only') && require('fs').existsSync(rentals)) sites.push(rentals);
  const browser = await chromium.launch();

  /* the demo: every industry at every level */
  if (!process.argv.includes('--sites-only')) {
    const server = await serve(DIST), base = `http://127.0.0.1:${server.address().port}`;
    const { ctx, page, errors } = await open(browser, base, WIDTHS[2]);
    const industries = await page.evaluate('window.__hub.industries()');
    for (const ind of industries) {
      await page.evaluate(`window.__hub.pick('industry', '${ind}')`); await page.waitForTimeout(500);
      await page.evaluate(() => { try { window.__hub.chooser(false); } catch (e) { /* none */ } });
      const roles = await page.evaluate('window.__hub.roles()');
      console.log(`demo ${ind}: ${roles.length} levels`);
      for (const role of roles) {
        await page.evaluate(`window.__hub.pick('role', '${role}')`); await page.waitForTimeout(80);
        if (!(await page.evaluate(() => document.documentElement.hasAttribute('data-phone')))) { ok(false, `${ind}/${role}: phone layout`); continue; }
        await walk(page, `${ind}/${role}`, { deep: role === roles[0] });
        const moneyOff = await page.evaluate(() => window.__hub.settings().roles.find(r => r.id === window.__hub.settings().role).money === 'none');
        if (moneyOff) ok(!/\$\s?\d/.test(await page.evaluate(() => document.querySelector('.ph').innerText)), `${ind}/${role}: no money shown to a level without it`);
      }
      await page.evaluate(`window.__hub.pick('role', '${roles[0]}')`);
      for (const m of await page.evaluate('window.__hub.months()')) {
        await page.evaluate(`window.__hub.pick('month', '${m}')`);
        const bad = await page.evaluate(() => (document.querySelector('.ph').innerText.match(/undefined|NaN|\[object|Infinity/) || [''])[0]);
        ok(!bad, `${ind}: ${m} reads clean`, bad);
      }
      await page.evaluate("window.__hub.pick('theme', 'dark')"); await walk(page, `${ind}/dark`, { deep: true });
      await page.evaluate("window.__hub.pick('theme', 'light')");
    }
    await stress(page, 'demo');
    await turn(page, 'demo', WIDTHS[2]);
    for (const size of WIDTHS) { await page.setViewportSize({ width: size[0], height: size[1] }); await page.waitForTimeout(200); await walk(page, `demo ${size[0]} wide`, { deep: true }); }
    ok(errors.length === 0, 'demo: no script errors', errors.slice(0, 3).join(' | '));
    await ctx.close(); server.close();
  }

  /* a client's own build: its real tabs, its real data */
  for (const root of sites) {
    const server = await serve(root), base = `http://127.0.0.1:${server.address().port}`, tag = path.basename(path.dirname(root)) === 'dist' ? path.basename(path.resolve(root, '../../..')) : path.basename(root);
    console.log(`site ${tag}`);
    for (const size of WIDTHS) {
      const { ctx, page, errors } = await open(browser, base, size);
      if (!(await page.$('.ph'))) { ok(false, `${tag} ${size[0]}: phone layout drawn`); await ctx.close(); continue; }
      await walk(page, `${tag} ${size[0]}`, { deep: true });
      if (size === WIDTHS[2]) {
        await desk(page, tag);
        for (const m of await page.evaluate('window.__hub.months()')) {
          await page.evaluate(`window.__hub.pick('month', '${m}')`);
          for (const t of await tabsNow(page)) {
            await page.click(`#ptabs [data-arg="${t}"]`);
            const bad = await page.evaluate(() => (document.querySelector('.ph').innerText.match(/undefined|NaN|\[object|Infinity/) || [''])[0]);
            ok(!bad, `${tag}: ${m} ${t} reads clean`, bad);
          }
        }
        await page.evaluate("window.__hub.pick('theme', 'dark')"); await walk(page, `${tag} dark`, { deep: true });
        await page.evaluate("window.__hub.pick('theme', 'light')");
        await stress(page, tag); await turn(page, tag, size);
      }
      ok(errors.length === 0, `${tag} ${size[0]}: no script errors`, errors.slice(0, 3).join(' | '));
      await ctx.close();
    }
    server.close();
  }

  await browser.close();
  console.log(`\n${checks - failures} of ${checks} phone checks pass`);
  console.log(failures ? `${failures} FAILED` : 'ALL PHONE CHECKS PASS');
  process.exit(failures ? 1 : 0);
}
main().catch(e => { console.error(e); process.exit(2); });
