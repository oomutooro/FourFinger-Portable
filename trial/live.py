"""Paper worker for crypto and the independent global markets portfolio."""

import csv
import html
import json
import msvcrt
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import discipline
import pandas as pd
import requests
import sizing
import trade_plan
from conditions import condition
from diagnostics import worker_log
from entry_costs import CRYPTO_FEE, CRYPTO_SLIP, VERSION, crypto_check
from evidence import FROZEN, MINIMUM, evidence_multiplier
from headlines import rss_items
from rules import exits, names, reasons, signals

T = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60}
coins = ["BTC", "ETH", "SOL", "XRP", "BNB", "ADA", "DOGE", "LINK", "AVAX", "LTC"]
fee = CRYPTO_FEE
slip = CRYPTO_SLIP
logger = worker_log("errors.log")
markets_logger = worker_log("markets-errors.log")


def get(url, **params):
    r = requests.get(url, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=7)
    r.raise_for_status()
    return r


def quote(key):
    s, f = key
    try:
        a = get(
            "https://api.binance.com/api/v3/klines",
            symbol=s + "USDT",
            interval="1h" if f == "H1" else f[1:] + "m",
            limit=450,
        ).json()
        d = pd.DataFrame(
            [x[:6] for x in a], columns=pd.Index(["ts", "open", "high", "low", "close", "volume"])
        ).astype(float)
        step = T[f] * 60
        d.ts = d.ts / 1000
        if not 0 <= time.time() - d.ts.iloc[-1] < step or not d.ts.diff().iloc[1:].eq(step).all():
            return
        b = signals(d, True).iloc[-1]
        bull = d.close.iloc[-2] > d.close.ewm(span=200, adjust=False).mean().iloc[-2]
        return d, b, bool(bull)
    except (requests.RequestException, ValueError, TypeError, IndexError, KeyError, OverflowError):
        return


def news(now):
    cache = Path("calendar.xml")
    if not cache.exists() or now - cache.stat().st_mtime > 14400:
        try:
            data = get("https://nfs.faireconomy.media/ff_calendar_thisweek.xml").content
            assert ET.fromstring(data).findall("event")
            cache.write_bytes(data)
        except Exception:
            if not cache.exists() or now - cache.stat().st_mtime > 28800:
                raise
    import datetime as dt

    events = []
    dates = []
    for x in ET.fromstring(cache.read_bytes()).findall("event"):
        date = x.findtext("date")
        if not date:
            raise ValueError("Calendar date missing")
        dates.append(dt.datetime.strptime(date, "%m-%d-%Y").replace(tzinfo=dt.UTC).timestamp())
        if x.findtext("impact") == "High" and x.findtext("country") == "USD":
            hour = x.findtext("time")
            if not hour:
                raise ValueError("Event time missing")
            ts = (
                dt.datetime.strptime(date + hour, "%m-%d-%Y%I:%M%p")
                .replace(tzinfo=dt.UTC)
                .timestamp()
            )
            events.append((ts, x.findtext("title") or "USD event"))
    if not any((now + 345600) // 604800 == (x + 345600) // 604800 for x in dates):
        raise ValueError("calendar rollover")
    feeds = [
        (
            "Google Markets",
            "https://news.google.com/rss/search",
            {
                "q": "bitcoin OR crypto OR gold OR oil OR dollar when:1d",
                "hl": "en-US",
                "gl": "US",
                "ceid": "US:en",
            },
        ),
        ("Reuters", "https://feeds.reuters.com/reuters/worldNews", {}),
        ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews", {}),
        ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", {}),
        ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", {}),
        ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", {}),
        ("Cointelegraph", "https://cointelegraph.com/rss", {}),
    ]
    headlines = []
    seen = set()
    sources = []
    for source, url, params in feeds:
        try:
            rss = ET.fromstring(get(url, **params).content)
            found = 0
            for item in rss_items(rss, now, 86400):
                title = item["title"]
                if title in seen:
                    continue
                seen.add(title)
                headlines.append(title)
                found += 1
                if found >= 12:
                    break
            if found:
                sources.append(source)
        except (requests.RequestException, ET.ParseError, ValueError, TypeError, KeyError):
            continue
    if not headlines:
        raise ValueError("RSS")

    def score(h):
        w = set(re.findall("[a-z]+", h.lower()))
        return int(
            bool(
                w.intersection(
                    [
                        "rally",
                        "gains",
                        "rises",
                        "jumps",
                        "approval",
                        "recovery",
                        "surge",
                        "climbs",
                        "bullish",
                        "rebounds",
                        "record",
                    ]
                )
            )
        ) - int(
            bool(
                w.intersection(
                    [
                        "hack",
                        "exploit",
                        "crash",
                        "falls",
                        "drops",
                        "plunges",
                        "liquidation",
                        "fraud",
                        "ban",
                        "bearish",
                        "lawsuit",
                        "losses",
                        "selloff",
                    ]
                )
            )
        )

    scores = list(map(score, headlines))
    return {
        "at": now,
        "events": events,
        "headlines": headlines[:4],
        "n": len(scores),
        "score": round(sum(scores) / max(1, sum(map(abs, scores))), 2),
        "sources": sources,
        "retained": headlines[:35],
    }


def notify(msg):
    if not Path("telegram.key").exists():
        return "Not paired"
    try:
        secret = (
            subprocess.check_output(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "(New-Object System.Net.NetworkCredential('',(Get-Content telegram.key | ConvertTo-SecureString))).Password",
                ],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            .decode()
            .strip()
        )
        token, chat = secret.split("|")
        r = requests.post(
            "https://api.telegram.org/bot" + token + "/sendMessage",
            json={
                "chat_id": chat,
                "text": msg[:3900],
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=8,
        )
        return "Delivered" if r.ok else "Delivery failed"
    except (requests.RequestException, subprocess.SubprocessError, OSError, ValueError):
        return "Delivery failed"


def save(file, text):
    p = Path(file + ".tmp")
    p.write_text(text, encoding="utf8")
    p.replace(file)


def short_pnl(position, fill):
    return position["qty"] * (position["entry"] * (1 - fee) - fill * (1 + fee))


def exit_net(p, price):
    if p.get("side", 1) < 0:
        return short_pnl(p, price * (1 + slip))
    return p["qty"] * price * (1 - slip) * (1 - fee) - p["cost"]


def reported_trade(trade):
    """Leave old fills and recorded P&L intact. Correct one-sided fees in derived reports."""
    if trade.get("side") != -1 or "entry_fee" in trade:
        return trade
    return {
        **trade,
        "recorded_pnl": trade["pnl"],
        "entry_fee": trade["qty"] * trade["entry"] * fee,
        "pnl": short_pnl(trade, trade["exit"]),
    }


def equity(a):
    return (
        10000
        + sum(reported_trade(x)["pnl"] for x in a["closed"])
        + sum(
            short_pnl(x, x["mark"] * (1 + slip))
            if x.get("side") == -1
            else x["qty"] * x["mark"] * (1 - fee) * (1 - slip) - x["cost"]
            for x in a["pos"].values()
        )
    )


def gate(a, t):
    nav = equity(a)
    if a["day"] != t // 86400:
        a.update(day=t // 86400, base=a["curve"][-1][1] if a["curve"] else 10000, pause=False)
    a["peak"] = max(a["peak"], nav)
    a["halt"] |= nav <= a["peak"] * 0.90
    a["pause"] |= nav <= a["base"] * 0.97
    return a["halt"] or a["pause"]


def cycle(st, quotes, t, finish, scans=None):
    messages = []
    n = st.get("news", {})
    veto = (
        "News unavailable"
        if t - n.get("at", 0) > 1200
        else "Negative sentiment"
        if n["score"] <= -0.6
        else next((title for ts, title in n["events"] if abs(ts - t) <= 3600), "")
    )
    st.update(
        at=t,
        veto=veto,
        feeds=sum(bool(x) for x in quotes.values()),
        done=finish,
        frozen=list(FROZEN),
        evidence_minimum=MINIMUM.copy(),
        entry_screen=VERSION,
    )
    for f, a in st["books"].items():
        pos = a["pos"]
        protected = st.get("policy") == discipline.VERSION
        fresh = {}
        if scans is not None:
            scans[f] = {}
        for s in coins:
            q = quotes.get((s, f))
            m = quotes.get((s, "M1"))
            if not q or not m:
                continue
            d, b, _ = q
            if d.ts.iloc[-1] != t // (T[f] * 60) * T[f] * 60:
                continue
            md = m[0]
            # A slow quote batch may cross a minute boundary. Never open or
            # mark a higher-timeframe trade against the previous minute.
            if md.ts.iloc[-1] != t // 60 * 60:
                continue
            price = float(md.close.iloc[-1])
            fresh[s] = (b, price, md)
            if s in pos:
                pos[s]["mark"] = price
        risk = gate(a, t)
        blocked = set()
        for s, x in list(pos.items()):
            if s not in fresh and not finish:
                continue
            why = "End at last mark" if finish else ""
            price = x["mark"]
            if s in fresh:
                b, price, md = fresh[s]
                side = x.get("side", 1)
                hit_price = md[
                    (md.ts > x["entry_time"])
                    & (md.high >= x["stop"] if side < 0 else md.low <= x["stop"])
                ]
                if (
                    len(hit_price)
                    or (side > 0 and price <= x["stop"])
                    or (side < 0 and price >= x["stop"])
                ):
                    why = "Stop"
                    if side > 0:
                        price = min(
                            price,
                            x["stop"],
                            float(hit_price.open.iloc[0]) if len(hit_price) else price,
                        )
                    else:
                        price = max(
                            price,
                            x["stop"],
                            float(hit_price.open.iloc[0]) if len(hit_price) else price,
                        )
                elif risk or x.get("pending"):
                    why = "Risk"
                elif not finish and discipline.giveback(x, exit_net(x, price)):
                    why = "Profit retracement"
                elif (side > 0 and b["sell" + str(x["i"])]) or (
                    side < 0 and b["short_sell" + str(x["i"])]
                ):
                    why = (
                        exits if side > 0 else ["above EMA50", "mid-band or RSI 30", "10 bar high"]
                    )[x["i"]]
            if why:
                side = x.get("side", 1)
                if side > 0:
                    fill = price * (1 - slip)
                    pnl = x["qty"] * fill * (1 - fee) - x["cost"]
                else:
                    fill = price * (1 + slip)
                    pnl = short_pnl(x, fill)
                a["closed"].append(
                    dict(
                        **x,
                        exit_time=t,
                        exit=fill,
                        pnl=pnl,
                        exit_reason=why,
                        entry_fee=x["qty"] * x["entry"] * fee,
                    )
                )
                del pos[s]
                blocked.add(s)
                messages.append(f"{f} EXIT {s} {why} {pnl:+.2f}")
        if gate(a, t):
            for x in pos.values():
                x["pending"] = True
        btc = quotes.get(("BTC", f))
        for s, (b, price, md) in fresh.items():
            bar = t // (60 * T[f])
            if scans is not None:
                scans[f][s] = a["seen"].get(s) != bar
            if a["seen"].get(s) == bar:
                continue
            a["seen"][s] = bar
            for i in range(3):
                directions = (
                    (1, b["buy" + str(i)], "BUY"),
                    (-1, b["short_buy" + str(i)], "SELL"),
                )
                for side, triggered, action in directions:
                    if not triggered:
                        continue
                    nav = equity(a)
                    atr = float(b.atr)
                    entry = price * (1 + slip if side > 0 else 1 - slip)
                    stop = entry - side * 2 * atr
                    market_condition = condition(quotes[s, f][0].close.iloc[-22:-1].tolist())
                    costs = crypto_check(
                        price,
                        float(quotes[s, f][0].close.iloc[-2]),
                        atr,
                        short=side < 0,
                    )
                    allocation, evidence = (
                        evidence_multiplier(st, s, f, names[i], market_condition)
                        if side > 0
                        else (1.0, "No short history")
                    )
                    size = entry_size(nav, entry, stop, allocation, side)
                    plan = None
                    proposal = None
                    if finish:
                        reason = "Finished"
                    elif f in FROZEN:
                        reason = f"{f} frozen"
                    elif a["pause"] or a["halt"]:
                        reason = "Risk"
                    elif "BTC" not in fresh:
                        reason = "BTC filter"
                    elif (side > 0 and not btc[2]) or (side < 0 and btc[2]):
                        reason = "BTC trend disagrees"
                    elif s in pos or s in blocked:
                        reason = "Occupied"
                    elif t % (60 * T[f]) > 45:
                        reason = "Late"
                    elif allocation == 0:
                        reason = "Negative evidence"
                    elif not costs["passed"]:
                        reason = costs["reason"]
                    elif not size > 0:
                        reason = "Stop invalid"
                    elif not protected and sum(
                        x["qty"] * x["mark"] for x in pos.values()
                    ) + size > nav * 0.05:
                        reason = "Cap"
                    elif side > 0 and not 0 < stop < price or side < 0 and not 0 < entry < stop:
                        reason = "Stop invalid"
                    elif protected and (
                        block := discipline.crypto_gate(st, quotes, f, s, names[i], side, t, atr)
                    ):
                        reason = discipline.blocked(st, block)
                    elif protected:
                        proposal, reason = sizing.propose(
                            a, nav, (reported_trade(p) for p in a["closed"]),
                            t, s, names[i], side, entry, stop, size, allocation=allocation,
                        )
                        if proposal is not None:
                            size = proposal["size"]
                            plan = trade_plan.calculate(
                                discipline.crypto_rows(quotes, s, f), price, price, atr,
                                side, "Crypto", qty=proposal["qty"],
                            )
                            reason = trade_plan.screen(st, plan, s, f, names[i], side) or "Enter"
                    else:
                        reason = "Enter"
                    a["signals"].append([t, s, names[i], reason, side])
                    if reason != "Enter":
                        continue
                    pos[s] = {
                        "symbol": s,
                        "agent": names[i],
                        "i": i,
                        "side": side,
                        "entry_time": t,
                        "entry": entry,
                        "qty": proposal["qty"] if proposal else size / entry,
                        "cost": size * (1 + fee),
                        "stop": stop,
                        "mark": price,
                        "reason": (
                            reasons
                            if side > 0
                            else [
                                "close < EMA50 < EMA200",
                                "RSI falls below 70 after upper band breach",
                                "20 bar low and 1.5x volume",
                            ]
                        )[i],
                        "condition": market_condition,
                        "cost_screen": VERSION,
                        "entry_check": costs,
                        "allocation": allocation,
                        "evidence": evidence,
                    }
                    if plan is not None:
                        pos[s].update(
                            policy=discipline.VERSION, initialRisk=-exit_net(pos[s], stop),
                            plan=plan, sizing=proposal,
                        )
                    messages.append(f"{f} {action} {s} {names[i]} @ {entry:.6g} stop {stop:.6g}")
        nav = equity(a)
        if protected:
            a["sizing"] = sizing.usage(pos, nav, a["peak"], a["base"])
        a["curve"].append([t, round(nav, 4)])
    return messages


def initial(t) -> dict[str, Any]:
    return {
        "start": t,
        "end": t + 604800,
        "telegram": "Not paired",
        "books": {
            f: {
                "day": -1,
                "base": 10000,
                "peak": 10000,
                "halt": False,
                "pause": False,
                "pos": {},
                "closed": [],
                "curve": [],
                "seen": {},
                "signals": [],
            }
            for f in T
        },
        "news": {"at": 0, "score": 0, "events": []},
        "veto": "",
        "feeds": 0,
        "done": False,
        "attempt": 0,
        "sent": 0,
    }


def usd(value):
    if value > 0:
        return f"+${value:,.2f}"
    if value < 0:
        return f"-${abs(value):,.2f}"
    return "$0.00"


def entry_size(nav, entry, stop, allocation, side=1):
    """Legacy size for baseline comparisons and books without an active entry policy."""
    if allocation <= 0:
        return 0.0
    if side > 0 and not 0 < stop < entry:
        return 0.0
    if side < 0 and not 0 < entry < stop:
        return 0.0
    distance = abs(entry - stop)
    allowed = min(nav * 0.01, nav * 0.001 * entry / (distance + entry * (2 * fee + slip)))
    return allowed * min(1.0, allocation)


def telegram_time(at):
    return datetime.fromtimestamp(at, UTC).strftime("%H:%M UTC")


def telegram_activity(message):
    buy = re.fullmatch(r"(\S+) BUY (\S+) (.+?) @ (\S+) stop (\S+)", message)
    if buy:
        frame, symbol, strategy, entry, stop = buy.groups()
        return (
            f"🟢 <b>{html.escape(frame)} BUY · {html.escape(symbol)}</b>\n"
            f"<code>{html.escape(strategy)}</code>\n"
            f"Entry <b>{html.escape(entry)}</b>   ·   Stop <b>{html.escape(stop)}</b>"
        )
    sell = re.fullmatch(r"(\S+) SELL (\S+) (.+?) @ (\S+) stop (\S+)", message)
    if sell:
        frame, symbol, strategy, entry, stop = sell.groups()
        return (
            f"🔻 <b>{html.escape(frame)} SELL · {html.escape(symbol)}</b>\n"
            f"<code>{html.escape(strategy)}</code>\n"
            f"Entry <b>{html.escape(entry)}</b>   ·   Stop <b>{html.escape(stop)}</b>"
        )

    exit_match = re.fullmatch(r"(\S+) EXIT (\S+) (.+?) ([+-]?\S+)", message)
    if exit_match:
        frame, symbol, reason, pnl = exit_match.groups()
        try:
            pnl_text = usd(float(pnl))
        except ValueError:
            pnl_text = html.escape(pnl)
        return (
            f"🔴 <b>{html.escape(frame)} EXIT · {html.escape(symbol)}</b>\n"
            f"<code>{html.escape(reason)}</code>   ·   <b>{pnl_text}</b>"
        )
    return html.escape(message)


def telegram_message(st, messages, at, finish=False):
    final = finish or st.get("done")
    status = "FINAL REPORT" if final else "PAPER TRADING"
    status_icon = "🔴" if final else "🟢"
    frames = list(st["books"].items())
    pnl_rows = []
    for start in range(0, len(frames), 3):
        cells = [
            f"<b>{html.escape(frame)}</b> {usd(equity(account) - 10000)}"
            for frame, account in frames[start : start + 3]
        ]
        pnl_rows.append("   ·   ".join(cells))
    veto = st.get("veto", "")
    market_state = (
        html.escape(veto[:160]) + " · advisory for primary accounts" if veto else "News gate clear"
    )
    news = st.get("news", {})
    news_line = (
        f"📰 News {news.get('n', 0)} items · score {news.get('score', 0):+.2f}"
        if isinstance(news.get("score"), (int, float))
        else "📰 News data unavailable"
    )
    source_names = news.get("sources", [])
    if source_names:
        news_line += " · " + ", ".join(html.escape(source) for source in source_names[:5])
    open_evidence = [
        position.get("evidence")
        for account in st["books"].values()
        for position in account["pos"].values()
        if position.get("evidence")
    ]
    positive = open_evidence.count("Evidence-positive")
    negative = sum(
        1
        for account in st["books"].values()
        for signal in reversed(account["signals"])
        if signal[0] == at and signal[3] == "Negative evidence"
    )
    latest_blocks = {}
    cutoff = at - 75
    for frame, account in frames:
        if frame in FROZEN:
            continue
        reasons = [
            signal[3]
            for signal in reversed(account["signals"])
            if signal[0] >= cutoff and signal[3] not in ("Enter",)
        ]
        if reasons:
            latest = reasons[0]
            latest_blocks[frame] = latest[:100]
    allocation_status = (
        f"{positive} evidence-positive open" + (f" · {negative} blocked" if negative else "")
        if positive or negative
        else "Waiting for sufficient forward + historical evidence"
    )
    block_status = (
        " · ".join(f"{frame}: {html.escape(reason)}" for frame, reason in latest_blocks.items())
        if latest_blocks
        else "Waiting for a valid setup"
    )
    lines = [
        "━━━━━━━━━━━━━━",
        "<b>FOUR FINGER V2</b>",
        f"{status_icon} {status}   ·   {telegram_time(at)}",
        "━━━━━━━━━━━━━━",
        "",
        "📊 <b>ACCOUNT P&amp;L</b>",
        *pnl_rows,
        "",
        f"📡 <b>{st.get('feeds', 0)}/50 FEEDS</b>",
        f"{market_state}",
        news_line,
        (
            "New entries frozen · " + ", ".join(FROZEN)
            if FROZEN
            else "All crypto timeframes active · M1 unlocked"
        ),
        f"🧪 <code>{html.escape(allocation_status)}</code>",
        f"🚦 <code>{block_status}</code>",
    ]
    lines.extend(["━━━━━━━━━━━━━━", "⚡ <b>ACTIVITY</b>"])
    if not messages:
        lines.append("No trades or exits in this scan")
    for i, message in enumerate(messages):
        item = telegram_activity(message)
        if len("\n".join(lines)) + len(item) > 3820:
            lines.append(f"{len(messages) - i} further events in the dashboard")
            break
        lines.extend([item, ""])
    return "\n".join(lines)


def publish(st, quotes=None, scans=None):
    save("state.json", json.dumps(st, allow_nan=False))
    view = {**st, "books": {}}
    for f, a in st["books"].items():
        view["books"][f] = dict(
            **{
                **a,
                "closed": [reported_trade(t) for t in a["closed"]],
                "signals": a["signals"][-100:],
                "curve": a["curve"][:: max(1, len(a["curve"]) // 600)] + a["curve"][-1:],
            },
            nav=equity(a),
        )
    if scans is not None:
        # A display failure must never interrupt the paper accounts or the CSV exports.
        try:
            from monitor import describe

            view["monitor"] = describe(quotes, scans, coins, T, fee, slip)
        except Exception:
            logger.exception("Could not build the crypto monitor snapshot")
            view.pop("monitor", None)
            view["monitor_error"] = "Market details unavailable"
    try:
        from forward import attach

        attach(view, Path("forward-crypto.json"), crypto=True)
    except Exception:
        logger.exception("Parallel crypto study unavailable")
        view["parallel_error"] = True
    try:
        snapshot = json.dumps(view, allow_nan=False, separators=(",", ":"))
    except (ValueError, TypeError):
        logger.exception("Invalid crypto monitor snapshot")
        view.pop("monitor", None)
        view.pop("parallel", None)
        view["monitor_error"] = "Market details unavailable"
        snapshot = json.dumps(view, allow_nan=False)
    save("snapshot.js", "window.trial=" + snapshot)
    # The first trades in an existing trial can predate the condition field.
    columns = [
        "symbol",
        "agent",
        "i",
        "entry_time",
        "entry",
        "qty",
        "cost",
        "stop",
        "mark",
        "reason",
        "exit_time",
        "exit",
        "pnl",
        "exit_reason",
        "condition",
        "allocation",
        "evidence",
        "cost_screen",
        "side",
        "entry_fee",
        "recorded_pnl",
    ]
    for name in ["closed", "signals"]:
        with open(name + ".csv", "w", newline="") as file:
            w = csv.writer(file)
            header = False
            for f, a in st["books"].items():
                for row in a[name]:
                    if not header:
                        w.writerow(
                            ["frame"]
                            + (
                                columns
                                if name == "closed"
                                else ["epoch_utc", "symbol", "agent", "decision", "side"]
                            )
                        )
                        header = True
                    if name == "closed":
                        trade = reported_trade(row)
                        w.writerow([f] + [trade.get(k, 1 if k == "side" else "") for k in columns])
                    else:
                        w.writerow([f] + (row if len(row) == 5 else [*row, 1]))


def main():
    os.chdir(Path(__file__).resolve().parent)
    with open("lock", "a+") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        run_workers()


def run_workers():
    markets = None
    try:
        st = json.loads(Path("state.json").read_text())
        if not st.get("done"):
            import world

            markets = world.start(st["end"])
    except Exception:
        markets_logger.exception("Markets worker could not start")
    crypto_loop()
    if markets:
        finished, thread = markets
        finished.set()
        thread.join()


def crypto_loop():
    while True:
        try:
            st = json.loads(Path("state.json").read_text())
            if st.get("done"):
                break
            now = int(time.time())
            if now >= st["end"]:
                cycle(st, {}, now, True)
                publish(st)
                break
            if now - st.get("news", {}).get("at", 0) >= 600:
                try:
                    st["news"] = news(now)
                    st["news_error"] = ""
                except (
                    OSError,
                    requests.RequestException,
                    ValueError,
                    ET.ParseError,
                    AssertionError,
                ) as e:
                    st["news_error"] = type(e).__name__
            keys = [(s, f) for f in T for s in coins]
            with ThreadPoolExecutor(8) as pool:
                q = dict(zip(keys, pool.map(quote, keys)))
            t = int(time.time())
            end = t >= st["end"] or Path("STOP").exists()
            if t - now > 45:
                q = {}
            scans = {}
            discipline.activate(st, t)
            msgs = cycle(st, q, t, end, scans)
            if (
                msgs
                or end
                or t - st.get("sent", 0) >= 3600
                or (st["telegram"] == "Not paired" and Path("telegram.key").exists())
            ) and (end or t - st.get("attempt", 0) > 45):
                st["attempt"] = t
                st["telegram"] = notify(telegram_message(st, msgs, t, end))
                if st["telegram"] == "Delivered":
                    st["sent"] = t
            publish(st, q, scans)
            if end:
                break
            time.sleep(max(2, min(st["end"] - time.time(), 63 - time.time() % 60)))
        except Exception:
            logger.exception("Crypto scan failed")
            time.sleep(25)


if __name__ == "__main__":
    main()
