import datetime as dt
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import bva  # noqa: E402
import vendor_audit as va  # noqa: E402

SD = HERE / "sample_data" / "vendor_audit"


def txn(day, desc, amt, row=1):
    return bva.Txn("t.csv", row, day, desc, Decimal(amt))


class Helpers(unittest.TestCase):
    def test_series_key_drops_reference_numbers(self):
        self.assertEqual(va.series_key("ZOOM.US 888-799-9666"), "ZOOM.US")
        self.assertEqual(va.series_key("CANVA* 104-2290 TEAMS"), "CANVA* TEAMS")

    def test_monthly_steady_is_subscription(self):
        s = va.Series("X", "X", "Tools", True,
                      [txn(dt.date(2026, m, 3), "X", "-10.00", m) for m in range(1, 12)])
        va.classify(s, dt.date(2026, 11, 30))
        self.assertEqual((s.cadence, s.stable, s.status), ("monthly", True, "active"))
        self.assertEqual(s.annual_cost, Decimal("120.00"))

    def test_varying_amounts_are_not_a_subscription(self):
        amts = ["-900", "-1400", "-1100", "-2000", "-1250", "-1700", "-980"]
        s = va.Series("ADS", "Ads", "Advertising", True,
                      [txn(dt.date(2026, i + 1, 6), "ADS", a, i) for i, a in enumerate(amts)])
        va.classify(s, dt.date(2026, 7, 31))
        self.assertEqual(s.cadence, "monthly")
        self.assertFalse(s.stable)

    def test_stopped_and_double_charge(self):
        charges = [txn(dt.date(2026, m, 7), "LOOM", "-15.00", m) for m in range(1, 5)]
        charges.append(txn(dt.date(2026, 4, 7), "LOOM", "-15.00", 99))
        s = va.Series("LOOM", "Loom", "Video", True, charges)
        va.classify(s, dt.date(2026, 11, 30))
        self.assertEqual(s.status, "stopped")
        self.assertEqual(len(s.double_charges), 1)


class Sample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.r = va.run([SD / "chase_checking_24m.csv", SD / "chase_card_24m.csv"],
                       HERE / "sample_data" / "rules.csv", SD / "vendors.csv", cls.tmp.name,
                       business="Lantern & Oak Media")
        cls.kinds = {}
        for a in cls.r["actions"]:
            cls.kinds.setdefault(a.kind, []).append(a)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_checks_pass(self):
        self.assertTrue(all(c.ok for c in self.r["checks"]))

    def test_finds_what_was_planted(self):
        self.assertEqual([a.vendor for a in self.kinds["duplicate plan"]], ["Canva"])
        self.assertEqual(self.kinds["duplicate plan"][0].at_stake, Decimal("660.00"))
        self.assertEqual([(a.vendor, a.at_stake) for a in self.kinds["double charge"]], [("Zoom", Decimal("15.99"))])
        self.assertEqual({a.vendor for a in self.kinds["price rise"]}, {"Google Workspace", "Adobe Creative Cloud", "Squarespace"})
        self.assertEqual({a.vendor for a in self.kinds["renewal"]}, {"Squarespace", "Envato Elements"})
        self.assertEqual([a.vendor for a in self.kinds["new"]], ["Otter.Ai"])
        stopped = [s.vendor for s in self.r["summary"]["stopped"]]
        self.assertEqual(stopped, ["Loom"])

    def test_no_false_overlaps_for_ads_or_contractors(self):
        overlaps = {a.vendor for a in self.kinds["overlap"]}
        self.assertEqual(overlaps, {"Adobe Creative Cloud + Canva", "Dropbox + Google One"})

    def test_totals(self):
        sm = self.r["summary"]
        self.assertEqual(sm["subs"], 17)
        self.assertEqual(sm["wasted"], Decimal("675.99"))

    def test_outputs_written(self):
        for name in ("report.html", "report.md", "owner_email.txt", "ai_review_prompt.md",
                     "subscriptions.csv", "vendor_spend.csv", "actions.csv"):
            self.assertTrue((Path(self.tmp.name) / name).stat().st_size > 0, name)


if __name__ == "__main__":
    unittest.main()
