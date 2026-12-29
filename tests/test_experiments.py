"""Controlled checks for the historical rule comparisons."""

import unittest
from unittest.mock import patch

import backtest
import experiments
import live


def sample():
    rows = [[(i + 1) * 300, 100, 101, 99, 100, 1] for i in range(70)]
    return {"symbol": "BTC", "frame": "M5", "start": 100000, "rows": rows, "labels": {}}


class ExperimentTests(unittest.TestCase):
    def test_cross_uses_closed_candles_and_requires_new_transition(self):
        rows = sample()["rows"]
        rows[59][4] = 109
        rows[60][4] = 109
        rows[61][4] = 70
        steps = [(i, ["trend", "bounce"], ["breakout"], 1) for i in range(59, 63)]
        btc = {rows[i][0]: True for i in (59, 60, 61)}
        signals = experiments.entry_variants(rows, steps, btc, True)
        for name in ("cross", "confirmed"):
            self.assertEqual([s[1] for s in signals[name]], [[], ["EMA 5/8"], [], []])
            self.assertEqual(signals[name][-1][2], ["EMA 5/8"])
        self.assertEqual(signals["alignment"][2][1], ["trend", "bounce"])
        self.assertEqual(signals["alignment"][3][2], ["breakout"])
        self.assertEqual(signals["regime"][0][1], ["bounce"])
        self.assertEqual(signals["regime"][1][1], ["trend"])
        self.assertFalse(experiments.entry_variants(rows, steps, {}, True)["cross"][1][1])
        for r in rows[60:]:
            r[1:5] = [100, 220, 10, 10]
        changed = experiments.entry_variants(rows, steps, btc, True)
        for name in changed:
            self.assertEqual(signals[name][:2], changed[name][:2])
        with self.assertRaises(ValueError):
            experiments.entry_variants(rows, [(4, [], [], 1)], {}, False)

    def test_trailing_stop_only_tightens_after_close_and_respects_open_gaps(self):
        data = sample()
        rows = data["rows"]
        rows[25][1:5] = [100, 107, 99, 106]
        steps = [(25, ["trend"], [], 1)]
        first = backtest.replay(data, {}, steps=steps, trail_atr=2)
        self.assertFalse(first["trades"])
        self.assertTrue(first["unfinished"])
        rows[26][1:5] = [106, 106.5, 105.1, 106]
        rows[27][1:5] = [106, 106, 104.6, 105]
        steps.extend([(26, [], [], 2), (27, [], [], 2)])
        trade = backtest.replay(data, {}, steps=steps, trail_atr=2)["trades"][0]
        self.assertEqual(trade[5], "Trailing stop")
        self.assertAlmostEqual(trade[-1], 105 * (1 - live.slip))
        rows[27][1:5] = [102, 105, 101, 103]
        gap = backtest.replay(data, {}, steps=steps, trail_atr=2)["trades"][0]
        self.assertEqual(gap[3], rows[27][0])
        self.assertAlmostEqual(gap[-1], 102 * (1 - live.slip))
        self.assertFalse(backtest.replay(data, {}, steps=steps)["trades"])

    def test_target_competes_with_original_stop(self):
        data = sample()
        rows = data["rows"]
        rows[25][2] = 104
        steps = [(25, ["trend"], [], 1)]
        trade = backtest.replay(data, {}, steps=steps, target_atr=2)["trades"][0]
        self.assertEqual(trade[5], "Target")
        self.assertAlmostEqual(trade[-1], (trade[6] + 2) * (1 - live.slip))
        rows[25][3] = 97
        self.assertEqual(
            backtest.replay(data, {}, steps=steps, target_atr=2)["trades"][0][5], "Stop"
        )

    def test_independent_periods_close_at_own_boundary_and_pay_costs(self):
        data = sample()
        steps = [(i, ["trend"] if i in (60, 67) else [], [], 1) for i in range(60, 70)]
        reference = backtest.replay(data, {}, steps=steps)
        self.assertEqual(len(reference["unfinished"]), 1)
        with patch("backtest.decisions", return_value=steps):
            item = experiments.experiment(data, {}, reference)
            with self.assertRaisesRegex(ValueError, "baseline"):
                experiments.experiment(data, {}, {**reference, "trades": [[]]})
        early, late = item["tests"]["current"]
        self.assertEqual(item["split"], data["rows"][67][0])
        self.assertEqual(early[0][3], item["split"])
        self.assertEqual(late[0][2], item["split"])
        self.assertEqual(late[0][3], item["until"])
        for trade in early + late:
            self.assertEqual(trade[5], "Period end")
            self.assertLess(trade[4], 0)
        self.assertFalse(reference["trades"])
