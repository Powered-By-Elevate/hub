# Hub

A configurable financial and operational dashboard. One build, any industry,
any software stack, any brand.

Core BI is what this is for True North: a dashboard wired to that company's
ledger, that company's jobs, that company's people. Hub is the same product
with every True North decision pulled out into configuration, so the next
company gets it in days instead of a rebuild. The financial dashboard is the
thing that sells; everything else is there when a company wants it.

---

## What it does

- **The public demo is read only outside Brand & identity** (`src/js/site.js`).
  The copy the Elevate website serves at `/demo/` lets a visitor change name,
  logo, colours and type in their own browser and nothing else: connectors
  cannot be switched and no page takes data entry, because every figure is read
  from outside software (finance, CRM, marketing, pipeline, HR) and documents
  are hosted in the Hub. It has no staff console at all, only the picker and the
  demos. The Hub's own site is the team's demo and stays fully adjustable. Every
  page says where its figures come from under its title.
- **Eight industries ship as working demos**, each with its own sample company,
  brand and connected software, in this order (`product.order`): construction,
  schools, healthcare, restaurants, manufacturing, freight, software and retail.
  Construction and schools lead and carry a "Where we lead" mark on the front
  door (Matt, 2026-11-10), because that is where most of the companies Elevate
  serves do their work. The financial engine is
  identical in all eight. What changes is the **unit of work** the money is
  divided by (a contract, a store, a restaurant, a production line, a truck, a
  product, a campus), and that single decision is what makes a dashboard read
  as *theirs*.
- **Branding is configuration.** Logo, colour, typefaces, company name. Change
  them in the settings console and the whole page follows, live.
- **Software is pick and plug.** Nine categories, 77 connectors, each with its
  real auth route and API. Switch one on and the pages that use it go live;
  switch it off and those pages say so rather than showing a figure from
  nowhere. Where a company runs nothing in a category, the product puts
  forward the one we would recommend.
- **View levels by job title.** Nine levels out of the box, renameable to a
  company's own titles. A level carries a rank (which pages), a scope (how much
  of the company) and a money setting (whether currency is shown at all), and
  the three are independent: a supervisor can see every operational page for
  their own crew with no money on any of them, and People & HR sees the people
  page and no finance page.
- **HR is a read-only display of the HR system the company already runs** (Matt, 2026-11-16: *"we need
  to change the HR section to not host it's own platform, but instead be an integrated display of whatever
  software that company uses"*). Six pages in `src/js/pages/hr.js`: HR home, People (the directory with the
  org chart as a toggle, and the employee record as a hidden drill page), Payroll & labor (last and next pay
  run, labor by the industry's unit of work, overtime), Time & attendance, Hiring and Compliance. Each names
  its system under the title ("From ADP Workforce Now, read only. Changes are made in ADP.") with an Open in
  button, and a request that needs action links to where it is done ("Approve in Gusto"). Nothing in the Hub
  changes HR data. Hiring draws figures only where the system holds hiring (`ats` in `connectors.json`), and
  with the HR connector off every page says so and names the one to connect. One generated roster feeds every
  page (`build_hr` in `data/gen.py`), presented as the extract the HR system sends. No vendor logo ships and
  no third-party library is loaded.
- **It exports its own configuration.** The settings console produces the JSON
  file a real deployment is built from. No per-client code, no branch, no fork.

## The two doors: client sign-in and the Elevate console

Each client gets logins that show different views, and the Elevate team
picks a client and sees all of their data.

| Route | What it is |
| --- | --- |
| `#/signin` or `#/signin/<industry>` | A client's sign-in, in its own brand. "Sign in with Microsoft" is shown as the route a deployment uses. The demo has no sign-in, says so, and lists sample people instead (`config/roles.json` `signin`), each tied to one view level and one landing page. |
| `#/console` | Elevate's staff console, a full-screen client picker in Elevate's own brand (`config/brands.json` `elevate`, the wordmark in `src/img/`). A search field first, focused on arrival: type to filter over company, industry, entity and system, arrow keys move the highlight, Enter opens that client at its top level, Escape clears. Then the four stats, Recently opened (the last four, kept in the browser), industry chips, a sort, and one dense row per client in `config/industries.json` (mark, industry, scope, finance system, close, three figures from its own extract, a 12-month spark, Open and Sign-in view). It is light grey and charcoal on purpose, so it never reads as the dark, scenic front door. Inside a client, the top bar and the rail carry the way back. |

⛔ **Neither door is a permission system.** Picking a person only sets the view
level. Pages are still decided in `settings.js`, scope in `query.js` and money
in `fmt.js`. A signed-in person sees their own name in the top bar and signs
out rather than switching level, and every page route still works with nobody
signed in, which is how the gate walks the Hub. In a deployment the session is
Microsoft's and the level comes from the job title. Code in `src/js/gate.js`.

## The three honest states

The connector catalogue marks every entry as one of:

| State | Means |
| --- | --- |
| **Live** | Run against a real company's data in production. Sage Intacct, QuickBooks Online, Procore, SharePoint, Teams, Outlook, Planner, monday.com, monday CRM. |
| **Adapter built** | Code written and tested against fixtures, not yet pointed at a live tenant. ADP. |
| **Available** | The vendor's API and auth route are confirmed, the adapter is not written. Everything else. |

A demo that blurs those three is a demo that gets caught in the first meeting.
Never promote an entry's state without a measurement.

## Running it

```
cd tools/hub
python data/gen.py           # regenerate the sample data (deterministic)
python build.py              # assemble dist/
python build.py --serve 8000
```

Then open `http://127.0.0.1:8000/`. It must be served over http, not opened as
a file: the configuration and the data are fetched, and ES modules will not
load from `file://`.

## The gate

```
node tests/probe.js          # the full walk: seven industries, nine levels, every page
node tests/probe.js --quick  # one industry
node tests/probe.js --only restaurants   # one named industry
node tests/probe.js --shots  # also write screenshots to tests/shots
node tests/probe.js --dist <path>   # any other build, a client's included
```

**29,211 checks on the demo.** Every page of every view level of every industry is
opened, and the probe asserts that it drew without throwing, that the console is
clean, that nothing reads `NaN` or `undefined`, that there is no sideways scroll
at 1440 or 390, that the statements tie, that every KPI resolves to a real
number, and that a level with no money permission leaks no currency anywhere. It
runs one Chromium at a time on purpose: two in a small container gets the second
killed, and a killed browser reads exactly like a broken page.

It keeps earning its keep, and every one of these was a real defect the eye had
passed over: a `$2.10` threshold written into prose where a no-money level could
read it, a `$comment` key walked as though it were a page, a statement line the
model declared and no extract carried, a position summed as if it were a flow
(a house margin of -222%, a contract 5,356% complete), a percent change OF a
percentage, forty-eight scatter labels written over each other, a panel left
with 1,810px of nothing in it, and a figure strip laid out inside the panel grid
twice.

⛔ Several of those were found by a check written for something else. A gate is
worth more than the bug it was written for.

## How it is put together

```
config/
  product.json      the page catalogue, the module list, the statement model
  connectors.json   77 softwares, nine categories, auth route and API each
  industries.json   seven profiles, in front-door order: company, unit of work, measures, KPIs, software
  brands.json       seven brand kits, plus the validated chart palette
  roles.json        nine view levels, and the sample people the demo sign-in offers
data/gen.py         the sample data engine
src/
  index.html        the shell
  hub.css           the look. No brand colour is hard-coded anywhere in it.
  js/
    settings.js     the client's configuration, and the one apply() that lands it
    query.js        the fact layer. Role scope is applied here and nowhere else.
    chart.js        hand-drawn SVG charts. No chart library.
    fmt.js          formatting, and the one place a money permission is enforced
    ui.js           verdict, strip, panel, table
    cms.js          the settings console
    gate.js         the client sign-in and the Elevate console
    pages/          finance (8 pages), ops (4), start and the lighter modules
    app.js          rail, top bar, router, exports, the __hub probe surface
build.py            assembles dist/ for GitHub Pages
tests/probe.js      the gate
```

Two rules the code holds to, both bought the expensive way on Core BI:

- **One place per rule.** Role scope is applied in `query.js` only. The money
  permission is enforced in `fmt.js` only. Thirty pages cannot each get it
  right; one function can.
- **The pickers are drawn in the page**, never a native `<select>`. A native
  popup is painted outside the document, so a screenshot cannot capture it and
  a headless screenshot call hangs while one is open.

## What is deliberately not built

- **No live API calls.** Every connector in the demo reads the sample extract.
  The adapters that are marked live exist in the Core BI build and come across
  when a real client is wired, which is configuration plus credentials, not
  development.
- **No write path.** Nothing in this product writes to a source system. That
  is a product decision, not an omission.
- **No single-file build.** ES modules will not load from `file://`, so the
  demo is served, not emailed. If emailing one file ever matters, it means
  inlining the modules, which is a small bundler and a day of work.

## Deploying

**Automatic since 2026-11-05.** `.github/workflows/hub-publish.yml` in agentic-os mirrors `tools/hub/` into
`Powered-By-Elevate/hub` on every merge to main that touches it, and that repository's Pages workflow serves
it. Nobody publishes by hand and no session needs the hub repository attached. Check it worked with
`curl -s https://powered-by-elevate.github.io/hub/js/app.js | grep -c <a function the change added>`.

It needs one secret, set once: `HUB_DEPLOY_TOKEN` on agentic-os (Settings > Secrets and variables > Actions),
a fine-grained personal access token with repository access to `Powered-By-Elevate/hub` only and Contents
read and write. Without it the workflow fails at its first step and says so. `tenant/` and `MULTI-TENANT.md`
never cross over, because the hub repository is public.

`dist/` is static files and nothing else. Any static host serves it. For
GitHub Pages, `deploy/pages.yml` is the workflow: drop it in the target repo
at `.github/workflows/pages.yml`, push `dist/` to the repo root, and Pages
serves it from the Actions build.

The permanent home is a repository of its own. A cloud session cannot create
one (`POST /orgs/{org}/repos` returns 403 for an integration token, and
Powered-By-Elevate is a user account rather than an organisation, so the user
route is closed too), so the repository is created by hand once and the session
pushes to it from then on.

## The console (2026-12-09)

Matt: *"we just need to have an admin login that take you to a console with a company picker and i can just choose
whatever company i want and view the dashboard"*. An administrator is a person whose entry in the store carries
`"admin": true` (`user:<email>`, set by Elevate, never by a page). Signing in lands them on `/admin/`, a page of
every client with a search box. Opening one sets a twelve-hour cookie and from then on they are that client's
owner: they see what the client sees and every route answers for that client, so a change they make there is a
change for the client. The rail carries **Switch company** back to the console. Anyone else gets 404 on `/admin/`
and their cookie is never read (`tenant/portal/functions/admin/`, `whoIs` in `_lib.js`).

## Adding a sign-in connection (2026-12-09)

A vendor that connects by OAuth is one entry in `tenant/portal/functions/_oauth.js` `VENDORS` (where to send the
person, where to trade the code, how the app's secret is sent, the read-only scopes, how to name the account). The
routes are shared: `/connect/<id>/start`, `/callback`, `/disconnect`, and `/machine/<id>/token` for the refresh. A
vendor is live the moment `HUB_<ID>_CLIENT_ID` and `HUB_<ID>_CLIENT_SECRET` exist on the Pages project: `connect/status`
then lists it under `ready` and every client's card for it turns from Request to Connect, with no per-client setting.
Its redirect address is `https://portal.elevatemanagedservices.com/connect/<id>/callback`.

First entries: Xero, HubSpot, Square, Smartsheet, Asana. ⚠️ Written from each vendor's documentation and proven only
against made-up answers (`node tenant/portal/test_oauth.mjs`, 40 checks). The first real connection of each is its
test. ⚠️ A connection is not a page: nothing reads these five into the Hub yet, so a client who connects one sees
"Connected" and no new figures until its reader is written in `tenant/sources.py`. The four hand-written
connections (QuickBooks, Procore, Ramp, Microsoft) and OwnerRez keep their own files. How every other vendor in the
catalog grants access is in `DEVELOPER-ACCESS.md`.

## The phone view (first cut, 2026-12-10)

`src/js/phone.js` and `src/phone.css` draw the same company as an app on a phone: a bottom tab bar, one scroll
of cards per tab, a sheet for a rental's detail. Tabs come from what the client's data carries (Home and Money
always, Rentals for a host, To do where there is a bookkeeping desk), and colours from the client's brand.
It draws only under 640px, and only when the client's file sets `tenant.phone` or the address carries
`?phone=1` (`?phone=0` turns the preview off; there is no full version button, a phone always gets the phone view). No client has `tenant.phone` yet, so today it is a preview.
Gate: `node tests/probe_phone.js` (every tab, period, card, sheet and the way out, in every industry at every level, four widths, light and dark; add `--site <dir>` for a client's own build).
