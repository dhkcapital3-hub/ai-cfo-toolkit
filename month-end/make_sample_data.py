#!/usr/bin/env python3
"""Writes the made-up sample files for a fictional business, Lantern & Oak Media.

Every name, amount and balance here is invented. Run it again to rebuild
sample_data/ exactly (no randomness).
"""
import csv
from decimal import Decimal as D
from pathlib import Path

OUT = Path(__file__).resolve().parent / "sample_data"

# (date, description, amount, chase "Type") -- inflows positive, outflows negative
CHECKING = [
    # ---- October 2026 ----
    ("10/01/2026", "WEWORK MEMBERSHIP OCT", "-1800.00", "ACH_DEBIT"),
    ("10/03/2026", "ORIG CO NAME:NORTHPEAK OUTDOOR SPONSORSHIP", "7000.00", "ACH_CREDIT"),
    ("10/05/2026", "PAYPAL TRANSFER EDITOR M RIVERA INV 1009", "-3800.00", "ACH_DEBIT"),
    ("10/07/2026", "ONLINE TRANSFER TO SAV XXXX", "-3000.00", "ACCT_XFER"),
    ("10/10/2026", "CHASE CREDIT CRD AUTOPAY", "-4210.55", "ACH_DEBIT"),
    ("10/12/2026", "ORIG CO NAME:HALVERSON CONSULTING WORKSHOP", "4000.00", "ACH_CREDIT"),
    ("10/15/2026", "GOOGLE YOUTUBE PARTNER PAYMT", "6380.22", "ACH_CREDIT"),
    ("10/18/2026", "PAYPAL TRANSFER EDITOR K OSEI INV 2210", "-3550.00", "ACH_DEBIT"),
    ("10/20/2026", "ORIG CO NAME:BRIGHTLINE APPS SPONSORSHIP", "6500.00", "ACH_CREDIT"),
    ("10/22/2026", "LEDGERWISE BOOKKEEPING", "-650.00", "ACH_DEBIT"),
    ("10/25/2026", "ONLINE TRANSFER TO OWNER DRAW", "-4000.00", "ACCT_XFER"),
    ("10/31/2026", "MONTHLY SERVICE FEE", "-15.00", "FEE_TRANSACTION"),
    # ---- November 2026 ----
    ("11/01/2026", "WEWORK MEMBERSHIP NOV", "-1800.00", "ACH_DEBIT"),
    ("11/03/2026", "ORIG CO NAME:NORTHPEAK OUTDOOR SPONSORSHIP", "7000.00", "ACH_CREDIT"),
    ("11/04/2026", "PAYPAL TRANSFER EDITOR M RIVERA INV 1014", "-3800.00", "ACH_DEBIT"),
    ("11/06/2026", "ONLINE TRANSFER TO SAV XXXX", "-5000.00", "ACCT_XFER"),
    ("11/10/2026", "CHASE CREDIT CRD AUTOPAY", "-5122.40", "ACH_DEBIT"),
    ("11/12/2026", "ORIG CO NAME:HALVERSON CONSULTING WORKSHOP", "4000.00", "ACH_CREDIT"),
    ("11/14/2026", "PAYPAL TRANSFER EDITOR J PARK RUSH EDIT", "-2300.00", "ACH_DEBIT"),
    ("11/15/2026", "GOOGLE YOUTUBE PARTNER PAYMT", "5980.40", "ACH_CREDIT"),
    ("11/17/2026", "ZELLE PAYMENT TO S LIN 88213", "-450.00", "QUICKPAY_DEBIT"),
    ("11/18/2026", "PAYPAL TRANSFER EDITOR K OSEI INV 2231", "-3550.00", "ACH_DEBIT"),
    ("11/20/2026", "ORIG CO NAME:BRIGHTLINE APPS SPONSORSHIP", "6500.00", "ACH_CREDIT"),
    ("11/21/2026", "ORIG CO NAME:CASCADE COFFEE CO SPONSORSHIP", "5000.00", "ACH_CREDIT"),
    ("11/22/2026", "LEDGERWISE BOOKKEEPING", "-650.00", "ACH_DEBIT"),
    ("11/24/2026", "REMOTE ONLINE DEPOSIT 4471", "1250.00", "CHECK_DEPOSIT"),
    ("11/25/2026", "ONLINE TRANSFER TO OWNER DRAW", "-4000.00", "ACCT_XFER"),
    ("11/30/2026", "MONTHLY SERVICE FEE", "-15.00", "FEE_TRANSACTION"),
    ("11/30/2026", "WIRE FEE", "-30.00", "FEE_TRANSACTION"),
]
OPENING_BALANCE = D("31250.00")

# (transaction date, description, chase category, type, amount) -- purchases negative
CARD = [
    # ---- October 2026 ----
    ("10/02/2026", "ADOBE *CREATIVE CLD", "Shopping", "Sale", "-89.99"),
    ("10/02/2026", "EPIDEMIC SOUND", "Shopping", "Sale", "-49.00"),
    ("10/04/2026", "FRAME.IO SUBSCRIPTION", "Shopping", "Sale", "-75.00"),
    ("10/05/2026", "GOOGLE WORKSPACE", "Shopping", "Sale", "-72.00"),
    ("10/06/2026", "META ADS", "Shopping", "Sale", "-950.00"),
    ("10/09/2026", "GOOGLE ADS", "Shopping", "Sale", "-880.00"),
    ("10/11/2026", "DROPBOX BUSINESS", "Shopping", "Sale", "-90.00"),
    ("10/13/2026", "DELTA AIR LINES", "Travel", "Sale", "-486.20"),
    ("10/14/2026", "HILTON GARDEN INN", "Travel", "Sale", "-318.40"),
    ("10/16/2026", "SWEETGREEN", "Food & Drink", "Sale", "-64.75"),
    ("10/19/2026", "B&H PHOTO 800-606-6969", "Shopping", "Sale", "-412.00"),
    ("10/21/2026", "NOTION LABS", "Shopping", "Sale", "-48.00"),
    ("10/23/2026", "CANVA* PRO", "Shopping", "Sale", "-55.00"),
    ("10/27/2026", "JOES PIZZA BROOKLYN", "Food & Drink", "Sale", "-118.30"),
    ("10/29/2026", "SLACK TECHNOLOGIES", "Shopping", "Sale", "-87.50"),
    ("10/30/2026", "SQ *BLUE BOTTLE COFFEE", "Food & Drink", "Sale", "-42.10"),
    ("10/10/2026", "AUTOMATIC PAYMENT - THANK YOU", "", "Payment", "4210.55"),
    # ---- November 2026 ----
    ("11/02/2026", "ADOBE *CREATIVE CLD", "Shopping", "Sale", "-89.99"),
    ("11/02/2026", "EPIDEMIC SOUND", "Shopping", "Sale", "-49.00"),
    ("11/04/2026", "FRAME.IO SUBSCRIPTION", "Shopping", "Sale", "-75.00"),
    ("11/05/2026", "GOOGLE WORKSPACE", "Shopping", "Sale", "-72.00"),
    ("11/05/2026", "META ADS", "Shopping", "Sale", "-1640.00"),
    ("11/08/2026", "GOOGLE ADS", "Shopping", "Sale", "-1600.00"),
    ("11/09/2026", "DROPBOX BUSINESS", "Shopping", "Sale", "-90.00"),
    ("11/11/2026", "OPUSCLIP AI", "Shopping", "Sale", "-228.00"),
    ("11/12/2026", "B&H PHOTO 800-606-6969", "Shopping", "Sale", "-2349.00"),
    ("11/13/2026", "AMTRAK", "Travel", "Sale", "-212.00"),
    ("11/13/2026", "SWEETGREEN", "Food & Drink", "Sale", "-58.20"),
    ("11/16/2026", "AMZN MKTP US*2K41Z7", "Shopping", "Sale", "-163.48"),
    ("11/18/2026", "NOTION LABS", "Shopping", "Sale", "-48.00"),
    ("11/19/2026", "CANVA* PRO", "Shopping", "Sale", "-55.00"),
    ("11/20/2026", "UBER *TRIP", "Travel", "Sale", "-41.60"),
    ("11/21/2026", "HOTEL INDIGO", "Travel", "Sale", "-158.40"),
    ("11/23/2026", "JOES PIZZA BROOKLYN", "Food & Drink", "Sale", "-131.90"),
    ("11/24/2026", "SLACK TECHNOLOGIES", "Shopping", "Sale", "-87.50"),
    ("11/26/2026", "B&H PHOTO 800-606-6969", "Shopping", "Return", "120.00"),
    ("11/27/2026", "SQ *BLUE BOTTLE COFFEE", "Food & Drink", "Sale", "-38.75"),
    ("11/28/2026", "SQ *KAI'S KITCHEN", "Food & Drink", "Sale", "-57.30"),
    ("11/10/2026", "AUTOMATIC PAYMENT - THANK YOU", "", "Payment", "5122.40"),
]

BUDGET = {  # category: (kind, monthly budget) -- same for Oct and Nov
    "Sponsorships": ("revenue", "14000"),
    "Platform payouts": ("revenue", "6500"),
    "Consulting & workshops": ("revenue", "4000"),
    "Contractors": ("expense", "7500"),
    "Software & subscriptions": ("expense", "700"),
    "Advertising": ("expense", "2000"),
    "Rent & coworking": ("expense", "1800"),
    "Equipment": ("expense", "500"),
    "Travel": ("expense", "800"),
    "Meals": ("expense", "300"),
    "Professional fees": ("expense", "650"),
    "Bank fees": ("expense", "20"),
}

RULES = [  # pattern, category, kind -- first match wins
    ("AUTOPAY", "Credit card payment", "exclude"),
    ("AUTOMATIC PAYMENT - THANK YOU", "Credit card payment", "exclude"),
    ("TRANSFER TO SAV", "Transfer to savings", "exclude"),
    ("OWNER DRAW", "Owner draw", "exclude"),
    ("SPONSORSHIP", "Sponsorships", "revenue"),
    ("YOUTUBE PARTNER", "Platform payouts", "revenue"),
    ("CONSULTING", "Consulting & workshops", "revenue"),
    ("EDITOR", "Contractors", "expense"),
    ("WEWORK", "Rent & coworking", "expense"),
    ("BOOKKEEPING", "Professional fees", "expense"),
    ("SERVICE FEE", "Bank fees", "expense"),
    ("WIRE FEE", "Bank fees", "expense"),
    ("META ADS", "Advertising", "expense"),
    ("GOOGLE ADS", "Advertising", "expense"),
    ("ADOBE", "Software & subscriptions", "expense"),
    ("EPIDEMIC SOUND", "Software & subscriptions", "expense"),
    ("FRAME.IO", "Software & subscriptions", "expense"),
    ("GOOGLE WORKSPACE", "Software & subscriptions", "expense"),
    ("DROPBOX", "Software & subscriptions", "expense"),
    ("NOTION", "Software & subscriptions", "expense"),
    ("CANVA", "Software & subscriptions", "expense"),
    ("SLACK", "Software & subscriptions", "expense"),
    ("B&H PHOTO", "Equipment", "expense"),
    ("DELTA", "Travel", "expense"),
    ("HILTON", "Travel", "expense"),
    ("AMTRAK", "Travel", "expense"),
    ("UBER *TRIP", "Travel", "expense"),
    ("HOTEL", "Travel", "expense"),
    ("SWEETGREEN", "Meals", "expense"),
    ("JOES PIZZA", "Meals", "expense"),
    ("BLUE BOTTLE", "Meals", "expense"),
]


def main():
    OUT.mkdir(exist_ok=True)
    # Chase checking exports list newest first, with the balance after each row.
    bal = OPENING_BALANCE
    rows = []
    for date, desc, amt, typ in CHECKING:
        bal += D(amt)
        rows.append(["CREDIT" if D(amt) > 0 else "DEBIT", date, desc, amt, typ, f"{bal:.2f}", ""])
    with open(OUT / "chase_checking.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Details", "Posting Date", "Description", "Amount", "Type", "Balance", "Check or Slip #"])
        w.writerows(reversed(rows))

    card = sorted(CARD, key=lambda r: (r[0][6:], r[0][:2], r[0][3:5]), reverse=True)
    with open(OUT / "chase_card.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Transaction Date", "Post Date", "Description", "Category", "Type", "Amount", "Memo"])
        for date, desc, cat, typ, amt in card:
            w.writerow([date, date, desc, cat, typ, amt, ""])

    with open(OUT / "budget.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["month", "category", "kind", "budget"])
        for month in ("2026-10", "2026-11"):
            for cat, (kind, amt) in BUDGET.items():
                w.writerow([month, cat, kind, amt])

    with open(OUT / "rules.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pattern", "category", "kind"])
        w.writerows(RULES)
    print(f"Wrote sample files to {OUT}")


if __name__ == "__main__":
    main()
