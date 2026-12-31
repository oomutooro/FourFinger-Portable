"""Adaptive sizing for independent USD paper accounts. No feeds or order access."""

from math import isfinite
from typing import NotRequired, TypedDict

import trade_plan

VERSION = "stake-v1"
PAPER_LEVERAGE = 1  # Only earned tiers can use a 2x paper margin scenario.
GOLD_OZ_PER_LOT = 100
BOOK_RISK = 0.005
CLASS_RISK = 0.0025
BOOK_CAP = 0.25
CLASS_CAP = 0.12
GOLD_RESERVE = 0.01
# Fraction of equity available for margin and for loss at the modeled stop.
TIERS = {
    "Reduced": (0.0025, 0.0000625),
    "Starter": (0.01, 0.00025),
    "Established": (0.05, 0.0005),
    "Expanded": (0.10, 0.001),
}


class Evidence(TypedDict):
    tier: str
    why: str
    scope: str
    samples: int
    days: int
    excludingBestBp: float


class Proposal(Evidence):
    version: str
    nav: float
    leverage: int
    qty: float
    size: float
    margin: float
    stopRisk: float
    riskBudget: float
    reference: float
    binding: str
    brake: float
    lots: NotRequired[float]


class Usage(TypedDict):
    version: str
    gross: float
    margin: float
    free: float
    level: float | None
    risk: float
    riskLimit: float
    classes: dict[str, dict[str, float]]
    drawdown: float
    brake: float
    cap: float
    classCap: float
    leverage: int


def notional(p):
    return p["size"] if "size" in p else p["entry"] * p["qty"]


def scope(symbol, groups):
    if symbol == "XAUUSD":
        return "Gold"
    return groups[symbol] if groups else "Crypto"


def evidence(closed, now, symbol, agent, side, groups=None) -> Evidence:
    """Normalize after-cost outcomes by entry exposure, never by the bet size chosen later."""
    sector = scope(symbol, groups)
    prior = sorted(
        (
            p
            for p in closed
            if p["exit_time"] < now and scope(p["symbol"], groups) == sector
        ),
        key=lambda p: p["exit_time"],
    )
    same = [p for p in prior if p["agent"] == agent and p.get("side", 1) == side]
    screened = [
        p
        for p in same
        if p.get("plan", {}).get("version") == trade_plan.VERSION
        and p["plan"].get("passed")
    ][-30:]
    days = len({p["entry_time"] // 86400 for p in screened})

    def net(p):
        return (p["pnl"] - p.get("plan", {}).get("reserve", 0)) / notional(p)

    returns = [net(p) for p in screened]
    robust = sum(returns) - max(returns, default=0)
    recent = sum(returns[-6:])
    tier, why = "Starter", "Building a sample"
    # Legacy outcomes may reduce risk. Only cost-screened trades can raise it.
    if len(same) >= 6 and sum(map(net, same[-6:])) <= 0:
        tier, why = "Reduced", "Last six strategy returns nonpositive"
    elif len(same) < 6 and len(prior) >= 12 and sum(map(net, prior[-12:])) <= 0:
        tier, why = "Reduced", sector + " last 12 returns nonpositive"
    elif len(returns) >= 12 and days >= 3:
        if robust > 0 and recent > 0:
            tier = "Expanded" if len(returns) == 30 and days >= 5 else "Established"
            why = "Positive after removing best return"
        else:
            tier, why = "Reduced", "Weak recent or outlier-dependent returns"
    return Evidence(
        tier=tier,
        why=why,
        scope=sector,
        samples=len(returns),
        days=days,
        excludingBestBp=robust * 10000,
    )


def usage(positions, nav, peak, base, groups=None) -> Usage:
    """Reserve risk for inherited positions too. Long and short risk never cancel."""
    gross = margin = risk = 0.0
    classes = {}
    for p in positions.values():
        symbol = p["symbol"]
        group = groups[symbol] if groups else "Crypto"
        size = notional(p)
        used = p.get("sizing", {}).get("margin", size)
        exposure = size
        if not groups:
            exposure = max(size, p["qty"] * p["mark"])
        # Earlier entries lack plans. Rebuild from the initial stop without mutating them.
        loss = p.get("plan", {}).get("risk")
        if loss is None and "stop" in p:
            spread = p.get("entry_check", {}).get("spread", 0) * p["entry"] / 10000
            unit = trade_plan.stop_loss(
                p["entry"],
                p["stop"],
                p.get("side", 1),
                group,
                usd_base=symbol.startswith("USD"),
                spread=spread,
            )
            if unit is not None:
                loss = unit * p["qty"]
        if loss is None or not isfinite(loss) or loss <= 0:
            loss = size
        # Equity includes open profits. Reserve their giveback as well as entry-to-stop loss.
        gain = p.get("pnl")
        if gain is None:
            gain = p.get("side", 1) * p["qty"] * (p["mark"] - p["entry"])
        loss += max(0, gain)
        gross += exposure
        margin += used
        risk += loss
        bucket = classes.setdefault(group, {"gross": 0.0, "risk": 0.0})
        bucket["gross"] += exposure
        bucket["risk"] += loss
    dd = max(0, 1 - nav / max(peak, nav)) if nav > 0 else 1.0
    brake = 0.25 if dd >= 0.01 else 0.5 if dd >= 0.005 else 1.0
    limit = max(0, min(nav * BOOK_RISK, nav - base * 0.97, nav - peak * 0.90))
    return Usage(
        version=VERSION,
        gross=gross,
        margin=margin,
        free=nav - margin,
        level=100 * nav / margin if margin > 0 else None,
        risk=risk,
        riskLimit=limit,
        classes=classes,
        drawdown=dd,
        brake=brake,
        cap=BOOK_CAP,
        classCap=CLASS_CAP,
        leverage=PAPER_LEVERAGE,
    )


def propose(
    book,
    nav,
    history,
    now,
    symbol,
    agent,
    side,
    entry,
    stop,
    reference,
    *,
    groups=None,
    spread=0.0,
    allocation=1.0,
) -> tuple[Proposal | None, str]:
    """Return the proposed size and binding constraint, or an explicit block."""
    group = groups[symbol] if groups else "Crypto"
    usd_base = symbol.startswith("USD")
    unit = trade_plan.stop_loss(
        entry, stop, side, group, usd_base=usd_base, spread=spread
    )
    if (
        unit is None
        or PAPER_LEVERAGE not in (1, 2)
        or not all(
            isfinite(x) and x > 0
            for x in (nav, book["peak"], book["base"], allocation, reference)
        )
    ):
        return None, "Invalid sizing inputs"
    status = usage(book["pos"], nav, book["peak"], book["base"], groups)
    proof = evidence(history, now, symbol, agent, side, groups)
    stake, risk = TIERS[proof["tier"]]
    earned = stake > 0.01
    leverage = PAPER_LEVERAGE if earned else 1
    factor = min(allocation, 1) * status["brake"]
    price = 1.0 if usd_base else entry
    bucket = status["classes"].get(group, {"gross": 0, "risk": 0})
    # Keep ordinary setups inside the original exposure caps. Never round up to fit.
    # An earned position can itself exceed the starter pool. Gold may still use
    # the reserved space inside the larger pool, at its own (possibly reduced) size.
    larger_pool = earned or (
        symbol == "XAUUSD"
        and any(
            p.get("sizing", {}).get("tier") in ("Established", "Expanded")
            for p in book["pos"].values()
        )
    )
    book_cap, class_cap = (BOOK_CAP, CLASS_CAP) if larger_pool else (0.05, 0.02)
    limits = {
        "Stake ceiling": nav * stake * factor * leverage,
        "Stop distance": nav * risk * factor * price / unit,
        "Free margin": status["free"] * leverage,
        "Account stop budget": (status["riskLimit"] - status["risk"]) * price / unit,
    }
    if groups:
        limits["Class stop budget"] = (nav * CLASS_RISK - bucket["risk"]) * price / unit
    requested = min(limits["Stake ceiling"], limits["Stop distance"])
    # Preserve a starter slot for gold inside both limits. Existing trades are never resized.
    if groups and symbol != "XAUUSD":
        held = sum(notional(p) for p in book["pos"].values() if p["symbol"] == "XAUUSD")
        reserve = max(0.0, nav * GOLD_RESERVE - held)
        if reserve:
            room = nav * book_cap - status["gross"]
            if group == "Metals":
                room = min(room, nav * class_cap - bucket["gross"])
            if room - reserve < requested:
                if room - reserve < requested / 2:
                    return None, "Gold reserve"
                limits["Gold reserve"] = room - reserve
                requested = room - reserve
    if larger_pool:
        limits["Portfolio cap"] = nav * book_cap - status["gross"]
        if groups:
            limits["Asset class cap"] = nav * class_cap - bucket["gross"]
    else:
        if status["gross"] + requested > nav * book_cap:
            return None, "Portfolio cap"
        if groups and bucket["gross"] + requested > nav * class_cap:
            return None, "Asset class cap"
    if not all(isfinite(v) for v in limits.values()):
        return None, "Invalid sizing inputs"
    binding, amount = min(limits.items(), key=lambda item: item[1])
    if amount <= 0:
        return None, binding
    if amount < 1:
        return None, "Below paper minimum"
    qty = amount / price
    proposal = Proposal(
        **proof,
        version=VERSION,
        nav=nav,
        leverage=leverage,
        qty=qty,
        size=amount,
        margin=amount / leverage,
        stopRisk=unit * qty,
        riskBudget=nav * risk * factor,
        reference=reference,
        binding=binding,
        brake=status["brake"],
    )
    if symbol == "XAUUSD":
        proposal["lots"] = qty / GOLD_OZ_PER_LOT
    return proposal, ""
