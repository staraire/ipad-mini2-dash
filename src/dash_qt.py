#!/usr/bin/env python3
"""
iPad mini 2 (j85) 2K Dark Bento Dashboard — PyQt6 (Qt 6 linuxfb + evdevtouch)

Run via OpenRC service (/etc/init.d/ipad-dash) with:
  QT_QPA_PLATFORM=linuxfb:fb=/dev/fb0
  QT_QPA_GENERIC_PLUGINS=evdevtouch:/dev/input/event1
  QT_QPA_FB_HIDECURSOR=1
"""
import glob
import json
import os
import select
import signal
import struct
import threading
import time
from datetime import datetime, timedelta, timezone

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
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

BASE_DIR = "/opt/ipad-dash"
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
BAT_DIR = "/sys/class/power_supply/battery"
CHARGER_ONLINE_PATH = "/sys/class/power_supply/lightning/online"
KEY_DEV = "/dev/input/event0"
BL_DIRS = sorted(glob.glob("/sys/class/backlight/*"))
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
    "pc_monitor_url": "",
    "weather_city": "",
    "custom_plugins": [],
}

# Colors (Dark Bento palette)
C_BG = "#0b0f19"
C_CARD = "#131b2e"
C_CARD_ALT = "#16233d"
C_BORDER = "#202c42"
C_TEXT = "#e6edf7"
C_MUTED = "#94a3b8"
C_DIM = "#64748b"
C_SKY = "#38bdf8"
C_PURPLE = "#a78bfa"
C_GREEN = "#34d399"
C_AMBER = "#fbbf24"
C_RED = "#f87171"
C_TRACK = "#263147"

APP_QSS = f"""
QWidget {{
    font-family: "WenQuanYi Zen Hei", "DejaVu Sans", sans-serif;
    color: {C_TEXT};
}}
QMainWindow, #CentralWidget {{
    background-color: {C_BG};
}}
QFrame#Card {{
    background-color: {C_CARD};
    border: 2px solid {C_BORDER};
    border-radius: 32px;
}}
QFrame#CardAlt {{
    background-color: {C_CARD_ALT};
    border: 2px solid {C_BORDER};
    border-radius: 32px;
}}
QLabel#BadgePill {{
    background-color: #143852;
    color: {C_SKY};
    border-radius: 26px;
    padding: 8px 26px;
    font-family: "DejaVu Sans", sans-serif;
    font-weight: 700;
    font-size: 24px;
}}
QLabel#IpLabel {{
    color: {C_MUTED};
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 24px;
}}
QPushButton#GearBtn {{
    background-color: #1a2438;
    border: 2px solid #28344a;
    border-radius: 38px;
    font-size: 36px;
    color: {C_TEXT};
}}
QPushButton#GearBtn:pressed {{
    background-color: #263552;
}}
QFrame#Drawer {{
    background-color: #0f172a;
    border-left: 3px solid #28344a;
}}
QFrame#DrawerSection {{
    background-color: #1a243a;
    border: 2px solid {C_BORDER};
    border-radius: 24px;
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: #334155;
    border-radius: 4px;
    min-height: 40px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QSlider::groove:horizontal {{
    height: 18px;
    background: {C_TRACK};
    border-radius: 9px;
}}
QSlider::sub-page:horizontal {{
    background: {C_SKY};
    border-radius: 9px;
}}
QSlider::handle:horizontal {{
    background: #ffffff;
    border: 3px solid {C_SKY};
    width: 44px;
    height: 44px;
    margin: -15px 0px;
    border-radius: 24px;
}}
QPushButton#DoneBtn {{
    background-color: #143852;
    color: {C_SKY};
    border: 2px solid {C_SKY};
    border-radius: 18px;
    padding: 10px 30px;
    font-size: 28px;
    font-weight: 600;
}}
QPushButton#SleepBtn {{
    background-color: #2c364c;
    color: {C_TEXT};
    border: 2px solid #3c4b69;
    border-radius: 22px;
    padding: 20px;
    font-size: 30px;
}}
QPushButton#SleepBtn:pressed {{
    background-color: #3a4864;
}}
"""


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
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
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
    cap = read_text(os.path.join(BAT_DIR, "capacity"), "--")
    status = read_text(os.path.join(BAT_DIR, "status"), "")
    temp_raw = read_text(os.path.join(BAT_DIR, "temp"), "")
    pwr_raw = read_text(os.path.join(BAT_DIR, "power_avg"), "")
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
    return cap, status, temp, pwr, cyc, online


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
        return 0, 0, 952


def get_free_storage():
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
        return "--"


def fmt_rate(bps):
    return f"{bps / 1048576:.1f} MB/s" if bps >= 1048576 else f"{bps / 1024:.0f} KB/s"


class SystemSampler:
    def __init__(self):
        self.prev_cpu = None
        self.prev_net = None
        self.prev_t = time.monotonic()
        self.cpu_pct = 0
        self.net_down = 0.0
        self.net_up = 0.0
        self.cpu_hist = [4] * 28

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


class BatteryWidget(QWidget):
    """Crisp iOS-style anti-aliased battery icon with charging status pill and percentage."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cap = 0
        self.charging = False
        self.online = False
        self.setFixedSize(330, 50)

    def set_state(self, cap_str, status, online=False):
        try:
            self.cap = max(0, min(100, int(cap_str)))
        except ValueError:
            self.cap = 0
        self.charging = (status == "Charging")
        self.online = bool(online)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.charging:
            pill_text, pill_bg, pill_fg, pill_border = "充电中", QColor("#0f382a"), QColor(C_GREEN), QColor(C_GREEN)
        elif self.online:
            pill_text, pill_bg, pill_fg, pill_border = "已插电·未充", QColor("#142b42"), QColor(C_SKY), QColor(C_SKY)
        else:
            pill_text, pill_bg, pill_fg, pill_border = "未充电", QColor("#1e293b"), QColor(C_MUTED), QColor("#334155")

        if self.charging or self.cap >= 40:
            fill_c = QColor(C_GREEN)
        elif self.cap >= 20:
            fill_c = QColor(C_AMBER)
        else:
            fill_c = QColor(C_RED)

        # Charging status pill on left
        p.setBrush(pill_bg)
        p.setPen(QPen(pill_border, 1.8))
        p.drawRoundedRect(QRectF(0, 7, 146, 36), 18, 18)
        p.setPen(pill_fg)
        fp = QFont("WenQuanYi Zen Hei", 15)
        fp.setBold(True)
        p.setFont(fp)
        p.drawText(QRectF(0, 7, 146, 36), Qt.AlignmentFlag.AlignCenter, pill_text)

        # Compact percentage text in middle
        p.setPen(fill_c)
        f = QFont("DejaVu Sans Mono", 18)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRect(154, 0, 80, self.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{self.cap}%")

        # Battery shell on right
        bx, by, bw, bh = 246, 9, 68, 32
        p.setPen(QPen(QColor(C_MUTED), 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 7, 7)

        # Positive terminal nub
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C_MUTED))
        p.drawRoundedRect(QRectF(bx + bw + 3, by + 9, 5, 14), 2.5, 2.5)

        # Inner fill bar
        pad = 4.5
        max_w = bw - pad * 2
        inner_w = max_w * (self.cap / 100.0)
        if inner_w > 0:
            p.setBrush(fill_c)
            p.drawRoundedRect(QRectF(bx + pad, by + pad, max(6.0, inner_w), bh - pad * 2), 4, 4)

        # Charging bolt
        if self.charging:
            cx, cy = bx + bw / 2.0, by + bh / 2.0
            bolt = QPolygonF([
                QPointF(cx + 3, cy - 10),
                QPointF(cx - 6, cy + 1),
                QPointF(cx - 1, cy + 1),
                QPointF(cx - 3, cy + 10),
                QPointF(cx + 6, cy - 1),
                QPointF(cx + 1, cy - 1),
            ])
            p.setBrush(QColor(C_BG))
            p.drawPolygon(bolt)


class RingGauge(QWidget):
    """Smooth anti-aliased circular gauge widget."""

    def __init__(self, label, color_hex, parent=None):
        super().__init__(parent)
        self.label = label
        self.color = QColor(color_hex)
        self.value = 0
        self.setMinimumSize(230, 230)

    def set_value(self, val):
        v = max(0, min(100, int(val)))
        if v != self.value:
            self.value = v
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 28
        x = (self.width() - side) / 2.0
        y = (self.height() - side) / 2.0
        rect = QRectF(x, y, side, side)
        thick = max(16.0, side * 0.095)

        track_pen = QPen(QColor(C_TRACK), thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        p.drawArc(rect, 0, 360 * 16)

        if self.value > 0:
            val_pen = QPen(self.color, thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(val_pen)
            p.drawArc(rect, 90 * 16, -int(360 * 16 * (self.value / 100.0)))

        # Center text
        p.setPen(QColor(C_TEXT))
        fv = QFont("DejaVu Sans", 30)
        fv.setBold(True)
        p.setFont(fv)
        p.drawText(QRectF(x, y + side * 0.24, side, side * 0.34), Qt.AlignmentFlag.AlignCenter, f"{self.value}%")

        p.setPen(QColor(C_MUTED))
        fl = QFont("DejaVu Sans", 17)
        p.setFont(fl)
        p.drawText(QRectF(x, y + side * 0.56, side, side * 0.2), Qt.AlignmentFlag.AlignCenter, self.label)


class SparklineWidget(QWidget):
    """Smooth anti-aliased trend line chart with gradient fill."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = [4] * 28
        self.setMinimumHeight(200)

    def set_data(self, values):
        self.data = list(values)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        pad_y = 14.0
        usable_h = max(10.0, h - pad_y * 2)

        # Subtle grid lines
        p.setPen(QPen(QColor("#202c44"), 1.5))
        for frac in (0.0, 0.5, 1.0):
            gy = pad_y + usable_h * frac
            p.drawLine(QPointF(0, gy), QPointF(w, gy))

        n = len(self.data)
        if n < 2:
            return
        pts = [
            QPointF(w * i / (n - 1), pad_y + usable_h * (1.0 - max(2, min(100, v)) / 100.0))
            for i, v in enumerate(self.data)
        ]

        area = QPainterPath()
        area.moveTo(0, h - pad_y)
        for pt in pts:
            area.lineTo(pt)
        area.lineTo(w, h - pad_y)
        area.closeSubpath()

        grad = QLinearGradient(0, pad_y, 0, h - pad_y)
        grad.setColorAt(0.0, QColor(56, 189, 248, 70))
        grad.setColorAt(1.0, QColor(56, 189, 248, 6))
        p.setBrush(grad)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(area)

        line = QPainterPath()
        line.moveTo(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        p.setPen(QPen(QColor(C_SKY), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line)


class ToggleSwitch(QCheckBox):
    """Touch-friendly iOS-style toggle switch."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setFixedSize(98, 52)
        self.setCursor(Qt.CursorShape.BlankCursor)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bg = QColor(C_SKY) if self.isChecked() else QColor("#374151")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2.0, h / 2.0)

        r = h - 10
        kx = w - r - 5 if self.isChecked() else 5
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(kx, 5, r, r))


class KeyWatcher(QObject):
    wake_requested = pyqtSignal()
    power_toggled = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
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
        save_config(self.config)
        self.sampler = SystemSampler()
        self.sampler.tick()
        self.manual_sleep = False
        self.screen_is_off = False
        self.drawer_open = False
        self.last_ip_check = 0.0
        self.ip_str = get_wifi_ip()

        self.setCursor(Qt.CursorShape.BlankCursor)
        self.apply_backlight()
        self.apply_battery_limit()

        self._build_ui()
        self._build_drawer()

        # Timers
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(500)

        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self.update_stats)
        self.stats_timer.start(2000)

        self.update_clock()
        self.update_stats()

        # Hardware Home / Power key watcher
        self.keys = KeyWatcher()
        self.keys.wake_requested.connect(self.wake_screen)
        self.keys.power_toggled.connect(self.toggle_power)
        self.keys.start()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(64, 46, 64, 58)
        root.setSpacing(34)

        # --- Top Bar ---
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
                self.gear_btn.setIconSize(QRect(0, 0, 38, 38).size())
            except Exception:
                self.gear_btn.setText("⚙")
        else:
            self.gear_btn.setText("⚙")
        self.gear_btn.clicked.connect(self.open_drawer)
        top.addWidget(self.gear_btn)
        root.addLayout(top)

        # --- Main Grid ---
        grid = QGridLayout()
        grid.setSpacing(34)

        # Row 1 Left: Big Clock
        clock_card = QFrame()
        clock_card.setObjectName("Card")
        cc = QVBoxLayout(clock_card)
        cc.setContentsMargins(52, 44, 52, 44)
        cc_top = QHBoxLayout()
        tz_lbl = QLabel(f"北京时间 · UTC+{self.config.get('tz_offset', 8)}")
        tz_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:30px;")
        self.weekday_lbl = QLabel("星期一")
        self.weekday_lbl.setStyleSheet(f"color:{C_SKY}; font-size:30px; font-weight:600;")
        cc_top.addWidget(tz_lbl)
        cc_top.addStretch(1)
        cc_top.addWidget(self.weekday_lbl)
        cc.addLayout(cc_top)
        cc.addStretch(1)

        hm_row = QHBoxLayout()
        hm_row.setSpacing(10)
        self.hh_lbl = QLabel("00")
        self.colon_lbl = QLabel(":")
        self.mm_lbl = QLabel("00")
        self.ss_lbl = QLabel("00")
        big_style = f"font-family:'DejaVu Sans',sans-serif; font-weight:700; font-size:178px; color:{C_TEXT};"
        self.hh_lbl.setStyleSheet(big_style)
        self.mm_lbl.setStyleSheet(big_style)
        self.colon_lbl.setStyleSheet(f"font-family:'DejaVu Sans',sans-serif; font-weight:700; font-size:168px; color:{C_SKY}; padding-bottom:18px;")
        self.ss_lbl.setStyleSheet(f"font-family:'DejaVu Sans',sans-serif; font-weight:700; font-size:74px; color:{C_SKY}; padding-left:18px; padding-top:88px;")
        hm_row.addWidget(self.hh_lbl)
        hm_row.addWidget(self.colon_lbl)
        hm_row.addWidget(self.mm_lbl)
        hm_row.addWidget(self.ss_lbl)
        hm_row.addStretch(1)
        cc.addLayout(hm_row)
        cc.addStretch(1)

        self.date_lbl = QLabel("2026年12月28日")
        self.date_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:36px;")
        cc.addWidget(self.date_lbl)
        grid.addWidget(clock_card, 0, 0, 1, 7)

        # Row 1 Right: Weather (reserved) + live power status
        weather_card = QFrame()
        weather_card.setObjectName("CardAlt")
        wc = QVBoxLayout(weather_card)
        wc.setContentsMargins(48, 44, 48, 44)
        wc_top = QHBoxLayout()
        wt = QLabel("天气（预留）")
        wt.setStyleSheet(f"color:{C_MUTED}; font-size:30px;")
        wtag = QLabel("待接入")
        wtag.setStyleSheet(f"color:{C_DIM}; font-size:26px;")
        wc_top.addWidget(wt)
        wc_top.addStretch(1)
        wc_top.addWidget(wtag)
        wc.addLayout(wc_top)
        wc.addStretch(1)

        wmid = QHBoxLayout()
        self.weather_temp_lbl = QLabel("--°")
        self.weather_temp_lbl.setStyleSheet(f"font-family:'DejaVu Sans',sans-serif; font-weight:700; font-size:112px; color:{C_TEXT};")
        wunit = QLabel("C")
        wunit.setStyleSheet(f"color:{C_MUTED}; font-size:42px; padding-top:36px;")
        wmid.addWidget(self.weather_temp_lbl)
        wmid.addWidget(wunit)
        wmid.addStretch(1)
        wc.addLayout(wmid)

        self.power_lbl = QLabel("电源状态 · --")
        self.power_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:28px;")
        wc.addWidget(self.power_lbl)
        wc.addStretch(1)

        wc_bot = QHBoxLayout()
        self.cycle_lbl = QLabel("循环 -- 次")
        self.cycle_lbl.setStyleSheet(f"color:{C_DIM}; font-size:26px;")
        self.bright_badge_lbl = QLabel(f"亮度 {self.config.get('brightness_pct', 55)}%")
        self.bright_badge_lbl.setStyleSheet(f"color:{C_SKY}; font-size:26px;")
        wc_bot.addWidget(self.cycle_lbl)
        wc_bot.addStretch(1)
        wc_bot.addWidget(self.bright_badge_lbl)
        wc.addLayout(wc_bot)
        grid.addWidget(weather_card, 0, 7, 1, 5)

        # Row 2 Left: CPU & RAM Ring Gauges
        perf_card = QFrame()
        perf_card.setObjectName("Card")
        pc = QVBoxLayout(perf_card)
        pc.setContentsMargins(40, 34, 40, 34)
        ptitle = QLabel("本机性能")
        ptitle.setStyleSheet(f"color:{C_MUTED}; font-size:30px;")
        pc.addWidget(ptitle)
        rings = QHBoxLayout()
        rings.setSpacing(12)
        self.cpu_ring = RingGauge("CPU", C_SKY)
        self.ram_ring = RingGauge("RAM", C_PURPLE)
        rings.addWidget(self.cpu_ring)
        rings.addWidget(self.ram_ring)
        pc.addLayout(rings, 1)
        grid.addWidget(perf_card, 1, 0, 1, 4)

        # Row 2 Middle: Trend Sparkline + Net Speed
        trend_card = QFrame()
        trend_card.setObjectName("Card")
        tc = QVBoxLayout(trend_card)
        tc.setContentsMargins(40, 34, 40, 34)
        tc_top = QHBoxLayout()
        tt = QLabel("负载趋势（预留PC源）")
        tt.setStyleSheet(f"color:{C_MUTED}; font-size:30px;")
        self.trend_pct_lbl = QLabel("0%")
        self.trend_pct_lbl.setStyleSheet(f"color:{C_SKY}; font-family:'DejaVu Sans Mono',monospace; font-size:28px; font-weight:700;")
        tc_top.addWidget(tt)
        tc_top.addStretch(1)
        tc_top.addWidget(self.trend_pct_lbl)
        tc.addLayout(tc_top)

        self.spark = SparklineWidget()
        tc.addWidget(self.spark, 1)

        tc_bot = QHBoxLayout()
        self.net_down_lbl = QLabel("↓ 0 KB/s")
        self.net_up_lbl = QLabel("↑ 0 KB/s")
        net_style = f"color:{C_MUTED}; font-family:'DejaVu Sans Mono',monospace; font-size:24px;"
        self.net_down_lbl.setStyleSheet(net_style)
        self.net_up_lbl.setStyleSheet(net_style)
        tc_bot.addWidget(self.net_down_lbl)
        tc_bot.addStretch(1)
        tc_bot.addWidget(self.net_up_lbl)
        tc.addLayout(tc_bot)
        grid.addWidget(trend_card, 1, 4, 1, 5)

        # Row 2 Right: Device Status
        stat_card = QFrame()
        stat_card.setObjectName("Card")
        sc = QVBoxLayout(stat_card)
        sc.setContentsMargins(40, 34, 40, 34)
        stitle = QLabel("本机状态")
        stitle.setStyleSheet(f"color:{C_MUTED}; font-size:30px;")
        sc.addWidget(stitle)
        sc.addSpacing(12)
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
            lk.setStyleSheet(f"color:{C_MUTED}; font-size:26px;")
            lv = QLabel("--")
            lv.setStyleSheet(f"color:{color}; font-family:'DejaVu Sans Mono',monospace; font-size:26px;")
            row.addWidget(lk)
            row.addStretch(1)
            row.addWidget(lv)
            sc.addLayout(row)
            self.stat_labels[key] = lv
        sc.addStretch(1)
        grid.addWidget(stat_card, 1, 9, 1, 3)

        grid.setRowStretch(0, 11)
        grid.setRowStretch(1, 9)
        for col in range(12):
            grid.setColumnStretch(col, 1)
        root.addLayout(grid, 1)

    def _build_drawer(self):
        # Semi-transparent backdrop to close drawer on outside tap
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

        # Header
        hdr = QHBoxLayout()
        htxt = QVBoxLayout()
        htitle = QLabel("系统设置")
        htitle.setStyleSheet(f"font-size:42px; font-weight:700; color:{C_TEXT};")
        hsub = QLabel("PyQt6 可滚动配置中心 · config.json")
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

        # Scrollable content area for future settings expansion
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

        # Section 2: Battery Protection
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

        # Section 3: Extensible modules (reserved)
        sec3 = QFrame()
        sec3.setObjectName("DrawerSection")
        s3 = QVBoxLayout(sec3)
        s3.setContentsMargins(32, 26, 32, 28)
        s3.setSpacing(18)
        t3 = QLabel("数据与扩展模块（预留）")
        t3.setStyleSheet(f"color:{C_AMBER}; font-size:28px; font-weight:600;")
        s3.addWidget(t3)
        for name, state in (
            ("Windows PC 硬件监控", "待接入 ›"),
            ("天气与日历城市", "待配置 ›"),
            ("Wi-Fi 网络切换", "预留 ›"),
            ("自定义 API / 插件槽位", "预留 ›"),
        ):
            r = QHBoxLayout()
            lk = QLabel(name)
            lk.setStyleSheet(f"color:{C_TEXT}; font-size:26px;")
            lv = QLabel(state)
            lv.setStyleSheet(f"color:{C_DIM}; font-size:24px;")
            r.addWidget(lk)
            r.addStretch(1)
            r.addWidget(lv)
            s3.addLayout(r)
        il.addWidget(sec3)

        # Sleep Now button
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

    def _on_brightness_changed(self, val):
        self.config["brightness_pct"] = int(val)
        self.slider_lbl.setText(f"日间亮度：{val}%")
        self.bright_badge_lbl.setText(f"亮度 {val}%")
        self.apply_backlight()

    def _on_brightness_released(self):
        save_config(self.config)

    def _on_night_toggled(self, checked):
        self.config["night_auto_off"] = bool(checked)
        save_config(self.config)
        self.apply_backlight()

    def _on_bat_toggled(self, checked):
        self.config["battery_limit_enabled"] = bool(checked)
        save_config(self.config)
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
            tz = timezone(timedelta(hours=int(self.config.get("tz_offset", 8))))
            hour = datetime.now(tz).hour
            ns = int(self.config.get("night_start", 23))
            ne = int(self.config.get("night_end", 7))
            in_night = (hour >= ns or hour < ne) if ns > ne else (ns <= hour < ne)
            pct = 0 if (self.config.get("night_auto_off", True) and in_night) else int(self.config.get("brightness_pct", 55))
        write_text(os.path.join(BL_DIR, "brightness"), int(round(max_b * pct / 100.0)))
        self.screen_is_off = (pct == 0)

    def apply_battery_limit(self):
        if not os.path.isdir(BAT_DIR):
            return
        start_p = os.path.join(BAT_DIR, "charge_control_start_threshold")
        end_p = os.path.join(BAT_DIR, "charge_control_end_threshold")
        s, e = (int(self.config.get("charge_start", 70)), int(self.config.get("charge_end", 80))) if self.config.get("battery_limit_enabled", True) else (95, 100)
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

    def update_clock(self):
        tz = timezone(timedelta(hours=int(self.config.get("tz_offset", 8))))
        now = datetime.now(tz)
        self.hh_lbl.setText(now.strftime("%H"))
        self.mm_lbl.setText(now.strftime("%M"))
        self.ss_lbl.setText(now.strftime("%S"))
        self.colon_lbl.setStyleSheet(
            f"font-family:'DejaVu Sans',sans-serif; font-weight:700; font-size:168px; "
            f"color:{C_SKY if now.second % 2 == 0 else '#1e3a56'}; padding-bottom:18px;"
        )
        self.date_lbl.setText(f"{now.year}年{now.month}月{now.day}日")
        self.weekday_lbl.setText(WEEKDAYS_CN[now.weekday()])

    def update_stats(self):
        self.sampler.tick()
        bat_cap, bat_status, bat_temp, bat_pwr, bat_cyc, bat_online = get_battery_info()
        ram_pct, ram_used, _ = get_mem_info()
        free_str = get_free_storage()
        up_str = get_uptime()

        now_m = time.monotonic()
        if now_m - self.last_ip_check >= 15.0:
            self.last_ip_check = now_m
            self.ip_str = get_wifi_ip()
            self.ip_label.setText(self.ip_str)
            self.apply_backlight()

        self.bat_widget.set_state(bat_cap, bat_status, bat_online)
        sc = "充电中" if bat_status == "Charging" else ("已插电·未充" if bat_online else "未充电")
        self.power_lbl.setText(f"电源状态 · {sc} · {bat_pwr}")
        self.cycle_lbl.setText(f"循环 {bat_cyc} 次")
        self.bright_badge_lbl.setText(f"亮度 {self.config.get('brightness_pct', 55)}%")

        self.cpu_ring.set_value(self.sampler.cpu_pct)
        self.ram_ring.set_value(ram_pct)
        self.trend_pct_lbl.setText(f"{self.sampler.cpu_pct}%")
        self.spark.set_data(self.sampler.cpu_hist)
        self.net_down_lbl.setText(f"↓ {fmt_rate(self.sampler.net_down)}")
        self.net_up_lbl.setText(f"↑ {fmt_rate(self.sampler.net_up)}")

        self.stat_labels["temp"].setText(bat_temp)
        self.stat_labels["bat"].setText(f"{bat_cap}%")
        self.stat_labels["mem"].setText(f"{ram_used}M")
        self.stat_labels["disk"].setText(free_str)
        self.stat_labels["up"].setText(up_str)

    def closeEvent(self, event):
        self.keys.stop()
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


def main():
    signal.signal(signal.SIGTERM, lambda s, f: QApplication.quit())
    signal.signal(signal.SIGINT, lambda s, f: QApplication.quit())
    app = QApplication([])
    app.setStyleSheet(APP_QSS)
    win = DashboardWindow()
    wf = WakeEventFilter(win)
    app.installEventFilter(wf)
    host = RotatedHost(win)
    host.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
