"""Validate a portable checkpoint or explicitly publish a data-only update."""

import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REMOTE = "https://github.com/oomutooro/FourFinger-Portable.git"
EAT = timezone(timedelta(hours=3))
DATA = [
    "trial/" + name
    for name in (
        "state.json",
        "markets.json",
        "snapshot.js",
        "markets.js",
        "forward-markets.json",
        "forward-crypto.json",
        "learning-markets.json",
        "learning-crypto.json",
        "closed.csv",
        "signals.csv",
    )
]
PRIVATE = re.compile(
    rb"(?i)github_pat_|gh[pousr]_[a-z0-9]{25,}|[0-9]{7,}:[a-z0-9_-]{32,}|"
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    rb'(?:chat_id|token|password|api_key|secret)"\s*:\s*"[^"]+|[a-z]:[\\/]+users[\\/]+'
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def stamp(at):
    return datetime.fromtimestamp(at, EAT).strftime("%Y-%m-%d %H:%M:%S")


def validate(files):
    for name, raw in files.items():
        if PRIVATE.search(raw):
            raise ValueError(f"Possible private data in {name}. Inspect it locally.")

    def read(name):
        data = files["trial/" + name]
        if name.endswith(".js"):
            data = data.split(b"=", 1)[-1].strip().rstrip(b";")
        return json.loads(data)

    accounts = read("state.json"), read("markets.json")
    if accounts[0]["end"] != accounts[1]["end"]:
        raise ValueError("Different deadlines")
    for source, name, account in zip(
        ("crypto", "markets"), ("snapshot.js", "markets.js"), accounts
    ):
        dashboard = read(name)
        primary = dashboard if source == "crypto" else dashboard["book"]
        if any(primary[k] != account[k] for k in ("start", "end", "at", "done")):
            raise ValueError(f"{source} dashboard is between updates")
        for prefix, key in (("forward", "parallel"), ("learning", "learning")):
            study = read(f"{prefix}-{source}.json")
            if any(
                study[k] != account[a]
                for k, a in (("trial", "start"), ("end", "end"), ("at", "at"))
            ):
                raise ValueError(f"{prefix}-{source} is out of sync")
            if dashboard[key]["at"] != study["at"]:
                raise ValueError(f"{key} snapshot mismatch")
    for key in ("closed", "signals"):
        count = sum(len(b[key]) for b in accounts[0]["books"].values())
        rows = csv.reader(io.StringIO(files[f"trial/{key}.csv"].decode("utf8")))
        if sum(1 for _ in rows) != count + int(count > 0):
            raise ValueError(f"{key}.csv is between updates")
    return [stamp(a["at"]) for a in accounts]


def capture():
    for attempt in range(5):
        try:
            files = {name: (ROOT / name).read_bytes() for name in DATA}
            for p in (ROOT / "trial/reports/daily").glob("*.md"):
                if re.fullmatch(r"\d{4}-\d\d-\d\d-(Crypto|Markets)\.md", p.name):
                    files[p.relative_to(ROOT).as_posix()] = p.read_bytes()
            return files, validate(files)
        except (KeyError, OSError, ValueError):
            if attempt == 4:
                raise
            time.sleep(2)
    raise RuntimeError("No complete checkpoint")


def publish(files, times):
    if git("branch", "--show-current").strip() != b"main":
        raise ValueError("Switch to the public main branch first.")
    if git("remote", "get-url", "--push", "--all", "origin").decode().strip() != REMOTE:
        raise ValueError("Unexpected GitHub destination.")
    if git("diff", "--cached", "--name-only"):
        raise ValueError("Other changes are staged. Review them before publishing.")
    if git("log", "--format=%H", "HEAD", "--", "trial/telegram.key").strip():
        raise ValueError(
            "This history contains a local pairing file. Do not publish it."
        )
    # Stage the exact bytes that passed validation, even if a new scan finishes now.
    for name, data in files.items():
        blob = (
            subprocess.check_output(
                ["git", "hash-object", "-w", "--stdin"], input=data, cwd=ROOT
            )
            .decode()
            .strip()
        )
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
    changed = set(git("diff", "--cached", "--name-only").decode().splitlines())
    if not changed.issubset(files):
        raise ValueError("Unexpected staged files. No commit made.")
    if changed:
        git("commit", "-m", f"Refresh paper checkpoint through {min(times)} EAT")
    subprocess.run(["git", "push", "origin", "main:main"], cwd=ROOT, check=True)
    print("Published", git("rev-parse", "--short", "HEAD").decode().strip())


if __name__ == "__main__":
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--publish", action="store_true", help="Commit and push PUBLIC paper data"
    )
    args = parser.parse_args()
    try:
        snapshot, cutoffs = capture()
        print(f"Validated EAT checkpoints. Crypto {cutoffs[0]} / Markets {cutoffs[1]}")
        if args.publish:
            publish(snapshot, cutoffs)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print("Checkpoint operation failed.", exc, file=sys.stderr)
        sys.exit(1)
