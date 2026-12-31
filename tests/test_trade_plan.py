"""Offline tests for two-leg entry qualification and sampled profit protection."""

import unittest

import discipline
import live
import portfolio
import trade_plan
from test_discipline import NOW, bars, crypto, market, ticks


class TradePlanTests(unittest.TestCase):
    def test_crypto_round_trip_and_reserve_both_sides(self):
        for side in (1, -1):
            p = trade_plan.calculate(
                bars("M5", side), 100, 100, 1, side, "Crypto", qty=2
            )
            self.assertTrue(p["passed"])
            self.assertEqual(p["multiple"], 3)
            self.assertAlmostEqual(p["spread"], 0.04)
            self.assertEqual(p["reserve"], p["spread"])
            entry = (100 + side * 0.01) * (1 + side * live.slip)
            exit_fill = (p["objective"] - side * 0.01) * (1 - side * live.slip)
            self.assertAlmostEqual(p["fees"], 2 * (entry + exit_fill) * live.fee)
            self.assertAlmostEqual(p["net"], 2 * side * (exit_fill - entry) - p["fees"])
            self.assertAlmostEqual(p["net"], p["gross"] - p["cost"])
            self.assertAlmostEqual(p["cost"], p["fees"] + p["spread"] + p["slippage"])
            stop_fill = (p["stop"] - side * 0.01) * (1 - side * live.slip)
            self.assertAlmostEqual(
                p["risk"],
                2 * (side * (entry - stop_fill) + live.fee * (entry + stop_fill)),
            )

    def test_usd_base_stop_and_reward_use_executable_conversion(self):
        for side in (-1, 1):
            p = trade_plan.calculate(
                bars("M5", side), 99.99, 100.01, 1, side, "Forex", usd_base=True
            )
            position = {
                "symbol": "USDJPY",
                "entry": (100 + side * 0.01) * (1 + side * portfolio.SLIP),
                "qty": 100,
                "side": side,
            }
            end = p["objective"]
            fill = (end - side * 0.01) * (1 - side * portfolio.SLIP)
            self.assertAlmostEqual(
                p["net"], portfolio.usd_pnl(position, fill, end - 0.01, end + 0.01)
            )
            stop = p["stop"]
            bid = stop if side == 1 else stop - 0.02
            self.assertAlmostEqual(
                p["risk"],
                -portfolio.usd_pnl(
                    position, stop * (1 - side * portfolio.SLIP), bid, bid + 0.02
                ),
            )

    def test_opposing_pivot_rejects_even_when_atr_passes(self):
        for side in (1, -1):
            rows = bars("M5", side)
            rows[-8][2 if side == 1 else 3] = 100 + side * 0.07
            p = trade_plan.calculate(rows, 99.99, 100.01, 1, side, "Metals")
            self.assertEqual(p["reason"], "Target too small for costs")
            self.assertEqual(p["limit"], "resistance" if side == 1 else "support")
            rows[-8][2 if side == 1 else 3] = 100 + side
            p = trade_plan.calculate(rows, 99.99, 100.01, 1, side, "Metals")
            self.assertEqual(p["reason"], "Net reward below stop risk")
            self.assertLess(p["ratio"], 1)

    def test_asset_thresholds_drift_and_invalid_data(self):
        for group, multiple in [
            ("Stock CFDs", 3),
            ("Forex", 2.5),
            ("Metals", 2.5),
            ("Europe", 3),
        ]:
            p = trade_plan.calculate(bars("M5"), 100.49, 100.51, 1, 1, group)
            self.assertEqual(p["multiple"], multiple)
            self.assertAlmostEqual(p["objective"], 103)
            self.assertEqual(p["fees"], 0)
        for data in ([], bars("M5")[:20], [[0, 0, 1, 1, float("nan")]] * 60):
            self.assertFalse(
                trade_plan.calculate(data, 99, 100, 1, 1, "Forex")["passed"]
            )

    def test_main_gold_and_crypto_reject_nearby_resistance(self):
        book = portfolio.new_book(NOW, NOW + 3600)
        discipline.activate(book, NOW)
        data = market("M5", 1, True)
        data["candles"][-7][2] = 100.08
        why = portfolio.try_entry(book, ticks(), "XAUUSD", "M5", "MACD", data, set())
        self.assertEqual(why, "Target too small for costs")
        self.assertFalse(book["pos"])
        st = live.initial(NOW)
        discipline.activate(st, NOW)
        q = crypto("BTC", 1)
        q["BTC", "M5"][0].loc[113, "high"] = 100.1
        live.cycle(st, q, NOW, False)
        self.assertFalse(st["books"]["M5"]["pos"])
        self.assertEqual(st["netReview"]["recent"][0]["plan"]["reason"], why)

    def test_protect_well_before_one_r_and_never_defer_stop_or_risk(self):
        for side in (1, -1):
            for exit_type in ("Stop", "Risk limit", "Profit retracement"):
                book = portfolio.new_book(NOW, NOW + 3600)
                discipline.activate(book, NOW)
                why = portfolio.try_entry(
                    book,
                    ticks(),
                    "XAUUSD",
                    "M5",
                    "MACD",
                    market("M5", side, True),
                    set(),
                    side,
                )
                self.assertEqual(why, "")
                p = book["pos"]["XAUUSD"]
                portfolio.advance(
                    book, {"XAUUSD": ticks(NOW + 60, 100 + side * 0.11)}, {}, NOW + 60
                )
                self.assertLess(p["peakNet"], p["initialRisk"])
                self.assertGreater(p["protectNet"], p["plan"]["cost"])
                book["pause"] = exit_type == "Risk limit"
                mark = 100 - 3 * side if exit_type == "Stop" else 100 + 0.07 * side
                portfolio.advance(
                    book, {"XAUUSD": ticks(NOW + 120, mark)}, {}, NOW + 120
                )
                self.assertEqual(book["closed"][0]["exit_reason"], exit_type)

    def test_crypto_floor_does_not_double_charge_or_rewrite_legacy(self):
        old = {"policy": discipline.VERSION, "initialRisk": 2}
        p: dict = dict(old, plan={"cost": 0.32, "reserve": 0.02})
        self.assertFalse(discipline.giveback(old, 0.55))
        self.assertNotIn("protectNet", old)
        self.assertFalse(discipline.giveback(p, 0.49))
        self.assertNotIn("protectNet", p)
        self.assertFalse(discipline.giveback(p, 0.55))
        self.assertAlmostEqual(p["protectNet"], 0.372)
        self.assertFalse(discipline.giveback(p, 0.75))
        self.assertAlmostEqual(p["protectNet"], 0.375)
        self.assertTrue(discipline.giveback(p, -0.05))
