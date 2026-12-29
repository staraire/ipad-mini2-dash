#!/usr/bin/env python3
"""
iPad mini 2 (j85) 2K Dark Bento Dashboard — PyQt6 (Qt 6 linuxfb + evdevtouch)

Run on iPad via OpenRC service (/etc/init.d/ipad-dash):
  QT_QPA_PLATFORM=linuxfb:fb=/dev/fb0
  QT_QPA_GENERIC_PLUGINS=evdevtouch:/dev/input/event1
  QT_QPA_FB_HIDECURSOR=1

Run locally on desktop for preview:
  python src/dash_qt.py --desktop
"""
import glob
import json
import os
import select
import signal
import struct
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

try:
    import qtawesome as qta
except Exception:
    qta = None

from dash_modules.http_api import (
    AI_CACHE_FILE,
    TODO_CACHE_FILE,
    DashApiBridge,
    DashApiServer,
    load_tmp_json,
)
from dash_modules.theme import (
    APP_QSS,
    C_AMBER,
    C_BG,
    C_DIM,
    C_GREEN,
    C_MUTED,
    C_PURPLE,
    C_RED,
    C_SKY,
    C_TEXT,
    fmt_cost,
    fmt_reset_ts,
    fmt_tokens,
    quota_color,
)
from dash_modules.weather import PRESET_CITIES, WeatherWorker
from dash_modules.widgets import (
    BatteryWidget,
    ClickableCard,
    MiniBarChartWidget,
    QuotaBarWidget,
    RingGauge,
    SparklineWidget,
    StackedBarWidget,
    ToggleSwitch,
)

DESKTOP_MODE = ("--desktop" in sys.argv) or (os.name == "nt")

BASE_DIR = os.path.dirname(SCRIPT_DIR) if DESKTOP_MODE else "/opt/ipad-dash"
CONFIG_PATH = os.path.join(BASE_DIR, ".desktop-config.json" if DESKTOP_MODE else "config.json")
BAT_DIR = "/sys/class/power_supply/battery"
CHARGER_ONLINE_PATH = "/sys/class/power_supply/lightning/online"
KEY_DEV = "/dev/input/event0"
BL_DIRS = sorted(glob.glob("/sys/class/backlight/*")) if not DESKTOP_MODE else []
BL_DIR = BL_DIRS[0] if BL_DIRS else None

WEEKDAYS_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

DEFAULT_CONFIG = {
    "brightness_pct": 55,
    "night_auto_off": True,
    "night_start": 23,
    "night_end": 7,
    "touch_wake": True,
    "battery_limit_enabled": True,
    "charge_start": 70,
    "charge_end": 80,
    "tz_offset": 8,
    "weather_city": "南通",
    "weather_lat": 32.0147,
    "weather_lon": 120.8943,
    "ai_offline_timeout_sec": 900,
    "api_port": 17832,
    "pc_monitor_url": "",
    "custom_plugins": [],
}

DEFAULT_POOL_SLOTS = ("Gemini", "Claude & GPT", "Codex")


def read_text(path, default=""):
    try:
        with open(path, "r") as f:
            return f.read().strip()
    except OSError:
        return default


def write_text(path, val):
    try:
        with open(path, "w") as f:
            f.write(str(val))
        return True
    except OSError:
        return False


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    upgraded = False
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
    except Exception:
        pass
    if not str(cfg.get("weather_city") or "").strip():
        cfg["weather_city"] = "南通"
        cfg["weather_lat"] = 32.0147
        cfg["weather_lon"] = 120.8943
        upgraded = True
    if upgraded:
        try:
            save_config(cfg)
        except Exception:
            pass
    return cfg


def save_config(cfg):
    os.makedirs(BASE_DIR, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_PATH)


def get_wifi_ip():
    if DESKTOP_MODE:
        return "PREVIEW"
    try:
        out = os.popen("busybox ip -4 addr show wlan0 2>/dev/null").read()
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("inet "):
                return line.split()[1].split("/")[0]
    except Exception:
        pass
    return "离线"


def get_battery_info():
    if not os.path.isdir(BAT_DIR):
        return "96", "Not charging", "32.1°C", "0.00W", "312", "4.20V", True
    cap = read_text(os.path.join(BAT_DIR, "capacity"), "--")
    status = read_text(os.path.join(BAT_DIR, "status"), "")
    temp_raw = read_text(os.path.join(BAT_DIR, "temp"), "")
    pwr_raw = read_text(os.path.join(BAT_DIR, "power_avg"), "")
    volt_raw = read_text(os.path.join(BAT_DIR, "voltage_now"), "")
    cyc = read_text(os.path.join(BAT_DIR, "cycle_count"), "--")
    online = (read_text(CHARGER_ONLINE_PATH, "0") == "1")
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
    return cap, status, temp, pwr, cyc, volt, online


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
        return 22, 210, 952


def get_free_storage():
    if DESKTOP_MODE:
        return "8.1G 空"
    try:
        st = os.statvfs("/")
        free_gb = (st.f_bavail * st.f_frsize) / (1024 ** 3)
        return f"{free_gb:.1f}G 空"
    except OSError:
        return "--"


def get_uptime():
    try:
        sec = float(read_text("/proc/uptime", "0").split()[0])
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        return f"{h // 24}天{h % 24}时" if h >= 24 else f"{h}时{m:02d}分"
    except Exception:
        return "预览模式" if DESKTOP_MODE else "--"


def fmt_rate(bps):
    return f"{bps / 1048576:.1f} MB/s" if bps >= 1048576 else f"{bps / 1024:.0f} KB/s"


def set_pill_style(label: QLabel, text: str, obj_name: str):
    label.setText(text)
    if label.objectName() != obj_name:
        label.setObjectName(obj_name)
        label.style().unpolish(label)
        label.style().polish(label)


def render_qta_icon(label: QLabel, icon_name: str, color_hex: str, size_px: int, fallback: str = ""):
    if qta is not None and icon_name:
        try:
            ic = qta.icon(icon_name, color=color_hex)
            label.setPixmap(ic.pixmap(QSize(size_px, size_px)))
            label.setText("")
            return
        except Exception:
            pass
    label.setPixmap(QLabel().pixmap())
    label.setText(fallback)


class SystemSampler:
    def __init__(self):
        self.prev_cpu = None
        self.prev_net = None
        self.prev_t = time.monotonic()
        self.cpu_pct = 0
        self.net_down = 0.0
        self.net_up = 0.0
        self.cpu_hist = [4] * 30

    def _read_cpu(self):
        try:
            with open("/proc/stat", "r") as f:
                parts = f.readline().split()[1:]
            vals = [int(x) for x in parts[:8]]
            return vals[3] + vals[4], sum(vals)
        except Exception:
            return None

    def _read_net(self):
        try:
            with open("/proc/net/dev", "r") as f:
                for line in f:
                    if "wlan0:" in line:
                        p = line.split(":", 1)[1].split()
                        return int(p[0]), int(p[8])
        except Exception:
            pass
        return None

    def tick(self):
        now = time.monotonic()
        dt = max(0.2, now - self.prev_t)
        self.prev_t = now
        c = self._read_cpu()
        if c and self.prev_cpu:
            dtot = c[1] - self.prev_cpu[1]
            if dtot > 0:
                self.cpu_pct = max(0, min(100, int(round((dtot - (c[0] - self.prev_cpu[0])) * 100 / dtot))))
        self.prev_cpu = c
        self.cpu_hist = self.cpu_hist[1:] + [self.cpu_pct]
        n = self._read_net()
        if n and self.prev_net:
            self.net_down = max(0, n[0] - self.prev_net[0]) / dt
            self.net_up = max(0, n[1] - self.prev_net[1]) / dt
        self.prev_net = n


class KeyWatcher(QObject):
    wake_requested = pyqtSignal()
    power_toggled = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        if DESKTOP_MODE:
            return
        self._thread.start()

    def stop(self):
        self._running = False

    def _loop(self):
        EV_KEY = 0x01
        KEY_HOME = 102
        KEY_POWER = 116
        fmt = "llHHi"
        sz = struct.calcsize(fmt)
        try:
            fd = os.open(KEY_DEV, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return
        try:
            while self._running:
                r, _, _ = select.select([fd], [], [], 0.5)
                if not r:
                    continue
                try:
                    data = os.read(fd, sz * 8)
                except OSError:
                    continue
                for off in range(0, len(data) - (len(data) % sz), sz):
                    _, _, et, code, val = struct.unpack_from(fmt, data, off)
                    if et == EV_KEY and val == 1:
                        if code == KEY_HOME:
                            self.wake_requested.emit()
                        elif code == KEY_POWER:
                            self.power_toggled.emit()
        finally:
            os.close(fd)


class WakeEventFilter(QObject):
    """Consume the first touch/press when screen is sleeping so it only wakes."""

    def __init__(self, window):
        super().__init__()
        self.window = window

    def eventFilter(self, obj, event):
        if self.window.screen_is_off and event.type() in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonRelease,
            QEvent.Type.TouchBegin,
            QEvent.Type.TouchEnd,
        ):
            if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.TouchBegin):
                self.window.wake_screen()
            return True
        return False


class DashboardWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("CentralWidget")
        self.setFixedSize(2048, 1536)
        self.config = load_config()
        if not DESKTOP_MODE:
            try:
                save_config(self.config)
            except Exception:
                pass

        self.sampler = SystemSampler()
        self.sampler.tick()
        self.manual_sleep = False
        self.screen_is_off = False
        self.drawer_open = False
        self.active_overlay = None
        self.ai_period = "today"
        self.last_ip_check = 0.0
        self.ip_str = get_wifi_ip()

        # Runtime state (kept in memory / tmpfs only, 0 periodic NAND writes)
        self.weather_data = None
        self.ai_data = load_tmp_json(AI_CACHE_FILE)
        self.todos = load_tmp_json(TODO_CACHE_FILE)
        if not isinstance(self.todos, list):
            self.todos = []

        if not DESKTOP_MODE:
            self.setCursor(Qt.CursorShape.BlankCursor)
        self.apply_backlight()
        self.apply_battery_limit()

        self._build_ui()
        self._build_overlays()
        self._build_drawer()

        # Weather worker (background thread)
        self.weather_worker = WeatherWorker(self)
        self.weather_worker.weather_updated.connect(self._on_weather_updated)
        self.weather_worker.weather_error.connect(self._on_weather_error)

        # HTTP API server (receives /v1/ai-usage, /v1/weather/city, /v1/todos)
        self.api_bridge = DashApiBridge(self)
        self.api_bridge.ai_usage_received.connect(self._on_ai_usage_received)
        self.api_bridge.city_change_requested.connect(self._on_city_change_requested)
        self.api_bridge.todos_received.connect(self._on_todos_received)
        self.api_server = DashApiServer(
            int(self.config.get("api_port", 17832)),
            self.api_bridge,
            self._health_state,
        )
        self.api_server.start()

        # Timers
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(500)

        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self.update_stats)
        self.stats_timer.start(2000)

        self.weather_timer = QTimer(self)
        self.weather_timer.timeout.connect(self.refresh_weather)
        self.weather_timer.start(20 * 60 * 1000)

        self.update_clock()
        self.update_stats()
        self._render_ai_card()
        self._render_todo_card()
        self._update_city_buttons()

        # Delay initial weather fetch slightly so UI renders immediately
        QTimer.singleShot(800, self.refresh_weather)

        # Hardware Home / Power key watcher
        self.keys = KeyWatcher()
        self.keys.wake_requested.connect(self.wake_screen)
        self.keys.power_toggled.connect(self.toggle_power)
        self.keys.start()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _tz_offset(self) -> int:
        return int(self.config.get("tz_offset", 8))

    def _ai_is_online(self) -> bool:
        if not isinstance(self.ai_data, dict):
            return False
        ts = self.ai_data.get("received_epoch")
        if not ts:
            return False
        timeout = int(self.config.get("ai_offline_timeout_sec", 900))
        return (time.time() - float(ts)) <= timeout

    def _health_state(self) -> dict:
        quotas = (self.ai_data or {}).get("quotas") if isinstance(self.ai_data, dict) else None
        return {
            "city": self.config.get("weather_city", "南通"),
            "weather_freshness": (self.weather_data or {}).get("freshness", "loading"),
            "weather_temp": (self.weather_data or {}).get("temp"),
            "ai_usage_online": self._ai_is_online(),
            "ai_last_push": (self.ai_data or {}).get("received_epoch"),
            "quota_pools": len(quotas) if isinstance(quotas, list) else 0,
            "todo_count": len(self.todos),
        }

    # ------------------------------------------------------------------
    # Main UI (12-column, 2-row Dark Bento)
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(60, 44, 60, 52)
        root.setSpacing(30)

        # Top Bar
        top = QHBoxLayout()
        top.setSpacing(24)
        badge = QLabel("DASHBOARD")
        badge.setObjectName("BadgePill")
        top.addWidget(badge)

        self.ip_label = QLabel(self.ip_str)
        self.ip_label.setObjectName("IpLabel")
        top.addWidget(self.ip_label)
        top.addStretch(1)

        self.bat_widget = BatteryWidget()
        top.addWidget(self.bat_widget)

        self.gear_btn = QPushButton()
        self.gear_btn.setObjectName("GearBtn")
        self.gear_btn.setFixedSize(76, 76)
        if qta is not None:
            try:
                self.gear_btn.setIcon(qta.icon("fa5s.cog", color=C_TEXT))
                self.gear_btn.setIconSize(QSize(38, 38))
            except Exception:
                self.gear_btn.setText("⚙")
        else:
            self.gear_btn.setText("⚙")
        self.gear_btn.clicked.connect(self.open_drawer)
        top.addWidget(self.gear_btn)
        root.addLayout(top)

        # Main Grid
        self.grid_container = QWidget()
        grid = QGridLayout(self.grid_container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(30)

        # ---- Row 1 Left (7 cols): Big Clock ----
        clock_card = QFrame()
        clock_card.setObjectName("Card")
        cc = QVBoxLayout(clock_card)
        cc.setContentsMargins(52, 42, 52, 42)
        cc_top = QHBoxLayout()
        tz_lbl = QLabel(f"北京时间 · UTC+{self._tz_offset()}")
        tz_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:28px;")
        self.weekday_lbl = QLabel("星期一")
        self.weekday_lbl.setStyleSheet(f"color:{C_SKY}; font-size:28px; font-weight:600;")
        cc_top.addWidget(tz_lbl)
        cc_top.addStretch(1)
        cc_top.addWidget(self.weekday_lbl)
        cc.addLayout(cc_top)
        cc.addStretch(1)

        hm_row = QHBoxLayout()
        hm_row.setSpacing(8)
        self.hh_lbl = QLabel("00")
        self.colon_lbl = QLabel(":")
        self.mm_lbl = QLabel("00")
        self.ss_lbl = QLabel("00")
        big_style = f"font-family:'DejaVu Sans Mono',monospace; font-weight:700; font-size:168px; color:{C_TEXT};"
        self.hh_lbl.setStyleSheet(big_style)
        self.mm_lbl.setStyleSheet(big_style)
        self.colon_lbl.setStyleSheet(
            f"font-family:'DejaVu Sans Mono',monospace; font-weight:700; font-size:158px; color:{C_SKY}; padding-bottom:18px;"
        )
        self.ss_lbl.setStyleSheet(
            f"font-family:'DejaVu Sans Mono',monospace; font-weight:700; font-size:70px; color:{C_SKY}; padding-left:14px; padding-top:80px;"
        )
        hm_row.addWidget(self.hh_lbl)
        hm_row.addWidget(self.colon_lbl)
        hm_row.addWidget(self.mm_lbl)
        hm_row.addWidget(self.ss_lbl)
        hm_row.addStretch(1)
        cc.addLayout(hm_row)
        cc.addStretch(1)

        self.date_lbl = QLabel("2026年12月29日")
        self.date_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:34px;")
        cc.addWidget(self.date_lbl)
        grid.addWidget(clock_card, 0, 0, 1, 7)

        # ---- Row 1 Right (5 cols): Weather Card (Clickable) ----
        weather_card = ClickableCard("CardAlt")
        weather_card.clicked.connect(lambda: self.open_overlay("weather"))
        wc = QVBoxLayout(weather_card)
        wc.setContentsMargins(46, 40, 46, 38)
        wc.setSpacing(14)

        wc_top = QHBoxLayout()
        self.wx_title_lbl = QLabel(f"天气 · {self.config.get('weather_city', '南通')}")
        self.wx_title_lbl.setStyleSheet(f"color:{C_TEXT}; font-size:30px; font-weight:600;")
        self.wx_pill = QLabel("更新中")
        self.wx_pill.setObjectName("PillCached")
        wc_top.addWidget(self.wx_title_lbl)
        wc_top.addStretch(1)
        wc_top.addWidget(self.wx_pill)
        wc.addLayout(wc_top)
        wc.addStretch(1)

        wmid = QHBoxLayout()
        wmid.setSpacing(18)
        self.wx_icon_lbl = QLabel()
        self.wx_icon_lbl.setFixedSize(96, 96)
        self.wx_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        render_qta_icon(self.wx_icon_lbl, "fa5s.cloud-sun", C_SKY, 84, "☀")
        wmid.addWidget(self.wx_icon_lbl)

        self.wx_temp_lbl = QLabel("--°")
        self.wx_temp_lbl.setStyleSheet(
            f"font-family:'DejaVu Sans Mono',monospace; font-weight:700; font-size:112px; color:{C_TEXT};"
        )
        wmid.addWidget(self.wx_temp_lbl)

        wdesc_col = QVBoxLayout()
        wdesc_col.setSpacing(4)
        self.wx_desc_lbl = QLabel("读取中")
        self.wx_desc_lbl.setStyleSheet(f"color:{C_TEXT}; font-size:34px; font-weight:600;")
        self.wx_updated_lbl = QLabel("Open-Meteo")
        self.wx_updated_lbl.setStyleSheet(f"color:{C_DIM}; font-size:21px;")
        wdesc_col.addStretch(1)
        wdesc_col.addWidget(self.wx_desc_lbl)
        wdesc_col.addWidget(self.wx_updated_lbl)
        wdesc_col.addStretch(1)
        wmid.addLayout(wdesc_col)
        wmid.addStretch(1)
        wc.addLayout(wmid)

        self.wx_meta_lbl = QLabel("体感 --° · 湿度 --% · 风速 -- km/h")
        self.wx_meta_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:24px;")
        wc.addWidget(self.wx_meta_lbl)
        wc.addStretch(1)

        wc_bot = QHBoxLayout()
        self.wx_range_lbl = QLabel("今日 --° ~ --°")
        self.wx_range_lbl.setStyleSheet(f"color:{C_TEXT}; font-family:'DejaVu Sans Mono',monospace; font-size:24px;")
        wx_hint = QLabel("预报与城市 ›")
        wx_hint.setStyleSheet(f"color:{C_SKY}; font-size:24px; font-weight:600;")
        wc_bot.addWidget(self.wx_range_lbl)
        wc_bot.addStretch(1)
        wc_bot.addWidget(wx_hint)
        wc.addLayout(wc_bot)
        grid.addWidget(weather_card, 0, 7, 1, 5)

        # ---- Row 2 Left (5 cols): AI 5h & Weekly Quota + Usage (Clickable) ----
        ai_card = ClickableCard("Card")
        ai_card.clicked.connect(lambda: self.open_overlay("ai"))
        ac = QVBoxLayout(ai_card)
        ac.setContentsMargins(42, 34, 42, 32)
        ac.setSpacing(14)

        ac_top = QHBoxLayout()
        ai_title = QLabel("AI 额度 & 用量")
        ai_title.setStyleSheet(f"color:{C_TEXT}; font-size:29px; font-weight:600;")
        self.ai_status_pill = QLabel("主机离线")
        self.ai_status_pill.setObjectName("PillOffline")
        ac_top.addWidget(ai_title)
        ac_top.addStretch(1)
        ac_top.addWidget(self.ai_status_pill)
        ac.addLayout(ac_top)

        # 3 quota pool rows (Gemini, Claude & GPT, Codex)
        self.ai_quota_container = QWidget()
        ql = QVBoxLayout(self.ai_quota_container)
        ql.setContentsMargins(0, 6, 0, 4)
        ql.setSpacing(16)
        self.ai_pool_rows = []
        for slot_name in DEFAULT_POOL_SLOTS:
            row = QHBoxLayout()
            row.setSpacing(12)
            name_lbl = QLabel(slot_name)
            name_lbl.setFixedWidth(165)
            name_lbl.setStyleSheet(f"color:{C_TEXT}; font-size:23px; font-weight:600;")
            row.addWidget(name_lbl)

            tag_5h = QLabel("5h")
            tag_5h.setFixedWidth(36)
            tag_5h.setStyleSheet(f"color:{C_DIM}; font-size:19px;")
            bar_5h = QuotaBarWidget(14)
            pct_5h = QLabel("--")
            pct_5h.setFixedWidth(62)
            pct_5h.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            pct_5h.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:21px; font-weight:700;")

            tag_wk = QLabel("周")
            tag_wk.setFixedWidth(28)
            tag_wk.setStyleSheet(f"color:{C_DIM}; font-size:19px;")
            bar_wk = QuotaBarWidget(14)
            pct_wk = QLabel("--")
            pct_wk.setFixedWidth(62)
            pct_wk.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            pct_wk.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:21px; font-weight:700;")

            row.addWidget(tag_5h)
            row.addWidget(bar_5h, 1)
            row.addWidget(pct_5h)
            row.addSpacing(8)
            row.addWidget(tag_wk)
            row.addWidget(bar_wk, 1)
            row.addWidget(pct_wk)
            ql.addLayout(row)
            self.ai_pool_rows.append((name_lbl, bar_5h, pct_5h, bar_wk, pct_wk))
        ac.addWidget(self.ai_quota_container)

        self.ai_empty_lbl = QLabel("等待主机推送 5h / 周额度数据")
        self.ai_empty_lbl.setStyleSheet(f"color:{C_DIM}; font-size:22px;")
        ac.addWidget(self.ai_empty_lbl)
        ac.addStretch(1)

        # Bottom summary: today tokens + stacked bar + detail hint
        self.ai_tok_bar = StackedBarWidget(14)
        ac.addWidget(self.ai_tok_bar)

        ac_bot = QHBoxLayout()
        self.ai_tok_summary = QLabel("今日 — · — 次")
        self.ai_tok_summary.setStyleSheet(f"color:{C_MUTED}; font-family:'DejaVu Sans Mono',monospace; font-size:22px;")
        ai_hint = QLabel("明细 ›")
        ai_hint.setStyleSheet(f"color:{C_PURPLE}; font-size:23px; font-weight:600;")
        ac_bot.addWidget(self.ai_tok_summary)
        ac_bot.addStretch(1)
        ac_bot.addWidget(ai_hint)
        ac.addLayout(ac_bot)
        grid.addWidget(ai_card, 1, 0, 1, 5)

        # ---- Row 2 Middle (4 cols): Todo Board (Reserved) ----
        todo_card = QFrame()
        todo_card.setObjectName("CardReserved")
        tdc = QVBoxLayout(todo_card)
        tdc.setContentsMargins(40, 34, 40, 32)
        tdc.setSpacing(14)

        td_top = QHBoxLayout()
        td_title = QLabel("待办事项")
        td_title.setStyleSheet(f"color:{C_TEXT}; font-size:29px; font-weight:600;")
        self.td_pill = QLabel("预留")
        self.td_pill.setObjectName("PillReserved")
        td_top.addWidget(td_title)
        td_top.addStretch(1)
        td_top.addWidget(self.td_pill)
        tdc.addLayout(td_top)

        self.todo_body = QVBoxLayout()
        self.todo_body.setSpacing(12)
        tdc.addLayout(self.todo_body, 1)

        td_bot = QHBoxLayout()
        td_hint = QLabel("接口已预留 · /v1/todos")
        td_hint.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:19px;")
        td_bot.addWidget(td_hint)
        td_bot.addStretch(1)
        tdc.addLayout(td_bot)
        grid.addWidget(todo_card, 1, 5, 1, 4)

        # ---- Row 2 Right (3 cols): Device Status (Clickable) ----
        stat_card = ClickableCard("Card")
        stat_card.clicked.connect(lambda: self.open_overlay("device"))
        sc = QVBoxLayout(stat_card)
        sc.setContentsMargins(36, 34, 36, 32)
        sc.setSpacing(12)

        sc_top = QHBoxLayout()
        stitle = QLabel("本机状态")
        stitle.setStyleSheet(f"color:{C_TEXT}; font-size:29px; font-weight:600;")
        sc_top.addWidget(stitle)
        sc_top.addStretch(1)
        sc.addLayout(sc_top)
        sc.addSpacing(4)

        self.stat_labels = {}
        for key, label, color in (
            ("temp", "温度", C_GREEN),
            ("bat", "电量", C_TEXT),
            ("mem", "内存", C_TEXT),
            ("disk", "存储", C_TEXT),
            ("up", "运行", C_MUTED),
        ):
            row = QHBoxLayout()
            lk = QLabel(label)
            lk.setStyleSheet(f"color:{C_MUTED}; font-size:24px;")
            lv = QLabel("--")
            lv.setStyleSheet(f"color:{color}; font-family:'DejaVu Sans Mono',monospace; font-size:24px;")
            row.addWidget(lk)
            row.addStretch(1)
            row.addWidget(lv)
            sc.addLayout(row)
            self.stat_labels[key] = lv

        sc.addStretch(1)
        sc_bot = QHBoxLayout()
        self.dev_cpu_mini = QLabel("CPU --%")
        self.dev_cpu_mini.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:20px;")
        dev_hint = QLabel("趋势 ›")
        dev_hint.setStyleSheet(f"color:{C_SKY}; font-size:22px; font-weight:600;")
        sc_bot.addWidget(self.dev_cpu_mini)
        sc_bot.addStretch(1)
        sc_bot.addWidget(dev_hint)
        sc.addLayout(sc_bot)
        grid.addWidget(stat_card, 1, 9, 1, 3)

        grid.setRowStretch(0, 11)
        grid.setRowStretch(1, 9)
        for col in range(12):
            grid.setColumnStretch(col, 1)
        root.addWidget(self.grid_container, 1)

    # ------------------------------------------------------------------
    # Detail Overlays
    # ------------------------------------------------------------------
    def _make_overlay_shell(self, title: str, accent_color: str):
        ov = QFrame(self)
        ov.setObjectName("DetailOverlay")
        ov.hide()
        lay = QVBoxLayout(ov)
        lay.setContentsMargins(60, 44, 60, 52)
        lay.setSpacing(28)

        hdr = QHBoxLayout()
        hdr.setSpacing(24)
        back_btn = QPushButton("‹ 返回")
        back_btn.setObjectName("BackBtn")
        back_btn.clicked.connect(self.close_overlay)
        hdr.addWidget(back_btn)

        t_lbl = QLabel(title)
        t_lbl.setStyleSheet(f"color:{accent_color}; font-size:40px; font-weight:700;")
        hdr.addWidget(t_lbl)
        hdr.addStretch(1)
        lay.addLayout(hdr)
        return ov, lay, hdr, t_lbl

    def _build_overlays(self):
        self._build_weather_overlay()
        self._build_ai_overlay()
        self._build_device_overlay()

    def _build_weather_overlay(self):
        ov, lay, hdr, self.wx_ov_title = self._make_overlay_shell("天气预报", C_SKY)
        self.wx_ov_pill = QLabel("更新中")
        self.wx_ov_pill.setObjectName("PillCached")
        hdr.addWidget(self.wx_ov_pill)

        ref_btn = QPushButton("立即刷新")
        ref_btn.setObjectName("ActionBtn")
        ref_btn.clicked.connect(self.refresh_weather)
        hdr.addWidget(ref_btn)

        # Current summary card
        cur_card = QFrame()
        cur_card.setObjectName("CardAlt")
        cl = QHBoxLayout(cur_card)
        cl.setContentsMargins(48, 36, 48, 36)
        cl.setSpacing(32)
        self.wx_ov_icon = QLabel()
        self.wx_ov_icon.setFixedSize(120, 120)
        self.wx_ov_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        render_qta_icon(self.wx_ov_icon, "fa5s.cloud-sun", C_SKY, 108, "☀")
        cl.addWidget(self.wx_ov_icon)

        self.wx_ov_temp = QLabel("--°C")
        self.wx_ov_temp.setStyleSheet(
            f"font-family:'DejaVu Sans Mono',monospace; font-size:108px; font-weight:700; color:{C_TEXT};"
        )
        cl.addWidget(self.wx_ov_temp)

        mid_col = QVBoxLayout()
        mid_col.setSpacing(8)
        self.wx_ov_desc = QLabel("读取中")
        self.wx_ov_desc.setStyleSheet(f"font-size:38px; font-weight:700; color:{C_TEXT};")
        self.wx_ov_meta = QLabel("体感 --° · 湿度 --% · 风速 -- km/h")
        self.wx_ov_meta.setStyleSheet(f"font-size:26px; color:{C_MUTED};")
        self.wx_ov_sun = QLabel("日出 — · 日落 —")
        self.wx_ov_sun.setStyleSheet(f"font-size:24px; color:{C_DIM};")
        mid_col.addWidget(self.wx_ov_desc)
        mid_col.addWidget(self.wx_ov_meta)
        mid_col.addWidget(self.wx_ov_sun)
        cl.addLayout(mid_col, 1)
        lay.addWidget(cur_card)

        # 5-day forecast strip
        fc_row = QHBoxLayout()
        fc_row.setSpacing(22)
        self.wx_fc_cards = []
        for _ in range(5):
            fc = QFrame()
            fc.setObjectName("SubCard")
            fl = QVBoxLayout(fc)
            fl.setContentsMargins(24, 26, 24, 26)
            fl.setSpacing(14)
            dl = QLabel("--")
            dl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dl.setStyleSheet(f"color:{C_MUTED}; font-size:26px; font-weight:600;")
            ic = QLabel()
            ic.setFixedHeight(72)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ds = QLabel("--")
            ds.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ds.setStyleSheet(f"color:{C_TEXT}; font-size:24px;")
            rg = QLabel("--° / --°")
            rg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            rg.setStyleSheet(f"color:{C_SKY}; font-family:'DejaVu Sans Mono',monospace; font-size:24px; font-weight:700;")
            fl.addWidget(dl)
            fl.addWidget(ic)
            fl.addWidget(ds)
            fl.addWidget(rg)
            fc_row.addWidget(fc, 1)
            self.wx_fc_cards.append((dl, ic, ds, rg))
        lay.addLayout(fc_row, 1)

        # City switcher
        city_card = QFrame()
        city_card.setObjectName("Card")
        ccl = QVBoxLayout(city_card)
        ccl.setContentsMargins(36, 26, 36, 26)
        ccl.setSpacing(18)
        ct_lbl = QLabel("快捷切换城市（也支持 PUT /v1/weather/city 设置任意城市）")
        ct_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:24px;")
        ccl.addWidget(ct_lbl)
        crow = QHBoxLayout()
        crow.setSpacing(18)
        self.wx_ov_city_btns = {}
        for name, lat, lon in PRESET_CITIES:
            btn = QPushButton(name)
            btn.setObjectName("CityBtn")
            btn.clicked.connect(lambda checked=False, n=name, la=lat, lo=lon: self.select_city(n, la, lo))
            crow.addWidget(btn, 1)
            self.wx_ov_city_btns[name] = btn
        ccl.addLayout(crow)
        lay.addWidget(city_card)

        self.weather_overlay = ov

    def _build_ai_overlay(self):
        ov, lay, hdr, _ = self._make_overlay_shell("AI 额度 & 用量明细", C_PURPLE)
        self.ai_ov_status = QLabel("主机离线")
        self.ai_ov_status.setObjectName("PillOffline")
        hdr.addWidget(self.ai_ov_status)

        # Offline banner
        self.ai_offline_banner = QFrame()
        self.ai_offline_banner.setObjectName("DetailBannerOffline")
        bl = QHBoxLayout(self.ai_offline_banner)
        bl.setContentsMargins(28, 14, 28, 14)
        self.ai_offline_banner_lbl = QLabel("Windows 主机当前离线，等待推送数据。")
        self.ai_offline_banner_lbl.setStyleSheet(f"color:{C_AMBER}; font-size:24px;")
        bl.addWidget(self.ai_offline_banner_lbl)
        bl.addStretch(1)
        lay.addWidget(self.ai_offline_banner)

        # Section 1: 5h & Weekly quota pool cards
        pools_row = QHBoxLayout()
        pools_row.setSpacing(24)
        self.ai_ov_pools = []
        for slot_name in DEFAULT_POOL_SLOTS:
            pc = QFrame()
            pc.setObjectName("Card")
            pl = QVBoxLayout(pc)
            pl.setContentsMargins(32, 24, 32, 24)
            pl.setSpacing(14)

            phead = QHBoxLayout()
            pname = QLabel(slot_name)
            pname.setStyleSheet(f"color:{C_TEXT}; font-size:28px; font-weight:700;")
            psrc = QLabel("—")
            psrc.setStyleSheet(f"color:{C_DIM}; font-size:20px;")
            phead.addWidget(pname)
            phead.addStretch(1)
            phead.addWidget(psrc)
            pl.addLayout(phead)

            # 5h row
            r5 = QHBoxLayout()
            l5 = QLabel("5 小时剩余")
            l5.setStyleSheet(f"color:{C_MUTED}; font-size:22px;")
            v5 = QLabel("--")
            v5.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:26px; font-weight:700;")
            r5.addWidget(l5)
            r5.addStretch(1)
            r5.addWidget(v5)
            pl.addLayout(r5)
            b5 = QuotaBarWidget(18)
            pl.addWidget(b5)
            rs5 = QLabel("重置时间：—")
            rs5.setStyleSheet(f"color:{C_DIM}; font-size:19px;")
            pl.addWidget(rs5)

            # Weekly row
            rw = QHBoxLayout()
            lw = QLabel("每周剩余")
            lw.setStyleSheet(f"color:{C_MUTED}; font-size:22px;")
            vw = QLabel("--")
            vw.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:26px; font-weight:700;")
            rw.addWidget(lw)
            rw.addStretch(1)
            rw.addWidget(vw)
            pl.addLayout(rw)
            bw = QuotaBarWidget(18)
            pl.addWidget(bw)
            rsw = QLabel("重置时间：—")
            rsw.setStyleSheet(f"color:{C_DIM}; font-size:19px;")
            pl.addWidget(rsw)

            pools_row.addWidget(pc, 1)
            self.ai_ov_pools.append((pname, psrc, v5, b5, rs5, vw, bw, rsw))
        lay.addLayout(pools_row)

        # Section 2: Token Usage (Period tabs + Summary + Bar Chart + Tool List)
        tok_card = QFrame()
        tok_card.setObjectName("Card")
        tl = QVBoxLayout(tok_card)
        tl.setContentsMargins(36, 28, 36, 28)
        tl.setSpacing(18)

        tab_row = QHBoxLayout()
        tab_row.setSpacing(14)
        tt_lbl = QLabel("Token 用量统计")
        tt_lbl.setStyleSheet(f"color:{C_TEXT}; font-size:28px; font-weight:700;")
        tab_row.addWidget(tt_lbl)
        tab_row.addStretch(1)
        self.ai_tab_btns = {}
        for key, label in (("today", "今日"), ("7d", "7 天"), ("30d", "30 天")):
            tb = QPushButton(label)
            tb.setObjectName("TabBtnActive" if key == "today" else "TabBtn")
            tb.clicked.connect(lambda checked=False, k=key: self._select_ai_period(k))
            tab_row.addWidget(tb)
            self.ai_tab_btns[key] = tb
        tl.addLayout(tab_row)

        # Metrics row
        mrow = QHBoxLayout()
        mrow.setSpacing(28)
        self.ai_ov_total = self._make_kv_chip("总 Token", "—", C_TEXT)
        self.ai_ov_reqs = self._make_kv_chip("请求次数", "—", C_SKY)
        self.ai_ov_cost = self._make_kv_chip("预估费用", "—", C_GREEN)
        mrow.addWidget(self.ai_ov_total[0], 1)
        mrow.addWidget(self.ai_ov_reqs[0], 1)
        mrow.addWidget(self.ai_ov_cost[0], 1)
        tl.addLayout(mrow)

        self.ai_ov_stack = StackedBarWidget(22)
        tl.addWidget(self.ai_ov_stack)

        leg_row = QHBoxLayout()
        leg_row.setSpacing(28)
        self.ai_ov_leg = {}
        for key, label, col in (
            ("input", "输入", C_SKY),
            ("output", "输出", C_PURPLE),
            ("cache_read", "缓读", C_GREEN),
            ("cache_write", "缓写", C_AMBER),
        ):
            ll = QLabel(f"● {label} —")
            ll.setStyleSheet(f"color:{col}; font-family:'DejaVu Sans Mono',monospace; font-size:21px;")
            leg_row.addWidget(ll)
            self.ai_ov_leg[key] = (ll, label)
        leg_row.addStretch(1)
        tl.addLayout(leg_row)

        bot_split = QHBoxLayout()
        bot_split.setSpacing(28)
        self.ai_ov_chart = MiniBarChartWidget(C_PURPLE)
        self.ai_ov_chart.setMinimumHeight(210)
        bot_split.addWidget(self.ai_ov_chart, 3)

        self.ai_ov_tools_box = QVBoxLayout()
        self.ai_ov_tools_box.setSpacing(10)
        tools_wrap = QWidget()
        tools_wrap.setLayout(self.ai_ov_tools_box)
        bot_split.addWidget(tools_wrap, 2)
        tl.addLayout(bot_split, 1)

        lay.addWidget(tok_card, 1)
        self.ai_overlay = ov

    def _make_kv_chip(self, title: str, val: str, color: str):
        box = QFrame()
        box.setObjectName("SubCard")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(24, 14, 24, 14)
        bl.setSpacing(4)
        lk = QLabel(title)
        lk.setStyleSheet(f"color:{C_MUTED}; font-size:20px;")
        lv = QLabel(val)
        lv.setStyleSheet(f"color:{color}; font-family:'DejaVu Sans Mono',monospace; font-size:32px; font-weight:700;")
        bl.addWidget(lk)
        bl.addWidget(lv)
        return box, lv

    def _build_device_overlay(self):
        ov, lay, _, _ = self._make_overlay_shell("本机状态与趋势", C_SKY)

        top_row = QHBoxLayout()
        top_row.setSpacing(28)

        # Gauges card
        gc = QFrame()
        gc.setObjectName("Card")
        gl = QVBoxLayout(gc)
        gl.setContentsMargins(36, 30, 36, 30)
        gt = QLabel("实时资源占用")
        gt.setStyleSheet(f"color:{C_MUTED}; font-size:26px; font-weight:600;")
        gl.addWidget(gt)
        rings = QHBoxLayout()
        self.ov_cpu_ring = RingGauge("CPU", C_SKY)
        self.ov_ram_ring = RingGauge("RAM", C_PURPLE)
        rings.addWidget(self.ov_cpu_ring)
        rings.addWidget(self.ov_ram_ring)
        gl.addLayout(rings, 1)
        top_row.addWidget(gc, 1)

        # Sparkline card
        spc = QFrame()
        spc.setObjectName("Card")
        sl = QVBoxLayout(spc)
        sl.setContentsMargins(36, 30, 36, 30)
        sh = QHBoxLayout()
        st = QLabel("CPU 负载趋势（近 60 秒）")
        st.setStyleSheet(f"color:{C_MUTED}; font-size:26px; font-weight:600;")
        self.ov_cpu_pct = QLabel("0%")
        self.ov_cpu_pct.setStyleSheet(f"color:{C_SKY}; font-family:'DejaVu Sans Mono',monospace; font-size:28px; font-weight:700;")
        sh.addWidget(st)
        sh.addStretch(1)
        sh.addWidget(self.ov_cpu_pct)
        sl.addLayout(sh)
        self.ov_spark = SparklineWidget()
        self.ov_spark.setMinimumHeight(240)
        sl.addWidget(self.ov_spark, 1)
        nr = QHBoxLayout()
        self.ov_net_down = QLabel("↓ 0 KB/s")
        self.ov_net_up = QLabel("↑ 0 KB/s")
        self.ov_net_down.setStyleSheet(f"color:{C_MUTED}; font-family:'DejaVu Sans Mono',monospace; font-size:24px;")
        self.ov_net_up.setStyleSheet(f"color:{C_MUTED}; font-family:'DejaVu Sans Mono',monospace; font-size:24px;")
        nr.addWidget(self.ov_net_down)
        nr.addStretch(1)
        nr.addWidget(self.ov_net_up)
        sl.addLayout(nr)
        top_row.addWidget(spc, 1)
        lay.addLayout(top_row, 3)

        # Hardware details card
        hwc = QFrame()
        hwc.setObjectName("Card")
        hwl = QGridLayout(hwc)
        hwl.setContentsMargins(42, 30, 42, 30)
        hwl.setSpacing(22)
        self.ov_hw_vals = {}
        specs = [
            ("power", "电源状态", C_GREEN),
            ("voltage", "电池电压", C_TEXT),
            ("cycles", "循环次数", C_TEXT),
            ("limit", "充电阈值", C_SKY),
            ("mem", "内存占用", C_PURPLE),
            ("disk", "根分区剩余", C_TEXT),
        ]
        for idx, (k, label, col) in enumerate(specs):
            box, lv = self._make_kv_chip(label, "--", col)
            hwl.addWidget(box, idx // 3, idx % 3)
            self.ov_hw_vals[k] = lv
        lay.addWidget(hwc, 2)

        self.device_overlay = ov

    def _overlay_map(self):
        return {
            "weather": self.weather_overlay,
            "ai": self.ai_overlay,
            "device": self.device_overlay,
        }

    def open_overlay(self, name: str):
        ov = self._overlay_map().get(name)
        if not ov:
            return
        self.close_overlay()
        self.active_overlay = name
        ov.setGeometry(0, 0, self.width(), self.height())
        ov.show()
        ov.raise_()
        if name == "ai":
            self._render_ai_overlay()
        elif name == "weather":
            self._render_weather_overlay()
        elif name == "device":
            self._render_device_overlay()

    def close_overlay(self):
        for ov in self._overlay_map().values():
            ov.hide()
        self.active_overlay = None

    # ------------------------------------------------------------------
    # Settings Drawer
    # ------------------------------------------------------------------
    def _build_drawer(self):
        self.backdrop = QWidget(self)
        self.backdrop.setStyleSheet("background-color: rgba(0, 0, 0, 145);")
        self.backdrop.hide()
        self.backdrop.mousePressEvent = lambda e: self.close_drawer()

        self.drawer_w = 820
        self.drawer = QFrame(self)
        self.drawer.setObjectName("Drawer")
        self.drawer.hide()

        dl = QVBoxLayout(self.drawer)
        dl.setContentsMargins(36, 42, 36, 36)
        dl.setSpacing(24)

        hdr = QHBoxLayout()
        htxt = QVBoxLayout()
        htitle = QLabel("系统设置")
        htitle.setStyleSheet(f"font-size:42px; font-weight:700; color:{C_TEXT};")
        hsub = QLabel("PyQt6 模块化控制台 · config.json")
        hsub.setStyleSheet(f"font-size:24px; color:{C_DIM};")
        htxt.addWidget(htitle)
        htxt.addWidget(hsub)
        hdr.addLayout(htxt)
        hdr.addStretch(1)
        done_btn = QPushButton("完成")
        done_btn.setObjectName("DoneBtn")
        done_btn.clicked.connect(self.close_drawer)
        hdr.addWidget(done_btn)
        dl.addLayout(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 8, 0)
        il.setSpacing(22)

        # Section 1: Backlight & Sleep
        sec1 = QFrame()
        sec1.setObjectName("DrawerSection")
        s1 = QVBoxLayout(sec1)
        s1.setContentsMargins(32, 26, 32, 28)
        s1.setSpacing(20)
        t1 = QLabel("屏幕与背光策略")
        t1.setStyleSheet(f"color:{C_SKY}; font-size:28px; font-weight:600;")
        s1.addWidget(t1)

        self.slider_lbl = QLabel(f"日间亮度：{self.config.get('brightness_pct', 55)}%")
        self.slider_lbl.setStyleSheet(f"color:{C_TEXT}; font-size:28px;")
        s1.addWidget(self.slider_lbl)

        self.bright_slider = QSlider(Qt.Orientation.Horizontal)
        self.bright_slider.setRange(15, 100)
        self.bright_slider.setValue(int(self.config.get("brightness_pct", 55)))
        self.bright_slider.setMinimumHeight(56)
        self.bright_slider.valueChanged.connect(self._on_brightness_changed)
        self.bright_slider.sliderReleased.connect(self._on_brightness_released)
        s1.addWidget(self.bright_slider)

        nrow = QHBoxLayout()
        nl = QLabel(f"夜间自动息屏 ({self.config['night_start']}:00-{self.config['night_end']:02d}:00)")
        nl.setStyleSheet(f"color:{C_TEXT}; font-size:26px;")
        self.night_sw = ToggleSwitch(self.config.get("night_auto_off", True))
        self.night_sw.toggled.connect(self._on_night_toggled)
        nrow.addWidget(nl)
        nrow.addStretch(1)
        nrow.addWidget(self.night_sw)
        s1.addLayout(nrow)
        il.addWidget(sec1)

        # Section 2: Weather City
        sec_wx = QFrame()
        sec_wx.setObjectName("DrawerSection")
        swx = QVBoxLayout(sec_wx)
        swx.setContentsMargins(32, 24, 32, 26)
        swx.setSpacing(16)
        twx = QLabel("天气城市（Open-Meteo）")
        twx.setStyleSheet(f"color:{C_SKY}; font-size:28px; font-weight:600;")
        swx.addWidget(twx)
        cgrid = QGridLayout()
        cgrid.setSpacing(14)
        self.drawer_city_btns = {}
        for idx, (name, lat, lon) in enumerate(PRESET_CITIES):
            b = QPushButton(name)
            b.setObjectName("CityBtn")
            b.clicked.connect(lambda checked=False, n=name, la=lat, lo=lon: self.select_city(n, la, lo))
            cgrid.addWidget(b, idx // 3, idx % 3)
            self.drawer_city_btns[name] = b
        swx.addLayout(cgrid)
        il.addWidget(sec_wx)

        # Section 3: Battery Protection
        sec2 = QFrame()
        sec2.setObjectName("DrawerSection")
        s2 = QVBoxLayout(sec2)
        s2.setContentsMargins(32, 26, 32, 28)
        s2.setSpacing(18)
        t2 = QLabel("电池保护（硬件阈值）")
        t2.setStyleSheet(f"color:{C_GREEN}; font-size:28px; font-weight:600;")
        s2.addWidget(t2)
        brow = QHBoxLayout()
        bl = QLabel("70% 恢复 → 80% 停充")
        bl.setStyleSheet(f"color:{C_TEXT}; font-size:26px;")
        self.bat_sw = ToggleSwitch(self.config.get("battery_limit_enabled", True))
        self.bat_sw.toggled.connect(self._on_bat_toggled)
        brow.addWidget(bl)
        brow.addStretch(1)
        brow.addWidget(self.bat_sw)
        s2.addLayout(brow)
        il.addWidget(sec2)

        # Section 4: Modules overview
        sec3 = QFrame()
        sec3.setObjectName("DrawerSection")
        s3 = QVBoxLayout(sec3)
        s3.setContentsMargins(32, 24, 32, 26)
        s3.setSpacing(14)
        t3 = QLabel("数据接口状态（端口 17832）")
        t3.setStyleSheet(f"color:{C_AMBER}; font-size:26px; font-weight:600;")
        s3.addWidget(t3)
        for name, state in (
            ("天气预报 (Open-Meteo)", "已启用"),
            ("AI 5h/周额度 (PUT /v1/ai-usage)", "已就绪"),
            ("待办事项 (PUT /v1/todos)", "预留"),
        ):
            r = QHBoxLayout()
            lk = QLabel(name)
            lk.setStyleSheet(f"color:{C_TEXT}; font-size:24px;")
            lv = QLabel(state)
            lv.setStyleSheet(f"color:{C_DIM}; font-size:22px;")
            r.addWidget(lk)
            r.addStretch(1)
            r.addWidget(lv)
            s3.addLayout(r)
        il.addWidget(sec3)

        sleep_btn = QPushButton("立即息屏（轻触任意位置唤醒）")
        sleep_btn.setObjectName("SleepBtn")
        sleep_btn.clicked.connect(self.sleep_now)
        il.addWidget(sleep_btn)
        il.addStretch(1)

        scroll.setWidget(inner)
        dl.addWidget(scroll, 1)

        self.anim = QPropertyAnimation(self.drawer, b"geometry", self)
        self.anim.setDuration(220)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.finished.connect(self._on_anim_done)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.backdrop.setGeometry(0, 0, self.width(), self.height())
        if self.drawer_open:
            self.drawer.setGeometry(self.width() - self.drawer_w, 0, self.drawer_w, self.height())
        else:
            self.drawer.setGeometry(self.width(), 0, self.drawer_w, self.height())
        for ov in self._overlay_map().values():
            ov.setGeometry(0, 0, self.width(), self.height())

    def open_drawer(self):
        if self.drawer_open:
            return
        self.drawer_open = True
        self.backdrop.show()
        self.backdrop.raise_()
        self.drawer.show()
        self.drawer.raise_()
        self.anim.stop()
        self.anim.setStartValue(QRect(self.width(), 0, self.drawer_w, self.height()))
        self.anim.setEndValue(QRect(self.width() - self.drawer_w, 0, self.drawer_w, self.height()))
        self.anim.start()

    def close_drawer(self):
        if not self.drawer_open:
            return
        self.drawer_open = False
        self.anim.stop()
        self.anim.setStartValue(self.drawer.geometry())
        self.anim.setEndValue(QRect(self.width(), 0, self.drawer_w, self.height()))
        self.anim.start()

    def _on_anim_done(self):
        if not self.drawer_open:
            self.drawer.hide()
            self.backdrop.hide()

    # ------------------------------------------------------------------
    # Weather handlers
    # ------------------------------------------------------------------
    def _update_city_buttons(self):
        cur = str(self.config.get("weather_city", "南通")).strip()
        for mapping in (self.wx_ov_city_btns, self.drawer_city_btns):
            for name, btn in mapping.items():
                obj = "CityBtnActive" if name == cur else "CityBtn"
                if btn.objectName() != obj:
                    btn.setObjectName(obj)
                    btn.style().unpolish(btn)
                    btn.style().polish(btn)

    def select_city(self, city: str, lat=None, lon=None):
        self.config["weather_city"] = city
        self.config["weather_lat"] = lat
        self.config["weather_lon"] = lon
        try:
            save_config(self.config)
        except Exception:
            pass
        self.wx_title_lbl.setText(f"天气 · {city}")
        self._update_city_buttons()
        set_pill_style(self.wx_pill, "更新中", "PillCached")
        set_pill_style(self.wx_ov_pill, "更新中", "PillCached")
        self.refresh_weather()

    def refresh_weather(self):
        self.weather_worker.fetch_async(
            self.config.get("weather_city", "南通"),
            self.config.get("weather_lat"),
            self.config.get("weather_lon"),
            tz_offset=self._tz_offset(),
        )

    def _on_weather_updated(self, snap: dict):
        self.weather_data = snap
        city = snap.get("city", self.config.get("weather_city", "南通"))
        if snap.get("freshness") == "current" and (
            self.config.get("weather_lat") is None or self.config.get("weather_lon") is None
        ):
            self.config["weather_city"] = city
            self.config["weather_lat"] = snap.get("lat")
            self.config["weather_lon"] = snap.get("lon")
            try:
                save_config(self.config)
            except Exception:
                pass
        self._render_weather_card()
        if self.active_overlay == "weather":
            self._render_weather_overlay()

    def _on_weather_error(self, msg: str):
        if not self.weather_data:
            set_pill_style(self.wx_pill, "离线", "PillOffline")
            set_pill_style(self.wx_ov_pill, "离线", "PillOffline")
            self.wx_desc_lbl.setText("暂不可达")
            self.wx_updated_lbl.setText("稍后自动重试")

    def _render_weather_card(self):
        d = self.weather_data
        if not d:
            return
        self.wx_title_lbl.setText(f"天气 · {d.get('city', '南通')}")
        if d.get("freshness") == "current":
            set_pill_style(self.wx_pill, "实时", "PillOnline")
        else:
            set_pill_style(self.wx_pill, "已缓存", "PillCached")

        render_qta_icon(self.wx_icon_lbl, d.get("icon"), d.get("color", C_SKY), 84, "☀")
        temp = d.get("temp")
        self.wx_temp_lbl.setText(f"{temp}°" if temp is not None else "--°")
        self.wx_desc_lbl.setText(d.get("desc", "—"))
        self.wx_updated_lbl.setText(f"更新 {d.get('updated_hhmm', '--:--')}")

        feels = d.get("feels_like")
        hum = d.get("humidity")
        wind = d.get("wind_kmh")
        self.wx_meta_lbl.setText(
            f"体感 {feels if feels is not None else '--'}° · 湿度 {hum if hum is not None else '--'}% · 风速 {wind if wind is not None else '--'} km/h"
        )
        tmin, tmax = d.get("today_min"), d.get("today_max")
        self.wx_range_lbl.setText(
            f"今日 {tmin if tmin is not None else '--'}° ~ {tmax if tmax is not None else '--'}°"
        )

    def _render_weather_overlay(self):
        d = self.weather_data
        city = self.config.get("weather_city", "南通")
        self.wx_ov_title.setText(f"天气预报 · {city}")
        if not d:
            return
        if d.get("freshness") == "current":
            set_pill_style(self.wx_ov_pill, f"实时 · {d.get('updated_hhmm', '')}", "PillOnline")
        else:
            set_pill_style(self.wx_ov_pill, f"已缓存 · {d.get('updated_hhmm', '')}", "PillCached")

        render_qta_icon(self.wx_ov_icon, d.get("icon"), d.get("color", C_SKY), 108, "☀")
        temp = d.get("temp")
        self.wx_ov_temp.setText(f"{temp}°C" if temp is not None else "--°C")
        self.wx_ov_desc.setText(d.get("desc", "—"))
        feels = d.get("feels_like")
        hum = d.get("humidity")
        wind = d.get("wind_kmh")
        self.wx_ov_meta.setText(
            f"体感 {feels if feels is not None else '--'}° · 湿度 {hum if hum is not None else '--'}% · 风速 {wind if wind is not None else '--'} km/h"
        )
        self.wx_ov_sun.setText(f"日出 {d.get('sunrise', '—')} · 日落 {d.get('sunset', '—')}")

        daily = d.get("daily") or []
        for idx, (dl, ic, ds, rg) in enumerate(self.wx_fc_cards):
            if idx < len(daily):
                item = daily[idx]
                dl.setText(item.get("label", "--"))
                render_qta_icon(ic, item.get("icon"), item.get("color", C_SKY), 56, "☀")
                ds.setText(item.get("desc", "--"))
                mn, mx = item.get("min"), item.get("max")
                rg.setText(f"{mn if mn is not None else '--'}° / {mx if mx is not None else '--'}°")
            else:
                dl.setText("--")
                ds.setText("--")
                rg.setText("--° / --°")

    def _on_city_change_requested(self, city: str, lat, lon):
        self.select_city(city, lat, lon)

    # ------------------------------------------------------------------
    # AI Quota & Usage handlers
    # ------------------------------------------------------------------
    def _on_ai_usage_received(self, payload: dict):
        self.ai_data = payload
        self._render_ai_card()
        if self.active_overlay == "ai":
            self._render_ai_overlay()

    def _select_ai_period(self, key: str):
        self.ai_period = key
        for k, btn in self.ai_tab_btns.items():
            obj = "TabBtnActive" if k == key else "TabBtn"
            if btn.objectName() != obj:
                btn.setObjectName(obj)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
        self._render_ai_overlay()

    def _render_ai_card(self):
        online = self._ai_is_online()
        d = self.ai_data if isinstance(self.ai_data, dict) else None
        tz_off = self._tz_offset()

        if online and d:
            hhmm = fmt_reset_ts(d.get("received_epoch"), tz_off, include_date=False)
            set_pill_style(self.ai_status_pill, f"在线 · {hhmm}", "PillOnline")
        else:
            set_pill_style(self.ai_status_pill, "主机离线", "PillOffline")

        quotas = (d or {}).get("quotas") or []
        if not quotas:
            self.ai_quota_container.hide()
            self.ai_empty_lbl.show()
            if d and d.get("received_epoch"):
                ts_s = fmt_reset_ts(d.get("received_epoch"), tz_off, include_date=True)
                self.ai_empty_lbl.setText(f"等待 5h / 周额度推送（缓存 {ts_s}）")
            else:
                self.ai_empty_lbl.setText("等待主机推送 5h / 周额度数据")
        else:
            self.ai_empty_lbl.hide()
            self.ai_quota_container.show()
            for idx, (name_lbl, bar_5h, pct_5h, bar_wk, pct_wk) in enumerate(self.ai_pool_rows):
                if idx < len(quotas):
                    q = quotas[idx]
                    name_lbl.setText(str(q.get("name") or q.get("id") or DEFAULT_POOL_SLOTS[idx]))
                    p5 = q.get("remaining_5h_pct")
                    pw = q.get("remaining_weekly_pct")
                    bar_5h.set_percent(p5)
                    bar_wk.set_percent(pw)
                    pct_5h.setText(f"{int(round(p5))}%" if p5 is not None else "—")
                    pct_wk.setText(f"{int(round(pw))}%" if pw is not None else "—")
                    pct_5h.setStyleSheet(
                        f"color:{quota_color(p5)}; font-family:'DejaVu Sans Mono',monospace; font-size:21px; font-weight:700;"
                    )
                    pct_wk.setStyleSheet(
                        f"color:{quota_color(pw)}; font-family:'DejaVu Sans Mono',monospace; font-size:21px; font-weight:700;"
                    )
                else:
                    name_lbl.setText(DEFAULT_POOL_SLOTS[idx] if idx < len(DEFAULT_POOL_SLOTS) else "—")
                    bar_5h.set_percent(None)
                    bar_wk.set_percent(None)
                    pct_5h.setText("—")
                    pct_wk.setText("—")
                    pct_5h.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:21px; font-weight:700;")
                    pct_wk.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:21px; font-weight:700;")

        today = ((d or {}).get("windows") or {}).get("today") or {}
        if today:
            self.ai_tok_bar.set_values(
                today.get("input", 0),
                today.get("output", 0),
                today.get("cache_read", 0),
                today.get("cache_write", 0),
            )
            tot_s = fmt_tokens(today.get("total_tokens"))
            reqs = today.get("requests")
            req_s = f"{reqs} 次" if reqs is not None else "— 次"
            suffix = "" if online else " (缓存)"
            self.ai_tok_summary.setText(f"今日 {tot_s} · {req_s}{suffix}")
        else:
            self.ai_tok_bar.set_values(0, 0, 0, 0)
            self.ai_tok_summary.setText("今日 — · — 次")

    def _render_ai_overlay(self):
        online = self._ai_is_online()
        d = self.ai_data if isinstance(self.ai_data, dict) else None
        tz_off = self._tz_offset()

        if online and d:
            hhmm = fmt_reset_ts(d.get("received_epoch"), tz_off, include_date=False)
            set_pill_style(self.ai_ov_status, f"在线 · {hhmm}", "PillOnline")
            self.ai_offline_banner.hide()
        else:
            set_pill_style(self.ai_ov_status, "主机离线", "PillOffline")
            self.ai_offline_banner.show()
            if d and d.get("received_epoch"):
                ts_s = fmt_reset_ts(d.get("received_epoch"), tz_off, include_date=True)
                self.ai_offline_banner_lbl.setText(f"Windows 主机离线 · 当前展示缓存数据（上次更新 {ts_s}）")
            else:
                self.ai_offline_banner_lbl.setText("Windows 主机尚未推送数据（接口：PUT /v1/ai-usage）")

        quotas = (d or {}).get("quotas") or []
        for idx, (pname, psrc, v5, b5, rs5, vw, bw, rsw) in enumerate(self.ai_ov_pools):
            if idx < len(quotas):
                q = quotas[idx]
                pname.setText(str(q.get("name") or q.get("id") or "—"))
                src = str(q.get("source") or "")
                stale_tag = " · 过期" if q.get("is_stale") else ""
                psrc.setText(f"{src}{stale_tag}" if src else "—")
                p5 = q.get("remaining_5h_pct")
                pw = q.get("remaining_weekly_pct")
                v5.setText(f"{int(round(p5))}%" if p5 is not None else "—")
                v5.setStyleSheet(f"color:{quota_color(p5)}; font-family:'DejaVu Sans Mono',monospace; font-size:26px; font-weight:700;")
                b5.set_percent(p5)
                rs5.setText(f"重置时间：{fmt_reset_ts(q.get('reset_5h_epoch'), tz_off, include_date=False)}")

                vw.setText(f"{int(round(pw))}%" if pw is not None else "—")
                vw.setStyleSheet(f"color:{quota_color(pw)}; font-family:'DejaVu Sans Mono',monospace; font-size:26px; font-weight:700;")
                bw.set_percent(pw)
                rsw.setText(f"重置时间：{fmt_reset_ts(q.get('reset_weekly_epoch'), tz_off, include_date=True)}")
            else:
                pname.setText(DEFAULT_POOL_SLOTS[idx] if idx < len(DEFAULT_POOL_SLOTS) else "—")
                psrc.setText("待接入")
                v5.setText("—")
                v5.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:26px; font-weight:700;")
                b5.set_percent(None)
                rs5.setText("重置时间：—")
                vw.setText("—")
                vw.setStyleSheet(f"color:{C_DIM}; font-family:'DejaVu Sans Mono',monospace; font-size:26px; font-weight:700;")
                bw.set_percent(None)
                rsw.setText("重置时间：—")

        win = ((d or {}).get("windows") or {}).get(self.ai_period) or {}
        self.ai_ov_total[1].setText(fmt_tokens(win.get("total_tokens")))
        self.ai_ov_reqs[1].setText(f"{win['requests']} 次" if win.get("requests") is not None else "—")
        self.ai_ov_cost[1].setText(fmt_cost(win.get("cost_usd")))

        self.ai_ov_stack.set_values(
            win.get("input", 0),
            win.get("output", 0),
            win.get("cache_read", 0),
            win.get("cache_write", 0),
        )
        for key, (lbl, name) in self.ai_ov_leg.items():
            lbl.setText(f"● {name} {fmt_tokens(win.get(key))}")

        daily_items = []
        for item in (win.get("daily") or []):
            ds = str(item.get("date") or "")[-5:]
            daily_items.append((ds, item.get("total_tokens")))
        self.ai_ov_chart.set_items(daily_items)

        # Clear & rebuild tool list
        while self.ai_ov_tools_box.count():
            child = self.ai_ov_tools_box.takeAt(0)
            w = child.widget()
            if w:
                w.deleteLater()
        tools = win.get("tools") or []
        if not tools:
            empty = QLabel("暂无工具分布明细")
            empty.setStyleSheet(f"color:{C_DIM}; font-size:22px;")
            self.ai_ov_tools_box.addWidget(empty)
        else:
            for t in tools[:5]:
                row = QWidget()
                rl = QHBoxLayout(row)
                rl.setContentsMargins(0, 2, 0, 2)
                tn = QLabel(str(t.get("name", "—")))
                tn.setStyleSheet(f"color:{C_TEXT}; font-size:23px; font-weight:600;")
                tv = QLabel(f"{fmt_tokens(t.get('total_tokens'))} · {t.get('requests', 0)}次")
                tv.setStyleSheet(f"color:{C_MUTED}; font-family:'DejaVu Sans Mono',monospace; font-size:21px;")
                rl.addWidget(tn)
                rl.addStretch(1)
                rl.addWidget(tv)
                self.ai_ov_tools_box.addWidget(row)
        self.ai_ov_tools_box.addStretch(1)

    # ------------------------------------------------------------------
    # Todo Board (Reserved)
    # ------------------------------------------------------------------
    def _on_todos_received(self, items: list):
        self.todos = list(items)
        self._render_todo_card()

    def _render_todo_card(self):
        while self.todo_body.count():
            child = self.todo_body.takeAt(0)
            w = child.widget()
            if w:
                w.deleteLater()
        if not self.todos:
            set_pill_style(self.td_pill, "预留", "PillReserved")
            p1 = QLabel("待办事项板 · 预留模块")
            p1.setStyleSheet(f"color:{C_MUTED}; font-size:26px; font-weight:600;")
            p2 = QLabel("后续可接入日常待办清单\n或同步 Obsidian 任务")
            p2.setStyleSheet(f"color:{C_DIM}; font-size:22px;")
            self.todo_body.addStretch(1)
            self.todo_body.addWidget(p1)
            self.todo_body.addWidget(p2)
            self.todo_body.addStretch(1)
            return

        set_pill_style(self.td_pill, f"{len(self.todos)} 项", "PillOnline")
        for item in self.todos[:4]:
            title = item.get("title", str(item)) if isinstance(item, dict) else str(item)
            done = bool(item.get("done", False)) if isinstance(item, dict) else False
            prefix = "☑ " if done else "☐ "
            col = C_DIM if done else C_TEXT
            lbl = QLabel(prefix + title)
            lbl.setStyleSheet(f"color:{col}; font-size:24px;")
            self.todo_body.addWidget(lbl)
        self.todo_body.addStretch(1)

    # ------------------------------------------------------------------
    # Device detail overlay
    # ------------------------------------------------------------------
    def _render_device_overlay(self):
        bat_cap, bat_status, bat_temp, bat_pwr, bat_cyc, bat_volt, bat_online = get_battery_info()
        ram_pct, ram_used, ram_total = get_mem_info()
        free_str = get_free_storage()
        sc = "充电中" if bat_status == "Charging" else ("已插线未充" if bat_online else "未插线")
        self.ov_cpu_ring.set_value(self.sampler.cpu_pct)
        self.ov_ram_ring.set_value(ram_pct)
        self.ov_cpu_pct.setText(f"{self.sampler.cpu_pct}%")
        self.ov_spark.set_data(self.sampler.cpu_hist)
        self.ov_net_down.setText(f"↓ {fmt_rate(self.sampler.net_down)}")
        self.ov_net_up.setText(f"↑ {fmt_rate(self.sampler.net_up)}")

        lim = "70%→80%" if self.config.get("battery_limit_enabled", True) else "未限制"
        self.ov_hw_vals["power"].setText(f"{sc} · {bat_pwr}")
        self.ov_hw_vals["voltage"].setText(bat_volt)
        self.ov_hw_vals["cycles"].setText(f"{bat_cyc} 次")
        self.ov_hw_vals["limit"].setText(lim)
        self.ov_hw_vals["mem"].setText(f"{ram_used}/{ram_total}M")
        self.ov_hw_vals["disk"].setText(free_str)

    # ------------------------------------------------------------------
    # Settings & hardware actions
    # ------------------------------------------------------------------
    def _on_brightness_changed(self, val):
        self.config["brightness_pct"] = int(val)
        self.slider_lbl.setText(f"日间亮度：{val}%")
        self.apply_backlight()

    def _on_brightness_released(self):
        try:
            save_config(self.config)
        except Exception:
            pass

    def _on_night_toggled(self, checked):
        self.config["night_auto_off"] = bool(checked)
        try:
            save_config(self.config)
        except Exception:
            pass
        self.apply_backlight()

    def _on_bat_toggled(self, checked):
        self.config["battery_limit_enabled"] = bool(checked)
        try:
            save_config(self.config)
        except Exception:
            pass
        self.apply_battery_limit()

    def sleep_now(self):
        self.close_drawer()
        self.manual_sleep = True
        self.apply_backlight(0)

    def wake_screen(self):
        if self.screen_is_off:
            self.manual_sleep = False
            self.apply_backlight()

    def toggle_power(self):
        if self.screen_is_off:
            self.manual_sleep = False
            self.apply_backlight()
        else:
            self.manual_sleep = True
            self.apply_backlight(0)

    def apply_backlight(self, force_pct=None):
        if not BL_DIR:
            return
        try:
            max_b = max(1, int(read_text(os.path.join(BL_DIR, "max_brightness"), "2047")))
        except ValueError:
            max_b = 2047
        if force_pct is not None:
            pct = max(0, min(100, int(force_pct)))
        elif self.manual_sleep:
            pct = 0
        else:
            tz = timezone(timedelta(hours=self._tz_offset()))
            hour = datetime.now(tz).hour
            ns = int(self.config.get("night_start", 23))
            ne = int(self.config.get("night_end", 7))
            in_night = (hour >= ns or hour < ne) if ns > ne else (ns <= hour < ne)
            pct = 0 if (self.config.get("night_auto_off", True) and in_night) else int(self.config.get("brightness_pct", 55))
        write_text(os.path.join(BL_DIR, "brightness"), int(round(max_b * pct / 100.0)))
        self.screen_is_off = (pct == 0)

    def apply_battery_limit(self):
        if DESKTOP_MODE or not os.path.isdir(BAT_DIR):
            return
        start_p = os.path.join(BAT_DIR, "charge_control_start_threshold")
        end_p = os.path.join(BAT_DIR, "charge_control_end_threshold")
        s, e = (
            (int(self.config.get("charge_start", 70)), int(self.config.get("charge_end", 80)))
            if self.config.get("battery_limit_enabled", True)
            else (95, 100)
        )
        try:
            cur_end = int(read_text(end_p, "100"))
        except ValueError:
            cur_end = 100
        if s < cur_end:
            write_text(start_p, s)
            write_text(end_p, e)
        else:
            write_text(end_p, e)
            write_text(start_p, s)

    # ------------------------------------------------------------------
    # Periodic updates
    # ------------------------------------------------------------------
    def update_clock(self):
        tz = timezone(timedelta(hours=self._tz_offset()))
        now = datetime.now(tz)
        self.hh_lbl.setText(now.strftime("%H"))
        self.mm_lbl.setText(now.strftime("%M"))
        self.ss_lbl.setText(now.strftime("%S"))
        self.colon_lbl.setStyleSheet(
            f"font-family:'DejaVu Sans Mono',monospace; font-weight:700; font-size:158px; "
            f"color:{C_SKY if now.second % 2 == 0 else '#1e3a56'}; padding-bottom:18px;"
        )
        self.date_lbl.setText(f"{now.year}年{now.month}月{now.day}日")
        self.weekday_lbl.setText(WEEKDAYS_CN[now.weekday()])

    def update_stats(self):
        self.sampler.tick()
        bat_cap, bat_status, bat_temp, _, _, _, bat_online = get_battery_info()
        _, ram_used, _ = get_mem_info()
        free_str = get_free_storage()
        up_str = get_uptime()

        now_m = time.monotonic()
        if now_m - self.last_ip_check >= 15.0:
            self.last_ip_check = now_m
            self.ip_str = get_wifi_ip()
            self.ip_label.setText(self.ip_str)
            self.apply_backlight()

        self.bat_widget.set_state(bat_cap, bat_status, bat_online)
        self.stat_labels["temp"].setText(bat_temp)
        self.stat_labels["bat"].setText(f"{bat_cap}%")
        self.stat_labels["mem"].setText(f"{ram_used}M")
        self.stat_labels["disk"].setText(free_str)
        self.stat_labels["up"].setText(up_str)
        self.dev_cpu_mini.setText(f"CPU {self.sampler.cpu_pct}%")

        # Keep AI online/offline badge accurate as timeout elapses
        self._render_ai_card()
        if self.active_overlay == "device":
            self._render_device_overlay()
        elif self.active_overlay == "ai":
            self._render_ai_overlay()

    def closeEvent(self, event):
        self.keys.stop()
        self.api_server.stop()
        super().closeEvent(event)


class RotatedHost(QGraphicsView):
    """Host 2048x1536 landscape dashboard on native 1536x2048 portrait linuxfb (-90 deg)."""

    def __init__(self, widget):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setViewportMargins(0, 0, 0, 0)
        self.setBackgroundBrush(QColor(C_BG))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.setStyleSheet("border: 0px; margin: 0px; padding: 0px; background: #0b0f19;")

        scene = QGraphicsScene(0, 0, 2048, 1536, self)
        scene.setBackgroundBrush(QColor(C_BG))
        scene.addWidget(widget)
        self.setScene(scene)
        self.setSceneRect(0, 0, 2048, 1536)
        self.rotate(-90)
        self.centerOn(1024, 768)


class DesktopPreviewHost(QGraphicsView):
    """Scaled 1024x768 landscape preview window for desktop development."""

    def __init__(self, widget):
        super().__init__()
        self.setWindowTitle("iPad mini 2 Dashboard — Preview (50%)")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setBackgroundBrush(QColor(C_BG))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)

        scene = QGraphicsScene(0, 0, 2048, 1536, self)
        scene.setBackgroundBrush(QColor(C_BG))
        scene.addWidget(widget)
        self.setScene(scene)
        self.setSceneRect(0, 0, 2048, 1536)
        self.scale(0.5, 0.5)
        self.resize(1024, 768)


def main():
    signal.signal(signal.SIGTERM, lambda s, f: QApplication.quit())
    signal.signal(signal.SIGINT, lambda s, f: QApplication.quit())
    app = QApplication(sys.argv)
    app.setStyleSheet(APP_QSS)
    win = DashboardWindow()
    wf = WakeEventFilter(win)
    app.installEventFilter(wf)
    if DESKTOP_MODE:
        host = DesktopPreviewHost(win)
        host.show()
    else:
        host = RotatedHost(win)
        host.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
