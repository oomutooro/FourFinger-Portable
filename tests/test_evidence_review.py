import unittest

from evidence_review import decompose, ema_gap


class EvidenceReviewTests(unittest.TestCase):
    def test_two_sided_costs(self):
        for side in (1, -1):
            trade = {
                "entry": 100 + side * 0.05,
                "exit": 100 - side * 0.05,
                "side": side,
                "qty": 1,
                "pnl": -0.3,
            }
            result = decompose(trade)
            self.assertAlmostEqual(result["gross"], 0)
            self.assertAlmostEqual(result["fees"], 0.2)
            self.assertAlmostEqual(result["slip"], 0.1)
            with self.assertRaises(ValueError):
                decompose(dict(trade, pnl=-0.2))

    def test_ema_check_uses_only_matching_closed_candle(self):
        rows = [[0, 0, 0, 0, 99, 100], [300, 0, 0, 0, 105, 100]]
        self.assertEqual(ema_gap(rows, 300, 310), "-1.000%")
        self.assertEqual(ema_gap(rows, 300, 910), "Unavailable")
