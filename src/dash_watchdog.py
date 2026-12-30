#!/usr/bin/env python3
"""Crash and UI-freeze watchdog supervisor for ipad-dash (never reboots the device)."""
import os
import signal
import subprocess
import sys
import time
from collections import deque

TARGET = [sys.executable, "/opt/ipad-dash/dash_qt.py"]
HEARTBEAT_PATH = "/run/ipad-dash.heartbeat"
POLL_SEC = 5.0
STARTUP_GRACE_SEC = 45.0
STALE_HEARTBEAT_SEC = 120.0
MAX_FAST_CRASHES = 5
FAST_CRASH_WINDOW_SEC = 300.0
BACKOFF_SEC = 60.0

_stop = False
_child = None


def _log(msg: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [watchdog] {msg}", flush=True)


def _handle_signal(signum, frame):
    global _stop
    _stop = True
    if _child is not None and _child.poll() is None:
        try:
            _child.terminate()
        except OSError:
            pass


def _heartbeat_age() -> float | None:
    try:
        with open(HEARTBEAT_PATH, "r") as f:
            raw = f.read().strip()
        try:
            return max(0.0, time.monotonic() - float(raw))
        except ValueError:
            return max(0.0, time.time() - os.path.getmtime(HEARTBEAT_PATH))
    except OSError:
        return None


def _kill_child(proc):
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
            proc.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            pass
    except OSError:
        pass


def main():
    global _child
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    crash_times = deque()
    while not _stop:
        try:
            os.unlink(HEARTBEAT_PATH)
        except OSError:
            pass

        _log(f"starting {' '.join(TARGET)}")
        started_at = time.monotonic()
        try:
            _child = subprocess.Popen(TARGET)
        except OSError as exc:
            _log(f"failed to start child: {exc}; retrying in 10s")
            time.sleep(10)
            continue

        restarted_for_freeze = False
        while not _stop:
            rc = _child.poll()
            if rc is not None:
                _log(f"child exited with code {rc}")
                break
            up = time.monotonic() - started_at
            if up > STARTUP_GRACE_SEC:
                age = _heartbeat_age()
                if age is None or age > STALE_HEARTBEAT_SEC:
                    _log(f"heartbeat stale (age={age}); restarting UI")
                    _kill_child(_child)
                    restarted_for_freeze = True
                    break
            time.sleep(POLL_SEC)

        if _stop:
            _kill_child(_child)
            break

        now = time.monotonic()
        crash_times.append(now)
        while crash_times and now - crash_times[0] > FAST_CRASH_WINDOW_SEC:
            crash_times.popleft()

        if len(crash_times) >= MAX_FAST_CRASHES:
            _log(f"too many restarts ({len(crash_times)} in {int(FAST_CRASH_WINDOW_SEC)}s); backing off {int(BACKOFF_SEC)}s")
            time.sleep(BACKOFF_SEC)
        else:
            delay = 2.0 if restarted_for_freeze else 3.0
            time.sleep(delay)

    _log("watchdog exiting cleanly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
