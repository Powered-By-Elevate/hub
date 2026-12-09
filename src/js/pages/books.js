/* The bookkeeping desk: where a client and their bookkeeper pass work to each other.

   Two things happen here and nothing else. The bookkeeper asks about a charge they could not place
   (who was it, what was it for), and the client answers in place: pick a category, add a line, done.
   And the client hands over a bank or card statement, a receipt, a loan letter: the file goes straight
   to the bookkeeper, named and dated, with nothing to email.

   The page exists only in a deployment whose host answers the `books` routes (product.tenant.books):
   the inbox, an answer, an upload. Everything on it is read from that host. The client never sees
   another client's questions or files, because the host filters by the signed-in person's client. */
import * as F from '../fmt.js';
import * as U from '../ui.js';
import * as M from '../calm.js';
import { esc, icon } from '../icons.js';

const KINDS = [['bank', 'Bank statement'], ['card', 'Card statement'], ['receipt', 'Receipt or invoice'],
  ['payroll', 'Payroll report'], ['loan', 'Loan or lease'], ['tax', 'Tax letter or notice'], ['other', 'Something else']];
export const kindName = k => (KINDS.find(x => x[0] === k) || KINDS[KINDS.length - 1])[1];

export function routes(s) {
  const b = s && s.tenant && s.tenant.books;
  const ok = v => typeof v === 'string' && /^\/[a-z0-9/_-]+$/.test(v);
  /* a demo carries a sample desk in its settings and keeps answers in the page, so it can be tried with no host */
  if (b && b.sample && typeof b.sample === 'object') return b;
  return b && ok(b.inbox) && ok(b.answer) && ok(b.upload) ? b : null;
}

const money = v => F.exact(v, 2);
const day = d => d ? F.monthName(d.slice(0, 7), true).replace(/^(\w+)/, '$1 ' + Number(d.slice(8, 10)) + ',') : '';

function question(x, cats) {
  const a = x.answer;
  const opts = cats.map(c => `<option value="${esc(c)}"${a && a.category === c ? ' selected' : ''}>${esc(c)}</option>`).join('');
  const hint = (x.suggest || []).length ? `<span class="bk-hint">Often: ${x.suggest.slice(0, 3).map(esc).join(', ')}</span>` : '';
  return `<li class="bk-q${a ? ' is-done' : ''}" data-q="${esc(x.id)}">
    <div class="bk-what"><b>${esc(x.payee || 'No name on the charge')}</b>
      <span>${esc(day(x.date))} · ${esc(x.account || '')}${x.memo ? ` · ${esc(x.memo)}` : ''}</span></div>
    <div class="bk-amt${x.amount < 0 ? ' in' : ''}">${x.amount < 0 ? 'In ' : ''}${money(Math.abs(x.amount))}</div>
    <div class="bk-ans">
      <label class="bk-l">What was it for?<select data-bk="cat"><option value="">Choose a category</option>${opts}<option value="__other">Not sure, see my note</option></select></label>
      <label class="bk-l">Anything to add? <small>optional</small><input type="text" data-bk="note" maxlength="300" value="${a ? esc(a.note || '') : ''}" placeholder="A client, a job, who it was for"></label>
      <div class="bk-go">${hint}${a ? `<span class="bk-saved">${icon('check', 14)}Answered${a.by ? ` by ${esc(a.by)}` : ''}</span>` : ''}
        ${U.btn(a ? 'Change answer' : 'Save answer', { act: 'books-answer', arg: x.id, kind: a ? '' : 'primary', sm: true })}</div>
    </div></li>`;
}

export function desk(ctx) {
  const { s } = ctx;
  const b = ctx.books;
  const head = (line, stamp = '') => M.head({ eyebrow: 'Bookkeeping', title: 'Your bookkeeper', line, stamp });
  if (!routes(s)) {
    return M.page(head('This is where your bookkeeper asks about a charge and where you hand over statements. It switches on when your books are set up.'));
  }
  if (!b) return M.page(head('Reading what your bookkeeper has asked.'));
  if (b.none) return M.page(head(esc(b.why || 'The desk could not be read just now. Try again in a minute.')));
  const qs = b.questions || [], open = qs.filter(x => !x.answer), done = qs.filter(x => x.answer);
  const files = b.files || [];
  const line = open.length
    ? `<b>${open.length}</b> ${open.length === 1 ? 'charge needs' : 'charges need'} a word from you${b.period ? ` for ${esc(b.period)}` : ''}. Each takes a few seconds, and your books close as soon as they are answered.`
    : qs.length ? 'Every question is answered. Nothing is waiting on you.' : 'Nothing is waiting on you. When a charge needs explaining, it shows up here.';
  const who = b.bookkeeper ? `${esc(b.bookkeeper)}<br>` : '';
  const figs = M.figures([
    { label: 'Waiting on you', value: F.num(open.length), sub: open.length ? `${money(open.reduce((t, x) => t + Math.abs(x.amount || 0), 0))} to place` : 'all clear' },
    { label: 'Answered', value: F.num(done.length), sub: b.asked ? `asked ${esc(day(b.asked.slice(0, 10)))}` : '' },
    { label: 'Files you sent', value: F.num(files.length), sub: files.length ? `last ${esc(day((files[0].at || '').slice(0, 10)))}` : 'none yet' },
  ]);
  const ask = M.section({ title: 'Questions from your bookkeeper', id: 'bk-questions',
    note: open.length ? 'Pick what the charge was for. If none fits, choose "Not sure" and say what you know.' : '',
    body: qs.length ? `<ul class="bk-list">${open.map(x => question(x, b.categories || [])).join('')}</ul>`
        + (done.length ? M.details(`${done.length} answered`, `<ul class="bk-list">${done.map(x => question(x, b.categories || [])).join('')}</ul>`) : '')
      : '<p class="cm-quiet">No questions right now.</p>' });
  const kinds = KINDS.map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('');
  const send = M.section({ title: 'Send a document', id: 'bk-send',
    note: 'A bank or card statement, a receipt, a letter. It goes straight to your bookkeeper, and nothing needs emailing.',
    body: `<div class="bk-up" id="bk-up">
        <label class="bk-drop" id="bk-drop"><input type="file" id="bk-file" multiple accept=".pdf,.csv,.xlsx,.xls,.ofx,.qfx,.qbo,.png,.jpg,.jpeg,.heic,.txt">
          ${icon('download', 22)}<b>Choose files</b><span>or drop them here · PDF, CSV, Excel, bank download or a photo · up to 20 MB each</span></label>
        <div class="bk-upfields">
          <label class="bk-l">What is it?<select id="bk-kind">${kinds}</select></label>
          <label class="bk-l">Which month? <small>optional</small><input type="month" id="bk-period"></label>
          <label class="bk-l bk-wide">A note <small>optional</small><input type="text" id="bk-note" maxlength="300" placeholder="Which account, anything unusual"></label>
        </div>
        <div class="bk-go"><span class="bk-status" id="bk-status" role="status" aria-live="polite">${esc(ctx.booksSent || '')}</span>${U.btn('Send to my bookkeeper', { act: 'books-upload', kind: 'primary' })}</div>
      </div>`,
    aside: files.length ? `<span class="cm-eyebrow">Sent so far</span>` + M.facts(files.slice(0, 8).map(f => ({
      k: f.name, sub: `${esc(kindName(f.kind))}${f.period ? ` · ${esc(F.monthName(f.period, true))}` : ''}`, v: esc(day((f.at || '').slice(0, 10))) }))) : '' });
  return M.page(head(line, `${who}${b.through ? `Books kept through ${esc(F.monthName(b.through, true))}` : ''}`) + figs + ask + send);
}

export const booksPages = { 'books-home': desk };
