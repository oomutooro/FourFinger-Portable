r"""Offline regression checks. Run with runtime\python.exe -B tests\test_monitor.py."""

import json
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import live
import monitor
import numpy as np
import pandas as pd
import rules


def sample(at, frame, flat=False) -> tuple[pd.DataFrame, pd.Series, bool]:
    step = live.T[frame] * 60
    end = at // step * step
    tick = np.arange(450)
    close = 100 + tick * (0 if flat else 0.01)
    bars = pd.DataFrame(
        {
            "ts": end - (449 - tick) * step,
            "open": close,
            "high": close + 0.25,
            "low": close - 0.25,
            "close": close,
            "volume": 1.0,
        }
    )
    return bars, rules.signals(bars, True).iloc[-1], not flat


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.at = 1800000006
        self.st = live.initial(self.at)
        self.st["news"] = {"at": self.at, "score": 0, "events": []}
        self.quotes = {("BTC", f): sample(self.at, f) for f in live.T}
        self.scans = {}
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def publish(self):
        live.publish(self.st, self.quotes, self.scans)
        self.assertEqual(json.loads(Path("state.json").read_text()), self.st)
        self.assertNotIn("monitor", self.st)
        return json.loads(Path("snapshot.js").read_text().removeprefix("window.trial="))

    def test_entries_exits_and_same_bar(self):
        self.quotes["BTC", "M5"][1]["buy0"] = True
        # This forming close must not drive the condition stored on the paper position.
        self.quotes["BTC", "M5"][0].loc[449, "close"] = 1.0
        reference = deepcopy(self.st)
        for delta in (0, 60):
            now = self.at + delta
            if delta:
                self.quotes["BTC", "M1"] = sample(now, "M1")
                self.quotes["BTC", "M5"][1]["sell0"] = True
            expected = live.cycle(reference, self.quotes, now, False)
            self.assertEqual(live.cycle(self.st, self.quotes, now, False, self.scans), expected)
            self.assertEqual(reference, self.st)
            view = self.publish()
            market = view["monitor"]["markets"]["M5"]["BTC"]
            self.assertEqual(market["evaluated"], delta == 0)
            self.assertTrue(market["buy"][0])
            self.assertEqual(market["sell"][0], bool(delta))
            self.assertEqual(len(market["candles"]), 64)
            self.assertEqual(market["candles"][-1][0], self.at - 6)
            self.assertEqual(market["mark"], self.quotes["BTC", "M1"][0].close.iloc[-1])
            self.assertEqual(len(view["books"]["M5"]["signals"]), 1)
        self.assertEqual(self.st["books"]["M5"]["closed"][0]["exit_reason"], "below EMA50")
        self.assertEqual(self.st["books"]["M5"]["closed"][0]["condition"], "Rising")

    def test_missing_and_flat_market(self):
        self.quotes["ETH", "M5"] = sample(self.at, "M5")
        self.quotes["BTC", "M1"] = sample(self.at, "M1", flat=True)
        self.quotes["BTC", "M15"] = sample(self.at - 900, "M15")
        live.cycle(self.st, self.quotes, self.at, False, self.scans)
        markets = self.publish()["monitor"]["markets"]
        self.assertNotIn("ETH", markets["M5"])
        self.assertNotIn("BTC", markets["M15"])
        self.assertIsNone(markets["M1"]["BTC"]["rsi"])

    def test_reporting_error_and_expiry(self):
        live.cycle(self.st, {}, self.at, False, self.scans)
        with (
            patch.object(monitor, "describe", side_effect=ValueError),
            self.assertLogs(live.logger, level="ERROR"),
        ):
            self.assertIn("monitor_error", self.publish())
        live.cycle(self.st, {}, self.st["end"], True)
        live.publish(self.st)
        self.assertTrue(json.loads(Path("state.json").read_text())["done"])

    def test_telegram_card_formatting(self):
        messages = [
            "M1 BUY SOL breakout @ 58.25 stop 57.90",
            "M5 EXIT BTC Stop -0.36",
        ]
        card = live.telegram_message(self.st, messages, self.at)
        self.assertIn("<b>FOUR FINGER V2</b>", card)
        self.assertIn("<b>ACCOUNT P&amp;L</b>", card)
        self.assertIn("<b>M1</b> $0.00", card)
        self.assertIn("🟢 <b>M1 BUY · SOL</b>", card)
        self.assertIn("Entry <b>58.25</b>", card)
        self.assertIn("🔴 <b>M5 EXIT · BTC</b>", card)
        self.assertIn("-$0.36", card)
        self.assertIn("Waiting for sufficient forward + historical evidence", card)

    def test_strategy_evidence_requires_all_thresholds(self):
        multiplier, status = live.evidence_multiplier(self.st, "BTC", "M5", "trend", "Rising")
        self.assertEqual(multiplier, 1.0)
        self.assertEqual(status, "Insufficient evidence")

    def test_old_short_fee_correction_is_idempotent_and_preserves_original(self):
        trade = {"qty": 2.0, "entry": 50.0, "exit": 49.0, "side": -1, "pnl": 1.902}
        corrected = live.reported_trade(trade)
        self.assertEqual(trade["pnl"], 1.902)
        self.assertAlmostEqual(corrected["pnl"], 1.802)
        self.assertAlmostEqual(corrected["recorded_pnl"], 1.902)
        self.assertEqual(corrected, live.reported_trade(corrected))
        self.assertAlmostEqual(live.equity({"closed": [trade], "pos": {}}), 10001.802)
        self.assertAlmostEqual(
            live.equity({"closed": [], "pos": {"BTC": dict(trade, mark=49 / (1 + live.slip))}}),
            10001.802,
        )

    def test_new_short_charges_both_fees_and_has_the_correct_exit_label(self):
        b = self.st["books"]["M5"]
        b["pos"]["BTC"] = {
            "symbol": "BTC",
            "agent": "trend",
            "i": 0,
            "entry_time": self.at - 300,
            "entry": 110,
            "qty": 1,
            "cost": 110.11,
            "stop": 130,
            "mark": 110,
            "side": -1,
        }
        self.quotes["BTC", "M5"][1]["short_sell0"] = True
        live.cycle(self.st, self.quotes, self.at, False)
        t = b["closed"][0]
        self.assertEqual(t["exit_reason"], "above EMA50")
        self.assertAlmostEqual(t["pnl"], 110 * (1 - live.fee) - t["exit"] * (1 + live.fee))
        self.assertEqual(live.reported_trade(t), t)

    def test_higher_timeframes_can_open_crypto_shorts(self):
        for frame in ("M5", "M15", "M30", "H1"):
            bars, checks, _ = self.quotes["BTC", frame]
            self.quotes["BTC", frame] = (bars, checks, False)
        for frame in ("M5", "M15", "M30", "H1"):
            self.quotes["BTC", frame][1]["short_buy0"] = True
        with patch.object(
            live,
            "crypto_check",
            return_value={"passed": True, "reason": ""},
        ):
            messages = live.cycle(self.st, self.quotes, self.at, False)
        short_messages = [message for message in messages if " SELL " in message]
        self.assertTrue(short_messages)

    def test_m1_can_exit_and_new_entries_are_active(self):
        book = self.st["books"]["M1"]
        book["pos"]["BTC"] = {
            "symbol": "BTC",
            "agent": "trend",
            "i": 0,
            "entry_time": self.at - 30,
            "entry": 105,
            "cost": 105,
            "qty": 1,
            "mark": 105,
            "stop": 80,
        }
        self.quotes["BTC", "M1"][1]["sell0"] = True
        self.quotes["BTC", "M1"][1]["buy0"] = True
        live.cycle(self.st, self.quotes, self.at, False)
        self.assertFalse(book["pos"])
        self.assertEqual(book["closed"][0]["exit_reason"], "below EMA50")
        self.assertNotEqual(book["signals"][-1][3], "M1 frozen")
        self.assertEqual(self.publish()["frozen"], [])

    def test_telegram_truncates_complete_items_and_counts_blocks(self):
        self.st["books"]["M5"]["signals"].append([self.at, "BTC", "trend", "Negative evidence"])
        card = live.telegram_message(self.st, ["M5 EXIT BTC Stop -0.01"] * 150, self.at)
        self.assertIn("1 blocked", card)
        self.assertNotIn("All strategies active", card)
        self.assertIn("further events", card)
        self.assertLessEqual(len(card), 3900)
        self.assertEqual(card.count("<b>"), card.count("</b>"))

    def test_all_crypto_timeframes_can_trade(self):
        for frame in live.T:
            self.quotes["BTC", frame][1]["buy0"] = True
        messages = live.cycle(self.st, self.quotes, self.at, False)
        self.assertTrue(any(message.startswith("M1 BUY") for message in messages))
        self.assertTrue(
            all(
                frame not in self.st["books"]
                or not any(
                    trade.get("symbol") == "BTC" and trade.get("entry_time") == self.at
                    for trade in self.st["books"][frame]["closed"]
                )
                for frame in ("M5", "M15", "M30", "H1")
            )
        )
        decisions = [row for row in self.st["books"]["M1"]["signals"] if row[2] == "trend"]
        self.assertTrue(decisions)
        self.assertNotEqual(decisions[-1][3], "M1 frozen")
        for frame in ("M5", "M15", "M30", "H1"):
            self.assertTrue(
                any(
                    trade.get("symbol") == "BTC" and trade.get("agent") == "trend"
                    for trade in self.st["books"][frame]["pos"].values()
                )
            )

    def test_negative_news_does_not_block_higher_timeframes(self):
        self.st["news"]["score"] = -1.0
        self.quotes["BTC", "M5"][1]["buy0"] = True
        live.cycle(self.st, self.quotes, self.at, False)
        reason = self.st["books"]["M5"]["signals"][-1][3]
        self.assertNotEqual(reason, "Negative sentiment")


if __name__ == "__main__":
    unittest.main()
