#!/usr/bin/env python3
"""Subscription and vendor audit, straight from bank and card exports.

Point it at a year or two of raw exports and it finds every recurring
charge, then lists what to act on:

  duplicate plans      two subscriptions to the same tool
  double charges       the same charge twice within a few days
  price rises          a subscription that costs more than a year ago
  renewals coming up   annual or quarterly charges due soon
  overlaps             two active tools in the same category
  new this quarter     recurring charges that started recently
  unknown payees       recurring charges nobody has named yet

Outputs (in --out):
  report.html / report.md   one-page audit with the action list
  owner_email.txt           draft note to the owner
  subscriptions.csv         every recurring charge, cadence, price history
  vendor_spend.csv          spend by vendor, last 12 months vs the 12 before
  actions.csv               the action list with dollars at stake
  ai_review_prompt.md       the AI step: paste into ChatGPT to name unknown
                            payees and draft cancellation or refund notes

Design rule, same as the month-end report: the script computes every
number. ChatGPT names payees and drafts words, and never changes a number.

Standard library only. Reuses the parsing in bva.py (same folder).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import bva  # noqa: E402

ZERO = Decimal("0")
CENT = Decimal("0.01")

# Categories that are not software tools: two of these is normal, not an overlap.
NOT_TOOLS = {"Unknown", "Contractors", "Advertising", "Professional fees", "Rent & coworking",
             "Payroll", "Bank fees", "Meals", "Travel", "Equipment", "Insurance", "Utilities"}

# cadence name: (typical days, tolerance in days, charges per year, min charges)
CADENCES = {
    "weekly": (7, 2, 52, 4),
    "monthly": (30.4, 5, 12, 3),
    "quarterly": (91, 10, 4, 3),
    "annual": (365, 20, 1, 2),
}


# --------------------------------------------------------------------------
# Vendors and series
# --------------------------------------------------------------------------

@dataclass
class VendorRule:
    pattern: str
    vendor: str
    category: str


def load_vendors(path: Path | None) -> list[VendorRule]:
    if not path or not path.exists():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [VendorRule(r["pattern"].strip(), r["vendor"].strip(), r["category"].strip())
                for r in csv.DictReader(f) if r.get("pattern", "").strip()]


def series_key(description: str) -> str:
    """The description with reference numbers removed: one key per plan."""
    words = [w for w in description.upper().split() if not any(c.isdigit() for c in w)]
    return " ".join(words).strip(" *-#") or description.upper()


def guess_vendor(description: str) -> str:
    key = series_key(description)
    for prefix in ("SQ *", "TST* ", "PAYPAL *", "PP*"):
        if key.startswith(prefix):
            key = key[len(prefix):]
    head = key.split("*")[0].strip()
    return (head if len(head) >= 3 else key).title()


def name_vendor(description: str, vendors: list[VendorRule]) -> tuple[str, str, bool]:
    desc = description.upper()
    for v in vendors:
        if v.pattern.upper() in desc:
            return v.vendor, v.category, True
    return guess_vendor(description), "Unknown", False


@dataclass
class Series:
    key: str
    vendor: str
    category: str
    known: bool
    charges: list[bva.Txn] = field(default_factory=list)
    double_charges: list[tuple[bva.Txn, bva.Txn]] = field(default_factory=list)
    cadence: str = ""            # weekly | monthly | quarterly | annual | ""
    stable: bool = False         # amount steady enough to call it a subscription
    status: str = ""             # active | stopped
    interval: float = 0.0
    current: Decimal = ZERO
    year_ago: Decimal | None = None
    first: Decimal = ZERO
    changes: list[tuple[dt.date, Decimal, Decimal]] = field(default_factory=list)
    next_date: dt.date | None = None
    started: dt.date | None = None
    last12: Decimal = ZERO

    @property
    def recurring(self) -> bool:
        return bool(self.cadence)

    @property
    def kind(self) -> str:
        if not self.cadence:
            return "one-off"
        return "subscription" if self.stable else "regular, amount varies"

    @property
    def annual_cost(self) -> Decimal:
        if self.status != "active":
            return ZERO
        if self.stable:
            return (self.current * CADENCES[self.cadence][2]).quantize(CENT)
        return self.last12


def spend(t: bva.Txn) -> Decimal:
    return -t.amount


def classify(s: Series, as_of: dt.date) -> None:
    charges = sorted(s.charges, key=lambda t: (t.date, t.source, t.row))
    # Same amount within 3 days in one plan = a likely double charge.
    clean: list[bva.Txn] = []
    for t in charges:
        if clean and t.amount == clean[-1].amount and (t.date - clean[-1].date).days <= 3:
            s.double_charges.append((clean[-1], t))
            continue
        clean.append(t)
    s.started = clean[0].date
    year_start = as_of - dt.timedelta(days=365)
    s.last12 = sum((spend(t) for t in charges if t.date > year_start), ZERO)
    if len(clean) < 2:
        return
    gaps = [(b.date - a.date).days for a, b in zip(clean, clean[1:])]
    med = statistics.median(gaps)
    for name, (days, tol, _, min_n) in CADENCES.items():
        if abs(med - days) <= tol and len(clean) >= min_n:
            fit = sum(1 for g in gaps if abs(g - days) <= tol * 2) / len(gaps)
            if fit >= 0.75:
                s.cadence, s.interval = name, med
                break
    if not s.cadence:
        return
    amounts = [spend(t) for t in clean]
    # A subscription charges a set price: at most two prices in its last six
    # charges (one price, or one price change). Ads, contractors and coffee
    # vary nearly every time, so they stay vendors, not subscriptions.
    s.stable = len(set(amounts[-6:])) <= 2
    s.current, s.first = amounts[-1], amounts[0]
    for a, b in zip(clean, clean[1:]):
        if s.stable and abs(spend(b) - spend(a)) > spend(a) * Decimal("0.01"):
            s.changes.append((b.date, spend(a), spend(b)))
    older = [t for t in clean if t.date <= year_start + dt.timedelta(days=CADENCES[s.cadence][1])]
    s.year_ago = spend(older[-1]) if older else None
    last = clean[-1].date
    grace = s.interval * 1.5 + 5
    s.status = "active" if (as_of - last).days <= grace else "stopped"
    s.next_date = last + dt.timedelta(days=round(s.interval)) if s.status == "active" else None


# --------------------------------------------------------------------------
# Findings
# --------------------------------------------------------------------------

@dataclass
class Action:
    kind: str           # duplicate plan | double charge | price rise | renewal | overlap | new | unknown
    vendor: str
    detail: str
    at_stake: Decimal   # dollars a year (refund amount for a double charge)
    certain: bool       # True when the money is clearly wasted, False when it's a decision
    due: dt.date | None = None


def find_actions(series: list[Series], as_of: dt.date, renew_days: int = 90) -> list[Action]:
    acts: list[Action] = []
    active = [s for s in series if s.recurring and s.status == "active"]
    subs = [s for s in active if s.stable]

    by_vendor = defaultdict(list)
    for s in subs:
        by_vendor[(s.vendor, s.cadence)].append(s)
    for (vendor, cadence), group in sorted(by_vendor.items()):
        if len(group) > 1:
            group.sort(key=lambda s: s.annual_cost)
            cheaper = group[0]
            plans = " and ".join(f"{s.key} ({fmt(s.current, True)}/{unit(s.cadence)})" for s in group)
            newest = max(s.started for s in group)
            acts.append(Action("duplicate plan", vendor,
                               f"Two active {cadence} plans: {plans}. The newer one started {short(newest)}.",
                               cheaper.annual_cost, True))

    for s in series:
        for a, b in s.double_charges:
            when = f"on {short(a.date)}" if a.date == b.date else f"on {short(a.date)} and {short(b.date)}"
            acts.append(Action("double charge", s.vendor,
                               f"Charged {fmt(spend(b), True)} twice {when}. Ask for a refund.",
                               spend(b), True))

    for s in subs:
        if s.year_ago is not None and s.current > s.year_ago:
            rise = s.current - s.year_ago
            when = s.changes[-1][0] if s.changes else None
            acts.append(Action("price rise", s.vendor,
                               f"Now {fmt(s.current, True)}/{unit(s.cadence)}, up from {fmt(s.year_ago, True)} a year ago"
                               + (f" (changed {short(when)})" if when else "") + ". Check the plan or ask for the old price.",
                               (rise * CADENCES[s.cadence][2]).quantize(CENT), False))

    for s in subs:
        if s.cadence in ("annual", "quarterly") and s.next_date and 0 <= (s.next_date - as_of).days <= renew_days:
            acts.append(Action("renewal", s.vendor,
                               f"Renews about {short(s.next_date)} for about {fmt(s.current, True)}. Decide before then whether to keep it.",
                               s.annual_cost, False, s.next_date))

    by_cat = defaultdict(list)
    for s in subs:
        if s.known and s.category not in NOT_TOOLS:
            by_cat[s.category].append(s)
    for cat, group in sorted(by_cat.items()):
        vendors = sorted({s.vendor for s in group})
        if len(vendors) > 1:
            costs = {v: sum(s.annual_cost for s in group if s.vendor == v) for v in vendors}
            cheaper = min(costs, key=costs.get)
            acts.append(Action("overlap", " + ".join(vendors),
                               f"Two {cat.lower()} tools: " + ", ".join(f"{v} {fmt(costs[v])}/yr" for v in vendors)
                               + f". Keeping one saves at least {fmt(costs[cheaper])} a year.",
                               costs[cheaper], False))

    new = set()
    for s in active:
        if s.started and (as_of - s.started).days <= 92:
            new.add(s.key)
            unnamed = "" if s.known else " It isn't in vendors.csv yet, so ask ChatGPT what it is."
            acts.append(Action("new", s.vendor,
                               f"New recurring charge since {short(s.started)}: {fmt(s.current, True)}/{unit(s.cadence)}. Confirm someone meant to keep it.{unnamed}",
                               s.annual_cost, False))

    for s in active:
        if not s.known and s.key not in new:
            acts.append(Action("unknown", s.vendor,
                               f"Recurring {s.cadence} charge with no name in vendors.csv: \"{s.key}\". Ask ChatGPT what it is, then add it.",
                               s.annual_cost, False))

    order = ["double charge", "duplicate plan", "price rise", "renewal", "overlap", "new", "unknown"]
    acts.sort(key=lambda a: (order.index(a.kind), -a.at_stake))
    return acts


# --------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------

def fmt(x: Decimal, cents: bool = False) -> str:
    q = x.quantize(CENT if cents else Decimal("1"), rounding=ROUND_HALF_UP)
    s = f"{abs(q):,.2f}" if cents else f"{abs(q):,.0f}"
    return f"-${s}" if q < 0 else f"${s}"


def short(d: dt.date | None) -> str:
    return f"{d.strftime('%b')} {d.day}, {d.year}" if d else ""


def unit(cadence: str) -> str:
    return {"weekly": "wk", "monthly": "mo", "quarterly": "qtr", "annual": "yr"}.get(cadence, "")


LABEL = {
    "double charge": "Double charge",
    "duplicate plan": "Two plans for one tool",
    "price rise": "Price rise",
    "renewal": "Renewal coming up",
    "overlap": "Overlapping tools",
    "new": "New this quarter",
    "unknown": "Unknown payee",
}


# --------------------------------------------------------------------------
# Controls
# --------------------------------------------------------------------------

def run_checks(files: dict[str, list[bva.Txn]], series: list[Series], excluded: list[bva.Txn],
               start: dt.date, as_of: dt.date) -> list[bva.Check]:
    days = (as_of - start).days
    checks = [bva.Check("Exports cover at least 13 months, so yearly renewals and price rises show up",
                        days >= 395, f"{days} days, {short(start)} to {short(as_of)}"
                        + ("" if days >= 395 else ". Monthly charges need about 3 months; download more history for a full audit"))]
    in_series = {(t.source, t.row) for s in series for t in s.charges}
    for name, txns in files.items():
        out = [t for t in txns if t.amount < 0 and start <= t.date <= as_of]
        total = sum((t.amount for t in out), ZERO)
        placed = sum((t.amount for t in out if (t.source, t.row) in in_series), ZERO)
        excl = sum((t.amount for t in excluded if t.source == name and start <= t.date <= as_of), ZERO)
        ok = placed + excl == total
        checks.append(bva.Check(f"Every outgoing {name} row is in the audit or set aside", ok,
                                f"{len(out)} rows, {fmt(total, True)} = vendors {fmt(placed, True)} + set aside {fmt(excl, True)}"))
        if any(t.balance is not None for t in txns):
            links, breaks = bva.balance_continuity(txns)
            checks.append(bva.Check(f"{name} running balance ties row to row", breaks == 0,
                                    f"{links} links checked, {breaks} breaks"))
    return checks


# --------------------------------------------------------------------------
# Outputs
# --------------------------------------------------------------------------

def vendor_table(series: list[Series], as_of: dt.date) -> list[tuple[str, str, Decimal, Decimal]]:
    y1 = as_of - dt.timedelta(days=365)
    y0 = y1 - dt.timedelta(days=365)
    cur, prev, cat = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO), {}
    for s in series:
        cat.setdefault(s.vendor, s.category)
        for t in s.charges:
            if y1 < t.date <= as_of:
                cur[s.vendor] += spend(t)
            elif y0 < t.date <= y1:
                prev[s.vendor] += spend(t)
    rows = [(v, cat[v], cur[v], prev[v]) for v in set(cur) | set(prev)]
    rows.sort(key=lambda r: -r[2])
    return rows


def write_csvs(out: Path, series, vendors, acts):
    with open(out / "subscriptions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["vendor", "category", "plan", "type", "cadence", "status", "current_amount",
                    "amount_a_year_ago", "annual_cost", "started", "last_charge", "next_expected", "price_changes"])
        for s in sorted(series, key=lambda s: (-s.annual_cost, s.vendor)):
            if not s.recurring:
                continue
            w.writerow([s.vendor, s.category, s.key, s.kind, s.cadence, s.status, s.current,
                        s.year_ago if s.year_ago is not None else "", s.annual_cost, s.started,
                        max(t.date for t in s.charges), s.next_date or "",
                        "; ".join(f"{d}: {a} -> {b}" for d, a, b in s.changes)])
    with open(out / "vendor_spend.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["vendor", "category", "last_12_months", "prior_12_months", "change"])
        for v, c, a, b in vendors:
            w.writerow([v, c, a, b, a - b])
    with open(out / "actions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["type", "vendor", "detail", "dollars_a_year_at_stake", "clearly_wasted", "due"])
        for a in acts:
            w.writerow([LABEL[a.kind], a.vendor, a.detail, a.at_stake, "yes" if a.certain else "decide", a.due or ""])


def summary(series, acts):
    subs = [s for s in series if s.recurring and s.stable and s.status == "active"]
    sub_cost = sum((s.annual_cost for s in subs), ZERO)
    wasted = sum((a.at_stake for a in acts if a.certain), ZERO)
    decide = sum((a.at_stake for a in acts if a.kind in ("price rise", "overlap")), ZERO)
    return {"subs": len(subs), "sub_cost": sub_cost, "wasted": wasted, "decide": decide,
            "stopped": [s for s in series if s.recurring and s.status == "stopped"]}


def headline(business, as_of, sm, acts) -> str:
    n_certain = sum(1 for a in acts if a.certain)
    return (f"{business} has {sm['subs']} active subscriptions and fixed recurring charges, about {fmt(sm['sub_cost'])} a year as of "
            f"{short(as_of)}. {n_certain} item{'s' if n_certain != 1 else ''} look like money wasted "
            f"({fmt(sm['wasted'], True)} a year or refund), and price rises and overlapping tools put about "
            f"{fmt(sm['decide'])} a year up for a decision.")


def owner_email(business, as_of, sm, acts) -> str:
    lines = [f"Subject: Subscription check, {short(as_of)}", "", "Hi,", "",
             headline(business, as_of, sm, acts), "", "Worth acting on now:"]
    for a in acts:
        if a.kind in ("double charge", "duplicate plan", "renewal"):
            lines.append(f"- {a.vendor}: {a.detail}")
    lines += ["", "To decide when you have a minute:"]
    for a in acts:
        if a.kind in ("price rise", "overlap", "new", "unknown"):
            lines.append(f"- {a.vendor}: {a.detail}")
    lines += ["", "The full list is in subscriptions.csv. Nothing has been cancelled; every change is your call.", ""]
    return "\n".join(lines)


def ai_prompt(business, as_of, series, acts) -> str:
    unknown = [s for s in series if s.recurring and s.status == "active" and not s.known]
    out = [f"# Subscription audit review for {business}, as of {short(as_of)}", "",
           "You are helping a small business owner act on a subscription audit. A script has already",
           "computed every number below from their bank and card exports. Do not change, recompute",
           "or round any number. If something looks wrong, say so and leave the number as it is.", "",
           "## 1. Name the unknown payees", "",
           "For each charge below, say what the business most likely is and suggest a category.",
           "Say how sure you are. If you are not sure, say \"unknown\" rather than guess.", ""]
    out += [f"- \"{s.key}\": {fmt(s.current, True)} {s.cadence}" for s in unknown] or ["- (none this time)"]
    out += ["", "## 2. Questions for the owner", "",
            "For each item below, write one short question the owner can answer yes or no",
            "(for example \"Is anyone still using the second Canva plan?\"). Do not decide for them.", ""]
    out += [f"- [{LABEL[a.kind]}] {a.vendor}: {a.detail}" for a in acts]
    out += ["", "## 3. Draft messages", "",
            "Draft a short, polite message the owner could send for each double charge (a refund",
            "request) and each duplicate plan (a cancellation request). Use only the facts above.",
            "Leave a [bracket] wherever an account email or detail is needed. The owner sends these",
            "themselves; do not claim anything has been sent or cancelled.", ""]
    return "\n".join(out)


def report_md(business, as_of, start, series, vendors, acts, checks, sm) -> str:
    out = [f"# {business}: subscription and vendor audit", "",
           f"Exports from {short(start)} to {short(as_of)}", "", headline(business, as_of, sm, acts), "",
           "## What to act on", ""]
    for a in acts:
        out.append(f"- **{LABEL[a.kind]} · {a.vendor}:** {a.detail} ({fmt(a.at_stake, True)}{'' if a.kind == 'double charge' else '/yr'})")
    out += ["", "## Subscriptions and fixed recurring charges", "", "| Vendor | Plan | Cadence | Now | A year ago | Per year |",
            "|---|---|---|---:|---:|---:|"]
    for s in sorted([s for s in series if s.recurring and s.stable and s.status == "active"], key=lambda s: -s.annual_cost):
        out.append(f"| {s.vendor} | {s.key} | {s.cadence} | {fmt(s.current, True)} | "
                   f"{fmt(s.year_ago, True) if s.year_ago is not None else 'new'} | {fmt(s.annual_cost)} |")
    if sm["stopped"]:
        out += ["", "Stopped: " + ", ".join(f"{s.vendor} (last charged {short(max(t.date for t in s.charges))})" for s in sm["stopped"])]
    out += ["", "## Top vendors, last 12 months", "", "| Vendor | Category | Last 12 months | Prior 12 months |", "|---|---|---:|---:|"]
    for v, c, a, b in vendors[:12]:
        out.append(f"| {v} | {c} | {fmt(a)} | {fmt(b)} |")
    out += ["", "## Checks", ""]
    out += [f"- {'Pass' if c.ok else 'FAIL'}: {c.name}. {c.detail}" for c in checks]
    return "\n".join(out) + "\n"


CSS = """
:root{color-scheme:light dark;--bg:#fbfaf6;--ink:#29332d;--mute:#6b7469;--line:#e2e0d8;--panel:#eef0ea;--good:#4e7a55;--bad:#a5532f}
@media (prefers-color-scheme:dark){:root{--bg:#1b1f1c;--ink:#e8e6df;--mute:#a3aaa1;--line:#353a36;--panel:#262b27;--good:#8fbf94;--bad:#e09a76}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:960px;margin:0 auto;padding:32px 20px 64px}
h1,h2{font-family:Georgia,serif;font-weight:500}h1{font-size:30px;margin:8px 0 4px}h2{font-size:21px;margin:36px 0 10px}
.sub{color:var(--mute);margin:0 0 18px}.lead{font-size:17px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:20px 0}
.kpi{background:var(--panel);border-radius:8px;padding:14px 16px}.kpi b{display:block;font:500 26px Georgia,serif}.kpi span{color:var(--mute);font-size:14px}
.acts{list-style:none;padding:0;margin:0}.acts li{display:grid;grid-template-columns:170px 1fr auto;gap:14px;padding:12px 0;border-bottom:1px solid var(--line);align-items:baseline}
.tag{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--mute)}.tag.w{color:var(--bad)}
.amt{font-variant-numeric:tabular-nums;white-space:nowrap}
table{width:100%;border-collapse:collapse;font-size:15px}th{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--mute);text-align:left;font-weight:500}
th,td{padding:8px 6px;border-bottom:1px solid var(--line)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.up{color:var(--bad)}.checks{list-style:none;padding:0}.checks li{padding:4px 0}.ok{color:var(--good);font-weight:600}.no{color:var(--bad);font-weight:600}
.foot{color:var(--mute);font-size:14px;margin-top:28px}
@media(max-width:640px){.acts li{grid-template-columns:1fr}}
"""


def report_body(business, as_of, start, series, vendors, acts, checks, sm, note="") -> str:
    e = html.escape
    p = [f"<h1>{e(business)}: subscription and vendor audit</h1>",
         f"<p class='sub'>Bank and card exports from {short(start)} to {short(as_of)}{e(note)}</p>",
         f"<p class='lead'>{e(headline(business, as_of, sm, acts))}</p>",
         "<div class='kpis'>",
         f"<div class='kpi'><span>Subscriptions and fixed charges</span><b>{sm['subs']}</b><span>{fmt(sm['sub_cost'])} a year</span></div>",
         f"<div class='kpi'><span>Clearly wasted</span><b>{fmt(sm['wasted'])}</b><span>duplicate plan and double charge</span></div>",
         f"<div class='kpi'><span>Up for a decision</span><b>{fmt(sm['decide'])}</b><span>a year in price rises and overlaps</span></div>",
         "</div>", f"<h2>What to act on ({len(acts)})</h2>", "<ul class='acts'>"]
    for a in acts:
        tail = "" if a.kind == "double charge" else "/yr"
        p.append(f"<li><span class='tag{' w' if a.certain else ''}'>{e(LABEL[a.kind])}</span>"
                 f"<span><b>{e(a.vendor)}.</b> {e(a.detail)}</span><span class='amt'>{fmt(a.at_stake, True)}{tail}</span></li>")
    p += ["</ul>", "<h2>Subscriptions and fixed recurring charges</h2>",
          "<table><thead><tr><th>Vendor</th><th>Plan</th><th>Cadence</th><th class='n'>Now</th><th class='n'>A year ago</th><th class='n'>Per year</th></tr></thead><tbody>"]
    for s in sorted([s for s in series if s.recurring and s.stable and s.status == "active"], key=lambda s: -s.annual_cost):
        ya = fmt(s.year_ago, True) if s.year_ago is not None else "new"
        up = " class='n up'" if s.year_ago is not None and s.current > s.year_ago else " class='n'"
        p.append(f"<tr><td>{e(s.vendor)}</td><td>{e(s.key)}</td><td>{s.cadence}</td>"
                 f"<td{up}>{fmt(s.current, True)}</td><td class='n'>{ya}</td><td class='n'>{fmt(s.annual_cost)}</td></tr>")
    p.append("</tbody></table>")
    if sm["stopped"]:
        p.append("<p class='sub'>Stopped, not counted: " + e(", ".join(
            f"{s.vendor} (last charged {short(max(t.date for t in s.charges))})" for s in sm["stopped"])) + "</p>")
    p += ["<h2>Top vendors, last 12 months</h2>",
          "<table><thead><tr><th>Vendor</th><th>Category</th><th class='n'>Last 12 months</th><th class='n'>Prior 12 months</th><th class='n'>Change</th></tr></thead><tbody>"]
    for v, c, a, b in vendors[:12]:
        p.append(f"<tr><td>{e(v)}</td><td>{e(c)}</td><td class='n'>{fmt(a)}</td><td class='n'>{fmt(b)}</td><td class='n'>{fmt(a - b)}</td></tr>")
    p += ["</tbody></table>", "<h2>Checks before anyone relies on this</h2>", "<ul class='checks'>"]
    for c in checks:
        p.append(f"<li><span class='{'ok' if c.ok else 'no'}'>{'Pass' if c.ok else 'FAIL'}</span> {e(c.name)}. <span class='sub'>{e(c.detail)}</span></li>")
    p += ["</ul>", "<p class='foot'>Every number comes from the script. A subscription is a charge that repeats on a "
          "regular schedule at a steady amount; ads and contractors that repeat at varying amounts are listed as vendors, "
          "not subscriptions. Nothing is cancelled automatically: the owner decides each item.</p>"]
    return "\n".join(p)


def report_html(business, as_of, start, series, vendors, acts, checks, sm) -> str:
    body = report_body(business, as_of, start, series, vendors, acts, checks, sm)
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(business)}: subscription and vendor audit</title><style>{CSS}</style></head><body><main>{body}</main></body></html>")


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def run(bank_files, rules_path, vendors_path, out, as_of=None, business="Your business", renew_days=90):
    rules = bva.load_rules(rules_path) if rules_path else []
    vendors = load_vendors(vendors_path)
    files, alltx = {}, []
    for p in bank_files:
        txns, _ = bva.load_transactions(Path(p))
        files[Path(p).name] = txns
        alltx += txns
    bva.categorise(alltx, rules)
    as_of = as_of or max(t.date for t in alltx)
    start = min(t.date for t in alltx)
    excluded = [t for t in alltx if t.amount < 0 and t.kind == "exclude"]
    groups: dict[str, Series] = {}
    for t in alltx:
        if t.amount >= 0 or t.kind == "exclude" or t.date > as_of:
            continue
        key = series_key(t.description)
        if key not in groups:
            v, c, known = name_vendor(t.description, vendors)
            groups[key] = Series(key, v, c, known)
        groups[key].charges.append(t)
    series = list(groups.values())
    for s in series:
        classify(s, as_of)
    acts = find_actions(series, as_of, renew_days)
    vtable = vendor_table(series, as_of)
    checks = run_checks(files, series, excluded, start, as_of)
    sm = summary(series, acts)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    write_csvs(out, series, vtable, acts)
    (out / "owner_email.txt").write_text(owner_email(business, as_of, sm, acts))
    (out / "ai_review_prompt.md").write_text(ai_prompt(business, as_of, series, acts))
    (out / "report.md").write_text(report_md(business, as_of, start, series, vtable, acts, checks, sm))
    (out / "report.html").write_text(report_html(business, as_of, start, series, vtable, acts, checks, sm))
    return {"series": series, "actions": acts, "vendors": vtable, "checks": checks, "summary": sm,
            "as_of": as_of, "start": start}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bank", nargs="+", help="bank and card CSV exports (a year or more works best)")
    ap.add_argument("--rules", type=Path, help="rules.csv from the month-end report, to set aside transfers and card payments")
    ap.add_argument("--vendors", type=Path, help="vendors.csv: pattern,vendor,category")
    ap.add_argument("--as-of", help="audit date, YYYY-MM-DD (default: last date in the exports)")
    ap.add_argument("--out", default="output_vendor_audit")
    ap.add_argument("--business", default="Your business")
    ap.add_argument("--renew-days", type=int, default=90, help="how far ahead to list renewals")
    ap.add_argument("--example", action="store_true", help="run on the bundled sample data")
    a = ap.parse_args(argv)
    here = Path(__file__).parent
    if a.example:
        sd = here / "sample_data" / "vendor_audit"
        a.bank = [sd / "chase_checking_24m.csv", sd / "chase_card_24m.csv"]
        a.rules, a.vendors, a.business = here / "sample_data" / "rules.csv", sd / "vendors.csv", "Lantern & Oak Media"
    if not a.bank:
        ap.error("give --bank files, or --example")
    as_of = bva.parse_date(a.as_of) if a.as_of else None
    r = run(a.bank, a.rules, a.vendors, a.out, as_of, a.business, a.renew_days)
    print(headline(a.business, r["as_of"], r["summary"], r["actions"]))
    for c in r["checks"]:
        print(("PASS " if c.ok else "FAIL ") + c.name)
    print(f"Wrote report to {a.out}/report.html")
    return 0 if all(c.ok for c in r["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
