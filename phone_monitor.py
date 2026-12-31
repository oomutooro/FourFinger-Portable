"""Read-only paper monitor. Only the numeric summary can reach the public data branch."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REMOTE = "https://github.com/oomutooro/FourFinger-Portable.git"
BRANCH = "monitor-data"
FRAMES = ("M1", "M5", "M15", "M30", "H1")
GRACE = 15 * 60  # Allow delivery of the worker's final close after the deadline.


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid count or timestamp")
    return value


def flag(value):
    if type(value) is not bool:
        raise ValueError("Invalid status")
    return value


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Invalid amount")
    return value


def result(exits):
    gains = [number(p["pnl"]) for p in exits]
    return {
        "closed": len(gains),
        "wins": sum(p > 0 for p in gains),
        "net": round(math.fsum(gains), 4),
    }


def book_summary(book):
    closed = sorted(book["closed"], key=lambda p: count(p["exit_time"]))
    # A curve of realised net, indexed by exit, including the initial zero.
    curve = [0.0]
    total = 0.0
    for p in closed:
        total += number(p["pnl"])
        curve.append(round(total, 4))
    opened = list(book["pos"].values())
    shorts = sum(p.get("side", 1) == -1 for p in opened)
    return {
        **result(closed),
        "equity": round(number(book["nav"]), 4),
        "buys": len(opened) - shorts,
        "sells": shorts,
        "paused": flag(book["pause"]),
        "halted": flag(book["halt"]),
        "curve": curve,
    }


def summary(markets, crypto):
    if markets["end"] != crypto["end"] or set(crypto["books"]) != set(FRAMES):
        raise ValueError("Mismatched trial or accounts")
    scan = markets["scans"][-1]
    gold = [p for p in markets["closed"] if p["symbol"] == "XAUUSD"]
    ema = markets.get("goldEMA", {})
    return {
        "version": 1,
        "end": count(crypto["end"]),
        "markets": {
            "at": count(markets["at"]),
            "done": flag(markets["done"]),
            "fresh": count(scan["fresh"]),
            "total": count(scan["total"]),
            "checks": count(markets["checks"]),
            "book": book_summary(markets),
            "gold": {
                **result(gold),
                "long": result([p for p in gold if p.get("side", 1) == 1]),
                "short": result([p for p in gold if p.get("side", 1) == -1]),
                "open": "XAUUSD" in markets["pos"],
                "signals": count(ema.get("signals", 0)),
                "blocks": sum(count(n) for n in ema.get("blocks", {}).values()),
            },
        },
        "crypto": {
            "at": count(crypto["at"]),
            "done": flag(crypto["done"]),
            "fresh": count(crypto["feeds"]),
            "total": 50,
            "books": {f: book_summary(crypto["books"][f]) for f in FRAMES},
        },
    }


def read_summary():
    # The dashboard export already applies the worker's historical short-fee corrections.
    # Parse it as JSON. Never execute scripts or copy messages, news, trade rows or keys.
    trial = ROOT / "trial"
    crypto = (trial / "snapshot.js").read_text("utf8")
    if not crypto.startswith("window.trial="):
        raise ValueError("Unexpected crypto export")
    return summary(
        json.loads((trial / "markets.json").read_bytes()),
        json.loads(crypto.split("=", 1)[1].strip().rstrip(";")),
    )


def git(*args, data=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    return subprocess.check_output(
        ["git", "-c", "credential.interactive=false", *args],
        cwd=ROOT, input=data, timeout=35, env=env, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).decode("utf8").strip()


def publish(report, sync=False):
    if git("remote", "get-url", "--push", "--all", "origin") != REMOTE:
        raise ValueError("Unexpected publisher destination")
    if git("remote", "get-url", "--all", "origin") != REMOTE:
        raise ValueError("Unexpected data source")
    # Use an isolated, single-file tree. Never stage local changes or switch branches.
    ref = f"refs/heads/{BRANCH}"
    track = f"refs/remotes/origin/{BRANCH}"
    # A successful push updates the tracking ref. Normally this is a single network
    # round trip. Refresh after a failure, including a lost push acknowledgement.
    known = git("branch", "--remotes", "--list", "origin/" + BRANCH)
    if sync or not known:
        known = git("ls-remote", "--heads", "origin", ref)
        if known:
            git("fetch", "--no-tags", "--no-write-fetch-head", "origin", f"{ref}:{track}")
    parent = []
    if known:
        previous = git("rev-parse", track)
        old = json.loads(git("show", f"{previous}:summary.json"))
        if old["end"] != report["end"] or any(
            old[key]["at"] > report[key]["at"] or old[key]["done"] and not report[key]["done"]
            for key in ("markets", "crypto")
        ):
            raise ValueError("Refusing to replace a newer or different trial")
        if old == report:
            return "Unchanged"
        parent = ["-p", previous]
    payload = json.dumps(report, allow_nan=False, separators=(",", ":")).encode()
    blob = git("hash-object", "-w", "--stdin", data=payload)
    tree = git("mktree", data=f"100644 blob {blob}\tsummary.json\n".encode())
    commit = git(
        "-c", "user.name=Four Finger Monitor",
        "-c", "user.email=59354552+oomutooro@users.noreply.github.com",
        "commit-tree", tree, *parent, "-m", "Update paper account summary",
    )
    git("push", "--no-follow-tags", "origin", f"{commit}:{ref}")
    return commit[:10]


def update(until):
    # Keep the latest result locally, with no Git output, addresses, trade rows or keys.
    log = ROOT / "phone-monitor.log"
    for attempt, delay in enumerate((0, 8, 20), start=1):
        if delay:
            time.sleep(delay)
        try:
            report = read_summary()
            if until != report["end"] or time.time() > until + GRACE:
                raise ValueError("Missing, different or expired trial deadline")
            status = publish(report, sync=attempt > 1)
        except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError) as exc:
            reason = type(exc).__name__
            if isinstance(exc, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
                reason += " " + str(exc.cmd[3])
            log.write_text(f"{time.ctime()} attempt {attempt}: {reason}\n", encoding="utf8")
            if attempt == 3 or isinstance(exc, ValueError):
                raise
        else:
            log.write_text(f"{time.ctime()} attempt {attempt}: {status}\n", encoding="utf8")
            return status
    raise RuntimeError("No update attempted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--until", type=int, help="Pin scheduled runs to this trial's end")
    args = parser.parse_args()
    if not args.publish:
        print(json.dumps(read_summary(), allow_nan=False, separators=(",", ":")))
        return 0
    status = update(args.until)
    if sys.stdout:
        print("Paper summary:", status)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError) as exc:
        # The scheduled task records the exit code. Never log credentials or Git output.
        if sys.stderr:
            print("Mobile update failed:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
