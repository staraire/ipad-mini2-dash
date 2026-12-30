"""Collect Windows host usage and send it to the iPad dashboard."""

import argparse
import base64
from collections import Counter, defaultdict, deque
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import datetime, time as wall_time, timedelta, timezone
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
from threading import Condition, Event, Lock, Thread
import time
import urllib.error
import urllib.request
import webbrowser


LOG_DIR = Path(__file__).resolve().parents[1] / "logs"
UI_FILE = Path(__file__).with_name("host_ui.html")
DEFAULT_CONFIG = {
    "host": "192.168.66.7",
    "port": 17832,
    "interval": 120,
    "telemetry_enabled": True,
    "telemetry_interval": 300,
    "ssh_user": "tablet",
}
CONFIG_FILE = "host-agent-config.json"

REMOTE_TELEMETRY_PY = r"""
import json, os, re, subprocess
from datetime import datetime, timezone

def rd(p, d=""):
    try:
        with open(p, "r") as f:
            return f.read().strip()
    except OSError:
        return d

def rdi(p, d=None):
    try:
        return int(rd(p))
    except (TypeError, ValueError):
        return d

def statvfs_gb(path):
    try:
        s = os.statvfs(path)
        return round((s.f_bavail * s.f_frsize) / (1024 ** 3), 2)
    except OSError:
        return None

def statvfs_pct(path):
    try:
        s = os.statvfs(path)
        tot = s.f_blocks * s.f_frsize
        if tot <= 0:
            return None
        used = (s.f_blocks - s.f_bfree) * s.f_frsize
        return round(used * 100.0 / tot, 1)
    except OSError:
        return None

mem = {}
try:
    with open("/proc/meminfo") as f:
        for line in f:
            p = line.split()
            if len(p) >= 2:
                mem[p[0].rstrip(":")] = int(p[1])
except OSError:
    pass

total_mb = round(mem.get("MemTotal", 0) / 1024, 1)
avail_mb = round(mem.get("MemAvailable", mem.get("MemFree", 0)) / 1024, 1)
swap_used_mb = round((mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)) / 1024, 1)

dash_pid, dash_rss_mb = None, None
try:
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        cmd = rd(f"/proc/{pid}/cmdline", "")
        if "dash_qt.py" in cmd:
            dash_pid = int(pid)
            st = rd(f"/proc/{pid}/status", "")
            m = re.search(r"VmRSS:\s+(\d+)\s+kB", st)
            if m:
                dash_rss_mb = round(int(m.group(1)) / 1024, 1)
            break
except OSError:
    pass

alerts = []
try:
    dm = subprocess.check_output(["dmesg"], stderr=subprocess.DEVNULL, timeout=4).decode("utf-8", "replace")
    pat = re.compile(r"I/O error|RTKit crashed|I/O stuck|EXT4-fs|tristar|charger|Out of memory|oom-kill|panic", re.I)
    alerts = [ln for ln in dm.splitlines() if pat.search(ln) and "PANICLOG not yet written" not in ln][-15:]
except Exception:
    pass

dash_log = []
try:
    with open("/var/log/ipad-dash.log", "r", encoding="utf-8", errors="replace") as f:
        dash_log = [ln.rstrip() for ln in f.readlines() if ln.strip()][-5:]
except OSError:
    pass

up_s = None
try:
    up_s = round(float(rd("/proc/uptime", "0").split()[0]), 1)
except ValueError:
    pass

bat = "/sys/class/power_supply/battery"
chg = "/sys/class/power_supply/lightning"
obj = {
    "ts": datetime.now(timezone.utc).isoformat(),
    "reachable": True,
    "uptime_s": up_s,
    "loadavg": rd("/proc/loadavg", ""),
    "battery": {
        "capacity": rdi(f"{bat}/capacity"),
        "status": rd(f"{bat}/status"),
        "voltage_uv": rdi(f"{bat}/voltage_now"),
        "current_ua": rdi(f"{bat}/current_now"),
        "temp_deci_c": rdi(f"{bat}/temp"),
        "start_thr": rdi(f"{bat}/charge_control_start_threshold"),
        "end_thr": rdi(f"{bat}/charge_control_end_threshold"),
    },
    "charger": {
        "online": rdi(f"{chg}/online"),
        "usb_type": rd(f"{chg}/usb_type"),
        "input_limit_ua": rdi(f"{chg}/input_current_limit"),
    },
    "mem": {
        "total_mb": total_mb,
        "avail_mb": avail_mb,
        "swap_used_mb": swap_used_mb,
    },
    "dash": {
        "pid": dash_pid,
        "rss_mb": dash_rss_mb,
    },
    "disk": {
        "root_free_gb": statvfs_gb("/"),
        "tmp_used_pct": statvfs_pct("/tmp"),
        "log_used_pct": statvfs_pct("/var/log"),
    },
    "dmesg_alerts": alerts,
    "dash_log_tail": dash_log,
}
print(json.dumps(obj, ensure_ascii=False))
""".strip()
REMOTE_TELEMETRY_B64 = base64.b64encode(REMOTE_TELEMETRY_PY.encode("utf-8")).decode("ascii")
CRITICAL_DMESG_RE = re.compile(r"I/O error|RTKit crashed|EXT4-fs error|Out of memory", re.I)
KMSG_ALERT_RE = re.compile(r"I/O stuck|GC took|RTKit crashed|I/O error|EXT4-fs error|Out of memory|oom-kill|Kernel panic", re.I)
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
        ipad_url(host, port, "/v1/ai-usage"),
        data=json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    with opener.open(request, timeout=5) as response:
        return response.status


def ipad_url(host, port, path):
    address = f"[{host}]" if ":" in host else host
    return f"http://{address}:{port}{path}"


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


def send_collected(args, payload):
    errors = ""
    if payload["errors"]:
        errors = " errors=" + " | ".join(payload["errors"])
    try:
        code = push_payload(args.host, args.port, payload)
    except (OSError, ValueError, HTTPException) as exc:
        report(f"ERR push: {exc}{errors}", args)
        return "error", str(exc)
    requests = payload["windows"]["today"]["requests"]
    report(f"OK {code} pools={len(payload['quotas'])} today={requests}{errors}", args)
    return "ok", " | ".join(payload["errors"]) or None


def push_once(args):
    status, _ = send_collected(args, collect_payload(args.db))
    return int(status != "ok")


def config_value(key, value, minimum_interval=30):
    if key == "host":
        host = value.strip() if isinstance(value, str) else ""
        if host.startswith("[") and host.endswith("]"):
            host = host[1:-1]
        try:
            return str(ip_address(host))
        except ValueError:
            labels = host.removesuffix(".").split(".")
            if len(host) <= 253 and all(
                re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                for label in labels
            ):
                return host
        raise ValueError("请输入有效的 iPad IP 地址或主机名")
    if key == "port" and (type(value) is not int or not 1 <= value <= 65535):
        raise ValueError("端口必须是 1 至 65535 之间的整数")
    if key == "interval" and (type(value) is not int or value < minimum_interval):
        raise ValueError(f"推送间隔必须是至少 {minimum_interval} 秒的整数")
    if key == "telemetry_enabled":
        if not isinstance(value, bool):
            raise ValueError("遥测开关必须是布尔值")
        return value
    if key == "telemetry_interval" and (type(value) is not int or value < 60):
        raise ValueError("遥测间隔必须是至少 60 秒的整数")
    if key == "ssh_user":
        user = value.strip() if isinstance(value, str) else ""
        if not user or not re.fullmatch(r"[A-Za-z0-9._-]+", user):
            raise ValueError("请输入有效的 SSH 用户名")
        return user
    return value


def _append_text_line(path, line):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
    except OSError:
        pass


def collect_and_save_telemetry(host, user):
    now = datetime.now().astimezone()
    ts_local = now.isoformat(timespec="seconds")
    tel_file = LOG_DIR / f"telemetry-{now:%Y-%m-%d}.jsonl"
    alert_file = LOG_DIR / "alerts.log"
    ssh_exe = shutil.which("ssh") or "ssh"
    cmd = [
        ssh_exe,
        "-o", "ConnectTimeout=5",
        "-o", "BatchMode=yes",
        "-o", "LogLevel=ERROR",
        "-o", "StrictHostKeyChecking=no",
        "-o", f"UserKnownHostsFile={'NUL' if os.name == 'nt' else '/dev/null'}",
        f"{user}@{host}",
        f"echo {REMOTE_TELEMETRY_B64} | base64 -d | python3 -",
    ]
    sample = None
    err = None
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        if res.returncode == 0 and res.stdout:
            candidates = [ln.strip() for ln in res.stdout.splitlines() if ln.strip().startswith("{")]
            if candidates:
                parsed = json.loads(candidates[-1])
                if isinstance(parsed, dict):
                    parsed["ts_local"] = ts_local
                    sample = parsed
                    critical = [ln for ln in (parsed.get("dmesg_alerts") or []) if CRITICAL_DMESG_RE.search(str(ln))]
                    if critical:
                        _append_text_line(alert_file, f"[{ts_local}] CRITICAL: {' | '.join(critical)}")
            else:
                err = "Empty JSON output"
        else:
            err = (res.stderr or res.stdout or f"ssh exit {res.returncode}").strip()
    except Exception as exc:
        err = str(exc)

    if sample is not None:
        _append_text_line(tel_file, json.dumps(sample, ensure_ascii=False, separators=(",", ":")))
        return True, sample, None

    fail_obj = {"ts_local": ts_local, "reachable": False, "error": err or "unknown error"}
    _append_text_line(tel_file, json.dumps(fail_obj, ensure_ascii=False, separators=(",", ":")))
    _append_text_line(alert_file, f"[{ts_local}] UNREACHABLE: {fail_obj['error']}")
    return False, fail_obj, fail_obj["error"]


def load_config():
    config = DEFAULT_CONFIG.copy()
    try:
        saved = json.loads((LOG_DIR / CONFIG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return config
    if isinstance(saved, dict):
        for key in config.keys() & saved.keys():
            try:
                config[key] = config_value(key, saved[key])
            except ValueError:
                pass
    return config


def save_config(config):
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=LOG_DIR, delete=False) as stream:
            temp_path = Path(stream.name)
            json.dump(config, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temp_path.replace(LOG_DIR / CONFIG_FILE)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def latest_telemetry():
    snapshot = None
    try:
        path = max(LOG_DIR.glob("telemetry-*.jsonl"), default=None)
        if path is not None:
            with path.open(encoding="utf-8-sig", errors="replace") as stream:
                for line in stream:
                    try:
                        sample = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(sample, dict):
                        snapshot = sample
    except OSError:
        pass
    return snapshot


def log_tail():
    try:
        with (LOG_DIR / "host-agent.log").open(encoding="utf-8", errors="replace") as stream:
            return [line.rstrip("\r\n") for line in deque(stream, maxlen=30)]
    except OSError:
        return []


def dashboard_themes():
    sys.path.insert(0, str(UI_FILE.parent.parent / "src"))
    try:
        from dash_modules.theme import THEMES
    finally:
        sys.path.pop(0)
    return [{"id": key, **asdict(theme)} for key, theme in THEMES.items()]


def console_url(port):
    return f"http://127.0.0.1:{port}"


def console_is_running(port):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(console_url(port) + "/api/ping", timeout=0.5) as response:
            return response.status == 200
    except (OSError, ValueError, HTTPException):
        return False


def open_console(port):
    url = console_url(port)
    if os.name == "nt":
        edge = shutil.which("msedge.exe")
        if edge is None:
            for key in ("ProgramFiles(x86)", "ProgramW6432", "ProgramFiles", "LOCALAPPDATA"):
                folder = os.environ.get(key)
                if folder:
                    candidate = Path(folder) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
                    if candidate.is_file():
                        edge = str(candidate)
                        break
        if edge:
            try:
                subprocess.Popen([edge, f"--app={url}"], creationflags=subprocess.CREATE_NO_WINDOW)
                return
            except OSError:
                pass
    webbrowser.open(url)


class HostAgent:
    def __init__(self, args):
        self.args = args
        self.stop = Event()
        self.changed = Condition()
        self.push_lock = Lock()
        self.telemetry_lock = Lock()
        self.push_due = True
        self.telemetry_due = True
        self.last_finished = 0
        self.last_tel_finished = 0
        self.last_payload = None
        self.last_push_ts = None
        self.last_push_status = None
        self.last_error = None
        self.last_tel_ts = None
        self.last_tel_status = None
        self.last_tel_error = None
        self.started_at = time.time()
        self.config = {key: getattr(args, key) for key in DEFAULT_CONFIG}
        self.themes = dashboard_themes()
        self.tray = None
        self._kmsg_proc = None
        self._kmsg_lock = Lock()

    def shutdown(self):
        self.stop.set()
        with self._kmsg_lock:
            proc = self._kmsg_proc
            self._kmsg_proc = None
        if proc is not None:
            try:
                proc.terminate()
            except OSError:
                pass
        with self.changed:
            self.changed.notify_all()

    def request_push(self):
        with self.changed:
            self.push_due = True
            self.changed.notify_all()

    def request_telemetry(self):
        with self.changed:
            self.telemetry_due = True
            self.changed.notify_all()

    def run_push(self, *, scheduled=False):
        with self.push_lock:
            with self.changed:
                if self.stop.is_set():
                    return
                if scheduled and not self.push_due and self.seconds_until_push() > 0:
                    return
                self.push_due = False
                args = argparse.Namespace(**(vars(self.args) | self.config))
            payload = collect_payload(args.db)
            status, error = send_collected(args, payload)
            with self.changed:
                self.last_payload = payload
                self.last_push_ts = time.time()
                self.last_push_status = status
                self.last_error = error
                self.last_finished = time.monotonic()
                self.changed.notify()
            if self.tray is not None:
                state = "在线" if status == "ok" else "离线"
                self.tray.set_tooltip(f"iPad mini 2 控制台 · {state}")

    def seconds_until_push(self):
        remaining = self.last_finished + self.config["interval"] - time.monotonic()
        return min(max(0, remaining), self.config["interval"], 86400)

    def seconds_until_telemetry(self):
        interval = self.config["telemetry_interval"]
        remaining = self.last_tel_finished + interval - time.monotonic()
        return min(max(0, remaining), interval, 86400)

    def run_telemetry(self, *, scheduled=False):
        with self.telemetry_lock:
            with self.changed:
                if self.stop.is_set():
                    return
                if scheduled and not self.config["telemetry_enabled"]:
                    return
                if scheduled and not self.telemetry_due and self.seconds_until_telemetry() > 0:
                    return
                self.telemetry_due = False
                host = self.config["host"]
                user = self.config["ssh_user"]
            ok, sample, err = collect_and_save_telemetry(host, user)
            if ok:
                cap = (sample.get("battery") or {}).get("capacity")
                tmp = (sample.get("battery") or {}).get("temp_deci_c")
                tmp_s = f"{tmp / 10:.1f}C" if tmp is not None else "--"
                report(f"TEL OK cap={cap}% temp={tmp_s}", self.args)
            else:
                report(f"TEL ERR {err}", self.args)
            with self.changed:
                self.last_tel_ts = time.time()
                self.last_tel_status = "ok" if ok else "error"
                self.last_tel_error = err
                self.last_tel_finished = time.monotonic()
                self.changed.notify_all()

    def telemetry_loop(self):
        while not self.stop.is_set():
            with self.changed:
                while not self.stop.is_set() and not self.telemetry_due:
                    if not self.config["telemetry_enabled"]:
                        self.changed.wait(5)
                        continue
                    wait = self.seconds_until_telemetry()
                    if not wait:
                        break
                    self.changed.wait(wait)
            self.run_telemetry(scheduled=True)

    def kmsg_loop(self):
        last_boot_id = None
        last_seq = -1
        while not self.stop.is_set():
            with self.changed:
                enabled = self.config["telemetry_enabled"]
                host = self.config["host"]
                user = self.config["ssh_user"]
            if not enabled:
                self.stop.wait(5)
                continue
            cmd = [
                "ssh",
                "-o", "BatchMode=yes",
                "-o", "ConnectTimeout=6",
                "-o", "ServerAliveInterval=15",
                "-o", "ServerAliveCountMax=2",
                "-o", "StrictHostKeyChecking=no",
                "-o", "UserKnownHostsFile=NUL",
                f"{user}@{host}",
                "sh -c 'echo BOOT_ID=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null); exec cat /dev/kmsg'",
            ]
            proc = None
            rc = None
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=0x08000000 if os.name == "nt" else 0,
                )
                with self._kmsg_lock:
                    if self.stop.is_set():
                        proc.terminate()
                        break
                    self._kmsg_proc = proc
                assert proc.stdout is not None
                for raw in proc.stdout:
                    if self.stop.is_set():
                        break
                    line = raw.rstrip("\r\n")
                    if not line:
                        continue
                    now_local = datetime.now().astimezone()
                    ts_local = now_local.isoformat(timespec="seconds")
                    kmsg_file = LOG_DIR / f"kmsg-{now_local.strftime('%Y-%m-%d')}.log"
                    if line.startswith("BOOT_ID="):
                        boot_id = line.split("=", 1)[1].strip()
                        if boot_id:
                            if last_boot_id is not None and boot_id != last_boot_id:
                                _append_text_line(
                                    kmsg_file,
                                    f"[{ts_local}] --- KMSG REBOOT DETECTED ({last_boot_id[:8]} -> {boot_id[:8]}) ---",
                                )
                                last_seq = -1
                            last_boot_id = boot_id
                        continue
                    head = line.split(";", 1)[0]
                    parts = head.split(",")
                    if len(parts) >= 2 and parts[1].isdigit():
                        seq = int(parts[1])
                        if seq <= last_seq:
                            continue
                        last_seq = seq
                    _append_text_line(kmsg_file, f"[{ts_local}] {line}")
                    if KMSG_ALERT_RE.search(line):
                        _append_text_line(LOG_DIR / "alerts.log", f"[{ts_local}] KMSG ALERT: {line}")
                rc = proc.wait(timeout=2)
            except Exception as exc:
                rc = f"err:{exc}"
            finally:
                with self._kmsg_lock:
                    if self._kmsg_proc is proc:
                        self._kmsg_proc = None
                if proc is not None and proc.poll() is None:
                    try:
                        proc.terminate()
                    except OSError:
                        pass
            if not self.stop.is_set():
                now_local = datetime.now().astimezone()
                kmsg_file = LOG_DIR / f"kmsg-{now_local.strftime('%Y-%m-%d')}.log"
                _append_text_line(kmsg_file, f"[{now_local.isoformat(timespec='seconds')}] --- KMSG STREAM DISCONNECTED (rc={rc}) ---")
                self.stop.wait(10)

    def push_loop(self):
        while not self.stop.is_set():
            with self.changed:
                while not self.stop.is_set() and not self.push_due:
                    wait = self.seconds_until_push()
                    if not wait:
                        break
                    self.changed.wait(wait)
            self.run_push(scheduled=True)

    def ipad_request(self, path, payload=None, *, config=None):
        if config is None:
            with self.changed:
                config = self.config.copy()
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            ipad_url(config["host"], config["port"], path), data=data,
            headers={"Content-Type": "application/json"} if data is not None else {},
            method="PUT" if data is not None else "GET",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=2.5) as response:
                code = response.status
                result = json.loads(response.read(256 * 1024))
        except urllib.error.HTTPError as exc:
            with exc:
                code = exc.code
                try:
                    result = json.loads(exc.read(256 * 1024))
                except (OSError, ValueError, HTTPException):
                    result = {"ok": False, "error": f"iPad HTTP {code}"}
        except (OSError, ValueError, HTTPException) as exc:
            return 502, {"ok": False, "error": f"iPad 请求失败 · {exc}"}
        if not isinstance(result, dict):
            return 502, {"ok": False, "error": "iPad 返回了无效数据"}
        return code, result

    def status(self):
        with self.changed:
            state = {
                "pid": os.getpid(), **self.config, "started_at": self.started_at,
                "last_push_ts": self.last_push_ts, "last_push_status": self.last_push_status,
                "last_error": self.last_error,
                "last_tel_ts": self.last_tel_ts, "last_tel_status": self.last_tel_status,
                "last_tel_error": self.last_tel_error,
            }
            payload = self.last_payload
        code, health = self.ipad_request("/v1/health", config=state)
        if code != 200:
            health = {"ok": False, "error": health.get("error", f"iPad HTTP {code}")}
        return {
            "agent": state, "ipad_health": health, "telemetry": latest_telemetry(),
            "last_payload": payload, "log_tail": log_tail(), "themes": self.themes,
        }

    def update_config(self, payload):
        with self.changed:
            config = self.config.copy()
            for key in config.keys() & payload.keys():
                config[key] = config_value(key, payload[key])
            if self.stop.is_set():
                raise OSError("后台程序正在退出")
            save_config(config)
            self.config = config
            self.changed.notify()
        return config


class ConsoleHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, format, *args):
        pass

    def send_body(self, status, mime, body):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; "
                         "script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, result):
        self.send_body(status, "application/json; charset=utf-8",
                       json.dumps(result, ensure_ascii=False).encode("utf-8"))

    def send_error_json(self, status, message):
        self.send_json(status, {"ok": False, "error": message})

    def valid_host(self):
        port = self.server.server_port
        if self.headers.get("Host") == f"127.0.0.1:{port}":
            return True
        self.send_error_json(403, "控制台仅接受本机访问")
        return False

    def do_GET(self):
        if not self.valid_host():
            return
        path = self.path.split("?", 1)[0]
        if path == "/":
            try:
                html = UI_FILE.read_bytes()
            except OSError:
                self.send_error_json(500, "无法读取控制台页面")
            else:
                self.send_body(200, "text/html; charset=utf-8", html)
        elif path == "/api/ping":
            self.send_json(200, {"ok": True, "pid": os.getpid()})
        elif path == "/api/status":
            self.send_json(200, self.server.agent.status())
        else:
            self.send_error_json(404, "接口不存在")

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("请求必须使用 JSON")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError
            result = json.loads(self.rfile.read(length))
            if not isinstance(result, dict):
                raise ValueError
        except (OSError, ValueError) as exc:
            raise ValueError("请求数据无效") from exc
        return result

    def do_POST(self):
        if not self.valid_host():
            return
        if self.headers.get("Origin") not in (None, console_url(self.server.server_port)):
            self.send_error_json(403, "控制台仅接受同源操作")
            return
        agent = self.server.agent
        path = self.path.split("?", 1)[0]
        try:
            if path == "/api/push-now":
                agent.run_push()
                self.send_json(200, agent.status())
            elif path == "/api/telemetry-now":
                agent.run_telemetry()
                self.send_json(200, agent.status())
            elif path == "/api/theme":
                theme = self.read_json().get("theme")
                if not any(item["id"] == theme for item in agent.themes):
                    raise ValueError("请选择有效主题")
                self.send_json(*agent.ipad_request("/v1/theme", {"theme": theme}))
            elif path == "/api/weather/city":
                value = self.read_json().get("city")
                city = value.strip() if isinstance(value, str) else ""
                if not city:
                    raise ValueError("请输入城市名称")
                self.send_json(*agent.ipad_request("/v1/weather/city", {"city": city}))
            elif path == "/api/config":
                config = agent.update_config(self.read_json())
                self.send_json(200, {"ok": True, **config})
            else:
                self.send_error_json(404, "接口不存在")
        except ValueError as exc:
            self.send_error_json(400, str(exc))


def serve_console(args):
    agent = HostAgent(args)
    with ThreadingHTTPServer(("127.0.0.1", args.ui_port), ConsoleHandler) as server:
        server.agent = agent
        server_thread = Thread(target=server.serve_forever, name="host-console", daemon=True)
        push_thread = Thread(target=agent.push_loop, name="host-push", daemon=True)
        tel_thread = Thread(target=agent.telemetry_loop, name="host-telemetry", daemon=True)
        kmsg_thread = Thread(target=agent.kmsg_loop, name="host-kmsg", daemon=True)
        if os.name == "nt" and not args.no_tray:
            from win_tray import WindowsTray

            agent.tray = WindowsTray(
                LOG_DIR / "tray.ico", on_open=lambda: open_console(args.ui_port),
                on_push=agent.request_push, on_telemetry=agent.request_telemetry,
                on_open_logs=lambda: os.startfile(LOG_DIR),
                on_exit=agent.shutdown,
            )

        def request_stop(signum, frame):
            agent.shutdown()

        signal.signal(signal.SIGINT, request_stop)
        signal.signal(signal.SIGTERM, request_stop)
        if hasattr(signal, "SIGBREAK"):
            signal.signal(signal.SIGBREAK, request_stop)

        server_thread.start()
        push_thread.start()
        tel_thread.start()
        kmsg_thread.start()
        try:
            if args.open_ui:
                open_console(args.ui_port)
            if agent.tray is not None:
                try:
                    agent.tray.run(agent.stop)
                except OSError as exc:
                    report(f"ERR tray: {exc}", args)
            while not agent.stop.wait(0.25):
                pass
        finally:
            agent.shutdown()
            server.shutdown()
            push_thread.join()
            tel_thread.join()
            kmsg_thread.join(timeout=3)
            with agent.push_lock:
                pass
            with agent.telemetry_lock:
                pass


def run_daemon(args):
    if args.open_ui and console_is_running(args.ui_port):
        open_console(args.ui_port)
        return 0

    pid_lock = windows_pid_lock if os.name == "nt" else posix_pid_lock
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with pid_lock(LOG_DIR / "host-agent.pid") as acquired:
            if acquired:
                serve_console(args)
            elif args.open_ui:
                open_console(args.ui_port)
    except OSError as exc:
        report(f"ERR daemon: {exc}", args)
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--db", type=Path, default=Path.home() / ".cc-switch" / "cc-switch.db")
    parser.add_argument("--interval", type=int, help="seconds between daemon pushes")
    parser.add_argument("--ui-port", type=int, default=17833, help="loopback console port")
    parser.add_argument("--open-ui", action="store_true", help="open the desktop console")
    parser.add_argument("--no-tray", action="store_true", help="run without a system tray icon")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="collect and push once (default)")
    mode.add_argument("--daemon", action="store_true", help="push continuously as a single instance")
    mode.add_argument("--dry-run", action="store_true", help="print the payload without pushing")
    parser.add_argument("--quiet", action="store_true", help="suppress status messages")
    args = parser.parse_args()
    config = load_config()
    for key in config:
        value = getattr(args, key, None)
        try:
            setattr(args, key, config[key] if value is None else config_value(key, value, minimum_interval=1))
        except ValueError as exc:
            parser.error(f"--{key}: {exc}")
    if not 1 <= args.ui_port <= 65535:
        parser.error("--ui-port must be between 1 and 65535")
    if args.open_ui and (args.once or args.dry_run):
        parser.error("--open-ui requires daemon mode")

    if args.dry_run:
        payload = collect_payload(args.db)
        print(json.dumps(payload, ensure_ascii=True, indent=2, allow_nan=False))
        return 0
    if args.daemon or args.open_ui:
        args.daemon = True
        return run_daemon(args)
    return push_once(args)


if __name__ == "__main__":
    sys.exit(main())
