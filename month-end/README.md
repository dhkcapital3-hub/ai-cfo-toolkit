# Month-end budget vs actual, from raw bank exports

A small business downloads its bank and card activity, runs one command, and gets
its month-end budget vs actual report, a draft note to the owner, and a short list
of the transactions that need a human decision.

Built by Diana Kwon. The bundled sample is a made-up three-person content studio,
"Lantern & Oak Media". Every name, amount and balance in `sample_data/` is invented.

## What it does

1. **Reads the exports as they come.** Chase checking and Chase card CSVs are
   recognised by their columns, and any file with Date, Description and Amount
   columns works too. Several files can go in at once.
2. **Sorts every transaction by the owner's own rules.** `rules.csv` is a plain
   list of `pattern, category, kind`. The first match wins. Card payments,
   transfers to savings and owner draws are excluded, so nothing is counted twice.
   Anything no rule matches goes to a review list. Nothing is guessed.
3. **Compares each line to budget.** Revenue over budget is favourable, and
   expenses over budget are not. Lines are flagged only when they are at least
   10% and $500 off budget, and both limits can be changed. Each flagged line
   lists the largest transactions behind it.
4. **Checks itself before anyone relies on it.** Every row for the month is
   accounted for, the checking account's running balance ties row to row, and
   the opening balance plus the month's activity equals the closing balance to
   the cent. It also looks for repeated rows and for spending with no budget.
5. **Hands the judgment calls to AI, without letting it touch the numbers.**
   `ai_review_prompt.md` is ready to paste into ChatGPT. It asks for
   categories for new payees, written as rules, and a short commentary that
   asks the owner a question wherever the data doesn't show a cause.
6. **Gets better each month.** The owner fills in `review_queue.csv`, and
   `--learn` turns each decision into a rule, so next month's queue is shorter.

See the finished sample in [`sample_output/report.html`](sample_output/report.html)
(download it and open it in a browser) and the draft owner note in
[`sample_output/owner_email.txt`](sample_output/owner_email.txt).

## Run it

Python 3.9 or later. Standard library only: nothing to install. Run these from the `month-end` folder.

```bash
python3 bva.py --example
```

```
Lantern & Oak Media (sample), November 2026
  Revenue     $28,480  budget    $24,500
  Expenses    $18,821  budget    $14,270
  Net          $9,659  budget    $10,230
  Flagged lines: 4, needs review: 5
  Checks: all passed
```

With your own files:

```bash
python3 bva.py --bank checking.csv card.csv --budget budget.csv --rules rules.csv \
  --month 2026-11 --business "Your business"
```

After you fill in `your_category` and `your_kind` in `output/review_queue.csv`:

```bash
python3 bva.py --learn output/review_queue.csv --rules rules.csv
```

Tests:

```bash
python3 -m unittest discover -s tests -v
```

## What you get in `output/`

| File | For |
|---|---|
| `report.html` | One-page report to read or print |
| `report.md` | The same report as text |
| `owner_email.txt` | Draft month-end note, facts only |
| `ai_review_prompt.md` | The AI step, ready to paste into ChatGPT |
| `variance.csv` | Line-by-line variance table |
| `transactions_categorized.csv` | Every row, its category and the rule that set it |
| `review_queue.csv` | Rows no rule matched, with blank columns for the owner's decision |

## Running it inside ChatGPT

See [CHATGPT.md](CHATGPT.md). An owner with ChatGPT can upload `bva.py` and the
CSVs and ask it to run the script, with no Python on their own computer.

## Subscription and vendor audit

`vendor_audit.py` reads a year or two of the same bank and card exports and
finds every recurring charge. It reuses the parsing in `bva.py`, so the same
files and the same `rules.csv` work (transfers and card payments are set aside).

It lists what to act on, with the dollars a year at stake:

- **Two plans for one tool**, such as a second plan nobody cancelled.
- **Double charges**: the same charge twice within three days.
- **Price rises**: a subscription that costs more than it did a year ago.
- **Renewals coming up**: yearly or quarterly charges due in the next 90 days.
- **Overlapping tools**: two active tools in the same category.
- **New this quarter** and **unknown payees**, for the owner to confirm.

A charge counts as a subscription when it repeats on a regular schedule at a
set price. Ads, contractors and other spend that varies every time are listed
as vendors instead. `vendors.csv` (`pattern, vendor, category`) is the owner's
list of who each payee is. It needs at least 13 months of exports to see yearly
renewals, and the report says so when it gets less.

```bash
python3 make_vendor_sample.py         # 24 months of invented exports
python3 vendor_audit.py --example     # writes output_vendor_audit/
python3 vendor_audit.py --bank checking.csv card.csv --rules rules.csv --vendors vendors.csv
```

The bundled run is in [`sample_output_vendor_audit/`](sample_output_vendor_audit/).
As with the month-end report, the script computes every number. The ChatGPT
prompt only names unknown payees, writes yes-or-no questions for the owner and
drafts refund or cancellation notes for the owner to send. Nothing is cancelled
automatically.

## Limits

- **Cash basis.** It reports money when it moves through the bank, not when it
  was earned or owed. An invoice paid late lands in the month it was paid.
- **Card timing.** Card purchases count in the month they were made, and the
  card payment itself is excluded.
- **Rules are only as good as the owner's list.** The first month needs the most
  review, and later months need much less.
- **It doesn't send anything.** The email is a draft for a person to check.
