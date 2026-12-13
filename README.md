# AI CFO Toolkit

[![Tests](https://github.com/dhkcapital3-hub/ai-cfo-toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/dhkcapital3-hub/ai-cfo-toolkit/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](pyproject.toml)

Small, auditable FP&A helpers for small businesses.

No API keys. No network calls. No black box. Every number can be
traced back to its inputs, and every draft commentary is marked
for human review.

Built by Diana Kwon.

## Who it's for

Small businesses doing a real monthly close with no
FP&A team behind them — the company too small for enterprise
software, too serious for a spreadsheet and gut feel.

## What it does

- **Budget vs actual variance** — with favourability done right:
  revenue over budget is favourable, expenses over budget are not.
  Breaches are flagged only when they exceed *both* a % and a $ threshold.
- **Bear / base / bull forecasts** — run-rate forecast from recent
  months, with explicit scenario adjustments.
- **Cash runway** — months of cash left at the current burn rate.
- **Monthly CFO pack** — revenue, expenses, net, cash, runway,
  and flagged breaches in one dict, ready for a deck.
- **Draft variance commentary** — deterministic first-draft text
  with the exact numbers filled in. It never invents a cause.

## Month-end report from raw bank exports

New: [`month-end/`](month-end/) runs the whole month-end budget vs actual
from the bank and card CSVs a small business already downloads. It sorts
every transaction by the owner's rules, flags lines off budget, checks that
the bank balance ties to the cent, drafts the owner's note, and hands the
judgment calls to ChatGPT without letting it change a number. One file,
standard library only, so it also runs inside ChatGPT.

```bash
cd month-end && python3 bva.py --example
```

The same folder has a **subscription and vendor audit**. Point
`vendor_audit.py` at a year or two of the same exports and it lists every
recurring charge, then what to act on: two plans for one tool, double
charges, price rises, renewals coming up and overlapping tools.
[Sample report](month-end/sample_output_vendor_audit/report.md).

```bash
cd month-end && python3 vendor_audit.py --example
```

## Install

```bash
pip install git+https://github.com/dhkcapital3-hub/ai-cfo-toolkit.git
```

Or from source:

```bash
git clone https://github.com/dhkcapital3-hub/ai-cfo-toolkit.git
cd ai-cfo-toolkit
pip install -e ".[dev]"
```

## Quick start

```bash
python -m ai_cfo_toolkit.cli --example
```

Or with your own CSV (`line,actual,budget,kind`):

```bash
python -m ai_cfo_toolkit.cli --csv examples/sample_budget_actual.csv
```

The example month: $118,000 revenue vs $110,000 budget, $420,000
cash at a $35,000 monthly burn — 12.0 months of runway.

In Python:

```python
from ai_cfo_toolkit import compute_variance, monthly_pack, scenario_forecast

v = compute_variance("Payroll", 62000, 58000, kind="expense")
print(v.amount, v.pct, v.favourable, v.breach)  # 4000 0.0689... False False

pack = monthly_pack(
    revenue_actual=118000, revenue_budget=110000,
    expense_actual=79600, expense_budget=78000,
    cash=420000, monthly_burn=35000,
)
print(pack["runway_months"])  # 12.0
print(scenario_forecast(300000))  # {'bear': 270000.0, 'base': 300000, 'bull': 330000.0}
```

## Tests

```bash
python -m pytest tests -q
```

Tests also run automatically on every push via GitHub Actions.

## Companion tool

[annual-budget-builder](https://github.com/dhkcapital3-hub/annual-budget-builder)
— turn last year's actuals into next year's monthly budget: growth
per line, seasonality phasing, quarterly totals, and a draft summary.

## Status

v0.1.0 — early, focused, and intentionally small. The next steps
are real-world use: try it on a real month, file issues for the
lines and thresholds your close actually needs, and tell us what
the pack is missing.

## License

MIT — see `LICENSE`.
