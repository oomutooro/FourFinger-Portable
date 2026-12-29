"""Read-only chart history and market headlines. This module cannot submit signals."""

import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import requests
from headlines import rss_items
from market_rules import closed_bars

PERIODS = {"H4": 240, "D1": 1440}
TOPICS = {
    "Gold": '"gold prices" OR "spot gold"',
    "Metals": '"silver prices" OR "platinum prices" OR "palladium prices"',
    "Forex": '"forex" OR "dollar index" OR "euro dollar"',
    "Stock CFDs": '"US stocks" OR "Wall Street" OR "Nasdaq stocks"',
    "Asia-Pacific": '"Asia stocks" OR "Japan markets" OR "Hong Kong stocks" OR "Taiwan markets"',
    "Europe": '"European stocks" OR "Germany 30" OR "France 40"',
    "Crypto": '"bitcoin OR ethereum OR crypto"',
}


def news(topic):
    now = int(time.time())
    stories = []
    feeds = [
        (
            "Google",
            "https://news.google.com/rss/search",
            {"q": f"({TOPICS[topic]}) when:1d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
        ),
        ("Reuters", "https://feeds.reuters.com/reuters/worldNews", {}),
        ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews", {}),
        ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", {}),
        ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", {}),
    ]
    if topic == "Crypto":
        feeds += [
            ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", {}),
            ("Cointelegraph", "https://cointelegraph.com/rss", {}),
        ]
    seen = set()
    sources = []
    for source, url, params in feeds:
        try:
            response = requests.get(url, params=params, timeout=(4, 7))
            response.raise_for_status()
            found = 0
            for story in rss_items(ET.fromstring(response.content), now, 86400):
                if story["title"] in seen:
                    continue
                seen.add(story["title"])
                url_parts = urlsplit(story["url"])
                if url_parts.scheme != "https":
                    continue
                if source == "Google" and url_parts.netloc != "news.google.com":
                    continue
                if story["source"]:
                    story["title"] = story["title"].removesuffix(" - " + story["source"])
                story["source"] = story["source"] or source
                stories.append(story)
                found += 1
                if found >= 8:
                    break
            if found:
                sources.append(source)
        except (
            requests.RequestException,
            ET.ParseError,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
        ):
            continue
    stories = sorted(stories, key=lambda x: x["at"], reverse=True)
    return stories[:12]


def pair_headlines(symbol, stories, now):
    aliases = [re.escape(symbol)]
    if len(symbol) == 6:
        aliases.append(re.escape(symbol[:3]) + r"\s*/\s*" + re.escape(symbol[3:]))
    if symbol == "XAUUSD":
        aliases.append("gold")
    if symbol == "XAGUSD":
        aliases.append("silver")
    pattern = re.compile(r"\b(?:" + "|".join(aliases) + r")\b", re.IGNORECASE)
    return [h for h in stories if 0 <= now - h["at"] < 86400 and pattern.search(h["title"])]


def exness_public():
    """Public search results only. Require an Exness publisher and a Google article link."""
    response = requests.get(
        "https://news.google.com/rss/search",
        params={"q": "site:exness.com when:1d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
        timeout=(4, 7),
    )
    response.raise_for_status()
    root = ET.fromstring(response.content)
    for item in list(root.findall(".//item")):
        source = item.find("source")
        origin = urlsplit(source.get("url", "") if source is not None else "")
        if origin.scheme != "https" or not (
            origin.hostname == "exness.com" or (origin.hostname or "").endswith(".exness.com")
        ):
            item.clear()
    return [
        dict(h, source="Exness")
        for h in rss_items(root, int(time.time()), 86400)
        if h["url"].startswith("https://news.google.com/rss/articles/")
    ][:30]


def chart(get, symbol, frame):
    minutes = PERIODS[frame]
    data = get(symbol + "/ohlc", interval="4h" if frame == "H4" else "1d", limit=125)
    rows = closed_bars(data, symbol, minutes, int(time.time()))
    return {"end": rows[-1][0] + minutes * 60, "candles": rows}


class Research:
    """A separate, bounded pool keeps optional downloads off the trading path."""

    def __init__(self, get):
        self.get = get
        self.pool = ThreadPoolExecutor(2, thread_name_prefix="research")
        self.jobs = {}
        self.due = {}
        self.charts = {}
        self.headlines = {}

    def schedule(self, symbols, now):
        if "Exness" not in self.jobs and now >= self.due.get("Exness", 0):
            self.jobs["Exness"] = self.pool.submit(exness_public)
            self.due["Exness"] = now + 900
        for topic in TOPICS:
            if topic not in self.jobs and now >= self.due.get(topic, 0):
                self.jobs[topic] = self.pool.submit(news, topic)
                self.due[topic] = now + 900
        for symbol in symbols:
            for frame, minutes in PERIODS.items():
                key = (symbol, frame)
                if key not in self.jobs and now >= self.due.get(key, 0):
                    self.jobs[key] = self.pool.submit(chart, self.get, symbol, frame)
                    step = minutes * 60
                    self.due[key] = (now // step + 1) * step + 10

    def collect(self, now):
        for key, job in list(self.jobs.items()):
            if not job.done():
                continue
            del self.jobs[key]
            try:
                result = job.result()
                if isinstance(key, str):
                    payload = result if isinstance(result, dict) else {"items": result}
                    self.headlines[key] = {
                        "at": now,
                        "items": payload.get("items", []),
                        "sources": payload.get("sources", []),
                    }
                else:
                    symbol, frame = key
                    self.charts.setdefault(symbol, {})[frame] = result
            except (
                requests.RequestException,
                ET.ParseError,
                ValueError,
                KeyError,
                TypeError,
                OverflowError,
            ):
                self.due[key] = now + 300
        return {"charts": self.charts, "news": self.headlines}

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
