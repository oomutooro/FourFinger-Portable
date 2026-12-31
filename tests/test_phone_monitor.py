import copy
import json
import subprocess
import unittest
from unittest.mock import patch

import phone_monitor as phone


class PhoneMonitorTests(unittest.TestCase):
    def setUp(self):
        self.book = {
            "closed": [
                {"symbol": "XAUUSD", "exit_time": 90, "side": -1, "pnl": 1.23456},
                {"symbol": "XAUUSD", "exit_time": 80, "pnl": -0.5},
                {"symbol": "XAGUSD", "exit_time": 95, "pnl": 0},
            ],
            "pos": {"XAUUSD": {"side": -1, "mark": "private"}, "USDJPY": {}},
            "pause": False, "halt": False, "nav": 10001,
        }
        self.m = {
            **self.book, "end": 500, "at": 100, "done": False, "checks": 99,
            "scans": [{"fresh": 8, "total": 10}], "events": ["private"],
            "goldEMA": {"signals": 5, "blocks": {"private": 4}},
        }
        self.c = {
            "end": 500, "at": 110, "done": False, "feeds": 42, "telegram": "private",
            "books": {f: copy.deepcopy(self.book) for f in phone.FRAMES},
        }

    def test_only_numeric_aggregates_leave_the_worker(self):
        original = copy.deepcopy(self.m)
        result = phone.summary(self.m, self.c)
        self.assertEqual(self.m, original)
        self.assertNotIn("private", json.dumps(result))
        self.assertNotIn("XAUUSD", json.dumps(result))
        b = result["markets"]["book"]
        self.assertEqual(b["curve"], [0, -0.5, 0.7346, 0.7346])
        self.assertEqual((b["closed"], b["wins"], b["buys"], b["sells"]), (3, 1, 1, 1))
        g = result["markets"]["gold"]
        self.assertEqual((g["long"]["net"], g["short"]["net"], g["blocks"]), (-0.5, 1.2346, 4))
        self.assertTrue(g["open"])
        self.assertEqual(len(result["crypto"]["books"]), 5)

    def test_empty_books_and_independent_status(self):
        self.c["books"]["H1"]["closed"] = []
        self.c["done"] = True
        result = phone.summary(self.m, self.c)
        self.assertEqual(result["crypto"]["books"]["H1"]["curve"], [0])
        self.assertFalse(result["markets"]["done"])
        self.assertTrue(result["crypto"]["done"])

    def test_invalid_values_cannot_be_uploaded_as_text(self):
        for key, value in (("checks", "private"), ("nav", float("nan")),
                           ("done", "private"), ("end", 700)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                phone.summary({**self.m, key: value}, self.c)

    @patch("phone_monitor.git", return_value="https://example.org/other.git")
    def test_rejects_unexpected_remote(self, git):
        with self.assertRaises(ValueError):
            phone.publish(phone.summary(self.m, self.c))
        git.assert_called_once()

    @patch("pathlib.Path.write_text")
    @patch("phone_monitor.publish")
    @patch("phone_monitor.read_summary", return_value={"end": 500})
    def test_deadline_guards(self, read, publish, log):
        with patch("time.time", return_value=1500):
            for end in ["500", "501"]:
                with patch("sys.argv", ["phone", "--publish", "--until", end]):
                    with self.assertRaises(ValueError):
                        phone.main()
        publish.assert_not_called()

    @patch("pathlib.Path.write_text")
    @patch("time.sleep")
    @patch("phone_monitor.publish")
    @patch("phone_monitor.read_summary", return_value={"end": 500})
    def test_push_retry_syncs_and_logs_no_raw_errors(self, read, publish, sleep, log):
        publish.side_effect = [
            subprocess.CalledProcessError(1, ["git", "-c", "x", "push"], stderr=b"private"),
            "abc123",
        ]
        with patch("time.time", return_value=100):
            self.assertEqual(phone.update(500), "abc123")
        sleep.assert_called_once_with(8)
        publish.assert_called_with({"end": 500}, sync=True)
        self.assertNotIn("private", str(log.call_args_list))
