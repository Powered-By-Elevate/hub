/* The sheet of facts Elevate AI answers from: everything a view could show its person, as plain named figures.
   Built from the same engine every tile reads (query.js), and from nothing that needs a page, so the dashboard
   builds it in the browser (ask.js) and the portal builds the same sheet on the server for an outside assistant
   the owner has connected (tenant/portal/functions/_mcp.js). One sheet, so the two can never disagree. */
import * as F from './fmt.js';

const r0 = v => (Number.isFinite(v) ? Math.round(v * 100) / 100 : null);
const PERIODS = [['month', m => F.monthName(m, true)], ['ytd', m => `${m.slice(0, 4)} year to date, through ${F.monthName(m, true)}`], ['ttm', m => `the 12 months ending ${F.monthName(m, true)}`]];
const UNIT = { usd: 'money', pct: 'percent', num: 'count', days: 'days', x: 'ratio' };

/* everything the page could show this person, as plain named figures */
export function sheet(q, s) {
  const m = q.view.month, meta = q.data.meta || {};
  const closed = meta.closedThrough || '', isOpen = !!(closed && m > closed);
  const out = { company: (s.data.brand && s.data.brand.name) || meta.company || '', currency: meta.currency || 'USD',
    latestMonth: F.monthName(m, true),
    ...(isOpen ? { latestMonthStatus: q.openWord(m), lastFinishedMonth: F.monthName(closed, true) } : {}),
    booksReconciledThrough: closed ? F.monthName(closed, true) : 'not stated',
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
    if (closed && mm > closed) row.status = q.openWord(mm);
    out.byMonth.push(row);
  }
  /* best and worst month worked out here, over the same twelve months the charts draw: the model picked the wrong
     row from a list of thirteen (Momo, 2026-12-15) */
  /* an open month is not a worst month: it has only part of its bookings in */
  const last12 = out.byMonth.filter(r => !r.status).slice(-12), pick = (key, dir) => last12.filter(r => Number.isFinite(r[key]))
    .reduce((a, r) => (!a || (dir > 0 ? r[key] > a[key] : r[key] < a[key]) ? r : a), null);
  if (last12.length >= 3) {
    const of = key => { const hi = pick(key, 1), lo = pick(key, -1); return hi && lo ? { highest: { month: hi.month, value: hi[key] }, lowest: { month: lo.month, value: lo[key] } } : null; };
    const bw = { over: 'the last 12 finished months', revenue: of('revenue'), ...(!q.unitScoped ? { netIncome: of('netIncome') } : {}) };
    if (bw.revenue) out.bestAndWorstMonth = bw;
  }
  if (!q.unitScoped && s.statement) {
    const w = q.window('ytd', m), ya = q.sameMonthsLastYear('ytd', m);
    for (const l of s.statement.pl || []) {
      const v = q.sum(l.id, w), p = ya.length ? q.sum(l.id, ya) : 0;
      if (v || p) out.statement.push({ line: l.name, thisYearToDate: r0(v), ...(ya.length ? { sameMonthsLastYear: r0(p) } : {}) });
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
