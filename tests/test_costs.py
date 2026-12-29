"""Check entry economics independently of the worker and never place orders."""

import unittest
from unittest.mock import patch

import backtest
import entry_costs as costs
import live
import portfolio
from test_monitor import sample
from test_portfolio import NOW, bars, tick


class EntryCostTests(unittest.TestCase):
    def test_break_even_exactly_pays_both_legs(self):
        screen = costs.crypto_check(100, 100, 0.5)
        move = screen["breakEven"] * 100 / 10000
        half = 100 * costs.CRYPTO_SPREAD / 2
        spent = (100 + half) * (1 + live.slip) * (1 + live.fee)
        received = (100 - half + move) * (1 - live.slip) * (1 - live.fee)
        self.assertAlmostEqual(spent, received)
        self.assertAlmostEqual(screen["minimum"], 2 * screen["breakEven"])
        self.assertTrue(screen["passed"])
        self.assertTrue(screen["estimated"])
        self.assertFalse(costs.crypto_check(100, 100, 0.1)["passed"])

    def test_price_drift_cannot_create_extra_room(self):
        base = costs.market_check(99.99, 100.01, 100, 0.1)
        self.assertTrue(base["passed"])
        self.assertFalse(base["estimated"])
        self.assertEqual(costs.market_check(99.99, 100.01, 101, 0.1)["room"], base["room"])
        self.assertFalse(costs.market_check(99.99, 100.01, 99.95, 0.1)["passed"])
        for bad in (float("nan"), float("inf"), 0, -10):
            self.assertFalse(costs.crypto_check(100, 100, bad)["passed"])
        self.assertFalse(costs.market_check(101, 99, 100, 5)["passed"])

    def test_markets_veto_drift_before_open_but_still_exit(self):
        book = portfolio.new_book(NOW, NOW + 3600)
        q = {"XAUUSD": tick(mid=100.95)}
        portfolio.advance(book, q, bars(), NOW)
        self.assertFalse(book["pos"])
        self.assertIn("Costs", book["events"][-1]["reason"])
        book = portfolio.new_book(NOW, NOW + 3600)
        portfolio.advance(book, {"XAUUSD": tick()}, bars(), NOW)
        self.assertEqual(book["pos"]["XAUUSD"]["cost_screen"], costs.VERSION)
        portfolio.advance(book, {"XAUUSD": tick(NOW + 60, 97)}, bars(), NOW + 60)
        self.assertEqual(book["closed"][0]["exit_reason"], "Stop")

    def test_active_crypto_entry_requires_cost_room_and_current_minute(self):
        for atr, offset, expected in [(0.1, 0, "Costs"), (0.9, 0, "Enter"), (0.9, 60, None)]:
            with self.subTest(atr=atr, offset=offset):
                state = live.initial(NOW)
                state["news"] = {"at": NOW, "score": 0, "events": []}
                q = {("BTC", "M1"): sample(NOW - offset, "M1"), ("BTC", "M5"): sample(NOW, "M5")}
                q["BTC", "M5"][1]["buy0"] = True
                q["BTC", "M5"][1]["atr"] = atr
                live.cycle(state, q, NOW, False)
                b = state["books"]["M5"]
                if expected is None:
                    self.assertEqual(b["signals"], [])
                else:
                    self.assertIn(expected, b["signals"][-1][3])
                self.assertEqual(bool(b["pos"]), expected == "Enter")
                if b["pos"]:
                    self.assertTrue(b["pos"]["BTC"]["entry_check"]["passed"])

    def test_replay_can_enter_later_after_rejected_signal(self):
        rows = [[i * 300, 100, 100.01, 99.99, 100, 1] for i in range(1, 28)]
        d = {"symbol": "BTC", "frame": "M5", "start": 9000, "rows": rows, "labels": {}}
        steps = [(22, ["trend"], [], 0.1), (23, ["trend"], [], 1), (24, [], ["trend"], 1)]
        with patch("backtest.decisions", return_value=steps):
            result = backtest.compare(d, {})
        self.assertEqual(result["blocked"], 1)
        self.assertEqual(result["baseline"][0][2], rows[22][0])
        self.assertEqual(result["trades"][0][2], rows[23][0])
