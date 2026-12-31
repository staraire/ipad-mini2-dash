#!/usr/bin/env python3
"""Pure-Python shared dashboard backend daemon (ZERO PyQt6 imports).

Serves the HTTP API on port 17832 (compatible with Windows Host Agent),
fetches Open-Meteo weather (5-day), monitors battery/CPU/RAM/disk/backlight,
listens on /tmp/ipad-dash-cmd.sock for UI actions, and atomically writes
/tmp/ipad-dash-state.json for the LVGL 9.6.0 frontend.
"""
from __future__ import annotations

import calendar
import json
import os
import signal
import socket
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from dash_modules.holidays import day_holiday_info, lunar_full_text, next_major_countdown, upcoming_holidays
from dash_modules.mcp_todos import fetch_todos, load_mcp_config
from dash_modules.theme import THEMES, fmt_cost, fmt_reset_ts, fmt_tokens, get_theme

BASE_DIR = "/opt/ipad-dash"
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
SECRETS_PATH = os.path.join(BASE_DIR, "secrets.json")
TODO_REFRESH_SEC = 5 * 60
STARTUP_RETRY_SEC = 15.0
STARTUP_MAX_FAST_RETRIES = 6
STATE_PATH = "/tmp/ipad-dash-state.json"
AI_CACHE_FILE = "/tmp/ipad-dash-ai-usage.json"
TODO_CACHE_FILE = "/tmp/ipad-dash-todos.json"
PUSHED_TODO_CACHE_FILE = "/tmp/ipad-dash-pushed-todos.json"
CMD_SOCK_PATH = "/tmp/ipad-dash-cmd.sock"

def detect_backlight_dir() -> str:
    preferred = "/sys/class/backlight/backlight"
    if os.path.isfile(os.path.join(preferred, "brightness")):
        return preferred
    root = "/sys/class/backlight"
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            cand = os.path.join(root, name)
            if os.path.isfile(os.path.join(cand, "brightness")):
                return cand
    return preferred


BAT_DIR = "/sys/class/power_supply/battery"
CHARGER_ONLINE_PATH = "/sys/class/power_supply/lightning/online"
BL_DIR = detect_backlight_dir()

WEEKDAYS_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
DEFAULT_POOL_SLOTS = ("Gemini", "Claude & GPT", "Codex")
PRESET_CITIES = (
    ("南通", 32.0147, 120.8943),
    ("上海", 31.2304, 121.4737),
    ("北京", 39.9042, 116.4074),
    ("深圳", 22.5431, 114.0579),
    ("杭州", 30.2741, 120.1551),
    ("成都", 30.5728, 104.0668),
)
WMO_INFO = {
    0: ("晴", "sun"), 1: ("晴间多云", "cloud-sun"), 2: ("多云", "cloud-sun"), 3: ("阴天", "cloud"),
    45: ("雾", "fog"), 48: ("冻雾", "fog"),
    51: ("毛毛雨", "rain"), 53: ("小雨", "rain"), 55: ("中雨", "rain"),
    61: ("小雨", "rain"), 63: ("中雨", "rain"), 65: ("大雨", "showers"),
    71: ("小雪", "snow"), 73: ("中雪", "snow"), 75: ("大雪", "snow"),
    80: ("阵雨", "rain"), 81: ("强阵雨", "showers"), 82: ("暴雨", "showers"),
    95: ("雷阵雨", "bolt"), 96: ("雷阵雨冰雹", "bolt"), 99: ("强雷暴", "bolt"),
}

DEFAULT_CONFIG = {
    "theme": "stardew",
    "tz_offset": 8,
    "weather_city": "南通",
    "weather_lat": 32.0147,
    "weather_lon": 120.8943,
    "brightness_pct": 55,
    "night_brightness_pct": 20,
    "night_dim_enabled": True,
    "night_start_hour": 18,
    "night_end_hour": 7,
    "battery_limit_enabled": True,
    "charge_start": 78,
    "charge_end": 80,
    "api_port": 17832,
}


def read_text(path: str, default: str = "") -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return default


def write_text(path: str, val) -> bool:
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(str(val))
        return True
    except OSError:
        return False


def load_json(path: str, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json_atomic(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def get_wifi_ip() -> str:
    try:
        out = os.popen("busybox ip -4 addr show wlan0 2>/dev/null").read()
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("inet "):
                return line.split()[1].split("/")[0]
    except Exception:
        pass
    return "离线"


def get_mem_info():
    info = {}
    try:
        with open("/proc/meminfo", "r") as f:
            for line in f:
                p = line.split()
                if len(p) >= 2:
                    info[p[0].rstrip(":")] = int(p[1])
        total = info.get("MemTotal", 1) // 1024
        avail = info.get("MemAvailable", info.get("MemFree", 0)) // 1024
        used = max(0, total - avail)
        pct = int(round(used * 100 / max(1, total)))
        return pct, used, total
    except OSError:
        return 0, 0, 1


def get_free_storage() -> str:
    try:
        st = os.statvfs("/")
        return f"{(st.f_bavail * st.f_frsize) / (1024 ** 3):.1f}G 空"
    except OSError:
        return "--"


def get_uptime() -> str:
    try:
        sec = float(read_text("/proc/uptime", "0").split()[0])
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        return f"{h // 24}天{h % 24}时" if h >= 24 else f"{h}时{m:02d}分"
    except Exception:
        return "--"


def get_battery():
    cap = read_text(os.path.join(BAT_DIR, "capacity"), "--")
    status = read_text(os.path.join(BAT_DIR, "status"), "")
    temp_raw = read_text(os.path.join(BAT_DIR, "temp"), "")
    pwr_raw = read_text(os.path.join(BAT_DIR, "power_avg"), "")
    volt_raw = read_text(os.path.join(BAT_DIR, "voltage_now"), "")
    cyc = read_text(os.path.join(BAT_DIR, "cycle_count"), "--")
    online = read_text(CHARGER_ONLINE_PATH, "0") == "1"
    try:
        temp = f"{int(temp_raw) / 10.0:.1f}°C"
    except ValueError:
        temp = "--°C"
    try:
        pwr = f"{abs(int(pwr_raw)) / 1e6:.2f}W"
    except ValueError:
        pwr = "--W"
    try:
        volt = f"{int(volt_raw) / 1e6:.2f}V"
    except ValueError:
        volt = "--V"
    try:
        cap_i = max(0, min(100, int(cap)))
    except ValueError:
        cap_i = 0
    return cap_i, status, temp, pwr, volt, cyc, online


class Backend:
    def __init__(self):
        self.lock = threading.Lock()
        self.running = True
        self.config = dict(DEFAULT_CONFIG)
        loaded = load_json(CONFIG_PATH)
        if isinstance(loaded, dict):
            self.config.update(loaded)
        self.theme = get_theme(self.config.get("theme", "stardew"))
        self.config["theme"] = self.theme.name

        self.ai_data = load_json(AI_CACHE_FILE)
        raw_todos = load_json(PUSHED_TODO_CACHE_FILE) or load_json(TODO_CACHE_FILE)
        self.todos = self._normalize_todos(raw_todos)
        self.todo_freshness = "cached" if self.todos else "offline"
        self.todo_updated = str(raw_todos.get("updated_hhmm") or "") if isinstance(raw_todos, dict) else ""
        self.last_todo_try = 0.0
        self._todo_busy = threading.Lock()
        self.weather = None
        self.weather_freshness = "loading"
        self.last_weather_try = 0.0

        self.prev_cpu = None
        self.cpu_pct = 0
        self.cpu_hist = [4] * 28
        self.ip_str = get_wifi_ip()
        self.last_ip_check = time.monotonic()
        self.last_bl_val = None
        self.last_bl_power = None
        self.manual_sleep = False

        tz = timezone(timedelta(hours=int(self.config.get("tz_offset", 8))))
        today = datetime.now(tz).date()
        self.cal_year = today.year
        self.cal_month = today.month
        self.cal_selected = today

    def save_config(self):
        try:
            save_json_atomic(CONFIG_PATH, self.config)
        except OSError as exc:
            print(f"[backend] save_config failed: {exc}", flush=True)

    def _normalize_todos(self, raw):
        if isinstance(raw, dict):
            if "journal_items" in raw or "project_items" in raw:
                j = [x for x in (raw.get("journal_items") or []) if isinstance(x, dict)]
                p = [x for x in (raw.get("project_items") or []) if isinstance(x, dict) and not x.get("linked_in_journal")]
                items = j + p
            else:
                items = raw.get("items") or []
        elif isinstance(raw, list):
            items = raw
        else:
            items = []
        cleaned = []
        for it in items:
            if not isinstance(it, dict) or it.get("done"):
                continue
            title = str(it.get("title") or "").strip()
            if not title:
                continue
            subs = []
            for st in (it.get("subtasks") or [])[:12]:
                if isinstance(st, dict) and st.get("title"):
                    subs.append({"title": str(st["title"]).strip(), "done": bool(st.get("done"))})
            cleaned.append({
                "title": title,
                "kind": str(it.get("kind") or ("project" if it.get("total_count") else "journal")),
                "category": str(it.get("category") or "work"),
                "due": str(it.get("due") or ""),
                "done_count": int(it.get("done_count") or 0),
                "total_count": int(it.get("total_count") or 0),
                "subtasks": subs,
            })
        return cleaned

    def set_theme(self, name: str):
        t = get_theme(name)
        with self.lock:
            self.theme = t
            self.config["theme"] = t.name
        self.save_config()
        self.write_state()

    def cycle_theme(self):
        names = tuple(THEMES)
        idx = names.index(self.theme.name)
        self.set_theme(names[(idx + 1) % len(names)])

    def apply_battery_limit(self):
        if not os.path.isdir(BAT_DIR):
            return
        start_p = os.path.join(BAT_DIR, "charge_control_start_threshold")
        end_p = os.path.join(BAT_DIR, "charge_control_end_threshold")
        s, e = (
            (int(self.config.get("charge_start", 78)), int(self.config.get("charge_end", 80)))
            if self.config.get("battery_limit_enabled", True)
            else (95, 100)
        )
        if not (0 <= s < e <= 100):
            return
        try:
            cs, ce = int(read_text(start_p, "-1")), int(read_text(end_p, "100"))
        except ValueError:
            cs, ce = -1, 100
        if (cs, ce) == (s, e):
            return
        if s < ce:
            write_text(start_p, s)
            write_text(end_p, e)
        else:
            write_text(end_p, e)
            write_text(start_p, s)

    def apply_backlight(self):
        if not os.path.isdir(BL_DIR):
            return
        try:
            max_bl = int(read_text(os.path.join(BL_DIR, "max_brightness"), "255"))
        except ValueError:
            max_bl = 255
        if self.manual_sleep:
            if self.last_bl_power != "4":
                if write_text(os.path.join(BL_DIR, "bl_power"), "4"):
                    self.last_bl_power = "4"
            return
        tz = timezone(timedelta(hours=int(self.config.get("tz_offset", 8))))
        hr = datetime.now(tz).hour
        night = self.config.get("night_dim_enabled", True) and (
            hr >= int(self.config.get("night_start_hour", 18))
            or hr < int(self.config.get("night_end_hour", 7))
        )
        pct = int(self.config.get("night_brightness_pct", 20) if night else self.config.get("brightness_pct", 55))
        pct = max(20, min(100, pct))
        val = max(1, int(round(max_bl * pct / 100.0)))
        if self.last_bl_val != str(val):
            if write_text(os.path.join(BL_DIR, "brightness"), val):
                self.last_bl_val = str(val)
        if self.last_bl_power != "0":
            if write_text(os.path.join(BL_DIR, "bl_power"), "0"):
                self.last_bl_power = "0"

    def _sample_cpu(self):
        try:
            with open("/proc/stat", "r") as f:
                parts = f.readline().split()[1:]
            vals = [int(x) for x in parts[:8]]
            cur = (vals[3] + vals[4], sum(vals))
            if self.prev_cpu:
                dt = cur[1] - self.prev_cpu[1]
                if dt > 0:
                    self.cpu_pct = max(0, min(100, int(round((dt - (cur[0] - self.prev_cpu[0])) * 100 / dt))))
            self.prev_cpu = cur
            self.cpu_hist = self.cpu_hist[1:] + [self.cpu_pct]
        except Exception:
            pass

    def fetch_weather(self):
        lat = float(self.config.get("weather_lat", 32.0147))
        lon = float(self.config.get("weather_lon", 120.8943))
        city = str(self.config.get("weather_city", "南通"))
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset"
            "&timezone=auto&forecast_days=5"
        )
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(url, timeout=8) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            cur = raw.get("current") or {}
            daily = raw.get("daily") or {}
            times = daily.get("time") or []
            dcodes = daily.get("weather_code") or []
            mins = daily.get("temperature_2m_min") or []
            maxs = daily.get("temperature_2m_max") or []
            rises = daily.get("sunrise") or []
            sets = daily.get("sunset") or []
            tz = timezone(timedelta(hours=int(self.config.get("tz_offset", 8))))
            days = []
            labels = ("今天", "明天", "后天", "第4天", "第5天")
            for i in range(min(5, len(times))):
                lo = int(round(mins[i])) if i < len(mins) and mins[i] is not None else None
                hi = int(round(maxs[i])) if i < len(maxs) and maxs[i] is not None else None
                dc = int(dcodes[i]) if i < len(dcodes) and dcodes[i] is not None else 2
                ddesc, dicon = WMO_INFO.get(dc, ("多云", "cloud"))
                days.append({
                    "label": labels[i],
                    "date": str(times[i])[-5:].replace("-", "/"),
                    "desc": ddesc,
                    "icon": dicon,
                    "min": lo,
                    "max": hi,
                    "sunrise": (rises[i].split("T")[-1][:5] if i < len(rises) else "--:--"),
                    "sunset": (sets[i].split("T")[-1][:5] if i < len(sets) else "--:--"),
                })
            wcode = int(cur.get("weather_code", 0) or 0)
            cdesc, cicon = WMO_INFO.get(wcode, ("多云", "cloud"))
            wx = {
                "city": city,
                "freshness": "current",
                "temp": int(round(cur["temperature_2m"])) if cur.get("temperature_2m") is not None else None,
                "feels_like": int(round(cur["apparent_temperature"])) if cur.get("apparent_temperature") is not None else None,
                "humidity": int(round(cur["relative_humidity_2m"])) if cur.get("relative_humidity_2m") is not None else None,
                "wind_kmh": round(float(cur["wind_speed_10m"]), 1) if cur.get("wind_speed_10m") is not None else None,
                "desc": cdesc,
                "icon": cicon,
                "updated_hhmm": datetime.now(tz).strftime("%H:%M"),
                "sunrise": (rises[0].split("T")[-1][:5] if rises else "--:--"),
                "sunset": (sets[0].split("T")[-1][:5] if sets else "--:--"),
                "daily": days,
            }
            with self.lock:
                self.weather = wx
                self.weather_freshness = "current"
        except Exception as exc:
            print(f"[backend] weather fetch error: {exc}", flush=True)
            with self.lock:
                self.weather_freshness = "cached" if self.weather else "offline"

    def fetch_todos_mcp(self):
        if not self._todo_busy.acquire(blocking=False):
            return
        try:
            cfg = load_mcp_config(SECRETS_PATH)
            if not cfg:
                with self.lock:
                    self.todo_freshness = "cached" if self.todos else "offline"
                return
            tz_off = int(self.config.get("tz_offset", 8))
            snapshot = fetch_todos(cfg, tz_offset=tz_off)
            save_json_atomic(TODO_CACHE_FILE, snapshot)
            cleaned = self._normalize_todos(snapshot)
            with self.lock:
                self.todos = cleaned
                self.todo_freshness = "current"
                self.todo_updated = str(snapshot.get("updated_hhmm") or "")
            self.write_state()
            print(f"[backend] mcp todos synced: {len(cleaned)} items", flush=True)
        except Exception as exc:
            print(f"[backend] mcp todos fetch error: {exc}", flush=True)
            with self.lock:
                self.todo_freshness = "cached" if self.todos else "offline"
        finally:
            self._todo_busy.release()

    def _ai_online(self) -> bool:
        d = self.ai_data
        if not isinstance(d, dict) or not d.get("received_epoch"):
            return False
        return (time.time() - float(d["received_epoch"])) < 15 * 60

    def _build_calendar(self, today: date) -> dict:
        by_due = {}
        for it in self.todos:
            due = it.get("due")
            if due:
                by_due.setdefault(due, []).append(it["title"])

        cal = calendar.Calendar(firstweekday=0)
        days = list(cal.itermonthdates(self.cal_year, self.cal_month))
        while len(days) < 42:
            days.append(days[-1] + timedelta(days=1))
        cells = []
        for d in days[:42]:
            info = day_holiday_info(d)
            cells.append({
                "iso": d.isoformat(),
                "day": d.day,
                "in_month": (d.month == self.cal_month and d.year == self.cal_year),
                "is_today": (d == today),
                "is_selected": (d == self.cal_selected),
                "is_weekend": (d.weekday() >= 5),
                "subtitle": str(info.get("subtitle") or ""),
                "sub_kind": str(info.get("subtitle_kind") or "lunar"),
                "badge": str(info.get("badge") or ""),
                "todo_count": len(by_due.get(d.isoformat()) or []),
            })

        sel = self.cal_selected
        sinfo = day_holiday_info(sel)
        tags = []
        if sinfo.get("lunar_holiday"):
            tags.append(sinfo["lunar_holiday"])
        if sinfo.get("solar_holiday") and sinfo["solar_holiday"] != sinfo.get("lunar_holiday"):
            tags.append(sinfo["solar_holiday"])
        if sinfo.get("solar_term"):
            tags.append(f"节气:{sinfo['solar_term']}")
        if sinfo.get("badge") == "休":
            tags.append("法定休")
        elif sinfo.get("badge") == "班":
            tags.append("调休班")
        diff = (sel - today).days
        diff_lbl = "今天" if diff == 0 else (f"{diff}天后" if diff > 0 else f"{-diff}天前")

        hols = []
        for h in upcoming_holidays(today, count=4):
            hols.append({
                "name": h["name"],
                "date": h["date"].strftime("%m-%d"),
                "days": int(h["days"]),
            })

        return {
            "year": self.cal_year,
            "month": self.cal_month,
            "cells": cells,
            "selected": {
                "ym": f"{sel.year}年{sel.month}月 · 第{sel.isocalendar()[1]}周",
                "day": f"{sel.day:02d}",
                "weekday": WEEKDAYS_CN[sel.weekday()],
                "lunar": lunar_full_text(sel),
                "tags": " · ".join(tags),
                "diff_label": diff_lbl,
                "due_titles": (by_due.get(sel.isoformat()) or [])[:4],
            },
            "holidays": hols,
        }

    def build_state(self) -> dict:
        with self.lock:
            tz_off = int(self.config.get("tz_offset", 8))
            tz = timezone(timedelta(hours=tz_off))
            now = datetime.now(tz)
            d = now.date()
            hol_name, days_away = next_major_countdown(d)
            hol_text = f"今日 {hol_name} 快乐" if days_away == 0 else f"距 {hol_name} 还有 {days_away} 天"

            cap_i, bat_status, bat_temp, bat_pwr, bat_volt, bat_cyc, bat_online = get_battery()
            ram_pct, ram_used, ram_total = get_mem_info()
            t = self.theme

            ai = self.ai_data if isinstance(self.ai_data, dict) else {}
            slots = [{} for _ in DEFAULT_POOL_SLOTS]
            for idx, pool in enumerate(ai.get("quotas") or []):
                if not isinstance(pool, dict):
                    continue
                key = f"{pool.get('name', '')} {pool.get('id', '')}".lower()
                if "gemini" in key:
                    idx = 0
                elif "codex" in key:
                    idx = 2
                elif "claude" in key or "gpt" in key:
                    idx = 1
                if idx < len(slots) and not slots[idx]:
                    slots[idx] = pool
            pools_out = []
            for name, p in zip(DEFAULT_POOL_SLOTS, slots):
                p5 = p.get("remaining_5h_pct")
                pw = p.get("remaining_weekly_pct")
                pools_out.append({
                    "name": name,
                    "source": str(p.get("source") or ("—" if p else "待接入")),
                    "p5": int(round(float(p5))) if p5 is not None else -1,
                    "pw": int(round(float(pw))) if pw is not None else -1,
                    "reset_5h": fmt_reset_ts(p.get("reset_5h_epoch"), tz_off),
                    "reset_w": fmt_reset_ts(p.get("reset_weekly_epoch"), tz_off, include_date=True),
                })

            windows_raw = ai.get("windows") or {}
            windows_out = {}
            for wk in ("today", "7d", "30d"):
                wobj = windows_raw.get(wk) or {}
                tools_out = []
                for tl in (wobj.get("tools") or [])[:5]:
                    if isinstance(tl, dict):
                        tools_out.append({
                            "name": str(tl.get("name") or "—"),
                            "tokens": fmt_tokens(tl.get("total_tokens")),
                            "reqs": int(tl.get("requests") or 0),
                        })
                daily_out = []
                for di in (wobj.get("daily") or [])[:14]:
                    if isinstance(di, dict):
                        lbl = str(di.get("label") or di.get("date") or di.get("day") or "")[-5:]
                        tok_k = int(round(float(di.get("total_tokens") or di.get("tokens") or 0) / 1000.0))
                        daily_out.append({"label": lbl, "tokens_k": max(0, tok_k)})
                windows_out[wk] = {
                    "total_tokens": fmt_tokens(wobj.get("total_tokens")),
                    "requests": int(wobj.get("requests") or 0),
                    "cost": fmt_cost(wobj.get("cost_usd")),
                    "input": fmt_tokens(wobj.get("input")),
                    "output": fmt_tokens(wobj.get("output")),
                    "cache_read": fmt_tokens(wobj.get("cache_read")),
                    "cache_write": fmt_tokens(wobj.get("cache_write")),
                    "inp_n": int(wobj.get("input") or 0),
                    "out_n": int(wobj.get("output") or 0),
                    "cr_n": int(wobj.get("cache_read") or 0),
                    "cw_n": int(wobj.get("cache_write") or 0),
                    "inp_k": int(round(float(wobj.get("input") or 0) / 1000.0)),
                    "out_k": int(round(float(wobj.get("output") or 0) / 1000.0)),
                    "cr_k": int(round(float(wobj.get("cache_read") or 0) / 1000.0)),
                    "cw_k": int(round(float(wobj.get("cache_write") or 0) / 1000.0)),
                    "daily": daily_out,
                    "tools": tools_out,
                }
            ai_upd = ""
            if ai.get("received_epoch"):
                try:
                    ai_upd = datetime.fromtimestamp(float(ai["received_epoch"]), tz).strftime("%H:%M")
                except Exception:
                    pass

            wx = self.weather or {
                "city": str(self.config.get("weather_city", "南通")),
                "freshness": self.weather_freshness,
                "temp": None, "feels_like": None, "humidity": None, "wind_kmh": None,
                "desc": "读取中", "icon": "cloud", "updated_hhmm": "", "sunrise": "--:--", "sunset": "--:--",
                "daily": [{"label": lbl, "date": "--/--", "desc": "--", "icon": "cloud",
                           "min": None, "max": None, "sunrise": "--:--", "sunset": "--:--"}
                          for lbl in ("今天", "明天", "后天", "第4天", "第5天")],
            }
            sc = "充电中" if bat_status == "Charging" else ("已插线未充" if bat_online else "未插线")
            lim = f"{self.config.get('charge_start', 78)}%->{self.config.get('charge_end', 80)}%" if self.config.get("battery_limit_enabled", True) else "未限制"

            return {
                "ts": time.time(),
                "theme": {
                    "name": t.name, "title": t.title, "style": t.style, "wallpaper": t.wallpaper,
                    "bg": t.bg, "card": t.card, "inner": t.inner, "border": t.border, "track": t.track,
                    "text": t.text, "muted": t.muted, "dim": t.dim,
                    "sky": t.sky, "purple": t.purple, "green": t.green, "amber": t.amber, "red": t.red,
                },
                "themes_list": [{"name": k, "title": v.title} for k, v in THEMES.items()],
                "settings": {
                    "brightness_pct": int(self.config.get("brightness_pct", 55)),
                    "night_dim_enabled": bool(self.config.get("night_dim_enabled", True)),
                    "battery_limit_enabled": bool(self.config.get("battery_limit_enabled", True)),
                    "sleep": bool(self.manual_sleep),
                },
                "clock": {
                    "hh": now.strftime("%H"), "mm": now.strftime("%M"), "ss": now.strftime("%S"),
                    "date": f"{now.year}年{now.month}月{now.day}日",
                    "weekday": WEEKDAYS_CN[now.weekday()],
                    "lunar": lunar_full_text(d),
                    "holiday": hol_text, "hol_name": hol_name, "hol_days": int(days_away), "hol_urgent": days_away <= 7,
                    "tz_label": f"{'北京时间' if tz_off == 8 else '本地时间'} · UTC{tz_off:+d}",
                    "sunrise": wx.get("sunrise", "--:--"), "sunset": wx.get("sunset", "--:--"),
                },
                "weather": wx,
                "preset_cities": [{"name": n, "lat": la, "lon": lo} for n, la, lo in PRESET_CITIES],
                "ai": {
                    "online": self._ai_online(),
                    "updated": ai_upd,
                    "pools": pools_out,
                    "today_tokens": windows_out["today"]["total_tokens"],
                    "today_reqs": windows_out["today"]["requests"],
                    "windows": windows_out,
                },
                "todos": self.todos[:24],
                "todo_count": len(self.todos),
                "todo_freshness": self.todo_freshness,
                "todo_updated": self.todo_updated,
                "device": {
                    "ip": self.ip_str, "temp": bat_temp, "bat_pct": cap_i,
                    "bat_charging": bat_status == "Charging", "bat_online": bat_online,
                    "power": f"{sc} · {bat_pwr}", "voltage": bat_volt, "cycles": f"{bat_cyc} 次",
                    "limit": lim, "mem_pct": ram_pct, "mem_text": f"{ram_used}M",
                    "mem_full": f"{ram_used}/{ram_total}M", "disk": get_free_storage(),
                    "cpu_pct": self.cpu_pct, "cpu_hist": list(self.cpu_hist), "uptime": get_uptime(),
                },
                "calendar": self._build_calendar(d),
            }

    def write_state(self):
        try:
            save_json_atomic(STATE_PATH, self.build_state())
        except OSError as exc:
            print(f"[backend] write_state failed: {exc}", flush=True)

    def health_state(self):
        with self.lock:
            return {
                "ok": True,
                "backend": "lvgl",
                "theme": self.theme.name,
                "city": self.config.get("weather_city", "南通"),
                "weather_freshness": self.weather_freshness,
                "weather_temp": (self.weather or {}).get("temp"),
                "ai_usage_online": self._ai_online(),
                "ai_last_push": (self.ai_data or {}).get("received_epoch") if isinstance(self.ai_data, dict) else None,
                "quota_pools": len((self.ai_data or {}).get("quotas") or []) if isinstance(self.ai_data, dict) else 0,
                "todo_freshness": self.todo_freshness,
                "todo_count": len(self.todos),
            }

    def handle_cmd(self, cmd_obj: dict):
        action = cmd_obj.get("cmd", "")
        if action == "cycle_theme":
            self.cycle_theme()
        elif action == "set_theme" and cmd_obj.get("theme"):
            self.set_theme(str(cmd_obj["theme"]))
        elif action == "refresh_weather":
            threading.Thread(target=self._refresh_weather_now, daemon=True).start()
        elif action == "refresh_todos":
            threading.Thread(target=self.fetch_todos_mcp, daemon=True).start()
        elif action == "set_city" and cmd_obj.get("city"):
            with self.lock:
                self.config["weather_city"] = str(cmd_obj["city"])
                if cmd_obj.get("lat") is not None:
                    self.config["weather_lat"] = float(cmd_obj["lat"])
                if cmd_obj.get("lon") is not None:
                    self.config["weather_lon"] = float(cmd_obj["lon"])
            self.save_config()
            threading.Thread(target=self._refresh_weather_now, daemon=True).start()
        elif action == "set_brightness" and cmd_obj.get("pct") is not None:
            pct = max(20, min(100, int(cmd_obj["pct"])))
            with self.lock:
                self.config["brightness_pct"] = pct
            self.save_config()
            self.apply_backlight()
            self.write_state()
        elif action == "toggle_night_dim":
            with self.lock:
                self.config["night_dim_enabled"] = not bool(self.config.get("night_dim_enabled", True))
            self.save_config()
            self.apply_backlight()
            self.write_state()
        elif action == "toggle_battery_limit":
            with self.lock:
                self.config["battery_limit_enabled"] = not bool(self.config.get("battery_limit_enabled", True))
            self.save_config()
            self.apply_battery_limit()
            self.write_state()
        elif action == "sleep_toggle":
            self.manual_sleep = not self.manual_sleep
            self.apply_backlight()
            self.write_state()
        elif action == "cal_shift":
            delta = int(cmd_obj.get("delta") or 0)
            m = self.cal_month + delta
            y = self.cal_year
            while m < 1:
                m += 12
                y -= 1
            while m > 12:
                m -= 12
                y += 1
            self.cal_year, self.cal_month = y, m
            self.write_state()
        elif action == "cal_today":
            tz = timezone(timedelta(hours=int(self.config.get("tz_offset", 8))))
            td = datetime.now(tz).date()
            self.cal_year, self.cal_month, self.cal_selected = td.year, td.month, td
            self.write_state()
        elif action == "cal_select" and cmd_obj.get("iso"):
            try:
                sd = date.fromisoformat(str(cmd_obj["iso"]))
                self.cal_selected, self.cal_year, self.cal_month = sd, sd.year, sd.month
                self.write_state()
            except ValueError:
                pass

    def _refresh_weather_now(self):
        self.fetch_weather()
        self.write_state()

    def start_cmd_socket(self):
        if os.path.exists(CMD_SOCK_PATH):
            try:
                os.unlink(CMD_SOCK_PATH)
            except OSError:
                pass
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        srv.bind(CMD_SOCK_PATH)
        os.chmod(CMD_SOCK_PATH, 0o666)
        srv.settimeout(0.5)

        def loop():
            while self.running:
                try:
                    data = srv.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    obj = json.loads(data.decode("utf-8"))
                    if isinstance(obj, dict):
                        self.handle_cmd(obj)
                except Exception:
                    pass
            srv.close()

        threading.Thread(target=loop, daemon=True).start()

    def start_http(self):
        backend = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _send(self, code: int, obj: dict):
                raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _read_json(self):
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length <= 0:
                    return {}
                return json.loads(self.rfile.read(length).decode("utf-8"))

            def do_GET(self):
                path = urllib.parse.urlparse(self.path).path
                if path == "/v1/health":
                    self._send(200, backend.health_state())
                    return
                if path == "/v1/todos":
                    with backend.lock:
                        self._send(200, {"ok": True, "items": backend.todos})
                    return
                self._send(404, {"ok": False, "error": "not found"})

            def do_PUT(self):
                path = urllib.parse.urlparse(self.path).path
                try:
                    body = self._read_json()
                except Exception:
                    self._send(400, {"ok": False, "error": "invalid json"})
                    return
                if path == "/v1/theme":
                    name = str(body.get("theme") or "")
                    if name not in THEMES:
                        self._send(400, {"ok": False, "error": "unknown theme"})
                        return
                    backend.set_theme(name)
                    self._send(200, {"ok": True, "theme": name})
                    return
                if path == "/v1/ai-usage":
                    body["received_epoch"] = time.time()
                    with backend.lock:
                        backend.ai_data = body
                    save_json_atomic(AI_CACHE_FILE, body)
                    backend.write_state()
                    self._send(200, {"ok": True})
                    return
                if path == "/v1/todos":
                    cleaned = backend._normalize_todos(body)
                    tz = timezone(timedelta(hours=int(backend.config.get("tz_offset", 8))))
                    with backend.lock:
                        backend.todos = cleaned
                        backend.todo_freshness = "current"
                        backend.todo_updated = datetime.now(tz).strftime("%H:%M")
                    save_json_atomic(PUSHED_TODO_CACHE_FILE, cleaned)
                    backend.write_state()
                    self._send(200, {"ok": True, "count": len(cleaned)})
                    return
                if path == "/v1/weather/city":
                    city = str(body.get("city") or "").strip()
                    if city:
                        with backend.lock:
                            backend.config["weather_city"] = city
                            if body.get("lat") is not None:
                                backend.config["weather_lat"] = float(body["lat"])
                            if body.get("lon") is not None:
                                backend.config["weather_lon"] = float(body["lon"])
                        backend.save_config()
                        threading.Thread(target=backend._refresh_weather_now, daemon=True).start()
                    self._send(200, {"ok": True})
                    return
                self._send(404, {"ok": False, "error": "not found"})

        port = int(self.config.get("api_port", 17832))
        srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f"[backend] HTTP listening on :{port}", flush=True)

    def run(self):
        self.apply_battery_limit()
        self.apply_backlight()
        self.start_cmd_socket()
        self.start_http()
        self.write_state()
        threading.Thread(target=self._refresh_weather_now, daemon=True).start()
        self.last_weather_try = time.monotonic()
        threading.Thread(target=self.fetch_todos_mcp, daemon=True).start()
        self.last_todo_try = time.monotonic()

        weather_fast_retries = 0
        todo_fast_retries = 0
        while self.running:
            self._sample_cpu()
            now_m = time.monotonic()
            if now_m - self.last_ip_check >= 15.0:
                self.last_ip_check = now_m
                self.ip_str = get_wifi_ip()
                self.apply_backlight()
                self.apply_battery_limit()
            with self.lock:
                w_ready = self.weather_freshness == "current"
                t_ready = self.todo_freshness == "current"
            w_interval = (
                STARTUP_RETRY_SEC
                if (not w_ready and weather_fast_retries < STARTUP_MAX_FAST_RETRIES)
                else 20 * 60
            )
            if now_m - self.last_weather_try >= w_interval:
                self.last_weather_try = now_m
                if not w_ready and weather_fast_retries < STARTUP_MAX_FAST_RETRIES:
                    weather_fast_retries += 1
                threading.Thread(target=self._refresh_weather_now, daemon=True).start()
            t_interval = (
                STARTUP_RETRY_SEC
                if (not t_ready and todo_fast_retries < STARTUP_MAX_FAST_RETRIES)
                else TODO_REFRESH_SEC
            )
            if now_m - self.last_todo_try >= t_interval:
                self.last_todo_try = now_m
                if not t_ready and todo_fast_retries < STARTUP_MAX_FAST_RETRIES:
                    todo_fast_retries += 1
                threading.Thread(target=self.fetch_todos_mcp, daemon=True).start()
            self.write_state()
            time.sleep(1.0)


def main():
    b = Backend()
    signal.signal(signal.SIGTERM, lambda s, f: setattr(b, "running", False))
    signal.signal(signal.SIGINT, lambda s, f: setattr(b, "running", False))
    b.run()


if __name__ == "__main__":
    main()
