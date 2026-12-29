"""Offline checks for the independent multi-asset scanner and paper portfolio."""

import json
import unittest
from copy import deepcopy
from datetime import UTC, datetime

import market_rules
import portfolio as p
import world

NOW = 1800000015


def bars(symbol="XAUUSD", agent="Pullback", end=NOW - 15):
    return {
        (symbol, "M5"): {
            "end": end,
            "atr": 1.0,
            "close": 100.0,
            "checks": {name: [True, True, name == agent] for name in p.RULES},
            "exits": {name: False for name in p.RULES},
        }
    }


def tick(ts=NOW, mid=100.0, spread=0.02):
    return {
        "bid": mid - spread / 2,
        "ask": mid + spread / 2,
        "ts": ts,
        "mark": mid,
        "status": "Fresh",
    }


def iso(t):
    return datetime.fromtimestamp(t, UTC).isoformat()


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.b = p.new_book(NOW, NOW + 3600)

    def test_inverse_setup_opens_and_closes_a_short(self):
        data = bars("XAUUSD", "Pullback")["XAUUSD", "M5"]
        data["short_checks"] = {name: [True, True, name == "Pullback"] for name in p.RULES}
        reason = p.try_entry(
            self.b,
            tick(),
            "XAUUSD",
            "M5",
            "Pullback",
            data,
            set(),
            side=-1,
        )
        self.assertEqual(reason, "")
        position = self.b["pos"]["XAUUSD"]
        self.assertEqual(position["side"], -1)
        self.assertEqual(position["mark"], tick()["ask"])
        self.assertFalse(p.is_exit(self.b["events"][-1]))
        self.assertEqual(self.b["events"][-1]["kind"], "sell")
        self.assertGreater(position["stop"], position["entry"])
        data["end"] = NOW + 300
        data["short_exits"] = {name: name == "Pullback" for name in p.RULES}
        p.manage_positions(
            self.b,
            {"XAUUSD": tick(mid=98)},
            {("XAUUSD", "M5"): data},
        )
        self.assertFalse(self.b["pos"])
        self.assertEqual(self.b["closed"][0]["exit_reason"], "Strategy exit")
        self.assertTrue(p.is_exit(self.b["events"][-1]))
        self.assertEqual(self.b["events"][-1]["kind"], "buy")
        self.assertGreater(self.b["closed"][0]["pnl"], 0)

    def test_usd_base_short_conversion_uses_bid_for_loss_and_ask_for_gain(self):
        trade = {"symbol": "USDJPY", "side": -1, "qty": 100, "entry": 150}
        self.assertAlmostEqual(p.usd_pnl(trade, 151, 150.9, 151), -100 / 150.9)
        self.assertAlmostEqual(p.usd_pnl(trade, 149, 148.9, 149), 100 / 149)

    def test_global_regions_expand_universe_without_us_session_gate(self):
        for symbol in ("AUS200", "JP225", "HK50", "EWTUSDT", "EWYUSDT", "DE30", "FR40"):
            self.assertIn(symbol, p.ASSETS)
            self.assertNotEqual(p.ASSETS[symbol], "Stock CFDs")
        self.assertEqual(
            p.try_entry(
                self.b,
                tick(),
                "DE30",
                "M5",
                "Pullback",
                bars("DE30")[("DE30", "M5")],
                set(),
            ),
            "",
        )

    def test_freshness_and_bad_data(self):
        data = {
            "symbol": "XAUUSD",
            "timestamp": iso(NOW),
            "bid": 99.9,
            "ask": 100.0,
            "stale": False,
            "marketState": "open",
        }

        def status(**patch):
            return p.quote_status("XAUUSD", {**data, **patch}, NOW)["status"]

        self.assertEqual(status(), "Fresh")
        self.assertEqual(status(marketState="closed"), "Closed")
        self.assertEqual(status(timestamp=iso(NOW - 90)), "Stale")
        self.assertEqual(status(bid=101), "Invalid quote")
        self.assertNotEqual(status(symbol="EURUSD"), "Fresh")
        self.assertEqual(status(ask="nan"), "Invalid quote")

    def test_closed_candle_alignment_and_no_lookahead(self):
        series = [
            {
                "openTime": iso(NOW - 15 - i * 300),
                "open": 100,
                "high": 102,
                "low": 99,
                "close": 100 + i % 2,
                "isOpen": i == 0,
            }
            for i in range(100)
        ]

        def read():
            return market_rules.analyze(
                {"symbol": "XAUUSD", "interval": "5m", "bars": series}, "XAUUSD", 5, NOW
            )

        data = read()
        series[0].update(close=10000, high=10001)
        self.assertEqual(data, read())
        self.assertEqual(data["end"], NOW - 15)
        self.assertEqual(data["candles"][-1][0], NOW - 315)
        self.assertEqual(set(data["checks"]), set(p.RULES))
        json.dumps(data, allow_nan=False)
        series.pop(2)
        with self.assertRaises(ValueError):
            read()

    def test_dedup_and_costs(self):
        for name in p.RULES:
            b = p.new_book(NOW, NOW + 3600)
            q = {"XAUUSD": tick()}
            self.assertEqual(p.advance(b, q, bars(agent=name), NOW), 4)
            self.assertLess(b["nav"], 10000)
            self.assertEqual(b["pos"]["XAUUSD"]["agent"], name)
            self.assertEqual(p.advance(b, q, bars(agent=name), NOW + 10), 0)
            self.assertEqual(len(b["events"]), 1)
            p.advance(b, {"XAUUSD": tick(NOW + 60, 104)}, bars(agent=name), NOW + 60)
            self.assertFalse(b["pos"])
            self.assertGreater(b["closed"][0]["pnl"], 0)
            self.assertLess(b["closed"][0]["pnl"], 4)
            self.assertEqual(b["closed"][0]["exit_reason"], "Target")

    def test_missing_ticks_no_fill_and_expiry(self):
        self.assertEqual(p.advance(self.b, {}, bars(), NOW), 0)
        p.advance(self.b, {"XAUUSD": tick()}, bars(), NOW)
        p.advance(self.b, {"XAUUSD": dict(tick(mid=88), status="Stale")}, bars(), NOW + 60)
        self.assertGreater(self.b["pos"]["XAUUSD"]["mark"], 99)
        p.advance(self.b, {}, {}, self.b["end"])
        self.assertTrue(self.b["done"])
        self.assertEqual(len(self.b["closed"]), 1)
        self.assertFalse(self.b["pos"])

    def test_late_spread_session_and_risk_blocks(self):
        for s, q, t, why in [
            ("XAUUSD", tick(NOW + 100), NOW + 100, "Late"),
            ("XAUUSD", tick(spread=1), NOW, "Spread"),
            ("AAPL", tick(), NOW, "session"),
        ]:
            b = deepcopy(self.b)
            p.advance(b, {s: q}, bars(s), t)
            self.assertFalse(b["pos"])
            self.assertIn(why, b["events"][0]["reason"])
        self.b["peak"] = 12000
        p.advance(self.b, {"XAUUSD": tick()}, bars(), NOW)
        self.assertTrue(self.b["halt"])
        self.assertFalse(self.b["pos"])

    def test_fx_conversion_and_caps(self):
        pos = {"symbol": "USDJPY", "entry": 150, "qty": 100}
        self.assertAlmostEqual(p.usd_pnl(pos, 151, 151, 151.1), 100 / 151.1)
        self.assertAlmostEqual(p.usd_pnl(pos, 149, 149, 149.1), -100 / 149)
        all_bars = {}
        for s in p.ASSETS:
            all_bars.update(bars(s))
        self.assertEqual(
            p.advance(self.b, {s: tick() for s in p.ASSETS}, all_bars, NOW),
            len(p.ASSETS) * 4,
        )
        self.assertLessEqual(sum(x["size"] for x in self.b["pos"].values()), 500)
        for group in p.GROUPS:
            self.assertLessEqual(
                sum(x["size"] for s, x in self.b["pos"].items() if p.ASSETS[s] == group), 200
            )
        self.assertIn("Asset class cap", [r["reason"] for r in self.b["events"]])

    def test_scanner_cache(self):
        from unittest.mock import patch

        with (
            world.ThreadPoolExecutor(1) as pool,
            patch.object(world, "fetch", return_value=(next(iter(bars().values())), "")) as fetch,
        ):
            scanner = world.Scanner(pool)
            scanner.collect({"XAUUSD": tick()}, NOW)
            scanner.collect({"XAUUSD": tick()}, NOW + 60)
            self.assertEqual(fetch.call_count, 4)
            self.assertEqual(len(scanner.series), 4)

    def test_source_ahead_waits_and_rejects_large_skew(self):
        from unittest.mock import patch

        data = {
            "symbol": "XAUUSD",
            "timestamp": iso(NOW + 2),
            "bid": 99.9,
            "ask": 100.0,
            "stale": False,
            "marketState": "open",
        }
        bad = dict(data, symbol="EURUSD", timestamp=iso(NOW + 90))
        with (
            patch.object(world, "get", return_value={"XAUUSD": data, "EURUSD": bad}),
            patch.object(world.time, "time", side_effect=[NOW, NOW + 2]),
            patch.object(world.time, "sleep") as sleep,
        ):
            batch = world.quotes()
            sleep.assert_called_once_with(2.05)
            self.assertEqual(batch["XAUUSD"]["status"], "Fresh")
            self.assertEqual(batch["EURUSD"]["status"], "Invalid quote")


if __name__ == "__main__":
    unittest.main()
