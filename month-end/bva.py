#!/usr/bin/env python3
"""Month-end budget vs actual, straight from bank and card exports.

One command turns a month of raw Chase (or any Date/Description/Amount)
exports plus a budget into:

  report.html / report.md      one-page budget vs actual report
  owner_email.txt              draft month-end note to the owner
  variance.csv                 line-by-line variance table
  transactions_categorized.csv every row, its category and the rule that set it
  review_queue.csv             rows no rule matched, for a human to decide
  ai_review_prompt.md          the AI step: paste into ChatGPT to suggest
                               categories and draft commentary

Design rule: the script computes every number. The AI step only suggests
categories and words, and its suggestions become rules a person approves.

Standard library only, so it runs in ChatGPT's data analysis, Codex,
or any Python 3.9+.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ZERO = Decimal("0")
CENT = Decimal("0.01")


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

def money(text: str | None) -> Decimal:
    s = (text or "").strip().replace("$", "").replace(",", "")
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    return Decimal(s) if s else ZERO


def parse_date(text: str) -> dt.date:
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return dt.datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date: {text!r}")


@dataclass
class Txn:
    source: str
    row: int                 # 1-based data row in its file, for the audit trail
    date: dt.date
    description: str
    amount: Decimal          # inflow positive, outflow negative
    balance: Decimal | None = None
    category: str = ""
    kind: str = ""           # revenue | expense | exclude | review
    rule: str = ""


LAYOUTS = {
    # name: (date column, description column, amount column, balance column)
    "chase_checking": ("Posting Date", "Description", "Amount", "Balance"),
    "chase_card": ("Transaction Date", "Description", "Amount", None),
    "generic": ("Date", "Description", "Amount", None),
}


def detect_layout(header: list[str]) -> str:
    cols = {h.strip() for h in header}
    for name, (d, desc, amt, bal) in LAYOUTS.items():
        if {d, desc, amt} <= cols and (bal is None or bal in cols):
            return name
    raise ValueError(
        "Can't tell what kind of export this is. It needs a date, a "
        f"description and an amount column. Columns found: {sorted(cols)}"
    )


def load_transactions(path: Path) -> tuple[list[Txn], str]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h for h in (reader.fieldnames or []) if h]
        layout = detect_layout(header)
        dcol, desccol, amtcol, balcol = LAYOUTS[layout]
        txns = []
        for i, raw in enumerate(reader, start=1):
            row = {(k or "").strip(): (v or "") for k, v in raw.items()}
            if not row.get(dcol, "").strip():
                continue
            txns.append(Txn(
                source=path.name,
                row=i,
                date=parse_date(row[dcol]),
                description=" ".join(row[desccol].split()),
                amount=money(row[amtcol]),
                balance=money(row[balcol]) if balcol and row.get(balcol, "").strip() else None,
            ))
    return txns, layout


@dataclass
class Rule:
    pattern: str
    category: str
    kind: str


def load_rules(path: Path) -> list[Rule]:
    rules = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            kind = r["kind"].strip().lower()
            if kind not in ("revenue", "expense", "exclude"):
                raise ValueError(f"Rule {r['pattern']!r}: kind must be revenue, expense or exclude")
            rules.append(Rule(r["pattern"].strip(), r["category"].strip(), kind))
    return rules


def load_budget(path: Path, month: str) -> dict[str, tuple[str, Decimal]]:
    budget = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["month"].strip() == month:
                budget[r["category"].strip()] = (r["kind"].strip().lower(), money(r["budget"]))
    return budget


# --------------------------------------------------------------------------
# Categorise, aggregate, compare
# --------------------------------------------------------------------------

def categorise(txns: list[Txn], rules: list[Rule]) -> None:
    """First matching rule wins (case-insensitive substring). No match -> review."""
    for t in txns:
        desc = t.description.upper()
        for rule in rules:
            if rule.pattern.upper() in desc:
                t.category, t.kind, t.rule = rule.category, rule.kind, rule.pattern
                break
        else:
            t.category, t.kind, t.rule = "Needs review", "review", ""


def in_month(t: Txn, month: str) -> bool:
    return t.date.strftime("%Y-%m") == month


def prior_month(month: str) -> str:
    y, m = map(int, month.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def actuals(txns: list[Txn], month: str) -> dict[str, Decimal]:
    """Revenue as received, expenses as a positive spend (refunds reduce it)."""
    out: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for t in txns:
        if in_month(t, month) and t.kind in ("revenue", "expense"):
            out[t.category] += t.amount if t.kind == "revenue" else -t.amount
    return dict(out)


@dataclass
class Line:
    category: str
    kind: str
    actual: Decimal
    budget: Decimal
    prior: Decimal | None
    variance: Decimal = ZERO
    pct: Decimal | None = None
    favourable: bool = True
    breach: bool = False
    drivers: list[Txn] = field(default_factory=list)


def compare(txns, budget, month, min_pct=Decimal("0.10"), min_abs=Decimal("500")) -> list[Line]:
    act = actuals(txns, month)
    prev_month = prior_month(month)
    has_prior = any(in_month(t, prev_month) for t in txns)
    prev = actuals(txns, prev_month) if has_prior else {}
    kinds = {c: k for c, (k, _) in budget.items()}
    for t in txns:
        if in_month(t, month) and t.kind in ("revenue", "expense"):
            kinds.setdefault(t.category, t.kind)
    lines = []
    for cat, kind in kinds.items():
        a = act.get(cat, ZERO)
        b = budget.get(cat, (kind, ZERO))[1]
        line = Line(cat, kind, a, b, prev.get(cat, ZERO) if has_prior else None)
        line.variance = a - b
        line.pct = (line.variance / b) if b else None
        line.favourable = line.variance >= 0 if kind == "revenue" else line.variance <= 0
        big_enough = abs(line.variance) >= min_abs
        line.breach = big_enough and (line.pct is None or abs(line.pct) >= min_pct)
        if line.breach:
            rows = [t for t in txns if in_month(t, month) and t.category == cat]
            line.drivers = sorted(rows, key=lambda t: abs(t.amount), reverse=True)[:3]
        lines.append(line)
    order = {"revenue": 0, "expense": 1}
    lines.sort(key=lambda l: (order[l.kind], -abs(l.variance)))
    return lines


# --------------------------------------------------------------------------
# Controls: checks a reviewer would run before trusting the numbers
# --------------------------------------------------------------------------

@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def balance_continuity(txns: list[Txn]) -> tuple[int, int]:
    """Rows are in export order (newest first). Each balance must equal the
    next-older balance plus this row's amount. Returns (rows checked, breaks)."""
    rows = [t for t in txns if t.balance is not None]
    breaks = 0
    for newer, older in zip(rows, rows[1:]):
        if (older.balance + newer.amount).quantize(CENT) != newer.balance.quantize(CENT):
            breaks += 1
    return max(len(rows) - 1, 0), breaks


def run_checks(files: dict[str, list[Txn]], month: str, lines: list[Line]) -> tuple[list[Check], dict]:
    checks: list[Check] = []
    cash = {}
    for name, txns in files.items():
        month_rows = [t for t in txns if in_month(t, month)]
        total = sum((t.amount for t in month_rows), ZERO)
        by_kind = defaultdict(lambda: ZERO)
        for t in month_rows:
            by_kind[t.kind] += t.amount
        assigned = sum(by_kind.values(), ZERO)
        checks.append(Check(
            f"Every {name} row for the month is accounted for",
            assigned == total,
            f"{len(month_rows)} rows, net {fmt(total, cents=True)}: P&L {fmt(by_kind['revenue'] + by_kind['expense'], cents=True)}, "
            f"excluded {fmt(by_kind['exclude'], cents=True)}, needs review {fmt(by_kind['review'], cents=True)}",
        ))
        if any(t.balance is not None for t in txns):
            n, breaks = balance_continuity(txns)
            checks.append(Check(
                f"{name} running balance ties row to row",
                breaks == 0,
                f"{n} links checked, {breaks} breaks",
            ))
            ordered = [t for t in txns if t.balance is not None]   # newest first
            in_m = [t for t in ordered if in_month(t, month)]
            if in_m:
                closing = in_m[0].balance
                opening = in_m[-1].balance - in_m[-1].amount
                ok = (opening + total).quantize(CENT) == closing.quantize(CENT)
                cash[name] = (opening, closing)
                checks.append(Check(
                    f"{name} opening balance plus the month's activity equals closing balance",
                    ok,
                    f"{fmt(opening, cents=True)} + {fmt(total, cents=True)} = {fmt(closing, cents=True)}",
                ))
        seen = defaultdict(int)
        for t in month_rows:
            seen[(t.date, t.description, t.amount)] += 1
        dups = [k for k, v in seen.items() if v > 1]
        checks.append(Check(
            f"No repeated rows in {name}",
            not dups,
            "none found" if not dups else "; ".join(f"{d} {desc} {fmt(a, cents=True)}" for d, desc, a in dups),
        ))
    unbudgeted = [l.category for l in lines if l.budget == 0 and l.actual != 0]
    checks.append(Check(
        "Every category with spending or income has a budget",
        not unbudgeted,
        "all covered" if not unbudgeted else "no budget for: " + ", ".join(unbudgeted),
    ))
    return checks, cash


# --------------------------------------------------------------------------
# Formatting and outputs
# --------------------------------------------------------------------------

def fmt(x: Decimal, cents: bool = False) -> str:
    q = x.quantize(CENT if cents else Decimal("1"), rounding=ROUND_HALF_UP)
    s = f"{abs(q):,.2f}" if cents else f"{abs(q):,.0f}"
    return f"-${s}" if q < 0 else f"${s}"


def short_date(d: dt.date) -> str:
    return f"{d:%b} {d.day}"   # "Nov 4" on every platform


def fmt_pct(p: Decimal | None) -> str:
    if p is None:
        return "n/a"
    q = (p * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return "0%" if q == 0 else f"{q:+}%"


def month_name(month: str) -> str:
    return dt.date(int(month[:4]), int(month[5:]), 1).strftime("%B %Y")


def totals(lines: list[Line]) -> dict[str, Decimal]:
    t = {}
    for kind in ("revenue", "expense"):
        t[f"{kind}_actual"] = sum((l.actual for l in lines if l.kind == kind), ZERO)
        t[f"{kind}_budget"] = sum((l.budget for l in lines if l.kind == kind), ZERO)
    t["net_actual"] = t["revenue_actual"] - t["expense_actual"]
    t["net_budget"] = t["revenue_budget"] - t["expense_budget"]
    return t


def driver_text(line: Line) -> str:
    """Largest rows behind a line, shown as spend (expenses) or receipts (revenue),
    so a refund shows as a negative."""
    parts = []
    for t in line.drivers:
        value = t.amount if line.kind == "revenue" else -t.amount
        parts.append(f"{t.description} {fmt(value)} ({short_date(t.date)})")
    return "; ".join(parts)


def headline_sentences(lines, tot, review, month) -> list[str]:
    """Plain facts only. Never states a cause the data doesn't show."""
    s = [
        f"{month_name(month)} revenue was {fmt(tot['revenue_actual'])} against a budget of "
        f"{fmt(tot['revenue_budget'])}, and expenses were {fmt(tot['expense_actual'])} against "
        f"{fmt(tot['expense_budget'])}.",
        f"Net income was {fmt(tot['net_actual'])} against a budget of {fmt(tot['net_budget'])} "
        f"({fmt(tot['net_actual'] - tot['net_budget'])} vs budget).",
    ]
    if review:
        inflow = sum((t.amount for t in review if t.amount > 0), ZERO)
        outflow = -sum((t.amount for t in review if t.amount < 0), ZERO)
        s.append(
            f"{len(review)} transactions ({fmt(inflow)} in, {fmt(outflow)} out) matched no rule and "
            "are not in these totals until someone categorises them."
        )
    return s


def write_csvs(out: Path, txns, lines, review):
    with open(out / "transactions_categorized.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "source", "source_row", "description", "amount", "category", "kind", "matched_rule"])
        for t in sorted(txns, key=lambda t: (t.date, t.source, t.row)):
            w.writerow([t.date.isoformat(), t.source, t.row, t.description, f"{t.amount:.2f}", t.category, t.kind, t.rule])
    with open(out / "review_queue.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "source", "source_row", "description", "amount", "your_category", "your_kind"])
        for t in review:
            w.writerow([t.date.isoformat(), t.source, t.row, t.description, f"{t.amount:.2f}", "", ""])
    with open(out / "variance.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["category", "kind", "actual", "budget", "variance", "variance_pct", "favourable", "flagged", "prior_month_actual"])
        for l in lines:
            w.writerow([l.category, l.kind, f"{l.actual:.2f}", f"{l.budget:.2f}", f"{l.variance:.2f}",
                        "" if l.pct is None else f"{l.pct:.4f}", l.favourable, l.breach,
                        "" if l.prior is None else f"{l.prior:.2f}"])


def owner_email(business, month, lines, tot, review, checks) -> str:
    flagged = [l for l in lines if l.breach]
    body = [f"Subject: {business} | {month_name(month)} budget vs actual", "", "Hi,", ""]
    body += headline_sentences(lines, tot, review, month)
    if flagged:
        body += ["", "Lines past the flag threshold:"]
        for l in flagged:
            word = "ahead of" if l.favourable else ("over" if l.kind == "expense" else "short of")
            body.append(f"- {l.category}: {fmt(l.actual)}, {fmt(abs(l.variance))} {word} budget "
                        f"({fmt_pct(l.pct)}). Largest items: {driver_text(l)}.")
    if review:
        body += ["", "Waiting for you to categorise (review_queue.csv):"]
        body += [f"- {short_date(t.date)} {t.description} {fmt(t.amount, cents=True)}" for t in review]
    failed = [c for c in checks if not c.ok]
    body += ["", "All checks passed." if not failed else
             "Checks that need a look: " + "; ".join(c.name for c in failed) + "."]
    body += ["", "This is a first draft from the month-end script. Please check it before it goes anywhere.", ""]
    return "\n".join(body)


def ai_prompt(business, month, lines, review, rules) -> str:
    cats = sorted({r.category for r in rules} | {l.category for l in lines})
    p = [
        f"# AI review step: {business}, {month_name(month)}",
        "",
        "Paste everything below into ChatGPT (or any assistant). It does two jobs a script can't do well,",
        "and it is told not to touch the numbers.",
        "",
        "---",
        "",
        "You are helping a small business owner finish their month-end close.",
        "The numbers below were computed by a script from bank and card exports. Do not recompute,",
        "round or change any number.",
        "",
        "Task 1. For each uncategorised transaction, suggest one category from the allowed list, or",
        "write ASK OWNER if the description doesn't make it clear. Return CSV lines in the form",
        "`pattern,category,kind` (kind is revenue, expense or exclude) that could be added to rules.csv.",
        "Use a pattern that would match future rows from the same payee, not just this one.",
        "",
        "Task 2. Write 3 to 5 sentences of commentary on the flagged lines for the owner, using only the",
        "facts given. Where the data doesn't show why a line moved, write a question for the owner",
        "instead of guessing a reason.",
        "",
        "Allowed categories: " + "; ".join(cats),
        "",
        "Uncategorised transactions:",
        "",
        "| date | description | amount |",
        "|---|---|---|",
    ]
    p += [f"| {t.date} | {t.description} | {t.amount:.2f} |" for t in review] or ["| (none) | | |"]
    p += ["", "Budget vs actual (flagged lines marked):", "",
          "| category | actual | budget | variance | flagged | largest items |", "|---|---|---|---|---|---|"]
    for l in lines:
        p.append(f"| {l.category} | {l.actual:.2f} | {l.budget:.2f} | {l.variance:.2f} | "
                 f"{'yes' if l.breach else ''} | {driver_text(l) if l.breach else ''} |")
    p.append("")
    return "\n".join(p)


def report_md(business, month, lines, tot, review, checks, cash) -> str:
    m = [f"# {business}: budget vs actual, {month_name(month)}", ""]
    m += [" ".join(headline_sentences(lines, tot, review, month)), ""]
    m += ["| Line | Actual | Budget | Variance | % | Prior month | Flag |", "|---|---:|---:|---:|---:|---:|---|"]
    for l in lines:
        flag = ("Flag: " if l.breach else "") + ("favourable" if l.favourable else "unfavourable")
        m.append(f"| {l.category} | {fmt(l.actual)} | {fmt(l.budget)} | {fmt(l.variance)} | {fmt_pct(l.pct)} | "
                 f"{'n/a' if l.prior is None else fmt(l.prior)} | {flag if l.variance else ''} |")
    m += ["", f"**Net income:** {fmt(tot['net_actual'])} vs {fmt(tot['net_budget'])} budget", ""]
    for name, (o, c) in cash.items():
        m.append(f"**Cash ({name}):** {fmt(o)} opening, {fmt(c)} closing")
    m += ["", "## Checks", ""] + [f"- {'PASS' if c.ok else 'CHECK'}: {c.name} ({c.detail})" for c in checks]
    m += ["", "## Needs review", ""]
    m += [f"- {t.date} {t.description} {fmt(t.amount, cents=True)}" for t in review] or ["- none"]
    return "\n".join(m) + "\n"


CSS = """
:root{--ink:#1d2433;--muted:#5b6475;--line:#e3e6ec;--good:#146c43;--bad:#b42318;--warn:#8a5a00;--bg:#fff;--panel:#f6f7f9}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg)}
main{max-width:980px;margin:0 auto;padding:32px 24px 56px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:32px 0 10px}
.sub{color:var(--muted);margin:0 0 20px}.lede{font-size:16px;margin:0 0 20px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:0 0 8px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi b{display:block;font-size:22px;font-variant-numeric:tabular-nums}.kpi span{color:var(--muted);font-size:13px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top}
th:first-child,td:first-child,td.l{text-align:left}th{font-size:12px;text-transform:uppercase;letter-spacing:.03em;color:var(--muted)}
tr.sec td{background:var(--panel);font-weight:600;text-align:left}
.good{color:var(--good)}.bad{color:var(--bad)}.tag{font-size:12px;font-weight:600;padding:1px 6px;border-radius:4px;border:1px solid currentColor;white-space:nowrap}
ul{padding-left:18px}li{margin:3px 0}.pass{color:var(--good);font-weight:600}.fail{color:var(--bad);font-weight:600}
.drv{color:var(--muted);font-size:13px;text-align:left}
footer{margin-top:36px;color:var(--muted);font-size:13px;border-top:1px solid var(--line);padding-top:12px}
@media(max-width:700px){.kpis{grid-template-columns:repeat(2,1fr)}.hide-sm{display:none}}
@media print{main{padding:0}}
"""


def report_html(business, month, lines, tot, review, checks, cash, generated) -> str:
    e = html.escape

    def tone(l):
        return "good" if l.favourable else "bad"

    rows = []
    for kind, label in (("revenue", "Revenue"), ("expense", "Expenses")):
        rows.append(f'<tr class="sec"><td colspan="7">{label}</td></tr>')
        for l in (x for x in lines if x.kind == kind):
            tag = ""
            if l.breach:
                tag = f'<span class="tag {tone(l)}">{"Favourable" if l.favourable else "Unfavourable"}</span>'
            rows.append(
                f"<tr><td>{e(l.category)}</td><td>{fmt(l.actual)}</td><td>{fmt(l.budget)}</td>"
                f'<td class="{tone(l) if l.variance else ""}">{fmt(l.variance)}</td><td>{fmt_pct(l.pct)}</td>'
                f'<td class="hide-sm">{"n/a" if l.prior is None else fmt(l.prior)}</td><td>{tag}</td></tr>'
            )
            if l.breach:
                rows.append(f'<tr><td colspan="7" class="drv">Largest items: {e(driver_text(l))}</td></tr>')
        a, b = tot[f"{kind}_actual"], tot[f"{kind}_budget"]
        rows.append(f"<tr><td><b>Total {label.lower()}</b></td><td><b>{fmt(a)}</b></td><td><b>{fmt(b)}</b></td>"
                    f"<td><b>{fmt(a - b)}</b></td><td></td><td class='hide-sm'></td><td></td></tr>")
    net_var = tot["net_actual"] - tot["net_budget"]
    cash_kpi = ""
    if cash:
        o, c = next(iter(cash.values()))
        cash_kpi = f'<div class="kpi"><span>Checking cash, month end</span><b>{fmt(c)}</b><span>{fmt(c - o)} in the month</span></div>'
    review_rows = "".join(
        f'<tr><td>{short_date(t.date)}</td><td class="l">{e(t.description)}</td><td class="l">{e(t.source)}</td><td>{fmt(t.amount, cents=True)}</td></tr>'
        for t in review
    ) or '<tr><td colspan="4" class="l">Nothing waiting.</td></tr>'
    check_items = "".join(
        f'<li><span class="{"pass" if c.ok else "fail"}">{"Pass" if c.ok else "Check"}</span> {e(c.name)}. '
        f'<span class="drv">{e(c.detail)}</span></li>' for c in checks
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(business)}: budget vs actual, {month_name(month)}</title><style>{CSS}</style></head>
<body><main>
<h1>{e(business)}: budget vs actual</h1>
<p class="sub">{month_name(month)} · built from bank and card exports on {generated} · sample data, all names and amounts invented</p>
<p class="lede">{e(" ".join(headline_sentences(lines, tot, review, month)))}</p>
<div class="kpis">
 <div class="kpi"><span>Revenue</span><b>{fmt(tot['revenue_actual'])}</b><span>{fmt(tot['revenue_actual'] - tot['revenue_budget'])} vs budget</span></div>
 <div class="kpi"><span>Expenses</span><b>{fmt(tot['expense_actual'])}</b><span>{fmt(tot['expense_actual'] - tot['expense_budget'])} vs budget</span></div>
 <div class="kpi"><span>Net income</span><b class="{'good' if net_var >= 0 else 'bad'}">{fmt(tot['net_actual'])}</b><span>{fmt(net_var)} vs budget</span></div>
 {cash_kpi}
</div>
<h2>Budget vs actual</h2>
<table><thead><tr><th>Line</th><th>Actual</th><th>Budget</th><th>Variance</th><th>%</th><th class="hide-sm">Prior month</th><th>Flag</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>Needs a decision ({len(review)})</h2>
<table><thead><tr><th>Date</th><th>Description</th><th>From</th><th>Amount</th></tr></thead><tbody>{review_rows}</tbody></table>
<h2>Checks before anyone relies on this</h2><ul>{check_items}</ul>
<footer>Flags show lines at least 10% and $500 off budget. Every number comes from the script, and every row's category traces to a rule in rules.csv (see transactions_categorized.csv). Commentary is a first draft for a person to check.</footer>
</main></body></html>
"""


# --------------------------------------------------------------------------
# Learn: turn the owner's decisions in review_queue.csv into new rules
# --------------------------------------------------------------------------

def pattern_from(description: str) -> str:
    """Drop trailing tokens that hold digits (reference numbers, order ids),
    so the rule matches the same payee next month."""
    words = description.upper().split()
    while len(words) > 1 and any(ch.isdigit() for ch in words[-1]):
        words.pop()
    pattern = " ".join(words)
    return pattern.split("*")[0].strip() if "*" in pattern and len(pattern.split("*")[0].strip()) >= 4 else pattern


def learn(review_path: Path, rules_path: Path) -> list[Rule]:
    rules = load_rules(rules_path)
    known = {r.pattern.upper() for r in rules}
    added = []
    with open(review_path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            cat, kind = (r.get("your_category") or "").strip(), (r.get("your_kind") or "").strip().lower()
            if not cat:
                continue
            if kind not in ("revenue", "expense", "exclude"):
                raise ValueError(f"{r['description']!r}: your_kind must be revenue, expense or exclude")
            pat = pattern_from(r["description"])
            if pat.upper() in known:
                continue
            known.add(pat.upper())
            added.append(Rule(pat, cat, kind))
    if added:
        with open(rules_path, "a", newline="") as f:
            w = csv.writer(f)
            for rule in added:
                w.writerow([rule.pattern, rule.category, rule.kind])
    return added


# --------------------------------------------------------------------------

def run(bank_files, budget_path, rules_path, out, month=None, business="Your business",
        min_pct=Decimal("0.10"), min_abs=Decimal("500"), generated=None):
    files = {}
    txns: list[Txn] = []
    for p in bank_files:
        rows, _layout = load_transactions(Path(p))
        files[Path(p).name] = rows
        txns += rows
    if not txns:
        raise SystemExit("No transactions found in the exports.")
    rules = load_rules(Path(rules_path))
    categorise(txns, rules)
    month = month or max(t.date for t in txns).strftime("%Y-%m")
    budget = load_budget(Path(budget_path), month)
    if not budget:
        raise SystemExit(f"budget.csv has no rows for {month}.")
    lines = compare(txns, budget, month, min_pct, min_abs)
    tot = totals(lines)
    review = sorted((t for t in txns if in_month(t, month) and t.kind == "review"), key=lambda t: t.date)
    checks, cash = run_checks(files, month, lines)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    generated = generated or dt.date.today().isoformat()
    write_csvs(out, txns, lines, review)
    (out / "owner_email.txt").write_text(owner_email(business, month, lines, tot, review, checks))
    (out / "ai_review_prompt.md").write_text(ai_prompt(business, month, lines, review, rules))
    (out / "report.md").write_text(report_md(business, month, lines, tot, review, checks, cash))
    (out / "report.html").write_text(report_html(business, month, lines, tot, review, checks, cash, generated))
    return {"month": month, "lines": lines, "totals": tot, "review": review, "checks": checks, "cash": cash}


def main(argv=None):
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bank", nargs="+", help="bank or card export CSVs")
    ap.add_argument("--budget", help="budget.csv (month,category,kind,budget)")
    ap.add_argument("--rules", help="rules.csv (pattern,category,kind)")
    ap.add_argument("--month", help="YYYY-MM, default: latest month in the exports")
    ap.add_argument("--out", default=str(here / "output"))
    ap.add_argument("--business", default="Your business")
    ap.add_argument("--min-pct", type=Decimal, default=Decimal("0.10"), help="flag threshold, share of budget")
    ap.add_argument("--min-abs", type=Decimal, default=Decimal("500"), help="flag threshold, dollars")
    ap.add_argument("--example", action="store_true", help="run on the bundled made-up sample")
    ap.add_argument("--learn", metavar="REVIEW_CSV",
                    help="add rules from a filled-in review_queue.csv to --rules, then stop")
    a = ap.parse_args(argv)
    if a.learn:
        if not a.rules:
            ap.error("--learn needs --rules")
        added = learn(Path(a.learn), Path(a.rules))
        for r in added:
            print(f"  added rule: {r.pattern!r} -> {r.category} ({r.kind})")
        print(f"{len(added)} new rules added to {a.rules}")
        return 0
    if a.example:
        s = here / "sample_data"
        a.bank = a.bank or [str(s / "chase_checking.csv"), str(s / "chase_card.csv")]
        a.budget = a.budget or str(s / "budget.csv")
        a.rules = a.rules or str(s / "rules.csv")
        if a.business == "Your business":
            a.business = "Lantern & Oak Media (sample)"
    if not (a.bank and a.budget and a.rules):
        ap.error("give --bank, --budget and --rules, or --example")
    r = run(a.bank, a.budget, a.rules, a.out, a.month, a.business, a.min_pct, a.min_abs)
    t = r["totals"]
    print(f"{a.business}, {month_name(r['month'])}")
    print(f"  Revenue  {fmt(t['revenue_actual']):>10}  budget {fmt(t['revenue_budget']):>10}")
    print(f"  Expenses {fmt(t['expense_actual']):>10}  budget {fmt(t['expense_budget']):>10}")
    print(f"  Net      {fmt(t['net_actual']):>10}  budget {fmt(t['net_budget']):>10}")
    print(f"  Flagged lines: {sum(l.breach for l in r['lines'])}, needs review: {len(r['review'])}")
    failed = [c for c in r["checks"] if not c.ok]
    print("  Checks: all passed" if not failed else "  Checks needing a look: " + "; ".join(c.name for c in failed))
    print(f"  Wrote report.html, owner_email.txt, ai_review_prompt.md and CSVs to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
