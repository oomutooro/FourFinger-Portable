"""Independent Biquote reader for the portable trial. No orders or account APIs."""

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

import discipline
import requests
import trade_plan
from diagnostics import worker_log
from entry_costs import VERSION, market_check
from market_rules import RULES, analyze, closed_bars, epoch
from portfolio import (
    ASSETS,
    FRAMES,
    SLIP,
    advance,
    new_book,
    quote_status,
    stock_session,
    trace_scan,
)
from research import Research, pair_headlines

ROOT = Path(__file__).resolve().parent
BOOK = ROOT / "markets.json"
VIEW = ROOT / "markets.js"
LOCAL = threading.local()
logger = worker_log("markets-errors.log")


def get(path, **params):
    if not hasattr(LOCAL, "session"):
        LOCAL.session = requests.Session()
    for attempt in range(2):
        try:
            response = LOCAL.session.get(
                "https://biquote.io/api/" + path, params=params, timeout=(4, 7)
            )
            response.raise_for_status()
            return response.json()
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            if attempt or (
                exc.response is not None and exc.response.status_code not in (502, 503, 504)
            ):
                raise
            time.sleep(1)


def quotes():
    try:
        data = get("latest", symbols=list(ASSETS))
        if not isinstance(data, dict):
            raise TypeError("Invalid quote batch")
    except (TypeError, ValueError, requests.RequestException):
        data = {}
    # Some sources lead the PC clock by a second or two. Wait for the tick time,
    # never act on a future observation or wait unboundedly on a bogus timestamp.
    received = time.time()
    ready = received
    for item in data.values():
        try:
            ts = epoch(item["timestamp"])
        except (ValueError, TypeError, KeyError, OverflowError):
            continue
        if ready < ts <= received + 3:
            ready = ts
    if ready > received:
        time.sleep(ready - received + 0.05)
    now = int(time.time())
    return {s: quote_status(s, data.get(s), now) for s in ASSETS}


def fetch(s, f):
    minutes = FRAMES[f]
    interval = "1h" if minutes == 60 else f"{minutes}m"
    try:
        data = get(s + "/ohlc", interval=interval, limit=125)
        return analyze(data, s, minutes, int(time.time())), ""
    except requests.RequestException:
        return None, "Feed error"
    except (TypeError, ValueError, KeyError, OverflowError):
        return None, "Waiting for valid closes"


def minute_window(symbol, end):
    """Supplementary M1 context only. Never submit it as a primary timeframe."""
    try:
        payload = get(symbol + "/ohlc", interval="1m", limit=75)
        return closed_bars(payload, symbol, 1, end)[-5:]
    except (requests.RequestException, TypeError, ValueError, KeyError, OverflowError):
        return []


class Scanner:
    def __init__(self, pool):
        self.pool = pool
        self.series = {}
        self.pending = {}
        self.errors = {}
        self.context = {}
        self.minutes = {}
        self.minute_end = 0

    def schedule_minutes(self, pool, ticks, now):
        end = now // 300 * 300
        if end == self.minute_end or now - end > 90:
            return
        self.minute_end = end
        self.minutes = {
            s: pool.submit(minute_window, s, end)
            for s, q in ticks.items() if q["status"] == "Fresh"
        }

    def collect(self, ticks, now, timeout=20):
        # Gold first. Keep completed analyses in memory until another candle closes.
        for s, q in ticks.items():
            if q["status"] != "Fresh":
                continue
            for f, minutes in FRAMES.items():
                key = (s, f)
                expected = now // (minutes * 60) * (minutes * 60)
                if key not in self.pending and self.series.get(key, {}).get("end") != expected:
                    self.pending[key] = self.pool.submit(fetch, s, f)
        if self.pending:
            wait(self.pending.values(), timeout=timeout)
        for key, future in list(self.pending.items()):
            if future.done():
                del self.pending[key]
                result, error = future.result()
                if result:
                    self.series[key] = result
                self.errors[key] = error

    def view(self, b, ticks, checks):
        markets = {}
        for s, q in ticks.items():
            item: dict[str, Any] = dict(q, group=ASSETS[s], bars={}, errors={})
            minute = self.minutes.get(s)
            if minute and minute.done() and not minute.exception():
                item["minutes"] = minute.result()
            item["exness"] = pair_headlines(
                s, self.context.get("news", {}).get("Exness", {}).get("items", []), b["at"]
            )
            if ASSETS[s] == "Stock CFDs" and not stock_session(b["at"]):
                item["session"] = "Outside US session"
            for f, n in FRAMES.items():
                key = (s, f)
                data = self.series.get(key)
                if data and data["end"] == b["at"] // (n * 60) * (n * 60):
                    if q["status"] == "Fresh" and data["end"] <= q["ts"] <= b["at"]:
                        cost = market_check(q["bid"], q["ask"], data["close"], data["atr"])
                        short = market_check(q["bid"], q["ask"], data["close"], data["atr"], short=True)
                        for side, check in ((1, cost), (-1, short)):
                            check["plan"] = trade_plan.calculate(
                                data.get("candles", []), q["bid"], q["ask"], data["atr"],
                                side, ASSETS[s], usd_base=s.startswith("USD"),
                            )
                        item["bars"][f] = dict(data, costCheck=cost, shortCost=short)
                    else:
                        item["bars"][f] = data
                elif q["status"] == "Fresh":
                    item["errors"][f] = (
                        "Loading"
                        if key in self.pending
                        else self.errors.get(key) or "Waiting for close"
                    )
            markets[s] = item
        return {
            "book": b,
            "assets": markets,
            "frames": FRAMES,
            "rules": RULES,
            "slip": SLIP,
            "entry_screen": VERSION,
            "newChecks": checks,
            "context": self.context,
        }


def save(path, text):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf8")
    os.replace(tmp, path)


def publish(scanner, b, ticks, checks):
    trace_scan(b, ticks, scanner.series, checks)
    save(BOOK, json.dumps(b, allow_nan=False, separators=(",", ":")))
    view = scanner.view(b, ticks, checks)
    try:
        from forward import attach

        attach(view, BOOK.with_name("forward-markets.json"), crypto=False)
    except Exception:
        logger.exception("Parallel markets study unavailable")
        view["parallel_error"] = True
    save(VIEW, "window.markets=" + json.dumps(view, allow_nan=False, separators=(",", ":")))


def run(end, finished):
    research = Research(get)
    try:
        run_scanner(end, finished, research)
    finally:
        research.close()


def run_scanner(end, finished, research):
    # Only the worker holding the original process lock can start this thread.
    ticks: dict[str, dict[str, Any]] = {}
    with (
        ThreadPoolExecutor(5, thread_name_prefix="prices") as pool,
        ThreadPoolExecutor(3, thread_name_prefix="context-m1") as lower_pool,
    ):
        scanner = Scanner(pool)
        while True:
            try:
                now = int(time.time())
                b = json.loads(BOOK.read_text("utf8")) if BOOK.exists() else new_book(now, end)
                if b["end"] != end:
                    raise ValueError("Different trial in markets.json. Preserving existing data.")
                if b["done"]:
                    return
                if not finished.is_set() and now < end:
                    try:
                        research.schedule(ASSETS, now)
                    except Exception:
                        # Supplemental data must not delay the quote and risk checks.
                        logger.exception("Chart context scheduling failed")
                    ticks = quotes()
                    start = int(time.time())
                    scanner.schedule_minutes(lower_pool, ticks, start)
                    scanner.collect(ticks, start, min(20, max(0, end - start)))
                    if time.time() - start >= 8 and not finished.is_set() and time.time() < end:
                        ticks = quotes()
                else:
                    ticks = {s: {"status": "Finished"} for s in ASSETS}
                now = int(time.time())
                for q in ticks.values():
                    if q["status"] == "Fresh" and now - q["ts"] > 75:
                        q["status"] = "Stale"
                discipline.activate(b, now)
                checks = advance(b, ticks, scanner.series, now, finished.is_set())
                try:
                    scanner.context = research.collect(now)
                except Exception:
                    logger.exception("Chart context update failed")
                publish(scanner, b, ticks, checks)
                if b["done"]:
                    return
            except Exception:
                logger.exception("Markets scan failed")
                if finished.is_set() or time.time() >= end:
                    return
            # Offset requests from the Binance sweep. Avoid tight retry loops.
            now = time.time()
            finished.wait(max(0, min(end - now, max(24, 73 - now % 60))))


def start(end):
    finished = threading.Event()
    thread = threading.Thread(target=run, args=(end, finished), name="paper-markets", daemon=True)
    thread.start()
    return finished, thread
