#!/usr/bin/env python3
"""
iPad mini 2 (j85) 2K Bento Dashboard — PyQt6 (Qt 6 linuxfb + evdevtouch)

Run on iPad via OpenRC service (/etc/init.d/ipad-dash):
  QT_QPA_PLATFORM=linuxfb:fb=/dev/fb0
  QT_QPA_GENERIC_PLUGINS=evdevtouch:/dev/input/event1
  QT_QPA_FB_HIDECURSOR=1

Run locally on desktop for preview:
  python src/dash_qt.py --desktop
"""
import calendar
import glob
import json
import os
import select
import signal
import struct
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone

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
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QScroller,
    QScrollerProperties,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

try:
    import qtawesome as qta
except Exception:
    qta = None

from dash_modules.calendar_ui import CalendarOverlay
from dash_modules.holidays import lunar_full_text, next_major_countdown
from dash_modules.http_api import (
    AI_CACHE_FILE,
    DashApiBridge,
    DashApiServer,
    load_pushed_todos,
    load_tmp_json,
)
from dash_modules.mcp_todos import TodoWorker, load_mcp_config
from dash_modules.theme import (
    FONT_MONO,
    THEMES,
    WEATHER_ROLES,
    build_qss,
    get_theme,
    fmt_cost,
    fmt_reset_ts,
    fmt_tokens,
    quota_role,
)
from dash_modules.weather import PRESET_CITIES, WeatherWorker
from dash_modules.theme_styles import get_style
from dash_modules.widgets import (
    BatteryWidget,
    ClickableCard,
    HolidayScrollLabel,
    MiniBarChartWidget,
    MossLensWidget,
    QuotaBarWidget,
    RingGauge,
    SparklineWidget,
    StackedBarWidget,
    StyledCard,
    StyledRule,
    StyledSubCard,
    StyledTopBar,
    Themed,
    ToggleSwitch,
)

DESKTOP_MODE = ("--desktop" in sys.argv) or (os.name == "nt")

BASE_DIR = os.path.dirname(SCRIPT_DIR) if DESKTOP_MODE else "/opt/ipad-dash"
CONFIG_PATH = os.path.join(BASE_DIR, ".desktop-config.json" if DESKTOP_MODE else "config.json")
SECRETS_PATH = os.path.join(BASE_DIR, ".desktop-secrets.json" if DESKTOP_MODE else "secrets.json")
BAT_DIR = "/sys/class/power_supply/battery"
CHARGER_ONLINE_PATH = "/sys/class/power_supply/lightning/online"
KEY_DEV = "/dev/input/event0"
BL_DIRS = sorted(glob.glob("/sys/class/backlight/*")) if not DESKTOP_MODE else []
BL_DIR = BL_DIRS[0] if BL_DIRS else None

WEEKDAYS_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
MIN_MANUAL_BRIGHTNESS = 40

DEFAULT_CONFIG = {
    "theme": "midnight",
    "brightness_pct": 55,
    "night_auto_off": True,
    "night_start": 18,
    "night_end": 7,
    "night_brightness_pct": 20,
    "touch_wake": True,
    "battery_limit_enabled": True,
    "charge_start": 78,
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
TODO_CATEGORY_LABELS = {"work": "工作", "study": "学习", "other": "日常", "project": "大任务"}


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
    try:
        bp = int(cfg.get("brightness_pct", 55))
    except (TypeError, ValueError):
        bp = 55
    # Legacy 70-80 window never recharges while on charger direct-supply (0 mA draw); narrow it.
    if int(cfg.get("charge_start", 78)) == 70 and int(cfg.get("charge_end", 80)) == 80:
        cfg["charge_start"] = 78
        upgraded = True
    clamped_bp = max(MIN_MANUAL_BRIGHTNESS, min(100, bp))
    if clamped_bp != cfg.get("brightness_pct"):
        cfg["brightness_pct"] = clamped_bp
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


def set_tone(widget, tone):
    if widget.property("tone") != tone:
        widget.setProperty("tone", tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()


def make_label(text, size=28, tone="text", *, bold=False, mono=False, center=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("tone", tone)
    style = f"font-size: {size}px;"
    if bold:
        style += "font-weight: 700;"
    if mono:
        widget.setProperty("mono", "true")
    widget.setStyleSheet(style)
    if center:
        widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return widget


def rule():
    return StyledRule()


def card_layout(card):
    layout = QVBoxLayout(card)
    layout.setContentsMargins(34, 28, 34, 28)
    layout.setSpacing(16)
    return layout


def swatch_icon(theme):
    pixmap = QPixmap(72, 40)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(theme.bg))
    painter.drawRoundedRect(0, 0, 72, 40, 12, 12)
    for x, color in ((9, theme.sky), (39, theme.purple)):
        painter.setBrush(QColor(color))
        painter.drawEllipse(x, 8, 24, 24)
    painter.end()
    return QIcon(pixmap)


def weather_icon(widget, item, theme, size):
    icon = item.get("icon", "")
    role = WEATHER_ROLES.get(item.get("color"), "sky")
    pix = get_style(theme).weather_pixmap(icon, theme, size)
    if pix is not None:
        widget.setPixmap(pix)
        return
    if qta and icon:
        try:
            widget.setPixmap(qta.icon(icon, color=getattr(theme, role)).pixmap(QSize(size, size)))
            return
        except Exception:
            pass
    # DejaVu Sans symbols keep forecasts usable without qtawesome.
    glyph = "☁" if icon else "—"
    for key, symbol in (("snow", "❄"), ("rain", "☂"), ("showers", "☂"),
                        ("bolt", "ϟ"), ("sun", "☀"), ("smog", "≋")):
        if key in icon:
            glyph = symbol
            break
    set_tone(widget, role)
    widget.setStyleSheet(f'font-family: "DejaVu Sans", "Segoe UI Symbol"; font-size: {int(size * .8)}px;')
    widget.setText(glyph)


def set_quota(bar, value_label, value):
    bar.set_percent(value)
    value_label.setText(f"{bar.pct:.0f}%" if bar.pct is not None else "--%")
    set_tone(value_label, quota_role(bar.pct))


def quota_slots(data):
    """Keep known pools in their named slots even for partial or reordered pushes."""
    slots = [{} for _ in DEFAULT_POOL_SLOTS]
    for index, pool in enumerate(data.get("quotas") or []):
        if not isinstance(pool, dict):
            continue
        key = f"{pool.get('name', '')} {pool.get('id', '')}".lower()
        if "gemini" in key:
            index = 0
        elif "codex" in key:
            index = 2
        elif "claude" in key or "gpt" in key:
            index = 1
        if index < len(slots) and not slots[index]:
            slots[index] = pool
    return slots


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
        while self._running:
            try:
                fd = os.open(KEY_DEV, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                for _ in range(10):
                    if not self._running:
                        return
                    time.sleep(0.5)
                continue
            try:
                while self._running:
                    r, _, _ = select.select([fd], [], [], 0.5)
                    if not r:
                        continue
                    try:
                        data = os.read(fd, sz * 8)
                    except BlockingIOError:
                        continue
                    except OSError:
                        break
                    if not data:
                        break
                    for off in range(0, len(data) - (len(data) % sz), sz):
                        _, _, et, code, val = struct.unpack_from(fmt, data, off)
                        if et == EV_KEY and val == 1:
                            if code == KEY_HOME:
                                self.wake_requested.emit()
                            elif code == KEY_POWER:
                                self.power_toggled.emit()
            finally:
                os.close(fd)
            for _ in range(10):
                if not self._running:
                    return
                time.sleep(0.5)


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


class TodoContent(Themed, QWidget):
    """Opaque scroll content surface to avoid redundant alpha compositing during drags."""

    def __init__(self, theme, parent=None):
        super().__init__(parent)
        self.theme = theme
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(event.rect(), QColor(self.theme.bg))
        p.end()


class DashboardWindow(QWidget):
    theme_changed = pyqtSignal(object)
    navigation_started = pyqtSignal()
    navigation_finished = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("CentralWidget")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedSize(2048, 1536)
        self.config = load_config()
        self.theme = get_theme(self.config.get("theme"))
        self.config["theme"] = self.theme.name
        self._bg_pixmap = None
        if not DESKTOP_MODE:
            try:
                save_config(self.config)
            except Exception:
                pass

        self.sampler = SystemSampler()
        self.sampler.tick()
        self.manual_sleep = False
        self.night_wake_until = 0.0
        self.screen_is_off = False
        self.drawer_open = False
        self.active_overlay = None
        self._closing_overlay = False
        self._todo_render_pending = False
        self.ai_period = "today"
        self.ai_online = None
        self.last_ip_check = 0.0
        self.ip_str = get_wifi_ip()

        # Runtime state (kept in memory / tmpfs only, 0 periodic NAND writes)
        self.weather_data = None
        self.weather_state = "loading"
        self._weather_request = None
        self.ai_data = load_tmp_json(AI_CACHE_FILE)
        self.mcp_config = load_mcp_config(SECRETS_PATH)
        self.todo_worker = TodoWorker(self)
        self.todo_worker.todos_updated.connect(self._on_mcp_todos_updated)
        self.todo_worker.todo_error.connect(self._on_todo_error)
        self.todo_worker.todo_completed.connect(self._on_todo_completed)
        self.todo_mcp_synced = False
        self.todo_fetching = False
        self.todo_pending = None
        self.todo_filter = "all"
        now_local = datetime.now(timezone(timedelta(hours=self._tz_offset()))).date()
        self.cal_year = now_local.year
        self.cal_month = now_local.month
        self.cal_selected = now_local
        pushed_todos = load_pushed_todos(migrate_legacy=True)
        self.todo_snapshot = (
            (self.todo_worker.snapshot if self.mcp_config else None)
            or self._pushed_todo_snapshot(pushed_todos, "cached")
            or {"freshness": "offline" if self.mcp_config else "unconfigured",
                "journal_items": [], "project_items": [], "counts": {"total": 0}}
        )

        if not DESKTOP_MODE:
            self.setCursor(Qt.CursorShape.BlankCursor)
        self._last_bl_val = None
        self._last_bl_power = None
        self.apply_backlight()
        self.apply_battery_limit()

        self._build_ui()
        self._build_overlays()
        self._build_drawer()
        self._apply_theme()

        # Weather worker (background thread)
        self.weather_worker = WeatherWorker(self)
        self.weather_worker.weather_updated.connect(self._on_weather_updated)
        self.weather_worker.weather_error.connect(self._on_weather_error)

        # HTTP handlers emit signals to change UI state on the Qt thread.
        self.api_bridge = DashApiBridge(self)
        self.api_bridge.ai_usage_received.connect(self._on_ai_usage_received)
        self.api_bridge.city_change_requested.connect(self._on_city_change_requested)
        self.api_bridge.theme_change_requested.connect(self.set_theme)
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

        if self.mcp_config:
            self.todo_timer = QTimer(self)
            self.todo_timer.timeout.connect(self.refresh_todos)
            self.todo_timer.start(300_000)
            QTimer.singleShot(2000, self.refresh_todos)

        self.update_clock()
        self.update_stats()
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
        todos = self.todo_snapshot
        return {
            "theme": self.theme.name,
            "city": self.config.get("weather_city", "南通"),
            "weather_freshness": (self.weather_data or {}).get("freshness", self.weather_state),
            "weather_temp": (self.weather_data or {}).get("temp"),
            "ai_usage_online": self._ai_is_online(),
            "ai_last_push": (self.ai_data or {}).get("received_epoch"),
            "quota_pools": len(quotas) if isinstance(quotas, list) else 0,
            "todo_freshness": todos["freshness"],
            "todo_count": todos["counts"]["total"],
        }

    # ------------------------------------------------------------------
    def cycle_theme(self):
        names = tuple(THEMES)
        self.set_theme(names[(names.index(self.theme.name) + 1) % len(names)])

    def set_theme(self, name):
        theme = get_theme(name)
        if theme == self.theme:
            return
        self.theme = theme
        self.config["theme"] = theme.name
        self._apply_theme()
        try:
            save_config(self.config)
        except OSError as exc:
            print(f"[theme] could not persist {theme.name}: {exc}", flush=True)

    def _load_wallpaper(self, theme):
        if not theme.wallpaper:
            self._bg_pixmap = None
            return
        path = os.path.join(SCRIPT_DIR, "dash_modules", "wallpapers", theme.wallpaper)
        if not os.path.isfile(path):
            self._bg_pixmap = None
            return
        pix = QPixmap(path)
        if pix.isNull():
            self._bg_pixmap = None
            return
        self._bg_pixmap = pix.scaled(
            2048, 1536,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )

    def paintEvent(self, event):
        p = QPainter(self)
        if self._bg_pixmap is not None and not self._bg_pixmap.isNull():
            x = (self.width() - self._bg_pixmap.width()) // 2
            y = (self.height() - self._bg_pixmap.height()) // 2
            p.drawPixmap(x, y, self._bg_pixmap)
        else:
            p.fillRect(self.rect(), QColor(self.theme.bg))
        p.end()

    def _apply_theme(self):
        theme = self.theme
        self._load_wallpaper(theme)
        QApplication.instance().setStyleSheet(build_qss(theme))
        self.update()
        for widget in self.findChildren(QWidget):
            if isinstance(widget, Themed):
                widget.apply_theme(theme)
        st = get_style(theme)
        self.theme_btn.setText(theme.title)
        t_icon, (iw, ih) = st.theme_button_icon(theme, swatch_icon)
        self.theme_btn.setIcon(t_icon)
        self.theme_btn.setIconSize(QSize(iw, ih))
        if hasattr(self, "badge_lbl"):
            self.badge_lbl.setText(st.badge_text(theme))
            self.moss_lens.setVisible(st.show_moss_lens())
        if hasattr(self, "calendar_overlay"):
            self.calendar_overlay.apply_theme(theme)
        g_icon, (gw, gh) = st.gear_button_icon(theme, qta)
        if g_icon is not None:
            self.gear_btn.setIcon(g_icon)
            self.gear_btn.setIconSize(QSize(gw, gh))
            self.gear_btn.setText("")
        else:
            self.gear_btn.setIcon(QIcon())
            self.gear_btn.setText("⚙")
        for key, button in self.theme_buttons.items():
            button.setObjectName("SwatchActive" if key == theme.name else "Swatch")
            button.style().unpolish(button)
            button.style().polish(button)
        self._render_weather_card()
        self._render_weather_overlay()
        self._render_todos()
        if hasattr(self, "hh_lbl"):
            self.update_clock()
        self.theme_changed.emit(theme)

    # Each span includes its internal gutters, just like a 12-column grid.
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.home_page = QWidget(self)
        self.home_page.setObjectName("HomePage")
        self.home_page.setStyleSheet("QWidget#HomePage { background: transparent; border: none; }")
        outer.addWidget(self.home_page)
        root = QVBoxLayout(self.home_page)
        root.setContentsMargins(28, 28, 28, 28)
        root.setSpacing(20)
        top_bar = StyledTopBar("TopBar")
        top = QHBoxLayout(top_bar)
        top.setContentsMargins(20, 14, 20, 14)
        top.setSpacing(18)
        self.moss_lens = MossLensWidget()
        top.addWidget(self.moss_lens, 0, Qt.AlignmentFlag.AlignVCenter)
        self.badge_lbl = QLabel("DASHBOARD")
        self.badge_lbl.setObjectName("BadgePill")
        top.addWidget(self.badge_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        self.ip_label = make_label(self.ip_str, 28, "muted", mono=True)
        top.addWidget(self.ip_label, 1)
        self.bat_widget = BatteryWidget()
        top.addWidget(self.bat_widget)
        self.theme_btn = QPushButton()
        self.theme_btn.setFixedHeight(76)
        self.theme_btn.setIconSize(QSize(72, 40))
        self.theme_btn.setAccessibleName("切换主题")
        self.theme_btn.clicked.connect(self.cycle_theme)
        top.addWidget(self.theme_btn)
        self.gear_btn = QPushButton("⚙")
        self.gear_btn.setObjectName("GearBtn")
        self.gear_btn.setAccessibleName("系统设置")
        self.gear_btn.setFixedSize(76, 76)
        self.gear_btn.clicked.connect(self.open_drawer)
        top.addWidget(self.gear_btn)
        root.addWidget(top_bar)

        # Span widths include internal gutters. Fix them so long data can't move a column.
        for cards, height in (
            (((self._clock_card(), 6), (self._weather_card(), 6)), 624),
            (((self._ai_card(), 5), (self._todo_card(), 4), (self._device_card(), 3)), 712),
        ):
            row = QHBoxLayout()
            row.setSpacing(20)
            for card, span in cards:
                card.setFixedSize(round((2048 - 56 + 20) * span / 12) - 20, height)
                row.addWidget(card)
            root.addLayout(row)

    def _clock_card(self):
        card = ClickableCard(code="UEG-01 // CLK", footer_band=66)
        card.clicked.connect(lambda: self.open_overlay("calendar"))
        layout = card_layout(card)
        date_row = QHBoxLayout()
        date_row.setSpacing(14)
        self.date_lbl = make_label("", 44, bold=True)
        self.weekday_lbl = QLabel()
        self.weekday_lbl.setObjectName("Weekday")
        date_row.addWidget(self.date_lbl, 1)
        date_row.addWidget(self.weekday_lbl)
        layout.addLayout(date_row)

        lunar_row = QHBoxLayout()
        lunar_row.setSpacing(16)
        self.lunar_lbl = make_label("", 30, "muted", bold=True)
        self.holiday_pill = HolidayScrollLabel()
        self.holiday_pill.setTextFormat(Qt.TextFormat.RichText)
        self.holiday_pill.setObjectName("HolidayUrgent")
        lunar_row.addWidget(self.lunar_lbl)
        lunar_row.addStretch(1)
        lunar_row.addWidget(self.holiday_pill)
        layout.addLayout(lunar_row)

        clock = QHBoxLayout()
        clock.setSpacing(0)
        clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hh_lbl = make_label("00", 230, bold=True, mono=True)
        self.colon_lbl = make_label(":", 210, "sky", bold=True, mono=True)
        self.mm_lbl = make_label("00", 230, bold=True, mono=True)
        self.ss_lbl = make_label("00", 112, "sky", bold=True, mono=True)
        self.ss_lbl.setContentsMargins(18, 86, 0, 0)
        for part in (self.hh_lbl, self.colon_lbl, self.mm_lbl, self.ss_lbl):
            clock.addWidget(part)
        layout.addLayout(clock, 1)
        layout.addWidget(rule())
        info = QHBoxLayout()
        info.setSpacing(20)
        zone = "北京时间" if self._tz_offset() == 8 else "本地时间"
        info.addWidget(make_label(f"{zone} · UTC{self._tz_offset():+d}", 26, "muted"), 1)
        self.sunrise_lbl = make_label("日出 --:--", 28, "amber", bold=True, mono=True)
        self.sunset_lbl = make_label("日落 --:--", 28, "purple", bold=True, mono=True)
        info.addWidget(self.sunrise_lbl)
        info.addWidget(self.sunset_lbl)
        info.addWidget(make_label("日历 ›", 28, "sky", bold=True))
        layout.addLayout(info)
        return card

    def _weather_card(self):
        card = ClickableCard(code="MET-02 // ENV", header_band=True)
        card.clicked.connect(lambda: self.open_overlay("weather"))
        layout = card_layout(card)
        header = QHBoxLayout()
        self.wx_title_lbl = make_label("", 36, bold=True)
        self.wx_pill = QLabel()
        header.addWidget(self.wx_title_lbl, 1)
        header.addWidget(self.wx_pill)
        layout.addLayout(header)
        hero = QHBoxLayout()
        hero.setSpacing(20)
        self.wx_temp_lbl = make_label("--°", 152, bold=True, mono=True, center=True)
        self.wx_icon_lbl = QLabel()
        self.wx_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wx_icon_lbl.setFixedSize(120, 120)
        hero.addWidget(self.wx_temp_lbl, 3)
        hero.addWidget(self.wx_icon_lbl)
        desc = QVBoxLayout()
        desc.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        desc.setSpacing(6)
        self.wx_desc_lbl = make_label("", 42, bold=True)
        self.wx_updated_lbl = make_label("", 26, "muted")
        desc.addWidget(self.wx_desc_lbl)
        desc.addWidget(self.wx_updated_lbl)
        hero.addLayout(desc, 2)
        layout.addLayout(hero, 1)

        self.wx_meta_lbl = make_label("", 38, "text", bold=True, center=True)
        layout.addWidget(self.wx_meta_lbl)
        strip = QHBoxLayout()
        strip.setSpacing(14)
        self.wx_mini = []
        for day in ("今天", "明天", "后天"):
            tile = StyledSubCard()
            fl = QVBoxLayout(tile)
            fl.setContentsMargins(16, 18, 16, 18)
            fl.setSpacing(6)
            top = QHBoxLayout()
            top.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top.setSpacing(18)
            icon = QLabel()
            icon.setFixedSize(60, 60)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            top.addWidget(make_label(day, 28, "muted", bold=True))
            top.addWidget(icon)
            fl.addLayout(top)
            temps = make_label("", 32, bold=True, mono=True, center=True)
            fl.addWidget(temps)
            self.wx_mini.append((icon, temps))
            strip.addWidget(tile, 1)
        layout.addLayout(strip)
        return card

    def _ai_card(self):
        card = ClickableCard(code="550W-03 // AI", header_band=True, footer_band=114)
        card.clicked.connect(lambda: self.open_overlay("ai"))
        layout = card_layout(card)
        header = QHBoxLayout()
        header.addWidget(make_label("AI 额度与用量", 36, bold=True), 1)
        self.ai_status_pill = QLabel()
        header.addWidget(self.ai_status_pill)
        layout.addLayout(header)
        self.ai_pool_rows = []
        for name in DEFAULT_POOL_SLOTS:
            layout.addWidget(rule())
            pool = QVBoxLayout()
            pool.setSpacing(8)
            pool.addWidget(make_label(name, 30, bold=True))
            meters = QHBoxLayout()
            meters.setSpacing(12)
            fields = []
            for period in ("5h", "周"):
                if fields:
                    meters.addSpacing(20)
                bar = QuotaBarWidget(24)
                pct = make_label("--%", 30, "dim", bold=True, mono=True)
                pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                pct.setFixedWidth(82)
                meters.addWidget(make_label(period, 28, "muted"))
                meters.addWidget(bar, 1)
                meters.addWidget(pct)
                fields.extend((bar, pct))
            pool.addLayout(meters)
            layout.addLayout(pool, 1)
            self.ai_pool_rows.append(fields)
        layout.addWidget(rule())
        summary = QHBoxLayout()
        self.ai_tok_summary = make_label("", 38, bold=True, mono=True)
        self.ai_requests = make_label("", 28, "muted")
        summary.addWidget(self.ai_tok_summary, 1)
        summary.addWidget(self.ai_requests)
        layout.addLayout(summary)
        self.ai_tok_bar = StackedBarWidget(24)
        layout.addWidget(self.ai_tok_bar)
        return card

    def _todo_card(self):
        card = ClickableCard(code="OPS-04 // TODO", header_band=True, footer_band=66)
        card.clicked.connect(lambda: self.open_overlay("todo"))
        layout = card_layout(card)
        header = QHBoxLayout()
        header.addWidget(make_label("待办事项", 36, bold=True), 1)
        self.td_pill = QLabel()
        header.addWidget(self.td_pill)
        layout.addLayout(header)
        self.todo_rows = []
        for _ in range(4):
            divider = rule()
            layout.addWidget(divider)
            row_widget = QWidget()
            row_widget.setMinimumHeight(82)
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(14)
            check = make_label("☐", 38, "sky", center=True)
            check.setFixedWidth(42)
            title = make_label("", 30)
            title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            badge = QLabel()
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            row.addWidget(check)
            row.addWidget(title, 1)
            row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
            layout.addWidget(row_widget)
            self.todo_rows.append((divider, row_widget, check, title, badge))
        self.todo_card_empty = make_label("", 30, "muted")
        layout.addWidget(self.todo_card_empty)
        layout.addStretch(1)
        layout.addWidget(rule())
        footer = QHBoxLayout()
        self.todo_footer = make_label("", 28, "muted")
        footer.addWidget(self.todo_footer, 1)
        footer.addWidget(make_label("全部待办 ›", 28, "sky", bold=True))
        layout.addLayout(footer)
        return card

    def _device_card(self):
        card = ClickableCard(code="SYS-05 // HW", header_band=True)
        card.clicked.connect(lambda: self.open_overlay("device"))
        layout = card_layout(card)
        header = QHBoxLayout()
        header.addWidget(make_label("本机状态", 36, bold=True), 1)
        header.addWidget(make_label("趋势 ›", 28, "sky", bold=True))
        layout.addLayout(header)
        self.stat_labels = {}
        self.stat_bars = {}
        for key, name, tone in (
            ("temp", "温度", "green"), ("bat", "电量", "text"), ("mem", "内存", "purple"),
            ("disk", "存储", "text"), ("cpu", "CPU", "sky"), ("up", "运行", "text"),
        ):
            layout.addWidget(rule())
            row = QHBoxLayout()
            row.setSpacing(16)
            row.addWidget(make_label(name, 30, "muted"))
            if key in ("mem", "cpu"):
                bar = QuotaBarWidget(20, role=tone)
                row.addWidget(bar, 1)
                self.stat_bars[key] = bar
            value = make_label("--", 32, tone, bold=True, mono=True)
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(value, 0 if key in self.stat_bars else 1)
            self.stat_labels[key] = value
            layout.addLayout(row, 1)
        return card

    # Detail Overlays
    # ------------------------------------------------------------------
    def _make_overlay_shell(self, title: str, accent_color: str):
        ov = QFrame(self)
        ov.setObjectName("DetailOverlay")
        ov.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ov.setAutoFillBackground(True)
        ov.hide()
        lay = QVBoxLayout(ov)
        lay.setContentsMargins(28, 28, 28, 28)
        lay.setSpacing(20)

        hdr = QHBoxLayout()
        hdr.setSpacing(20)
        back_btn = QPushButton("‹ 返回")
        back_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        back_btn.setObjectName("BackBtn")
        back_btn.clicked.connect(self.close_overlay)
        hdr.addWidget(back_btn)

        t_lbl = make_label(title, 40, accent_color, bold=True)
        hdr.addWidget(t_lbl)
        hdr.addStretch(1)
        lay.addLayout(hdr)
        return ov, lay, hdr, t_lbl

    def _build_overlays(self):
        self._build_weather_overlay()
        self._build_ai_overlay()
        self._build_device_overlay()
        self._build_todo_overlay()
        self._build_calendar_overlay()

    def _build_calendar_overlay(self):
        self.calendar_overlay = CalendarOverlay(
            self.theme,
            tz_getter=self._tz_offset,
            todos_getter=lambda: self.todo_snapshot,
            parent=self,
        )
        self.calendar_overlay.back_requested.connect(self.close_overlay)

    def _cal_go_today(self):
        self.calendar_overlay.go_today()

    def _render_calendar_overlay(self):
        self.calendar_overlay.render()

    def _build_todo_overlay(self):
        ov, layout, header, _ = self._make_overlay_shell("待办事项", "sky")
        self.todo_overlay = ov
        self.todo_ov_pill = QLabel()
        header.addWidget(self.todo_ov_pill)
        self.todo_refresh_btn = QPushButton("立即刷新")
        self.todo_refresh_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.todo_refresh_btn.setObjectName("ActionBtn")
        self.todo_refresh_btn.clicked.connect(self.refresh_todos)
        header.addWidget(self.todo_refresh_btn)

        tabs = QHBoxLayout()
        self.todo_tabs = {}
        for key, label in (("all", "全部"), ("work", "工作"), ("study", "学习"), ("project", "大任务")):
            btn = QPushButton(label)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(lambda checked, tab=key: self._select_todo_filter(tab))
            self.todo_tabs[key] = btn
            tabs.addWidget(btn)
        tabs.addStretch(1)
        layout.addLayout(tabs)

        self.todo_notice = make_label("", 28, "amber")
        self.todo_notice.hide()
        layout.addWidget(self.todo_notice)
        self.todo_notice_timer = QTimer(ov)
        self.todo_notice_timer.setSingleShot(True)
        self.todo_notice_timer.timeout.connect(self.todo_notice.hide)

        self.todo_scroll = QScrollArea()
        self.todo_scroll.setObjectName("TodoScroll")
        self.todo_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.todo_scroll.setWidgetResizable(True)
        self.todo_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        vp = self.todo_scroll.viewport()
        vp.setObjectName("TodoViewport")
        QScroller.grabGesture(vp, QScroller.ScrollerGestureType.LeftMouseButtonGesture)
        self.todo_scroller = QScroller.scroller(vp)
        sprops = self.todo_scroller.scrollerProperties()
        _M = QScrollerProperties.ScrollMetric
        _O = QScrollerProperties.OvershootPolicy
        _F = QScrollerProperties.FrameRates
        sprops.setScrollMetric(_M.FrameRate, _F.Fps30)
        sprops.setScrollMetric(_M.HorizontalOvershootPolicy, _O.OvershootAlwaysOff)
        sprops.setScrollMetric(_M.VerticalOvershootPolicy, _O.OvershootAlwaysOff)
        sprops.setScrollMetric(_M.DragStartDistance, 0.0025)
        sprops.setScrollMetric(_M.MousePressEventDelay, 0.12)
        self.todo_scroller.setScrollerProperties(sprops)
        self.todo_scroller.stateChanged.connect(self._on_todo_scroll_state_changed)
        inner = TodoContent(self.theme)
        inner.setObjectName("TodoContent")
        self.todo_content = inner
        self.todo_list_layout = QVBoxLayout(inner)
        self.todo_list_layout.setContentsMargins(0, 0, 12, 0)
        self.todo_list_layout.setSpacing(16)
        self.todo_scroll.setWidget(inner)
        layout.addWidget(self.todo_scroll, 1)
        self.todo_complete_buttons = []

    def _build_weather_overlay(self):
        ov, lay, hdr, self.wx_ov_title = self._make_overlay_shell("天气预报", "sky")
        self.wx_ov_pill = QLabel("更新中")
        self.wx_ov_pill.setObjectName("PillCached")
        hdr.addWidget(self.wx_ov_pill)

        ref_btn = QPushButton("立即刷新")
        ref_btn.setObjectName("ActionBtn")
        ref_btn.clicked.connect(self.refresh_weather)
        hdr.addWidget(ref_btn)

        # Current summary card
        cur_card = StyledCard("CardAlt")
        cl = QHBoxLayout(cur_card)
        cl.setContentsMargins(26, 26, 26, 26)
        cl.setSpacing(20)
        self.wx_ov_icon = QLabel()
        self.wx_ov_icon.setFixedSize(120, 120)
        self.wx_ov_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(self.wx_ov_icon)

        self.wx_ov_temp = make_label("--°C", 130, bold=True, mono=True)
        cl.addWidget(self.wx_ov_temp)

        mid_col = QVBoxLayout()
        mid_col.setSpacing(8)
        self.wx_ov_desc = make_label("读取中", 42, "text", bold=True)
        self.wx_ov_meta = make_label("体感 --° · 湿度 --% · 风速 -- km/h", 28, "muted")
        self.wx_ov_sun = make_label("日出 — · 日落 —", 28, "dim")
        mid_col.addWidget(self.wx_ov_desc)
        mid_col.addWidget(self.wx_ov_meta)
        mid_col.addWidget(self.wx_ov_sun)
        cl.addLayout(mid_col, 1)
        lay.addWidget(cur_card)

        # 5-day forecast strip
        fc_row = QHBoxLayout()
        fc_row.setSpacing(20)
        self.wx_fc_cards = []
        for _ in range(5):
            fc = StyledSubCard()
            fl = QVBoxLayout(fc)
            fl.setContentsMargins(24, 26, 24, 26)
            fl.setSpacing(14)
            dl = make_label("--", 36, "muted", bold=True, center=True)
            ic = QLabel()
            ic.setFixedHeight(128)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ds = make_label("--", 34, bold=True, center=True)
            rg = make_label("--° / --°", 36, "sky", bold=True, mono=True, center=True)
            date = make_label("", 28, "muted", mono=True, center=True)
            rise = make_label("", 30, "amber", mono=True, center=True)
            sunset = make_label("", 30, "purple", mono=True, center=True)
            for field in (dl, date, rule(), ic, ds, rg, rule(), rise, sunset):
                fl.addWidget(field)
            fc_row.addWidget(fc, 1)
            self.wx_fc_cards.append((dl, date, ic, ds, rg, rise, sunset))
        lay.addLayout(fc_row, 1)

        # City switcher
        city_card = StyledCard("Card")
        ccl = QVBoxLayout(city_card)
        ccl.setContentsMargins(26, 26, 26, 26)
        ccl.setSpacing(18)
        ct_lbl = make_label("快捷切换城市（也支持 PUT /v1/weather/city 设置任意城市）", 28, "muted")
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
        ov, lay, hdr, _ = self._make_overlay_shell("AI 额度 & 用量明细", "purple")
        self.ai_ov_status = QLabel("主机离线")
        self.ai_ov_status.setObjectName("PillOffline")
        hdr.addWidget(self.ai_ov_status)

        # Offline banner
        self.ai_offline_banner = QFrame()
        self.ai_offline_banner.setObjectName("DetailBannerOffline")
        bl = QHBoxLayout(self.ai_offline_banner)
        bl.setContentsMargins(28, 14, 28, 14)
        self.ai_offline_banner_lbl = make_label("Windows 主机当前离线，等待推送数据。", 28, "amber")
        bl.addWidget(self.ai_offline_banner_lbl)
        lay.addWidget(self.ai_offline_banner)

        # Section 1: 5h & Weekly quota pool cards
        pools_row = QHBoxLayout()
        pools_row.setSpacing(20)
        self.ai_ov_pools = []
        for slot_name in DEFAULT_POOL_SLOTS:
            pc = StyledCard("Card")
            pl = QVBoxLayout(pc)
            pl.setContentsMargins(26, 26, 26, 26)
            pl.setSpacing(14)

            phead = QHBoxLayout()
            pname = make_label(slot_name, 32, "text", bold=True)
            psrc = make_label("—", 28, "dim")
            phead.addWidget(pname)
            phead.addStretch(1)
            phead.addWidget(psrc)
            pl.addLayout(phead)

            # 5h row
            r5 = QHBoxLayout()
            l5 = make_label("5 小时剩余", 28, "muted")
            v5 = make_label("--", 34, "dim", bold=True, mono=True)
            r5.addWidget(l5)
            r5.addStretch(1)
            r5.addWidget(v5)
            pl.addLayout(r5)
            b5 = QuotaBarWidget(24)
            pl.addWidget(b5)
            rs5 = make_label("重置时间：—", 28, "dim")
            pl.addWidget(rs5)

            # Weekly row
            rw = QHBoxLayout()
            lw = make_label("每周剩余", 28, "muted")
            vw = make_label("--", 34, "dim", bold=True, mono=True)
            rw.addWidget(lw)
            rw.addStretch(1)
            rw.addWidget(vw)
            pl.addLayout(rw)
            bw = QuotaBarWidget(24)
            pl.addWidget(bw)
            rsw = make_label("重置时间：—", 28, "dim")
            pl.addWidget(rsw)

            pools_row.addWidget(pc, 1)
            self.ai_ov_pools.append((psrc, v5, b5, rs5, vw, bw, rsw))
        lay.addLayout(pools_row)

        # Section 2: Token Usage (Period tabs + Summary + Bar Chart + Tool List)
        tok_card = StyledCard("Card")
        tl = QVBoxLayout(tok_card)
        tl.setContentsMargins(26, 26, 26, 26)
        tl.setSpacing(18)

        tab_row = QHBoxLayout()
        tab_row.setSpacing(14)
        tt_lbl = make_label("Token 用量统计", 34, "text", bold=True)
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
        mrow.setSpacing(20)
        self.ai_ov_total = self._make_kv_chip("总 Token", "—", "text")
        self.ai_ov_reqs = self._make_kv_chip("请求次数", "—", "sky")
        self.ai_ov_cost = self._make_kv_chip("预估费用", "—", "green")
        mrow.addWidget(self.ai_ov_total[0], 1)
        mrow.addWidget(self.ai_ov_reqs[0], 1)
        mrow.addWidget(self.ai_ov_cost[0], 1)
        tl.addLayout(mrow)

        self.ai_ov_stack = StackedBarWidget(22)
        tl.addWidget(self.ai_ov_stack)

        leg_row = QHBoxLayout()
        leg_row.setSpacing(20)
        self.ai_ov_leg = {}
        for key, label, col in (
            ("input", "输入", "sky"),
            ("output", "输出", "purple"),
            ("cache_read", "缓读", "green"),
            ("cache_write", "缓写", "amber"),
        ):
            ll = make_label(f"● {label} —", 28, col, mono=True)
            leg_row.addWidget(ll)
            self.ai_ov_leg[key] = (ll, label)
        tl.addLayout(leg_row)

        bot_split = QHBoxLayout()
        bot_split.setSpacing(20)
        self.ai_ov_chart = MiniBarChartWidget()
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
        box = StyledSubCard()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(24, 14, 24, 14)
        bl.setSpacing(4)
        lk = make_label(title, 28, "muted")
        lv = make_label(val, 38, color, bold=True, mono=True)
        bl.addWidget(lk)
        bl.addWidget(lv)
        return box, lv

    def _build_device_overlay(self):
        ov, lay, _, _ = self._make_overlay_shell("本机状态与趋势", "sky")

        top_row = QHBoxLayout()
        top_row.setSpacing(20)

        # Gauges card
        gc = StyledCard("Card")
        gl = QVBoxLayout(gc)
        gl.setContentsMargins(26, 26, 26, 26)
        gt = make_label("实时资源占用", 32, "muted", bold=True)
        gl.addWidget(gt)
        rings = QHBoxLayout()
        self.ov_cpu_ring = RingGauge("CPU", "sky")
        self.ov_ram_ring = RingGauge("RAM", "purple")
        rings.addWidget(self.ov_cpu_ring)
        rings.addWidget(self.ov_ram_ring)
        gl.addLayout(rings, 1)
        top_row.addWidget(gc, 1)

        # Sparkline card
        spc = StyledCard("Card")
        sl = QVBoxLayout(spc)
        sl.setContentsMargins(26, 26, 26, 26)
        sh = QHBoxLayout()
        st = make_label("CPU 负载趋势（近 60 秒）", 32, "muted", bold=True)
        self.ov_cpu_pct = make_label("0%", 28, "sky", bold=True, mono=True)
        sh.addWidget(st)
        sh.addStretch(1)
        sh.addWidget(self.ov_cpu_pct)
        sl.addLayout(sh)
        self.ov_spark = SparklineWidget()
        self.ov_spark.setMinimumHeight(240)
        sl.addWidget(self.ov_spark, 1)
        nr = QHBoxLayout()
        self.ov_net_down = make_label("↓ 0 KB/s", 28, "muted", mono=True)
        self.ov_net_up = make_label("↑ 0 KB/s", 28, "muted", mono=True)
        nr.addWidget(self.ov_net_down)
        nr.addStretch(1)
        nr.addWidget(self.ov_net_up)
        sl.addLayout(nr)
        top_row.addWidget(spc, 1)
        lay.addLayout(top_row, 3)

        # Hardware details card
        hwc = StyledCard("Card")
        hwl = QGridLayout(hwc)
        hwl.setContentsMargins(26, 26, 26, 26)
        hwl.setSpacing(20)
        self.ov_hw_vals = {}
        specs = [
            ("power", "电源状态", "green"),
            ("voltage", "电池电压", "text"),
            ("cycles", "循环次数", "text"),
            ("limit", "充电阈值", "sky"),
            ("mem", "内存占用", "purple"),
            ("disk", "根分区剩余", "text"),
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
            "todo": self.todo_overlay,
            "calendar": self.calendar_overlay,
        }

    def _stop_todo_scroller(self):
        sc = getattr(self, "todo_scroller", None)
        if sc is not None and sc.state() != QScroller.State.Inactive:
            sc.stop()

    def _on_todo_scroll_state_changed(self, state):
        if state == QScroller.State.Inactive and self._todo_render_pending and self.active_overlay == "todo":
            self._todo_render_pending = False
            self._render_todo_overlay()

    def _hide_overlays(self):
        self._stop_todo_scroller()
        for ov in self._overlay_map().values():
            ov.hide()
        self.active_overlay = None

    def open_overlay(self, name: str):
        ov = self._overlay_map().get(name)
        if not ov:
            return
        self.navigation_started.emit()
        self.setUpdatesEnabled(False)
        try:
            self._hide_overlays()
            self.home_page.hide()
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
            elif name == "todo":
                self._render_todo_overlay()
            elif name == "calendar":
                self._cal_go_today()
        finally:
            self.setUpdatesEnabled(True)
        self.navigation_finished.emit()

    def close_overlay(self, *_args):
        if self.active_overlay is None or self._closing_overlay:
            return
        self._closing_overlay = True
        self._stop_todo_scroller()
        QTimer.singleShot(0, self._finish_close_overlay)

    def _finish_close_overlay(self):
        try:
            self.navigation_started.emit()
            self.setUpdatesEnabled(False)
            try:
                self._hide_overlays()
                if hasattr(self, "home_page"):
                    self.home_page.show()
                self.update_clock(force=True)
                self.update_stats(force=True)
            finally:
                self.setUpdatesEnabled(True)
            self.navigation_finished.emit()
        finally:
            self._closing_overlay = False

    # ------------------------------------------------------------------
    # Settings Drawer
    # ------------------------------------------------------------------
    def _build_drawer(self):
        self.backdrop = QWidget(self)
        self.backdrop.setObjectName("Backdrop")
        self.backdrop.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.backdrop.hide()
        self.backdrop.mousePressEvent = lambda e: self.close_drawer()

        self.drawer_w = 900
        self.drawer = QFrame(self)
        self.drawer.setObjectName("Drawer")
        self.drawer.hide()

        dl = QVBoxLayout(self.drawer)
        dl.setContentsMargins(26, 26, 26, 26)
        dl.setSpacing(20)

        hdr = QHBoxLayout()
        htxt = QVBoxLayout()
        htitle = make_label("系统设置", 42, "text", bold=True)
        hsub = make_label("显示、天气与电池保护", 28, "dim")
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
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        QScroller.grabGesture(scroll.viewport(), QScroller.ScrollerGestureType.LeftMouseButtonGesture)
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 8, 0)
        il.setSpacing(20)

        appearance = QFrame()
        appearance.setObjectName("DrawerSection")
        section = card_layout(appearance)
        section.addWidget(make_label("主题外观", 32, "sky", bold=True))
        swatches = QGridLayout()
        swatches.setSpacing(14)
        swatches.setColumnStretch(0, 1)
        swatches.setColumnStretch(1, 1)
        self.theme_buttons = {}
        for index, theme in enumerate(THEMES.values()):
            button = QPushButton(swatch_icon(theme), theme.title)
            button.setIconSize(QSize(72, 40))
            button.clicked.connect(lambda checked=False, name=theme.name: self.set_theme(name))
            self.theme_buttons[theme.name] = button
            swatches.addWidget(button, index // 2, index % 2)
        section.addLayout(swatches)
        il.addWidget(appearance)

        # Section 1: Backlight & Sleep
        sec1 = QFrame()
        sec1.setObjectName("DrawerSection")
        s1 = QVBoxLayout(sec1)
        s1.setContentsMargins(26, 26, 26, 26)
        s1.setSpacing(20)
        t1 = make_label("屏幕与背光策略", 32, "sky", bold=True)
        s1.addWidget(t1)

        self.slider_lbl = make_label(f"日间亮度：{self.config.get('brightness_pct', 55)}%", 28, "text")
        s1.addWidget(self.slider_lbl)

        self.bright_slider = QSlider(Qt.Orientation.Horizontal)
        self.bright_slider.setRange(MIN_MANUAL_BRIGHTNESS, 100)
        self.bright_slider.setValue(max(MIN_MANUAL_BRIGHTNESS, min(100, int(self.config.get("brightness_pct", 55)))))
        self.bright_slider.setMinimumHeight(72)
        self.bright_slider.valueChanged.connect(self._on_brightness_changed)
        self.bright_slider.sliderReleased.connect(self._on_brightness_released)
        s1.addWidget(self.bright_slider)

        nrow = QHBoxLayout()
        nbp = int(self.config.get("night_brightness_pct", 20))
        nl = make_label(f"夜间低亮 ({self.config['night_start']}:00-{self.config['night_end']:02d}:00 · {nbp}%)", 28, "text")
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
        swx.setContentsMargins(26, 26, 26, 26)
        swx.setSpacing(16)
        twx = make_label("天气城市（Open-Meteo）", 32, "sky", bold=True)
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
        s2.setContentsMargins(26, 26, 26, 26)
        s2.setSpacing(18)
        t2 = make_label("电池保护（硬件阈值）", 32, "green", bold=True)
        s2.addWidget(t2)
        brow = QHBoxLayout()
        bl = make_label(f"{self.config.get('charge_start', 78)}% 恢复 → {self.config.get('charge_end', 80)}% 停充", 28, "text")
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
        s3.setContentsMargins(26, 26, 26, 26)
        s3.setSpacing(14)
        t3 = make_label(f"数据接口状态（端口 {self.config['api_port']}）", 32, "amber", bold=True)
        s3.addWidget(t3)
        for name, state in (
            ("天气预报 (Open-Meteo)", "已启用"),
            ("AI 5h/周额度 (PUT /v1/ai-usage)", "已就绪"),
            ("待办事项 (MCP / PUT /v1/todos)", "已配置 MCP" if self.mcp_config else "已就绪"),
            ("主题外观 (PUT /v1/theme)", "已就绪"),
        ):
            r = QHBoxLayout()
            lk = make_label(name, 28, "text")
            lv = make_label(state, 28, "dim")
            r.addWidget(lk)
            r.addStretch(1)
            r.addWidget(lv)
            s3.addLayout(r)
        il.addWidget(sec3)

        sleep_btn = QPushButton("立即息屏（轻触任意位置唤醒）")
        sleep_btn.setObjectName("SleepBtn")
        sleep_btn.clicked.connect(self.sleep_now)
        il.addWidget(sleep_btn)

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
        self.weather_data = None
        self.weather_state = "loading"
        self._render_weather_card()
        self._render_weather_overlay()
        self._update_city_buttons()
        self.refresh_weather()

    def _weather_key(self):
        return tuple(self.config.get(key) for key in ("weather_city", "weather_lat", "weather_lon"))

    def refresh_weather(self):
        if self._weather_request is not None:
            return
        self._weather_request = self._weather_key()
        set_pill_style(self.wx_pill, "更新中", "PillCached")
        set_pill_style(self.wx_ov_pill, "更新中", "PillCached")
        self.weather_worker.fetch_async(*self._weather_request, tz_offset=self._tz_offset())

    def _obsolete_weather_request(self):
        # The worker accepts one query at a time. Coalesce taps into the latest city.
        request, self._weather_request = self._weather_request, None
        if request is not None and request != self._weather_key():
            QTimer.singleShot(50, self.refresh_weather)
            return True
        return False

    def _on_weather_updated(self, snap: dict):
        if self._obsolete_weather_request():
            return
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
        # A cache hit emits both weather_updated and weather_error, in that order.
        if self._weather_request is None or self._obsolete_weather_request():
            return
        if not self.weather_data:
            self.weather_state = "offline"
            self._render_weather_card()
            self._render_weather_overlay()

    def _render_weather_card(self):
        d = self.weather_data or {}
        city = d.get("city") or self.config["weather_city"]
        self.wx_title_lbl.setText(self.wx_title_lbl.fontMetrics().elidedText(
            f"天气 · {city}", Qt.TextElideMode.ElideRight, 700
        ))
        state = "loading" if self._weather_request else d.get("freshness", self.weather_state)
        text, style = {
            "current": ("实时", "PillOnline"), "cached": ("已缓存", "PillCached"),
            "loading": ("更新中", "PillCached"), "offline": ("离线", "PillOffline"),
        }[state]
        set_pill_style(self.wx_pill, text, style)
        weather_icon(self.wx_icon_lbl, d, self.theme, 120)
        temp = d.get("temp")
        temp_str = f"{temp}°" if temp is not None else "--°"
        temp_pix = get_style(self.theme).big_digit_pixmap(temp_str, 11) if temp is not None else None
        if temp_pix is not None:
            self.wx_temp_lbl.setPixmap(temp_pix)
        else:
            self.wx_temp_lbl.setPixmap(QPixmap())
            self.wx_temp_lbl.setText(temp_str)
        self.wx_desc_lbl.setText(d.get("desc", "暂不可达" if state == "offline" else "读取中"))
        self.wx_updated_lbl.setText(f"更新 {d['updated_hhmm']}" if d.get("updated_hhmm") else "Open-Meteo")
        feels, humidity, wind = (d[k] if d.get(k) is not None else "--"
                                 for k in ("feels_like", "humidity", "wind_kmh"))
        self.wx_meta_lbl.setText(f"体感 {feels}°    ·    湿度 {humidity}%    ·    风速 {wind} km/h")
        self.sunrise_lbl.setText(f"日出 {d.get('sunrise', '--:--')}")
        self.sunset_lbl.setText(f"日落 {d.get('sunset', '--:--')}")
        for index, (icon, temps) in enumerate(self.wx_mini):
            self._forecast_day(index, icon, temps, 60)

    def _forecast_day(self, index, icon, temps, size):
        daily = (self.weather_data or {}).get("daily") or []
        item = daily[index] if index < len(daily) else {}
        weather_icon(icon, item, self.theme, size)
        low, high = (item[k] if item.get(k) is not None else "--" for k in ("min", "max"))
        temps.setText(f"{low}° / {high}°")
        return item

    def _render_weather_overlay(self):
        d = self.weather_data or {}
        city = d.get("city") or self.config["weather_city"]
        self.wx_ov_title.setText(self.wx_ov_title.fontMetrics().elidedText(
            f"天气预报 · {city}", Qt.TextElideMode.ElideRight, 1050
        ))
        status = self.wx_pill.text()
        if d.get("updated_hhmm"):
            status += f" · {d['updated_hhmm']}"
        set_pill_style(self.wx_ov_pill, status, self.wx_pill.objectName())
        weather_icon(self.wx_ov_icon, d, self.theme, 120)
        temp = d.get("temp")
        self.wx_ov_temp.setText(f"{temp}°C" if temp is not None else "--°C")
        self.wx_ov_desc.setText(self.wx_desc_lbl.text())
        self.wx_ov_meta.setText(self.wx_meta_lbl.text())
        self.wx_ov_sun.setText(f"{self.sunrise_lbl.text()} · {self.sunset_lbl.text()}")
        for index, fields in enumerate(self.wx_fc_cards):
            day, date, icon, desc, temps, rise, sunset = fields
            item = self._forecast_day(index, icon, temps, 116)
            day.setText(item.get("label", ("今天", "明天", "后天", "第 4 天", "第 5 天")[index]))
            date.setText(item.get("date", "--/--")[-5:].replace("-", "/"))
            desc.setText(item.get("desc", "--"))
            rise.setText(f"日出 {item.get('sunrise', '--:--')}")
            sunset.setText(f"日落 {item.get('sunset', '--:--')}")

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
        self.ai_online = online
        data = self.ai_data if isinstance(self.ai_data, dict) else {}
        if online:
            hhmm = fmt_reset_ts(data.get("received_epoch"), self._tz_offset())
            set_pill_style(self.ai_status_pill, f"在线 · {hhmm}", "PillOnline")
        else:
            set_pill_style(self.ai_status_pill, "主机离线", "PillOffline")

        for row, pool in zip(self.ai_pool_rows, quota_slots(data if online else {})):
            bar5, pct5, barw, pctw = row
            set_quota(bar5, pct5, pool.get("remaining_5h_pct"))
            set_quota(barw, pctw, pool.get("remaining_weekly_pct"))

        today = (data.get("windows") or {}).get("today") or {}
        self.ai_tok_bar.set_values(*(today.get(key) for key in ("input", "output", "cache_read", "cache_write")))
        self.ai_tok_summary.setText(f"今日 Token  {fmt_tokens(today.get('total_tokens'))}")
        suffix = " · 缓存" if today and not online else ""
        self.ai_requests.setText(f"{today.get('requests', '—')} 次{suffix}")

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

        for row, pool in zip(self.ai_ov_pools, quota_slots(d or {})):
            source, v5, b5, rs5, vw, bw, rsw = row
            src = str(pool.get("source") or ("—" if pool else "待接入"))
            stale = " · 过期" if pool.get("is_stale") else ""
            source.setText(source.fontMetrics().elidedText(src + stale, Qt.TextElideMode.ElideRight, 280))
            set_quota(b5, v5, pool.get("remaining_5h_pct"))
            set_quota(bw, vw, pool.get("remaining_weekly_pct"))
            rs5.setText(f"重置时间：{fmt_reset_ts(pool.get('reset_5h_epoch'), tz_off)}")
            rsw.setText(f"重置时间：{fmt_reset_ts(pool.get('reset_weekly_epoch'), tz_off, include_date=True)}")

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
            empty = make_label("暂无工具分布明细", 28, "dim")
            self.ai_ov_tools_box.addWidget(empty)
        else:
            for t in tools[:5]:
                row = QWidget()
                rl = QHBoxLayout(row)
                rl.setContentsMargins(0, 2, 0, 2)
                tn = make_label("", 28, bold=True)
                tn.setText(tn.fontMetrics().elidedText(str(t.get("name", "—")), Qt.TextElideMode.ElideRight, 360))
                tv = make_label(f"{fmt_tokens(t.get('total_tokens'))} · {t.get('requests', 0)}次", 28, "muted", mono=True)
                rl.addWidget(tn)
                rl.addStretch(1)
                rl.addWidget(tv)
                self.ai_ov_tools_box.addWidget(row)

    # ------------------------------------------------------------------
    # Todo Board
    # ------------------------------------------------------------------
    def _pushed_todo_snapshot(self, items, freshness):
        if items is None:
            return None
        entries = []
        for item in items:
            if not isinstance(item, dict):
                item = {"title": item}
            category = item.get("category")
            entries.append({
                "title": str(item.get("title") or "—"), "kind": "push", "readonly": True,
                "category": category if category in ("work", "study") else "other",
                "done": bool(item.get("done")),
            })
        return {
            "source": "push", "freshness": freshness,
            "updated_hhmm": fmt_reset_ts(time.time(), self._tz_offset()) if freshness == "current" else None,
            "journal_items": entries, "project_items": [], "counts": {"total": len(entries)},
        }

    def _on_todos_received(self, items: list):
        if not self.todo_mcp_synced:
            self.todo_snapshot = self._pushed_todo_snapshot(items, "current")
            self._render_todos()

    def refresh_todos(self):
        if not self.mcp_config or self.todo_fetching or self.todo_pending:
            return
        if self.todo_worker.fetch_async(self.mcp_config, self._tz_offset()):
            self.todo_fetching = True
            self.todo_notice.hide()
            self._update_todo_controls()

    def _on_mcp_todos_updated(self, snapshot):
        if snapshot["freshness"] == "current":
            self.todo_mcp_synced = True
            self.todo_fetching = False
        elif not self.todo_mcp_synced and self.todo_snapshot.get("source") == "push":
            return
        self.todo_snapshot = snapshot
        self._render_todos()

    def _on_todo_error(self, message):
        self.todo_fetching = False
        self._show_todo_notice(message)
        self._update_todo_controls()

    def _complete_todo(self, path, raw_line):
        if not self._can_complete_todos():
            return
        if self.todo_worker.complete_async(self.mcp_config, path, raw_line, self._tz_offset()):
            self.todo_pending = (path, raw_line)
            self._show_todo_notice("提交中...")
            self._update_todo_controls()

    def _on_todo_completed(self, ok, message):
        self.todo_pending = None
        if ok:
            self.refresh_todos()
        self._show_todo_notice(message, transient=ok)
        self._update_todo_controls()

    def _show_todo_notice(self, message, *, transient=False):
        self.todo_notice_timer.stop()
        self.todo_notice.setText(message)
        self.todo_notice.show()
        if transient:
            self.todo_notice_timer.start(2500)

    def _can_complete_todos(self):
        return bool(
            self.mcp_config and self.mcp_config.get("allow_complete_journal", True)
            and self.todo_mcp_synced and not self.todo_fetching and not self.todo_pending
        )

    def _update_todo_controls(self):
        self.todo_refresh_btn.setEnabled(bool(self.mcp_config and not self.todo_fetching and not self.todo_pending))
        self.todo_refresh_btn.setText("刷新中..." if self.todo_fetching else "立即刷新")
        can_complete = self._can_complete_todos()
        for btn in self.todo_complete_buttons:
            btn.setEnabled(can_complete)

    def _todo_pill(self, label, include_time=False):
        freshness = self.todo_snapshot["freshness"]
        total = self.todo_snapshot["counts"]["total"]
        if freshness == "current":
            hhmm = self.todo_snapshot.get("updated_hhmm")
            text = f"在线 · {hhmm} · {total} 项" if (include_time and hhmm) else f"在线 · {total} 项"
            set_pill_style(label, text, "PillOnline")
        elif freshness == "cached":
            set_pill_style(label, f"已缓存 · {total} 项", "PillCached")
        else:
            text, style = {
                "unconfigured": ("未配置", "PillReserved"),
                "offline": ("离线", "PillOffline"),
            }[freshness]
            set_pill_style(label, text, style)

    def _render_todos(self):
        self._render_todo_card()
        if self.active_overlay == "todo":
            self._render_todo_overlay()
        elif self.active_overlay == "calendar":
            self._render_calendar_overlay()

    def _render_todo_card(self):
        snapshot = self.todo_snapshot
        standalone_projects = [p for p in snapshot["project_items"] if not p.get("linked_in_journal")]
        items = [item for item in snapshot["journal_items"] if not item["done"]] + standalone_projects
        self._todo_pill(self.td_pill)
        hhmm = snapshot.get("updated_hhmm")
        self.todo_footer.setText(f"更新 {hhmm}" if hhmm else "等待同步" if self.mcp_config else "未配置 MCP")
        self.todo_card_empty.setText("暂无未完成的待办")
        self.todo_card_empty.setVisible(not items and snapshot["freshness"] in ("current", "cached"))

        for index, (divider, row, check, title, badge) in enumerate(self.todo_rows):
            visible = index < len(items)
            divider.setVisible(visible)
            row.setVisible(visible)
            if not visible:
                continue
            item = items[index]
            is_project = item["kind"] == "project"
            check.setVisible(not is_project)
            if not is_project:
                cb_pix = get_style(self.theme).checkbox_pixmap(False, 36)
                if cb_pix is not None:
                    check.setPixmap(cb_pix)
                else:
                    check.setPixmap(QPixmap())
                    check.setText("☐")
            if is_project:
                set_pill_style(badge, f"{item['done_count']}/{item['total_count']}", "PillReserved")
            elif item.get("total_count"):
                set_pill_style(badge, f"{item['done_count']}/{item['total_count']}", "PillReserved")
            elif item.get("due"):
                set_pill_style(badge, item["due"][5:], "PillCached")
            else:
                set_pill_style(badge, TODO_CATEGORY_LABELS[item["category"]], "BadgePill")
            badge.adjustSize()
            badge_w = max(badge.sizeHint().width(), 88)
            badge.setMinimumWidth(badge_w)
            p_label = {1: "[急]", 2: "[高]"}.get(item.get("priority", 4), "")
            raw_title = f"{p_label} {item['title']}".strip() if p_label else item["title"]
            text = " ".join(raw_title.split())
            width = row.parentWidget().width() - 68 - 14 - badge_w
            if not is_project:
                width -= check.width() + 14
            title.setText(title.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(80, width)))

    def _select_todo_filter(self, key):
        self._stop_todo_scroller()
        self._todo_render_pending = False
        self.todo_filter = key
        self.todo_scroll.verticalScrollBar().setValue(0)
        self._render_todo_overlay()

    def _render_todo_overlay(self):
        sc = getattr(self, "todo_scroller", None)
        if sc is not None and sc.state() != QScroller.State.Inactive:
            self._todo_render_pending = True
            return
        self._todo_pill(self.todo_ov_pill, include_time=True)
        for key, btn in self.todo_tabs.items():
            object_name = "TabBtnActive" if key == self.todo_filter else "TabBtn"
            if btn.objectName() != object_name:
                btn.setObjectName(object_name)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

        scroll = self.todo_scroll.verticalScrollBar()
        scroll_position = scroll.value()
        self.todo_complete_buttons.clear()
        layout = self.todo_list_layout
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

        key = self.todo_filter
        if key == "project":
            filtered = list(self.todo_snapshot["project_items"])
        else:
            standalone_projects = [p for p in self.todo_snapshot["project_items"] if not p.get("linked_in_journal")]
            items = self.todo_snapshot["journal_items"] + standalone_projects
            filtered = [item for item in items if key == "all" or item["category"] == key]
        for item in filtered:
            layout.addWidget(self._todo_detail_row(item))
        if not filtered:
            empty = {
                "offline": "等待同步", "unconfigured": "未配置 MCP",
            }.get(self.todo_snapshot["freshness"], "暂无待办")
            layout.addWidget(make_label(empty, 32, "muted", center=True))
        layout.addStretch(1)
        layout.activate()
        scroll.setValue(scroll_position)
        self._update_todo_controls()

    def _todo_detail_row(self, item):
        card = StyledCard("Card")
        card.apply_theme(self.theme)
        layout = card_layout(card)
        header = QHBoxLayout()
        header.setSpacing(20)
        is_project = item["kind"] == "project"
        st = get_style(self.theme)
        if item["kind"] == "journal" and not item["readonly"]:
            cb_pix = st.checkbox_pixmap(False, 40)
            btn = QPushButton("" if cb_pix is not None else "☐")
            if cb_pix is not None:
                btn.setIcon(QIcon(cb_pix))
                btn.setIconSize(QSize(40, 40))
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setFixedSize(88, 76)
            btn.setAccessibleName(f"完成 {item['title']}")
            btn.clicked.connect(lambda checked, path=item["path"], line=item["raw_line"]: self._complete_todo(path, line))
            self.todo_complete_buttons.append(btn)
            header.addWidget(btn)
        elif not is_project:
            cb_pix = st.checkbox_pixmap(bool(item["done"]), 36)
            lbl_cb = make_label("" if cb_pix is not None else ("☑" if item["done"] else "☐"), 38, "muted")
            if cb_pix is not None:
                lbl_cb.setPixmap(cb_pix)
            header.addWidget(lbl_cb)
        title = make_label(item["title"], 34, bold=True)
        title.setWordWrap(True)
        header.addWidget(title, 1)
        badge = QLabel()
        if is_project:
            set_pill_style(badge, f"大任务 · 只读 · {item['done_count']}/{item['total_count']}", "PillReserved")
        else:
            if item.get("due"):
                header.addWidget(make_label(f"截止 {item['due']}", 28, "muted"))
            set_pill_style(badge, TODO_CATEGORY_LABELS[item["category"]], "BadgePill")
        header.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)
        if is_project and item["subtasks"]:
            div = rule()
            div.apply_theme(self.theme)
            layout.addWidget(div)
            for subtask in item["subtasks"]:
                check, tone = ("☑", "muted") if subtask["done"] else ("☐", "text")
                cb_pix = st.checkbox_pixmap(bool(subtask["done"]), 28)
                if cb_pix is not None:
                    srow = QHBoxLayout()
                    srow.setSpacing(12)
                    ic = QLabel()
                    ic.setPixmap(cb_pix)
                    ic.setFixedSize(28, 28)
                    slbl = make_label(subtask["title"], 28, tone)
                    slbl.setWordWrap(True)
                    srow.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
                    srow.addWidget(slbl, 1)
                    layout.addLayout(srow)
                else:
                    label = make_label(f"{check}  {subtask['title']}", 28, tone)
                    label.setWordWrap(True)
                    layout.addWidget(label)
        return card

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

        lim = f"{self.config.get('charge_start', 78)}%→{self.config.get('charge_end', 80)}%" if self.config.get("battery_limit_enabled", True) else "未限制"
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
        clamped = max(MIN_MANUAL_BRIGHTNESS, min(100, int(val)))
        self.config["brightness_pct"] = clamped
        self.slider_lbl.setText(f"日间亮度：{clamped}%")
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
        self.night_wake_until = 0.0
        self.manual_sleep = True
        self.apply_backlight(0)

    def wake_screen(self):
        if self.screen_is_off:
            self.manual_sleep = False
            self.night_wake_until = time.monotonic() + 300.0
            self.apply_backlight()

    def toggle_power(self):
        if self.screen_is_off:
            self.manual_sleep = False
            self.night_wake_until = time.monotonic() + 300.0
            self.apply_backlight()
        else:
            self.night_wake_until = 0.0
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
            ns = int(self.config.get("night_start", 18))
            ne = int(self.config.get("night_end", 7))
            in_night = (hour >= ns or hour < ne) if ns > ne else (ns <= hour < ne)
            if in_night and self.config.get("night_auto_off", True) and time.monotonic() >= self.night_wake_until:
                pct = max(0, min(100, int(self.config.get("night_brightness_pct", 20))))
            else:
                pct = max(MIN_MANUAL_BRIGHTNESS, min(100, int(self.config.get("brightness_pct", 55))))
        if pct == 0:
            if self._last_bl_power != 4 and write_text(os.path.join(BL_DIR, "bl_power"), 4):
                self._last_bl_power = 4
        else:
            target_val = int(round(max_b * pct / 100.0))
            if target_val != self._last_bl_val and write_text(os.path.join(BL_DIR, "brightness"), target_val):
                self._last_bl_val = target_val
            if self._last_bl_power != 0 and write_text(os.path.join(BL_DIR, "bl_power"), 0):
                self._last_bl_power = 0
        self.screen_is_off = (pct == 0)

    def apply_battery_limit(self):
        if DESKTOP_MODE or not os.path.isdir(BAT_DIR):
            return
        start_p = os.path.join(BAT_DIR, "charge_control_start_threshold")
        end_p = os.path.join(BAT_DIR, "charge_control_end_threshold")
        try:
            s, e = (
                (int(self.config.get("charge_start", 78)), int(self.config.get("charge_end", 80)))
                if self.config.get("battery_limit_enabled", True)
                else (95, 100)
            )
        except (TypeError, ValueError):
            return
        if not (0 <= s < e <= 100):
            return
        try:
            cur_start = int(read_text(start_p, "-1"))
            cur_end = int(read_text(end_p, "100"))
        except ValueError:
            cur_start, cur_end = -1, 100
        if (cur_start, cur_end) == (s, e):
            return
        if s < cur_end:
            write_text(start_p, s)
            write_text(end_p, e)
        else:
            write_text(end_p, e)
            write_text(start_p, s)

    # ------------------------------------------------------------------
    # Periodic updates
    # ------------------------------------------------------------------
    def update_clock(self, force=False):
        if self.active_overlay is not None and not force:
            return
        tz = timezone(timedelta(hours=self._tz_offset()))
        now = datetime.now(tz)
        hh_s, mm_s, ss_s = now.strftime("%H"), now.strftime("%M"), now.strftime("%S")
        st = get_style(self.theme)
        hh_pix = st.big_digit_pixmap(hh_s, 16)
        if hh_pix is not None:
            self.hh_lbl.setPixmap(hh_pix)
            self.colon_lbl.setPixmap(st.big_digit_pixmap(":", 16, role="sky"))
            self.mm_lbl.setPixmap(st.big_digit_pixmap(mm_s, 16))
            self.ss_lbl.setPixmap(st.big_digit_pixmap(ss_s, 8, role="sky"))
        else:
            self.hh_lbl.setPixmap(QPixmap())
            self.colon_lbl.setPixmap(QPixmap())
            self.mm_lbl.setPixmap(QPixmap())
            self.ss_lbl.setPixmap(QPixmap())
            self.hh_lbl.setText(hh_s)
            self.colon_lbl.setText(":")
            self.mm_lbl.setText(mm_s)
            self.ss_lbl.setText(ss_s)
        self.date_lbl.setText(f"{now.year}年{now.month}月{now.day}日")
        self.weekday_lbl.setText(WEEKDAYS_CN[now.weekday()])
        d = now.date()
        self.lunar_lbl.setText(lunar_full_text(d))
        hol_name, days_away = next_major_countdown(d)
        hi_urgent = self.theme.red
        hi_normal = self.theme.amber
        if days_away == 0:
            set_pill_style(
                self.holiday_pill,
                f"今日 <span style='font-size:38px;font-weight:800;color:{self.theme.text};'>{hol_name}</span> 快乐",
                "HolidayToday",
            )
        elif days_away <= 7:
            set_pill_style(
                self.holiday_pill,
                f"距 <span style='font-size:38px;font-weight:800;color:{hi_urgent};'>{hol_name}</span> 还有 <span style='font-size:36px;font-weight:800;color:{self.theme.text};'>{days_away}</span> 天",
                "HolidayUrgent",
            )
        else:
            set_pill_style(
                self.holiday_pill,
                f"距 <span style='font-size:36px;font-weight:800;color:{hi_normal};'>{hol_name}</span> <span style='font-size:34px;font-weight:800;color:{self.theme.text};'>{days_away}</span> 天",
                "HolidayNormal",
            )

    def _write_heartbeat(self):
        if DESKTOP_MODE:
            return
        try:
            tmp = "/run/ipad-dash.heartbeat.tmp"
            with open(tmp, "w") as f:
                f.write(f"{time.monotonic():.2f}\n")
            os.replace(tmp, "/run/ipad-dash.heartbeat")
        except OSError:
            pass

    def update_stats(self, force=False):
        self._write_heartbeat()
        self.sampler.tick()
        bat_cap, bat_status, bat_temp, _, _, _, bat_online = get_battery_info()
        ram_pct, ram_used, _ = get_mem_info()
        free_str = get_free_storage()
        up_str = get_uptime()

        now_m = time.monotonic()
        if now_m - self.last_ip_check >= 15.0:
            self.last_ip_check = now_m
            self.ip_str = get_wifi_ip()
            if self.active_overlay is None or force:
                self.ip_label.setText(self.ip_str)
            self.apply_backlight()

        if self.active_overlay is None or force:
            self.bat_widget.set_state(bat_cap, bat_status, bat_online)
            self.stat_labels["temp"].setText(bat_temp)
            self.stat_labels["bat"].setText(f"{bat_cap}%")
            self.stat_labels["mem"].setText(f"{ram_used}M")
            self.stat_labels["disk"].setText(free_str)
            self.stat_labels["up"].setText(up_str)
            self.stat_labels["cpu"].setText(f"{self.sampler.cpu_pct}%")
            self.stat_bars["cpu"].set_percent(self.sampler.cpu_pct)
            self.stat_bars["mem"].set_percent(ram_pct)

        if self.active_overlay == "device":
            self._render_device_overlay()
        # Avoid rebuilding the chart and tools on every sample.
        if self._ai_is_online() != self.ai_online:
            if self.active_overlay is None or force:
                self._render_ai_card()
            if self.active_overlay == "ai":
                self._render_ai_overlay()

    def closeEvent(self, event):
        self.keys.stop()
        self.api_server.stop()
        super().closeEvent(event)


class DashboardHost(QGraphicsView):
    def __init__(self, widget):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        scene = QGraphicsScene(0, 0, 2048, 1536, self)
        self.proxy = scene.addWidget(widget)
        self.proxy.setFlag(QGraphicsItem.GraphicsItemFlag.ItemUsesExtendedStyleOption, True)
        self.setScene(scene)
        self.setSceneRect(0, 0, 2048, 1536)
        self._navigation_paint = False
        self._previous_update_mode = self.viewportUpdateMode()
        widget.navigation_started.connect(self.begin_navigation)
        widget.navigation_finished.connect(self.finish_navigation)
        widget.theme_changed.connect(self.apply_theme)
        self.apply_theme(widget.theme)

    def begin_navigation(self):
        if not self._navigation_paint:
            self._previous_update_mode = self.viewportUpdateMode()
        self._navigation_paint = True
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)

    def finish_navigation(self):
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._navigation_paint and event.region().contains(self.viewport().rect()):
            self._navigation_paint = False
            self.setViewportUpdateMode(self._previous_update_mode)

    def apply_theme(self, theme):
        self.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform,
            DESKTOP_MODE and get_style(theme).smooth_pixmap_transform(),
        )
        self.setBackgroundBrush(QColor(theme.bg))
        self.scene().setBackgroundBrush(QColor(theme.bg))
        self.viewport().update()


class RotatedHost(DashboardHost):
    """Host 2048x1536 landscape dashboard on native 1536x2048 portrait linuxfb (-90 deg)."""

    def __init__(self, widget):
        super().__init__(widget)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
        self._previous_update_mode = self.viewportUpdateMode()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setViewportMargins(0, 0, 0, 0)
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.rotate(-90)
        self.centerOn(1024, 768)


class DesktopPreviewHost(DashboardHost):
    """Scaled 1024x768 landscape preview window for desktop development."""

    def __init__(self, widget):
        super().__init__(widget)
        self.setWindowTitle("iPad mini 2 Dashboard — Preview (50%)")
        self.scale(0.5, 0.5)
        self.resize(1024, 768)


def main():
    signal.signal(signal.SIGTERM, lambda s, f: QApplication.quit())
    signal.signal(signal.SIGINT, lambda s, f: QApplication.quit())
    app = QApplication(sys.argv)
    win = DashboardWindow()
    # Touch-only UI: drop keyboard focus so no focus rectangle (gray box) appears after taps.
    for w in win.findChildren(QAbstractButton) + win.findChildren(QSlider):
        w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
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
