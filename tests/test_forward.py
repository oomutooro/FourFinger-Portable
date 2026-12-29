"""Forward studies use observed fills only, with no orders in the primary accounts."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import entry_costs
import forecast_replay
import forward as f
import live
import market_rules
import portfolio
import timeframe_review as review
import world

END = 1800000000
NOW = END + 15


def bars(end=END, side=-1, delta=0.1):
    result = []
    for i in range(120):
        price = 100 + side * (i - 119) * delta
        result.append([end - (120 - i) * 300, price, price + 0.03, price - 0.03, price])
    return result


def data(end=END, side=-1) -> dict:
    return {
        "candles": bars(end, side),
        "atr": 1.0,
        "checks": {"MACD": [False]},
        "exits": {"MACD": False},
    }


def view():
    b = portfolio.new_book(NOW - 1000, NOW + 5000)
    b["at"] = NOW
    return {
        "book": b,
        "assets": {
            "XAUUSD": {
                "status": "Fresh",
                "ts": NOW,
                "bid": 99.99,
                "ask": 100.01,
                "bars": {"M5": data()},
            }
        },
    }


class ForwardTests(unittest.TestCase):
    def test_matched_forecast_returns_count_both_legs_and_abstentions(self):
        totals = {}
        calls = {"lower": 1, "parent": -1, "agreement": 0}
        tick = f.forecast_price(f.Tick(END, 100, 100, True))
        f.score_returns(totals, "BTC", calls, tick, tick)
        for key in ("lower", "parent"):
            self.assertEqual(totals[key]["gross"], 0)
            self.assertAlmostEqual(totals[key]["net"], -0.32, places=3)
        self.assertEqual(totals["agreement"]["windows"], 1)
        self.assertEqual(totals["agreement"]["n"], 0)
        f.score_returns(totals, "BTC", dict(calls, parent=0), tick, tick)
        self.assertEqual(totals["lower"]["windows"], 1)

    def test_forecast_returns_use_saved_prices_and_skip_missing_or_late_exits(self):
        series = f.new_series("XAUUSD", "M5")
        review = series["review"] = {"last": {}}
        for offset in (0, 300, 900, 1200):
            now = END + offset + (100 if offset == 1200 else 10)
            review["last"] = {"end": END + offset, "predictions": {"lower": 1, "parent": -1}}
            price = 100 + offset / 300
            f.price_review(series, f.Tick(now, price, price + 0.1), now)
        self.assertEqual(review["unpriced"], 2)
        self.assertEqual(review["returns"]["lower"]["n"], 1)
        self.assertAlmostEqual(review["returns"]["lower"]["net"],
                               100 * (101 * 0.9999 / (100.1 * 1.0001) - 1))
        self.assertLess(review["returns"]["parent"]["net"], 0)
        self.assertNotIn("priced", review)

    def test_cooldown_replay_has_no_retroactive_or_opposite_side_exclusions(self):
        trade = {"symbol": "XAUUSD", "frame": "M5", "side": -1, "reason": "Stop",
                 "opened": END, "closed": END + 30, "pnl": -1}
        blocked = dict(trade, opened=END + 300, closed=END + 310)
        trades = [blocked, trade, dict(blocked, side=1), dict(trade, opened=END + 930,
                                                             closed=END + 990)]
        self.assertEqual(forecast_replay.cooldown(trades), [blocked])

    def test_minute_context_is_separate_from_market_entry_frames(self):
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(1) as pool, patch.object(world, "minute_window") as read:
            read.return_value = [[END - 60, 100, 101, 99, 100]]
            scanner = world.Scanner(pool)
            ticks = self.v["assets"]
            scanner.schedule_minutes(pool, ticks, NOW)
            scanner.schedule_minutes(pool, ticks, NOW + 60)
            scanner.minutes["XAUUSD"].result(timeout=5)
            read.assert_called_once_with("XAUUSD", END)
            snapshot = scanner.view(self.v["book"], ticks, 0)
            self.assertEqual(snapshot["assets"]["XAUUSD"]["minutes"], read.return_value)
            self.assertNotIn("M1", snapshot["frames"])
            self.assertFalse(scanner.series)

    def test_three_wrong_calls_pause_only_that_regime_strategy_and_side(self):
        state = {"scores": {}, "history": {}}
        for i in range(3):
            end = END + i * 300
            state["last"] = {
                "end": end - 300, "regime": "Range", "predictions": {},
                "votes": {"trend": 1, "bounce": -1},
            }
            review.settle(state, [[end - 300, 100, 101, 98, 99]], end, 300)
        self.assertEqual(state["history"]["Range/trend/1"]["until"], END + 1500)
        self.assertEqual(state["history"]["Range/bounce/-1"]["until"], 0)

    def test_lower_windows_exclude_future_and_reject_gaps(self):
        for frame, count in (("M5", 5), ("M15", 3), ("M30", 2), ("H1", 2)):
            step = portfolio.FRAMES[frame] * 60 // count
            rows = [[END - i * step, 1, 2, 1, 2] for i in range(count, -1, -1)]
            self.assertEqual(review.inside(rows, frame, END), [1] * count)
            self.assertEqual(review.inside(rows[1:], frame, END), [])
            self.assertEqual(review.inside(rows + rows[:1], frame, END), [])

    def test_score_only_the_next_bar_and_keep_the_prior_decision(self):
        series = f.new_series("XAUUSD", "M5")
        sample = data()
        sample["short_checks"] = {"MACD": [True, True, True]}
        parts = [[END - i * 60, 2, 2, 1, 1] for i in range(5, 0, -1)]
        for i in (0, 1, 1, 3):
            series["end"] = END + 300 * i
            sample["candles"] = bars(series["end"])
            sample["candles"][-1][1] = 100.01
            review.review_bar(series, sample, parts, False)
            result = series["review"]
            self.assertEqual(len(result["last"]["votes"]), 4)
            self.assertEqual(result["last"]["votes"]["MACD"], -1)
            if not i:
                self.assertFalse(result["scores"])
            else:
                self.assertEqual(result["scores"]["lower"], {"n": 1, "hits": 1})
        self.assertEqual(series["review"]["missed"], 1)

    def test_pick_needs_past_evidence_and_respects_pause(self):
        sample = data()
        sample["short_checks"] = {"MACD": [True, True, True]}
        parts = [[END - i * 60, 2, 2, 1, 1] for i in range(5, 0, -1)]
        series = f.new_series("XAUUSD", "M5")
        series["end"] = END
        for until in (0, END + 300):
            history = {"Falling/MACD/-1": {
                "sample": [[END - i * 86400, 1] for i in range(10, 0, -1)], "until": until,
            }}
            series["review"] = {"history": history, "scores": {}}
            review.review_bar(series, sample, parts, False)
            self.assertEqual(series["review"]["last"]["chosen"], "" if until else "MACD")

    def test_scaled_add_is_once_only_and_never_on_exit(self):
        for side in (-1, 1):
            p: dict = {
                "symbol": "XAUUSD", "entry": 100, "side": side, "distance": 2, "qty": 1,
                "stop": 100 - side * 2, "mark": 100 + side, "scaleTest": {"pnl": 0},
            }
            tick = f.Tick(NOW, p["mark"], p["mark"])
            f.shadow_scale(p, tick, True)
            self.assertNotIn("added", p["scaleTest"])
            f.shadow_scale(p, tick, False)
            leg = p["scaleTest"]
            self.assertLessEqual(leg["entry"] * leg["qty"], 50)
            self.assertLessEqual(abs(leg["entry"] - p["stop"]) * leg["qty"], 1)
            f.shadow_scale(p, f.Tick(NOW + 30, 100, 100), False)
            self.assertEqual(leg["added"], NOW)
            self.assertEqual(p["qty"], 1)

    def test_quality_filters_and_directional_pause_survive_reload(self):
        for side in (-1, 1):
            sample = data()
            p = 100 - side * 3.6
            for i, r in enumerate(sample["candles"]):
                q = p + side * (0.14 if i % 3 else -0.19)
                r[1:] = [p, max(q, p) + 0.01, min(q, p) - 0.01, q]
                p = q
            book = deepcopy(self.book)
            book["at"] = NOW
            tick = f.Tick(NOW, 99.99, 100.01)
            series = f.new_series("XAUUSD", "M5")
            f.observe(book, series, tick, sample)
            slot = "guarded:guarded"
            self.assertEqual(series["pos"][slot]["side"], side)
            self.assertIn("momentum:momentum", series["pos"])
            f.close_trade(book, series, slot, "Stop")
            restored = json.loads(json.dumps(series))
            self.assertEqual(restored["pausedUntil"], {str(side): NOW + 900})
            for offset in (300, 900):
                later = deepcopy(sample)
                for r in later["candles"]:
                    r[0] += offset
                book["at"] = NOW + offset
                tick = f.Tick(NOW + offset, 99.99, 100.01)
                f.observe(book, restored, tick, later)
                self.assertEqual(slot in restored["pos"], offset == 900)
                other = f.new_series("XAGUSD", "M5")
                f.observe(book, other, tick, later)
                self.assertIn(slot, other["pos"])
            sample["candles"][-10][2 if side > 0 else 3] = 100 + side * 3
            self.assertIn("range", f.breakout_check(sample["candles"], side))
            self.assertIn("RSI", f.momentum_check(bars(side=side), side))

    def test_new_studies_do_not_backfill_or_bypass_risk(self):
        for start, risk in ((NOW, False), (END, True)):
            book = deepcopy(self.book)
            book.update(at=NOW, qualityStart=start)
            series = f.new_series("XAUUSD", "M5")
            f.observe(book, series, f.Tick(NOW, 99.99, 100.01), data(), risk)
            for rule in f.QUALITY:
                self.assertEqual(series.get(rule), "Risk limit" if risk else None)
                self.assertNotIn(rule + ":" + rule, series["pos"])

    def test_confirmation_uses_closed_partner_and_rejects_extension_and_chop(self):
        rows = bars()
        partner = bars()
        for i, r in enumerate(partner):
            r[0] = END - (120 - i) * 900

        def check(atr: float = 1):
            return f.confirmation(rows, {"candles": partner}, "M5", END, -1, atr, False)

        self.assertEqual(check(), "")
        self.assertIn("Extended", check(0.2))
        partner[-1][0] += 900
        self.assertIn("unavailable", check())
        partner[-1][0] -= 900
        for i, r in enumerate(rows):
            r[4] = 100 + i % 2
        self.assertIn("Choppy", check())
        for i, r in enumerate(partner):
            r[4] = 100 + i
        self.assertIn("disagrees", check())

    def test_pair_headlines_require_exact_symbol_or_gold_and_valid_age(self):
        from research import pair_headlines

        items = [
            {"title": t, "at": NOW}
            for t in ("EUR/USD lower", "XAUUSD higher", "Golden cross", "Gold rises", "EURUSDT")
        ]
        self.assertEqual(len(pair_headlines("EURUSD", items, NOW)), 1)
        self.assertEqual(len(pair_headlines("XAUUSD", items, NOW)), 2)
        self.assertFalse(pair_headlines("XAUUSD", items, NOW + 86400))

    def setUp(self):
        self.v = view()
        self.book = f.new_book(self.v["book"])
        self.book["start"] = END - 1

    def test_four_emas_require_slope_and_break_and_can_join_an_ongoing_decline(self):
        for side in [-1, 1]:
            rows = bars(side=side)
            sig = f.signals(rows)
            self.assertEqual(sig["signals"]["stack"], side)
            self.assertEqual(sig["signals"]["cross"], 0)
            self.assertEqual(sig["signals"]["slow"], 0)
            self.assertEqual(sig["bias"], side)
            self.assertEqual(len(sig["ema"]), 4)
            rows[-2][2 if side == 1 else 3] = 100 + side
            self.assertEqual(f.signals(rows)["signals"]["stack"], 0)
            for row in rows:
                row.extend([row[4] - side * 20, row[4] - side * 10])
            rows[-2][2 if side == 1 else 3] = 100 - side * 0.04
            rows[-6][5] = rows[-1][5] + side
            self.assertEqual(f.signals(rows)["signals"]["stack"], 0)
        flat = bars(delta=0)
        flat[-1][4] = 90
        sig = f.signals(flat)
        self.assertEqual(sig["signals"]["cross"], -1)
        self.assertEqual(sig["signals"]["slow"], -1)

    def test_short_exits_at_ask_after_costs_and_preserves_main_state(self):
        before = deepcopy(self.v)
        f.advance(self.book, self.v, False)
        self.assertEqual(self.v, before)
        series = self.book["series"]["XAUUSD:M5"]
        p = series["pos"]["stack:stack"]
        self.assertEqual(p["side"], -1)
        self.assertAlmostEqual(p["entry"], 99.99 * (1 - portfolio.SLIP))
        self.assertGreater(p["stop"], p["entry"])
        self.assertLess(p["pnl"], 0)
        self.v["book"]["at"] += 60
        self.v["assets"]["XAUUSD"].update(bid=95.99, ask=96.01, ts=NOW + 60)
        f.advance(self.book, self.v, False)
        self.assertEqual(series["bars"], 1)
        self.assertFalse(series["pos"])
        trade = self.book["closed"][0]
        self.assertEqual(trade["reason"], "Target")
        self.assertAlmostEqual(
            trade["pnl"], trade["qty"] * (trade["entry"] - 96.01 * (1 + portfolio.SLIP))
        )
        self.assertEqual(series["results"]["stack"]["shorts"], 1)
        self.assertEqual(series["results"]["stack"]["wins"], 1)

    def test_gaps_and_missing_bars_do_not_prevent_stops(self):
        f.advance(self.book, self.v, False)
        self.v["book"]["at"] += 60
        q = self.v["assets"]["XAUUSD"]
        q.update(bid=104, ask=105, ts=NOW - 90, bars={})
        f.advance(self.book, self.v, False)
        self.assertFalse(self.book["closed"])
        self.v["book"]["at"] += 60
        q.update(ts=NOW + 120)
        f.advance(self.book, self.v, False)
        trade = self.book["closed"][0]
        self.assertEqual(trade["reason"], "Stop")
        self.assertLess(trade["pnl"], -5)
        self.assertAlmostEqual(trade["fill"], 105 * (1 + portfolio.SLIP))

    def test_missed_signals_and_expensive_or_risky_entries_stay_blocked(self):
        current = self.v["book"]
        for reason in ("Late scan", "Costs", "Risk limit"):
            book = deepcopy(self.book)
            current["at"] = END + 120 if reason == "Late scan" else NOW
            current["halt"] = reason == "Risk limit"
            self.v["assets"]["XAUUSD"].update(
                ts=current["at"], ask=100.8 if reason == "Costs" else 100.01
            )
            f.advance(book, self.v, False)
            series = book["series"]["XAUUSD:M5"]
            self.assertFalse(series["pos"])
            self.assertIn(reason, series["decision"])
        screen = entry_costs.market_check(99.99, 100.01, 100.5, 1, short=True)
        self.assertAlmostEqual(screen["drift"], 50)
        self.assertAlmostEqual(
            screen["breakEven"],
            100 * (100.01 - 99.99 * (1 - portfolio.SLIP) / (1 + portfolio.SLIP)),
        )

    def test_partial_entry_bar_never_tightens_and_short_stop_cannot_loosen(self):
        f.advance(self.book, self.v, False)
        p = self.book["series"]["XAUUSD:M5"]["pos"]["stack:stack"]
        original = p["stop"]
        rows = bars(END + 300)
        tick = f.Tick(NOW + 300, 99.99, 100.01)
        rows[-1][3] = 97
        f.tighten(p, rows, tick)
        self.assertEqual(p["stop"], original)
        rows[-1][0] += 300
        f.tighten(p, rows, tick)
        self.assertAlmostEqual(p["stop"], 99.01)
        rows[-1][3] = 100
        f.tighten(p, rows, tick)
        self.assertAlmostEqual(p["stop"], 99.01)

    def test_crypto_excludes_forming_m1_and_checks_news_btc_and_fees(self):
        st = live.initial(NOW - 600)
        st.update(at=NOW, done=False)
        q = data()
        q.update(mark=100, buy=[True, False, False], sell=[False] * 3, slow=110)
        q["candles"].append([END, 100, 999, 1, 999])
        st["monitor"] = {"coins": ["BTC"], "markets": {"M1": {"BTC": q}, "M5": {"BTC": q}}}
        for veto, slow, reason in [
            ("News", 110, "News veto"),
            ("", 90, "BTC trend disagrees"),
            ("", 110, "Entered short"),
        ]:
            st["veto"] = veto
            q["slow"] = slow
            book = f.new_book(st)
            book["start"] = END - 1
            f.advance(book, st, True)
            self.assertNotIn("BTC:M1", book["series"])
            series = book["series"]["BTC:M5"]
            self.assertEqual(series["decision"], reason)
        p = series["pos"]["stack:stack"]
        self.assertAlmostEqual(
            p["pnl"],
            p["qty"] * (p["entry"] * (1 - live.fee) - 100 * (1 + live.slip) * (1 + live.fee)),
        )
        self.assertEqual(set(series["pos"]), {"stack:stack"})
        self.assertFalse(st["books"]["M5"]["pos"])

    def test_primary_and_trailing_variants_start_from_identical_worker_flags(self):
        self.v["assets"]["XAUUSD"]["bars"]["M5"]["checks"]["MACD"] = [True] * 3
        f.advance(self.book, self.v, False)
        pos = self.book["series"]["XAUUSD:M5"]["pos"]
        self.assertEqual(pos["current:MACD"]["entry"], pos["trail:MACD"]["entry"])
        self.assertEqual(pos["current:MACD"]["side"], 1)
        self.v["book"]["at"] += 60
        self.v["book"]["done"] = True
        f.advance(self.book, self.v, False)
        self.assertFalse(pos)
        self.assertEqual(len(self.book["closed"]), 3)
        self.assertTrue(self.book["done"])

    def test_restart_never_replays_or_duplicates_and_rejects_mismatched_state(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "study.json"
            f.attach(self.v, path, crypto=False)
            self.assertEqual(self.v["parallel"]["series"]["XAUUSD:M5"]["bars"], 0)
            self.v["book"]["at"] += 300
            self.v["assets"]["XAUUSD"].update(ts=NOW + 300, bars={"M5": data(END + 300)})
            f.attach(self.v, path, crypto=False)
            first = json.loads(path.read_text())
            self.assertEqual(len(first["series"]["XAUUSD:M5"]["pos"]), 1)
            f.attach(self.v, path, crypto=False)
            self.assertEqual(first, json.loads(path.read_text()))
            self.v["book"]["start"] += 1
            with self.assertRaises(ValueError):
                f.attach(self.v, path, crypto=False)
            self.assertEqual(first, json.loads(path.read_text()))

    def test_study_failure_does_not_interrupt_primary_market_report(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(world, "BOOK", Path(temp) / "book.json"),
            patch.object(world, "VIEW", Path(temp) / "market.js"),
            patch.object(f, "attach", side_effect=OSError),
            self.assertLogs(world.logger, level="ERROR"),
        ):
            world.publish(world.Scanner(None), self.v["book"], {}, 0)
            self.assertTrue(world.BOOK.exists())
            self.assertTrue(json.loads(world.VIEW.read_text().split("=", 1)[1])["parallel_error"])

    def test_market_ema_windows_agree_with_worker(self):
        rows = bars()
        generated = market_rules.evaluate(rows, 300, END)
        self.assertAlmostEqual(f.signals(rows)["ema"][-1], generated["candles"][-1][5])
