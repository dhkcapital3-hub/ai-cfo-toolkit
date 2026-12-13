#!/usr/bin/env python3
"""Write 24 months of invented Chase exports for the vendor audit demo.

Business: Lantern & Oak Media (fictional), December 2024 to November 2026.
Every name and amount is made up. The data is built so the audit has
something real to find: a price rise, two plans for one tool, a double
charge, a cancelled tool, a new tool, and annual renewals coming up.
"""
from __future__ import annotations

import csv
import random
import datetime as dt
from decimal import Decimal
from pathlib import Path

OUT = Path(__file__).parent / "sample_data" / "vendor_audit"
START = (2024, 12)
MONTHS = 24


def months():
    y, m = START
    for _ in range(MONTHS):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def d(y, m, day):
    return dt.date(y, m, min(day, 28))


def ym(y, m):
    return f"{y}-{m:02d}"


def build():
    card, checking = [], []   # (date, description, amount, type)
    rng = random.Random(7)    # fixed seed: same files every run
    for y, m in months():
        k = ym(y, m)
        # ---- card: monthly subscriptions -------------------------------
        card.append((d(y, m, 2), "ADOBE *CREATIVE CLD", "-79.99" if k < "2026-06" else "-89.99"))
        card.append((d(y, m, 2), "EPIDEMIC SOUND", "-49.00"))
        card.append((d(y, m, 4), "FRAME.IO SUBSCRIPTION", "-75.00"))
        card.append((d(y, m, 5), "GOOGLE WORKSPACE", "-60.00" if k < "2026-04" else "-72.00"))
        card.append((d(y, m, 9), "DROPBOX BUSINESS", "-90.00"))
        card.append((d(y, m, 12), "GOOGLE *GOOGLE ONE", "-9.99"))
        card.append((d(y, m, 18), "NOTION LABS", "-48.00"))
        card.append((d(y, m, 21), "CANVA* PRO", "-55.00"))
        if k >= "2026-08":                       # second plan nobody cancelled
            card.append((d(y, m, 26), "CANVA* 104-2290 TEAMS", "-55.00"))
        card.append((d(y, m, 24), "SLACK TECHNOLOGIES", "-87.50"))
        card.append((d(y, m, 15), "ZOOM.US 888-799-9666", "-15.99"))
        if k == "2026-08":                       # charged twice
            card.append((d(y, m, 15), "ZOOM.US 888-799-9666", "-15.99"))
        if k <= "2026-04":                       # cancelled in April
            card.append((d(y, m, 7), "LOOM INC", "-15.00"))
        if k >= "2026-09":                       # new this autumn
            card.append((d(y, m, 3), "OTTER.AI", "-16.99"))
        # ---- card: annual renewals --------------------------------------
        if m == 1:
            card.append((d(y, 1, 23), "SQUARESPACE INC", "-216.00" if y == 2025 else "-276.00"))
        if m == 2:
            card.append((d(y, 2, 10), "ENVATO ELEMENTS", "-198.00"))
        # ---- card: ads (regular, amount varies) and one-offs ------------
        card.append((d(y, m, 6), "META ADS", f"-{rng.uniform(900, 2300):.2f}"))
        card.append((d(y, m, 8), "GOOGLE ADS", f"-{rng.uniform(800, 2100):.2f}"))
        if m in (3, 9):
            card.append((d(y, m, 13), "B&H PHOTO 800-606-6969", f"-{1200 + m * 40:.2f}"))
        if m in (4, 10):
            card.append((d(y, m, 16), "DELTA AIR LINES", "-412.40"))
        for day in sorted(rng.sample(range(1, 29), rng.randint(1, 4))):
            card.append((d(y, m, day), "SQ *BLUE BOTTLE COFFEE", f"-{rng.uniform(12, 48):.2f}"))
        # ---- checking ---------------------------------------------------
        checking.append((d(y, m, 1), "WEWORK MEMBERSHIP", "-1800.00", "ACH_DEBIT"))
        checking.append((d(y, m, 3), "ORIG CO NAME:BRIGHTLINE APPS SPONSORSHIP", "6500.00", "ACH_CREDIT"))
        checking.append((d(y, m, 20), "ORIG CO NAME:NORTHPEAK OUTDOOR SPONSORSHIP", "7000.00", "ACH_CREDIT"))
        checking.append((d(y, m, 22), "YOUTUBE PARTNER PAYOUT", f"{5600 + (m * 53) % 700:.2f}", "ACH_CREDIT"))
        checking.append((d(y, m, 4), "PAYPAL TRANSFER EDITOR M RIVERA", f"-{rng.uniform(2600, 4400):.2f}", "ACH_DEBIT"))
        checking.append((d(y, m, 18), "PAYPAL TRANSFER EDITOR K OSEI", f"-{rng.uniform(2200, 3900):.2f}", "ACH_DEBIT"))
        checking.append((d(y, m, 10), "BOOKKEEPING SERVICES LLC", "-650.00", "ACH_DEBIT"))
        checking.append((d(y, m, 27), "CHASE CARD AUTOPAY", "-PAYCARD", "LOAN_PMT"))
        checking.append((d(y, m, 25), "ONLINE TRANSFER TO OWNER DRAW", "-4000.00", "ACCT_XFER"))
        checking.append((d(y, m, 28), "MONTHLY SERVICE FEE", "-15.00", "FEE_TRANSACTION"))
    return card, checking


def write():
    OUT.mkdir(parents=True, exist_ok=True)
    card, checking = build()
    # Card payment each month = that month's card charges, paid from checking.
    by_month = {}
    for date, _, amt in card:
        by_month[ym(date.year, date.month)] = by_month.get(ym(date.year, date.month), Decimal(0)) + Decimal(amt)
    checking = [(dt_, desc, f"{by_month[ym(dt_.year, dt_.month)]:.2f}" if amt == "-PAYCARD" else amt, typ)
                for dt_, desc, amt, typ in checking]
    # Card file: newest first, Chase card layout.
    card.sort(key=lambda r: (r[0], r[1]), reverse=True)
    with open(OUT / "chase_card_24m.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Transaction Date", "Post Date", "Description", "Category", "Type", "Amount", "Memo"])
        for date, desc, amt in card:
            s = date.strftime("%m/%d/%Y")
            w.writerow([s, s, desc, "Shopping", "Sale", amt, ""])
    # Checking file: oldest-first running balance, written newest first.
    checking.sort(key=lambda r: (r[0], r[1]))
    bal = Decimal("31250.00")
    rows = []
    for date, desc, amt, typ in checking:
        bal += Decimal(amt)
        rows.append([("CREDIT" if Decimal(amt) > 0 else "DEBIT"), date.strftime("%m/%d/%Y"),
                     desc, amt, typ, f"{bal:.2f}", ""])
    with open(OUT / "chase_checking_24m.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Details", "Posting Date", "Description", "Amount", "Type", "Balance", "Check or Slip #"])
        w.writerows(reversed(rows))
    # Owner-maintained vendor list: what each payee is and what it's for.
    vendors = [
        ("ADOBE", "Adobe Creative Cloud", "Design & editing"),
        ("CANVA", "Canva", "Design & editing"),
        ("EPIDEMIC SOUND", "Epidemic Sound", "Music licensing"),
        ("ENVATO", "Envato Elements", "Stock assets"),
        ("FRAME.IO", "Frame.io", "Video review"),
        ("GOOGLE WORKSPACE", "Google Workspace", "Email & docs"),
        ("GOOGLE ONE", "Google One", "File storage"),
        ("DROPBOX", "Dropbox", "File storage"),
        ("NOTION", "Notion", "Notes & planning"),
        ("SLACK", "Slack", "Team chat"),
        ("ZOOM", "Zoom", "Video calls"),
        ("LOOM", "Loom", "Video messages"),
        ("SQUARESPACE", "Squarespace", "Website"),
        ("WEWORK", "WeWork", "Rent & coworking"),
        ("BOOKKEEPING", "Bookkeeper", "Professional fees"),
        ("META ADS", "Meta Ads", "Advertising"),
        ("GOOGLE ADS", "Google Ads", "Advertising"),
        ("EDITOR M RIVERA", "M. Rivera (editor)", "Contractors"),
        ("EDITOR K OSEI", "K. Osei (editor)", "Contractors"),
        ("B&H PHOTO", "B&H Photo", "Equipment"),
        ("DELTA", "Delta", "Travel"),
        ("BLUE BOTTLE", "Blue Bottle Coffee", "Meals"),
        ("SERVICE FEE", "Chase", "Bank fees"),
    ]
    with open(OUT / "vendors.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pattern", "vendor", "category"])
        w.writerows(vendors)


if __name__ == "__main__":
    write()
    print(f"Wrote sample exports to {OUT}")
