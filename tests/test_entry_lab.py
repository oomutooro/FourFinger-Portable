import json
import tempfile
import unittest
from pathlib import Path

import entry_lab as lab
import forward

END = 1800000000


def history(end):
    return [[end - i * 300, 100 - i, 101 - i, 99 - i, 100.5 - i]
            for i in range(60, 0, -1)]


class EntryLabTests(unittest.TestCase):
    def test_cost_and_opposing_strategy_veto(self):
        rows = history(END)
        call = {"predictions": {"lower": 1}, "votes": {"MACD": -1}}
        quote = forward.Tick(END, 101, 101)
        self.assertEqual(lab.plan(rows, 300, call, quote, 1)["reason"], "Opposing strategy")
        call["votes"].clear()
        self.assertEqual(lab.plan(rows, 300, call, quote, 1)["reason"], "Test")
        self.assertEqual(lab.plan(rows, 300, call, quote, 9999)["horizon"], 0)
        self.assertEqual(lab.choose_exit({"1": 4, "3": 5, "6": 5}, 3), 3)
        self.assertFalse(lab.expected_moves(rows, -1, 300))
        rows[-6][2] = 102
        self.assertEqual(lab.plan(rows, 300, call, quote, 1)["reason"], "Level in path")
        self.assertEqual(lab.levels(rows, 101)["resistance"], 102)

    def test_matched_comparison_restart_and_gap(self):
        series = forward.new_series("XAUUSD", "M5")
        series["review"] = {"last": {"predictions": {"lower": 1}, "votes": {}}}
        for i in [*range(13), 12, 14]:
            end = series["end"] = END + i * 300
            quote = forward.Tick(end, 101 + i, 101.01 + i)
            lab.observe(series, history(end), quote, end, forward.forecast_result, False)
            series = json.loads(json.dumps(series))
            scores = series["lab"]["scores"]
            if i < 12:
                self.assertFalse(scores)
            else:
                self.assertEqual(scores["dynamic"]["n"], 1)
                self.assertEqual(scores["dynamic"], scores["12"])
                self.assertGreater(scores["6"]["net"], scores["3"]["net"])
        self.assertEqual(series["lab"]["gaps"], 12)
        self.assertEqual(len(series["lab"]["pending"]), 1)

    def test_eat_days_rankings_and_repeatable_reports(self):
        self.assertEqual(lab.day(21 * 3600), "1970-01-02")
        trade = {"symbol": "BTC", "agent": "trend", "entry_time": END - 10,
                 "exit_time": END, "pnl": -1, "cost": 100, "exit_reason": "stop"}
        main = {"at": END, "done": False, "books": {"M1": {"closed": [
            trade, dict(trade, agent="bounce", pnl=2), dict(trade, exit_time=END + 1)
        ]}}}
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for _ in range(2):
                ranking = lab.daily_report(main, {"series": {}}, True, folder)
                self.assertEqual(ranking[0]["name"], "bounce")
                self.assertFalse(ranking[0]["ready"])
            files = list(folder.glob("*.md"))
            self.assertEqual(len(files), 1)
            self.assertIn("Net USD +1.000", files[0].read_text("utf8"))
