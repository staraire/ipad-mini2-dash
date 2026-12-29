"""Collect Windows host usage and send it to the iPad dashboard."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import datetime, time as wall_time, timedelta, timezone
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
from threading import Event
import time
import urllib.request


LOG_DIR = Path(__file__).resolve().parents[1] / "logs"
SHANGHAI = timezone(timedelta(hours=8), "Asia/Shanghai")
WINDOW_DAYS = {"today": 1, "7d": 7, "30d": 30}
TOKEN_FIELDS = ("input", "output", "cache_read", "cache_write")
USAGE_FIELDS = ("requests", *TOKEN_FIELDS, "cost_usd")
MAX_LOG_BYTES = 512 * 1024


def finite_number(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def epoch_seconds(value, divisor=1):
    number = finite_number(value)
    return int(number / divisor) if number is not None else None


def collect_antigravity_quotas():
    cli = Path.home() / ".gemini/config/plugins/usage-monitor/sidecars/panel/cli-usage.mjs"
    if not cli.is_file():
        raise FileNotFoundError("usage-monitor CLI was not found")
    result = subprocess.run(
        ["node", str(cli), "quota", "--json"],
        capture_output=True, text=True, encoding="utf-8", timeout=12,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    if result.returncode:
        raise RuntimeError(f"usage-monitor CLI exited with code {result.returncode}")
    quotas = json.loads(result.stdout)["quotas"]
    pools = quotas["pools"]
    if not isinstance(pools, list) or not pools:
        raise ValueError("usage-monitor returned no quota pools")
    return [
        {
            "id": pool["poolKey"],
            "name": pool["family"],
            "source": "antigravity",
            "remaining_5h_pct": finite_number(pool.get("remaining5hPct")),
            "remaining_weekly_pct": finite_number(pool.get("remainingWeeklyPct")),
            "reset_5h_epoch": epoch_seconds(pool.get("reset5hMs"), 1000),
            "reset_weekly_epoch": epoch_seconds(pool.get("resetWeeklyMs"), 1000),
            "updated_at_epoch": epoch_seconds(pool.get("updatedAtMs", quotas.get("updatedAtMs")), 1000),
            "is_stale": bool(pool.get("isStale", quotas.get("isStale", False))),
        }
        for pool in pools
    ]


def event_timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def collect_codex_quota():
    sessions = Path.home() / ".codex" / "sessions"
    files = []
    for path in sessions.rglob("*.jsonl"):
        try:
            files.append((path.stat().st_mtime, path))
        except OSError:
            continue
    files.sort(key=lambda item: item[0], reverse=True)

    latest_limits = None
    latest_stamp = None
    latest_order = None
    for index, (mtime, path) in enumerate(files[:15]):
        try:
            with path.open(encoding="utf-8", errors="replace") as stream:
                for line_number, line in enumerate(stream):
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    payload = event.get("payload") if isinstance(event, dict) else None
                    limits = payload.get("rate_limits") if isinstance(payload, dict) else None
                    if not isinstance(limits, dict) or not limits:
                        continue
                    # Some sessions report separate premium-model limits.
                    if limits.get("limit_id") not in (None, "codex"):
                        continue
                    stamp = event_timestamp(event.get("timestamp"))
                    order = (stamp if stamp is not None else mtime, -index, line_number)
                    if latest_order is None or order > latest_order:
                        latest_limits, latest_stamp, latest_order = limits, stamp, order
        except OSError:
            continue
    if latest_limits is None:
        raise ValueError("no Codex rate limits found in the 15 most recent session logs")

    quota = {
        "id": "codex", "name": "Codex", "source": "codex",
        "updated_at_epoch": epoch_seconds(latest_stamp),
    }
    for key, minutes in (("5h", 300), ("weekly", 10080)):
        window = next(
            (value for slot in ("primary", "secondary")
             if isinstance(value := latest_limits.get(slot), dict)
             and value.get("window_minutes") == minutes),
            {},
        )
        used = finite_number(window.get("used_percent"))
        quota[f"remaining_{key}_pct"] = (
            round(max(0.0, min(100.0, 100.0 - used)), 1) if used is not None else None
        )
        quota[f"reset_{key}_epoch"] = epoch_seconds(window.get("resets_at"))
    reset = quota["reset_5h_epoch"]
    quota["is_stale"] = reset is not None and time.time() > reset
    return quota


USAGE_QUERY = """
WITH live AS (
    SELECT date(created_at, 'unixepoch', '+8 hours') AS day, app_type, COUNT(*),
           SUM(input_tokens), SUM(output_tokens), SUM(cache_read_tokens),
           SUM(cache_creation_tokens), SUM(CAST(total_cost_usd AS REAL))
    FROM proxy_request_logs
    WHERE created_at >= :start_epoch AND created_at < :end_epoch
    GROUP BY day, app_type
)
SELECT * FROM live
UNION ALL
SELECT r.date, r.app_type, SUM(r.request_count), SUM(r.input_tokens),
       SUM(r.output_tokens), SUM(r.cache_read_tokens), SUM(r.cache_creation_tokens),
       SUM(CAST(r.total_cost_usd AS REAL))
FROM usage_daily_rollups AS r
WHERE r.date BETWEEN :start_day AND :end_day
  AND NOT EXISTS (SELECT 1 FROM live WHERE live.day = r.date)
GROUP BY r.date, r.app_type
"""


def summarize_usage(totals):
    return {
        "requests": int(totals["requests"]),
        "total_tokens": int(sum(totals[key] for key in TOKEN_FIELDS)),
        **{key: int(totals[key]) for key in TOKEN_FIELDS},
        "cost_usd": round(float(totals["cost_usd"]), 4),
    }


def build_usage_windows(today, rows):
    by_day = defaultdict(list)
    for day, app, *values in rows:
        by_day[day].append((app, dict(zip(USAGE_FIELDS, (value or 0 for value in values)))))

    windows = {}
    for name, days in WINDOW_DAYS.items():
        totals = Counter()
        by_tool = defaultdict(Counter)
        daily = []
        for offset in range(days - 1, -1, -1):
            day = (today - timedelta(days=offset)).isoformat()
            day_totals = Counter()
            for app, stats in by_day.get(day, ()):
                day_totals.update(stats)
                by_tool[app].update(stats)
            totals.update(day_totals)
            daily.append({
                "date": day,
                "total_tokens": int(sum(day_totals[key] for key in TOKEN_FIELDS)),
                "requests": int(day_totals["requests"]),
            })
        tools = [{"name": app, **summarize_usage(stats)} for app, stats in by_tool.items()]
        tools.sort(key=lambda tool: (-tool["total_tokens"], tool["name"]))
        windows[name] = {**summarize_usage(totals), "tools": tools, "daily": daily}
    return windows


def collect_cc_switch_usage(db_path):
    today = datetime.now(SHANGHAI).date()
    start = today - timedelta(days=WINDOW_DAYS["30d"] - 1)
    tomorrow = today + timedelta(days=1)
    params = {
        "start_epoch": int(datetime.combine(start, wall_time.min, SHANGHAI).timestamp()),
        "end_epoch": int(datetime.combine(tomorrow, wall_time.min, SHANGHAI).timestamp()),
        "start_day": start.isoformat(),
        "end_day": today.isoformat(),
    }
    uri = Path(db_path).expanduser().resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=3.0)) as conn:
        return build_usage_windows(today, conn.execute(USAGE_QUERY, params))


def collect_payload(db_path):
    payload = {"quotas": [], "windows": {}, "errors": []}
    try:
        payload["quotas"].extend(collect_antigravity_quotas())
    except Exception as exc:
        payload["errors"].append(f"antigravity: {exc}")
    try:
        payload["quotas"].append(collect_codex_quota())
    except Exception as exc:
        payload["errors"].append(f"codex: {exc}")
    try:
        payload["windows"] = collect_cc_switch_usage(db_path)
    except Exception as exc:
        payload["errors"].append(f"cc-switch: {exc}")
        payload["windows"] = build_usage_windows(datetime.now(SHANGHAI).date(), ())
    return payload


def push_payload(host, port, payload):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        f"http://{host}:{port}/v1/ai-usage",
        data=json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    with opener.open(request, timeout=5) as response:
        return response.status


@contextmanager
def windows_pid_lock(path):
    import ctypes
    from ctypes import wintypes
    from uuid import NAMESPACE_URL, uuid5

    # Windows tracks the live owner by handle, even if it exits before removing the PID.
    name = "Global\\iPadDashHostAgent-" + uuid5(NAMESPACE_URL, os.path.normcase(str(path))).hex
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create_mutex = kernel.CreateMutexW
    create_mutex.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    create_mutex.restype = wintypes.HANDLE
    close_handle = kernel.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    ctypes.set_last_error(0)
    handle = create_mutex(None, False, name)
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        if error == 183:  # ERROR_ALREADY_EXISTS
            yield False
            return
        path.write_text(f"{os.getpid()}\n", encoding="ascii")
        try:
            yield True
        finally:
            path.unlink(missing_ok=True)
    finally:
        close_handle(handle)


@contextmanager
def posix_pid_lock(path):
    import fcntl

    while True:
        with path.open("a+", encoding="ascii") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            try:
                current = path.stat()
            except FileNotFoundError:
                continue
            if not os.path.samestat(os.fstat(stream.fileno()), current):
                continue
            stream.seek(0)
            stream.truncate()
            stream.write(f"{os.getpid()}\n")
            stream.flush()
            try:
                yield True
            finally:
                path.unlink(missing_ok=True)
            return


def report(status, args):
    line = " ".join(status.splitlines())
    if args.daemon:
        path = LOG_DIR / "host-agent.log"
        try:
            if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
                path.replace(LOG_DIR / "host-agent.log.1")
            with path.open("a", encoding="utf-8") as log:
                stamp = datetime.now().astimezone().isoformat(timespec="seconds")
                log.write(f"{stamp} {line}\n")
        except OSError as exc:
            if not args.quiet and sys.stderr is not None:
                print(f"ERR log: {exc}", file=sys.stderr)
    if not args.quiet and sys.stdout is not None:
        print(line, flush=True)


def push_once(args):
    payload = collect_payload(args.db)
    errors = ""
    if payload["errors"]:
        errors = " errors=" + " | ".join(payload["errors"])
    try:
        code = push_payload(args.host, args.port, payload)
    except (OSError, ValueError, HTTPException) as exc:
        report(f"ERR push: {exc}{errors}", args)
        return 1
    requests = payload["windows"]["today"]["requests"]
    report(f"OK {code} pools={len(payload['quotas'])} today={requests}{errors}", args)
    return 0


def run_daemon(args):
    stop = Event()

    def request_stop(signum, frame):
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, request_stop)

    pid_lock = windows_pid_lock if os.name == "nt" else posix_pid_lock
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with pid_lock(LOG_DIR / "host-agent.pid") as acquired:
            if acquired:
                while not stop.is_set():
                    push_once(args)
                    stop.wait(args.interval)
    except OSError as exc:
        report(f"ERR daemon: {exc}", args)
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="192.168.66.7")
    parser.add_argument("--port", type=int, default=17832)
    parser.add_argument("--db", type=Path, default=Path.home() / ".cc-switch" / "cc-switch.db")
    parser.add_argument("--interval", type=int, default=120, help="seconds between daemon pushes")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="collect and push once (default)")
    mode.add_argument("--daemon", action="store_true", help="push continuously as a single instance")
    mode.add_argument("--dry-run", action="store_true", help="print the payload without pushing")
    parser.add_argument("--quiet", action="store_true", help="suppress status messages")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("--interval must be positive")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    if args.dry_run:
        payload = collect_payload(args.db)
        print(json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False))
        return 0
    if args.daemon:
        return run_daemon(args)
    return push_once(args)


if __name__ == "__main__":
    sys.exit(main())
