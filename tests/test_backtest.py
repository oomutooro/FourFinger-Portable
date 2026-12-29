"""Offline causality, cost, and history checks for the strategy report."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backtest
import history
import live
import portfolio
from conditions import condition


def candles(n, step=60):
    return [
        [(i + 1) * step, 100 + i / 10, 101 + i / 10, 99 + i / 10, 100 + i / 10, 1.0]
        for i in range(n)
    ]


class HistoricalTests(unittest.TestCase):
    def test_conditions_only_use_pre_entry_history(self):
        up = list(range(10, 31))
        self.assertEqual(condition(up), "Rising")
        self.assertEqual(condition(up[::-1]), "Falling")
        self.assertEqual(condition([100, 101] * 12), "Range")
        self.assertEqual(condition([100] * 21), "Range")
        self.assertEqual(condition(up[:-1]), "Unknown")
        rows = candles(22)
        rows[-1][4] = 1
        self.assertEqual(history.prior_label(rows, 22 * 60, 60), "Rising")
        self.assertEqual(history.prior_label(rows, 24 * 60, 60), "Unknown")

    def test_history_never_overlaps_trial(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(history, "CACHE", Path(directory)),
        ):
            data = {"rows": candles(10), "start": 600, "symbol": "BTC", "frame": "M1"}
            path = Path(directory) / "600-BTC-M1.json.gz"
            path.write_bytes(gzip.compress(json.dumps(data).encode()))
            with self.assertRaises(ValueError):
                backtest.load_series("BTC", "M1", 600)
            data["rows"].pop()
            path.write_bytes(gzip.compress(json.dumps(data).encode()))
            self.assertEqual(backtest.load_series("BTC", "M1", 600), data)

    def test_decisions_do_not_see_the_open_candle_or_future(self):
        for s, start, step, n in [("XAUUSD", 120, 300, 122), ("ETH", 449, 60, 451)]:
            rows = candles(n, step)
            if s == "XAUUSD":
                rows = [r[:5] for r in rows]
            btc = {r[0]: True for r in rows}
            expected = next(backtest.decisions(rows, s, step, btc))
            self.assertEqual(expected[0], start)
            for r in rows[start:]:
                r[1:5] = [100, 555, 1, 500]
            self.assertEqual(next(backtest.decisions(rows, s, step, btc)), expected)
        self.assertTrue(backtest.btc_gate(rows)[rows[449][0]])

    def test_intrabar_stop_precedes_target_and_gaps_fill_at_open(self):
        pos = {"ts": 100, "stop": 95, "target": 110}
        self.assertEqual(
            backtest.outcome(pos, [100, 100, 115, 90], 60, False, False), (160, 95, "Stop")
        )
        result = backtest.outcome(pos, [160, 85, 112, 80], 60, True, False)
        assert result is not None
        at, price, why = result
        self.assertEqual((at, why), (160, "Stop"))
        self.assertLess(price, 85)
        timed = backtest.outcome(pos, [820, 100, 105, 97], 60, False, False)
        assert timed is not None
        self.assertEqual(timed[2], "Time limit")

    def test_costs_and_conversion(self):
        _, net = backtest.net_return("BTC", 100 * (1 + live.slip), 100)
        self.assertAlmostEqual(
            net, (1 - live.slip) * (1 - live.fee) / ((1 + live.slip) * (1 + live.fee)) - 1
        )
        fill, net = backtest.net_return("USDJPY", 150, 149)
        self.assertAlmostEqual(net, (fill - 150) / 149)
        self.assertLess(backtest.net_return("XAUUSD", 100, 100)[1], 0)
        self.assertIsNone(backtest.enter("EURUSD", 0, 1.1, 1.1, 0.0001, False))

    def test_paper_condition_is_fixed_at_entry(self):
        from test_portfolio import NOW, bars, tick

        book = portfolio.new_book(NOW, NOW + 3600)
        data = bars()
        data["XAUUSD", "M5"]["candles"] = candles(21, 300)
        portfolio.advance(book, {"XAUUSD": tick()}, data, NOW)
        data["XAUUSD", "M5"]["candles"].reverse()
        portfolio.advance(book, {"XAUUSD": tick(NOW + 60, 104)}, data, NOW + 60)
        self.assertEqual(book["closed"][0]["condition"], "Rising")

    def test_one_position_per_strategy_excludes_unfinished_trades(self):
        data = {"symbol": "BTC", "frame": "M1", "start": 999999, "rows": candles(50), "labels": {}}
        signals = [(22, ["trend", "bounce"], [], 2), (23, ["trend"], [], 2), (24, [], ["trend"], 2)]
        with patch("backtest.decisions", return_value=signals):
            result = backtest.replay(data, {})
        self.assertEqual(len(result["trades"]), 1)
        self.assertEqual(result["trades"][0][:4], ["trend", "Rising", 23 * 60, 25 * 60])
        self.assertEqual(result["unfinished"], [["bounce", "Rising"]])
