/* Ask: a question in plain words, answered from the figures this person's own view already holds.

   Matt, 2026-12-13: "fully AI-driven business intelligence dashboard", "easy to digest".

   The sheet of facts is built here, in the page, from the same engine every tile reads (query.js), so a level sees
   answers from its own figures and nothing above them, and an answer can never disagree with the page beside it.
   The portal passes the question and the sheet to a model that runs inside Cloudflare, next to the store, and
   keeps none of it (tenant/portal/functions/ask.js). The model is told to answer only from the sheet. The answer is
   printed as text, never as markup, with the figures it was given a tap away so anyone can check it.

   Only a Hub served by the portal has Ask: a demo has no one to ask. */
import * as F from './fmt.js';
import { esc, icon } from './icons.js';

const r0 = v => (Number.isFinite(v) ? Math.round(v * 100) / 100 : null);
const PERIODS = [['month', m => F.monthName(m, true)], ['ytd', m => `${m.slice(0, 4)} year to date, through ${F.monthName(m, true)}`], ['ttm', m => `the 12 months ending ${F.monthName(m, true)}`]];
const UNIT = { usd: 'money', pct: 'percent', num: 'count', days: 'days', x: 'ratio' };

export const available = s => !!(s && s.tenant && typeof s.tenant.signout === 'string' && /^\/[A-Za-z0-9/_-]*$/.test(s.tenant.signout));

/* everything the page could show this person, as plain named figures */
export function facts(ctx) {
  const q = ctx.q, s = ctx.s, m = q.view.month, meta = q.data.meta || {};
  const out = { company: (s.data.brand && s.data.brand.name) || meta.company || '', currency: meta.currency || 'USD',
    latestMonth: F.monthName(m, true), booksReconciledThrough: meta.closedThrough ? F.monthName(meta.closedThrough, true) : 'not stated',
    viewingAs: s.role && s.role.name, figures: [], byMonth: [], statement: [], balances: [] };
  let ids = []; try { ids = q.kpiIds(); } catch (e) { /* none */ }
  for (const [basis, label] of PERIODS) for (const id of ids) {
    try {
      const k = q.kpi(id, basis, m);
      if (k && Number.isFinite(k.value)) out.figures.push({ figure: k.label, period: label(m), value: r0(k.value), kind: UNIT[k.display] || k.display, ...(k.note ? { note: k.note } : {}) });
    } catch (e) { /* a figure this view does not resolve */ }
  }
  const months = q.months.slice(-13);
  for (const mm of months) {
    const row = { month: F.monthName(mm, true), revenue: r0(q.revenue([mm])), directCost: r0(q.cost([mm])) };
    if (!q.unitScoped) row.netIncome = r0(q.sum('ni', [mm]));
    out.byMonth.push(row);
  }
  if (!q.unitScoped && s.statement) {
    const w = q.window('ytd', m), ya = q.yearAgoWindow('ytd', m);
    for (const l of s.statement.pl || []) {
      const v = q.sum(l.id, w), p = q.sum(l.id, ya);
      if (v || p) out.statement.push({ line: l.name, thisYearToDate: r0(v), sameMonthsLastYear: r0(p) });
    }
    for (const l of s.statement.bs || []) { const v = q.bal(l.id, m); if (v) out.balances.push({ line: l.name, at: `end of ${F.monthName(m, true)}`, value: r0(v) }); }
  }
  /* A client whose books are not connected has no revenue, cost, profit or cash to speak of. A sheet of zeros would
     be read as "you made nothing", so the money is left out and the sheet says why (found on True North, 2026-12-14:
     asked about revenue, the answer listed $0 for every month). What they do have, their work, stays. */
  if (out.byMonth.every(r => !r.revenue && !r.directCost) && !out.statement.length && !out.balances.length) {
    out.books = 'The accounting books are not connected yet, so there are no revenue, cost, profit, margin or cash figures. Say so plainly if asked about any of them, and say what is known instead.';
    out.byMonth = []; out.statement = []; out.balances = []; delete out.booksReconciledThrough;   // emptied, never removed: the panel reads their lengths
    out.figures = out.figures.filter(x => x.value !== 0);
  }
  /* the units of work this person may see (jobs, stores, campuses), their own facts for the latest month and the year */
  try {
    const word = (q.ind.unit && q.ind.unit.many) || 'units', w = q.window('ytd', m);
    const rows = q.unitRows(m).map(u => {
      const f = Object.fromEntries(Object.entries(u.f || {}).filter(([, v]) => typeof v === 'number' && v).map(([k, v]) => [k, r0(v)]));
      const rev = (() => { try { return r0(q.factSum('rev', w, [u])); } catch (e) { return null; } })();
      return { name: u.short || u.name, ...(u.status ? { status: u.status } : {}), ...(u.owner ? { ledBy: u.owner } : {}), ...(rev ? { revenueThisYearToDate: rev } : {}), latestMonth: f };
    });
    /* biggest first, by revenue where there is any and by its largest figure (a contract's value) where there is none,
       so what is cut from a long list is the small end */
    const size = u => u.revenueThisYearToDate || Math.max(0, ...Object.values(u.latestMonth || {}));
    rows.sort((a, b) => size(b) - size(a));
    if (rows.length) { out.unitsAreCalled = word; out.units = rows.slice(0, 24); if (rows.length > 24) out.unitsNotListed = rows.length - 24; }
  } catch (e) { /* no units in this view */ }
  /* keep the sheet inside what the portal reads at once */
  while (JSON.stringify(out).length > 15000 && out.units && out.units.length > 4) out.units = out.units.slice(0, Math.floor(out.units.length * .7));
  if (JSON.stringify(out).length > 15000) { delete out.units; if (out.balances) out.balances = out.balances.slice(0, 8); }
  return out;
}

function starters(ctx, f) {
  const has = name => f.figures.some(x => x.figure === name);
  /* with no books connected there is nothing to say about money, so the suggestions are about the work the page
     does hold (seen on True North's panel, 2026-12-14: it offered "Where is most of my money going?") */
  if (f.books) {
    const many = f.unitsAreCalled || 'work', first = f.figures[0] && f.figures[0].figure;
    return [f.units && f.units.length > 1 ? `Which of my ${many} are the largest?` : '', first ? `How much is ${first.toLowerCase()} right now?` : '',
      f.units && f.units.length > 1 ? `How many ${many} do I have, and who leads them?` : '', 'What can you tell me so far?'].filter(Boolean).slice(0, 4);
  }
  const list = ['How does this year compare with last year?', 'Which month was my best, and my worst?'];
  if (has('Days of cash')) list.push('How much cash do I have, and how long would it last?');
  if (f.units && f.units.length > 1) list.push(`Which of my ${f.unitsAreCalled} brought in the most?`);
  list.push('Where is most of my money going?');
  return list.slice(0, 4);
}

/* Elevate AI: the helper on the page, drawn the way the "What we are building" deck shows it (slide 12, Matt,
   2026-12-14: "there is an image in the presentation that shows how i want the AI button and interface to look
   like"). A small chat window in the bottom right corner of the dashboard: a dark-to-teal header with a gold dot
   and the name, the person's question in a teal bubble on the right, the answer in a grey bubble on the left, and
   a pill to type in that says "Ask about this page". Closed, it is a pill in the same corner. It wears Elevate's
   own colours on every client's dashboard, since it is Elevate's helper and not part of the client's brand. On a
   phone it is the same window as a sheet from the bottom, opened from the header. The talk is kept for as long as
   the page is open and no longer. */
let ctxNow = null, busy = false, talk = [];
const phone = () => document.documentElement.hasAttribute('data-phone');
export const keep = ctx => {
  ctxNow = ctx;
  let b = document.getElementById('eai-launch');
  if (!available(ctx.s)) { if (b) b.remove(); return; }
  if (b) return;
  b = document.createElement('button'); b.id = 'eai-launch'; b.type = 'button'; b.setAttribute('aria-label', 'Open Elevate AI');
  b.innerHTML = '<i></i><span>Elevate AI</span>';
  b.addEventListener('click', open);
  document.body.appendChild(b);
};

function close() { const w = document.getElementById('askbox'); if (w) w.remove(); document.documentElement.removeAttribute('data-eai'); document.removeEventListener('keydown', onKey); }
function onKey(ev) { if (ev.key === 'Escape') close(); }
const pageName = () => { const h = document.querySelector('#page .cm-h1, #page .page-title, #page h1, .ph-hero .ph-label'); return h ? h.textContent.replace(/\s+/g, ' ').trim().slice(0, 80) : ''; };

export function open() {
  if (!ctxNow || document.getElementById('askbox')) return;
  const f = facts(ctxNow);
  const w = document.createElement('div'); w.id = 'askbox'; w.setAttribute('role', 'dialog'); w.setAttribute('aria-label', 'Elevate AI');
  w.innerHTML = `<div class="ask-back" data-ask="close"></div>
    <div class="ask-card">
      <header class="eai-hd"><i></i><b>Elevate AI</b><button type="button" data-ask="close" aria-label="Close">${icon('close', 16)}</button></header>
      <div class="eai-bd" aria-live="polite"></div>
      <div class="ask-chips">${starters(ctxNow, f).map(t => `<button type="button" data-ask="chip">${esc(t)}</button>`).join('')}</div>
      <form class="ask-form">
        <input id="ask-q" type="text" maxlength="300" autocomplete="off" spellcheck="true" enterkeyhint="send" placeholder="Ask about this page" aria-label="Your question">
        <button class="ask-go" type="submit" aria-label="Ask">${icon('arrow', 16)}</button></form>
      <details class="ask-facts"><summary>What it reads</summary>
        <p>Only the figures on your own pages, as of ${esc(f.latestMonth)}: ${f.figures.length} headline figures, ${f.byMonth.length} months${f.statement.length ? `, ${f.statement.length} statement lines` : ''}${f.units ? `, ${f.units.length} ${esc(f.unitsAreCalled)}` : ''}. The question and these figures are read once, inside our own hosting, and are not kept or used to train anything. Written by a computer: check a number against its page before you act on it.</p></details>
    </div>`;
  document.body.appendChild(w); document.documentElement.setAttribute('data-eai', '1');
  const input = w.querySelector('#ask-q'), bd = w.querySelector('.eai-bd'), chips = w.querySelector('.ask-chips');
  const say = (cls, text) => { const p = document.createElement('p'); p.className = cls; p.textContent = text; bd.appendChild(p); bd.scrollTop = bd.scrollHeight; return p; };
  if (talk.length) { for (const [cls, text] of talk) say(cls, text); chips.hidden = true; }
  else say('eai-a eai-hello', `Hello${ctxNow.s.user && ctxNow.s.user.first ? ', ' + ctxNow.s.user.first : ''}. Ask me about the figures on your pages.`);
  const ask = async text => {
    const q = String(text || '').trim();
    if (q.length < 3 || busy) return;
    busy = true; input.value = ''; w.classList.add('busy'); chips.hidden = true;
    say('eai-q', q); talk.push(['eai-q', q]);
    const wait = say('eai-a ask-wait', 'Reading your figures');
    let answer = '', ok = false;
    try {
      const sheet = facts(ctxNow), on = pageName(); if (on) sheet.pageOpen = on;
      const r = await fetch('/ask', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ q, facts: sheet }) });
      const d = await r.json().catch(() => ({}));
      ok = !!(r.ok && d.ok); answer = ok ? d.answer : (d.why || (r.status === 401 ? 'Your sign-in has ended. Sign in again to ask.' : 'The answer did not come back. Try again.'));
    } catch (e) { answer = 'The answer did not come back. Check your connection and try again.'; }
    busy = false; w.classList.remove('busy'); wait.remove();
    const cls = ok ? 'eai-a ask-a' : 'eai-a ask-a ask-no';
    say(cls, answer); talk.push([cls, answer]); if (talk.length > 40) talk = talk.slice(-40);
    if (!phone()) input.focus();
  };
  w.addEventListener('click', ev => {
    const t = ev.target.closest('[data-ask]'); if (!t) return;
    if (t.dataset.ask === 'close') close(); else if (t.dataset.ask === 'chip') ask(t.textContent);
  });
  w.querySelector('.ask-form').addEventListener('submit', ev => { ev.preventDefault(); ask(input.value); });
  document.addEventListener('keydown', onKey);
  if (!phone()) setTimeout(() => input.focus(), 30);
}
