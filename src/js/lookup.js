/* The lookup behind Elevate AI: every list a dashboard holds, as named tables a question can be asked of.

   Matt, 2026-12-23, on whether Elevate AI can "answer anything regarding information on the dashboard": it could not. The
   sheet (sheet.js) is a summary, so one job's change orders or one vendor's charges never reached the answer. Now a
   question takes two steps. The model is shown this file's list of tables (names and columns, a few example values) and
   says which rows it needs. The page finds them here, adds up what was asked, and sends only those with the question.

   Nothing is worked out by the model that can be worked out here: filters, sums, averages, counts and rankings are plain
   code over the same data the pages draw, so an answer agrees with its page. A table is offered only when this person has
   the page that shows it. Card numbers, ids and web addresses never leave the page. */
import * as F from './fmt.js';
import { readMarketing } from './mktmath.js';
import { measure, live } from './staymath.js';

const r2 = v => Math.round(v * 100) / 100;
const words = k => String(k).replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_-]+/g, ' ').toLowerCase();
const FACT = { rev: 'revenue', cor: 'direct cost', gm: 'gross margin percent', margin: 'margin percent', pct: 'percent complete', estCost: 'estimated cost at completion', cost: 'cost to date', earned: 'earned to date', billed: 'billed to date', contract: 'contract value',
  foodUsd: 'food cost dollars', laborUsd: 'labor cost dollars', splh: 'sales per labor hour', turns: 'table turns', hours: 'labor hours', conv: 'conversion percent' };
/* measured over a month, so a single month's figure says which month it is */
const FLOW = /^(revenue|direct cost|net sales|units sold|visitors|covers|units produced|scrap units|hours run|hours available|loads|miles|linehaul revenue|fuel|maintenance|new arr|churned arr|patient visits|jobs delivered|labor hours|food cost dollars|labor cost dollars)$/;
const clean = o => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== '' && !(typeof v === 'number' && !Number.isFinite(v))));
const cap = (v, n = 90) => (typeof v === 'string' && v.length > n ? v.slice(0, n - 1).trimEnd() + '…' : v);

const BOOKS = /^fin-(dash|pl|statements|margin|cash|balance)/;   // a person with only their own card has no books
const COSTS = ['cor', 'oh', 'dep', 'int'];   // every cost line once: overhead is already the sum of its own lines
export function tables(q, s) {
  const d = q.data, out = [], pages = new Set(s.pages().map(p => p.id)), can = re => [...pages].some(p => re.test(p));
  /* no currency, no tables: nearly every one holds money. The whole company's own lists go to those who see all of it */
  const role = s.role || {}, all = role.scope === 'all' && role.money === 'full'; if (role.money === 'none') return [];
  const seen = new Set();
  const add = (name, about, rows, from) => { if (from) seen.add(from); rows = (rows || []).filter(Boolean).map(clean); if (rows.length) out.push({ name, about, rows }); };
  const safe = f => { try { f(); } catch (e) { /* a part this company does not have */ } };
  const unit = id => { const u = (d.units || []).find(x => x.id === id); return u ? u.name || u.short : undefined; };
  const word = (q.ind.unit && q.ind.unit.many) || 'units', one = (q.ind.unit && q.ind.unit.one) || 'unit';
  const label = k => { const m = (q.ind.measures || []).find(x => x.id === k); return FACT[k] || (m ? m.name.toLowerCase() + (m.unit === 'pct' && !/percent|rate/i.test(m.name) ? ' percent' : '') : words(k)); };
  const months = q.months.filter(m => m <= q.view.month), yr = q.view.month.slice(0, 4), prev = String(Number(yr) - 1);

  /* the books */
  safe(() => {
    if (q.unitScoped || !s.statement || !(d.pl || []).length || !can(BOOKS)) return;
    const pl = s.statement.pl || [], has = pl.filter(l => months.some(m => Math.abs(q.sum(l.id, [m])) > .005));
    add('profit and loss', 'what came in and every kind of cost (payroll, rent, insurance and so on) for the whole company by month, with the plan where there is one', months.flatMap(m => { const rev = q.sum('rev', [m]), ly = String(Number(m.slice(0, 4)) - 1) + m.slice(4), was = q.months.includes(ly);
      const spent = COSTS.reduce((t, id) => t + q.sum(id, [m]), 0), before = was ? COSTS.reduce((t, id) => t + q.sum(id, [ly]), 0) : 0;
      return (spent ? [{ month: m, line: 'Total costs (everything spent)', amount: r2(spent), 'same month last year': was ? r2(before) : undefined, 'percent of revenue': rev ? r2(spent / rev * 100) : undefined }] : []).concat(has.map(l => { const b = q.sum(l.id, [m], q.scopeEntities, 'bud'), v = q.sum(l.id, [m]); return { month: m, line: l.name, amount: r2(v), plan: b ? r2(b) : undefined, 'same month last year': was ? r2(q.sum(l.id, [ly])) : undefined, 'percent of revenue': rev && l.id !== 'rev' ? r2(v / rev * 100) : undefined }; })); }));
    /* the whole company on one row a month, so "best month for margin" is a sort and not a sum across lines */
    const share = (v, rev) => (rev ? r2(v / rev * 100) : undefined);
    add('company by month', 'the company as a whole, one row a month: use this for best or worst months, margins and growth', months.map(m => { const v = id => q.sum(id, [m]), rev = v('rev'), some = id => has.some(l => l.id === id), ly = String(Number(m.slice(0, 4)) - 1) + m.slice(4), was = q.months.includes(ly) ? q.sum('rev', [ly]) : 0;
      return { month: m, revenue: r2(rev), 'direct cost': some('cor') ? r2(v('cor')) : undefined, 'total costs': r2(COSTS.reduce((t, id) => t + v(id), 0)) || undefined, 'gross profit': some('gp') ? r2(v('gp')) : undefined, 'gross margin percent': some('gp') && some('cor') ? share(v('gp'), rev) : undefined, 'net income': some('ni') ? r2(v('ni')) : undefined, 'net margin percent': some('ni') ? share(v('ni'), rev) : undefined, 'revenue growth on last year percent': was ? r2((rev - was) / was * 100) : undefined }; }));
    if ((d.bs || []).length && can(/^fin-(balance|statements)/)) { const bs = s.statement.bs || [];
      add('balance sheet', 'every line of the balance sheet at the end of each month', months.flatMap(m => bs.map(l => { const v = q.bal(l.id, m); return v ? { month: m, line: l.name, balance: r2(v) } : null; }))); }
    if (can(/^fin-(cash|statements)/)) add('cash flow', 'cash in and out by month', (d.cash || []).filter(r => r.m <= q.view.month).map(r => ({ month: r.m, 'from operations': r.operating, 'from investing': r.investing, 'from financing': r.financing, 'cash at month end': r.balance })));
  });
  if ((d.entities || []).length > 1 && !q.unitScoped && can(BOOKS)) safe(() => add('companies by month', 'revenue, direct cost and net income of each company or location by month', months.slice(-24).flatMap(m => q.scopeEntities.map(e => { const x = d.entities.find(y => y.id === (e.id || e)); return { month: m, company: x && x.name, revenue: r2(q.sum('rev', [m], [e])), 'direct cost': r2(q.sum('cor', [m], [e])), 'net income': r2(q.sum('ni', [m], [e])) }; }))));

  /* the work: one row each as it stands, then the same by month */
  safe(() => {
    if (((d.stays || {}).properties || []).length) { seen.add('unitFacts'); return; }   // a host's units are its rentals, read from the bookings below
    const units = q.units || [], alone = `in ${F.monthName(q.view.month, true)}`, y = months.filter(m => m.startsWith(yr)), py = y.map(m => prev + m.slice(4)).filter(m => q.months.includes(m));
    const keys = [...new Set((d.unitFacts || []).map(f => f.k))], fact = (u, m) => Object.fromEntries(keys.map(k => [label(k), q.fact(u.id, k, m)]));
    /* what the pages work out from those figures, worked out the same way: margin (finance.js), and for a job its billing
       position and where its cost is heading (ops.js) */
    const both = keys.includes('rev') && keys.includes('cor'), gm = (r, c) => (r ? r2((r - c) / r * 100) : undefined);
    const job = u => { const f = k => q.fact(u.id, k, q.view.month), con = f('contract'), e = f('earned'), b = f('billed'), c = f('cost'), est = f('estCost'), pc = (f('pct') || 0) / 100; if (!con || !est) return {};
      const proj = pc > .05 ? (c || 0) / pc : est; return { 'left to earn': r2(con - (e || 0)), 'billed ahead of work (negative is work not billed)': r2((b || 0) - (e || 0)), 'expected profit': r2(con - est), 'expected margin percent': r2((con - est) / con * 100), 'cost heading over estimate (negative is under)': r2(proj - est) }; };
    add(word, `every ${one} as of ${F.monthName(q.view.month, true)}`, units.map(u => { const p = q.system(u.id);
      return { name: u.name || u.short, status: u.status, 'led by': u.owner, company: (d.entities || []).length > 1 ? ((d.entities.find(e => e.id === u.entity) || {}).name) : undefined, type: u.format, place: u.place, seats: u.seats, started: u.started, finish: u.finish, ...Object.fromEntries(Object.entries(fact(u, q.view.month)).map(([k, v]) => [FLOW.test(k) ? `${k} ${alone}` : k, v])),
        ...Object.fromEntries(keys.filter(k => k !== 'rev' && FLOW.test(label(k))).map(k => [`${label(k)} this year to date`, r2(q.factSum(k, y, [u]))]).filter(([, v]) => v)),
        ...(keys.includes('rev') ? { 'revenue this year to date': r2(q.factSum('rev', y, [u])), 'revenue same months last year': py.length ? r2(q.factSum('rev', py, [u])) : undefined, ...(() => { const a = q.factSum('rev', y.slice(-py.length || undefined), [u]), b = py.length ? q.factSum('rev', py, [u]) : 0; return b ? { 'revenue change on last year': r2(a - b), 'revenue growth on last year percent': r2((a - b) / b * 100) } : {}; })(), ...(both ? { 'gross margin percent this year to date': gm(q.factSum('rev', y, [u]), q.factSum('cor', y, [u])) } : {}) } : {}), ...job(u),
        ...(p ? { 'open rfis': (p.rfis || []).filter(r => /open|draft/i.test(r.status || '')).length, 'open change events': (p.changeEvents || []).filter(r => /open|pending/i.test(r.status || '')).length } : {}) }; }), 'units');
    if (keys.length) add(`${word} by month`, `the same figures for every ${one}, month by month`, months.flatMap(m => units.map(u => { const f = clean(fact(u, m)); return Object.values(f).some(Boolean) ? { month: m, name: u.name || u.short, ...f, ...(both && !keys.includes('gm') ? { 'gross margin percent': gm(f.revenue, f['direct cost'] || 0) } : {}) } : null; })), 'unitFacts');
  });

  /* what the job management system sent, all the jobs together */
  safe(() => {
    if (!d.systems) return; seen.add('systems');
    const of = (k, f) => (q.units || []).flatMap(u => { const p = q.system(u.id); return ((p && p[k]) || []).map(r => ({ [one]: u.name || u.short, ...f(r) })); });
    const late = (r, done) => (r.due && r.due < today && !done ? 'yes' : 'no'), today = (d.fit && d.fit.asOf) || new Date().toISOString().slice(0, 10);
    add('rfis', 'requests for information on every job', of('rfis', r => ({ number: r.number, subject: cap(r.subject), status: r.status, due: r.due, 'past due': late(r, !/open/i.test(r.status || '')), 'waiting on': cap((r.court || []).join(', '), 120) })));
    add('submittals', 'submittals on every job', of('submittals', r => ({ number: r.number, title: cap(r.title), status: r.status, closed: r.closed ? 'yes' : 'no', due: r.due, 'past due': late(r, r.closed) })));
    add('change events', 'possible changes, before they are change orders', of('changeEvents', r => ({ number: r.number, title: cap(r.title), status: r.status, made: r.made })));
    add('change orders', 'change orders with their amounts', of('changeOrders', r => ({ number: r.number, title: cap(r.title), status: r.status, amount: r.total })));
    add('commitments', 'subcontracts and purchase orders, with the vendor', of('commitments', r => ({ number: r.number, title: cap(r.title), vendor: r.vendor, status: r.status, amount: r.total })));
    add('schedule', 'schedule tasks. days late is against the baseline', of('tasks', r => ({ task: cap(r.name), start: r.start, finish: r.finish, 'baseline finish': r.baseline, 'days late': r.slip, 'percent done': r.pct, done: r.done ? 'yes' : 'no', milestone: r.milestone ? 'yes' : 'no' })));
    add('project team', 'who is on each job', of('team', r => ({ person: r.name, role: r.role, company: r.company })));
    add('photos', 'photo albums on each job', of('photos', r => ({ album: r.album, photos: r.count, updated: r.updated })));
  });

  /* people */
  const p = d.people || {}, h = p.hr || {};
  if (can(/^hr-/)) safe(() => {
    add('people', 'everyone on the roster', (h.roster || []).map(r => ({ name: r.n, department: r.d, title: r.t, type: r.ty, started: r.s, location: r.loc, manager: r.mgr || 'Leadership', status: r.st, 'time off hours left': r.pto })));
    add('departments', 'people, cost and turnover by department', (p.departments || []).map(r => ({ department: r.name, people: r.fte, cost: r.cost, 'open roles': r.open, 'turnover percent': r.turnover })));
    add('headcount by month', 'people employed, joined and left', (p.history || []).map(r => ({ month: r.m, people: r.head, joined: r.joined, left: r.left })));
    add('open roles', 'jobs being hired for', ((h.hiring || {}).reqs || p.roles || []).map(r => ({ title: r.t || r.title, department: r.d || r.dept, 'days open': r.days, applicants: (r.stages || [])[0], 'found through': r.src })));
    add('new hires', 'people being onboarded', ((h.hiring || {}).onboarding || []).map(r => ({ name: r.n, title: r.t, department: r.d, starts: r.s, 'steps done': r.done })));
    const t = h.timeoff || {};
    add('time off', 'time off asked for and time off now', [...(t.pending || []).map(r => ({ name: r.n, department: r.d, kind: r.k, from: r.from, to: r.to, days: r.days, state: 'waiting for approval' })), ...(t.out || []).map(r => ({ name: r.n, department: r.d, kind: r.k, from: r.from, to: r.to, state: 'approved' }))]);
    add('time off balances', 'hours owed by department', (t.balances || []).map(r => ({ department: r.d, 'average hours': r.avg, liability: r.liability, 'percent used': r.used })));
    const c = h.compliance || {};
    add('expiring certificates', 'licenses and certificates about to lapse', (c.expiring || []).map(r => ({ name: r.n, department: r.d, certificate: r.c, due: r.due })));
    add('training', 'required courses and how many finished them', (c.courses || []).map(r => ({ course: r.c, 'percent complete': r.pct, due: r.due })));
    add('compliance gaps', 'paperwork missing', (c.gaps || []).map(r => ({ gap: r.k, people: r.n })));
    add('timesheets', 'hours for the current pay period', ((h.attendance || {}).cards || []).map(r => ({ name: r.n, department: r.d, manager: r.mgr, 'regular hours': r.reg, 'overtime hours': r.ot, approved: r.approved ? 'yes' : 'no', problems: (r.exc || []).join(', ') || 'none' })));
    const y = h.payroll || {};
    add('payroll run', 'the next payroll', y.gross ? [{ 'run by': y.runBy, payday: y.payday, people: y.people, gross: y.gross, 'net pay': y.net, 'employer taxes': y.taxesEr, 'total debit': y.debit }] : []);
    add('payroll changes', 'people whose pay moved since the last run', (y.variances || []).map(r => ({ name: r.n, department: r.d, kind: r.k, why: r.why, 'last pay': r.last, 'this pay': r.now })));
    add('approvals waiting', 'requests waiting on someone', (h.inbox || []).map(r => ({ kind: r.kind, who: r.who, what: r.what, 'waiting on': r.route, 'days waiting': r.age })));
    add('reviews', 'performance reviews finished, percent', ((h.reviews || {}).byDept || []).map(r => ({ department: r.d, 'self review percent': r.self, 'manager review percent': r.mgr })));
  });
  seen.add('people');

  /* chasing, spending, papers, marketing, stays */
  if (can(/pipeline|^bd|sales/)) safe(() => { const w = d.pipeline || {};
    add('pipeline', 'possible work still open. weighted allows for the chance of winning', (w.rows || []).map(r => ({ name: r.name, stage: r.stage, value: r.value, weighted: r.weighted, 'chance percent': r.weight ? r2(r.weight * 100) : undefined, 'led by': r.owner, source: r.source, 'expected to close': r.close, 'days open': r.age })));
    add('pipeline won and lost', 'possible work that closed', (w.closed || []).map(r => ({ month: r.m, result: r.won ? 'won' : 'lost', value: r.value, 'led by': r.owner, source: r.source, reason: r.why })));
    add('pipeline by person', 'each person’s record', (w.owners || []).map(r => ({ name: r.name, open: r.open, 'open value': r.openValue, weighted: r.weighted, won: r.won, lost: r.lost, 'won value': r.wonValue, 'win rate percent': r.winRate }))); });
  seen.add('pipeline');
  if (can(/^fin-spend/)) safe(() => { const w = d.spend || {};
    add('card charges', 'every card charge', (w.tx || []).map(r => ({ date: r.d, merchant: r.merchant, amount: r.amt, category: r.cat, person: r.who, department: r.dept, place: r.place, 'has receipt': r.receipt ? 'yes' : 'no' })));
    add('cards', 'company cards and their limits', (w.cardList || []).map(r => ({ card: r.name, person: r.who, kind: r.physical ? 'physical' : 'virtual', 'monthly limit': r.limit }))); });
  seen.add('spend');
  if (can(/^doc/)) safe(() => { const w = d.docs || {};
    add('documents', 'files, newest first', [...(w.recent || []), ...(w.folders || []).flatMap(f => (f.docs || []).map(x => ({ ...x, unitName: f.unitName, disc: f.disc })))].filter((x, i, a) => a.findIndex(y => y.name === x.name) === i).map(r => ({ name: cap(r.name, 120), [one]: r.unitName, folder: r.disc, 'saved by': r.by, date: r.when })));
    add('document folders', 'how many files each folder holds', (w.folders || []).map(r => ({ [one]: r.unitName, folder: r.disc, files: r.n, megabytes: r.size, updated: r.updated }))); });
  seen.add('docs');
  if (can(/^mkt-/)) safe(() => { const k = d.mkt; if (!k) return; const ch = id => ((k.channels || []).find(c => c.id === id) || {}).name, L = k.lead[1], W = k.won[1], up = r => r.m <= q.view.month;
    add('marketing by month', `spend, ${L} and ${W} by channel`, (k.monthly || []).filter(up).map(r => ({ month: r.m, channel: ch(r.c), spend: r.spend, [L]: r.leads, [W]: r.won, 'sales from them': r.value })));
    const y = readMarketing(k, months.filter(m => m.startsWith(yr)));
    add('ad campaigns', 'each campaign this year to date', y.campaigns.map(c => ({ campaign: c.name, channel: c.on, spend: r2(c.spend), [L]: c.leads, 'cost for each': c.perLead === null ? undefined : r2(c.perLead) })));
    if (k.search) { add('google searches', 'where the company shows up. position 1 is the top', (k.search.terms || []).map(r => ({ search: r.q, 'position now': r.now, 'position before': r.was }))); add('website pages', 'visits from Google this year', y.search.pages.map(r => ({ page: r.name, visits: r.visits, [L]: r.leads })));
      add('google by month', 'times shown and clicked', (k.search.monthly || []).filter(up).map(r => ({ month: r.m, shown: r.shown, clicks: r.clicks }))); }
    if (k.social) { const nm = id => (k.social.accounts.find(a => a.id === id) || {}).name; add('social media by month', 'each account', (k.social.monthly || []).filter(up).map(r => ({ month: r.m, account: nm(r.a), followers: r.followers, 'new followers': r.gained, posts: r.posts, reach: r.reach, actions: r.acts })));
      add('social posts', 'recent posts', (k.social.posts || []).map(r => ({ account: nm(r.a), post: cap(r.text, 140), reach: r.reach, actions: r.acts }))); }
    if (k.email) add('email marketing by month', 'the email list', (k.email.monthly || []).filter(up).map(r => ({ month: r.m, 'people on the list': r.people, joined: r.joined, left: r.left, sent: r.sent, opened: r.opened, clicked: r.clicked, sales: r.value }))); });
  seen.add('mkt');
  safe(() => { const st = d.stays; if (!st) return; seen.add('stays'); if (!can(/^stay/)) return; const nm = id => ((st.properties || []).find(x => x.id === id) || {}).name;
    /* counted on the nights stayed, as the pages count it, so a stay across two months is split and a cancelled one is not in it */
    const ms = [...new Set((st.bookings || []).filter(live).flatMap(b => [b.in.slice(0, 7), b.out.slice(0, 7)]))].sort(), next = m => (m.slice(5) === '12' ? `${Number(m.slice(0, 4)) + 1}-01` : `${m.slice(0, 5)}${String(Number(m.slice(5)) + 1).padStart(2, '0')}`);
    add('rentals by month', 'bookings (what guests paid for the nights in that month), nights and occupancy of each rental. use this for any total or ranking of rentals. months ahead hold only what is booked so far', ms.flatMap(m => (st.properties || []).map(p => { const v = measure(st, [p], Date.parse(m + '-01'), Date.parse(next(m) + '-01')); return v.nights ? { month: m, rental: p.name, bookings: r2(v.gross), 'nights booked': v.nights, 'occupancy percent': Number.isFinite(v.occ) ? r2(v.occ * 100) : undefined, 'nightly rate': v.adr ? r2(v.adr) : undefined } : null; })));
    add('stays', 'one row for each guest stay. use this to find a guest or an arrival, never for totals', (st.bookings || []).filter(live).map(b => ({ rental: nm(b.p), guest: b.guest, arrives: b.in, leaves: b.out, nights: b.in && b.out ? Math.round((Date.parse(b.out) - Date.parse(b.in)) / 864e5) : undefined, amount: b.gross, payout: b.payout, site: b.ch, status: b.status || b.st })));
    add('rental profit by month', 'income, costs and profit of each rental', (((st.profit || {}).rows) || []).flatMap(r => Object.entries(r.months || {}).map(([m, v]) => ({ month: m, rental: nm(r.p), income: v.income, costs: v.costs, profit: v.net })))); });
  if (can(BOOKS) && all) safe(() => { add('owners', 'who owns the company', (d.owners || []).map(o => ({ owner: o.name, 'share percent': o.share }))); add('payees', 'who was paid by check or transfer, by year', (d.payees || []).map(r => ({ 'paid to': r.name, 'for': r.kind, year: r.year, paid: r.paid, 'w-9 on file': r.w9 ? 'yes' : 'no' }))); });

  /* anything else a client's software sends: read as it is, so a new list is answerable the day it arrives */
  const HIDE = /^(id|pid|u|e|src|url|href|img|token|last4|email|phone|lat|lng|colou?r|icon|key)$|(id|url|token)$/i;
  if (all) for (const k of Object.keys(d)) if (!['meta', 'entities', 'units', 'pl', 'budget', 'bs', 'cash', 'unitFacts', 'owners', 'payees', 'program', 'brand', 'session'].includes(k) && !seen.has(k)) safe(() => {
    const walk = (o, name) => { if (Array.isArray(o)) { if (o[0] && typeof o[0] === 'object') add(name, `from ${words(k)}`, o.map(r => Object.fromEntries(Object.entries(r).flatMap(([c, v]) => (c === 'u' && unit(v) ? [[one, unit(v)]] : c === 'm' ? [['month', v]] : HIDE.test(c) || (v && typeof v === 'object') ? [] : [[words(c), typeof v === 'boolean' ? (v ? 'yes' : 'no') : cap(v)]]))))); }
      else if (o && typeof o === 'object') for (const [c, v] of Object.entries(o)) walk(v, `${name} ${words(c)}`); };
    walk(d[k], words(k)); });
  return out;
}

const colsOf = t => { const c = {}; for (const r of t.rows) for (const k of Object.keys(r)) if (!(k in c)) c[k] = r[k]; return Object.keys(c); };
/* the list of tables as the model reads it: names, columns, and the values a column takes when there are few */
export function catalog(T) {
  return T.map(t => { const n = t.rows.length;
    return `${t.name} (${n} ${n === 1 ? 'row' : 'rows'}; ${t.about}): ` + colsOf(t).map(c => {
      const v = t.rows.map(r => r[c]).filter(x => x !== undefined), u = [...new Set(v)];
      if (typeof v[0] === 'number') return `${c} [number]`;
      if (/^\d{4}-\d{2}(-\d{2})?$/.test(v[0])) { const s = u.slice().sort(); return `${c} [${String(v[0]).length === 7 ? 'YYYY-MM' : 'YYYY-MM-DD'}, ${s[0]} to ${s[s.length - 1]}]`; }
      return u.length <= 16 && u.join('').length < 260 ? `${c} [${u.join(' | ')}]` : `${c} [text, like ${u.slice(0, 2).map(x => cap(String(x), 40)).join(' | ')}]`;
    }).join('; ');
  }).join('\n');
}

const norm = v => String(v === undefined || v === null ? '' : v).toLowerCase().replace(/[^a-z0-9.%-]+/g, ' ').trim();
const bits = v => norm(v).split(' ').filter(Boolean);
/* the name asked for, or the nearest one: a model writes "job" for "jobs" and "lead" for "led by" */
function near(list, want) {
  const w = norm(want); if (!w) return null;
  if (/^(month|date|year|quarter|when|period)$/.test(w) && !list.some(x => norm(x) === w)) return list.find(x => /^(month|date|starts?|started|due|arrives|made|updated)$/.test(x)) || null;   // never a figure that has the word month in it
  return list.find(x => norm(x) === w) || list.find(x => norm(x).replace(/s$/, '') === w.replace(/s$/, '')) || list.find(x => norm(x).includes(w) || w.includes(norm(x)))
    || list.map(x => [x, bits(w).filter(b => bits(x).some(y => y.startsWith(b.slice(0, 5)))).length]).filter(x => x[1] && x[1] >= bits(w).length / 2).sort((a, b) => b[1] - a[1]).map(x => x[0])[0] || null;
}
const num = v => (typeof v === 'number' ? v : Number(String(v).replace(/[$,%\s]/g, '')));
function test(v, op, x) {
  if (Array.isArray(x)) return op === '!=' || op === 'not in' ? x.every(y => test(v, '!=', y)) : x.some(y => test(v, '=', y));
  if (v === undefined) return op === '!=';
  if (typeof v === 'number') { const n = num(x); if (!Number.isFinite(n)) return false; return op === '>' ? v > n : op === '<' ? v < n : op === '>=' ? v >= n : op === '<=' ? v <= n : op === '!=' ? v !== n : Math.abs(v - n) < .005; }
  const a = norm(v), b = norm(x);
  /* a date or month reads by its beginning, so 2026 is the year and 2026-09 the month */
  if (/^\d{4}-\d{2}/.test(v) && /^\d{4}/.test(b)) { const h = a.slice(0, b.length); return op === '>' ? h > b : op === '<' ? h < b : op === '>=' ? h >= b : op === '<=' ? h <= b : op === '!=' ? h !== b : h === b; }
  if (op === '!=') return a !== b;
  if (op === 'contains') return bits(x).every(w => a.includes(w));
  return a === b;
}
/* what is shown of a long list: a run of months keeps its first and its latest, a ranking keeps both its ends, so "worst"
   can be answered whichever way the list was asked for */
function ends(rows, lim, time, ranked) {
  if (rows.length <= lim) return { rows };
  if (time) return { rows: [rows[0], ...rows.slice(-(Math.max(lim, 13) - 1))], notShown: Math.max(0, rows.length - Math.max(lim, 13)) };
  return { rows: rows.slice(0, lim), ...(ranked ? { atTheOtherEndOfTheRanking: rows.slice(-2).reverse() } : {}), notShown: rows.length - lim };
}
/* whole dollars from a thousand up: a model copies 272,155 rightly and 272154.85 not always (seen 2026-12-24) */
const show = (k, v) => (typeof v === 'number' ? (Math.abs(v) >= 1000 ? Math.round(v) : r2(v)) : /^\d{4}-\d{2}$/.test(v) ? F.monthName(v, true) : v);

const DEAD = /void|cancel|reject|declin|withdrawn|superseded/i, isDead = r => typeof r.status === 'string' && DEAD.test(r.status), asksDead = t => DEAD.test(t || '');
/* one lookup, run. What comes back always says how many rows matched and what they add up to, so nothing is left to add. */
export function run(T, l, text = '') {
  const name = near(T.map(t => t.name), l && l.table), t = T.find(x => x.name === name); if (!t) return null;
  const cols = colsOf(t);
  /* asked to add up "Payroll & benefits", which is a line and not a column: it becomes the filter it was meant to be */
  if (l.calculate) { const fix = []; const calc0 = (Array.isArray(l.calculate) ? l.calculate : [l.calculate]).map(c => { const k = c && c.column; if (!k || cols.some(x => norm(x) === norm(k))) return c;
      const tc = cols.find(x => t.rows.some(r => typeof r[x] === 'string' && !/^\d{4}-/.test(r[x]) && norm(r[x]) === norm(k))); if (!tc) return c; fix.push(k); l = { ...l, where: [...(Array.isArray(l.where) ? l.where : []).filter(w => near(cols, w && w.column) !== tc), { column: tc, op: '=', value: fix.length > 1 ? fix.slice() : k }] };
      return { ...c, column: cols.find(x => typeof t.rows[0][x] === 'number') }; }); l = { ...l, calculate: calc0 }; }
  const W = (Array.isArray(l.where) ? l.where : []).map(w => ({ c: near(cols, w && w.column), op: String((w && w.op) || '=').toLowerCase().replace(/^(==|is|equals)$/, '='), v: w && w.value })).filter(w => w.c && w.v !== undefined && w.v !== null && w.v !== '')
    /* a status nobody asked for is left out: "the biggest change orders" is all of them */
    .filter(w => !(text && w.c === 'status' && w.op === '=' && typeof w.v === 'string' && !/\b(active|current|now|still|underway|going|overdue|past due|late|pending|waiting|live|running|left|outstanding)/i.test(text) && !bits(w.v).some(b => norm(text).includes(b.slice(0, 5)))));
  let rows = t.rows, missed = '';
  /* what was thrown out is left out, and said: the biggest change order named live was a void one (2026-12-24) */
  const dead = asksDead(text) || W.some(w => w.c === 'status' && DEAD.test(String(w.v))) ? [] : rows.filter(isDead);
  if (dead.length) rows = rows.filter(r => !isDead(r));
  for (const w of W) { let hit = rows.filter(r => test(r[w.c], w.op, w.v));
    const text = !Array.isArray(w.v) && w.op === '=' && rows.some(r => typeof r[w.c] === 'string') && !/^\d{4}-\d{2}/.test(rows.find(r => r[w.c] !== undefined)[w.c]);
    if (!hit.length && text) hit = rows.filter(r => test(r[w.c], 'contains', w.v));
    if (!hit.length && text) { const b = bits(w.v).filter(x => x.length > 3), sc = r => b.filter(x => norm(r[w.c]).includes(x)).length, top = Math.max(0, ...rows.map(sc)); if (top) hit = rows.filter(r => sc(r) === top); }
    if (!hit.length) missed = `nothing in ${t.name}${rows === t.rows ? '' : ' that fits the rest'} where ${w.c} ${w.op} ${Array.isArray(w.v) ? w.v.join(' or ') : w.v}`;
    rows = hit; }
  const said = W.map(w => `${w.c} ${w.op} ${Array.isArray(w.v) ? w.v.join(' or ') : show(w.c, w.v)}`).join(', ');
  const out = { from: t.name, ...(said ? { filtered: said } : {}), rowsFound: rows.length, ...(dead.length ? { leftOut: `${dead.length} void, cancelled or rejected` } : {}) }; if (missed) { out.note = missed; return out; }
  const isNum = c => rows.some(r => typeof r[c] === 'number'), calc = Array.isArray(l.calculate) ? l.calculate : l.calculate ? [l.calculate] : [];
  const ag = (how, c, list) => { const v = list.map(r => r[c]).filter(x => typeof x === 'number'); if (how === 'count' || !c) return list.length; if (!v.length) return null; const t = v.reduce((a, b) => a + b, 0);
    return r2(how === 'average' || how === 'avg' ? t / v.length : how === 'max' ? Math.max(...v) : how === 'min' ? Math.min(...v) : t); };
  /* adding every line of a statement together means nothing: revenue is already in gross profit */
  const mixed = /^(profit and loss|balance sheet)$/.test(t.name) && !W.some(w => w.c === 'line');
  const lim = Math.min(40, Math.max(3, Number(l.limit) || 20));   // never one alone: the next two say whether it is close
  const G = (Array.isArray(l.group_by) ? l.group_by : l.group_by ? [l.group_by] : []).map(g => (/^(year|quarter)$/i.test(g) ? g.toLowerCase() : near(cols, g))).filter(Boolean).slice(0, 2);
  /* one row to a group is not a grouping: the rows go whole, in the order asked for */
  const count = G.length ? new Set(rows.map(r => G.map(g => r[g]).join('|'))).size : 0, most = calc.length && calc.every(c => /^(max|min)$/i.test((c || {}).how));
  const single = G.length && rows.length > 1 && !G.includes('year') && !G.includes('quarter') && !G.includes('month') && most && (G.includes('number') || count > rows.length * .3) || G.length && rows.length > 1 && rows.length < 60 && !G.includes('year') && !G.includes('quarter') && new Set(rows.map(r => G.map(g => r[g]).join('|'))).size === rows.length;
  if (single && !(l.sort && l.sort.column)) { const c = calc[0] && near(cols, calc[0].column); l = { ...l, sort: { column: c || G[0], order: c && !(calc[0] && /min/i.test(calc[0].how)) ? 'desc' : 'asc' } }; }
  if (G.length && !single && !(mixed && !G.includes('line'))) {
    const dt = cols.find(c => rows.some(r => /^\d{4}-\d{2}/.test(r[c]))), key = r => G.map(g => (g === 'year' ? String(r[dt] || '').slice(0, 4) : g === 'quarter' ? `${String(r[dt] || '').slice(0, 4)} Q${Math.ceil(Number(String(r[dt] || '').slice(5, 7)) / 3)}` : r[g] === undefined ? 'not stated' : r[g]));
    const M = new Map(); for (const r of rows) { const k = key(r), j = k.join('|'); if (!M.has(j)) M.set(j, { k, list: [] }); M.get(j).list.push(r); }
    const C = calc.filter(Boolean).map(c => ({ how: String(c.how || 'sum').toLowerCase(), c: near(cols, c.column) })).filter(c => c.how === 'count' || c.c), use = C.length ? C : [{ how: 'count' }];
    let res = [...M.values()].map(g => ({ ...Object.fromEntries(G.map((c, i) => [c, g.k[i]])), ...Object.fromEntries(use.map(c => [c.how === 'count' ? 'rows' : `${c.how} of ${c.c}`, ag(c.how, c.c, g.list)])) }));
    const sc = Object.keys(res[0] || {}).find(k => l.sort && l.sort.column && norm(k).includes(norm(l.sort.column))) || Object.keys(res[0] || {})[G.length], dir = l.sort && /asc/i.test(l.sort.order) ? 1 : -1, time = G.includes(sc) && /^(month|date|year|quarter)$/.test(sc);
    if (sc) res.sort((a, b) => dir * (typeof a[sc] === 'number' ? a[sc] - b[sc] : time ? String(a[sc]).localeCompare(String(b[sc])) : String(b[sc]).localeCompare(String(a[sc]))));
    for (const g of res) for (const k of Object.keys(g)) if (g[k] === null) delete g[k];
    if (time) res.sort((a, b) => String(a[sc]).localeCompare(String(b[sc])));
    out.inAll = res.length; const e = ends(res, Math.max(lim, 8), time, true), sh = r => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, show(k, v)]));
    if (sc && !time && res.length > 1) out.order = `${sc}, ${dir === 1 ? 'lowest' : 'highest'} first`;
    Object.assign(out, { ...e, rows: e.rows.map(sh) }); if (e.atTheOtherEndOfTheRanking) out.atTheOtherEndOfTheRanking = e.atTheOtherEndOfTheRanking.map(sh);
    if (rows.length <= 12 && rows.length > 1) out.theRowsThemselves = rows.map(r => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, show(k, v)])));
    return out;
  }
  if (calc.length && !mixed && !single) out.calculated = Object.fromEntries(calc.filter(Boolean).map(c => [near(cols, c.column), String(c.how || 'sum').toLowerCase()]).filter(([k, how]) => k || how === 'count').map(([k, how]) => [how === 'count' ? 'count' : `${how} of ${k}`, show(k, ag(how, k, rows))]));
  const sc = l.sort && near(cols, l.sort.column), dir = l.sort && /asc/i.test(l.sort.order) ? 1 : -1;
  if (sc) rows = rows.slice().sort((a, b) => (a[sc] === undefined ? 1 : b[sc] === undefined ? -1 : dir * (typeof a[sc] === 'number' ? a[sc] - b[sc] : String(a[sc]).localeCompare(String(b[sc])))));
  /* amounts add up, percentages and positions do not */
  const adds = cols.filter(c => isNum(c) && !/percent|position|rate|satisfaction|score|(fte)|average|per |days|number|year|limit|turns|check|balance|month end|followers|on the list|share/.test(c));
  if (rows.length > 1 && adds.length && !mixed && !/balance sheet/.test(t.name)) out.totalOfRowsFound = Object.fromEntries(adds.slice(0, 8).map(c => [c, show(c, ag('sum', c, rows))]));
  const pick = (Array.isArray(l.columns) ? l.columns : []).map(c => near(cols, c)).filter(Boolean), keep = pick.length ? new Set([cols[0], ...pick, ...W.map(w => w.c), ...(sc ? [sc] : [])]) : null;
  /* a list in date order does not say which is biggest, and it gets asked */
  const big = adds.find(c => /^(amount|value|contract value|spend|paid)$/.test(c)); if (big && sc !== big && rows.length > 3) out.theLargest = rows.slice().sort((a, b) => Math.abs(b[big] || 0) - Math.abs(a[big] || 0)).slice(0, 3).map(r => Object.fromEntries(Object.entries(r).slice(0, 5).map(([k, v]) => [k, show(k, v)])));
  const line = r => Object.fromEntries(Object.entries(r).filter(([k]) => !keep || keep.has(k)).map(([k, v]) => [k, show(k, v)])), when = !!sc && /^(month|date)$/.test(sc), rk = !!sc && !when && rows.some(r => typeof r[sc] === 'number');
  if (rk) { rows = rows.filter(r => r[sc] !== undefined); out.order = `${sc}, ${dir === 1 ? 'lowest' : 'highest'} first`; }
  const e = ends(rows, lim, false, rk); Object.assign(out, { ...e, rows: e.rows.map(line) }); if (e.atTheOtherEndOfTheRanking) out.atTheOtherEndOfTheRanking = e.atTheOtherEndOfTheRanking.map(line);
  return out;
}

/* A name in the question finds its own row whatever the model asked for: a job, a person, a vendor, a guest. */
export function named(T, text) {
  const say = ' ' + norm(text) + ' ', hits = [];
  for (const t of T) { if (/by month|^profit|^balance|^cash flow/.test(t.name)) continue;
    const c = colsOf(t).find(x => /^(name|person|vendor|merchant|guest|paid to|campaign|rental|owner|page)$/.test(x)); if (!c) continue;
    const vals = new Map(); for (const r of t.rows) if (typeof r[c] === 'string' && (asksDead(text) || !isDead(r))) vals.set(r[c], (vals.get(r[c]) || []).concat(r));
    for (const [v, rows] of vals) { const b = bits(v).filter(x => x.length > 2 && !/^\d+$/.test(x)), full = norm(v), code = (v.match(/^\d{2}-\d{3}\b/) || [])[0];
      const n = b.filter(x => say.includes(' ' + x + ' ')).length;
      if ((full.length > 3 && say.includes(' ' + full + ' ')) || (code && say.includes(code)) || (n >= 2 && n >= b.length * .5) || (/^(people|timesheets|cards|pipeline by person)$/.test(t.name) && b[0] && b[0].length > 2 && say.includes(' ' + b[0] + ' '))) hits.push({ from: t.name, w: n + (code && say.includes(code) ? 9 : 0), rowsFound: rows.length, rows: rows.slice(0, 5).map(r => Object.fromEntries(Object.entries(r).map(([k, x]) => [k, show(k, x)]))) }); } }
  return hits.sort((a, b) => b.w - a.w).slice(0, 4).map(({ w, ...h }) => h);
}

/* the whole step: what was asked for and what was named, inside the room there is */
export function lookup(T, plan, text, room = 9000) {
  const out = [], put = x => { if (!x) return; const n = JSON.stringify(out).length; let y = x; while (y.rows && y.rows.length > 1 && n + JSON.stringify(y).length > room) { const k = Math.floor(y.rows.length * .7) || 1; y = { ...y, rows: y.rows.slice(0, k), notShown: (y.notShown || 0) + y.rows.length - k }; } if (n + JSON.stringify(y).length <= room) out.push(y); };
  for (const l of (Array.isArray(plan) ? plan : []).slice(0, 4)) { try { put(run(T, l, text)); } catch (e) { /* a lookup that does not read is left out */ } }
  for (const h of named(T, text)) put(h);
  return out;
}
