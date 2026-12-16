#!/usr/bin/env python3
"""The `stays` block a host's Hub reads (src/js/pages/stays.js): the rentals, and every booking with its dates
and its money. A booking system's reader fills it from the client's own account. `sample()` fills it with
invented bookings, so a host's shell shows the pages before anything is connected.

    {"source", "asOf", "sample", "title", "unit", "unitOne", "unitTitle",
     "properties": [{"id", "name", "detail", "base", "photo"?}],
     "bookings":   [{"id", "p", "guest", "ch", "in", "out", "gross", "fee", "payout", "status"}]}

A guest is a first name and a last initial, never more. A photo is a file inside the build (img/...) or an
embedded image, never an address somewhere else.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

FIRST = ["June", "Blake", "Carmen", "Pete", "Ruth", "Zane", "Isaac", "Drew", "Marco", "Kofi", "Lila", "Nora", "Owen",
         "Tessa", "Ravi", "Maya", "Cole", "Anika", "Jonah", "Priya", "Felix", "Greta", "Hugo", "Ines", "Wes", "Dana"]
SEASON = [0.62, 0.66, 0.9, 0.96, 1.0, 1.22, 1.3, 1.16, 0.94, 0.9, 0.7, 0.72]   # a beach market: spring break and summer


def sample(properties: list[dict], as_of: str, seed: int = 7, months_back: int = 24, days_ahead: int = 75) -> dict:
    """Invented bookings for these rentals: [{"id", "name", "detail", "base"}], through `as_of` and a little ahead."""
    rnd = random.Random(seed)
    today = date.fromisoformat(as_of)
    start = (today.replace(day=1) - timedelta(days=months_back * 30)).replace(day=1)
    bookings, n = [], 0
    for p in properties:
        d = start
        while d < today + timedelta(days=days_ahead):
            s = SEASON[d.month - 1]
            ahead = (d - today).days
            # how likely the next night is taken: the season, a little growth, and thinner the further ahead it is
            want = min(0.9, 0.5 * s * (1.0 + 0.06 * ((d - start).days / 365)))
            if ahead > 0:
                want *= max(0.12, 1 - ahead / (days_ahead * 0.9))
            if rnd.random() > want:
                d += timedelta(days=rnd.choice([1, 1, 2, 3]))
                continue
            nights = rnd.choice([2, 2, 3, 3, 3, 4, 4, 5, 6, 7])
            out = d + timedelta(days=nights)
            nightly = p["base"] * (0.9 + 0.32 * s) * (1.12 if d.weekday() in (4, 5) else 1.0) * (1.0 + 0.04 * ((d - start).days / 365))
            gross = round(nightly * nights + rnd.choice([85, 95, 110]), 2)
            ch = rnd.choices(["Airbnb", "Vrbo", "Direct"], [0.62, 0.26, 0.12])[0]
            fee = round(gross * {"Airbnb": 0.03, "Vrbo": 0.08, "Direct": 0.029}[ch], 2)
            n += 1
            cancelled = ahead < -20 and rnd.random() < 0.035
            bookings.append({"id": f"S{n:04d}", "p": p["id"], "guest": f"{rnd.choice(FIRST)} {rnd.choice('ABCDFGHJKLMPRSTVW')}.",
                             "ch": ch, "in": d.isoformat(), "out": out.isoformat(), "gross": gross, "fee": fee,
                             "payout": round(gross - fee, 2), "status": "cancelled" if cancelled else "booked"})
            d = out if not cancelled else d + timedelta(days=1)
    return {"source": "Sample", "asOf": as_of, "sample": True, "title": "Rentals", "unit": "rentals", "unitOne": "Rental",
            "unitTitle": "Rentals", "properties": properties, "bookings": bookings}


# ---- the books beside the bookings -----------------------------------------------------------------------------
# A host's ledger records each payout from the booking site: what the guest paid (rent, cleaning), what the site
# kept (its fee) and what reached the bank. A booking system records each booking. `tie()` lays one over the other,
# so the Rentals pages can say which bookings the books have, which they do not, and what the site kept.
import re
from itertools import combinations

KINDS = [("fee", re.compile(r"(host|channel|booking|service|airbnb|vrbo)[^,]*\bfees?\b", re.I)),
         ("manage", re.compile(r"manage?ment (income|fees?)", re.I)),
         ("clean", re.compile(r"clean", re.I)),
         ("rent", re.compile(r"(rental|rent|lodging|booking|vacation)[^,]*(income|revenue|payout)", re.I))]


def kind_of(account: str, named: dict | None = None, income: bool | None = None) -> str:
    """Which part of a payout a ledger account holds: rent, clean, fee, manage (income from managing someone
    else's rental, which is not a booking of the host's own) or nothing. A client's settings can name its own."""
    leaf = account.split(":")[-1].strip()
    for k, names in (named or {}).items():
        if leaf.lower() in [str(n).lower() for n in names]:
            return k
    for k, rx in KINDS:
        # what the site kept is a cost, the rest is income: "Cleaning" the expense is not cleaning the guest paid
        if rx.search(leaf) and (income is None or income == (k != "fee")):
            return k
    return ""


def payouts_from_detail(report: dict, named: dict | None = None) -> list[dict]:
    """QuickBooks' Profit and Loss Detail (columns tx_date, txn_type, name, memo, split_acc, subt_nat_amount), one
    row per transaction that touches a rental account: [{"id", "d", "bank", "rent", "clean", "fee", "manage"}]."""
    out: dict[str, dict] = {}

    def walk(rows: dict, section: str, top: str = ""):
        for x in rows.get("Row") or []:
            head = (x.get("Header") or {}).get("ColData") or [{}]
            sec = head[0].get("value") or section
            cells = x.get("ColData")
            if cells and x.get("type") == "Data" and len(cells) >= 6:
                k = kind_of(section, named, income="income" in top.lower())
                if k:
                    try:
                        v = float(cells[5].get("value") or 0)
                    except ValueError:
                        v = 0.0
                    tid = f"{cells[1].get('value')}:{cells[1].get('id') or cells[0].get('value')}"
                    p = out.setdefault(tid, {"id": tid, "d": cells[0].get("value") or "", "bank": "", "rent": 0.0, "clean": 0.0, "fee": 0.0, "manage": 0.0})
                    p[k] = round(p[k] + v, 2)
                    split = cells[4].get("value") or ""
                    if split and not split.startswith("-"):
                        p["bank"] = split
            if x.get("Rows"):
                # QuickBooks nests Income and Expenses under one outer heading: the nearest of them is the side
                walk(x["Rows"], sec, sec if re.fullmatch(r"(other )?(income|expenses?)|cost of goods sold", sec.strip(), re.I) else top)
    walk(report.get("Rows") or {}, "")
    return sorted((p for p in out.values() if p["d"]), key=lambda p: (p["d"], p["id"]))


def _squeeze(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def tie(stays: dict, payouts: list[dict], source: str = "QuickBooks Online", early: int = 2, late: int = 6) -> dict:
    """Lay the ledger's payouts over the bookings. A payout matches a booking when what the guest paid is the same
    to the dollar and the payout landed from `early` days before check-in to `late` days after (a booking site pays
    the day after check-in). A payout can cover two or three bookings. A matched booking takes its fee and payout
    from the books when the booking system did not record them. Returns the `books` block and writes it to stays."""
    props = stays.get("properties") or []
    unit_of = {}
    for p in payouts:
        bank = _squeeze(p.get("bank") or "")
        unit_of[p["id"]] = next((x["id"] for x in props if _squeeze(x["name"]) and _squeeze(x["name"]) in bank), "")
    own = [p for p in payouts if round(p["rent"] + p["clean"], 2) > 0]
    through = max((p["d"] for p in own), default="")
    live = [b for b in stays.get("bookings") or [] if b.get("status") != "cancelled" and (b.get("gross") or 0) > 0]
    free = {b["id"]: b for b in live}
    took: dict[str, list[dict]] = {}

    def near(p, b):
        gap = (date.fromisoformat(p["d"]) - date.fromisoformat(b["in"])).days
        return -early <= gap <= late and (not unit_of[p["id"]] or unit_of[p["id"]] == b["p"])

    for size in (1, 2, 3):
        for p in own:
            if p["id"] in took:
                continue
            amount = round(p["rent"] + p["clean"], 2)
            pool = sorted((b for b in free.values() if near(p, b) and b["gross"] <= amount + 1),
                          key=lambda b: abs((date.fromisoformat(p["d"]) - date.fromisoformat(b["in"])).days - 1))[:12]
            hit = next((c for c in combinations(pool, size) if abs(sum(b["gross"] for b in c) - amount) <= 1.0), None)
            if hit:
                took[p["id"]] = list(hit)
                for b in hit:
                    free.pop(b["id"])
    by_id = {p["id"]: p for p in own}
    for pid, bs in took.items():
        p, total = by_id[pid], sum(b["gross"] for b in bs) or 1
        for b in bs:
            b["paid"] = p["d"]
            if b.get("fee") is None:
                b["fee"] = round(p["fee"] * b["gross"] / total, 2)
                b["payout"] = round(b["gross"] - b["fee"], 2)
    months: dict[str, dict] = {}

    def row(m):
        return months.setdefault(m, {"m": m, "booked": 0.0, "income": 0.0, "fees": 0.0, "manage": 0.0})
    for p in payouts:
        r = row(p["d"][:7])
        r["income"] += p["rent"] + p["clean"]
        r["fees"] += p["fee"]
        r["manage"] += p["manage"]
    for b in live:   # a booking counts in the month its payout landed, or was due: the day after check-in
        due = b.get("paid") or (date.fromisoformat(b["in"]) + timedelta(days=1)).isoformat()
        if through and due <= through and due[:7] in months or b.get("paid"):
            row(due[:7])["booked"] += b["gross"]
    name = {x["id"]: x["name"] for x in props}
    cut = (date.fromisoformat(through) - timedelta(days=late)).isoformat() if through else ""
    first = min((p["d"] for p in own), default="")
    books = {"source": source, "through": through, "payouts": len(own), "matched": len(took),
             "months": [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in months[m].items()} for m in sorted(months)],
             "openPayouts": [{"d": p["d"], "amount": round(p["rent"] + p["clean"], 2), "fee": p["fee"], "unit": name.get(unit_of[p["id"]], "")}
                             for p in own if p["id"] not in took][-80:],
             "openBookings": [b["id"] for b in sorted(free.values(), key=lambda b: b["in"]) if first and first <= b["in"] <= cut][-80:]}
    stays["books"] = books
    return books


def profit_by_unit(stays: dict, by_class: list[dict]) -> dict:
    """The ledger's statement by class, each class laid on the rental it names ("Cedar Point 12" is Cedar Point).
    A class that names no rental (a management arm, an office) keeps its own name and no rental."""
    props = stays.get("properties") or []
    rows = []
    for c in by_class:
        sq = _squeeze(c["name"])
        hit = next((p["id"] for p in sorted(props, key=lambda p: -len(_squeeze(p["name"]))) if _squeeze(p["name"]) and _squeeze(p["name"]) in sq), "")
        rows.append({"p": hit, "name": c["name"], "months": c["months"]})
    return {"source": "QuickBooks Online", "by": "class", "rows": rows}


# ---- a whole invented host, for the public demo ----------------------------------------------------------------
DEMO_RENTALS = [
    {"id": "LH", "name": "Lantern Hill Cottage", "detail": "3 bedrooms, sleeps 7, a block from the harbor", "base": 285.0},
    {"id": "PR", "name": "Pelican Row 3B", "detail": "2 bedrooms, sleeps 5, second-floor walk-up", "base": 190.0},
    {"id": "ML", "name": "The Marsh Loft", "detail": "1 bedroom, sleeps 3, above the old chandlery", "base": 148.0},
    {"id": "CP", "name": "Cedar Point House", "detail": "4 bedrooms, sleeps 10, deck and fire pit", "base": 395.0},
    {"id": "DF", "name": "Driftwood Flats 12", "detail": "Studio, sleeps 2, steps from the pier", "base": 118.0},
]
# what each rental costs to hold each month: mortgage interest, association, taxes and insurance, utilities
DEMO_FIXED = {"LH": (1840, 420, 610, 255), "PR": (1210, 560, 395, 215), "ML": (880, 0, 330, 190),
              "CP": (2360, 310, 740, 345), "DF": (690, 480, 260, 160)}


def demo(as_of: str = "2026-12-15", seed: int = 41) -> dict:
    """The public demo's whole invented host: five rentals, about fourteen months of bookings with cancellations of
    every kind, the payouts the ledger would hold for them (a few with no booking, two of one cent), and the ledger's
    profit by rental. Returns the `stays` block with `books` and `profit` already laid in. Every name, guest and
    amount is made up."""
    rnd = random.Random(seed)
    today = date.fromisoformat(as_of)
    st = sample([dict(p) for p in DEMO_RENTALS], as_of, seed=seed, months_back=13)
    st["source"], st["title"] = "Sample bookings", "Rentals"
    bks = st["bookings"]
    past = [b for b in bks if date.fromisoformat(b["out"]) < today - timedelta(days=21)]
    # the sample cancels a few at random; make sure every kind is there: a fee kept, listed but nothing paid, zero
    for b in bks:
        if b["status"] == "cancelled":
            b["status"] = "booked"
    for k, b in enumerate(past[7::19]):
        b["status"] = "cancelled"
        kind = k % 3
        if kind == 0:       # the guest cancelled late and the host kept a fee
            b["payout"] = round(b["gross"] * rnd.choice([0.25, 0.3, 0.5]), 2)
            b["fee"] = round(b["payout"] * 0.03, 2)
            b["kept"] = True
        elif kind == 1:     # listed, never paid
            b["fee"], b["payout"] = 0.0, 0.0
        else:               # a hold that never carried money
            b["gross"] = b["fee"] = b["payout"] = 0.0
    for b in bks:           # a booking site that did not send its fee on some direct bookings: the books will fill it in
        if b["status"] == "booked" and b["ch"] == "Direct" and rnd.random() < 0.5:
            b["fee"] = b["payout"] = None
    name = {p["id"]: p["name"] for p in st["properties"]}
    payouts, n = [], 0

    def pay(d, p, rent, clean, fee, manage=0.0):
        nonlocal n
        n += 1
        payouts.append({"id": f"JE{n:04d}", "d": d, "bank": f"Payouts - {name[p]}" if p else "Payouts - other", "rent": round(rent, 2),
                        "clean": round(clean, 2), "fee": round(fee, 2), "manage": round(manage, 2)})
    live = [b for b in bks if b["status"] == "booked" and b["gross"] > 0 and date.fromisoformat(b["in"]) < today]
    changed = {b["id"] for b in live[20::37]}      # a reservation changed after it was booked: the payout differs
    unpaid = {b["id"] for b in live[11::29]}       # booked, and no payout in the books
    for b in live:
        if b["id"] in unpaid:
            continue
        land = (date.fromisoformat(b["in"]) + timedelta(days=1)).isoformat()
        fee = b["fee"] if b["fee"] is not None else round(b["gross"] * 0.03, 2)
        amount = b["gross"] + (rnd.choice([-1, 1]) * rnd.choice([45, 60, 120]) if b["id"] in changed else 0)
        pay(land, b["p"], amount - 95, 95, fee)
    for b in bks:
        if b.get("kept"):                          # the fee a cancelled guest still paid lands in the books alone
            pay((date.fromisoformat(b["in"]) + timedelta(days=1)).isoformat(), b["p"], b["payout"], 0.0, b["fee"])
    pay("2026-03-04", "", 0.01, 0.0, 0.0)          # rounding left by the booking site
    pay("2026-08-19", "", 0.01, 0.0, 0.0)
    for m in range(1, 13):                         # income from looking after a friend's rental, not these bookings
        pay(f"2026-{m:02d}-28", "", 0.0, 0.0, 0.0, manage=round(rnd.choice([310, 340, 360]), 2))
    payouts = [p for p in payouts if p["d"] <= as_of]
    payouts.sort(key=lambda p: (p["d"], p["id"]))
    tie(st, payouts, source="Sample books")
    months = sorted({p["d"][:7] for p in payouts})
    rows = []
    for pid in name:
        ms, (mort, assoc, tax, util) = {}, DEMO_FIXED[pid]
        for m in months:
            inc = sum(p["rent"] + p["clean"] for p in payouts if p["d"][:7] == m and p["bank"].endswith(name[pid]))
            fee = sum(p["fee"] for p in payouts if p["d"][:7] == m and p["bank"].endswith(name[pid]))
            if not inc:
                continue
            cost = mort + assoc + tax + util * rnd.uniform(0.9, 1.15) + fee + inc * 0.07 + rnd.choice([0, 0, 0, 140, 380])
            ms[m] = {"income": round(inc, 2), "costs": round(cost, 2), "net": round(inc - cost, 2)}
        rows.append({"name": name[pid], "months": ms})
    ms = {m: {"income": round(sum(p["manage"] for p in payouts if p["d"][:7] == m), 2), "costs": 120.0} for m in months}
    rows.append({"name": "Harborlight Management", "months": {m: {**v, "net": round(v["income"] - v["costs"], 2)} for m, v in ms.items() if v["income"]}})
    st["profit"] = profit_by_unit(st, rows)
    st["profit"]["source"] = "Sample books"
    for b in bks:
        b.pop("kept", None)
    return st
