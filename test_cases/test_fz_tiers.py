"""The freeze tier thresholds in Agents/Fz_Tiers.py must match the calibration table they were rounded from (refit -> rerun Fz_calibration_table_v6.py -> this test)."""
import csv, math, re, unittest
from pathlib import Path
from Agents import Fz_Tiers as T

class FzTiersTests(unittest.TestCase):
    def setUp(self):
        with open(T.TABLE, newline="") as f: self.rows = list(csv.DictReader(f))

    def edges(self):
        return [float(r["bin"].strip("()[]").split(",")[1]) for r in self.rows[1:]]

    def test_thresholds_are_rounded_roots_of_table_quantiles(self):
        e = self.edges()   # upper edges of the bins: p50, p75, p90, p97, top
        got = (round(math.sqrt(e[0]), 1), round(math.sqrt(e[2]), 1), round(math.sqrt(e[3]), 1))
        self.assertEqual(got, (T.ELEVATED, T.LIKELY, T.SEVERE))

    def test_bins_and_tiers_agree(self):
        b = T.tier_bins()
        self.assertEqual([x["lower"] for x in b][1:], [T.ELEVATED, T.LIKELY, T.SEVERE])
        self.assertEqual([t[0] for t in T.tiers()][:3], [T.SEVERE, T.LIKELY, T.ELEVATED])

    def test_notes_cover_every_tier(self):
        self.assertEqual([n[1] for n in T.notes()], ["severe", "likely", "elevated", "baseline"])

if __name__ == "__main__":
    unittest.main()
