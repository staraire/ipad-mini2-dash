"""Open-Meteo weather fetcher (no API key required) with background worker."""
import json
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from PyQt6.QtCore import QObject, pyqtSignal

from .theme import C_AMBER, C_DIM, C_MUTED, C_PURPLE, C_SKY, C_TEXT

PRESET_CITIES = [
    ("南通", 32.0147, 120.8943),
    ("上海", 31.2304, 121.4737),
    ("南京", 32.0603, 118.7969),
    ("苏州", 31.2989, 120.5853),
    ("北京", 39.9042, 116.4074),
    ("杭州", 30.2741, 120.1551),
]

PRESET_MAP = {name: (lat, lon) for name, lat, lon in PRESET_CITIES}

WEEKDAYS_SHORT = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# WMO weather interpretation codes -> (Chinese label, qtawesome icon, accent color)
WMO_MAP = {
    0: ("晴", "fa5s.sun", C_AMBER),
    1: ("晴朗", "fa5s.sun", C_AMBER),
    2: ("多云", "fa5s.cloud-sun", C_SKY),
    3: ("阴天", "fa5s.cloud", C_MUTED),
    45: ("雾", "fa5s.smog", C_DIM),
    48: ("冻雾", "fa5s.smog", C_DIM),
    51: ("毛毛雨", "fa5s.cloud-rain", C_SKY),
    53: ("小雨", "fa5s.cloud-rain", C_SKY),
    55: ("细雨", "fa5s.cloud-rain", C_SKY),
    56: ("冻毛雨", "fa5s.cloud-rain", C_SKY),
    57: ("冻雨", "fa5s.cloud-rain", C_SKY),
    61: ("小雨", "fa5s.cloud-rain", C_SKY),
    63: ("中雨", "fa5s.cloud-showers-heavy", C_SKY),
    65: ("大雨", "fa5s.cloud-showers-heavy", C_SKY),
    66: ("冻雨", "fa5s.cloud-rain", C_SKY),
    67: ("强冻雨", "fa5s.cloud-showers-heavy", C_SKY),
    71: ("小雪", "fa5s.snowflake", C_TEXT),
    73: ("中雪", "fa5s.snowflake", C_TEXT),
    75: ("大雪", "fa5s.snowflake", C_TEXT),
    77: ("雪粒", "fa5s.snowflake", C_TEXT),
    80: ("阵雨", "fa5s.cloud-sun-rain", C_SKY),
    81: ("中阵雨", "fa5s.cloud-showers-heavy", C_SKY),
    82: ("强阵雨", "fa5s.cloud-showers-heavy", C_SKY),
    85: ("阵雪", "fa5s.snowflake", C_TEXT),
    86: ("强阵雪", "fa5s.snowflake", C_TEXT),
    95: ("雷暴", "fa5s.bolt", C_PURPLE),
    96: ("雷冰雹", "fa5s.bolt", C_PURPLE),
    99: ("强雷暴", "fa5s.bolt", C_PURPLE),
}


def wmo_info(code):
    try:
        c = int(code)
    except (TypeError, ValueError):
        return ("未知", "fa5s.cloud", C_MUTED)
    return WMO_MAP.get(c, ("多云", "fa5s.cloud", C_MUTED))


def _http_get_json(url: str, timeout: int = 10):
    req = urllib.request.Request(url, headers={"User-Agent": "ipad-mini2-dash/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw)


def geocode_city(name: str, timeout: int = 8):
    if not name or not name.strip():
        return None
    q = urllib.parse.quote(name.strip())
    url = f"https://geocoding-api.open-meteo.com/v1/search?name={q}&count=1&language=zh"
    data = _http_get_json(url, timeout=timeout)
    results = data.get("results") or []
    if not results:
        return None
    r = results[0]
    resolved_name = r.get("name") or name.strip()
    return (resolved_name, float(r["latitude"]), float(r["longitude"]))


def _short_hm(iso_str: str) -> str:
    if not iso_str or "T" not in iso_str:
        return "—"
    return iso_str.split("T", 1)[1][:5]


def fetch_weather(city: str, lat=None, lon=None, tz_offset: int = 8, timeout: int = 10) -> dict:
    city = (city or "南通").strip()
    if lat is None or lon is None:
        if city in PRESET_MAP:
            lat, lon = PRESET_MAP[city]
        else:
            geo = geocode_city(city, timeout=min(timeout, 8))
            if not geo:
                raise ValueError(f"未找到城市: {city}")
            city, lat, lon = geo

    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={float(lat):.4f}&longitude={float(lon):.4f}"
        f"&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
        f"&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset"
        f"&timezone=auto&forecast_days=5"
    )
    data = _http_get_json(url, timeout=timeout)
    cur = data.get("current") or {}
    daily_raw = data.get("daily") or {}

    code = cur.get("weather_code")
    desc, icon, color = wmo_info(code)

    dates = daily_raw.get("time") or []
    d_codes = daily_raw.get("weather_code") or []
    d_max = daily_raw.get("temperature_2m_max") or []
    d_min = daily_raw.get("temperature_2m_min") or []
    d_sr = daily_raw.get("sunrise") or []
    d_ss = daily_raw.get("sunset") or []

    daily = []
    for i, dstr in enumerate(dates[:5]):
        dc = d_codes[i] if i < len(d_codes) else None
        ddesc, dicon, dcolor = wmo_info(dc)
        label = "今天" if i == 0 else ("明天" if i == 1 else dstr[5:])
        try:
            dt_obj = datetime.strptime(dstr, "%Y-%m-%d")
            wk = WEEKDAYS_SHORT[dt_obj.weekday()]
            if i >= 2:
                label = wk
        except Exception:
            wk = ""
        daily.append({
            "date": dstr,
            "label": label,
            "weekday": wk,
            "code": dc,
            "desc": ddesc,
            "icon": dicon,
            "color": dcolor,
            "min": round(d_min[i]) if i < len(d_min) and d_min[i] is not None else None,
            "max": round(d_max[i]) if i < len(d_max) and d_max[i] is not None else None,
            "sunrise": _short_hm(d_sr[i]) if i < len(d_sr) else "—",
            "sunset": _short_hm(d_ss[i]) if i < len(d_ss) else "—",
        })

    tz = timezone(timedelta(hours=int(tz_offset)))
    now_dt = datetime.now(tz)
    return {
        "city": city,
        "lat": float(lat),
        "lon": float(lon),
        "temp": round(cur["temperature_2m"]) if cur.get("temperature_2m") is not None else None,
        "feels_like": round(cur["apparent_temperature"]) if cur.get("apparent_temperature") is not None else None,
        "humidity": int(round(cur["relative_humidity_2m"])) if cur.get("relative_humidity_2m") is not None else None,
        "wind_kmh": round(cur["wind_speed_10m"], 1) if cur.get("wind_speed_10m") is not None else None,
        "code": code,
        "desc": desc,
        "icon": icon,
        "color": color,
        "today_min": daily[0]["min"] if daily else None,
        "today_max": daily[0]["max"] if daily else None,
        "sunrise": daily[0]["sunrise"] if daily else "—",
        "sunset": daily[0]["sunset"] if daily else "—",
        "daily": daily,
        "updated_epoch": time.time(),
        "updated_hhmm": now_dt.strftime("%H:%M"),
        "freshness": "current",
    }


class WeatherWorker(QObject):
    """Non-blocking Open-Meteo weather fetcher with in-memory cache."""

    weather_updated = pyqtSignal(dict)
    weather_error = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._busy = False
        self.last_snapshot = None

    def fetch_async(self, city: str, lat=None, lon=None, tz_offset: int = 8):
        with self._lock:
            if self._busy:
                return
            self._busy = True

        def _run():
            try:
                snap = fetch_weather(city, lat, lon, tz_offset=tz_offset)
                self.last_snapshot = snap
                self.weather_updated.emit(snap)
            except Exception as e:
                if self.last_snapshot and self.last_snapshot.get("city") == (city or "").strip():
                    cached = dict(self.last_snapshot)
                    cached["freshness"] = "cached"
                    cached["error"] = str(e)
                    self.last_snapshot = cached
                    self.weather_updated.emit(cached)
                self.weather_error.emit(str(e))
            finally:
                with self._lock:
                    self._busy = False

        threading.Thread(target=_run, daemon=True).start()
