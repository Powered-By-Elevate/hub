/* The one place marketing is added up: the pages (pages/growth.js), the phone (phone.js) and the sheet Elevate AI
   answers from (sheet.js) all read these, so the three can never give two answers. */
const sum = (rows, k) => rows.reduce((t, r) => t + (r[k] || 0), 0);
export const per = (a, b) => (b ? a / b : null);

/* a list that is a share of its channel, in whole numbers that add up to the channel exactly */
export function split(total, shares) {
  const out = shares.map(s => Math.floor(total * s)); let left = Math.round(total) - out.reduce((a, b) => a + b, 0);
  const order = shares.map((s, i) => [total * s - out[i], i]).sort((a, b) => b[0] - a[0]);
  for (let i = 0; left > 0 && order.length; i++, left--) out[order[i % order.length][1]]++;
  return out;
}

export function readMarketing(k, months) {
  const inW = r => months.includes(r.m), rows = k.monthly.filter(inW), last = months[months.length - 1];
  const channels = k.channels.map(c => {
    const mine = rows.filter(r => r.c === c.id), spend = sum(mine, 'spend'), leads = sum(mine, 'leads'), won = sum(mine, 'won');
    return { ...c, spend, leads, won, value: sum(mine, 'value'), perLead: spend ? per(spend, leads) : null, perWon: spend ? per(spend, won) : null };
  });
  const paid = channels.filter(c => c.spend > 0), of = kind => channels.find(c => c.kind === kind) || { leads: 0, won: 0, value: 0 };
  const all = { spend: sum(channels, 'spend'), leads: sum(channels, 'leads'), won: sum(channels, 'won'), value: sum(channels, 'value') };
  const ads = { spend: sum(paid, 'spend'), leads: sum(paid, 'leads'), won: sum(paid, 'won'), value: sum(paid, 'value') };
  const campaigns = channels.flatMap(c => {
    const mine = k.campaigns.filter(x => x.c === c.id); if (!mine.length || !c.spend) return [];
    const leads = split(c.leads, mine.map(x => x.leads));
    return mine.map((x, i) => ({ name: x.name, c: c.id, on: c.name, spend: c.spend * x.spend, leads: leads[i], perLead: per(c.spend * x.spend, leads[i]) }));
  });
  const se = k.search, sm = se.monthly.filter(inW), clicks = sum(sm, 'clicks'), shown = sum(sm, 'shown');
  const visits = split(clicks, se.pages.map(p => p.visits)), asked = split(of('search').leads, se.pages.map(p => p.leads));
  const so = k.social.monthly.filter(inW);
  const accounts = k.social.accounts.map(a => { const mine = so.filter(r => r.a === a.id), now = mine.find(r => r.m === last) || mine[mine.length - 1] || {};
    return { ...a, followers: now.followers || 0, gained: sum(mine, 'gained'), posts: sum(mine, 'posts'), reach: sum(mine, 'reach'), acts: sum(mine, 'acts') }; });
  const em = k.email.monthly.filter(inW), sent = sum(em, 'sent'), nowE = em[em.length - 1] || {};
  const fs = split(sent, k.email.flows.map(f => f.sent)), fl = split(of('email').leads, k.email.flows.map(f => f.leads));
  const ou = k.outreach && k.outreach.monthly.filter(inW);
  return { months, channels, paid, all, ads, of, campaigns,
    search: { clicks, shown, rate: per(clicks, shown), leads: of('search').leads, pages: se.pages.map((p, i) => ({ name: p.name, visits: visits[i], leads: asked[i] })) },
    social: { accounts, followers: sum(accounts, 'followers'), gained: sum(accounts, 'gained'), reach: sum(accounts, 'reach'), acts: sum(accounts, 'acts'), posts: sum(accounts, 'posts'), leads: of('social').leads },
    email: { people: nowE.people || 0, joined: sum(em, 'joined'), left: sum(em, 'left'), sent, opened: sum(em, 'opened'), clicked: sum(em, 'clicked'), leads: of('email').leads,
      flows: k.email.flows.map((f, i) => ({ ...f, sent: fs[i], leads: fl[i] })) },
    outreach: ou ? { found: sum(ou, 'found'), wrote: sum(ou, 'wrote'), replied: sum(ou, 'replied'), leads: sum(ou, 'leads') } : null };
}

/* the best and the worst campaign by what a lead cost, among those big enough to judge */
export function move(campaigns) {
  const big = campaigns.filter(c => c.perLead && c.leads >= 3).sort((a, b) => a.perLead - b.perLead);
  if (big.length < 2) return null;
  const best = big[0], worst = big[big.length - 1];
  return worst.perLead > best.perLead * 1.15 ? { best, worst, more: Math.floor(worst.spend / best.perLead) - worst.leads } : null;
}
