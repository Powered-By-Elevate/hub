#!/usr/bin/env python3
"""
The Hub's sample data engine.

One generator, seven industries. It writes a data file per industry profile that
the dashboard reads exactly as it would read a real company's extract, so the
demo exercises the same code path a client does: nothing in the app knows the
figures were invented.

Three rules it holds to, because a demo that does not hold to them is the thing
a CFO catches in the first ten minutes:

  1. Deterministic. A seeded generator, so running it twice produces the same
     file and a test can assert on a number.
  2. The balance sheet balances. Cash is the plug, which is how a projection
     balances in real life, and the generator refuses to finish if any month
     is out by more than a dollar.
  3. The unit figures roll up to the statement. A job's earned revenue, a
     store's sales, a truck's linehaul: summed across units they equal the
     revenue line for that month, to the cent. A dashboard whose detail does
     not tie to its summary is worse than no dashboard.

    python3 data/gen.py              # all seven
    python3 data/gen.py --only tech  # one
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "out"

MONTHS_BACK = 30           # 30 months, so year-on-year and TTM both work
LAST_MONTH = (2026, 10)    # the open month
CLOSED_THROUGH = "2026-09"  # signed off; October is tentative


# ---------------------------------------------------------------- randomness

class Rand:
    """A small deterministic generator. Same seed, same numbers, every run."""

    def __init__(self, seed: int):
        self.s = seed & 0x7FFFFFFF or 1

    def next(self) -> float:
        self.s = (self.s * 48271) % 0x7FFFFFFF
        return self.s / 0x7FFFFFFF

    def around(self, center: float, spread: float) -> float:
        """center, plus or minus up to spread (as a fraction of center)."""
        return center * (1 + (self.next() * 2 - 1) * spread)

    def pick(self, items):
        return items[int(self.next() * len(items)) % len(items)]

    def int_between(self, lo: int, hi: int) -> int:
        return lo + int(self.next() * (hi - lo + 1)) % (hi - lo + 1)


def seed_of(text: str) -> int:
    h = 2166136261
    for ch in text:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h & 0x7FFFFFFF


def sid(ind: dict) -> str:
    """What an industry's figures are drawn from. A profile's own "seed" gives it figures of its own: without one,
    every contractor demo showed the same $42.5M (Matt, 2026-12-23: "tailored to each company")."""
    return ind.get("seed") or ind["id"]


# ------------------------------------------------------------------- months

def month_list() -> list[str]:
    y, m = LAST_MONTH
    out = []
    for i in range(MONTHS_BACK):
        mm = m - i
        yy = y
        while mm <= 0:
            mm += 12
            yy -= 1
        out.append(f"{yy:04d}-{mm:02d}")
    return list(reversed(out))


# -------------------------------------------------------------------- names

PLACES = [
    "Marlow", "Kestrel", "Fairhope", "Brightwater", "Caldwell", "Ashmore",
    "Pinehurst", "Westvale", "Rockford", "Harlow", "Stonebridge", "Elmgrove",
    "Northgate", "Clearfield", "Summerton", "Briar Hollow", "Granby", "Linden",
]

JOB_KINDS = [
    "Elementary School", "Middle School", "Distribution Center", "Medical Office",
    "Apartments", "Town Center", "Logistics Park", "Civic Center", "Clinic",
    "Mixed Use", "Warehouse", "Senior Living", "Fire Station", "Library",
]

PRODUCT_LINES = ["Core Platform", "Analytics", "Field Mobile", "Connect API"]

LANES = [
    "Atlanta to Memphis", "Charlotte to Richmond", "Nashville to Louisville",
    "Greenville to Atlanta", "Birmingham to Jackson", "Columbia to Savannah",
    "Knoxville to Lexington", "Macon to Orlando",
]

CATEGORIES = ["Apparel", "Home", "Outdoor", "Gift", "Pantry"]

# An economic developer names a prospect by a code until the company announces,
# which is how a confidential site search is actually run.
CODE_NAMES = ["Falcon", "Summit", "Cedar", "Lantern", "Harbor", "Atlas", "Keystone", "Meridian",
              "Copper", "Juniper", "Beacon", "Granite", "Orion", "Willow", "Sterling", "Aspen"]
ECON_KINDS = {"Attraction": ["Corporate HQ", "Advanced manufacturing", "R&D center", "Regional office"],
              "Expansion": ["Headquarters expansion", "Plant expansion", "Medical expansion", "Office expansion"],
              "Redevelopment": ["Mixed-use redevelopment", "Hotel", "Retail center", "Coworking"]}

# What a restaurant group pursues: work that adds covers or a site, never a
# shop category. Construction pursues its own job kinds, the rest use CATEGORIES.
PURSUITS = {"construction": JOB_KINDS,
            "econdev": ["Corporate HQ relocation", "Advanced manufacturing plant", "Medical office expansion",
                        "Class A office lease", "Mixed-use redevelopment", "Hotel development",
                        "R&D center", "Dealership expansion"]}

# Who a company sells to. A profile that names its pursuit (config "pursuit") chases
# customers, so its pipeline is named for them and never for the company's own places:
# a retailer's pipeline read "Harlow Gift" beside a store called Harlow (2026-12-04).
ORGS = ["Alder & Finch", "Bexley Group", "Corvin Holdings", "Dunmore & Co", "Eastlake Partners", "Fenwick Brothers",
        "Galloway Group", "Hollins & Wray", "Ironbridge Co", "Jessamy Group", "Kingsmere", "Lockhart & Sons",
        "Merrow Group", "Norcott Holdings", "Oakhurst & Co", "Pemberton Group", "Quillan Partners", "Redfern Group",
        "Sable Ridge", "Thornbury & Co", "Underhill Group", "Varden Holdings", "Wexcombe", "Yarrow Partners"]
# More of them, for a trade whose pipeline holds more than 24 (config "pipelineDeals"). A list of
# its own: lengthening ORGS would move every name the shared stream picks from it.
ORGS_MORE = ["Abbotsford Group", "Brackley & Co", "Calloway Partners", "Denholm Group", "Everard Holdings",
             "Farrow & Vale", "Greaves Brothers", "Halewood", "Inskip & Co", "Ketteridge Group", "Langmere",
             "Marchbank & Sons", "Northcote Partners", "Orrin Holdings", "Penhallow", "Rushton & Co"]

# A restaurant's format sets its seats, its check and how much of the group's
# sales it carries. Flagships seat more and sell dearer, an express counter
# turns a cheap check fast.
RESTAURANT_FORMATS = {
    "Flagship": {"seats": 160, "check": 46.0, "weight": 1.5},
    "Neighborhood": {"seats": 120, "check": 33.0, "weight": 1.0},
    "Express": {"seats": 80, "check": 21.0, "weight": 0.7},
    "Catering": {"seats": 0, "check": 38.0, "weight": 1.1},   # no dining room, so no turns
}

# What a visit earns, by clinic specialty (net of payer contractual adjustments).
HEALTH_SPECIALTY = {"Primary care": 168.0, "Pediatrics": 142.0, "Urgent care": 196.0,
                    "Women's health": 214.0, "Physical therapy": 118.0}

# Names for the sample people. A demo whose owner column reads "PM A" tells a
# prospect they are looking at a placeholder, which is the one thing a demo
# cannot afford, so the sample set carries people with names.
FIRST = ["Alice", "Marcus", "Dana", "Priya", "Owen", "Lena", "Caleb", "Nina",
         "Victor", "Ruth", "Omar", "Grace", "Elliot", "Sofia", "Hugh", "Maya"]
LAST = ["Reed", "Hale", "Monroe", "Pike", "Vance", "Ashford", "Bell", "Okafor",
        "Castellan", "Duarte", "Whitlock", "Nakamura", "Ibarra", "Sterne"]


def person(rnd: "Rand") -> str:
    return f"{rnd.pick(FIRST)} {rnd.pick(LAST)}"


CODE_NAMES = ["Aurora", "Birch", "Compass", "Delta", "Ember", "Forge", "Granite", "Heron", "Ivy", "Jasper",
              "Kite", "Linden", "Mariner", "Nova", "Orchard", "Pioneer", "Quarry", "Ridge", "Sparrow", "Timber",
              "Upland", "Vista", "Willow", "Yarrow", "Zephyr", "Anchor", "Bramble", "Cobalt", "Drift", "Echo",
              "Fathom", "Garnet", "Hollow", "Indigo", "Juno", "Kestrel", "Laurel", "Maple", "Nimbus", "Onyx",
              "Pine", "Quill", "Raven", "Slate", "Tundra"]


def one_staff(data: dict) -> None:
    """One office, one set of people (2026-12-04). The pipeline's owners and whoever filed a
    document were drawn apart from the people who own the units, so a company of a dozen
    showed Dana Reed on one page, Elliot Reed on the next and three Okafors filing its
    documents. They are the unit owners now. Nothing is drawn, so no figure moves."""
    crew = sorted({u["owner"] for u in data.get("units", []) if u.get("owner")})
    if not crew:
        return
    pipe = data.get("pipeline") or {}
    owners = pipe.get("owners") or []
    key = lambda o: o["name"] if isinstance(o, dict) else o
    if owners and len(crew) >= len(owners):
        swap = {key(o): crew[i] for i, o in enumerate(owners)}
        for o in owners:
            if isinstance(o, dict):
                o["name"] = swap[o["name"]]
        if owners and not isinstance(owners[0], dict):
            pipe["owners"] = [swap[o] for o in owners]
        for r in (pipe.get("rows") or []) + (pipe.get("closed") or []):
            if r.get("owner") in swap:
                r["owner"] = swap[r["owner"]]
    # An economic developer's pipeline is code names. "Stonebridge Dealership expansion" four
    # times over read as generated, and nothing tied it to the projects page's Project Falcon.
    if data.get("meta", {}).get("industry") == "econdev":
        used = {u["name"] for u in data.get("units", [])}
        codes = [c for c in CODE_NAMES if f"Project {c}" not in used]
        for i, r in enumerate((pipe.get("rows") or []) + (pipe.get("closed") or [])):
            nm = r.get("name") or ""
            place = next((p for p in sorted(PLACES, key=len, reverse=True) if nm.startswith(p + " ")), None)
            if place and i < len(codes):
                kind = nm[len(place) + 1:]
                r["name"] = f"Project {codes[i]} · {kind[0].lower() + kind[1:] if not kind[:3].isupper() else kind}"
        # A project still under a code name has not been announced. It is under its
        # performance agreement, which is why its hires are being counted.
        for u in data.get("units", []):
            if u["name"].startswith("Project ") and u.get("status") == "Announced":
                u["status"] = "Under agreement"
    # The people who own the work are on the payroll. HR drew its own eleven, so the five
    # project owners were nowhere in the roster.
    people = data.get("people") or {}
    roster = (people.get("hr") or {}).get("roster") or []
    if roster and len(roster) >= len(crew):
        have = {r["n"] for r in roster}
        need = [c for c in crew if c not in have]
        parts = lambda nm: set(nm.split(" "))
        clash = [r for r in roster if r["n"] not in crew and any(parts(r["n"]) & parts(c) for c in need)]
        rest = [r for r in roster if r["n"] not in crew and r not in clash]
        swap = {r["n"]: c for r, c in zip(clash + rest, need)}
        if swap:
            text = json.dumps(people)
            for old, new in swap.items():
                text = text.replace(old, new)
            data["people"] = json.loads(text)
    docs = data.get("docs") or {}
    filed = [d for f in docs.get("folders") or [] for d in f.get("docs") or []] + (docs.get("recent") or [])
    for d in filed:
        if d.get("by"):
            d["by"] = crew[sum(map(ord, d["by"])) % len(crew)]


def people_pool(rnd: "Rand", n: int) -> list[str]:
    """n distinct names, so a scorecard never lists the same person twice."""
    out: list[str] = []
    guard = 0
    while len(out) < n and guard < n * 40:
        guard += 1
        nm = person(rnd)
        if nm not in out:
            out.append(nm)
    while len(out) < n:                      # exhausted the pool: number them
        out.append(f"{person(rnd)} ({len(out)})")
    # A crew of six drew three people named Pike (2026-12-04). When the crew fits the list,
    # nobody shares a surname or a first name. No extra draw: the stream feeds the ledger.
    for part, pool in ((1, LAST), (0, FIRST)):
        if n > len(pool):
            continue
        seen: set[str] = set()
        for i, nm in enumerate(out):
            w = nm.split(" ")
            while w[part] in seen:
                w[part] = pool[(pool.index(w[part]) + 1) % len(pool)]
            seen.add(w[part])
            out[i] = " ".join(w)
    return out


# ------------------------------------------------------------------ helpers

def round2(x: float) -> float:
    return round(x + 0.0, 2)


def spread_to_total(parts: list[float], total: float) -> list[float]:
    """Scale parts so they sum to total exactly, to the cent."""
    s = sum(parts)
    if s == 0:
        return [0.0] * len(parts)
    out = [round2(p * total / s) for p in parts]
    out[-1] = round2(out[-1] + (round2(total) - round2(sum(out))))
    return out


# ------------------------------------------------------------------- units

def build_units(ind: dict, rnd: Rand) -> list[dict]:
    kind = ind["id"]
    n = ind["model"]["units"]
    ents = [e["id"] for e in ind["entities"]]
    ents = ents * 2 if len(ents) == 1 else ents   # ponytail: a one-company prospect keeps every unit on its one entity
    if ind.get("entityShare"):                       # whose unit each one is, dealt in this order: [0, 0, 1, 2]
        ents = [ents[i] for i in ind["entityShare"]]
    units: list[dict] = []

    # The people who carry the work. Each industry has a sensible number of
    # them, and a unit is handed to one by position so the same person carries
    # several, which is what makes a workload page worth drawing.
    #
    # They used to be "PM A" through "PM F". A demo whose owner column reads
    # like that tells a prospect they are looking at a placeholder, and a
    # workload page is specifically about people.
    crew = people_pool(rnd, ind["model"].get("crew") or min(n, {"construction": 6, "education": 6, "retail": 8,
                                    "industrial": 6, "logistics": 12, "tech": 4,
                                    "restaurants": 4, "healthcare": 4, "econdev": 4, "services": 3}[kind]))

    if kind in ("services", "restaurants", "industrial", "healthcare") and ind.get("unitList"):
        # The company's own service lines, locations or work centers, named one by one.
        status = {"services": "Active", "industrial": "Running"}.get(kind, "Open")
        for i, spec in enumerate(ind["unitList"]):
            units.append({"id": f"{kind[0].upper()}{i + 1:02d}", "short": spec["name"], "entity": ents[i % len(ents)],
                          "status": status, "owner": crew[i % len(crew)], **spec})
            if kind == "restaurants":
                units[-1].setdefault("seats", RESTAURANT_FORMATS[spec["format"]]["seats"])
    elif kind == "construction":
        taken: set[str] = set()
        for i in range(n):
            seed = f"{24 + (i * 3) // n}-{101 + i * 7 % 380:03d}"
            place, jk = rnd.pick(PLACES), rnd.pick(JOB_KINDS)
            kinds = ind.get("jobKinds")               # a profile's own kinds of job, dealt in turn so each one shows
            if isinstance(kinds, dict):               # a company with its own divisions: each one's kinds are its own
                kinds = kinds[ents[i % len(ents)]]
            if kinds:
                nth = sum(1 for u in units if u["entity"] == ents[i % len(ents)]) if isinstance(ind["jobKinds"], dict) else i
                jk, seed = kinds[nth % len(kinds)], sid(ind) + seed
            while f"{place} {jk}" in taken:           # two jobs were both "Stonebridge Logistics Park"
                place = PLACES[(PLACES.index(place) + 1) % len(PLACES)]
            name = f"{place} {jk}"
            if ind.get("jobFor"):                     # work made for a customer, not built at a place: a machine order
                name = f"{jk}, {(ORGS + ORGS_MORE)[(seed_of(sid(ind)) + i + i // 40) % 40]}"
            taken.add(name)
            # Start and duration are the job's, not the month's, so percent
            # complete can only rise and the status agrees with it. Rolling
            # status separately let a job read "In progress" at 100%.
            start = (seed_of(seed) % 34) - 6         # months, relative to the window
            lo, hi = ind.get("jobMonths") or (14, 33)
            dur = lo + seed_of(seed + "dur") % (hi - lo + 1)   # 14 to 33 months on site
            if ind.get("jobMonths"):                 # short work turns over: spread the starts so every month has some
                start = -(lo // 2) + round((MONTHS_BACK + lo // 2 - 3) * (i / max(1, n - 1)) ** 0.7)   # more of them lately
            # A job number's year was its position in the list, so 24-101 could go on site
            # in 2026. It is the year of the first month the job earns (index start + 1).
            y0, m0 = LAST_MONTH
            first = y0 * 12 + m0 - 1 - (MONTHS_BACK - 1) + start + 1
            num = f"{first // 12 % 100}-{101 + i * 7 % 380:03d}"
            rnd.int_between(1, 11)                   # the old "started" draw, kept so the stream holds
            pct_now = min(1.0, max(0.01, (MONTHS_BACK - 1 - start) / dur))
            units.append({
                "id": num, "name": f"{num} {name}", "short": name,
                "entity": ents[i % len(ents)],
                "status": ("Complete" if pct_now >= 1.0
                           else "Starting" if pct_now < 0.12 else "In progress"),
                "owner": crew[i % len(crew)],
                "started": f"{first // 12}-{first % 12 + 1:02d}",
                "start": start, "dur": dur,
            })
    elif kind == "education" and ind.get("unitList"):
        # A single school read by grade level (or any named set of rooms): the
        # profile names each unit and its seats instead of the network's campuses.
        for i, spec in enumerate(ind["unitList"]):
            units.append({
                "id": spec.get("id") or f"C{i + 1}", "name": spec["name"], "short": spec.get("short", spec["name"]),
                # a grade has no single owner, so none is invented for it
                "entity": ents[0], "status": "Open", "owner": spec.get("owner", ""),
                "grades": spec.get("grades", ""), "capacity": spec["capacity"],
            })
    elif kind == "education":
        grades = ["K-5", "K-5", "6-8", "6-8", "9-12", "K-8"]
        for i in range(n):
            place = PLACES[i * 3 % len(PLACES)]
            units.append({
                "id": f"C{i + 1}", "name": f"{place} Academy", "short": place,
                "entity": ents[1] if grades[i % len(grades)] == "9-12" and len(ents) > 1 else ents[0],
                "status": "Open", "owner": crew[i % len(crew)],
                "grades": grades[i % len(grades)],
            })
    elif kind == "econdev":
        # Projects: the published ones carry their own name and figures from the
        # profile, the rest are confidential prospects under a code name.
        listed = ind.get("unitList") or []
        types = list(ECON_KINDS)
        for i in range(max(n, len(listed))):
            spec = listed[i] if i < len(listed) else {}
            typ = spec.get("type") or types[i % len(types)]
            start = spec.get("start", (seed_of(f"ed{i}") % 30) - 8)
            dur = spec.get("dur", 10 + seed_of(f"ed{i}dur") % 18)
            pct_now = min(1.0, max(0.01, (MONTHS_BACK - 1 - start) / dur))
            status = spec.get("status") or ("Complete" if pct_now >= 1.0 else
                                            "Announced" if pct_now >= 0.6 else
                                            "Active" if pct_now >= 0.2 else "Prospect")
            name = spec.get("name") or f"Project {CODE_NAMES[i % len(CODE_NAMES)]}"
            units.append({
                "id": spec.get("id") or f"P{i + 1:02d}", "name": name, "short": spec.get("short", name),
                "entity": ents[0], "status": status, "owner": crew[i % len(crew)],
                "type": typ, "kind": spec.get("kind") or rnd.pick(ECON_KINDS[typ]),
                "start": start, "dur": dur,
                "capex": spec.get("capex"), "sqft": spec.get("sqft"), "jobs": spec.get("jobs"),
                "note": spec.get("note", ""), "size": spec.get("size", 1.0),
                # a real announcement shows only what was announced: no floor area is invented for it
                "published": bool(spec.get("published")),
            })
    elif kind == "healthcare":
        # Each clinic has a specialty, which sets its visit fee and how many
        # patients a provider sees in a day.
        specs = ["Primary care", "Primary care", "Pediatrics", "Urgent care",
                 "Primary care", "Women's health", "Urgent care", "Physical therapy"]
        for i in range(n):
            place = PLACES[(i * 4 + 2) % len(PLACES)]
            units.append({
                "id": f"H{i + 1:02d}", "name": f"Demo Clinic {place}", "short": place,
                "entity": ents[1] if specs[i % len(specs)] == "Physical therapy" and len(ents) > 1 else ents[0],
                "status": "Open", "owner": crew[i % len(crew)],
                "specialty": specs[i % len(specs)],
            })
    elif kind == "retail" and ind.get("online"):   # one web shop: its units are product lines, not stores
        for i, nm in enumerate(ind["unitNames"]):
            units.append({"id": f"P{i + 1:02d}", "name": nm, "short": nm, "entity": ents[0], "status": "Selling",
                          "owner": crew[i % len(crew)] if ind["unit"].get("owner") else "", "format": "Product line"})
    elif kind == "retail":
        for i in range(n):
            place = PLACES[(i * 2 + i // 9) % len(PLACES)]   # the tenth store on takes the odd places
            units.append({
                "id": f"S{i + 1:02d}", "name": f"{place} Store", "short": place,
                "entity": ents[1] if i == n - 1 else ents[0],
                "status": "Trading" if i < n - 1 else "Online",
                "owner": crew[i % len(crew)],
                "format": "Flagship" if i < 2 else ("Mall" if i % 3 == 0 else "High street"),
            })
        units[-1]["name"] = "Online"
        units[-1]["short"] = "Online"
        units[-1]["format"] = "Ecommerce"
    elif kind == "restaurants":
        # The last location is the catering kitchen, booked to its own entity,
        # the way a group that caters runs it.
        for i in range(n):
            place = PLACES[(i * 5 + 1) % len(PLACES)]
            fmt = "Flagship" if i < 2 else ("Express" if i % 4 == 3 else "Neighborhood")
            units.append({
                "id": f"R{i + 1:02d}", "name": f"Demo Restaurant {place}", "short": place,
                "entity": ents[1] if i == n - 1 else ents[0],
                "status": "Open", "owner": crew[i % len(crew)],
                "format": fmt, "seats": RESTAURANT_FORMATS[fmt]["seats"],
            })
        units[-1].update({"name": "Catering kitchen", "short": "Catering", "format": "Catering",
                          "status": "Catering", "seats": 0})
    elif kind == "industrial":
        for i in range(n):
            plant = "Plant 1" if i < n // 2 else "Plant 2"
            # One number per line, the company's (2026-12-07): the full name counted within the plant
            # and the short one across the company, so Line 5 also read as Plant 2 Line 1.
            units.append({
                "id": f"L{i + 1}", "name": f"{plant} · Line {i + 1}", "short": f"Line {i + 1}",
                "entity": ents[0] if i < n - 1 else ents[1],
                "status": "Running", "owner": crew[i % len(crew)],
                "plant": plant,
            })
    elif kind == "logistics":
        for i in range(n):
            units.append({
                "id": f"{2100 + i * 3}", "name": f"Unit {2100 + i * 3}", "short": f"{2100 + i * 3}",
                "entity": ents[0] if i < n - 6 else ents[1],
                "status": "In service" if rnd.next() > 0.08 else "In shop",
                "owner": crew[i % len(crew)],
                "lane": LANES[i % len(LANES)],
                "terminal": ["Atlanta", "Charlotte", "Nashville"][i % 3],
            })
    elif kind == "services":
        # Clients. ponytail: named for a studio (the one services client is a photographer), a profile's
        # "clientKinds" renames them for an agency or a firm. (LAST[i % 14], kinds[i % 4]) is unique to 28.
        kinds = ind.get("clientKinds") or ["family", "wedding", "brand session", "portraits"]
        for i in range(n):
            nm = f"{LAST[i % len(LAST)]} {kinds[i % len(kinds)]}"
            if i < len(ind.get("unitNames") or []):   # a business whose units have names of their own (a host's rentals)
                nm = ind["unitNames"][i]
            units.append({
                "id": f"C{i + 1:02d}", "name": nm, "short": nm,
                "entity": ents[i % len(ents)], "status": ind.get("unitStatus") or ("Booked" if i < n // 3 else "Delivered"),
                "owner": crew[i % len(crew)],
            })
    else:  # tech
        for i in range(n):
            units.append({
                "id": f"P{i + 1}", "name": PRODUCT_LINES[i % len(PRODUCT_LINES)],
                "short": PRODUCT_LINES[i % len(PRODUCT_LINES)],
                "entity": ents[0], "status": "Live" if i < 3 else "Beta",
                "owner": crew[i % len(crew)],
            })
    return units


# ------------------------------------------------------------- the statement

class NeedLift(Exception):
    """The opening equity was too thin and cash went under. Carries the shortfall."""

    def __init__(self, amount: float):
        super().__init__(f"lift {amount:,.0f}")
        self.amount = amount


def build(ind: dict, product: dict, lift: float = 0.0) -> dict:
    model = ind["model"]
    # A profile may name its own statement lines (config "lines"). A name on a line that
    # does not exist would be dropped without a word, so it stops the build instead.
    unknown = set(ind.get("lines", {})) - {l["id"] for l in product["statement"]["pl"] + product["statement"]["bs"]}
    if unknown:
        raise SystemExit(f"{ind['id']}: lines names {sorted(unknown)}, which the statement does not have")
    months = month_list()
    rnd = Rand(seed_of(sid(ind)))
    ents = ind["entities"]
    units = build_units(ind, rnd)

    # entity weights: the first entity carries most of the business
    weights = []
    for i, _e in enumerate(ents):
        weights.append(1.0 if i == 0 else (0.34 if i == 1 else 0.17))
    wsum = sum(weights)
    weights = [w / wsum for w in weights]

    pl_rows: list[dict] = []
    bs_rows: list[dict] = []
    budget_rows: list[dict] = []
    unit_facts: list[dict] = []
    cash_rows: list[dict] = []

    unit_weight = {u["id"]: rnd.around(1.0, 0.55) for u in units}
    if ind["id"] == "education" and ind.get("unitList"):   # grades in one school share one funding rate: weight by seats, not by chance
        unit_weight = {u["id"]: u["capacity"] * (0.97 + 0.06 * (unit_weight[u["id"]] % 0.1) * 10) for u in units}
    if ind["id"] == "restaurants":   # a flagship carries more than an express counter
        for u in units:
            unit_weight[u["id"]] *= RESTAURANT_FORMATS[u["format"]]["weight"]
    for u in units:
        if "weight" in u:
            unit_weight[u["id"]] = u["weight"] * (0.97 + 0.06 * (unit_weight[u["id"]] % 0.1) * 10)
    for u, w in zip(units, ind.get("unitWeights") or []):   # what each named unit carries of the sales
        unit_weight[u["id"]] = w
    for u in units:   # the online shop is a channel, not the smallest store (it drew 3.5% of sales by chance)
        if u.get("format") == "Ecommerce":
            unit_weight[u["id"]] *= 3
    # a couple of units are deliberately in trouble: a demo needs something to find
    # A demo where nothing is ever seriously wrong does not sell, and a
    # dashboard nobody watches catch something is a dashboard nobody trusts.
    # Three or four across a portfolio, spread out, never the first row.
    trouble = [units[i]["id"] for i in ind.get("trouble", (2, 5, 9, 14)) if i < len(units)]
    if ind["id"] == "education" and not ind.get("unitList"):
        # Funding follows the students. A campus's share was pure chance, so one network paid
        # $5,518 a student at one campus and $29,986 at another (2026-12-04). It is the seats
        # the campus fills, within 7% either way.
        seats = {"K-5": 480, "6-8": 420, "9-12": 620, "K-8": 560}
        fill = {u["id"]: (0.66 if trouble.index(u["id"]) == 0 else 0.78) if u["id"] in trouble else 0.93 for u in units}
        unit_weight = {u["id"]: seats[u["grades"]] * fill[u["id"]] * (0.93 + 0.14 * (unit_weight[u["id"]] % 0.1) * 10)
                       for u in units}

    # ⛔ A COMPANY'S BOOKS ARE ITS OWN UNITS' BOOKS (2026-12-04). The split between companies
    # was a fixed 75/25 while revenue was shared between units by their own weights, so
    # picking a company showed Finance one revenue and Operations another (Demo Rehab booked
    # $7.5M with one clinic carrying $2.1M). Where every company has a unit, its weight is its
    # units' weight and its revenue and cost each month are theirs to the cent. Nothing is
    # drawn here, so the group's revenue is what it was. A profile with a company that has no
    # unit (the prospects) keeps the fixed split, under one group "*".
    by_units = all(any(u["entity"] == e["id"] for u in units) for e in ents)
    if by_units:
        weights = [sum(unit_weight[u["id"]] for u in units if u["entity"] == e["id"]) / sum(unit_weight.values())
                   for e in ents]

    re_open = model["revM0"] * 12 * 0.21 + lift   # retained earnings opening
    cap = model["revM0"] * 12 * 0.08
    debt0 = model["debt"]
    fa0 = model["revM0"] * 12 * (0.9 if ind["id"] in ("industrial", "logistics", "education", "restaurants")
                                  else 0.45 if ind["id"] == "healthcare" else 0.22)
    inv_rate = {"retail": 0.72, "industrial": 0.55, "construction": 0.09,
                "logistics": 0.04, "education": 0.02, "tech": 0.01,
                "restaurants": 0.07, "healthcare": 0.03, "econdev": 0.0, "services": 0.0}[ind["id"]]   # about a week of food on the shelf

    # ⛔ EVERY LINE UP 24.6% (2026-12-04). Overhead and depreciation were a fixed share of the
    # month's revenue, so the statement read as one number printed nine times. Now half of
    # overhead follows revenue and half follows a slower trend with no season in it (rent and
    # salaries do not halve in a slow month), each kind of overhead drifts its own way,
    # depreciation is a rate on the fixed assets, and gross margin leans a little across the
    # window. All of it is seeded by name: no draw is added, so revenue is as it was.
    # ponytail: 50/50 and a 0.6 pace are one setting for every industry, a per-industry
    # "fixedShare" in the model if one of them needs its own.
    mid = MONTHS_BACK // 2
    slow_g = model["growth"] * 0.6
    oh_tilt = [(seed_of(sid(ind) + k) % 25 - 12) / 100 for k in ("labor", "facility", "equip", "sales", "admin")]
    gs = seed_of(sid(ind) + "gm")
    gm_tilt = (1 if gs % 2 else -1) * (0.02 + gs // 2 % 3 * 0.01)
    dep_rate = model["capex"] * 0.62 * model["revM0"] / fa0   # opens where the old rule opened

    ni_cum_prior = 0.0
    fa = fa0
    debt = debt0
    min_cash = None
    cash_floor = model["revM0"] * model.get("cashMonths", 0.6)   # a demo company holds at least a few weeks of cash

    for mi, month in enumerate(months):
        y, m = int(month[:4]), int(month[5:])
        season = model["season"][m - 1]
        rev_total = model["revM0"] * ((1 + model["growth"]) ** mi) * season
        rev_total = rnd.around(rev_total, 0.045)

        # --- the P&L, per entity
        rev_parts = spread_to_total([rnd.around(w, 0.06) for w in weights], rev_total)
        if by_units:   # the draw above is kept so the sequence holds, then the units decide
            earned = unit_revenue(ind, mi, rev_total, units, unit_weight)
            rev_parts = [round2(sum(earned.get(u["id"], 0.0) for u in units if u["entity"] == e["id"])) for e in ents]
        month_ni = 0.0
        ledger = {"cor": {}, "labor": {}}   # what the units' own costs must tie to, by company
        for ei, ent in enumerate(ents):
            rev = rev_parts[ei]
            lean = (mi - mid) / mid
            gm = rnd.around(model["gm"] * (1 + gm_tilt * lean), model.get("gmSpread", min(0.14, 0.02 / model["gm"])))   # two points either way, whatever the margin
            cor = round2(rev * (1 - gm))
            gp = round2(rev - cor)
            share = weights[ei] if ei else 1 - sum(weights[1:])
            steady = model["revM0"] * (1 + model["growth"]) ** mid * (1 + slow_g) ** (mi - mid)
            oh_total = round2((rev_total + steady) / 2 * model["ohPct"] * share)
            oh_split = spread_to_total([w * (1 + d * lean) for w, d in zip((
                rnd.around(0.52, 0.1), rnd.around(0.13, 0.2), rnd.around(0.12, 0.3),
                rnd.around(0.1, 0.3), rnd.around(0.13, 0.2),
            ), oh_tilt)], oh_total)
            dep = round2(fa * dep_rate * share)
            interest = round2(debt * weights[ei] * 0.0695 / 12)
            other = round2(rnd.around(rev * 0.004, 0.9))
            ebitda = round2(gp - oh_total)
            ni = round2(ebitda - dep - interest + other)
            month_ni += ni
            key = ent["id"] if by_units else "*"
            ledger["cor"][key] = ledger["cor"].get(key, 0.0) + cor
            ledger["labor"][key] = ledger["labor"].get(key, 0.0) + oh_split[0]

            for line, amount in (
                ("rev", rev), ("cor", cor), ("gp", gp),
                ("labor", oh_split[0]), ("facility", oh_split[1]), ("equip", oh_split[2]),
                ("sales", oh_split[3]), ("admin", oh_split[4]), ("oh", oh_total),
                ("ebitda", ebitda), ("dep", dep), ("int", interest), ("other", other), ("ni", ni),
            ):
                pl_rows.append({"m": month, "e": ent["id"], "l": line, "v": round2(amount)})

            # --- budget: the plan, set before the year, deliberately wrong in places
            if y >= 2025:
                bias = 1.0 + (0.06 if ind["id"] == "tech" else 0.03) - (0.11 if m in (7, 8) else 0)
                brev = round2(rev / rnd.around(1.0, 0.09) * bias)
                bcor = round2(brev * (1 - model["gm"]))
                boh = round2(oh_total / rnd.around(1.0, 0.05))
                for line, amount in (
                    ("rev", brev), ("cor", bcor), ("gp", round2(brev - bcor)),
                    ("oh", boh), ("ebitda", round2(brev - bcor - boh)),
                    ("ni", round2(brev - bcor - boh - dep - interest)),
                ):
                    budget_rows.append({"m": month, "e": ent["id"], "l": line, "v": amount})

        # --- the fleet of units, tied to the month's revenue
        write_unit_facts(ind, month, mi, rev_total, units, unit_weight, trouble, rnd, unit_facts, ledger)

        # --- the balance sheet, per entity, cash as the plug
        fy_start = mi - (m - 1) if m <= mi + 1 else 0
        ytd_ni = sum(r["v"] for r in pl_rows
                     if r["l"] == "ni" and r["m"][:4] == month[:4] and r["m"] <= month)
        fa = round2(fa + rev_total * model["capex"] - sum(
            r["v"] for r in pl_rows if r["l"] == "dep" and r["m"] == month))
        debt = round2(debt - debt0 / 240)

        ar_total = round2(rev_total * model["dso"] / 30.4)
        inv_total = round2(rev_total * inv_rate)
        ap_total = round2(rev_total * (1 - model["gm"]) * model["dpo"] / 30.4)
        # Billed ahead of the service: a software company holds months of revenue it has been
        # paid and not yet earned (model "deferredMonths"). Cash is the plug, so it rises with it.
        accr_total = round2(sum(r["v"] for r in pl_rows if r["l"] == "labor" and r["m"] == month) * 0.42
                            + rev_total * model.get("deferredMonths", 0))
        oca_total = round2(rev_total * 0.06)
        ooa_total = round2(rev_total * 0.09)
        ocl_total = round2(rev_total * 0.05)
        cd_total = round2(debt0 / 20)
        ltd_total = round2(debt - cd_total)
        re_total = round2(re_open + ni_cum_prior)

        liab_eq = (ap_total + accr_total + cd_total + ltd_total + ocl_total
                   + cap + re_total + ytd_ni)
        assets_known = ar_total + inv_total + oca_total + fa + ooa_total
        cash_total = round2(liab_eq - assets_known)

        min_cash = cash_total if min_cash is None else min(min_cash, cash_total)

        for line, total in (
            ("cash", cash_total), ("ar", ar_total), ("inv", inv_total), ("oca", oca_total),
            ("fa", fa), ("ooa", ooa_total), ("ap", ap_total), ("accr", accr_total),
            ("cd", cd_total), ("ltd", ltd_total), ("ocl", ocl_total),
            ("cap", cap), ("re", re_total), ("cy", round2(ytd_ni)),
        ):
            parts = spread_to_total([rnd.around(w, 0.05) for w in weights], total)
            for ei, ent in enumerate(ents):
                bs_rows.append({"m": month, "e": ent["id"], "l": line, "v": parts[ei]})

        # The three flows carry last month's cash to this month's, to the cent, so the cash page and the printed
        # cash flow statement are the balance sheet's own movement (2026-12-22: net income plus depreciation
        # alone was out by a quarter of a million on a company this size).
        inv_flow, fin_flow = round2(-rev_total * model["capex"]), round2(-debt0 / 240)
        op_flow = round2(month_ni + sum(r["v"] for r in pl_rows if r["l"] == "dep" and r["m"] == month))
        if cash_rows:
            inv_flow = round2(inv_flow - (ooa_total - ooa_last))
            op_flow = round2(cash_total - cash_rows[-1]["balance"] - inv_flow - fin_flow)
        ooa_last = ooa_total
        cash_rows.append({"m": month, "operating": op_flow, "investing": inv_flow, "financing": fin_flow, "balance": cash_total})

        if m == 12:
            ni_cum_prior = round2(ni_cum_prior + ytd_ni)

    if min_cash is not None and min_cash < cash_floor:
        raise NeedLift(lift + cash_floor - min_cash)

    if ind["id"] == "construction":
        tie_contracts(ind, units, unit_facts, months, trouble)

    if ind["id"] == "tech":
        roll_arr(units, unit_facts, months)

    def last12(line: str) -> float:
        return round2(sum(r["v"] for r in pl_rows
                          if r["l"] == line and r["m"] in months[-12:]))

    trailing12 = last12("rev")
    labor12 = last12("labor")
    cor12 = last12("cor")

    data = {
        "meta": {
            "industry": ind["id"],
            "company": ind["company"],
            "brand": ind["brand"],
            "months": months,
            "closedThrough": CLOSED_THROUGH,
            "currency": "USD",
            "generated": "deterministic sample data",
            "notice": product["demoNotice"],
        },
        "entities": ind["entities"],
        "units": units,
        "pl": pl_rows,
        "budget": budget_rows,
        "bs": bs_rows,
        "cash": cash_rows,
        "unitFacts": unit_facts,
        "people": (lambda p: {**p, "hr": build_hr(ind, p, units)})(build_people(ind, rnd, months, labor12, cor12)),
        "pipeline": build_pipeline(ind, rnd, months, trailing12, new_arr(unit_facts, months[-12:])),
        "docs": build_docs(ind, rnd, units),
    }
    data["spend"] = build_spend(ind, data["people"], months)
    if ind["id"] not in ("education", "econdev"):   # a school and a public body have no owners and file no K-1
        data["owners"] = [{"name": "First owner", "share": 60}, {"name": "Second owner", "share": 40}]
        data["payees"] = build_payees(ind, pl_rows)
    if ind.get("pipelineDeals"):
        # A trade's own number of deals (2026-12-07). Drawn again from a stream of its own, so the
        # shared one has made exactly the draws it made before and nothing after it moves.
        data["pipeline"] = build_pipeline(ind, Rand(seed_of(sid(ind) + "-pipeline")), months, trailing12,
                                          new_arr(unit_facts, months[-12:]), ind["pipelineDeals"])
    if ind["id"] == "education":
        data["marketing"] = build_marketing(ind, months, units, pl_rows, unit_facts)
        data["grants"] = build_grants(ind, months, pl_rows)
    if not (product.get("tenant") or {}).get("agency"):   # an agency has its own six pages
        mkt = build_growth(ind, months, pl_rows, data.get("marketing"))
        if mkt:
            data["mkt"] = mkt
    if ind["id"] == "tech":
        data["cohorts"] = build_cohorts(units, unit_facts, months)
    if ind["id"] == "econdev":
        data["tourism"] = build_tourism(ind, months, pl_rows)
        data["programs"] = build_programs(ind, months)
    check(data, ind)
    return data


def build_payees(ind, pl_rows) -> list[dict]:
    """Who was paid by check or transfer last calendar year, for the 1099 list (Matt, 2026-12-23: "K1's and year end
    tax packages for a CPA"). Named by what they do, so none can be taken for a real business. Two have no W-9."""
    rnd = Rand(seed_of(sid(ind) + "-payees"))
    year = str(int(CLOSED_THROUGH[:4]) - 1)
    oh = sum(r["v"] for r in pl_rows if r["m"][:4] == year and r["l"] in ("opex", "sga", "admin", "facility", "ga")) or \
        sum(r["v"] for r in pl_rows if r["m"][:4] == year and r["l"] == "rev") * 0.06
    cor = sum(r["v"] for r in pl_rows if r["m"][:4] == year and r["l"] == "cor")
    subs = {"construction": ["Framing subcontractor", "Electrical subcontractor", "Survey crew"], "logistics": ["Owner-operator, truck 1", "Owner-operator, truck 2", "Tire service"],
            "restaurants": ["Hood cleaning service", "Linen service", "Live music act"], "healthcare": ["Relief clinician", "Lab courier", "Equipment repair"]}.get(
        ind["id"], ["Field contractor", "Equipment repair", "Delivery contractor"])
    kinds = [(n, "Services") for n in subs] + [("Landlord", "Rent"), ("Attorney", "Legal"), ("IT consultant", "Services"), ("Office cleaning", "Services"), ("Photographer", "Services")]
    out = []
    for i, (name, kind) in enumerate(kinds):
        paid = max(650.0, rnd.around(cor * 0.05 if i < 3 and ind["id"] in ("construction", "logistics") else oh * (0.05 if kind == "Rent" else 0.02 if i < 3 else 0.012), 0.5))
        out.append({"name": name, "kind": kind, "year": year, "paid": round(380.0 if name == "Photographer" else paid, 2), "w9": i not in (1, 6)})
    return out


def build_grants(ind, months, pl_rows) -> list[dict]:
    """A school's federal and state awards for the grant report: a stream of its own, sized off the year's revenue."""
    rnd = Rand(seed_of(sid(ind) + "-grants"))
    year = sum(r["v"] for r in pl_rows if r["l"] == "rev" and r["m"] in months[-12:])
    out = []
    for name, why, share, used in (("Title I", "Extra teaching in schools with many low-income families", .034, .71), ("IDEA Part B", "Special education services", .027, .78),
                                   ("Title II", "Training for teachers and principals", .007, .52), ("Charter start-up", "Furniture, books and equipment for new seats", .015, .44)):
        award = round(year * share * rnd.around(1.0, 0.08), -2)
        spent = round2(award * used * rnd.around(1.0, 0.05))
        mix = ([("Salaries and benefits", .62), ("Contracted services", .17), ("Supplies and books", .13)] if name != "Charter start-up"
               else [("Salaries and benefits", .08), ("Contracted services", .14), ("Supplies and books", .31)])
        by = {k: round2(spent * v * rnd.around(1.0, 0.08)) for k, v in mix}
        by["Equipment and travel"] = round2(spent - sum(by.values()))
        out.append({"name": name, "for": why, "award": award, "spent": spent, "committed": round2((award - spent) * rnd.around(.36, .3)),
                    "claimed": round2(spent * rnd.around(.86, .06)), "by": by})
    return out


def new_arr(unit_facts, months) -> dict:
    """New ARR by month, every product together. Empty where an industry carries no ARR."""
    out = {}
    for f in unit_facts:
        if f["k"] == "newArr" and f["m"] in months:
            out[f["m"]] = round2(out.get(f["m"], 0.0) + f["v"])
    return out


# ---------------------------------------------------------------- ARR roll

def roll_arr(units, unit_facts, months):
    """A product's ARR rolls forward: last month's, plus new, less churned, to the cent.

    ARR was the month's revenue times twelve while new ARR and churn were each drawn as a share
    of it, so the three never added up (off $130K to $780K a month, 2026-12-07), and new ARR was
    too small for the growth the revenue shows. The draws already made are kept as each month's
    SHAPE: churn is its drawn rate on last month's ARR, and new ARR is its drawn rate times one
    factor per product, found so that ARR grows as that product's revenue does. ARR over the
    whole extract, divided by twelve, is the revenue recognised over it. Draws nothing.
    """
    row = {(r["m"], r["u"], r["k"]): r for r in unit_facts}
    n = len(months)
    for u in units:
        val = [{k: row[(m, u["id"], k)]["v"] for k in ("arr", "newArr", "churn", "seats", "rev")} for m in months]
        rn = [v["newArr"] / v["arr"] for v in val]
        rc = [v["churn"] / v["arr"] for v in val]
        rev = [v["rev"] for v in val]
        # the first and last quarters sit a month in from each end, so the growth between them is stretched to the ends
        want = (sum(rev[-3:]) / sum(rev[:3])) ** ((n - 1) / (n - 3))

        def path(k):
            g = [1.0]
            for i in range(1, n):
                g.append(g[-1] * (1 + k * rn[i] - rc[i]))
            return g

        lo, hi = 0.0, 10.0
        for _ in range(60):   # the path only rises with k
            k = (lo + hi) / 2
            lo, hi = (k, hi) if path(k)[-1] < want else (lo, k)
        arr = round2(sum(rev) * 12 / sum(path(k)))
        for i, m in enumerate(months):
            new, churn = round2(arr * k * rn[i]), round2(arr * rc[i])   # on last month's ARR (the opening one in month one)
            if i:
                arr = round2(arr + new - churn)
            for key, v in (("arr", arr), ("newArr", new), ("churn", churn),
                           ("seats", int(arr / (val[i]["arr"] / max(1, val[i]["seats"]))))):   # the price of a seat it drew
                row[(m, u["id"], key)]["v"] = v


# ------------------------------------------------------------------ cohorts

NEW_LOGOS = 0.65   # the rest of new ARR is expansion: query.js `nrr` takes 35%, a stated sample assumption


def build_cohorts(units, unit_facts, months):
    """The ARR each month's new customers signed, and what is left of it every month after.

    The page was named Retention & cohorts and drew no cohort (2026-12-07). Nothing is drawn
    from the shared stream. A cohort loses the product's own churn rate, twice it in its first
    month and the plain rate from month nine (new customers leave fastest), scaled by how good
    a month's signings were (0.55 to 1.55, so the rows differ), and together the
    cohorts never lose more than 90% of the churn the product books: the rest is older customers.
    """
    f = {(r["m"], r["u"], r["k"]): r["v"] for r in unit_facts}
    out = []
    for u in units:
        live = []
        for mi, m in enumerate(months):
            churn, arr = f.get((m, u["id"], "churn"), 0.0), f.get((m, u["id"], "arr"), 0.0)
            rate = churn / arr if arr else 0.0
            want = [c["kept"][-1] * rate * (1 + max(0, 9 - (mi - c["i"])) / 9)
                    * c["q"] * (0.85 + seed_of(f"{u['id']}{c['m']}{m}") % 31 / 100) for c in live]
            scale = min(1.0, churn * 0.9 / sum(want)) if sum(want) else 1.0
            for c, w in zip(live, want):
                c["kept"].append(round2(c["kept"][-1] - w * scale))
            live.append({"i": mi, "u": u["id"], "m": m, "kept": [round2(f.get((m, u["id"], "newArr"), 0.0) * NEW_LOGOS)],
                         "q": 0.55 + seed_of(f"{u['id']}{m}cohort") % 101 / 100})   # some months sign better customers than others
        out += [{"u": c["u"], "m": c["m"], "kept": c["kept"]} for c in live]
    return out


# -------------------------------------------------------------- unit facts

def unit_revenue(ind, mi, rev_total, units, uw):
    """The month's revenue shared between the units earning that month. Draws nothing."""
    kind = ind["id"]
    live = [u for u in units if u["status"] not in ("Complete",)] or units
    if kind == "construction":
        # A contract earns in the months it is on site and no others. It used to earn
        # in every month of the extract, so a job 7% complete had a year of revenue.
        live = [u for u in units if u["start"] < mi <= u["start"] + u["dur"]] or live
    half = MONTHS_BACK // 2
    pace = {u["id"]: 0.0 if kind in ("construction", "education")
            else (seed_of(u["id"] + "pace") % 31 - 15) / 100 * (mi - half) / half for u in live}
    parts = spread_to_total([uw[u["id"]] * (1 + pace[u["id"]]) for u in live], rev_total)
    return {u["id"]: parts[i] for i, u in enumerate(live)}


def write_unit_facts(ind, month, mi, rev_total, units, uw, trouble, rnd, out, ledger):
    kind = ind["id"]
    rev_by_unit = unit_revenue(ind, mi, rev_total, units, uw)

    def per_company(weight, line):
        """A ledger line spread over each company's own units by weight, to the cent."""
        out_by = {}
        for key, total in ledger[line].items():
            ids = [u["id"] for u in units if key == "*" or u["entity"] == key]
            out_by.update(zip(ids, spread_to_total([weight[i] for i in ids], total)))
        return out_by

    # Every unit carries its share of the ledger's own cost of revenue, to the cent,
    # so the margin the units add up to IS the statement's margin and no page can
    # show a second one. A unit's rate is its own and holds month to month: within
    # 3.5 points of the house, or ten points under it for a unit in trouble.
    gm = ind["model"]["gm"]
    cor_by = per_company(
        {u["id"]: rev_by_unit.get(u["id"], 0.0) * (1 - u["gm"] * (0.62 if u["id"] in trouble else 1) if "gm" in u else 1 - gm + (0.08 + seed_of(u["id"] + "cor") % 41 / 1000 if u["id"] in trouble
                                                             else (seed_of(u["id"] + "cor") % 71 - 35) / 1000))
         for u in units}, "cor")

    # A restaurant's food and labor are its share of the ledger's own cost of
    # sales and labor lines, spread by each location's rate. So the group's
    # prime cost read off the locations equals the statement to the cent, and a
    # kitchen running hot shows as a location above the rest, not as a figure
    # that disagrees with the P&L.
    if kind == "restaurants":
        gm = ind["model"]["gm"]
        food_rate = {u["id"]: rnd.around(1 - gm + 0.045, 0.02) if u["id"] in trouble else rnd.around(1 - gm, 0.05)
                     for u in units}
        labor_rate = {u["id"]: rnd.around(0.34, 0.03) if u["id"] in trouble else rnd.around(0.30, 0.06) for u in units}
        ids = [u["id"] for u in units]
        food_by = per_company({i: rev_by_unit[i] * food_rate[i] for i in ids}, "cor")
        labor_by = per_company({i: rev_by_unit[i] * labor_rate[i] for i in ids}, "labor")
        cor_by = food_by   # a kitchen's cost of sales is its food, already tied to the same line

    for u in units:
        uid = u["id"]
        rev = rev_by_unit.get(uid, 0.0)
        bad = uid in trouble
        if kind == "construction":
            # ponytail: the two draws the old arithmetic made are still made, so the ledger's
            # random sequence, and with it every figure on Finance, is what it was before
            if not bad:
                rnd.next()
            rnd.next()
            # the contract's value and its position to date are written by tie_contracts,
            # once the whole run is known, so they add up to these months
            facts = {"rev": rev}
        elif kind == "education":
            cap = u.get("capacity") or {"K-5": 480, "6-8": 420, "9-12": 620, "K-8": 560}[u["grades"]]
            # One campus is genuinely struggling and one is merely soft, so the
            # two bands both have something in them. Moving the threshold to
            # fit the data would have been fitting the rule to the answer.
            fill = (0.66 if trouble.index(uid) == 0 else 0.78) if bad \
                else rnd.around(0.93, 0.05)
            enrolled = int(cap * min(1.0, fill))
            # One school's grades share one state funding rate; a network's campuses do not.
            rate = (rev_total * 12 / max(1, sum(x.get("capacity", 0) for x in units) * 0.9)
                    if u.get("capacity") else rev * 12 / max(1, enrolled))
            facts = {"enrolled": enrolled, "capacity": cap,
                     "funding": round2(rate),
                     "staff": round2(enrolled / rnd.around(14.5, 0.08)),
                     "costPer": round2(rev * 12 / max(1, enrolled) * rnd.around(0.93, 0.05)),
                     "rev": rev}
        elif kind == "econdev":
            # A project's money is the company's, not ours: capital invested and
            # jobs committed come from the announcement or the performance
            # agreement, hires from the state's quarterly wage filing. One
            # announced project is running behind its job commitment, which is
            # what an incentive agreement exists to catch.
            pct = min(1.0, max(0.01, (mi - u["start"]) / u["dur"]))
            sz = seed_of(uid + "size")
            capex = u.get("capex") or round2((1.5 + sz % 17) * 1e6 * (1.4 if u["type"] == "Attraction" else 1.0)
                                             * u.get("size", 1.0))
            sqft = u.get("sqft") or (None if u.get("published") else int(capex / rnd.around(260, 0.0001) / 100) * 100)
            jobs = u.get("jobs") or max(8, int(capex / 1e6 * (4.2 if u["type"] != "Redevelopment" else 2.6)))
            retained = int(jobs * 1.4) if u["type"] == "Expansion" else 0
            live = u["status"] in ("Announced", "Complete")
            hire_pace = 0.55 if (bad and live) else 1.0
            hired = int(jobs * min(1.0, max(0.0, (pct - 0.55) / 0.45)) * hire_pace) if live else 0
            facts = {"capex": capex, "sqft": sqft, "jobs": jobs, "retained": retained, "hired": hired,
                     # Every attraction read $84,000 and every expansion $71,000, to the dollar or so
                     # (2026-12-04). The draw stays, so the stream is unmoved: the spread is the unit's own.
                     "wage": round(rnd.around(84000 if u["type"] == "Attraction" else 71000, 0.0001)
                                   * (0.72 + (seed_of(uid + "wage") % 5300) / 10000) / 10) * 10,
                     "pct": round2(pct * 100),
                     "touches": int(rnd.around(3 if u["status"] == "Prospect" else 1.4, 0.6)),
                     "rev": rev}
            if u.get("published"):
                # A named company's hires, wages and retained jobs are its own to report. The
                # announcement gives investment, jobs and square feet and nothing else, so nothing
                # else is drawn against a real name (2026-12-07). The draws above stand.
                facts["hired"] = facts["wage"] = facts["retained"] = None
        elif kind == "healthcare":
            fee = u.get("fee") or HEALTH_SPECIALTY[u["specialty"]]
            visits = max(1, int(rev / rnd.around(fee, 0.05)))
            # One clinic is leaking money at the front desk and in billing:
            # patients do not show, and claims sit unpaid. That is the thing a
            # practice dashboard exists to catch.
            first = bool(trouble) and uid == trouble[0]
            facts = {"visits": visits,
                     "providers": round2(visits / rnd.around(330, 0.08)),
                     "perVisit": round2(rev / visits),
                     "collect": round2(rnd.around(88.0 if first else 96.2, 0.012)),
                     "arDays": round2(rnd.around(58.0 if first else (47.0 if bad else 38.0), 0.06)),
                     "noShow": round2(rnd.around(14.5 if first else (10.2 if bad else 6.4), 0.1)),
                     "nps": round2(rnd.around(61 if bad else 78, 0.05)),
                     "rev": rev}
        elif kind == "retail":
            sqft = 2200 if u["format"] == "Mall" else (5400 if u["format"] == "Flagship" else 3100)
            if u["format"] == "Ecommerce" or ind.get("online"):
                sqft = 0
            margin = (ind["model"]["gm"] - 0.11) if bad else rnd.around(ind["model"]["gm"], 0.07)
            traffic = int(rev / rnd.around(ind["model"].get("perVisitor", 38), 0.15))
            facts = {"sales": rev, "units": int(rev / rnd.around(ind["model"].get("itemPrice", 31), 0.12)),
                     "sqft": sqft, "margin": round2(margin * 100),
                     "traffic": traffic, "conv": round2(rnd.around(22 if sqft else 3.1, 0.12)),
                     "rev": rev}
        elif kind == "restaurants":
            spec = RESTAURANT_FORMATS[u["format"]]
            covers = max(1, int(rev / rnd.around(u.get("check") or spec["check"], 0.06)))
            food, labor = food_by[uid], labor_by[uid]
            hours = round2(labor / rnd.around(19.5, 0.05))     # all-in cost of an hour
            facts = {"sales": rev, "covers": covers, "check": round2(rev / covers),
                     "seats": u["seats"],
                     "turns": round2(covers / (u["seats"] * 30.4)) if u["seats"] else 0.0,
                     "foodUsd": food, "laborUsd": labor, "hours": hours,
                     "food": round2(food / rev * 100) if rev else 0.0,
                     "labor": round2(labor / rev * 100) if rev else 0.0,
                     "prime": round2((food + labor) / rev * 100) if rev else 0.0,
                     "splh": round2(rev / hours) if hours else 0.0,
                     "rev": rev}
        elif kind == "industrial":
            avail = 520
            run = avail * (0.61 if bad else rnd.around(0.84, 0.06))
            produced = int(run * rnd.around(u.get("rate", 142), 0.08))
            scrap = int(produced * (0.061 if bad else rnd.around(0.019, 0.3)))
            facts = {"produced": produced, "scrap": scrap,
                     "hoursRun": round2(run), "hoursAvl": avail,
                     "oee": round2(run / avail * (1 - scrap / max(1, produced)) * rnd.around(0.93, 0.03) * 100),
                     "cpu": round2(rev * (1 - ind["model"]["gm"]) / max(1, produced - scrap)),
                     "rev": rev}
        elif kind == "logistics":
            miles = int(rev / rnd.around(2.42 if not bad else 2.02, 0.07))
            facts = {"loads": int(miles / rnd.around(640, 0.1)), "miles": miles,
                     "linehaul": rev, "fuel": round2(miles * rnd.around(0.512, 0.08)),
                     "maint": round2(miles * (0.36 if bad else rnd.around(0.168, 0.2))),
                     "deadhead": round2(rnd.around(16.5 if not bad else 24.0, 0.12)),
                     "onTime": round2(rnd.around(95.4 if not bad else 86.0, 0.03)),
                     "rev": rev}
        elif kind == "services" and "price" in u:
            # What the line sold and what each one brings in. `recurring` is the part billed every month.
            jobs = max(1, round(rev / rnd.around(u["price"], 0.05)))
            facts = {"rev": rev, "jobs": jobs, "perJob": round2(rev / jobs), "margin": 0.0}
            if any("recurring" in x for x in units):
                facts["recurring"] = round2(rev * u.get("recurring", 0.0))
        else:  # tech
            arr = round2(rev * 12)
            facts = {"arr": arr, "newArr": round2(arr * rnd.around(0.027, 0.12)),   # steady: software has no season to invent
                     "churn": round2(arr * (0.019 if bad else rnd.around(0.0075, 0.4))),
                     "seats": int(arr / rnd.around(1180, 0.1)),
                     "cac": round2(rnd.around(1350, 0.2) * (1.6 if bad else 1.0)),   # about eighteen months of margin
                     "gm": round2(rnd.around(ind["model"]["gm"] * 100, 0.04)),
                     "rev": rev}
        cor = cor_by.get(uid, 0.0)
        facts["cor"] = cor
        if rev:   # the same cost, not a second opinion of it
            if "margin" in facts:
                facts["margin"] = round2((rev - cor) / rev * 100)
            if "gm" in facts:
                facts["gm"] = round2((rev - cor) / rev * 100)
            if "cpu" in facts:
                facts["cpu"] = round2(cor / max(1, facts["produced"] - facts["scrap"]))
        for k, v in facts.items():
            out.append({"m": month, "u": uid, "k": k, "v": v})


def tie_contracts(ind, units, facts, months, trouble):
    """A contract's position, written once its whole run is known, so it adds up.

    Earned to date is the revenue the contract has booked (the months before the
    extract at its first month's pace), cost to date is the cost it has carried,
    and the contract's value is that work divided by how far through its schedule
    it is. So the ledger's revenue, the work in progress schedule and the backlog
    are one set of figures. They used to be two: a contract's value was recomputed
    every month from that month's revenue, which left a company earning $47M a
    year holding $47M of contracts half finished.
    """
    by = {(f["u"], f["k"], f["m"]): f["v"] for f in facts}
    gm = ind["model"]["gm"]
    for u in units:
        uid, bad = u["id"], u["id"] in trouble
        revs = [by.get((uid, "rev", m), 0.0) for m in months]
        cors = [by.get((uid, "cor", m), 0.0) for m in months]
        before = max(0, -u["start"] - 1)          # months on site before the extract opens
        earned, cost = revs[0] * before, cors[0] * before
        whole = earned + sum(revs)
        if not whole:
            raise SystemExit(f"{ind['id']} {uid}: a contract with no revenue in any month")
        pct_now = min(1.0, (len(months) - 1 - u["start"]) / u["dur"])
        contract = round2(whole / pct_now)
        k = Rand(seed_of(uid + "est"))
        # The estimate was made at the job's own rate, give or take. A job in trouble
        # was estimated at the house margin and is running ten points over it.
        est = round2(contract * (1 - gm) if bad else contract * (cost + sum(cors)) / whole / k.around(1.0, 0.025))
        bill = 0.88 if bad else k.around(1.03, 0.03)
        for i, m in enumerate(months):
            earned += revs[i]
            cost += cors[i]
            # a finished job that ran clean is billed in full; one in trouble still has money held back
            done = not bad and earned >= contract - 0.01
            for key, v in (("contract", contract), ("earned", round2(earned)),
                           ("billed", round2(earned if done else earned * bill)),
                           ("cost", round2(cost)), ("estCost", est), ("pct", round2(earned / contract * 100))):
                facts.append({"m": m, "u": uid, "k": key, "v": v})


# -------------------------------------------------------- the other modules

def build_people(ind: dict, rnd: Rand, months: list[str],
                 overhead_labor: float, cost_of_revenue: float) -> dict:
    """Headcount, what it costs, who is leaving, and what is open.

    The first cut carried four numbers and a department split, which is a
    caption rather than a page. Matt, 2026-11-02: *"your people and labour
    section is spelled like we are british and we arent. also, it's incredibly
    barren and useless at the moment"*. A labor page earns its place by
    answering whether the team is growing with the work, where it is bleeding,
    and what the empty seats are costing, so the generator now carries the
    series and the per-department detail those answers need."""
    heads = {"construction": 148, "education": 412, "retail": 186,
             "industrial": 264, "logistics": 112, "tech": 74,
             "restaurants": 418, "healthcare": 236}.get(ind["id"], 0)
    heads = ind["model"].get("heads") or heads
    depts = {
        "construction": ["Field", "Project management", "Estimating", "Accounting", "Safety"],
        "education": ["Instruction", "Student support", "Operations", "Administration", "Food service"],
        "retail": ["Store", "Ecommerce", "Buying", "Distribution", "Support"],
        "industrial": ["Production", "Maintenance", "Quality", "Shipping", "Administration"],
        "logistics": ["Drivers", "Dispatch", "Maintenance", "Safety", "Administration"],
        "tech": ["Engineering", "Product", "Go to market", "Support", "Administration"],
        "restaurants": ["Kitchen", "Front of house", "Bar", "Restaurant management", "Support office"],
        "healthcare": ["Clinical", "Front desk", "Billing", "Practice management", "Support office"],
        "econdev": ["Business development", "Tourism sales", "Marketing", "Events & programs", "Operations"],
        "services": ["Client work", "Production", "Client care", "Marketing", "Administration"],
    }[ind["id"]]
    base_turn = {"construction": 18.4, "education": 12.1, "retail": 41.2,
                 "industrial": 22.6, "logistics": 58.3, "tech": 9.4,
                 "restaurants": 74.0, "healthcare": 19.8, "econdev": 11.0, "services": 15.0}[ind["id"]]
    """Average cost of a seat, by industry. It sets the vacancy figure the page
       puts on an open role, so it is a per-industry number rather than one
       average pretending to fit a driver and an engineer alike."""
    base_cost = {"construction": 78000, "education": 54000, "retail": 41000,
                 "industrial": 62000, "logistics": 68000, "tech": 148000,
                 "restaurants": 36000, "healthcare": 71000, "econdev": 74000, "services": 52000}[ind["id"]]

    # Payroll has TWO homes in the statements: the people who do the work sit
    # inside cost of revenue, and everyone else sits in the overhead line. A
    # department table built from an invented cost per head disagreed with the
    # overhead line by five times on the same page, which is exactly the defect
    # the Core BI formula audit was run to find. So the departments are spread
    # to the company's ACTUAL all-in payroll, and the page states the split
    # rather than letting a reader assume one figure is the other.
    direct_share = {"construction": 0.38, "education": 0.70, "retail": 0.12,
                    "industrial": 0.30, "logistics": 0.45, "tech": 0.55,
                    # a restaurant's cost of sales is food and drink only: every hour
                    # worked sits in the labor line, which is how prime cost is read
                    "restaurants": 0.0, "healthcare": 0.62, "econdev": 0.35, "services": 0.5}[ind["id"]]
    direct = round2(cost_of_revenue * direct_share)
    all_in = round2(direct + overhead_labor)

    size = [0.45, 0.20, 0.15, 0.12, 0.08]   # the departments are listed front line first
    parts = spread_to_total([(1 + (rnd.around(1, 0.5) - 1) * 0.3) * size[i % len(size)]
                             for i, _ in enumerate(depts)], heads)
    ftes = [max(1, int(x)) for x in parts]
    # The departments add to the headcount, so the HR roster built from them is the same team.
    ftes[ftes.index(max(ftes))] += heads - sum(ftes)
    # Cost follows the people, with a little spread for seniority mix, then is
    # scaled so the departments sum to all_in to the dollar.
    raw = [ftes[i] * rnd.around(1, 0.25) for i in range(len(depts))]
    costs = spread_to_total(raw, all_in)
    department = []
    for i, d in enumerate(depts):
        department.append({
            "name": d,
            "fte": ftes[i],
            "cost": round2(costs[i]),
            "turnover": round2(rnd.around(base_turn, 0.45)),
            "open": 0,
        })

    """Headcount month by month, built backwards from today's number so the
       series and the headline cannot disagree: the page shows both."""
    hist = []
    head = heads
    for m in reversed(months):
        left = rnd.int_between(0, max(1, int(heads * base_turn / 100 / 12 * 1.8)))
        joined = rnd.int_between(0, left + 2)
        hist.append({"m": m, "head": head, "joined": joined, "left": left})
        head = max(1, head - joined + left)
    hist.reverse()

    """Open roles. Each one carries how long it has been open and what the
       empty seat costs a year, because "3 roles open" says nothing about
       whether that is a week of recruiting or a structural hole."""
    open_n = rnd.int_between(3, 11)
    # Titles belong to their department. The first cut picked a title at random
    # from one flat list, which filed an "Estimator" under Field: exactly the
    # kind of detail that tells a prospect the data is made up.
    titles = {
        "construction": [["Superintendent", "Foreman"], ["Project engineer", "Project manager"],
                         ["Estimator", "Preconstruction lead"], ["Staff accountant", "Billing clerk"],
                         ["Safety lead", "Safety coordinator"]],
        "education": [["Teacher", "Instructional coach"], ["Counselor", "Paraprofessional"],
                      ["Bus driver", "Custodian"], ["Registrar", "Office manager"],
                      ["Cook", "Cafeteria lead"]],
        "retail": [["Store associate", "Shift lead"], ["Ecommerce manager", "Merchandiser"],
                   ["Buyer", "Planner"], ["Warehouse picker", "Receiving lead"],
                   ["Support agent", "Support lead"]],
        "industrial": [["Machine operator", "Line lead"], ["Maintenance tech", "Reliability engineer"],
                       ["Quality inspector", "Quality engineer"], ["Shipping lead", "Material handler"],
                       ["Office manager", "Production planner"]],
        "logistics": [["Driver", "Owner operator"], ["Dispatcher", "Load planner"],
                      ["Diesel tech", "Shop lead"], ["Safety officer", "Compliance clerk"],
                      ["Billing clerk", "Office manager"]],
        "tech": [["Backend engineer", "Frontend engineer"], ["Designer", "Product manager"],
                 ["Account executive", "Sales engineer"], ["Support engineer", "Support lead"],
                 ["Office manager", "Finance analyst"]],
        "restaurants": [["Line cook", "Prep cook"], ["Server", "Host"], ["Bartender", "Barback"],
                        ["General manager", "Assistant manager"], ["Payroll clerk", "Purchasing lead"]],
        "healthcare": [["Nurse practitioner", "Medical assistant"], ["Patient coordinator", "Scheduler"],
                       ["Medical biller", "Coding specialist"], ["Practice manager", "Clinic supervisor"],
                       ["Credentialing lead", "Office manager"]],
        "econdev": [["Business development manager", "Project manager"], ["Tourism sales manager", "Group sales coordinator"],
                    ["Marketing specialist", "Content producer"], ["Events specialist", "Programs coordinator"],
                    ["Operations manager", "Finance and grants lead"]],
        "services": [["Lead", "Associate"], ["Editor", "Production assistant"], ["Client coordinator", "Studio manager"],
                     ["Marketing coordinator", "Content creator"], ["Office manager", "Bookkeeper"]],
    }[ind["id"]]
    roles = []
    for i in range(open_n):
        d = department[i % len(department)]
        roles.append({
            "title": rnd.pick(titles[i % len(department)]),
            "dept": d["name"],
            "days": 6 + (rnd.int_between(6, 180) - 6) // 2,
            "cost": int(round(rnd.around(base_cost, 0.22) / 1000) * 1000),
        })
    # A small office does not carry eleven open seats: 36 people had 11 (2026-12-04). The
    # draws stand and the list is cut, one open role to about nine people at most.
    roles = roles[:max(2, heads // 9)]
    open_n = len(roles)
    roles.sort(key=lambda r: -r["days"])
    for d in department:
        d["open"] = sum(1 for r in roles if r["dept"] == d["name"])

    return {
        "headcount": heads,
        "open": open_n,
        "turnover": round2(rnd.around(base_turn, 0.08)),
        "costPerHead": base_cost,
        "payroll": {"allIn": all_in, "direct": direct, "overhead": round2(overhead_labor)},
        "departments": department,
        "history": hist,
        "roles": roles,
        "titles": {d["name"]: titles[i] for i, d in enumerate(department)},
    }


# ----------------------------------------------------------------------- HR

HR_FIRST = FIRST + ["Avery", "Jordan", "Tessa", "Malik", "Hannah", "Diego", "Kara", "Luis",
                    "Brooke", "Isaac", "Rosa", "Theo", "Wren", "Andre", "Camille", "Felix",
                    "Joy", "Kendall", "Leah", "Micah", "Noelle", "Paul", "Quinn", "Simone"]
HR_LAST = LAST + ["Brennan", "Calloway", "Delgado", "Ellison", "Foster", "Garrity", "Hollis",
                  "Iverson", "Jett", "Kowalski", "Lockhart", "Mercer", "Novak", "Ortega",
                  "Prentice", "Quarles", "Rourke", "Sato", "Tolliver", "Underwood"]

# A licence belongs to a job: (name, the departments that carry it by position in the
# industry's department list or None for everyone, and optionally a word the title must hold).
# Each was dealt to anyone on the roster, so an estimator held fall protection and a bus
# driver a teaching licence (2026-12-04).
HR_CERTS = {
    "construction": [("OSHA 30", [0, 1, 4]), ("First aid & CPR", [0, 4]), ("Forklift operator", [0]), ("Fall protection", [0, 4])],
    "education": [("Teaching license", [0]), ("Background check", None), ("First aid & CPR", [1, 2, 4]), ("Mandated reporter", [0, 1, 3])],
    "retail": [("Forklift operator", [3]), ("First aid & CPR", [0, 3]), ("Food handler", [0])],
    "industrial": [("Forklift operator", [0, 3]), ("Lockout/tagout", [0, 1]), ("First aid & CPR", [0, 1, 2, 3]), ("Confined space", [1])],
    "logistics": [("CDL class A", [0]), ("DOT medical card", [0]), ("Hazmat endorsement", [0]), ("First aid & CPR", [2, 3])],
    "tech": [("Security awareness", None), ("First aid & CPR", [4])],
    "restaurants": [("Food handler", [0, 1, 2]), ("Alcohol server", [1, 2]), ("Food protection manager", [3])],
    "healthcare": [("State license", [0], "Nurse"), ("BLS certification", [0]), ("DEA registration", [0], "Nurse"), ("Background check", None)],
    "econdev": [("Certified Economic Developer (CEcD)", [0]), ("Certified Destination Management Executive", [1]), ("Certified Tourism Ambassador", [1, 3]),
                ("Analytics certification", [2]), ("Event safety certificate", [3]), ("First aid & CPR", [3, 4]), ("Background check", [0, 4]), ("Notary", [4])],
    "services": [("First aid & CPR", [0]), ("Background check", [2])],
}


def certs_of(ind_id: str, dept_index: int, title: str) -> list[str]:
    """The licences a person in this department with this title carries."""
    return [c for c, where, *word in HR_CERTS[ind_id]
            if (where is None or dept_index in where) and (not word or word[0] in title)]
HR_COURSES = {
    "construction": ["Harassment prevention", "Site safety orientation", "Heat illness prevention", "Cyber security basics"],
    "education": ["Harassment prevention", "Student privacy (FERPA)", "Bloodborne pathogens", "Cyber security basics"],
    "retail": ["Harassment prevention", "Loss prevention", "Customer data privacy", "Workplace safety"],
    "industrial": ["Harassment prevention", "Machine guarding", "Hazard communication", "Cyber security basics"],
    "logistics": ["Harassment prevention", "Hours of service", "Defensive driving", "Hazard communication"],
    "tech": ["Harassment prevention", "Secure coding", "Data privacy", "Incident response"],
    "restaurants": ["Harassment prevention", "Allergen awareness", "Food safety", "Workplace safety"],
    "healthcare": ["Harassment prevention", "HIPAA privacy", "Bloodborne pathogens", "Billing compliance"],
    "econdev": ["Harassment prevention", "Confidential prospect handling", "Public records (open records act)", "Cyber security basics"],
    "services": ["Harassment prevention", "Client data privacy", "Workplace safety", "Cyber security basics"],
}
HR_ONBOARD = ["Offer signed", "I-9 and E-Verify", "Tax forms", "Direct deposit", "Handbook acknowledged",
              "Benefits enrollment", "Equipment and accounts", "Training assigned"]


# What a department's head and its supervisors are called in the trade (2026-12-07). Every
# department had "<name> lead" over "<name> supervisor": "Restaurant management supervisor",
# "Drivers lead". A department missing here, a prospect build and the economic developer keep that.
# Roles paid by the hour wherever their department sits (2026-12-07).
HOURLY_TITLES = {"Medical assistant", "Quality inspector", "Dispatcher", "Billing clerk", "Compliance clerk",
                 "Payroll clerk", "Support agent", "Paraprofessional"}

HEADS = {
    "construction": {"Field": ("General superintendent", "Senior superintendent"),
                     "Project management": ("Director of project management", "Senior project manager"),
                     "Estimating": ("Chief estimator", "Senior estimator"),
                     "Accounting": ("Controller", "Accounting manager"),
                     "Safety": ("Safety director", "Safety manager")},
    "education": {"Instruction": ("Director of instruction", "Department chair"),
                  "Student support": ("Director of student services", "Counseling coordinator"),
                  "Operations": ("Director of operations", "Facilities manager"),
                  "Administration": ("Business manager", "Office manager"),
                  "Food service": ("Food service director", "Cafeteria manager")},
    "retail": {"Store": ("Director of stores", "Store manager"),
               "Ecommerce": ("Director of ecommerce", "Senior ecommerce manager"),
               "Buying": ("Head of buying", "Senior buyer"),
               "Distribution": ("Distribution center manager", "Warehouse supervisor"),
               "Support": ("Customer service director", "Customer service manager")},
    "restaurants": {"Kitchen": ("Executive chef", "Sous chef"),
                    "Front of house": ("Director of service", "Floor manager"),
                    "Bar": ("Beverage director", "Bar manager"),
                    "Restaurant management": ("Director of operations", "Area manager"),
                    "Support office": ("Director of finance", "Office manager")},
    "industrial": {"Production": ("Plant manager", "Production supervisor"),
                   "Maintenance": ("Maintenance manager", "Maintenance supervisor"),
                   "Quality": ("Quality manager", "Quality supervisor"),
                   "Shipping": ("Logistics manager", "Shipping supervisor"),
                   "Administration": ("Controller", "Office manager")},
    "logistics": {"Drivers": ("Fleet manager", "Driver manager"),
                  "Dispatch": ("Dispatch manager", "Lead dispatcher"),
                  "Maintenance": ("Fleet maintenance manager", "Shop foreman"),
                  "Safety": ("Safety director", "Safety manager"),
                  "Administration": ("Controller", "Office manager")},
    "tech": {"Engineering": ("VP of engineering", "Engineering manager"),
             "Product": ("Head of product", "Group product manager"),
             "Go to market": ("VP of sales", "Sales manager"),
             "Support": ("Head of support", "Support manager"),
             "Administration": ("Head of finance", "Office manager")},
    "healthcare": {"Clinical": ("Medical director", "Nurse manager"),
                   "Front desk": ("Patient access manager", "Front desk supervisor"),
                   "Billing": ("Revenue cycle director", "Billing supervisor"),
                   "Practice management": ("Director of operations", "Regional practice manager"),
                   "Support office": ("Director of finance", "Office manager")},
}


def build_hr(ind: dict, people: dict, units: list[dict]) -> dict:
    """The HR tab: who works here, who is out, who is joining, what is due, how reviews stand.

    Matt, 2026-11-04: *"i want to build a paycor dupe but one that makes more sense for our
    build in the demo"*. Its own seed, so adding it moves no figure on any other page, and
    every count is built from one roster so the pages cannot disagree with each other or
    with People & labor's headcount."""
    import datetime as dt
    rnd = Rand(seed_of(sid(ind) + ":hr"))
    y, m = LAST_MONTH
    today = dt.date(y, m, 28)
    iso = lambda d: d.isoformat()
    depts = people["departments"]
    sites = [u.get("short") or u["name"] for u in units][:8] or ["Main office"]
    hourly = people["costPerHead"] / 2080

    titles = people.get("titles", {})
    # Office departments sit at the head office. The ones that do the work sit at a site.
    on_site = {"construction": [0], "education": [0, 1, 2, 4], "retail": [0], "industrial": [0, 1, 2, 3],
               "logistics": [0, 2], "tech": [], "restaurants": [0, 1, 2, 3],
               "healthcare": [0, 1, 3], "econdev": [], "services": [0]}[ind["id"]]
    used: set[str] = set()

    lasts: set[str] = set(); firsts: set[str] = set()

    def name() -> str:
        for _ in range(60):
            first, last = rnd.pick(HR_FIRST), rnd.pick(HR_LAST)
            # Three of the first five people in an office of eleven were named Duarte
            # (2026-12-04). A surname or a first name comes round again only once the list
            # has run out. The two draws stand, so nothing else in the file moves.
            for pool, seen, part in ((HR_LAST, lasts, 1), (HR_FIRST, firsts, 0)):
                w = last if part else first
                if w in seen and len(seen) < len(pool):
                    i = pool.index(w)
                    w = next(pool[(i + k) % len(pool)] for k in range(1, len(pool)) if pool[(i + k) % len(pool)] not in seen)
                if part: last = w
                else: first = w
            n = f"{first} {last}"
            if n not in used:
                used.add(n); lasts.add(last); firsts.add(first)
                return n
        n = f"{rnd.pick(HR_FIRST)} {rnd.pick(HR_LAST)} {len(used)}"
        used.add(n)
        return n

    roster = []
    bosses: set[str] = set()   # the ids of leads and supervisors: salaried, never on a time card
    for di, d in enumerate(depts):
        pool = titles.get(d["name"]) or [d["name"] + " specialist"]
        # Nobody runs a hundred people alone. Past a dozen a department has supervisors, one
        # to every twelve people, and the lead runs the supervisors. Everyone reported to the
        # lead, so a kitchen lead had 177 direct reports (2026-12-04).
        sup_n = 0 if d["fte"] - 1 <= 12 else -(-(d["fte"] - 1) // 13)
        heads = [name() for _ in range(1 + sup_n)]   # the lead, then the supervisors
        head_t, sup_t = (None if ind.get("prospect") else HEADS.get(ind["id"], {}).get(d["name"])) \
            or (f"{d['name']} lead", f"{d['name']} supervisor")
        for i in range(d["fte"]):
            boss = i <= sup_n
            nm = heads[i] if boss else name()
            years = rnd.next() ** 1.8 * 14 + (4 if i == 0 else 2 if boss else 0)
            start = today - dt.timedelta(days=int(years * 365) + 1)
            kind = "Full time" if boss or rnd.next() < 0.82 else ("Part time" if rnd.next() < 0.75 else "Seasonal")
            if boss:
                bosses.add(f"E{1000 + len(roster)}")
            roster.append({
                "id": f"E{1000 + len(roster)}", "n": nm, "d": d["name"],
                "t": head_t if i == 0 else sup_t if boss else rnd.pick(pool),
                "ty": kind, "s": iso(start), "loc": rnd.pick(sites) if di in on_site else "Head office",
                "mgr": None if i == 0 else heads[0] if boss or not sup_n else heads[1 + (i - sup_n - 1) % sup_n],
                "st": "On leave" if rnd.next() < 0.015 else "Active",
                "pto": round(rnd.around(64, 0.7)) if kind == "Full time" else 0,
            })

    def pick_people(k, among=None):
        among = among or roster
        out, seen = [], set()
        while len(out) < k and len(seen) < len(among):
            r = rnd.pick(among)
            if r["id"] not in seen:
                seen.add(r["id"]); out.append(r)
        return out

    # Time off: requests waiting on a manager, who is out in the next two weeks, the balances.
    kinds = ["Vacation", "Vacation", "Sick", "Personal", "Bereavement", "Jury duty"]
    pending = []
    for r in pick_people(rnd.int_between(5, 9)):
        f = today + dt.timedelta(days=rnd.int_between(3, 40))
        n = rnd.int_between(1, 5)
        pending.append({"id": r["id"], "n": r["n"], "d": r["d"], "k": rnd.pick(kinds[:4]),
                        "from": iso(f), "to": iso(f + dt.timedelta(days=n - 1)), "days": n,
                        "asked": rnd.int_between(0, 9)})
    out = []
    for r in pick_people(rnd.int_between(9, 16)):
        f = today + dt.timedelta(days=rnd.int_between(0, 12))
        n = rnd.int_between(1, 5)
        out.append({"n": r["n"], "d": r["d"], "k": rnd.pick(kinds),
                    "from": iso(f), "to": iso(f + dt.timedelta(days=n - 1))})
    out.sort(key=lambda o: o["from"])
    bal = []
    for d in depts:
        mine = [r for r in roster if r["d"] == d["name"] and r["pto"]]
        hrs = sum(r["pto"] for r in mine)
        bal.append({"d": d["name"], "avg": round(hrs / max(1, len(mine)), 1),
                    "liability": round(hrs * hourly * rnd.around(1, 0.2)),
                    "used": round(rnd.around(62, 0.25), 1)})

    # Hiring: each open seat from People & labor carries a pipeline, plus the last 60 days of hires.
    reqs = []
    for r in people["roles"]:
        applied = rnd.int_between(6, 60)
        screen = rnd.int_between(1, max(1, applied // 3))
        inter = rnd.int_between(0, max(0, screen // 2))
        offer = 1 if inter and rnd.next() < 0.35 else 0
        reqs.append({"t": r["title"], "d": r["dept"], "days": r["days"],
                     "stages": [applied, screen, inter, offer],
                     "src": rnd.pick(["Indeed", "Referral", "LinkedIn", "Careers page", "Job fair"])})
    recent = sorted([r for r in roster if (today - dt.date.fromisoformat(r["s"])).days <= 60],
                    key=lambda r: r["s"], reverse=True)
    if len(recent) < 4:
        for r in pick_people(4 - len(recent)):
            r["s"] = iso(today - dt.timedelta(days=rnd.int_between(3, 55)))
            recent.append(r)
        recent.sort(key=lambda r: r["s"], reverse=True)
    onboarding = []
    for r in recent[:8]:
        age = (today - dt.date.fromisoformat(r["s"])).days
        done = min(len(HR_ONBOARD), max(2, int(age / 6) + rnd.int_between(0, 2)))
        onboarding.append({"n": r["n"], "t": r["t"], "d": r["d"], "s": r["s"], "done": done})

    # Compliance: certifications due, paperwork gaps, required training.
    dept_at = {d["name"]: i for i, d in enumerate(depts)}
    holds = lambda r: certs_of(ind["id"], dept_at[r["d"]], r["t"])
    expiring = []
    for r in pick_people(rnd.int_between(7, 14), [r for r in roster if holds(r)]):
        expiring.append({"n": r["n"], "d": r["d"], "c": rnd.pick(holds(r)),
                         "due": iso(today + dt.timedelta(days=rnd.int_between(-20, 90)))})
    expiring.sort(key=lambda e: e["due"])
    hc = len(roster)
    gaps = [
        {"k": "I-9 not complete", "n": rnd.int_between(0, 3)},
        {"k": "Handbook not acknowledged", "n": rnd.int_between(2, max(3, hc // 25))},
        {"k": "No emergency contact", "n": rnd.int_between(1, max(2, hc // 30))},
        {"k": "W-4 older than 3 years", "n": rnd.int_between(3, max(4, hc // 12))},
    ]
    courses = [{"c": c, "pct": round(rnd.around(84, 0.14), 1), "due": iso(today + dt.timedelta(days=rnd.int_between(10, 75)))}
               for c in HR_COURSES[ind["id"]]]

    # Reviews and benefits.
    reviews = [{"d": d["name"], "self": round(min(100, rnd.around(78, 0.25))), "mgr": round(min(100, rnd.around(58, 0.4)))}
               for d in depts]
    ratings = [int(round(x)) for x in spread_to_total([0.05, 0.18, 0.52, 0.2, 0.05], hc)]
    ratings[2] += hc - sum(ratings)
    eligible = sum(1 for r in roster if r["ty"] == "Full time")
    benefits = {"eligible": eligible, "medical": round(eligible * rnd.around(0.81, 0.08)),
                "dental": round(eligible * rnd.around(0.74, 0.1)), "retire": round(eligible * rnd.around(0.63, 0.15)),
                "window": [iso(dt.date(y, 11, 3)), iso(dt.date(y, 11, 21))],
                "elected": round(eligible * rnd.around(0.34, 0.3))}
    # Time and attendance: the hourly team's cards for the open pay period, with the exceptions
    # that block approval (ADP) and a trailing 30-day attendance points balance (UKG).
    period_end = today + dt.timedelta(days=(4 - today.weekday()) % 7 or 7)
    period_start = period_end - dt.timedelta(days=13)
    # Everyone paid by the hour has a card: part-time and seasonal staff anywhere, and the
    # departments that work by the hour, less their leads and supervisors. It was the first
    # forty people of the first department, so 418 people had 40 cards, and teachers and
    # software engineers clocked in (2026-12-04).
    hourly_d = {"construction": [0], "education": [2, 4], "retail": [0, 3], "industrial": [0, 1, 3],
                "logistics": [0, 2], "tech": [3], "restaurants": [0, 1, 2], "healthcare": [1, 2],
                "econdev": [], "services": [1]}[ind["id"]]
    hourly_staff = [r for r in roster if r["id"] not in bosses
                    and (r["ty"] != "Full time" or dept_at[r["d"]] in hourly_d)]
    ex_kinds = [("Missed punch", 0), ("Late in", 2), ("Early out", 2), ("Long break", 1), ("Absent, no call", 10)]
    cards = []
    for r in hourly_staff:
        reg = round(rnd.around(72 if r["ty"] == "Full time" else 44, 0.12), 1)
        ot = round(max(0.0, rnd.around(4, 1.0)), 1) if r["ty"] == "Full time" and rnd.next() < 0.45 else 0.0
        exc = [rnd.pick(ex_kinds)[0] for _ in range(rnd.int_between(0, 2) if rnd.next() < 0.12 else 0)]
        pts = sum(dict(ex_kinds)[e] for e in exc) + rnd.int_between(0, 9)
        cards.append({"id": r["id"], "n": r["n"], "d": r["d"], "mgr": r["mgr"], "reg": reg, "ot": ot,
                      "exc": exc, "pts": pts, "approved": not exc and rnd.next() < 0.4})
    # A role paid by the hour clocks in wherever its department sits: 37 full-time medical assistants,
    # and the clinics' dispatchers, clerks, inspectors and aides elsewhere, had no card (2026-12-07).
    # ponytail: its own stream, so every draw after this reads as it did.
    if not ind.get("prospect"):
        crnd, have = Rand(seed_of(sid(ind) + "-hourly-titles")), {c["id"] for c in cards}
        for r in roster:
            if r["t"] in HOURLY_TITLES and r["id"] not in have and r["id"] not in bosses:
                reg = round(crnd.around(72 if r["ty"] == "Full time" else 44, 0.12), 1)
                ot = round(max(0.0, crnd.around(4, 1.0)), 1) if r["ty"] == "Full time" and crnd.next() < 0.45 else 0.0
                exc = [crnd.pick(ex_kinds)[0] for _ in range(crnd.int_between(0, 2) if crnd.next() < 0.12 else 0)]
                pts = sum(dict(ex_kinds)[e] for e in exc) + crnd.int_between(0, 9)
                cards.append({"id": r["id"], "n": r["n"], "d": r["d"], "mgr": r["mgr"], "reg": reg, "ot": ot,
                              "exc": exc, "pts": pts, "approved": not exc and crnd.next() < 0.4})
        cards.sort(key=lambda c: int(c["id"][1:]))

    # Payroll preview: the next run, what the provider will debit, and the people whose pay moved.
    per_run = people["payroll"]["allIn"] / 26
    gross = round(per_run * 0.84)
    taxes_ee = round(gross * 0.205)
    deductions = round(gross * 0.072)
    net = gross - taxes_ee - deductions
    taxes_er = round(gross * 0.0765 + gross * 0.008)
    run_by = period_end + dt.timedelta(days=3)
    payday = period_end + dt.timedelta(days=7)
    reasons = [("Overtime", "OT +{h}h"), ("Bonus", "Spot bonus"), ("Raise", "Raise effective this run"),
               ("Garnishment", "New garnishment order"), ("Unpaid leave", "{h}h unpaid leave"), ("New hire", "First check, partial period")]
    variances = []
    for r in pick_people(rnd.int_between(5, 9)):
        k, label = rnd.pick(reasons)
        last = round(rnd.around(people["costPerHead"] / 26, 0.3))
        move = {"Overtime": 0.22, "Bonus": 0.35, "Raise": 0.06, "Garnishment": -0.18, "Unpaid leave": -0.25, "New hire": -0.4}[k]
        variances.append({"id": r["id"], "n": r["n"], "d": r["d"], "k": k, "why": label.format(h=rnd.int_between(6, 18)),
                          "last": last, "now": round(last * (1 + move * rnd.around(1, 0.3)))})

    # What the checks say has to agree with the rest of the page (2026-12-04): a check moved
    # for "OT +11h" under a panel reading "No overtime this period", and four of eight
    # changes were new garnishment orders. No draw is added.
    has_ot = any(c.get("ot") for c in cards)
    garnished = False
    for v in variances:
        if v["k"] == "Overtime" and not has_ot:
            v["k"], v["why"] = "Bonus", "Quarterly incentive"
        if v["k"] == "Garnishment":
            if garnished:
                v["k"], v["why"] = "Benefits", "Benefits election change"
            garnished = True

    # One inbox for every approval (Workday), each with its route and its history so far.
    inbox = []
    for p_ in pending:
        r = next(x for x in roster if x["id"] == p_["id"])
        inbox.append({"id": f"pto-{p_['id']}-{p_['from']}", "kind": "Time off", "who": p_["n"], "pid": p_["id"],
                      "what": f"{p_['k']}, {p_['days']} day{'s' if p_['days'] > 1 else ''} from {p_['from']}",
                      "route": f"Manager ({r['mgr'] or 'Leadership'})", "age": p_["asked"],
                      "steps": [["Submitted", p_["n"], p_["asked"]], ["Manager approval", r["mgr"] or "Leadership", None]]})
    for r in pick_people(rnd.int_between(2, 4)):
        pct = round(rnd.around(4.5, 0.4), 1)
        inbox.append({"id": f"comp-{r['id']}", "kind": "Pay change", "who": r["n"], "pid": r["id"],
                      "what": f"Merit increase of {pct}%", "route": "Manager, then HR, then Finance over 5%" if pct > 5 else "Manager, then HR",
                      "age": rnd.int_between(1, 6),
                      "steps": [["Proposed", r["mgr"] or "Leadership", rnd.int_between(3, 8)], ["Manager approval", r["mgr"] or "Leadership", rnd.int_between(1, 3)],
                                ["HR review", "HR", None]] + ([["Finance approval", "Finance", None]] if pct > 5 else [])})
    for r in pick_people(rnd.int_between(1, 3)):
        inbox.append({"id": f"job-{r['id']}", "kind": "Job change", "who": r["n"], "pid": r["id"],
                      # a head, a supervisor or a senior already is not made "senior" again (2026-12-07)
                      "what": "Promotion to the next pay grade, effective the 1st"
                      if not ind.get("prospect") and (r["id"] in bosses or r["t"].lower().startswith("senior "))
                      else f"Promotion to senior {r['t'].lower()}, effective the 1st", "route": "Manager, then HR",
                      "age": rnd.int_between(0, 5), "steps": [["Proposed", r["mgr"] or "Leadership", rnd.int_between(1, 5)], ["HR review", "HR", None]]})
    for c in [c for c in cards if c["exc"]][:4]:
        inbox.append({"id": f"tc-{c['id']}", "kind": "Timecard", "who": c["n"], "pid": c["id"],
                      "what": f"{len(c['exc'])} exception{'s' if len(c['exc']) > 1 else ''} to clear: {' · '.join(k if c['exc'].count(k) < 2 else f'{k} ({c["exc"].count(k)})' for k in dict.fromkeys(c['exc']))}",
                      "route": f"Manager ({c['mgr'] or 'Leadership'})", "age": rnd.int_between(0, 2),
                      "steps": [["Period closed", "System", 0], ["Clear exceptions", c["mgr"] or "Leadership", None], ["Approve card", c["mgr"] or "Leadership", None]]})
    inbox.sort(key=lambda i: -i["age"])

    # Health score with next-best actions (Paylocity), and the latest pulse survey (BambooHR eNPS).
    enps_hist = [round(rnd.around(22, 0.5)) for _ in range(6)]
    pulse = {"enps": enps_hist[-1], "history": enps_hist, "responded": round(rnd.around(68, 0.15)),
             "promoters": round(rnd.around(44, 0.15)), "detractors": round(rnd.around(20, 0.3)),
             "themes": [["Pay and benefits", round(rnd.around(-0.3, 0.8), 2)], ["Managers", round(rnd.around(0.4, 0.6), 2)],
                        ["Workload", round(rnd.around(-0.2, 0.9), 2)], ["Growth", round(rnd.around(0.1, 1.5), 2)],
                        ["Tools and equipment", round(rnd.around(0.2, 1.2), 2)]]}

    # ---- what the pages say has to hold together (2026-12-04, the OneSpartanburg eye read).
    # No draw is added below, so nothing else in the file moves.
    def weekday(d):
        while d.weekday() > 4:
            d += dt.timedelta(days=1)
        return d

    def work_span(f, n):
        f = weekday(f); t = f
        for _ in range(n - 1):
            t = weekday(t + dt.timedelta(days=1))
        return f, t
    # Time off is taken on working days: a sick day sat on a Sunday and a four-day request
    # began on a Saturday. And nobody books being ill three weeks ahead.
    for p_ in pending:
        f, t = work_span(dt.date.fromisoformat(p_["from"]), p_["days"])
        p_["from"], p_["to"] = iso(f), iso(t)
        if p_["k"] == "Sick":
            p_["k"] = "Medical"
    for o in out:
        f0, t0 = dt.date.fromisoformat(o["from"]), dt.date.fromisoformat(o["to"])
        f, t = work_span(f0, (t0 - f0).days + 1)
        o["from"], o["to"] = iso(f), iso(t)
        if o["k"] == "Sick" and f > today:
            o["k"] = "Medical"
    # Whoever the roster marks on leave is out, on every page that says who is out.
    for r in roster:
        if r["st"] == "On leave":
            out[:] = [o for o in out if o["n"] != r["n"]]
            back = weekday(today + dt.timedelta(days=21 + seed_of(r["id"] + "leave") % 30))
            out.append({"n": r["n"], "d": r["d"], "k": "Leave of absence",
                        "from": iso(weekday(today - dt.timedelta(days=9 + seed_of(r["id"]) % 20))), "to": iso(back)})
    out.sort(key=lambda o: o["from"])
    for e in expiring:
        e["due"] = iso(weekday(dt.date.fromisoformat(e["due"])))
    for c in courses:
        c["due"] = iso(weekday(dt.date.fromisoformat(c["due"])))
    # A check that moved says why in figures that fit: "9h unpaid leave" explained a 24% drop.
    seen_last: set[int] = set(); benefit_n = 0
    for v in variances:
        while v["last"] in seen_last:
            v["last"] += 37; v["now"] += 37
        seen_last.add(v["last"])
        if v["k"] == "Unpaid leave":
            v["why"] = f"{max(4, round((v['last'] - v['now']) / max(1, v['last']) * 80))}h unpaid leave"
        if v["k"] == "Benefits":
            benefit_n += 1
            if benefit_n > 1:
                v["why"] = "Retirement contribution raised" if benefit_n == 2 else "Dependent added to medical"
    # A first check belongs to someone who has just started, and three checks in one run
    # did not all move for the same reason in the same words.
    in_run = {v["id"] for v in variances}
    starters = [r for r in recent if r["id"] not in in_run]
    bonus_n = 0
    for v in variances:
        if v["k"] == "New hire" and not any(r["id"] == v["id"] for r in recent):
            if starters:
                r = starters.pop(0)
                v["id"], v["n"], v["d"] = r["id"], r["n"], r["d"]
            else:
                v["k"], v["why"] = "Bonus", "Spot bonus"
        if v["why"] == "Quarterly incentive":
            bonus_n += 1
            if bonus_n > 1:
                v["why"] = "Referral bonus" if bonus_n == 2 else "Retention bonus"
    if ind["id"] == "econdev":
        # An office job is not seasonal, and a supervisor does not sit over managers.
        for r in roster:
            if r["ty"] == "Seasonal":
                r["ty"] = "Part time"
            if r["t"].endswith(" supervisor"):
                r["t"] = "Senior " + r["t"][:-len(" supervisor")].lower() + " manager"
            elif r["t"].endswith(" lead") and r["mgr"] is None:
                r["t"] = r["t"][:-len(" lead")] + " director"

    return {
        "asOf": iso(today), "roster": roster,
        "timeoff": {"pending": pending, "out": out, "balances": bal},
        "hiring": {"reqs": reqs, "onboarding": onboarding, "steps": HR_ONBOARD,
                   "timeToFill": round(rnd.around(41, 0.3)), "accept": round(rnd.around(82, 0.1))},
        "compliance": {"expiring": expiring, "gaps": gaps, "courses": courses},
        "reviews": {"cycle": f"{y} annual review", "due": iso(dt.date(y, 12, 12)), "byDept": reviews,
                    "ratings": [int(x) for x in ratings], "goals": [round(hc * 0.61), round(hc * 0.27), round(hc * 0.12)]},
        "benefits": benefits,
        "attendance": {"from": iso(period_start), "to": iso(period_end), "cards": cards,
                       "ladder": [[10, "Verbal warning"], [20, "Written warning"], [30, "Final warning"]]},
        "payroll": {"runBy": iso(run_by), "payday": iso(payday), "people": len(roster), "gross": gross,
                    "taxesEe": taxes_ee, "deductions": deductions, "net": net, "taxesEr": taxes_er,
                    "debit": net + taxes_ee + taxes_er + deductions, "variances": variances},
        "inbox": inbox, "pulse": pulse,
    }


def recent(age: int) -> int:
    """A deal's days in its stage, most of them recent (2026-12-07). The draw was even from 4 to 210
    days, so half of every pipeline read as stalled past 120. The same draw is squared onto the same
    range: median about 55 days, a quarter past 120. Draws nothing, so no other figure moves.
    ponytail: one curve for every trade; a profile can carry its own if a trade's cycle asks for it."""
    return 4 + round((age - 4) ** 2 / 206)


def build_pipeline(ind: dict, rnd: Rand, months: list[str], annual_rev: float, signed: dict | None = None,
                   deals: dict | None = None) -> dict:
    """What is coming, what it is worth weighted, and whether it is enough.

    Matt, 2026-11-02: *"the pipeline section is bare and useless. it needs to
    actually be built out with useful information"*. A pipeline page that only
    totals open opportunity cannot answer the question a company actually has,
    which is whether the pipeline covers the plan. So the generator carries a
    target, the closed history that makes a win rate a measurement, each
    pursuit's age in its stage, and a per-owner scorecard.

    DO NOT let any of it reach a statement. A pursuit is not revenue, and the
    page says so rather than implying otherwise."""
    stages = [("Identified", 0.10), ("Qualified", 0.25), ("Proposal", 0.50),
              ("Negotiation", 0.75), ("Committed", 1.0)]
    if ind.get("pipelineStages"):   # a profile may name its own five stages, weights kept
        stages = [(n, w) for n, (_old, w) in zip(ind["pipelineStages"], stages)]
    # An economic developer's pipeline is measured in capital investment, not
    # in its own revenue, so a profile can scale every value and the target.
    scale = ind["model"].get("pipelineScale", 1.0)
    owners = people_pool(rnd, 4)
    sources = ind.get("pursuitSources") or {"econdev": ["State referral (GDEcD)", "Site selector", "Broker", "Existing business", "Inbound"]}.get(
        ind["id"], ["Referral", "Repeat client", "Public bid", "Inbound", "Conference"])
    lost_why = ind.get("pursuitLost") or {"econdev": ["Chose another state", "Site not ready", "Incentives", "Project shelved", "Workforce"]}.get(
        ind["id"], ["Price", "Lost to incumbent", "Scope changed", "Funding pulled", "No decision"])

    # A funnel narrows. The first cut dealt pursuits round-robin across the
    # stages and drew each value at random, which produced a Proposal stage
    # WIDER than Qualified: a chart that contradicts the word "funnel" printed
    # above it. Scaling the draw was not enough either — with two or three
    # pursuits in the late stages the randomness still inverted a pair.
    #
    # So the shape is built, not hoped for. Each stage gets a share of the
    # total that is strictly smaller than the stage before, and the pursuits
    # inside it are spread to exactly that share. The funnel narrows in every
    # industry, every run, and the variation lives inside a stage rather than
    # between them. `check()` refuses to write a file where it does not.
    # How many is the trade's own (config "pipelineDeals": open per stage, closings a month, the
    # share won). Every industry had 17 open and about two closing a month, so a plant's quote
    # averaged $2.1M and a software deal $1.0M (2026-12-07). What is open keeps its value, so more
    # deals are smaller deals, closed ones included.
    deals = deals or {}
    per_stage = deals.get("open") or [5, 4, 3, 3, 2]
    lo, hi = deals.get("closed") or (1, 3)
    size = 17 / sum(per_stage)
    orgs = ORGS + ORGS_MORE if deals else ORGS
    share = [1.0, 0.70, 0.50, 0.34, 0.20]
    pool = ind["model"]["revM0"] * 2.4 * 17 * scale
    stage_total = [pool * x / sum(share) for x in share]

    rows = []
    i = 0
    used = set()
    for si, n in enumerate(per_stage):
        values = spread_to_total([rnd.around(1, 0.3) for _ in range(n)], stage_total[si])
        for v in values:
            st = stages[si]
            value = round2(v)
            who = rnd.pick(orgs if ind.get("pursuit") else PLACES)
            while ind.get("pursuit") and who in used:   # a customer is in the pipeline once
                who = orgs[(orgs.index(who) + 1) % len(orgs)]
            used.add(who)
            rows.append({
                "name": f"{who} {rnd.pick(ind.get('pursuits') or PURSUITS.get(ind['id'], CATEGORIES))}",
                "stage": st[0], "weight": st[1], "value": value,
                "weighted": round2(value * st[1]),
                "owner": owners[i % len(owners)],
                "source": rnd.pick(sources),
                "age": rnd.int_between(4, 210) if ind.get("prospect") else recent(rnd.int_between(4, 210)),
                "close": f"2026-{rnd.int_between(11, 12):02d}" if i % 3 else "2027-03",
            })
            i += 1

    # The closed history. It is what makes the win rate a measurement rather
    # than an assumption, and what the page compares a stage weight against.
    closed = []
    for m in months[-12:]:
        for _ in range(rnd.int_between(lo, hi)):
            value = round2(rnd.around(ind["model"]["revM0"] * 2.0, 0.7) * scale * size)
            won = rnd.next() < deals.get("win", 0.42)
            closed.append({
                "m": m, "won": won, "value": value,
                "owner": rnd.pick(owners),
                "source": rnd.pick(sources),
                "why": "" if won else rnd.pick(lost_why),
            })

    # Software: a deal won IS new ARR, so a month's wins are that month's new ARR to the cent
    # (`signed`, from the units). They were drawn apart: $1.8M won in a year that added $12.0M,
    # and four months that signed $700K or more with no deal won (2026-12-07). No draw moves.
    for m, total in (signed or {}).items():
        mine = [c for c in closed if c["m"] == m]
        if not any(c["won"] for c in mine):   # ARR was signed that month, so a deal was won
            mine[0].update(won=True, why="")
        won = [c for c in mine if c["won"]]
        for c, v in zip(won, spread_to_total([c["value"] for c in won], total)):
            c["value"] = v

    scoreboard = []
    for nm in owners:
        mine = [r for r in rows if r["owner"] == nm]
        mine_closed = [c for c in closed if c["owner"] == nm]
        won = [c for c in mine_closed if c["won"]]
        scoreboard.append({
            "name": nm,
            "open": len(mine),
            "openValue": round2(sum(r["value"] for r in mine)),
            "weighted": round2(sum(r["weighted"] for r in mine)),
            "won": len(won),
            "lost": len(mine_closed) - len(won),
            "wonValue": round2(sum(c["value"] for c in won)),
            "winRate": round2(len(won) / len(mine_closed) * 100) if mine_closed else 0.0,
        })
    scoreboard.sort(key=lambda o: -o["weighted"])

    # The target the pipeline is measured against: the last twelve months of
    # actual revenue, grown a little.
    #
    # The first cut built it from revM0, the run rate THIRTY MONTHS AGO times
    # twelve, which every growing industry had already passed. Coverage came
    # out as a dash and the gap to plan as $0 on a page whose whole purpose is
    # to say whether the pipeline covers the plan. A target has to be derived
    # from where the company is now, not where it started.
    target = round2(annual_rev * 1.12 * scale * (2.4 if scale != 1.0 else 1.0))
    if ind.get("pursuit"):
        # New business is planned against new business. Stores, trucks and clinics earn their
        # revenue without a pipeline, so measuring one against the whole year's revenue read
        # $100M of open "pursuits" on a $36M retailer (2026-12-04).
        # ponytail: the plan is last year's wins plus 40%; a profile can carry its own if one asks.
        target = round2(sum(c["value"] for c in closed if c["won"]) * 1.4)

    return {"stages": [s[0] for s in stages], "rows": rows,
            "owners": scoreboard, "closed": closed, "target": target,
            **({"booked": "won"} if scale != 1.0 else {}),
            "note": "Pipeline is never a fact. It sits beside the statements and enters none of them."}


def build_marketing(ind: dict, months: list[str], units: list[dict], pl_rows: list[dict],
                    unit_facts: list[dict]) -> dict:
    """Enrollment marketing for a school network, read from the software that holds it.

    Matt, 2026-11-10: *"inside of the education demo, we need to focus in on
    marketing and enrollment"* and *"we need to be able to derive everything
    from outside softwares with no manual entry"*. So every figure here names
    the system it comes from: spend from the ad platforms, inquiries, tours and
    applications from the CRM, enrolled students from the CRM's own closed stage.
    Paid spend is a share of the ledger's own Sales & marketing line,
    so the marketing page and the P&L cannot disagree about what was spent.

    Its own seeded generator, so adding it changes no other figure in the file."""
    rnd = Rand(seed_of(sid(ind) + "-marketing"))
    last12 = months[-12:]
    sales_by_m = {}
    for r in pl_rows:
        if r["l"] == "sales":
            sales_by_m[r["m"]] = sales_by_m.get(r["m"], 0.0) + r["v"]
    # name, the system the spend is read from, share of paid spend, cost per inquiry, conversion steps
    channels = [
        ("Google Ads", "google-ads", 0.46, 38.0, (0.34, 0.52, 0.58)),
        ("Meta Ads", "meta-ads", 0.38, 27.0, (0.27, 0.46, 0.52)),
        ("Organic search", "google-analytics", 0.0, 0.0, (0.40, 0.55, 0.62)),
        ("Family referrals", "hubspot", 0.0, 0.0, (0.58, 0.70, 0.74)),
        ("Open house events", "hubspot", 0.16, 61.0, (0.66, 0.61, 0.66)),
    ]
    free_inquiries = {"Organic search": 95, "Family referrals": 48}
    # enrollment season: inquiries peak January to April for an August start
    season = {1: 1.45, 2: 1.55, 3: 1.4, 4: 1.2, 5: 0.9, 6: 0.65, 7: 0.85, 8: 0.95,
              9: 0.7, 10: 0.85, 11: 1.0, 12: 0.75}
    monthly = []
    for m in last12:
        mo = int(m[5:])
        paid = round2(sales_by_m.get(m, 0.0) * 0.55)
        for name, src, share, cpi, (tour, app, enr) in channels:
            spend = round2(paid * share * rnd.around(1.0, 0.08)) if share else 0.0
            inq = int(spend / rnd.around(cpi, 0.12)) if share else int(free_inquiries[name] * ind["model"].get("inquiryScale", 1.0) * season[mo] * rnd.around(1.0, 0.15))
            tours = int(inq * rnd.around(tour, 0.08))
            apps = int(tours * rnd.around(app, 0.08))
            enrolled = int(apps * rnd.around(enr, 0.08))
            monthly.append({"m": m, "channel": name, "source": src, "spend": spend,
                            "inquiries": inq, "tours": tours, "applications": apps, "enrolled": enrolled})
    # next year by campus: seats, applications, offers accepted, waitlist
    latest = months[-1]
    enrolled_now = {f["u"]: f["v"] for f in unit_facts if f["m"] == latest and f["k"] == "enrolled"}
    cap_now = {f["u"]: f["v"] for f in unit_facts if f["m"] == latest and f["k"] == "capacity"}
    campuses = []
    for u in units:
        cap = int(cap_now.get(u["id"], 0))
        if not cap:
            continue
        returning = int(enrolled_now.get(u["id"], 0) * rnd.around(0.88, 0.03))
        open_seats = max(0, cap - returning)
        fill = rnd.around(0.74, 0.25)
        apps = int(open_seats * fill * 1.6) if open_seats else int(cap * 0.08)
        accepted = min(open_seats, int(apps * rnd.around(0.55, 0.12)))
        campuses.append({"u": u["id"], "name": u["name"], "seats": cap, "returning": returning,
                         "open": open_seats, "applications": apps, "accepted": accepted,
                         "waitlist": max(0, apps - int(open_seats * 1.3))})
    return {
        "channels": [c[0] for c in channels],
        "monthly": monthly,
        "campuses": campuses,
        "sources": {"spend": ["google-ads", "meta-ads"], "funnel": ["hubspot"],
                    "traffic": ["google-analytics"], "enrolled": ["hubspot"],
                    "ledger": ["sage-intacct"]},
        "note": "Read from the ad platforms and the CRM. Nothing on this page is typed in.",
    }


# Marketing for any company (Joseph, relayed by Matt 2026-12-22: "the idea of having a marketing section. social media,
# paid ads, SEO, even things like Clay or Klaviyo or Mailchimp kind of marketing"). One row per trade: what a lead and a
# customer are called there, what a lead costs, how many become customers, what each is worth in revenue (None where a
# customer brings no sale to count, a student's funding), whether the company sells to businesses, and its campaigns.
GROWTH = {
    "construction": (("bid request", "bid requests"), ("new contract", "new contracts"), 420.0, 0.012, 640000.0, True,
        ["Commercial builder near me", "Design-build", "School construction"], ["Open jobs spotlight", "Project tour video"], ["Owners and developers", "Facility directors"],
        ["commercial general contractor", "design build contractor", "school construction company", "tenant improvement contractor", "steel building contractor"],
        ["Homepage", "Our projects", "Preconstruction services", "Request a bid"], ["Bid request follow-up", "Finished project story", "Past client check-in"]),
    "retail": (("shopper", "shoppers"), ("new customer", "new customers"), 22.0, 0.45, 165.0, False,
        ["Brand name searches", "Shopping: best sellers", "Gifts under $100"], ["New season launch", "Left something behind", "Lookalike shoppers"], ["Store tour clips", "Staff picks"],
        ["gift shop near me", "home decor store", "gifts for her", "outdoor living store", "local gift cards"],
        ["Homepage", "New arrivals", "Gift guide", "Store finder"], ["Welcome series", "Left in the cart", "Thank you and next order", "We miss you"]),
    "restaurants": (("order or booking", "orders and bookings"), ("new guest", "new guests"), 14.0, 0.60, 78.0, False,
        ["Restaurants near me", "Private dining", "Order online"], ["Weekend specials", "Happy hour nearby", "Birthday club"], ["Kitchen clips", "Chef's table"],
        ["restaurants near me", "best brunch", "private dining room", "happy hour near me", "order online"],
        ["Homepage", "Menu", "Reserve a table", "Private events"], ["Welcome offer", "Birthday month", "We miss you", "Weekend specials"]),
    "industrial": (("quote request", "quote requests"), ("new account", "new accounts"), 310.0, 0.07, 31000.0, True,
        ["Contract manufacturing", "Custom metal parts", "Short run production"], ["Plant tour video", "Capability sheet"], ["Purchasing managers", "Design engineers"],
        ["contract manufacturer", "custom metal fabrication", "precision machining", "short run manufacturing", "iso certified manufacturer"],
        ["Homepage", "Capabilities", "Request a quote", "Quality certifications"], ["Quote follow-up", "Reorder reminder", "New capability news"]),
    "logistics": (("freight quote request", "freight quote requests"), ("new shipper", "new shippers"), 240.0, 0.06, 26000.0, True,
        ["Freight quote", "Dedicated trucking", "Refrigerated carrier"], ["Driver hiring", "Lane coverage map"], ["Supply chain managers", "Shipping managers"],
        ["freight quote", "dedicated trucking company", "regional ltl carrier", "refrigerated trucking", "trucking company near me"],
        ["Homepage", "Get a quote", "Lanes we run", "Drive for us"], ["Quote follow-up", "Quiet shipper check-in", "Capacity this week"]),
    "tech": (("trial sign-up", "trial sign-ups"), ("new subscriber", "new subscribers"), 185.0, 0.08, 6500.0, True,
        ["Brand name searches", "Software comparison", "Alternatives to the big names"], ["Product tour video", "Finish your trial"], ["Operations leaders", "Finance leaders"],
        ["field service software", "analytics dashboard software", "connect api", "best operations software", "software free trial"],
        ["Homepage", "Pricing", "Start a trial", "Compare us"], ["Trial day by day", "Trial ending soon", "Feature news", "Annual plan offer"]),
    "healthcare": (("appointment request", "appointment requests"), ("new patient", "new patients"), 58.0, 0.52, 410.0, False,
        ["Doctor near me", "Same day appointment", "Physical therapy"], ["Meet your provider", "Flu shot season"], [],
        ["urgent care near me", "family doctor accepting patients", "physical therapy near me", "same day appointment", "sports physical"],
        ["Homepage", "Find a clinic", "Book an appointment", "Our providers"], ["Appointment reminder", "Yearly checkup", "New clinic opening"]),
    "education": (("inquiry", "inquiries"), ("new student", "new students"), None, None, None, False,
        ["Charter school near me", "Free public school", "Enroll now"], ["Open house invite", "A day at our school"], [],
        ["charter schools near me", "free public charter school", "k-8 school enrollment", "best schools near me", "school open house"],
        ["Homepage", "Enroll", "Our campuses", "Visit us"], ["Inquiry welcome", "Tour invitation", "Finish your application"]),
    "services": (("inquiry", "inquiries"), ("new client", "new clients"), 95.0, 0.14, 4200.0, True,
        ["Service near me", "Brand name searches"], ["Client story", "Free consultation"], ["Business owners"],
        ["service near me", "best local firm", "free consultation", "firm reviews", "cost of service"],
        ["Homepage", "Services", "Our work", "Contact"], ["Inquiry follow-up", "Client news", "Yearly check-in"]),
}


def build_growth(ind: dict, months: list[str], pl_rows: list[dict], school: dict | None = None) -> dict | None:
    """The Marketing pages' figures: paid ads, social, search and email, month by month.

    Ad spend is a share of the ledger's own marketing line, so these pages and the P&L cannot disagree. Everything a
    list breaks down (campaigns, web pages, email series) is a SHARE of its channel's month, so a list adds up to its
    channel under every period the reader picks. A school keeps the channels of its enrollment page to the figure.
    Its own seeded generator, so adding it changes no other figure in the file."""
    if ind["id"] not in GROWTH:
        return None
    lead, won, cpl, conv, worth, b2b, g_camp, m_camp, x_camp, terms, pages, flows = GROWTH[ind["id"]]
    own = ind.get("growth") or {}                       # a profile's own words and prices for a lead and a sale
    lead, won, cpl, conv, worth, b2b = (own.get(k, v) for k, v in
                                        (("lead", lead), ("won", won), ("cpl", cpl), ("conv", conv), ("worth", worth), ("b2b", b2b)))
    terms, pages = own.get("terms", terms), own.get("pages", pages)
    g_camp, m_camp = own.get("google", g_camp), own.get("meta", m_camp)
    sales = {}
    for r in pl_rows:
        if r["l"] == "sales":
            sales[r["m"]] = sales.get(r["m"], 0.0) + r["v"]
    if not sum(sales.values()):
        return None
    rnd = Rand(seed_of(sid(ind) + "-growth"))
    online = bool(ind.get("online"))
    mailer = "klaviyo" if ind["id"] == "retail" else "mailchimp"
    third = ("LinkedIn Ads", "linkedin-ads") if b2b else ("TikTok Ads", "tiktok-ads") if x_camp else None
    paid = [("Google Ads", "google-ads", 0.55 if b2b else 0.46 if third else 0.60, 1.05, g_camp),
            ("Meta Ads", "meta-ads", 0.15 if b2b else 0.41 if third else 0.40, 0.92, m_camp)]
    if third:
        paid.append((*third, 0.30 if b2b else 0.13, 1.18, x_camp))
    free = [("Google search", "search-console", 0.38, 1.20), ("Social posts", "instagram", 0.12, 0.80),
            ("Email", mailer, 0.24, 1.55)]
    if b2b:
        free.append(("Outreach", "clay", 0.10, 0.90))
    channels, monthly = [], []
    if school:                                         # the enrollment page's own channels, spend and counts
        kind = {"Google Ads": "paid", "Meta Ads": "paid", "Organic search": "search", "Family referrals": "referral",
                "Open house events": "event"}
        ids = {n: n.lower().replace(" ", "-") for n in school["channels"]}
        src = {r["channel"]: r["source"] for r in school["monthly"]}
        channels = [{"id": ids[n], "name": n, "source": src[n], "kind": kind[n]} for n in school["channels"]]
        monthly = [{"m": r["m"], "c": ids[r["channel"]], "spend": r["spend"], "leads": r["inquiries"], "won": r["enrolled"]}
                   for r in school["monthly"]]
        camps_of = {"google-ads": g_camp, "meta-ads": m_camp}
        use = [m for m in months if any(r["m"] == m for r in monthly)]
    else:
        camps_of = {}
        for name, src, _s, _c, camps in paid:
            channels.append({"id": src, "name": name, "source": src, "kind": "paid"})
            camps_of[src] = camps
        for name, src, _s, _c in free:
            channels.append({"id": name.lower().replace(" ", "-"), "name": name, "source": src,
                             "kind": {"Google search": "search", "Social posts": "social", "Email": "email", "Outreach": "outreach"}[name]})
        use = months
        for i, m in enumerate(months):
            ads, got = sales.get(m, 0.0) * 0.55, 0
            for name, src, share, dear, _camps in paid:
                spend = round2(ads * share * rnd.around(1.0, 0.07))
                leads = int(spend / (cpl * dear * rnd.around(1.0, 0.10)))
                w = int(leads * conv * rnd.around(1.0, 0.12) + rnd.next())
                got += leads
                monthly.append({"m": m, "c": src, "spend": spend, "leads": leads, "won": w, "value": round2(w * worth * rnd.around(1.0, 0.06))})
            grow = 0.82 + 0.18 * i / max(1, len(months) - 1)          # what is earned builds slowly
            for name, _src, share, better in free:
                leads = int(got * share * grow * rnd.around(1.0, 0.09))
                w = int(leads * min(0.9, conv * better) * rnd.around(1.0, 0.12) + rnd.next())
                monthly.append({"m": m, "c": name.lower().replace(" ", "-"), "spend": 0.0, "leads": leads, "won": w,
                                "value": round2(w * worth * rnd.around(1.0, 0.06))})
    for r in monthly:
        r.setdefault("value", None)

    def shares(names, tilt=0.62):
        raw, left = [], 1.0
        for i, _n in enumerate(names):
            v = left if i == len(names) - 1 else left * tilt * rnd.around(1.0, 0.18)
            raw.append(v)
            left -= v
        return [round(v, 4) for v in raw[:-1]] + [round(1 - sum(round(v, 4) for v in raw[:-1]), 4)]

    campaigns = []
    for cid, names in camps_of.items():
        sp, ld = shares(names, 0.48), shares(names, 0.52)
        campaigns += [{"c": cid, "name": n, "spend": a, "leads": b} for n, a, b in zip(names, sp, ld)]
    by = lambda c, k: {r["m"]: r[k] for r in monthly if r["c"] == c}   # noqa: E731
    ids = {c["kind"]: c["id"] for c in channels}
    size = max(1.0, sum(r["leads"] for r in monthly) / max(1, len(use)))
    # search: clicks from the unpaid leads (about one visitor in thirty asks), shown far more often than it is clicked
    found = by(ids["search"], "leads")
    search_m = []
    for m in use:
        clicks = int(max(40, found[m] * 30) * rnd.around(1.0, 0.06))
        search_m.append({"m": m, "clicks": clicks, "shown": int(clicks / 0.034 * rnd.around(1.0, 0.05))})
    ranks = [(3, 5), (6, 11), (4, 4), (12, 19), (9, 7)]
    search = {"source": "search-console", "monthly": search_m,
              "terms": [{"q": t, "now": a, "was": b, "share": s} for t, (a, b), s in zip(terms, ranks, shares(terms, 0.34))],
              "pages": [{"name": p, "visits": v, "leads": w} for p, v, w in zip(pages, shares(pages, 0.45), shares(pages, 0.40))],
              "health": 86, "fixes": [
                  {"what": "Two pages take longer than three seconds to open on a phone", "why": "People leave before the page appears", "kind": "bad"},
                  {"what": f"The \u201c{pages[-1]}\u201d page has no description for Google to show", "why": "Google picks its own words for the listing", "kind": "warn"},
                  {"what": "Five photos have no written description", "why": "Google cannot read them and neither can a screen reader", "kind": "warn"}]}
    # social: each account's followers grow month by month, and what each month's posts reached
    nets = [("Instagram", "instagram", 1.0), ("Facebook", "facebook-pages", 0.74)] + (
        [("LinkedIn", "linkedin-pages", 0.62)] if b2b else [("TikTok", "tiktok", 0.88)])
    accounts, social_m = [], []
    base = 2600 + size * (2.2 if not b2b else 14)
    for name, src, k in nets:
        f, rows = int(base * k * rnd.around(1.0, 0.1)), []
        for m in use:
            gained = int(f * rnd.around(0.021 if name in ("TikTok", "LinkedIn") else 0.013, 0.5))
            f += gained
            posts = rnd.int_between(7, 16)
            reach = int(f * posts * rnd.around(0.19, 0.25))
            social_m.append({"m": m, "a": src, "followers": f, "gained": gained, "posts": posts, "reach": reach,
                             "acts": int(reach * rnd.around(0.046, 0.3))})
        accounts.append({"id": src, "name": name, "source": src})
    said = {True: ["Behind the scenes with the crew", "A finished job, start to finish", "Meet the team", "What a customer told us", "We are hiring"],
            False: ["Behind the scenes video", "New this week", "Meet the team", "What a customer told us", "Saturday giveaway"]}[b2b]
    last = {r["a"]: r for r in social_m if r["m"] == use[-1]}
    posts = []
    for i, t in enumerate(said):
        a = accounts[i % len(accounts)]
        reach = int(last[a["id"]]["reach"] / last[a["id"]]["posts"] * (2.4 - i * 0.38) * rnd.around(1.0, 0.06))
        posts.append({"a": a["id"], "text": t, "reach": reach, "acts": int(reach * rnd.around(0.075 - i * 0.008, 0.15))})
    # email: the list grows, some leave, and the series that send themselves are told apart from the one-off sends
    people, email_m = int(size * (9 if not b2b else 21) + 900), []
    for m in use:
        joined, left_ = int(people * rnd.around(0.026, 0.3)), int(people * rnd.around(0.009, 0.3))
        people += joined - left_
        sent = int(people * rnd.around(3.1, 0.12))
        opened = int(sent * rnd.around(0.39, 0.08))
        email_m.append({"m": m, "people": people, "joined": joined, "left": left_, "sent": sent, "opened": opened,
                        "clicked": int(opened * rnd.around(0.082, 0.12))})
    fnames = flows + ["Monthly newsletter"]
    email = {"source": mailer, "monthly": email_m,
             "flows": [{"name": n, "auto": n != "Monthly newsletter", "sent": a, "leads": b}
                       for n, a, b in zip(fnames, sorted(shares(fnames, 0.30)), shares(fnames, 0.42))]}
    out = {"lead": list(lead), "won": list(won), "channels": channels, "monthly": monthly, "campaigns": campaigns,
           "search": search, "social": {"accounts": accounts, "monthly": social_m, "posts": posts}, "email": email, "online": online}
    if b2b:
        got, rows = by("outreach", "leads"), []
        for m in use:
            replied = max(got[m] + 1, int(got[m] * rnd.around(2.6, 0.15)))
            wrote = int(replied / rnd.around(0.062, 0.12))
            rows.append({"m": m, "found": int(wrote * rnd.around(1.34, 0.06)), "wrote": wrote, "replied": replied, "leads": got[m]})
        out["outreach"] = {"source": "clay", "monthly": rows}
    return out


def build_tourism(ind: dict, months: list[str], pl_rows: list[dict] | None = None) -> dict:
    """Destination marketing and sales, read from the systems that hold it.

    Group and corporate contracts and their room nights come from the sales CRM,
    hotel occupancy and rate from STR, short-term rentals from AirDNA, reach from
    the ad platforms and the web analytics. A profile may anchor a year's totals
    to published figures (`tourism.anchor`); the months are spread by season so
    the year adds to exactly those totals.

    Its own seeded generator, so adding it changes no other figure in the file."""
    rnd = Rand(seed_of(sid(ind) + "-tourism"))
    cfg = ind.get("tourism") or {}
    a = {"year": "2025", "groupContracts": 120, "corpContracts": 18, "groupNights": 5800, "corpNights": 1360,
         "groupRevenue": 760000, "corpRevenue": 163000, "impressions": 11500000, "pageViews": 344000,
         "newUsers": 197000, "videoViews": 310000, "hotels": 12, "rooms": 1365, "hotelRevenue": 22000000,
         "occupancy": 52.9, "strListings": 155, "strAdr": 198.55, "strRevenue": 5000000, "strOccupancy": 60.0,
         **(cfg.get("anchor") or {})}
    season = [0.62, 0.74, 0.98, 1.08, 1.12, 1.04, 0.96, 0.9, 1.06, 1.18, 1.02, 1.30]
    occ_season = [0.84, 0.92, 1.02, 1.06, 1.08, 1.04, 1.0, 0.96, 1.02, 1.1, 1.0, 0.96]

    def spread(total, weights, integer=False):
        parts = spread_to_total([w * rnd.around(1.0, 0.07) for w in weights], total)
        if not integer:
            return [round2(p) for p in parts]
        out = [int(p) for p in parts]
        out[out.index(max(out))] += int(total) - sum(out)
        return out

    monthly = []
    for year in sorted({m[:4] for m in months}):
        ms = [m for m in months if m[:4] == year]
        w = [season[int(m[5:]) - 1] for m in ms]
        # each figure moves at its own pace from the anchored year
        pace = {"groupNights": 1.06, "corpNights": 1.03, "groupContracts": 1.05, "corpContracts": 1.02,
                "groupRevenue": 1.09, "corpRevenue": 1.05, "impressions": 1.14, "pageViews": 1.08,
                "newUsers": 1.06, "videoViews": 1.21, "strRevenue": 1.04}
        def k_of(key):
            g = pace.get(key, 1.05)
            return len(ms) / 12 * (1.0 if year == a["year"] else 1 / g if year < a["year"] else g)
        cols = {key: spread(a[key] * k_of(key), w, integer=key.endswith(("Contracts", "Nights", "Views", "Users", "impressions")))
                for key in ("groupContracts", "corpContracts", "groupNights", "corpNights", "groupRevenue",
                            "corpRevenue", "impressions", "pageViews", "newUsers", "videoViews", "strRevenue")}
        for i, m in enumerate(ms):
            occ = min(92.0, round2(a["occupancy"] * occ_season[int(m[5:]) - 1] * (k_of("x") * 12 / len(ms)) ** 0.25 * rnd.around(1.0, 0.03)))
            row = {"m": m, **{key: v[i] for key, v in cols.items()},
                   "occupancy": occ, "adr": round2(a["hotelRevenue"] / (a["rooms"] * 365 * a["occupancy"] / 100) * rnd.around(1.0, 0.04)),
                   "strOccupancy": round2(a["strOccupancy"] * occ_season[int(m[5:]) - 1] * rnd.around(1.0, 0.04))}
            monthly.append(row)
    # Marketing by channel, read from the ad platforms: impressions are the
    # month's total split by channel (YouTube carries its own published total),
    # spend is the ledger's own Sales & marketing line, so the marketing page and
    # the P&L cannot disagree about what was spent.
    sales_by_m = {}
    for r in pl_rows or []:
        if r["l"] == "sales":
            sales_by_m[r["m"]] = sales_by_m.get(r["m"], 0.0) + r["v"]
    chans = [("Paid display", "google-ads", 0.49, 0.0019, 0.32), ("Sponsored social", "meta-ads", 0.31, 0.0094, 0.27),
             ("Paid search", "google-ads", 0.13, 0.061, 0.22), ("YouTube", "google-ads", 0.0, 0.0, 0.08),
             ("Print", "", 0.04, 0.0, 0.11)]
    # a profile may size the year's paid marketing; otherwise it is the ledger's own line
    yearly = a.get("marketingSpend")
    channels = []
    for row in monthly:
        imp, vid = row["impressions"], row["videoViews"]
        paid = round2(yearly / 12 * season[int(row["m"][5:]) - 1] if yearly else sales_by_m.get(row["m"], 0.0) * 0.62)
        rest = imp - vid
        for name, src, share, ctr, spend_share in chans:
            n = vid if name == "YouTube" else (int(rest * share * rnd.around(1.0, 0.05)) if share else 0)
            channels.append({"m": row["m"], "channel": name, "source": src, "impressions": n,
                             "clicks": int(n * rnd.around(ctr, 0.06)) if ctr else 0,
                             "spend": round2(paid * spend_share * rnd.around(1.0, 0.05))})
    pages = cfg.get("topPages") or ["Outdoors", "Eat & Drink", "Events", "History"]
    top = [{"name": n, "share": w} for n, w in zip(pages, [0.31, 0.27, 0.22, 0.12])]
    return {
        "anchor": a,
        "monthly": monthly,
        "channels": channels,
        "topPages": top,
        "visitors": cfg.get("visitors") or {},
        "videoCompletion": cfg.get("videoCompletion"),
        "origins": cfg.get("origins") or [],
        "sources": {"sales": ["simpleview"], "hotels": ["str"], "rentals": ["airdna"],
                    "reach": ["google-ads", "meta-ads", "google-analytics"]},
        "note": "Read from the sales CRM, STR, AirDNA, the ad platforms and the web analytics. Nothing on this page is typed in.",
    }


def build_programs(ind: dict, months: list[str]) -> dict:
    """Business development programs: the events an economic developer runs and the
    projects it opens in a year, read from its CRM and its event platform. A profile
    may anchor a year to published totals (`programs.anchor`); the months are spread
    so that year adds to exactly those totals, and the named events carry the year's
    attendance between them. Its own seed, so it moves no other figure."""
    rnd = Rand(seed_of(sid(ind) + "-programs"))
    cfg = ind.get("programs") or {}
    a = {"year": "2025", "events": 36, "attendees": 4000, "businesses": 340,
         "attraction": 60, "attractionDone": 25, "retention": 45, "retentionDone": 14, **(cfg.get("anchor") or {})}
    # an event named with a month ({"name": ..., "month": 2}) happens once a year, in that month
    annual = {e["month"]: e["name"] for e in cfg.get("events") or [] if isinstance(e, dict)}
    names = [e for e in cfg.get("events") or [] if isinstance(e, str)] or ["Annual economic forecast", "Business breakfast", "Ribbon cutting", "Career expo",
                                  "Small business workshop", "Networking social"]
    season = [0.7, 0.9, 1.1, 1.1, 1.2, 1.0, 0.8, 0.9, 1.1, 1.2, 1.1, 0.9]
    monthly, events = [], []
    for year in sorted({m[:4] for m in months}):
        ms = [m for m in months if m[:4] == year]
        k = len(ms) / 12 * (1.0 if year == a["year"] else 0.92 if year < a["year"] else 1.08)
        def spread(total):
            parts = spread_to_total([season[int(m[5:]) - 1] * rnd.around(1.0, 0.18) for m in ms], total)
            out = [max(0, int(round(p))) for p in parts]
            out[out.index(max(out))] += int(round(total)) - sum(out)
            return out
        ev, at, att, ret = spread(a["events"] * k), spread(a["attendees"] * k), spread(a["attraction"] * k), spread(a["retention"] * k)
        for i, m in enumerate(ms):
            monthly.append({"m": m, "events": ev[i], "attendees": at[i], "attraction": att[i], "retention": ret[i]})
            if ev[i]:
                big = int(m[5:]) in annual
                shares = spread_to_total([(4.0 if big and j == 0 else 1.0) * rnd.around(1.0, 0.5) for j in range(ev[i])], at[i])
                # The events of a month add up to the month (2026-12-04: the page head said
                # 6,567 people over a table that summed to 6,533, lost to rounding down).
                heads = [max(12, int(x)) for x in shares]
                heads[heads.index(max(heads))] += at[i] - sum(heads)
                for j in range(ev[i]):
                    nm = annual[int(m[5:])] if big and j == 0 else names[len(events) % len(names)]
                    events.append({"m": m, "day": rnd.int_between(3, 27), "name": nm,
                                   "attendees": heads[j], "businesses": max(3, int(shares[j] * rnd.around(0.32, 0.3)))})
    # `programs.published`: a program's own published results ({title, source, note, says,
    # facts: [{v, k}], aside: [{k, v, sub}]}), shown as published and never generated
    return {"anchor": a, "monthly": monthly, "events": events, "published": cfg.get("published") or None,
            "sources": {"events": ["hubspot"], "projects": ["executivepulse"]},
            "note": "Read from the CRM and the event platform. Nothing on this page is typed in."}


# The filing taxonomy, per industry. ONE scheme for every unit of work, which
# is the point: a company with a folder scheme per project has no scheme.
DISCIPLINES = {
    "construction": ["Contracts", "Drawings", "Submittals", "RFIs", "Change orders",
                     "Pay applications", "Permits", "Safety", "Closeout"],
    "education": ["Enrollment", "Curriculum", "Staff files", "Compliance",
                  "Facilities", "Finance", "Board"],
    "retail": ["Leases", "Vendors", "Merchandising", "Payroll", "Compliance", "Finance"],
    "industrial": ["Work orders", "Quality", "Maintenance", "Safety", "Suppliers", "Finance"],
    "logistics": ["Driver files", "Maintenance", "DOT compliance", "Insurance",
                  "Rate confirmations", "Finance"],
    "tech": ["Contracts", "Specifications", "Security & compliance", "Support", "Finance"],
    "restaurants": ["Leases", "Health inspections", "Licenses & permits", "Vendors", "Payroll", "Finance"],
    "healthcare": ["Credentialing", "Payer contracts", "Policies", "Facilities", "Payroll", "Finance"],
    "econdev": ["Prospect files", "Incentive agreements", "Site data", "Marketing", "Board", "Finance"],
    "services": ["Client files", "Marketing", "Vendors", "Payroll", "Finance"],
}

# What lives in each of those folders, so a document's name tells you what it is.
DOC_KINDS = {
    "Client files": ["Signed contract", "Client questionnaire", "Delivery", "Invoice"],
    "Contracts": ["Executed agreement", "Amendment", "Notice to proceed", "Bond"],
    "Drawings": ["Permit set", "Issued for construction", "As-built", "Shop drawing"],
    "Submittals": ["Product data", "Sample transmittal", "Shop submittal"],
    "RFIs": ["Request for information", "RFI response"],
    "Change orders": ["Change order", "Change event", "Proposed change"],
    "Pay applications": ["Pay application", "Schedule of values", "Lien waiver"],
    "Permits": ["Building permit", "Inspection report", "Certificate of occupancy"],
    "Safety": ["Toolbox talk", "Incident report", "Site inspection"],
    "Closeout": ["O&M manual", "Warranty", "Punch list"],
    "Enrollment": ["Enrollment roster", "Withdrawal notice", "Lottery results"],
    "Curriculum": ["Scope and sequence", "Adoption list", "Pacing guide"],
    "Staff files": ["Offer letter", "Certification", "Evaluation"],
    "Compliance": ["State report", "Audit response", "Policy acknowledgement"],
    "Facilities": ["Lease", "Inspection", "Work order"],
    "Finance": ["Statement", "Invoice", "Budget", "Reconciliation"],
    "Board": ["Agenda", "Minutes", "Resolution"],
    "Leases": ["Lease", "Estoppel", "CAM reconciliation"],
    "Vendors": ["Purchase order", "Vendor agreement", "W-9"],
    "Merchandising": ["Planogram", "Markdown schedule", "Assortment plan"],
    "Payroll": ["Payroll register", "Timesheet summary"],
    "Work orders": ["Work order", "Production record", "Downtime log"],
    "Quality": ["Inspection record", "Non-conformance", "Corrective action"],
    "Maintenance": ["Service record", "PM schedule", "Parts order"],
    "Suppliers": ["Supplier agreement", "Certificate of analysis"],
    "Driver files": ["Qualification file", "Medical card", "Logbook audit"],
    "DOT compliance": ["Inspection report", "Hours of service audit", "Drug test record"],
    "Insurance": ["Certificate of insurance", "Claim file"],
    "Rate confirmations": ["Rate confirmation", "Bill of lading", "Proof of delivery"],
    "Specifications": ["Product specification", "Architecture note", "Release plan"],
    "Security & compliance": ["SOC 2 report", "Penetration test", "DPA"],
    "Support": ["Escalation record", "Runbook"],
    "Health inspections": ["Inspection report", "Corrective action", "Temperature log"],
    "Licenses & permits": ["Liquor license", "Food service permit", "Fire certificate"],
    "Credentialing": ["Provider credential file", "Malpractice certificate", "License renewal"],
    "Payer contracts": ["Payer agreement", "Fee schedule", "Amendment"],
    "Policies": ["Clinical policy", "HIPAA policy", "Policy acknowledgement"],
    "Prospect files": ["RFI response", "Site tour notes", "Confidentiality agreement"],
    "Incentive agreements": ["Performance agreement", "Job certification", "Clawback review"],
    "Site data": ["Site profile", "Utility letter", "Zoning verification"],
    "Marketing": ["Campaign brief", "Media plan", "Creative proof"],
}


def sample_docs(rnd: Rand, place: str, disc: str, updated: str, k: int) -> list[dict]:
    """A handful of real filenames inside each folder.

    A browser where every folder you open says "0 of them by name" is worse
    than a flat list: it invites the click and then shows nothing. Each folder
    carries a small sample, the page says plainly how many more are behind it,
    and nothing pretends the sample is the whole folder.

    The newest document in the sample is dated the folder's own last-filed day,
    so the folder card and the folder's contents cannot contradict each other."""
    kinds = DOC_KINDS.get(disc, ["Document"])
    year, month, day = (int(x) for x in updated.split("-"))
    out = []
    for i in range(k):
        back = 0 if i == 0 else rnd.int_between(3, 160)
        d = day - back
        m, y = month, year
        while d < 1:
            m -= 1
            if m < 1:
                m, y = 12, y - 1
            d += 30
        when = f"{y}-{m:02d}-{min(28, d):02d}"
        out.append({
            "name": f"{place} - {when} {rnd.pick(kinds)}.pdf",
            "when": when,
            "by": person(rnd),
            "size": round2(rnd.around(2.4, 0.85)),
        })
    out.sort(key=lambda r: r["when"], reverse=True)
    return out


SPEND_SHOPS = [("Amazon Business", "Office supplies"), ("Delta Air Lines", "Travel"), ("Marriott", "Travel"),
               ("Uber", "Travel"), ("Home Depot", "Materials & supplies"), ("Shell", "Fuel"), ("Microsoft", "Software"),
               ("Adobe", "Software"), ("Zoom", "Software"), ("FedEx", "Shipping"), ("UPS", "Shipping"),
               ("Staples", "Office supplies"), ("Panera Bread", "Meals"), ("Chick-fil-A", "Meals"),
               ("Verizon", "Phone & internet"), ("LinkedIn", "Recruiting"), ("Google Ads", "Advertising")]
SPEND_PLACES = ["Atlanta, GA", "Charlotte, NC", "Nashville, TN", "Dallas, TX", "Chicago, IL", "Denver, CO", "Online"]
SPEND_SIZE = {"Travel": 620, "Software": 340, "Materials & supplies": 480, "Advertising": 900, "Recruiting": 450,
              "Office supplies": 140, "Fuel": 70, "Shipping": 60, "Meals": 45, "Phone & internet": 210}


def build_spend(ind: dict, people: dict, months: list[str]) -> dict:
    """A sample card program (the Card spend page). A stream of its own, so the ledger's draws
    are exactly what they were. It is not in the ledger and is never tied to it."""
    rnd = Rand(seed_of(sid(ind) + "-spend"))
    depts = [d["name"] for d in people.get("departments", [])][:6] or ["Operations"]
    holders = [(nm, depts[i % len(depts)], f"{4000 + rnd.int_between(0, 5999)}") for i, nm in enumerate(people_pool(rnd, 9))]
    tx = []
    for m in months[-12:]:
        for _ in range(rnd.int_between(14, 22)):
            shop, cat = rnd.pick(SPEND_SHOPS)
            who, dept, card = rnd.pick(holders)
            tx.append({"d": f"{m}-{rnd.int_between(1, 28):02d}", "amt": round(rnd.around(SPEND_SIZE[cat], 0.7), 2),
                       "merchant": shop, "cat": cat, "who": who, "dept": dept, "card": card,
                       "place": rnd.pick(SPEND_PLACES), "receipt": rnd.next() > 0.08})
    tx.sort(key=lambda r: r["d"])
    deck = [{"name": "Physical Card" if i % 3 else "Travel card", "who": nm, "last4": card, "physical": bool(i % 3),
             "limit": [2500, 5000, None, 10000][i % 4]} for i, (nm, _, card) in enumerate(holders)]
    deck += [{"name": "Virtual card", "who": holders[i][0], "last4": f"{1000 + rnd.int_between(0, 2999)}", "physical": False,
              "limit": 1000} for i in range(3)]
    return {"source": "Ramp", "through": tx[-1]["d"], "cards": {"active": len(holders), "total": len(deck)},
            "cardList": deck, "tx": tx}


def build_docs(ind: dict, rnd: Rand, units: list[dict]) -> dict:
    """A filing tree, not a pile.

    Matt, 2026-11-02: *"your documents section looks like shit. there are no
    folders....just documents...it looks horrible and unorganized"*. The first
    cut carried a count and eight recent filenames, so the page could only ever
    draw a list. A document system is believable when you can see the SHAPE of
    it: one folder scheme applied to every unit of work, counts that add up,
    and a date on each folder saying when anything last landed in it."""
    discs = DISCIPLINES[ind["id"]]
    folders = []
    total = 0
    for u in units:
        for d in discs:
            n = rnd.int_between(3, 160)
            total += n
            updated = f"2026-{rnd.int_between(6, 10):02d}-{rnd.int_between(1, 28):02d}"
            folders.append({
                "unit": u["id"], "unitName": u["short"] or u["name"],
                "disc": d, "n": n,
                "size": round2(n * rnd.around(1.8, 0.7)),          # MB
                "updated": updated,
                "docs": sample_docs(rnd, u["short"] or u["name"], d, updated, min(n, 6)),
            })
    # Company-level folders sit beside the units: the things that belong to the
    # business rather than to one piece of work.
    # named the way the profile names a legal entity (config "entity"), a label only
    whole = (ind.get("entity") or {}).get("one", "company").capitalize()
    for d in discs:
        n = rnd.int_between(40, 520)
        total += n
        updated = f"2026-{rnd.int_between(8, 10):02d}-{rnd.int_between(1, 28):02d}"
        folders.append({
            "unit": None, "unitName": whole, "disc": d, "n": n,
            "size": round2(n * rnd.around(1.8, 0.7)),
            "updated": updated,
            "docs": sample_docs(rnd, whole, d, updated, min(n, 6)),
        })

    recent = []
    for i in range(10):
        f = folders[rnd.int_between(0, len(folders) - 1)]
        kind = rnd.pick(DOC_KINDS.get(f["disc"], ["Document"]))
        when = f"2026-10-{rnd.int_between(10, 29):02d}"
        recent.append({
            # The name carries the SAME date as the filing. The first cut drew
            # the two separately, so a document filed on the 27th was named for
            # the 17th on the same row.
            "name": f"{f['unitName']} - {when} {kind}.pdf",
            "unit": f["unit"], "unitName": f["unitName"], "disc": f["disc"],
            "when": when,
            "by": person(rnd),
            "size": round2(rnd.around(2.4, 0.8)),
        })
    # Just filed is the folders' own newest filings (2026-12-04). It was drawn apart, so a
    # folder said "last filed Oct 26" beside one of its documents filed Oct 29, and the
    # folders' newest filings were missing from the list. The draws above stay: the stream is unmoved.
    newest = sorted((f for f in folders if f.get("docs")), key=lambda f: f["updated"], reverse=True)[:10]
    recent = [{**f["docs"][0], "unit": f["unit"], "unitName": f["unitName"], "disc": f["disc"]} for f in newest]

    return {
        "count": total,
        "sizeGb": round2(sum(f["size"] for f in folders) / 1024),
        "disciplines": discs,
        "folders": folders,
        "recent": recent,
    }


# ------------------------------------------------------------------- checks

def check(data: dict, ind: dict) -> None:
    """Refuse to write a file whose statements do not hold together."""
    # The funnel must narrow. A page that prints the word "funnel" over a
    # chart whose third bar is wider than its second is telling a prospect the
    # data is made up, so this refuses the file rather than shipping it.
    pipe = data["pipeline"]
    by_stage = []
    for st in pipe["stages"]:
        by_stage.append(sum(r["value"] for r in pipe["rows"] if r["stage"] == st))
    for a, b, na, nb in zip(by_stage, by_stage[1:], pipe["stages"], pipe["stages"][1:]):
        if b >= a:
            raise SystemExit(
                f"{ind['id']}: the funnel widens at {nb} ({b:,.0f} against {na} {a:,.0f})")

    # Every pipeline figure must stay out of the statements. A pursuit is not
    # revenue, and the one way that could silently stop being true is a future
    # edit that reads pipeline rows into a ledger line.
    if any(r.get("l") for r in pipe["rows"]):
        raise SystemExit(f"{ind['id']}: a pipeline row carries a statement line")
    if ind.get("pursuit"):
        # A company that chases customers: each is named once, never for one of its own
        # places, and what is open is less than a year of the revenue it already earns.
        names = [r["name"] for r in pipe["rows"]]
        year = sum(r["v"] for r in data["pl"] if r["l"] == "rev" and r["m"] in data["meta"]["months"][-12:])
        if (len({n.split(" ")[0] for n in names}) < len(names) or any(n.startswith(tuple(PLACES)) for n in names)
                or sum(r["value"] for r in pipe["rows"]) >= year):
            raise SystemExit(f"{ind['id']}: the pipeline repeats a customer, names a place of its own or outgrows revenue")

    if not ind.get("prospect") and sum(r["age"] > 120 for r in pipe["rows"]) * 2 >= len(pipe["rows"]):
        raise SystemExit(f"{ind['id']}: half its open deals are stalled past 120 days")
    if ind.get("pipelineDeals") and [sum(1 for r in pipe["rows"] if r["stage"] == st) for st in pipe["stages"]] != ind["pipelineDeals"]["open"]:
        raise SystemExit(f"{ind['id']}: the pipeline does not hold the deals its profile asks for")

    # Software: what the pipeline won in a month is the new ARR the products added that month.
    for m, total in new_arr(data["unitFacts"], data["meta"]["months"][-12:]).items():
        won = sum(c["value"] for c in pipe["closed"] if c["won"] and c["m"] == m)
        if abs(won - total) > 0.011:
            raise SystemExit(f"{ind['id']}: deals won in {m} ({won:,.2f}) are not its new ARR ({total:,.2f})")

    # Each department is run by its trade's head, never "<department> lead" (2026-12-07).
    if not ind.get("prospect") and ind["id"] in HEADS:
        hr = data["people"]["hr"]
        titles = {r["t"] for r in hr["roster"]}
        if any(h not in titles for h, _ in HEADS[ind["id"]].values())                 or any("senior senior" in i["what"].lower() for i in hr["inbox"]):
            raise SystemExit(f"{ind['id']}: a department lacks its head's title, or a senior is made senior again")
        carded = {c["id"] for c in hr["attendance"]["cards"]}
        if any(r["t"] in HOURLY_TITLES and r["id"] not in carded for r in hr["roster"]):
            raise SystemExit(f"{ind['id']}: someone paid by the hour has no time card")

    # A company's books are its units' books: where every company has a unit, each company's
    # revenue and cost of revenue are what its own units carry, month by month.
    ent_of = {u["id"]: u["entity"] for u in data["units"]}
    if {e["id"] for e in data["entities"]} <= set(ent_of.values()):
        gap: dict[tuple, float] = {}
        for r in data["pl"]:
            if r["l"] in ("rev", "cor"):
                gap[(r["m"], r["e"], r["l"])] = gap.get((r["m"], r["e"], r["l"]), 0.0) + r["v"]
        for r in data["unitFacts"]:
            if r["k"] in ("rev", "cor"):
                key = (r["m"], ent_of[r["u"]], r["k"])
                gap[key] = gap.get(key, 0.0) - r["v"]
        off = [k for k, v in gap.items() if abs(v) > 0.02]
        if off:
            raise SystemExit(f"{ind['id']}: {len(off)} company months where the ledger and the units disagree, first {off[0]}")

    # ARR rolls forward: this month's is last month's plus new less churned, to the cent, and
    # over the whole extract it is the revenue recognised (never more than 15% off in a month).
    if ind["id"] == "tech":
        fact = {(r["m"], r["u"], r["k"]): r["v"] for r in data["unitFacts"]}
        months = data["meta"]["months"]
        for u in data["units"]:
            get = lambda m, k: fact[(m, u["id"], k)]
            for a, b in zip(months, months[1:]):
                if abs(get(b, "arr") - (get(a, "arr") + get(b, "newArr") - get(b, "churn"))) > 0.011:
                    raise SystemExit(f"{ind['id']}: {u['id']} ARR in {b} is not last month's plus new less churned")
            booked, earned = sum(get(m, "arr") for m in months) / 12, sum(get(m, "rev") for m in months)
            if abs(booked - earned) > earned * 0.002 or any(abs(get(m, "arr") / 12 / get(m, "rev") - 1) > 0.15 for m in months):
                raise SystemExit(f"{ind['id']}: {u['id']} ARR has left the revenue it is recognised as")

    # Cohorts: one starts at the new-customer share of the month's new ARR, only ever shrinks,
    # and together they lose no more in a month than the churn the product books.
    if "cohorts" in data:
        fact = {(r["m"], r["u"], r["k"]): r["v"] for r in data["unitFacts"]}
        mi = {m: i for i, m in enumerate(data["meta"]["months"])}
        lost: dict[tuple, float] = {}
        for c in data["cohorts"]:
            if abs(c["kept"][0] - fact[(c["m"], c["u"], "newArr")] * NEW_LOGOS) > 0.01 or len(c["kept"]) != len(mi) - mi[c["m"]]:
                raise SystemExit(f"{ind['id']}: the {c['m']} cohort of {c['u']} does not start at its month's new customers")
            for a in range(1, len(c["kept"])):
                if c["kept"][a] > c["kept"][a - 1] or c["kept"][a] < 0:
                    raise SystemExit(f"{ind['id']}: the {c['m']} cohort of {c['u']} grows or goes below nothing")
                key = (data["meta"]["months"][mi[c["m"]] + a], c["u"])
                lost[key] = lost.get(key, 0.0) + c["kept"][a - 1] - c["kept"][a]
        over = [k for k, v in lost.items() if v > fact[(k[0], k[1], "churn")] + 0.05]
        if over:
            raise SystemExit(f"{ind['id']}: cohorts lose more than the product churned in {len(over)} months, first {over[0]}")

    # HR: a span of control a person could hold, and a licence only on a job that carries it.
    hr = data["people"]["hr"]
    span: dict[str, int] = {}
    for r in hr["roster"]:
        if r["mgr"]:
            span[r["mgr"]] = span.get(r["mgr"], 0) + 1
    dept_at = {d["name"]: i for i, d in enumerate(data["people"]["departments"])}
    title = {r["n"]: r["t"] for r in hr["roster"]}
    wrong = [e for e in hr["compliance"]["expiring"]
             if e["c"] not in certs_of(ind["id"], dept_at[e["d"]], title[e["n"]])]
    if max(span.values(), default=0) > 20 or wrong:   # ponytail: a four-person studio has no managers
        raise SystemExit(f"{ind['id']}: a manager has {max(span.values(), default=0)} direct reports, "
                         f"or a licence sits on the wrong job ({wrong[:1]})")

    pl, bs = data["pl"], data["bs"]
    for month in data["meta"]["months"]:
        a = sum(r["v"] for r in bs if r["m"] == month and r["l"] in
                ("cash", "ar", "inv", "oca", "fa", "ooa"))
        le = sum(r["v"] for r in bs if r["m"] == month and r["l"] in
                 ("ap", "accr", "cd", "ltd", "ocl", "cap", "re", "cy"))
        if abs(a - le) > 1.0:
            raise SystemExit(f"{ind['id']} {month}: balance sheet out by {a - le:,.2f}")
        if sum(r["v"] for r in bs if r["m"] == month and r["l"] == "cash") <= 0:
            raise SystemExit(f"{ind['id']} {month}: cash went negative")

        rev = sum(r["v"] for r in pl if r["m"] == month and r["l"] == "rev")
        urev = sum(f["v"] for f in data["unitFacts"] if f["m"] == month and f["k"] == "rev")
        if abs(rev - urev) > 1.0:
            raise SystemExit(f"{ind['id']} {month}: units sum to {urev:,.2f}, revenue is {rev:,.2f}")

        cor = sum(r["v"] for r in pl if r["m"] == month and r["l"] == "cor")
        ucor = sum(f["v"] for f in data["unitFacts"] if f["m"] == month and f["k"] == "cor")
        if abs(cor - ucor) > 1.0:
            raise SystemExit(f"{ind['id']} {month}: units carry {ucor:,.2f} of cost, the statement has {cor:,.2f}")

        for line, formula in (("gp", ("rev", "cor")), ("ebitda", ("gp", "oh"))):
            got = sum(r["v"] for r in pl if r["m"] == month and r["l"] == line)
            want = (sum(r["v"] for r in pl if r["m"] == month and r["l"] == formula[0])
                    - sum(r["v"] for r in pl if r["m"] == month and r["l"] == formula[1]))
            if abs(got - want) > 1.0:
                raise SystemExit(f"{ind['id']} {month}: {line} is {got:,.2f}, should be {want:,.2f}")

    # A file that reads as generated (2026-12-04): two units with one name, a crew that fits
    # the name list and still shares a surname, statement lines all growing at one rate, a
    # job number whose year is not the year the job goes on site.
    one_staff(data)
    names = [u.get("short") or u["name"] for u in data["units"]]
    if any("".join(c for c in u.get("short", "") if c.isdigit()) not in u["name"] for u in data["units"]):
        raise SystemExit(f"{ind['id']}: a unit's short name carries a number its full name does not")
    if len(set(names)) < len(names):
        raise SystemExit(f"{ind['id']}: two units share a name ({sorted(n for n in set(names) if names.count(n) > 1)})")
    crew = sorted({u["owner"] for u in data["units"] if u.get("owner")})
    if len(crew) <= len(LAST) and len({o.split(" ")[-1] for o in crew}) < len(crew):
        raise SystemExit(f"{ind['id']}: two of the crew share a surname ({crew})")
    months = data["meta"]["months"]
    this = [m for m in months if m[:4] == months[-1][:4]]
    last = [f"{int(m[:4]) - 1}{m[4:]}" for m in this]
    if set(last) <= set(months):
        grew = {l: sum(r["v"] for r in pl if r["l"] == l and r["m"] in this)
                / sum(r["v"] for r in pl if r["l"] == l and r["m"] in last) for l in ("rev", "oh", "dep")}
        if min(abs(grew["oh"] - grew["rev"]), abs(grew["dep"] - grew["rev"])) < 0.001:
            raise SystemExit(f"{ind['id']}: overhead or depreciation grows at revenue's own rate ({grew})")
    if ind["id"] == "construction":
        for u in data["units"]:
            first = months[u["start"] + 1] if u["start"] + 1 >= 0 else u["started"]
            if u["id"][:2] != u["started"][2:4] or u["started"] != first:
                raise SystemExit(f"{u['id']}: the job number's year is not its start ({u['started']}, on site {first})")

    # A contract is one set of figures: its value never moves, what it has earned only
    # rises, never past its value, and rises by exactly the revenue it booked.
    if ind["id"] == "construction":
        months = data["meta"]["months"]
        by = {(f["u"], f["k"], f["m"]): f["v"] for f in data["unitFacts"]}
        for u in data["units"]:
            uid = u["id"]
            for a, b in zip(months, months[1:]):
                grew = by[(uid, "earned", b)] - by[(uid, "earned", a)]
                if by[(uid, "contract", a)] != by[(uid, "contract", b)] or abs(grew - by[(uid, "rev", b)]) > 0.02:
                    raise SystemExit(f"{uid} {b}: the contract moved, or earned {grew:,.2f} on {by[(uid, 'rev', b)]:,.2f} of revenue")
            if by[(uid, "earned", months[-1])] > by[(uid, "contract", months[-1])] + 0.02:
                raise SystemExit(f"{uid}: earned more than the contract")

# ------------------------------------------------------------------ summary

def summarise(data: dict, ind: dict) -> dict:
    """One small card's worth of a company, for the front door.

    The chooser draws every world before any of their extracts are loaded, so
    the figure on each card is computed here instead. It duplicates a little of
    the app's KPI arithmetic, which is why the probe asserts that every card
    matches what that industry's own KPI returns once loaded: a duplicated
    number that nothing checks is a number that will drift.
    """
    months = data["meta"]["months"]
    last = months[-1]
    year = last[:4]
    ytd = [m for m in months if m[:4] == year]

    def fact_at(key, month=last):
        return round2(sum(f["v"] for f in data["unitFacts"]
                          if f["m"] == month and f["k"] == key))

    def fact_sum(key, window):
        w = set(window)
        return round2(sum(f["v"] for f in data["unitFacts"]
                          if f["m"] in w and f["k"] == key))

    kind = ind["id"]
    if kind == "construction":
        open_ids = {u["id"] for u in data["units"] if u["status"] != "Complete"}
        value = round2(sum(f["v"] for f in data["unitFacts"]
                           if f["m"] == last and f["u"] in open_ids and f["k"] == "contract")
                       - sum(f["v"] for f in data["unitFacts"]
                             if f["m"] == last and f["u"] in open_ids and f["k"] == "earned"))
        fmt = "usd"
    elif kind == "education":
        value, fmt = fact_at("enrolled"), "num"
    elif kind == "retail" and ind.get("online"):   # what an order is worth: sales over the visitors who bought
        orders = sum((next((g["v"] for g in data["unitFacts"] if g["m"] == t["m"] and g["u"] == t["u"] and g["k"] == "conv"), 0)) / 100 * t["v"]
                     for t in data["unitFacts"] if t["k"] == "traffic" and t["m"] in ytd)
        value, fmt = (round2(fact_sum("sales", ytd) / orders) if orders else 0.0), "usdExact"
    elif kind == "retail":
        sqft = fact_at("sqft")
        annual = 12 / max(1, len(ytd))
        value = round2(fact_sum("rev", ytd) * annual / sqft) if sqft else 0.0
        fmt = "usdExact"
    elif kind == "industrial":
        num = den = 0.0
        for u in data["units"]:
            oee = next((f["v"] for f in data["unitFacts"]
                        if f["m"] == last and f["u"] == u["id"] and f["k"] == "oee"), None)
            avl = next((f["v"] for f in data["unitFacts"]
                        if f["m"] == last and f["u"] == u["id"] and f["k"] == "hoursAvl"), 0)
            if oee is None:
                continue
            num += oee * avl
            den += avl
        value, fmt = (round2(num / den) if den else 0.0), "pct"
    elif kind == "restaurants":
        sales = fact_sum("sales", ytd)
        value = round2((fact_sum("foodUsd", ytd) + fact_sum("laborUsd", ytd)) / sales * 100) if sales else 0.0
        fmt = "pct"
    elif kind == "healthcare":
        value, fmt = fact_sum("visits", ytd), "num"
    elif kind == "econdev":
        value, fmt = fact_at("capex"), "usd"
    elif kind == "logistics":
        miles = fact_sum("miles", ytd)
        value = round2(fact_sum("rev", ytd) / miles) if miles else 0.0
        fmt = "usdExact"
    else:
        value, fmt = fact_at("arr"), "usd"

    return {
        "id": ind["id"],
        "name": ind["name"],
        "short": ind["short"],
        "company": ind["company"],
        "brand": ind["brand"],
        "tagline": ind["tagline"],
        "collection": ind["unit"]["collection"],
        "unit": ind["unit"]["one"],
        "many": ind["unit"]["many"],
        "units": len(data["units"]),
        "entities": len(data["entities"]),
        "metric": ind["headline"]["metric"],
        "label": ind["headline"]["label"],
        "value": value,
        "fmt": fmt,
        "spark": [round2(sum(r["v"] for r in data["pl"] if r["m"] == m and r["l"] == "rev"))
                  for m in months[-12:]],
        "connected": sorted({c for v in ind["connected"].values()
                             for c in (v if isinstance(v, list) else ([v] if v else []))}),
    }


# --------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="one industry id")
    args = ap.parse_args()

    product = json.loads((ROOT / "config" / "product.json").read_text())
    inds = json.loads((ROOT / "config" / "industries.json").read_text())["industries"]
    OUT.mkdir(parents=True, exist_ok=True)
    cards = []

    for ind in inds:
        if args.only and ind["id"] != args.only:
            continue
        if ind.get("hidden"):   # an engine profile for prospect builds, never a demo world
            continue
        lift = 0.0
        for _attempt in range(6):
            try:
                data = build(ind, product, lift)
                break
            except NeedLift as need:
                lift = need.amount
        else:
            raise SystemExit(f"{ind['id']}: could not find an opening equity that keeps cash positive")
        path = OUT / f"{ind['id']}.json"
        path.write_text(json.dumps(data, separators=(",", ":")))
        rev = sum(r["v"] for r in data["pl"]
                  if r["l"] == "rev" and r["m"][:4] == "2026" and r["m"] <= "2026-09")
        cards.append(summarise(data, ind))
        print(f"{ind['id']:13s} {len(data['units']):3d} units  "
              f"{len(data['pl']) + len(data['bs']) + len(data['unitFacts']):6d} facts  "
              f"YTD revenue {rev / 1e6:7.2f}M  {path.stat().st_size / 1024:6.0f} KB")

    if not args.only:
        summary = OUT / "summary.json"
        summary.write_text(json.dumps({"industries": cards}, separators=(",", ":")))
        print(f"summary       {len(cards)} cards  {summary.stat().st_size / 1024:6.1f} KB")


if __name__ == "__main__":
    main()
