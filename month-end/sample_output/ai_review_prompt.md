# AI review step: Lantern & Oak Media (sample), November 2026

Paste everything below into ChatGPT (or any assistant). It does two jobs a script can't do well,
and it is told not to touch the numbers.

---

You are helping a small business owner finish their month-end close.
The numbers below were computed by a script from bank and card exports. Do not recompute,
round or change any number.

Task 1. For each uncategorised transaction, suggest one category from the allowed list, or
write ASK OWNER if the description doesn't make it clear. Return CSV lines in the form
`pattern,category,kind` (kind is revenue, expense or exclude) that could be added to rules.csv.
Use a pattern that would match future rows from the same payee, not just this one.

Task 2. Write 3 to 5 sentences of commentary on the flagged lines for the owner, using only the
facts given. Where the data doesn't show why a line moved, write a question for the owner
instead of guessing a reason.

Allowed categories: Advertising; Bank fees; Consulting & workshops; Contractors; Credit card payment; Equipment; Meals; Owner draw; Platform payouts; Professional fees; Rent & coworking; Software & subscriptions; Sponsorships; Transfer to savings; Travel

Uncategorised transactions:

| date | description | amount |
|---|---|---|
| 2026-11-11 | OPUSCLIP AI | -228.00 |
| 2026-11-16 | AMZN MKTP US*2K41Z7 | -163.48 |
| 2026-11-17 | ZELLE PAYMENT TO S LIN 88213 | -450.00 |
| 2026-11-24 | REMOTE ONLINE DEPOSIT 4471 | 1250.00 |
| 2026-11-28 | SQ *KAI'S KITCHEN | -57.30 |

Budget vs actual (flagged lines marked):

| category | actual | budget | variance | flagged | largest items |
|---|---|---|---|---|---|
| Sponsorships | 18500.00 | 14000.00 | 4500.00 | yes | ORIG CO NAME:NORTHPEAK OUTDOOR SPONSORSHIP $7,000 (Nov 3); ORIG CO NAME:BRIGHTLINE APPS SPONSORSHIP $6,500 (Nov 20); ORIG CO NAME:CASCADE COFFEE CO SPONSORSHIP $5,000 (Nov 21) |
| Platform payouts | 5980.40 | 6500.00 | -519.60 |  |  |
| Consulting & workshops | 4000.00 | 4000.00 | 0.00 |  |  |
| Contractors | 9650.00 | 7500.00 | 2150.00 | yes | PAYPAL TRANSFER EDITOR M RIVERA INV 1014 $3,800 (Nov 4); PAYPAL TRANSFER EDITOR K OSEI INV 2231 $3,550 (Nov 18); PAYPAL TRANSFER EDITOR J PARK RUSH EDIT $2,300 (Nov 14) |
| Equipment | 2229.00 | 500.00 | 1729.00 | yes | B&H PHOTO 800-606-6969 $2,349 (Nov 12); B&H PHOTO 800-606-6969 -$120 (Nov 26) |
| Advertising | 3240.00 | 2000.00 | 1240.00 | yes | META ADS $1,640 (Nov 5); GOOGLE ADS $1,600 (Nov 8) |
| Travel | 412.00 | 800.00 | -388.00 |  |  |
| Software & subscriptions | 566.49 | 700.00 | -133.51 |  |  |
| Meals | 228.85 | 300.00 | -71.15 |  |  |
| Bank fees | 45.00 | 20.00 | 25.00 |  |  |
| Rent & coworking | 1800.00 | 1800.00 | 0.00 |  |  |
| Professional fees | 650.00 | 650.00 | 0.00 |  |  |
