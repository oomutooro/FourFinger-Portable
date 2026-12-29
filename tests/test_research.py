"""Offline regression tests for optional research and paper-scan replay."""

import unittest
from concurrent.futures import Future
from datetime import UTC, datetime
from email.utils import formatdate
from unittest.mock import Mock, patch

import portfolio
import research

NOW = 1800000015


class ResearchTests(unittest.TestCase):
    def test_news_rejects_bad_dates_duplicate_titles_and_untrusted_links(self):
        def item(title, date, url="https://news.google.com/rss/articles/abc"):
            return (
                f"<item><title>{title} - Wire</title><source>Wire</source>"
                f"<pubDate>{date}</pubDate><link>{url}</link></item>"
            )

        valid = formatdate(NOW - 120, usegmt=True)
        feed = "".join(
            [
                "<item/>",
                item("Broken", "unknown"),
                item("Old", formatdate(NOW - 4 * 86400)),
                item("Future", formatdate(NOW + 60)),
                item("Off site", valid, "https://news.google.com.example.com/"),
                item("Gold", valid),
                item("Gold", valid),
            ]
        )
        response = Mock(content=f"<rss><channel>{feed}</channel></rss>".encode())
        with (
            patch("research.requests.get", return_value=response),
            patch("research.time.time", return_value=NOW),
        ):
            stories = research.news("Gold")
        self.assertEqual(
            stories,
            [
                {
                    "title": "Gold",
                    "source": "Wire",
                    "at": NOW - 120,
                    "url": "https://news.google.com/rss/articles/abc",
                }
            ],
        )

    def test_context_keeps_gaps_and_only_completed_candles(self):
        for frame, interval, step in [("D1", "1d", 86400), ("H4", "4h", 14400)]:
            with self.subTest(frame=frame), patch("research.time.time", return_value=NOW):
                end = NOW // step * step
                bars = [
                    {
                        "openTime": datetime.fromtimestamp(end - i * step, UTC).isoformat(),
                        "open": 101,
                        "close": 102,
                        "high": 103,
                        "low": 100,
                        "isOpen": i == 2,
                    }
                    for i in range(125)
                    if i != 3
                ]
                get = Mock(return_value={"symbol": "XAUUSD", "interval": interval, "bars": bars})
                chart = research.chart(get, "XAUUSD", frame)
                get.assert_called_once_with("XAUUSD/ohlc", interval=interval, limit=125)
                self.assertEqual(chart["end"], end)
                times = [row[0] for row in chart["candles"]]
                self.assertEqual(len(times), 120)
                self.assertEqual(times, sorted(times))
                self.assertEqual(times[-2:], [end - 4 * step, end - step])
                del bars[60:]
                with self.assertRaisesRegex(ValueError, "Short history"):
                    research.chart(get, "XAUUSD", frame)

    def test_failed_history_refresh_preserves_previous_chart_and_retries(self):
        reader = research.Research(Mock())
        self.addCleanup(reader.close)
        failed = Future()
        failed.set_exception(ValueError("Short history"))
        key = ("XAUUSD", "D1")
        reader.jobs[key] = failed
        reader.charts["XAUUSD"] = {"D1": {"end": NOW - 86400}}
        saved = reader.collect(NOW)
        self.assertEqual(saved["charts"]["XAUUSD"]["D1"]["end"], NOW - 86400)
        self.assertEqual(reader.due[key], NOW + 300)
        self.assertNotIn(key, reader.jobs)

    def test_replay_records_quiet_scans_and_only_current_decisions(self):
        book = portfolio.new_book(NOW, NOW + 7200)
        for i in range(60):
            book["at"] = NOW + i * 60
            portfolio.trace_scan(book, {}, {}, 0)
        book["at"] = current = NOW + 3600
        book["events"] = [
            {"at": current - 60, "kind": "buy", "agent": "Squeeze"},
            {"at": current, "kind": "skip", "agent": "MACD"},
            {"at": current, "kind": "sell", "agent": "Pullback"},
        ]
        quote = {"status": "Fresh", "ts": current}
        portfolio.trace_scan(book, {"XAUUSD": quote}, {("XAUUSD", "M5"): {"end": current - 15}}, 4)
        self.assertEqual(len(book["scans"]), 60)
        self.assertEqual(book["scans"][0]["at"], NOW + 60)
        self.assertEqual(book["scans"][-2]["checks"], 0)
        scan = book["scans"][-1]
        self.assertEqual((scan["fresh"], scan["available"], scan["checks"]), (1, 1, 4))
        self.assertEqual((scan["opened"], scan["blocked"], scan["exits"]), (0, 1, 1))
        self.assertEqual(scan["counts"]["MACD"], 1)
        self.assertEqual(sum(scan["counts"].values()), 1)
        self.assertEqual(book["nav"], portfolio.START)
        self.assertFalse(book["pos"])
