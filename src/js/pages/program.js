/* Program: a small-business support program (a county's or a chamber's) that wants to see the businesses it helps
   as their numbers arrive, in place of asking each owner to send them in.

   It reads one block, data.program: the program's own published results, the ideas to talk through, the papers its
   contract help asks for, and every business with twelve months of sales against the twelve before. The pages exist
   only where the build says so (product.tenant.program). Everything counted here is counted from the businesses, so
   the pages cannot disagree with each other. */
import * as F from '../fmt.js';
import * as C from '../chart.js';
import * as U from '../ui.js';
import * as M from '../calm.js';
import { esc, icon } from '../icons.js';

const sum = a => a.reduce((t, v) => t + v, 0);
const col = (name, n = false, wide = false) => ({ name, n, wide });
const STATEMENTS = ['pl', 'cf', 'bs'];
const join = a => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`;
const dayOf = s => new Date(s + 'T00:00:00Z').toLocaleDateString('en-US', { month: 'long', day: 'numeric', timeZone: 'UTC' });

export const programOf = ctx => (ctx.s.tenant && ctx.s.tenant.program && ctx.q.data.program) || null;

function measure(p) {
  const n = p.months.length;
  const papers = Object.fromEntries(p.papers.map(x => [x.id, x]));
  const list = p.businesses.map(b => {
    const year = sum(b.sales), before = sum(b.prior);
    const last = b.sales[n - 1], lastBefore = b.prior[n - 1];
    const missing = b.missing || [];
    const creep = b.creep ? year * b.creep.points / 100 : 0;
    return { ...b, year, before, growth: before ? (year - before) / before : null, last, lastBefore,
      jobs: b.jobsNow - b.jobsStart, won: sum((b.contracts || []).map(c => c.amount)), missing, creepCost: creep,
      state: !missing.length ? 'ready' : missing.every(id => STATEMENTS.includes(id)) ? 'statements' : 'paper',
      missingNames: missing.map(id => papers[id].name.replace(/^(\w)(?=[a-z])/, c => c.toLowerCase())) };
  });
  const hands = [];
  for (const b of list) {
    if (b.bid && b.missing.length) hands.push({ b, w: 100, tag: `Bid due ${dayOf(b.bid.due).replace(/^(\w{3})\w*/, '$1')}`, kind: 'bad',
      why: `Going after ${F.usd(b.bid.amount)} from ${esc(b.bid.from)}. Still needs: ${esc(join(b.missingNames))}.` });
    else if (b.cashDays < 25) hands.push({ b, w: 90 - b.cashDays, tag: 'Cash is short', kind: 'bad',
      why: `Cash covers ${b.cashDays} days of bills${b.late ? `, and customers are late paying ${F.usd(b.late)}` : ''}.` });
    else if (b.growth < -0.05) hands.push({ b, w: 50, tag: 'Sales are down', kind: 'warn', why: `Sales are down ${F.pct(-b.growth * 100, 0)} on the year before.` });
  }
  hands.sort((x, y) => y.w - x.w);
  const all = f => sum(list.map(f));
  return { list, hands, n, year: all(b => b.year), before: all(b => b.before), last: all(b => b.last), lastBefore: all(b => b.lastBefore),
    jobs: all(b => b.jobs), won: all(b => b.won), loans: all(b => b.loan || 0),
    ready: list.filter(b => b.state === 'ready'), nearly: list.filter(b => b.state === 'statements'), other: list.filter(b => b.state === 'paper'),
    contracts: list.flatMap(b => (b.contracts || []).map(c => ({ ...c, b }))).sort((x, y) => y.month.localeCompare(x.month)) };
}

/* the same businesses as plain named figures, for Elevate AI: counted and ranked here, so an answer has nothing left to work out */
export function programFacts(p, company) {
  const m = measure(p), r = Math.round, end = F.monthName(p.months[m.n - 1], true), plain = h => h.replace(/<[^>]+>/g, '').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
  const rank = (f, dir = -1) => m.list.slice().sort((a, b) => dir * (f(a) - f(b))).slice(0, 5).map(b => b.name);
  return { company, latestMonth: end, booksReconciledThrough: end, unitsAreCalled: 'businesses',
    note: `The ${m.list.length} businesses are made up for this demo. programResults are the program's own published numbers and are real: never add the two together. The person asking runs the program, so the businesses are "they", never "you".`,
    programResults: { title: p.published.title, source: p.published.note, list: [...p.published.facts, ...(p.published.more || [])].map(f => ({ result: f.k, value: f.v, ...(f.sub ? { note: f.sub } : {}) })) },
    figures: [['Businesses in the demo', m.list.length, 'count'], ['Sales of all the businesses together', r(m.year), 'money'], ['Jobs added since joining', m.jobs, 'count'], ['Contracts won', m.won, 'money'], ['Loans', m.loans, 'money'],
      ['Businesses with every contract paper in hand', m.ready.length, 'count'], ['Businesses missing only financial statements', m.nearly.length, 'count'], ['Businesses missing another paper', m.other.length, 'count']]
      .map(([figure, value, kind]) => ({ figure, value, kind, period: /^(Business|Loans)/.test(figure) ? `as of ${end}` : /^Jobs/.test(figure) ? 'since each business joined the program' : `the 12 months ending ${end}` })),
    byMonth: p.months.map((x, i) => ({ month: F.monthName(x, true), salesOfAllBusinesses: r(sum(m.list.map(b => b.sales[i]))), sameMonthAYearBefore: r(sum(m.list.map(b => b.prior[i]))) })),
    needsALook: m.hands.map(h => `${h.b.name}: ${plain(h.why)}`),
    contractPapers: { needed: p.papers.map(x => x.name), readyNow: m.ready.map(b => b.name), missingOnlyStatements: m.nearly.map(b => b.name) },
    contractsWon: m.contracts.map(c => ({ business: c.b.name, amount: c.amount, month: F.monthName(c.month, true), ...(c.from ? { from: c.from } : {}) })),
    ranked: { largestSales: rank(b => b.year), fastestGrowing: rank(b => b.growth || 0), salesFallingMost: m.list.filter(b => b.growth < 0).sort((a, b) => a.growth - b.growth).map(b => b.name),
      leastCash: rank(b => b.cashDays, 1), mostJobsAdded: rank(b => b.jobs), bestProfitMargin: rank(b => b.margin) },
    units: m.list.slice().sort((a, b) => b.year - a.year).map(b => ({ name: b.name, kind: b.kind, town: b.town, program: b.track, joined: F.monthName(b.joined, true), salesLast12Months: r(b.year), salesTheYearBefore: r(b.before),
      salesChangePercent: Number.isFinite(b.growth) ? r(b.growth * 1000) / 10 : null, latestMonthSales: r(b.last), profitMarginPercent: b.margin, daysOfCash: b.cashDays, jobsNow: b.jobsNow, jobsAdded: b.jobs,
      ...(b.won ? { contractsWon: b.won } : {}), ...(b.loan ? { loan: b.loan } : {}), ...(b.late ? { customersOweLate: b.late } : {}), papersMissing: b.missing.length ? b.missingNames : 'none, every contract paper is in hand',
      ...(b.creep ? { costGoingUp: `${b.creep.what} takes ${b.creep.points} cents more of every sales dollar than last year, about ${F.usd(b.creepCost)} a year` } : {}),
      ...(b.bid ? { biddingOn: `${F.usd(b.bid.amount)} from ${b.bid.from}, due ${dayOf(b.bid.due)}` } : {}) })) };
}

const stamp = p => `Books through ${esc(F.monthName(p.months[p.months.length - 1], true))}<br>Made-up businesses`;
const grew = g => !Number.isFinite(g) ? '' : `<span class="${g >= 0 ? 'cm-up' : 'cm-down'}">${g >= 0 ? 'up' : 'down'} ${F.pct(Math.abs(g) * 100, 0)}</span>`;
const handRow = h => `<div class="cm-task" data-click="business:${esc(h.b.id)}" tabindex="0">${U.statusTag(h.tag, h.kind)}
  <span class="t"><b>${esc(h.b.name)}</b><span>${h.why}</span></span><span class="o">${esc(h.b.town)}</span><span class="go">${icon('arrow', 14)}</span></div>`;

/* Start here: what the program has already done, what could come next, and who needs a hand */
export function programStart(ctx, greeting) {
  const p = programOf(ctx), m = measure(p), s = ctx.s;
  const who = s.data.session && s.data.session.named ? s.data.session : null;
  const head = M.head({
    eyebrow: who ? `${greeting}, ${who.name.split(' ')[0]}` : greeting,
    title: s.data.company, line: esc(p.says) }).replace('<!--src-->', '');   // its first figures are the program's own published ones, not read from any books
  const done = M.section({ title: p.published.title, note: esc(p.published.note),
    body: M.figures(p.published.facts.map(f => ({ label: f.k, value: f.v, sub: f.sub ? esc(f.sub) : '' }))) });
  const ideas = M.section({ title: p.ideasTitle, note: esc(p.ideasNote),
    body: `<div class="pg-ideas">${p.ideas.map(i => {
      const inside = `<span class="i">${icon(i.icon, 18)}</span><b>${esc(i.title)}</b><span class="d">${esc(i.body)}</span>${i.go ? `<span class="see">${esc(i.see)} ${icon('arrow', 13)}</span>` : `<span class="see still">${esc(i.see)}</span>`}`;
      return i.go ? `<button class="pg-idea" data-act="go" data-arg="${esc(i.go)}">${inside}</button>` : `<div class="pg-idea">${inside}</div>`;
    }).join('')}</div>` });
  const hands = M.section({ title: 'Who needs a hand this month',
    note: `${F.countWord(m.hands.length, true)} of ${m.list.length} businesses, the most urgent first. Open one to see what its owner would see.`,
    body: `<div class="cm-tasks">${m.hands.map(handRow).join('')}</div>` });
  return M.page(head + done + ideas + hands);
}

/* Every business in the program */
export function businesses(ctx) {
  const p = programOf(ctx), m = measure(p);
  const up = m.list.filter(b => b.growth > 0).length;
  const by = [...m.list].sort((a, b) => b.growth - a.growth);
  const head = M.head({ eyebrow: 'The program', title: 'Businesses', stamp: stamp(p),
    line: `<b>${up} of ${m.list.length}</b> businesses are selling more than a year ago. Together they sold <b>${F.usd(m.year)}</b> over the last twelve months, ${grew((m.year - m.before) / m.before)}.` });
  const figs = M.figures([
    { label: 'Sales, last twelve months', value: F.usd(m.year), sub: `${grew((m.year - m.before) / m.before)} on the year before` },
    { label: 'Jobs added', value: F.num(m.jobs), sub: 'since each one joined' },
    { label: 'Contracts won', value: F.usd(m.won), sub: `${m.contracts.length} contracts in twelve months`, go: 'pg-results' },
    { label: 'Contract ready', value: `${m.ready.length} of ${m.list.length}`, sub: 'every paper in hand', go: 'pg-ready' },
  ]);
  const pic = M.section({ title: 'Who is growing', note: 'Sales over the last twelve months against the twelve before.',
    body: C.hbars({ rows: by.map(b => ({ name: b.name, value: b.growth * 100 })), fmt: v => F.pct(v, 0, true) }) });
  const table = M.section({ title: 'Every business', note: 'Open one to see it the way its owner would.',
    body: U.table({ cols: [col('Business'), col('Program', false, true), col('Sales, 12 months', true), col('Growth', true), col('Jobs added', true, true), col('Days of cash', true, true), col('Contract papers', false, true)],
      rows: [...m.list].sort((a, b) => b.year - a.year).map(b => ({ click: `business:${b.id}`, cells: [
        `<b>${esc(b.name)}</b><small class="pg-town">${esc(b.town)}</small>`, esc(b.track), F.usd(b.year), grew(b.growth) || '', b.jobs > 0 ? '+' + b.jobs : F.num(b.jobs),
        b.cashDays < 25 ? `<span class="cm-down">${b.cashDays}</span>` : F.num(b.cashDays),
        b.state === 'ready' ? U.statusTag('Ready', 'good') : U.statusTag(`${b.missing.length} missing`, b.state === 'statements' ? 'warn' : '')] })) }) });
  return M.page(head + figs + pic + table);
}

/* What the program's contract help asks for, against what each business has */
export function ready(ctx) {
  const p = programOf(ctx), m = measure(p);
  const could = m.ready.length + m.nearly.length;
  const head = M.head({ eyebrow: 'Securing Contracts', title: 'Contract ready', stamp: stamp(p),
    line: `<b>${m.ready.length} of ${m.list.length}</b> businesses could apply for a contract today. With their financial statements made each month, <b>${could}</b> could.` });
  const order = { ready: 2, statements: 0, paper: 1 };
  const rows = [...m.list].sort((a, b) => (b.bid ? 1 : 0) - (a.bid ? 1 : 0) || order[a.state] - order[b.state] || a.missing.length - b.missing.length);
  const step = `<div class="pg-steps" role="img" aria-label="${m.ready.length} ready today, ${m.nearly.length} waiting only on financial statements, ${m.other.length} waiting on another paper">
    ${[['a', m.ready.length, 'ready today'], ['b', m.nearly.length, 'waiting only on financial statements'], ['c', m.other.length, 'waiting on something else']].map(([k, n, w]) =>
    `<div class="${k}" style="flex:${n}"><b>${n}</b><span>${w}</span></div>`).join('')}</div>`;
  const pic = M.section({ title: 'What is holding them back', note: 'The statements are the part we would make for them, from the software each one already uses, every month.', body: step });
  const grid = M.section({ title: 'Paper by paper', note: `The list is ${esc(p.short)}’s own, from Securing Contracts.`,
    body: `<div class="cm-tasks pg-grid-m">${rows.map(b => `<div class="cm-task" data-click="business:${esc(b.id)}" tabindex="0">${b.missing.length ? U.statusTag(`${b.missing.length} missing`, b.state === 'statements' ? 'warn' : 'bad') : U.statusTag('Ready', 'good')}<span class="t"><b>${esc(b.name)}</b><span>${b.missing.length ? esc(join(b.missingNames)) : 'Every paper in hand'}</span></span><span class="o">${b.bid ? `Bid due ${esc(dayOf(b.bid.due))}` : ''}</span><span class="go">${icon('arrow', 14)}</span></div>`).join('')}</div>
      <div class="scroll pg-grid-d"><table class="t pg-grid"><thead><tr><th>Business</th>${p.papers.map(x => `<th class="${STATEMENTS.includes(x.id) ? 'st' : ''}">${esc(x.name)}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(b => `<tr data-click="business:${esc(b.id)}" tabindex="0"><td><b>${esc(b.name)}</b>${b.bid ? `<small class="pg-town">Bid due ${esc(dayOf(b.bid.due))}</small>` : ''}</td>
        ${p.papers.map(x => { const no = b.missing.includes(x.id); return `<td class="${STATEMENTS.includes(x.id) ? 'st' : ''}"><i class="pg-ck ${no ? 'no' : 'yes'}" title="${esc(x.name)}: ${no ? 'missing' : 'in hand'}">${no ? '<span>Missing</span>' : icon('check', 13) + '<span class="sr">In hand</span>'}</i></td>`; }).join('')}</tr>`).join('')}</tbody></table></div>` });
  return M.page(head + pic + grid);
}

/* One business, the way its owner would see it */
export function business(ctx) {
  const p = programOf(ctx), m = measure(p);
  const b = m.list.find(x => x.id === ctx.arg) || m.list.find(x => x.id === p.show) || m.list[0];
  const labels = p.months.map(x => F.monthName(x));
  const up = b.last >= b.lastBefore;
  const head = M.head({ eyebrow: `${b.kind} · ${b.town}`, title: b.name, stamp: stamp(p),
    line: `${esc(F.monthName(p.months[m.n - 1], true).split(' ')[0])} sales were <b>${F.usd(b.last)}</b>, ${up ? 'up' : 'down'} <b>${F.usd(Math.abs(b.last - b.lastBefore))}</b> on last year. Cash covers <b>${b.cashDays} days</b> of bills.` });
  const figs = M.figures([
    { label: 'Sales, last twelve months', value: F.usd(b.year), sub: `${grew(b.growth)} on the year before` },
    { label: 'Kept as profit', value: F.pct(b.margin, 0), sub: `${F.usd(b.year * b.margin / 100)} over the year` },
    { label: 'Days of cash', value: F.num(b.cashDays), sub: b.cashDays < 25 ? 'aim for at least 30' : 'in the bank against bills' },
    { label: 'People on payroll', value: F.num(b.jobsNow), sub: b.jobs ? `${b.jobs > 0 ? '+' : ''}${b.jobs} since joining` : 'same as when they joined' },
  ]);
  const fixes = [];
  if (b.bid && b.missing.length) fixes.push([b.bid.amount, `Get the ${esc(join(b.missingNames))} in by ${esc(dayOf(b.bid.due))}`, `The contract with ${esc(b.bid.from)} is worth ${F.usd(b.bid.amount)}, and the bid is not complete without ${b.missing.length > 1 ? 'them' : 'it'}.`]);
  if (b.creep) fixes.push([b.creepCost, `Bring down the cost of ${esc(b.creep.what)}`, `It takes ${b.creep.points} cents more of every sales dollar than last year. Getting back to last year keeps about ${F.usd(b.creepCost)} a year.`]);
  if (b.late) fixes.push([b.late, 'Call the customers who are late', `They owe ${F.usd(b.late)}. Collecting it adds about ${Math.max(1, Math.round(b.late / (b.year * (1 - b.margin / 100) / 365)))} days of cash.`]);
  fixes.sort((x, y) => y[0] - x[0]);
  const fix = M.section({ title: 'What to fix first', note: 'A short list for the owner every month, with the dollars beside it.',
    body: `<ol class="pg-fix">${fixes.map(f => `<li><span class="t"><b>${f[1]}</b><span>${f[2]}</span></span><span class="v">${F.usd(f[0])}</span></li>`).join('')}</ol>` });
  const pic = M.section({ title: 'Sales by month', note: 'This year against last year.',
    body: C.bars({ values: b.sales, labels, overlay: b.prior, overlayName: 'Last year', name: 'Sales', fmt: v => F.usd(v), height: 230 }),
    aside: M.facts([
      { k: 'Joined', v: esc(F.monthName(b.joined, true)) }, { k: 'Program', v: esc(b.track) },
      b.won ? { k: 'Contracts won', v: F.usd(b.won) } : null, b.loan ? { k: 'Loan', v: F.usd(b.loan) } : null,
      { k: 'Contract papers', v: b.missing.length ? `${p.papers.length - b.missing.length} of ${p.papers.length}` : 'All in hand', hl: !b.missing.length }]) });
  const i = m.list.indexOf(b), near = [m.list[(i + m.list.length - 1) % m.list.length], m.list[(i + 1) % m.list.length]];
  const nav = `<nav class="pg-near" aria-label="Other businesses"><button class="btn sm" data-click="business:${esc(near[0].id)}">${icon('back', 14)} ${esc(near[0].name)}</button>
    <button class="btn sm" data-click="business:${esc(near[1].id)}">${esc(near[1].name)} ${icon('arrow', 14)}</button></nav>`;
  return M.page(head + figs + fix + pic + nav);
}

/* The results the program reports, counted instead of asked for */
export function results(ctx) {
  const p = programOf(ctx), m = measure(p), n = m.n;
  const head = M.head({ eyebrow: 'The program', title: 'Results', stamp: stamp(p),
    line: `Counted from the businesses’ own books and payroll: <b>${m.jobs} jobs</b> added and <b>${F.usd(m.won)}</b> in contracts won, with nobody filling out a form.` });
  const pub = M.section({ title: 'What you publish today', note: esc(p.published.note), body: `<div class="pg-pub">${[...p.published.facts, ...(p.published.more || [])].map(f =>
    `<div><b>${esc(f.v)}</b><span>${esc(f.k)}${f.sub ? `, ${esc(f.sub)}` : ''}</span></div>`).join('')}</div>` });
  const byMonth = p.months.map(x => sum(m.contracts.filter(c => c.month === x).map(c => c.amount)));
  const won = M.section({ title: 'Contracts won by month', note: `${m.contracts.length} contracts across ${new Set(m.contracts.map(c => c.b.id)).size} businesses.`,
    body: C.bars({ values: byMonth, labels: p.months.map(x => F.monthName(x)), name: 'Contracts won', fmt: v => F.usd(v), height: 220 }),
    fold: U.table({ cols: [col('Business'), col('With'), col('Month'), col('Amount', true)], rows: m.contracts.map(c => ({ click: `business:${c.b.id}`, cells: [`<b>${esc(c.b.name)}</b>`, esc(c.from), esc(F.monthName(c.month, true)), F.usd(c.amount)] })) }),
    foldLabel: 'See each contract' });
  const top = [...m.list].sort((a, b) => b.jobs - a.jobs).filter(b => b.jobs > 0);
  const jobs = M.section({ title: 'Where the jobs are', note: 'People added since each business joined.', body: C.hbars({ rows: top.map(b => ({ name: b.name, value: b.jobs })), fmt: v => '+' + F.num(v) }) });
  const month = F.monthName(p.months[n - 1], true);
  const first = m.hands[0];
  const words = [`In ${month}, the ${m.list.length} businesses in the program sold ${F.usd(m.last)}, up ${F.pct((m.last - m.lastBefore) / m.lastBefore * 100, 0)} on the same month a year ago.`,
    `Since joining they have added ${m.jobs} jobs, and over the last twelve months they won ${m.contracts.length} contracts worth ${F.usd(m.won)}.`,
    `${F.countWord(m.ready.length, true)} are ready to apply for a contract today, and ${F.countWord(m.nearly.length)} more are waiting only on financial statements.`,
    first ? `${F.countWord(m.hands.length, true)} need a hand this month, starting with the ${first.b.name}.` : ''].join(' ');
  const note = M.section({ title: 'Your monthly update, already written', note: 'Ready to paste into a board or county report. It rewrites itself as the numbers come in.', body: `<blockquote class="pg-words">${esc(words)}</blockquote>` });
  return M.page(head + note + won + jobs + pub);
}

/* the phone: the same pages, one tab each */
export const PROGRAM_TABS = [['home', 'Home', 'compass'], ['pg-list', 'Businesses', 'store'], ['pg-ready', 'Contracts', 'check'], ['pg-results', 'Results', 'bars']];

export const programPages = { 'pg-list': businesses, 'pg-ready': ready, 'pg-one': business, 'pg-results': results };
