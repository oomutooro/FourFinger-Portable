"""Offline checks of the main paper worker's protection rules."""

import unittest
from unittest.mock import patch

import discipline as d
import forward
import live
import pandas as pd
import portfolio

NOW = 1800000015


def bars(frame, side=1):
    step = d.SECONDS[frame]
    end = NOW // step * step
    rows = []
    for i in range(120):
        price = 100 + side * (i - 119) * 0.08
        rows.append([end - (120 - i) * step, price, price + 0.03, price - 0.03, price])
    return rows


def ticks(at=NOW, mid: float = 100):
    return {
        "status": "Fresh",
        "ts": at,
        "bid": mid - 0.01,
        "ask": mid + 0.01,
        "mark": mid,
    }


def market(frame, side, trigger):
    rows = bars(frame, side)
    return {
        "end": rows[-1][0] + d.SECONDS[frame],
        "atr": 1,
        "candles": rows,
        "close": 100,
        "checks": {"MACD": [trigger and side == 1]},
        "short_checks": {"MACD": [trigger and side == -1]},
        "exits": {},
        "short_exits": {},
    }


def crypto(symbol, side):
    quotes = {}
    for frame in ("M1", "M5", "M15"):
        rows = bars(frame, side)
        end = rows[-1][0] + d.SECONDS[frame]
        df = pd.DataFrame(
            rows + [[end, 100, 100, 100, 100]],
            columns=pd.Index(["ts", "open", "high", "low", "close"]),
        )
        df["volume"] = 10000
        flags = pd.Series(
            {
                "atr": 1.0,
                **{
                    key + str(i): False
                    for i in range(3)
                    for key in ("buy", "sell", "short_buy", "short_sell")
                },
            }
        )
        flags["buy0" if side == 1 else "short_buy0"] = frame == "M5"
        quotes[symbol, frame] = df, flags, side == 1
    return quotes


class DisciplineTests(unittest.TestCase):
    def cross(self, side, now=NOW):
        data = market("M5", side, False)
        end = now // 300 * 300
        price = 100 - side * 0.5
        data["candles"] = [
            [end - i * 300, price, price, price, price] for i in range(120, 0, -1)
        ]
        data["candles"][-1][1:] = [100] * 4
        data["end"] = end
        return data

    def test_gold_cross_priority_both_sides_and_reversal(self):
        for side in (1, -1):
            book = portfolio.new_book(NOW, NOW + 3600)
            d.activate(book, NOW)
            data = self.cross(side)
            data["checks"]["Range reversal"] = [True]
            key = ("XAUUSD", "M5")
            portfolio.advance(book, {"XAUUSD": ticks()}, {key: data}, NOW)
            pos = book["pos"]["XAUUSD"]
            self.assertEqual((pos["agent"], pos["side"]), (d.GOLD_EMA, side))
            self.assertLessEqual(pos["size"], 100)
            self.assertTrue(pos["entry_check"]["passed"])
            portfolio.advance(book, {"XAUUSD": ticks()}, {key: data}, NOW + 1)
            self.assertEqual(book.get("goldEMA", {})["signals"], 1)
            portfolio.advance(
                book,
                {"XAUUSD": ticks(NOW + 300)},
                {key: self.cross(-side, NOW + 300)},
                NOW + 300,
            )
            self.assertFalse(book["pos"])
            self.assertEqual(book["closed"][-1]["exit_reason"], "EMA 5/8 reversal")
            self.assertIn("Already held or just exited", book.get("goldEMA", {})["blocks"])

    def test_gold_cross_obeys_portfolio_limits_and_freshness(self):
        for reason in (
            "Late scan",
            "Risk limit",
            "Asset class cap",
            "Gold EMA 20/50 disagrees",
        ):
            book = portfolio.new_book(NOW, NOW + 3600)
            d.activate(book, NOW)
            data = self.cross(1)
            at = NOW
            if reason == "Late scan":
                at += 100
            if reason == "Risk limit":
                book["pause"] = True
            if reason == "Asset class cap":
                book["pos"]["XAGUSD"] = {
                    "symbol": "XAGUSD", "frame": "M5", "size": 150, "pnl": 0
                }
            if reason == "Gold EMA 20/50 disagrees":
                for r in data["candles"]:
                    r.append(101)
            portfolio.advance(book, {"XAUUSD": ticks(at)}, {("XAUUSD", "M5"): data}, at)
            self.assertNotIn("XAUUSD", book["pos"])
            self.assertEqual(book.get("goldEMA", {})["last"]["outcome"], reason)

    def test_gold_m5_range_paused_without_changing_other_markets(self):
        book = portfolio.new_book(NOW, NOW + 3600)
        d.activate(book, NOW)
        data = market("M5", 1, False)
        data["checks"]["Range reversal"] = [True]
        q = {"XAUUSD": ticks(), "XAGUSD": ticks()}
        portfolio.advance(book, q, {(s, "M5"): data for s in q}, NOW)
        self.assertEqual(list(book["pos"]), ["XAGUSD"])
        self.assertEqual(book.get("policyBlocks", {})["M5 gold range reversal paused"], 1)

    def test_study_tags_opposed_cross_without_rejecting_it(self):
        import risk_snapshot

        data = self.cross(-1)
        for r in data["candles"]:
            r.append(99)
        series = forward.new_series("XAUUSD", "M5")
        book = {"at": NOW, "start": NOW - 400, "closed": []}
        forward.observe(book, series, forward.Tick(NOW, 99.99, 100.01), data)
        self.assertFalse(series["pos"]["cross:cross"]["emaAligned"])
        forward.close_trade(book, series, "cross:cross", "Test")
        self.assertFalse(risk_snapshot.risk_tape(book)[0]["emaAligned"])

    def test_gold_both_sides_protect_after_one_risk_unit(self):
        for side in (-1, 1):
            book = portfolio.new_book(NOW, NOW + 3600)
            d.activate(book, NOW)
            data = {("XAUUSD", f): market(f, side, f == "M5") for f in ("M5", "M15")}
            portfolio.advance(book, {"XAUUSD": ticks()}, data, NOW)
            p = book["pos"]["XAUUSD"]
            self.assertEqual(p["side"], side)
            self.assertTrue(p["confirmedTrend"])
            self.assertLessEqual(p["size"], 100)
            self.assertGreater(p["initialRisk"], 2)
            portfolio.advance(
                book, {"XAUUSD": ticks(NOW + 60, 100 + side * 2.5)}, {}, NOW + 60
            )
            self.assertGreater(p["protectNet"], 0)
            portfolio.advance(
                book, {"XAUUSD": ticks(NOW + 120, 100 + side)}, {}, NOW + 120
            )
            self.assertEqual(book["closed"][0]["exit_reason"], "Profit retracement")
            self.assertGreater(book["closed"][0]["pnl"], 0)

    def test_gold_priority_and_no_limit_override(self):
        b = portfolio.new_book(NOW, NOW + 3600)
        d.activate(b, NOW)
        data = {
            ("XAGUSD", "M5"): market("M5", 1, True),
            ("XAUUSD", "M5"): market("M5", 1, True),
            ("XAUUSD", "M15"): market("M15", 1, False),
        }
        portfolio.advance(b, {"XAGUSD": ticks(), "XAUUSD": ticks()}, data, NOW)
        self.assertEqual(list(b["pos"]), ["XAUUSD"])
        self.assertEqual(b["events"][-1]["reason"], "Asset class cap")

    def test_crypto_both_sides_excludes_forming_bar(self):
        for side in (1, -1):
            q = crypto("BTC", side)
            q["BTC", "M15"][0].loc[120, "close"] = 100000 if side < 0 else 0
            state = live.initial(NOW)
            d.activate(state, NOW)
            live.cycle(state, q, NOW, False)
            p = state["books"]["M5"]["pos"]["BTC"]
            self.assertEqual(p["side"], side)
            self.assertGreater(p["initialRisk"], 0)
            self.assertTrue(
                d.crypto_gate(state, q, "M1", "BTC", "trend", side, NOW, 1).startswith(
                    "Already"
                )
            )

    def test_range_stale_and_opposite_companion(self):
        rows = bars("M5")
        self.assertIn("disagrees", d.direction(rows, bars("M15", -1), "M5", NOW, 1, 1))
        self.assertIn(
            "unavailable", d.direction(rows, bars("M15")[:-1], "M5", NOW, 1, 1)
        )
        self.assertIn("Range", d.direction(bars("M5", 0), bars("M15"), "M5", NOW, 1, 1))

    def test_correlated_cluster_across_books(self):
        state = live.initial(NOW)
        q = {}
        for s in ("BTC", "ETH", "ADA"):
            q.update(crypto(s, 1))
        for s, f in [("BTC", "H1"), ("ETH", "M30")]:
            state["books"][f]["pos"][s] = {"side": 1}
        self.assertEqual(
            d.crypto_gate(state, q, "M5", "ADA", "trend", 1, NOW, 1), "Correlation cap"
        )
        del q["ETH", "M5"]
        self.assertEqual(
            d.crypto_gate(state, q, "M5", "ADA", "trend", 1, NOW, 1),
            "Correlation unavailable",
        )

    def test_old_positions_unaffected_and_floor_never_lowers(self):
        self.assertFalse(d.giveback({}, 4))
        p = {"policy": d.VERSION, "initialRisk": 2}
        self.assertFalse(d.giveback(p, 1))
        self.assertFalse(d.giveback(p, 4))
        self.assertFalse(d.giveback(p, 3))
        self.assertEqual(p["protectNet"], 2)
        self.assertTrue(d.giveback(p, 1.99))

    def test_paused_study_closes_and_cannot_reenter(self):
        data = market("M5", 1, False)
        series = forward.new_series("XAUUSD", "M5")
        book = {
            "at": NOW,
            "start": NOW - 400,
            "closed": [],
            "pausedStudies": {"crossTrail": NOW},
        }
        tick = forward.Tick(NOW, 99.99, 100.01)
        forward.open_trade(
            series,
            "crossTrail:crossTrail",
            "crossTrail",
            "crossTrail",
            -1,
            forward.Tick(NOW - 310, 96, 96.02),
            1,
            NOW - 310,
        )
        signal = forward.signals(data["candles"])
        signal["signals"]["crossTrail"] = 1
        with patch.object(forward, "signals", return_value=signal):
            forward.observe(book, series, tick, data)
        self.assertEqual(len(book["closed"]), 1)
        self.assertNotIn("crossTrail:crossTrail", series["pos"])
