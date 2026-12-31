import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

base = Path(__file__).resolve().parent
os.chdir(base)
state = base / "trial/state.json"


def check():
    s = json.loads(state.read_text("utf8"))
    assert set(s["books"]) == {"M1", "M5", "M15", "M30", "H1"} and s["end"] == s["start"] + 604800
    for f, a in s["books"].items():
        assert a["curve"] and isinstance(a["pos"], dict)
        print(f, len(a["closed"]), "closed,", len(a["pos"]), "open, equity", a["curve"][-1][1])
    print(
        "Checkpoint:",
        datetime.datetime.fromtimestamp(s["at"]),
        "  Ends:",
        datetime.datetime.fromtimestamp(s["end"]),
    )
    return s


def ps(cmd):
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop';" + cmd,
        ],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip()


def fresh_checkpoint(path, since, now):
    """A file from before this worker launch cannot confirm recovery after a reboot."""
    if not path.exists():
        return None
    data = json.loads(path.read_text("utf8"))
    return data if since <= data["at"] and 0 <= now - data["at"] <= 150 else None


def check_markets(s):
    from discipline import GOLD_EMA
    from portfolio import ASSETS, FRAMES, RULES, equity

    path = base / "trial/markets.json"
    if not path.exists():
        print("Markets: awaiting first checkpoint.")
        return
    book = json.loads(path.read_text("utf8"))
    assert book["end"] == s["end"] and set(book["counts"]) == set(RULES)
    assert book["checks"] == sum(book["counts"].values())
    assert abs(book["nav"] - equity(book)) < 0.00001
    for symbol, p in book["pos"].items():
        assert symbol in ASSETS and symbol == p["symbol"] and p["frame"] in FRAMES
        side = p.get("side", 1)
        assert p["agent"] in RULES or (symbol == "XAUUSD" and p["agent"] == GOLD_EMA)
        assert side in (-1, 1)
        assert min(p["stop"], p["target"]) > 0
        assert side * (p["entry"] - p["stop"]) > 0 and side * (p["target"] - p["entry"]) > 0
    print(
        "Markets:",
        len(book["closed"]),
        "closed,",
        len(book["pos"]),
        "open, equity",
        round(book["nav"], 4),
    )
    print(
        "Markets checkpoint:",
        datetime.datetime.fromtimestamp(book["at"]),
        " Checks:",
        book["checks"],
    )
    if not book["done"] and time.time() - book["at"] > 150:
        print("Markets update overdue. Inspect trial/markets-errors.log.")
    check_parallel("markets", book)


def check_parallel(name, primary):
    from math import isclose

    from forward import VERSION
    from portfolio import FRAMES

    path = base / "trial" / f"forward-{name}.json"
    if not path.exists():
        print(f"Waiting for the first parallel {name} checkpoint.")
        return
    book = json.loads(path.read_text("utf8"))
    assert (book["version"], book["trial"], book["end"]) == (
        VERSION,
        primary["start"],
        primary["end"],
    )
    series = list(book["series"].values())
    positions = [p for s in series for p in s["pos"].values()]
    results = [r for s in series for r in s["results"].values()]
    assert all(s["frame"] in FRAMES and s["end"] <= book["at"] for s in series)
    assert all(
        p["frame"] in FRAMES
        and p["side"] in (-1, 1)
        and book["start"] <= p["signal"] <= p["opened"] <= book["at"]
        and p["entry"] > 0
        for p in positions + book["closed"]
    )
    assert sum(r["n"] for r in results) == len(book["closed"])
    assert isclose(
        sum(r["net"] for r in results), sum(p["pnl"] for p in book["closed"]), abs_tol=1e-7
    )
    assert not book["done"] or not positions
    print(
        f"Parallel {name}  {datetime.datetime.fromtimestamp(book['at'])}  "
        f"{sum(s['bars'] for s in series)} bars  {sum(p['side'] == 1 for p in positions)} long  "
        f"{sum(p['side'] == -1 for p in positions)} short  {len(book['closed'])} closed"
    )
    if not book["done"] and time.time() - book["at"] > 150:
        print(f"Parallel {name} update overdue. Inspect the worker log.")


def install(mode):
    s = check()
    if mode == "check":
        if not s["done"] and time.time() - s["at"] > 150:
            print("Crypto update overdue. Run Start.cmd while signed in.")
        check_parallel("crypto", s)
        check_markets(s)
        return
    os.environ["FFROOT"] = str(base)
    os.environ["FFEND"] = str(s["end"])
    os.environ["FFMODE"] = mode
    prefix = r"""
 $root=$env:FFROOT
 $name='FourFingerPaperWeek'
 $exe=Join-Path $root 'runtime\pythonw.exe'
 $old=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
 if($old -and $old.Actions[0].Execute -ne $exe){throw 'A different installation exists. Pause that installation before migrating to another computer.'}
 """
    if mode == "stop":
        ps(
            prefix
            + """if($old){Disable-ScheduledTask -TaskName $name | Out-Null;Stop-ScheduledTask -TaskName $name}"""
        )
        print("Paused. Positions preserved. The original deadline still applies.")
        return
    if s.get("done") or time.time() >= s["end"]:
        print("Trial expired. No new experiment started.")
        os.startfile(str(base / "trial/Dashboard.html"))
        return
    script = (
        prefix
        + r"""
 if($old -and $old.State -eq 'Running'){
   $started=($old | Get-ScheduledTaskInfo).LastRunTime
   Write-Output ([DateTimeOffset]$started).ToUnixTimeSeconds()
   return
 }
 if($old -and $env:FFMODE -eq 'start' -and $old.Actions.Count -eq 1 -and
    $old.Actions[0].Arguments -eq ('-B "' + $root + '\trial\live.py"') -and
    $old.Actions[0].WorkingDirectory -eq (Join-Path $root trial)){
   if($old.State -eq 'Disabled'){Enable-ScheduledTask -TaskName $name | Out-Null}
   Start-ScheduledTask -TaskName $name
   return
 }
 $left=[DateTimeOffset]::FromUnixTimeSeconds([int64]$env:FFEND).LocalDateTime-(Get-Date)
 $act=New-ScheduledTaskAction -Execute $exe -Argument ('-B "' + $root + '\trial\live.py"') -WorkingDirectory (Join-Path $root trial)
 $trigger=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration ($left.Add([TimeSpan]::FromMinutes(6)))
 $settings=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Days 8) -MultipleInstances IgnoreNew
 $user=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
 Register-ScheduledTask -TaskName $name -Action $act -Trigger $trigger -Settings $settings -Principal $user -Force | Out-Null
 Start-ScheduledTask -TaskName $name
 """
    )
    requested = int(time.time())
    running = ps(script)
    since = int(running) if running else requested
    print("Worker already running." if running else "Worker start requested.", flush=True)
    print("Checking crypto and Markets checkpoints...", flush=True)
    data = markets = None
    for _ in range(100):
        now = time.time()
        data = fresh_checkpoint(state, since, now)
        markets = fresh_checkpoint(state.with_name("markets.json"), since, now)
        if data and markets and markets["end"] == data["end"]:
            print(
                "Running. Fresh feeds:",
                data["feeds"],
                "of 50. Entry block:",
                data["veto"] or "none",
            )
            os.startfile(str(base / "trial/Dashboard.html"))
            return
        time.sleep(1)
    print("Could not confirm both scanners. Your saved positions have not been reset.")
    print("Crypto:", "updated" if data else "waiting", " Markets:", "updated" if markets else "waiting")
    ps_status = ps(
        prefix + """if($old){$info=$old | Get-ScheduledTaskInfo
        'Task {0}, result 0x{1:X8}, next check {2}' -f $old.State,$info.LastTaskResult,$info.NextRunTime}"""
    )
    print(ps_status or "Task missing. Run Install.cmd from this folder.")
    print("Check internet access, trial/errors.log and trial/markets-errors.log.")
    sys.exit(1)


if __name__ == "__main__":
    install(sys.argv[1].lower())
