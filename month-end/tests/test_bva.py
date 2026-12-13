import csv
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import bva  # noqa: E402


def write(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


class Units(unittest.TestCase):
    def test_money_handles_symbols_commas_and_brackets(self):
        self.assertEqual(bva.money("$1,234.50"), D("1234.50"))
        self.assertEqual(bva.money("(45.00)"), D("-45.00"))
        self.assertEqual(bva.money(""), D("0"))

    def test_layout_detection(self):
        self.assertEqual(bva.detect_layout(["Details", "Posting Date", "Description", "Amount", "Type", "Balance"]), "chase_checking")
        self.assertEqual(bva.detect_layout(["Transaction Date", "Post Date", "Description", "Amount"]), "chase_card")
        self.assertEqual(bva.detect_layout(["Date", "Description", "Amount"]), "generic")
        with self.assertRaises(ValueError):
            bva.detect_layout(["When", "What"])

    def test_first_matching_rule_wins_and_unmatched_goes_to_review(self):
        t1 = bva.Txn("x", 1, bva.parse_date("11/01/2026"), "CHASE CREDIT CRD AUTOPAY", D("-10"))
        t2 = bva.Txn("x", 2, bva.parse_date("11/01/2026"), "Mystery vendor", D("-10"))
        rules = [bva.Rule("AUTOPAY", "Card payment", "exclude"), bva.Rule("CHASE", "Bank fees", "expense")]
        bva.categorise([t1, t2], rules)
        self.assertEqual((t1.category, t1.kind, t1.rule), ("Card payment", "exclude", "AUTOPAY"))
        self.assertEqual(t2.kind, "review")

    def test_favourability_and_flag_thresholds(self):
        d = bva.parse_date("11/05/2026")
        txns = [
            bva.Txn("x", 1, d, "rev", D("12000"), category="Sales", kind="revenue"),
            bva.Txn("x", 2, d, "ads", D("-2600"), category="Ads", kind="expense"),
            bva.Txn("x", 3, d, "soft", D("-780"), category="Software", kind="expense"),
        ]
        budget = {"Sales": ("revenue", D("10000")), "Ads": ("expense", D("2000")), "Software": ("expense", D("700"))}
        lines = {l.category: l for l in bva.compare(txns, budget, "2026-11")}
        self.assertTrue(lines["Sales"].favourable and lines["Sales"].breach)        # +2,000, +20%
        self.assertFalse(lines["Ads"].favourable)
        self.assertTrue(lines["Ads"].breach)                                         # +600, +30%
        self.assertFalse(lines["Software"].breach)                                   # +80: under $500

    def test_refund_reduces_expense(self):
        d = bva.parse_date("11/05/2026")
        txns = [bva.Txn("c", 1, d, "buy", D("-300"), category="Equipment", kind="expense"),
                bva.Txn("c", 2, d, "return", D("120"), category="Equipment", kind="expense")]
        self.assertEqual(bva.actuals(txns, "2026-11")["Equipment"], D("180"))

    def test_balance_break_is_caught(self):
        d = bva.parse_date("11/05/2026")
        good = [bva.Txn("b", 1, d, "a", D("-10"), balance=D("90")), bva.Txn("b", 2, d, "b", D("100"), balance=D("100"))]
        self.assertEqual(bva.balance_continuity(good), (1, 0))
        bad = [bva.Txn("b", 1, d, "a", D("-10"), balance=D("95")), good[1]]
        self.assertEqual(bva.balance_continuity(bad), (1, 1))

    def test_pattern_from_drops_reference_numbers(self):
        self.assertEqual(bva.pattern_from("AMZN MKTP US*2K41Z7"), "AMZN MKTP")
        self.assertEqual(bva.pattern_from("ZELLE PAYMENT TO S LIN 88213"), "ZELLE PAYMENT TO S LIN")


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_sample_run_ties_out(self):
        s = ROOT / "sample_data"
        r = bva.run([s / "chase_checking.csv", s / "chase_card.csv"], s / "budget.csv", s / "rules.csv",
                    self.tmp, business="Test", generated="2026-12-13")
        self.assertEqual(r["month"], "2026-11")
        self.assertTrue(all(c.ok for c in r["checks"]), [c for c in r["checks"] if not c.ok])
        t = r["totals"]
        self.assertEqual(t["revenue_actual"], D("28480.40"))
        self.assertEqual(len(r["review"]), 5)
        for name in ("report.html", "report.md", "owner_email.txt", "ai_review_prompt.md",
                     "variance.csv", "transactions_categorized.csv", "review_queue.csv"):
            self.assertTrue((self.tmp / name).exists(), name)
        # Every row lands somewhere: P&L + excluded + review = cash movement
        with open(self.tmp / "transactions_categorized.csv") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 29 + 39)

    def test_learn_turns_decisions_into_rules(self):
        s = ROOT / "sample_data"
        rules = self.tmp / "rules.csv"
        shutil.copy(s / "rules.csv", rules)
        bva.run([s / "chase_checking.csv", s / "chase_card.csv"], s / "budget.csv", rules, self.tmp)
        with open(self.tmp / "review_queue.csv") as f:
            q = list(csv.DictReader(f))
        for row in q:
            row["your_category"], row["your_kind"] = "Software & subscriptions", "expense"
        write(self.tmp / "review_queue.csv", list(q[0].keys()), [list(r.values()) for r in q])
        added = bva.learn(self.tmp / "review_queue.csv", rules)
        self.assertEqual(len(added), 5)
        r = bva.run([s / "chase_checking.csv", s / "chase_card.csv"], s / "budget.csv", rules, self.tmp)
        self.assertEqual(len(r["review"]), 0)
        self.assertEqual(bva.learn(self.tmp / "review_queue.csv", rules), [])  # no duplicates


if __name__ == "__main__":
    unittest.main()
