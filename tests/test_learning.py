import json
import unittest
from copy import deepcopy
from datetime import datetime

import learning as lab
from test_forward import END, NOW, bars, view


class LearningTests(unittest.TestCase):
    def test_routing_and_breakouts(self):
        rows = bars()
        self.assertTrue(lab.route("trend", -1, "Range", rows, 1))
        self.assertFalse(lab.route("MACD", -1, "Falling", rows, 1))
        self.assertTrue(lab.route("Range reversal", 1, "Rising", rows, 1))
        self.assertFalse(lab.route("bounce", 1, "Range", rows, 1))
        self.assertTrue(lab.route("breakout", -1, "Falling", rows, 1))
        rows[-1][3:5] = [98, 98.5]
        self.assertFalse(lab.route("breakout", -1, "Falling", rows, 1))
        self.assertEqual(lab.reaction(rows, 1), ("Support break", -1))

    def test_dst_overlap(self):
        for when in ("2026-06-01T12:30:00+00:00", "2026-12-01T13:30:00+00:00"):
            self.assertEqual(
                lab.session(datetime.fromisoformat(when).timestamp()), "Overlap"
            )
        self.assertEqual(
            lab.session(
                datetime.fromisoformat("2026-12-01T12:30:00+00:00").timestamp()
            ),
            "London",
        )

    def test_correlated_books_and_no_correlated_hedge_block(self):
        active = [{"symbol": s, "side": 1} for s in ("BTC", "ETH")]
        data = {k: list(range(30)) for k in ("BTC", "ETH", "ADA")}
        self.assertEqual(lab.exposure(active, "ADA", 1, data), "Correlation cap")
        self.assertFalse(lab.exposure(active, "ADA", -1, data))
        self.assertTrue(lab.exposure(active, "BTC", -1, data))
        self.assertTrue(lab.exposure(active, "ADA", 1, {}))

    def test_btc_comparison_and_duplicate_bar(self):
        data = {
            "candles": bars() + [[END, 100, 999, 1, 999]],
            "mark": 100,
            "buy": [False] * 3,
            "shortBuy": [True, False, False],
            "slow": 90,
            "atr": 1,
        }
        minute = deepcopy(data)
        minute["candles"][-2][0] = END - 60
        primary: dict = {
            "at": NOW,
            "start": NOW - 100,
            "end": NOW + 5000,
            "done": False,
            "books": {f: {} for f in lab.FRAMES},
            "monitor": {
                "coins": ["ADA"],
                "markets": {"M5": {"BTC": data, "ADA": data}, "M1": {"ADA": minute}},
            },
        }
        book = lab.new_book(primary)
        book["start"] = END
        lab.advance(book, primary, True)
        primary["at"] += 1
        lab.advance(book, primary, True)
        self.assertEqual(len(book["pending"]), 1)
        p = book["pending"][0]
        self.assertEqual(p["selected"], "BTC disagrees")
        self.assertFalse(p["noBTC"])
        self.assertEqual(p["regime"], "Falling")

    def test_rejected_call_and_entry_timing_are_priced_once(self):
        v = view()
        q = v["assets"]["XAUUSD"]
        q["bars"]["M5"]["checks"] = {"Range reversal": [True] * 3}
        book = lab.new_book(v["book"])
        book["start"] = END
        saved = deepcopy(v)
        lab.advance(book, v, False)
        self.assertEqual(v, saved)
        self.assertTrue(book["pending"][0]["selected"])
        book = json.loads(json.dumps(book))
        for i in range(1, 4):
            now = NOW + 300 * i
            v["book"]["at"] = now
            q.update(ts=now, bid=100 + i, ask=100.01 + i)
            lab.advance(book, v, False)
            lab.advance(book, v, False)
        self.assertEqual(len(book["resolved"]), 1)
        result = book["resolved"][0]
        self.assertGreater(result["net"], result["one"])
        self.assertGreater(result["net"], result["lateNet"])

    def test_missing_observation_never_uses_later_quote(self):
        b = {"pending": [{"symbol": "A", "due": END, "crypto": True}], "missed": 0}
        lab.update_pending(b, {}, END + 46, False)
        self.assertEqual(b["missed"], 1)
        self.assertFalse(b["pending"])

    def test_lifecycle_uses_net_exit_and_partial_flag(self):
        v = view()
        p = {
            "symbol": "XAUUSD",
            "frame": "M5",
            "agent": "MACD",
            "entry": 100,
            "entry_time": NOW,
            "qty": 1,
            "side": 1,
        }
        v["book"]["pos"] = {"XAUUSD": p}
        b = lab.new_book(v["book"])
        lab.advance(b, v, False)
        q = v["assets"]["XAUUSD"]
        v["book"]["at"] = NOW + 60
        q.update(ts=NOW + 60, bid=102, ask=102.01)
        lab.advance(b, v, False)
        v["book"].update(
            at=NOW + 120,
            pos={},
            closed=[dict(p, exit_time=NOW + 120, exit_reason="Stop", pnl=-1)],
        )
        lab.advance(b, v, False)
        rec = b["closed"][0]
        self.assertTrue(rec["earlier"])
        self.assertFalse(rec["partial"])
        self.assertAlmostEqual(rec["best"], 102 * 0.9999 - 100)
        self.assertLess(rec["worst"], 0)
