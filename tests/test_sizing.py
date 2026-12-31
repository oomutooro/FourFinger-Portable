"""Offline tests for paper stake decisions. No feeds, main ledgers or broker calls."""

import unittest
from copy import deepcopy
from unittest.mock import patch

import discipline
import live
import portfolio
import sizing
import sizing_review
import trade_plan
from test_discipline import NOW, crypto, market, ticks


def history(n, days=3, symbol="XAUUSD", agent="MACD", side=1, pnl=0.2):
    rows = []
    for i in range(n):
        start = (NOW // 86400 - days + i * days // n) * 86400 + i * 300
        rows.append(
            {
                "entry_time": start,
                "exit_time": start + 90,
                "agent": agent,
                "symbol": symbol,
                "side": side,
                "pnl": pnl,
                "size": 100.0,
                "entry": 100.0,
                "stop": 100 - side * 0.5,
                "qty": 1.0,
                "plan": {"passed": True, "version": trade_plan.VERSION, "reserve": 0},
            }
        )
    return rows


class SizingTests(unittest.TestCase):
    def setUp(self):
        self.book = portfolio.new_book(NOW, NOW + 3600)
        discipline.activate(self.book, NOW)

    def propose(self, rows=(), **overrides):
        options = {
            "book": self.book,
            "nav": 10000,
            "history": rows,
            "now": NOW,
            "symbol": "XAUUSD",
            "agent": "MACD",
            "side": 1,
            "entry": 3500,
            "stop": 3495,
            "reference": 100,
            "groups": portfolio.ASSETS,
        }
        options.update(overrides)
        proposal, reason = sizing.propose(**options)
        self.assertFalse(reason)
        assert proposal is not None
        return proposal

    def test_scale_requires_screened_evidence_on_distinct_days(self):
        for count, days, tier, size in [
            (0, 0, "Starter", 100),
            (11, 3, "Starter", 100),
            (30, 2, "Starter", 100),
            (12, 3, "Established", 500),
            (30, 4, "Established", 500),
            (30, 5, "Expanded", 1000),
        ]:
            p = self.propose(history(count, days))
            self.assertEqual((p["tier"], p["margin"], p["size"]), (tier, size, size))
            self.assertAlmostEqual(p["qty"], size / 3500)
            self.assertAlmostEqual(p.get("lots", 0), p["qty"] / 100)
            self.assertLessEqual(p["stopRisk"], p["riskBudget"])
        old = history(30, 5)
        for p in old:
            del p["plan"]
        self.assertEqual(self.propose(old)["tier"], "Starter")

    def test_no_leakage_between_sides_instruments_or_future_exits(self):
        rows = history(12)
        rows[-1]["exit_time"] = NOW
        rows += history(30, 5, side=-1) + history(30, 5, symbol="XAGUSD")
        rows += history(30, 5, agent="Squeeze")
        for at in (NOW, NOW + 100):
            rows[11]["exit_time"] = at
            p = self.propose(rows)
            self.assertEqual((p["tier"], p["samples"]), ("Starter", 11))

    def test_losses_outliers_and_spread_reserve_cannot_unlock_more_size(self):
        rows = history(12, pnl=-0.2)
        self.assertEqual(self.propose(rows)["size"], 25)
        rows[-1]["pnl"] = 10
        self.assertEqual(self.propose(rows)["tier"], "Reduced")
        rows = history(12)
        # One oversized loss, but a small loss per dollar of exposure.
        rows[0].update(size=10000, pnl=-10)
        self.assertEqual(self.propose(rows)["tier"], "Established")
        for p in rows:
            p["plan"]["reserve"] = 0.25
        self.assertEqual(self.propose(rows)["tier"], "Reduced")

    def test_both_sides_wider_stops_reduce_units_and_drawdown_reduces_again(self):
        for side in (-1, 1):
            rows = history(30, 5, side=side)
            p = self.propose(rows, side=side, stop=3500 - side * 100)
            self.assertEqual(p["binding"], "Stop distance")
            self.assertAlmostEqual(p["stopRisk"], 10)
            for nav, factor in [(9950, 0.5), (9900, 0.25)]:
                small = self.propose(rows, nav=nav, side=side, stop=3500 - side * 100)
                self.assertEqual(small["brake"], factor)
                self.assertAlmostEqual(small["qty"], p["qty"] * nav / 10000 * factor)

    def test_leverage_changes_margin_without_overriding_stop_risk(self):
        rows = history(12)
        with patch.object(sizing, "PAPER_LEVERAGE", 2):
            self.assertEqual(self.propose()["leverage"], 1)
            p = self.propose(rows)
            self.assertEqual((p["size"], p["margin"]), (1000, 500))
            self.assertAlmostEqual(self.propose(rows, stop=3300)["stopRisk"], 5)

    def test_account_and_class_risk_reserved_even_for_legacy_positions(self):
        inherited = {
            "symbol": "XAGUSD",
            "side": -1,
            "size": 100,
            "qty": 1,
            "entry": 100,
            "stop": 102,
            "pnl": 22,
        }
        self.book["pos"]["XAGUSD"] = inherited
        saved = deepcopy(inherited)
        p = self.propose(history(12), stop=3480)
        self.assertEqual(p["binding"], "Class stop budget")
        self.assertAlmostEqual(p["stopRisk"], 25 - 22 - 2.0102)
        self.assertEqual(inherited, saved)
        self.book["pos"]["EURUSD"] = {**inherited, "symbol": "EURUSD", "pnl": 23.5}
        p = self.propose(history(12))
        self.assertEqual(p["binding"], "Account stop budget")
        self.assertAlmostEqual(p["stopRisk"], 50 - 45.5 - 4.0204)
        a = sizing.usage(self.book["pos"], 10000, 10000, 10000, portfolio.ASSETS)
        self.assertEqual((a["margin"], a["free"], a["level"]), (200, 9800, 5000))

    def test_invalid_input_minimum_daily_limit_and_full_portfolio_block(self):
        def reject(nav: float = 10000, stop: float = 3495):
            p, reason = sizing.propose(
                self.book,
                nav,
                [],
                NOW,
                "XAUUSD",
                "MACD",
                1,
                3500,
                stop,
                100,
                groups=portfolio.ASSETS,
            )
            self.assertIsNone(p)
            return reason

        for value in (0, float("nan"), float("inf"), 3500, 3501):
            self.assertEqual(reject(stop=value), "Invalid sizing inputs")
        self.assertEqual(reject(9700), "Account stop budget")
        self.assertEqual(reject(9700.0001), "Below paper minimum")
        self.book["pos"]["EURUSD"] = {"symbol": "EURUSD", "size": 500, "pnl": 0}
        self.assertEqual(reject(), "Portfolio cap")

    def test_gold_reserve_limits_other_metals_and_never_promotes_gold(self):
        self.book["pos"]["XAGUSD"] = {
            "symbol": "XAGUSD",
            "size": 40,
            "pnl": 0,
            "plan": {"risk": 1},
        }
        p = self.propose(symbol="XPTUSD")
        self.assertEqual((p["size"], p["binding"]), (60, "Gold reserve"))
        self.book["pos"]["XAGUSD"]["size"] = 100
        p, reason = sizing.propose(
            self.book,
            10000,
            [],
            NOW,
            "XPTUSD",
            "MACD",
            1,
            1400,
            1390,
            100,
            groups=portfolio.ASSETS,
        )
        self.assertIsNone(p)
        self.assertEqual(reason, "Gold reserve")
        self.assertEqual(self.propose()["size"], 100)
        self.book["pos"]["XAGUSD"].update(
            size=1000, sizing={"tier": "Expanded", "margin": 1000}
        )
        self.assertEqual(self.propose()["size"], 100)
        self.assertEqual(self.propose(history(30, 5))["size"], 200)

    def test_real_markets_pipeline_scales_plan_and_preserves_crypto_isolation(self):
        for side in (-1, 1):
            for symbol in ("XAUUSD", "USDJPY"):
                b = portfolio.new_book(NOW, NOW + 3600)
                discipline.activate(b, NOW)
                b["closed"] = history(12, symbol=symbol, side=side)
                b["nav"] = portfolio.equity(b)
                data = market("M5", side, True)
                data["atr"] = 0.25
                reason = portfolio.try_entry(
                    b, ticks(), symbol, "M5", "MACD", data, set(), side
                )
                self.assertFalse(reason)
                p = b["pos"][symbol]
                self.assertGreater(p["size"], 499)
                self.assertAlmostEqual(p["plan"]["risk"], p["sizing"]["stopRisk"])
                self.assertAlmostEqual(
                    p["qty"],
                    p["size"] if symbol == "USDJPY" else p["size"] / p["entry"],
                )
                portfolio.trace_scan(b, {}, {}, 0)
                self.assertAlmostEqual(b.get("sizing", {})["margin"], p["size"])
            state = live.initial(NOW)
            discipline.activate(state, NOW)
            a = state["books"]["M5"]
            a["closed"] = history(12, symbol="BTC", agent="trend", side=side)
            for t in a["closed"]:
                t["entry_fee"] = 0.1
            live.cycle(state, crypto("BTC", side), NOW, False)
            position = a["pos"]["BTC"]
            self.assertEqual(position["sizing"]["tier"], "Established")
            self.assertAlmostEqual(
                position["plan"]["risk"], position["sizing"]["stopRisk"]
            )
            self.assertLessEqual(position["plan"]["risk"], 5.01)
            self.assertAlmostEqual(
                position["cost"], a["sizing"]["margin"] * (1 + live.fee)
            )
            self.assertEqual(state["books"]["M1"]["sizing"]["margin"], 0)

    def test_replay_preserves_initial_fills_and_batches_equal_time_exits(self):
        fills = history(13, 3)
        before = deepcopy(fills)
        rows = sizing_review.replay(fills, portfolio.ASSETS)
        self.assertEqual(fills, before)
        self.assertGreater(rows[-1]["size"], 499)
        self.assertLess(rows[-2]["size"], 101)
        self.assertAlmostEqual(sizing_review.summary(rows)["baseline"][0], 2.6)
        self.assertAlmostEqual(
            sizing_review.summary(rows)["flat"][0], sum(p["adaptive"] for p in rows)
        )
        fills = history(2)
        fills[0]["exit_time"] = fills[1]["exit_time"]
        fills[0]["pnl"] = -0.2
        self.assertEqual(
            sizing_review.summary(sizing_review.replay(fills, portfolio.ASSETS))[
                "baseline"
            ][1],
            0,
        )
