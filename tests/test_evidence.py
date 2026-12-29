"""Decision boundaries for crypto paper trading. No API or messaging calls."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import evidence
import live


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.start = 1800000000
        self.st = live.initial(self.start)
        self.st["at"] = self.start + 4 * 86400
        self.paper = self.st["books"]["M5"]["closed"]
        self.paper.extend(
            {
                "symbol": "BTC",
                "agent": "trend",
                "condition": "Range",
                "entry_time": self.start + i * 25000,
                "exit_time": self.start + i * 25000 + 200,
                "pnl": 1,
                "cost": 100,
                "cost_screen": evidence.VERSION,
            }
            for i in range(10)
        )
        self.series = {
            "group": "Crypto",
            "symbol": "BTC",
            "frame": "M5",
            "start": self.start,
            "until": self.start,
            "trades": [["trend", "Range", i * 300, i * 300 + 100, 0.04] for i in range(1, 31)],
        }
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "example.js"
        self.enterContext(patch.object(evidence, "HISTORY", self.path))
        self.addCleanup(evidence._read_report.cache_clear)

    def evaluate(self):
        js = "window.backtestData=" + json.dumps(
            {"version": 1, "screen": evidence.VERSION, "series": [self.series]}
        )
        self.path.write_text(js, encoding="utf8")
        evidence._read_report.cache_clear()
        return evidence.evidence_multiplier(self.st, "BTC", "M5", "trend", "Range")

    def test_positive_never_breaks_either_risk_cap(self):
        self.assertEqual(self.evaluate(), (1.0, "Evidence-positive"))
        self.assertEqual(live.entry_size(10000, 100, 99, 1.25), 100)
        self.assertLess(live.entry_size(10000, 100, 80, 1.25), 50)
        self.assertEqual(live.entry_size(10000, 100, 99, 0), 0)

    def test_negative_needs_all_thresholds_on_exact_cell(self):
        self.paper[0]["pnl"] = -20
        self.assertEqual(self.evaluate(), (0.0, "Evidence-negative"))
        for field, value in [
            ("condition", "Rising"),
            ("cost_screen", "legacy"),
            ("agent", "bounce"),
            ("symbol", "ETH"),
            ("cost", 0),
            ("pnl", float("nan")),
            ("exit_time", self.st["at"] + 1),
        ]:
            with patch.dict(self.paper[-1], {field: value}):
                self.assertEqual(self.evaluate(), (1.0, "Insufficient evidence"))
        self.series["trades"].pop()
        self.assertEqual(self.evaluate(), (1.0, "Insufficient evidence"))

    def test_three_entry_days_and_same_trial_required(self):
        self.series["start"] -= 60
        self.assertEqual(self.evaluate()[1], "Insufficient evidence")
        self.series["start"] = self.start
        for i, p in enumerate(self.paper):
            p["entry_time"] = self.start + i * 60
        self.assertEqual(self.evaluate()[1], "Insufficient evidence")

    def test_corrupt_or_overlapping_history_cannot_veto_or_increase(self):
        self.series["trades"][0][3] = self.start + 1
        self.assertEqual(self.evaluate(), (1.0, "History unavailable"))
        self.path.write_text("window.backtestData={", encoding="utf8")
        self.assertEqual(
            evidence.evidence_multiplier(self.st, "BTC", "M5", "trend", "Range"),
            (1.0, "History unavailable"),
        )
        self.assertEqual(
            evidence.evidence_multiplier(self.st, "BTC", "M1", "trend", "Range")[1],
            "History unavailable",
        )
