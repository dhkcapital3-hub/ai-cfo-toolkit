# Running the month-end report in ChatGPT

This is how a business owner with ChatGPT can run the report without installing
anything. It uses ChatGPT's ability to run Python on uploaded files.

## First month

1. Download last month's activity from the bank and the card as CSV files.
2. Fill in `budget.csv` with one row per category: month, category,
   revenue or expense, and the monthly budget.
3. Start with the sample `rules.csv` and change the categories to your own.
4. In a new ChatGPT chat, upload `bva.py`, the bank and card CSVs,
   `budget.csv` and `rules.csv`, then send:

   > Run `python3 bva.py --bank <bank file> <card file> --budget budget.csv
   > --rules rules.csv --business "<my business>" --out output`.
   > Show me the printed summary and let me download report.html and
   > review_queue.csv. Don't change any numbers the script produces.

5. Then send the contents of `output/ai_review_prompt.md`. ChatGPT suggests a
   category for each new payee and drafts the commentary.
6. Accept or change each suggestion in `review_queue.csv`, then ask ChatGPT to run
   `python3 bva.py --learn output/review_queue.csv --rules rules.csv` and run
   the report again. Keep the updated `rules.csv` for next month.

## Every month after

Upload the new exports with your saved `budget.csv` and `rules.csv`, run the same
command, and look only at the flagged lines and the short review list.

## Good habits

- Delete the account number column from exports before uploading them anywhere.
- Read the Checks section first. If a check fails, fix the input before trusting
  the totals.
- The draft email is a starting point. Read it before you send it.
