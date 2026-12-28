#!/usr/bin/env python3
import fcntl
import glob
import json
import math
import mmap
import os
import select
import signal
import struct
import threading
import time
from datetime import datetime, timedelta, timezone

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Paths
BASE_DIR = "/opt/ipad-dash"
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
FB_PATH = "/dev/fb0"
TOUCH_DEV = "/dev/input/event1"
KEY_DEV = "/dev/input/event0"
BAT_DIR = "/sys/class/power_supply/battery"
BL_DIRS = sorted(glob.glob("/sys/class/backlight/*"))
BL_DIR = BL_DIRS[0] if BL_DIRS else None

# Display geometry
FB_W = 1536
FB_H = 2048
FB_SIZE = FB_H * FB_W * 4
W = 2048
H = 1536

# Layout constants
PAD = 72
GAP = 40
R1_Y0, R1_Y1 = 160, 854
C1_W = 1110
C2_X0, C2_X1 = PAD + C1_W + GAP, W - PAD
R2_Y0, R2_Y1 = R1_Y1 + GAP, H - 72
B1_W, B2_W = 620, 760
B1_X0, B1_X1 = PAD, PAD + B1_W
B2_X0, B2_X1 = B1_X1 + GAP, B1_X1 + GAP + B2_W
B3_X0, B3_X1 = B2_X1 + GAP, W - PAD
DRAWER_X0 = W - 820
BAR_X0, BAR_X1 = DRAWER_X0 + 196, W - 196
BAR_Y = 210 + 162

# Palette (Style #2: Dark Bento)
BG = (11, 15, 25)
CARD = (19, 27, 46)
CARD_ALT = (22, 35, 61)
BORDER = (40, 52, 74)
BORDER_SOFT = (32, 44, 66)
TEXT = (230, 237, 247)
MUTED = (148, 163, 184)
DIM = (100, 116, 139)
SKY = (56, 189, 248)
SKY_DIM = (20, 56, 82)
PURPLE = (167, 139, 250)
GREEN = (52, 211, 153)
AMBER = (251, 191, 36)
TRACK = (38, 49, 71)
DRAWER_BG = (15, 23, 42)
DRAWER_CARD = (26, 36, 58)
TOGGLE_OFF = (55, 65, 81)

# Fonts
FONT_CJK = "/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc"
FONT_SANS_B = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/dejavu/DejaVuSans.ttf"
FONT_MONO_B = "/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf"
FONT_MONO = "/usr/share/fonts/dejavu/DejaVuSansMono.ttf"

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

lock = threading.Lock()
wake_event = threading.Event()
pending_actions = []
running = True
drawer_open = False
manual_sleep = False
screen_is_off = False
config = dict(DEFAULT_CONFIG)


def load_config():
    global config
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
    except Exception:
        pass
    config = cfg


def save_config():
    os.makedirs(BASE_DIR, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_PATH)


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


def get_max_brightness():
    if not BL_DIR:
        return 2047
    try:
        return max(1, int(read_text(os.path.join(BL_DIR, "max_brightness"), "2047")))
    except ValueError:
        return 2047


def apply_backlight(force_pct=None):
    global screen_is_off
    if not BL_DIR:
        return
    max_b = get_max_brightness()
    if force_pct is not None:
        pct = max(0, min(100, int(force_pct)))
    elif manual_sleep:
        pct = 0
    else:
        tz = timezone(timedelta(hours=int(config.get("tz_offset", 8))))
        hour = datetime.now(tz).hour
        ns = int(config.get("night_start", 23))
        ne = int(config.get("night_end", 7))
        in_night = (hour >= ns or hour < ne) if ns > ne else (ns <= hour < ne)
        pct = 0 if (config.get("night_auto_off", True) and in_night) else int(config.get("brightness_pct", 55))
    raw = int(round(max_b * pct / 100.0))
    write_text(os.path.join(BL_DIR, "brightness"), raw)
    screen_is_off = (pct == 0)


def apply_battery_limit():
    if not os.path.isdir(BAT_DIR):
        return
    start_p = os.path.join(BAT_DIR, "charge_control_start_threshold")
    end_p = os.path.join(BAT_DIR, "charge_control_end_threshold")
    if config.get("battery_limit_enabled", True):
        s, e = int(config.get("charge_start", 70)), int(config.get("charge_end", 80))
    else:
        s, e = 95, 100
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
    try:
        temp = f"{int(temp_raw) / 10.0:.1f}°C"
    except ValueError:
        temp = "--°C"
    try:
        pwr = f"{abs(int(pwr_raw)) / 1e6:.2f}W"
    except ValueError:
        pwr = "--W"
    return cap, status, temp, pwr, cyc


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


class SystemSampler:
    def __init__(self):
        self.prev_cpu = None
        self.prev_net = None
        self.prev_t = time.monotonic()
        self.cpu_pct = 0
        self.net_down = 0.0
        self.net_up = 0.0
        self.cpu_hist = [4] * 24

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


def fmt_rate(bps):
    return f"{bps / (1024 * 1024):.1f} MB/s" if bps >= 1048576 else f"{bps / 1024:.0f} KB/s"


def flush_rect(fb_arr, img, x0, y0, x1, y1):
    x0 = max(0, int(x0))
    y0 = max(0, int(y0))
    x1 = min(W, int(x1))
    y1 = min(H, int(y1))
    if x1 <= x0 or y1 <= y0:
        return
    sub = np.asarray(img.crop((x0, y0, x1, y1)), dtype=np.uint8)
    rot = sub[:, ::-1, :].transpose(1, 0, 2)
    dst = fb_arr[W - x1 : W - x0, y0:y1, :]
    dst[:, :, 0] = rot[:, :, 2]
    dst[:, :, 1] = rot[:, :, 1]
    dst[:, :, 2] = rot[:, :, 0]
    dst[:, :, 3] = 0


def load_fonts():
    return {
        "pill": ImageFont.truetype(FONT_SANS_B, 28),
        "mono_sm": ImageFont.truetype(FONT_MONO, 28),
        "mono_md": ImageFont.truetype(FONT_MONO_B, 34),
        "cjk_sm": ImageFont.truetype(FONT_CJK, 30),
        "cjk_md": ImageFont.truetype(FONT_CJK, 36),
        "cjk_lg": ImageFont.truetype(FONT_CJK, 44),
        "cjk_xl": ImageFont.truetype(FONT_CJK, 50),
        "clock_hm": ImageFont.truetype(FONT_SANS_B, 250),
        "clock_s": ImageFont.truetype(FONT_SANS_B, 96),
        "weather_big": ImageFont.truetype(FONT_SANS_B, 148),
        "ring_val": ImageFont.truetype(FONT_SANS_B, 48),
        "ring_lbl": ImageFont.truetype(FONT_SANS, 28),
    }


def draw_gear(draw, cx, cy, r, color):
    draw.ellipse((cx - r * 0.42, cy - r * 0.42, cx + r * 0.42, cy + r * 0.42), outline=color, width=5)
    draw.ellipse((cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72), outline=color, width=5)
    for i in range(8):
        ang = math.radians(i * 45)
        draw.line(
            (cx + math.cos(ang) * r * 0.68, cy + math.sin(ang) * r * 0.68,
             cx + math.cos(ang) * r * 1.02, cy + math.sin(ang) * r * 1.02),
            fill=color, width=7,
        )


def draw_ring_on(img, cx, cy, outer_r, thickness, pct, color, label, value_text, fonts):
    sz = outer_r * 2 + 20
    s = 2
    layer = Image.new("RGBA", (sz * s, sz * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    box = (10 * s, 10 * s, (10 + outer_r * 2) * s, (10 + outer_r * 2) * s)
    d.arc(box, 0, 360, fill=TRACK + (255,), width=thickness * s)
    if pct > 0:
        end_ang = -90 + (360 * min(100, max(0, pct)) / 100.0)
        d.arc(box, -90, end_ang, fill=color + (255,), width=thickness * s)
        mid_r = (outer_r - thickness / 2.0) * s
        cc = (10 + outer_r) * s
        for ang_deg in (-90, end_ang):
            rad = math.radians(ang_deg)
            px, py = cc + mid_r * math.cos(rad), cc + mid_r * math.sin(rad)
            cr = (thickness / 2.0) * s
            d.ellipse((px - cr, py - cr, px + cr, py + cr), fill=color + (255,))
    layer = layer.resize((sz, sz), Image.BILINEAR)
    img.paste(layer, (cx - sz // 2, cy - sz // 2), layer)
    dm = ImageDraw.Draw(img)
    vb = dm.textbbox((0, 0), value_text, font=fonts["ring_val"])
    dm.text((cx - (vb[2] - vb[0]) // 2, cy - (vb[3] - vb[1]) + 2), value_text, font=fonts["ring_val"], fill=TEXT)
    lb = dm.textbbox((0, 0), label, font=fonts["ring_lbl"])
    dm.text((cx - (lb[2] - lb[0]) // 2, cy + 10), label, font=fonts["ring_lbl"], fill=MUTED)


def draw_battery_icon(draw, x, y, w, h, cap_int, charging=False):
    nub_w, nub_h = 6, 16
    if charging:
        fill_c = GREEN
    elif cap_int >= 40:
        fill_c = GREEN
    elif cap_int >= 20:
        fill_c = AMBER
    else:
        fill_c = (248, 113, 113)
    # Outer shell
    draw.rounded_rectangle((x, y, x + w, y + h), radius=9, outline=MUTED, width=3)
    # Right positive terminal nub
    ny0 = y + (h - nub_h) // 2
    draw.rounded_rectangle((x + w + 2, ny0, x + w + 2 + nub_w, ny0 + nub_h), radius=3, fill=MUTED)
    # Inner fill bar
    pad = 5
    inner_max = w - pad * 2
    inner_w = max(0, int(round(inner_max * max(0, min(100, cap_int)) / 100.0)))
    if inner_w > 0:
        draw.rounded_rectangle((x + pad, y + pad, x + pad + max(6, inner_w), y + h - pad), radius=5, fill=fill_c)
    # Crisp charging bolt
    if charging:
        cx, cy = x + w // 2, y + h // 2
        bolt = [
            (cx + 3, cy - 12),
            (cx - 7, cy + 1),
            (cx - 1, cy + 1),
            (cx - 3, cy + 12),
            (cx + 7, cy - 1),
            (cx + 1, cy - 1),
        ]
        draw.polygon(bolt, fill=BG)


def draw_toggle(draw, x, y, w, h, enabled):
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=SKY if enabled else TOGGLE_OFF)
    kr = h - 12
    kx = x + w - kr - 6 if enabled else x + 6
    draw.ellipse((kx, y + 6, kx + kr, y + 6 + kr), fill=(255, 255, 255))


class Dashboard:
    def __init__(self, fb_arr, fonts):
        self.fb_arr = fb_arr
        self.fonts = fonts
        self.canvas = Image.new("RGB", (W, H), BG)
        self.draw = ImageDraw.Draw(self.canvas)
        self.backup = None
        self.last_date = ""
        self.draw_static_base()

    def draw_static_base(self):
        d = self.draw
        d.rectangle((0, 0, W, H), fill=BG)
        d.rounded_rectangle((PAD, 52, PAD + 262, 114), radius=31, fill=SKY_DIM)
        d.text((PAD + 34, 66), "DASHBOARD", font=self.fonts["pill"], fill=SKY)
        gx, gy, gr = W - PAD - 44, 83, 44
        d.ellipse((gx - gr, gy - gr, gx + gr, gy + gr), fill=(26, 36, 56), outline=BORDER, width=3)
        draw_gear(d, gx, gy, 24, TEXT)
        d.rounded_rectangle((PAD, R1_Y0, PAD + C1_W, R1_Y1), radius=36, fill=CARD, outline=BORDER_SOFT, width=3)
        d.text((PAD + 56, R1_Y0 + 48), f"北京时间 · UTC+{config.get('tz_offset', 8)}", font=self.fonts["cjk_md"], fill=MUTED)
        d.rounded_rectangle((C2_X0, R1_Y0, C2_X1, R1_Y1), radius=36, fill=CARD_ALT, outline=BORDER_SOFT, width=3)
        d.text((C2_X0 + 52, R1_Y0 + 48), "天气（预留）", font=self.fonts["cjk_md"], fill=MUTED)
        sb = d.textbbox((0, 0), "待接入", font=self.fonts["cjk_sm"])
        d.text((C2_X1 - 52 - (sb[2] - sb[0]), R1_Y0 + 52), "待接入", font=self.fonts["cjk_sm"], fill=DIM)
        d.text((C2_X0 + 52, R1_Y0 + 210), "--°", font=self.fonts["weather_big"], fill=TEXT)
        d.text((C2_X0 + 305, R1_Y0 + 275), "C", font=self.fonts["cjk_xl"], fill=MUTED)
        d.rounded_rectangle((B1_X0, R2_Y0, B1_X1, R2_Y1), radius=36, fill=CARD, outline=BORDER_SOFT, width=3)
        d.text((B1_X0 + 44, R2_Y0 + 38), "本机性能", font=self.fonts["cjk_md"], fill=MUTED)
        d.rounded_rectangle((B2_X0, R2_Y0, B2_X1, R2_Y1), radius=36, fill=CARD, outline=BORDER_SOFT, width=3)
        d.text((B2_X0 + 44, R2_Y0 + 38), "负载趋势（预留PC源）", font=self.fonts["cjk_md"], fill=MUTED)
        d.rounded_rectangle((B3_X0, R2_Y0, B3_X1, R2_Y1), radius=36, fill=CARD, outline=BORDER_SOFT, width=3)
        d.text((B3_X0 + 44, R2_Y0 + 38), "本机状态", font=self.fonts["cjk_md"], fill=MUTED)
        ry = R2_Y0 + 135
        for k in ("温度", "电量", "内存", "存储", "运行"):
            d.text((B3_X0 + 44, ry), k, font=self.fonts["cjk_sm"], fill=MUTED)
            ry += 74

    def update_topbar(self, ip_str, bat_cap, bat_status=""):
        x0, y0, x1, y1 = PAD + 280, 50, W - PAD - 102, 118
        self.draw.rectangle((x0, y0, x1, y1), fill=BG)
        self.draw.text((PAD + 296, 67), ip_str, font=self.fonts["mono_sm"], fill=MUTED)
        try:
            cap_int = int(bat_cap)
        except ValueError:
            cap_int = 0
        charging = (bat_status == "Charging")
        bat_lbl = f"{bat_cap}%"
        bb = self.draw.textbbox((0, 0), bat_lbl, font=self.fonts["mono_sm"])
        lbl_w = bb[2] - bb[0]
        # Align battery icon + compact percentage to the left of the gear button
        icon_w, icon_h = 74, 36
        nub_space = 8
        rx = W - PAD - 44 - 44 - 36
        icon_x = rx - icon_w - nub_space
        icon_y = 83 - icon_h // 2
        draw_battery_icon(self.draw, icon_x, icon_y, icon_w, icon_h, cap_int, charging)
        lbl_c = GREEN if (charging or cap_int >= 40) else (AMBER if cap_int >= 20 else (248, 113, 113))
        self.draw.text((icon_x - 16 - lbl_w, 67), bat_lbl, font=self.fonts["mono_sm"], fill=lbl_c)
        if not drawer_open:
            flush_rect(self.fb_arr, self.canvas, x0, y0, x1, y1)

    def update_clock(self, now):
        hh, mm, ss = now.strftime("%H"), now.strftime("%M"), now.strftime("%S")
        colon_c = SKY if (now.second % 2 == 0) else (30, 58, 86)
        dx0, dy0, dx1, dy1 = PAD + 48, R1_Y0 + 180, PAD + C1_W - 48, R1_Y0 + 465
        self.draw.rectangle((dx0, dy0, dx1, dy1), fill=CARD)
        tx = PAD + 56
        cy = R1_Y0 + 195
        f_hm, f_s = self.fonts["clock_hm"], self.fonts["clock_s"]
        hb = self.draw.textbbox((0, 0), hh, font=f_hm)
        cb = self.draw.textbbox((0, 0), ":", font=f_hm)
        mb = self.draw.textbbox((0, 0), mm, font=f_hm)
        self.draw.text((tx, cy), hh, font=f_hm, fill=TEXT)
        tx += (hb[2] - hb[0]) + 18
        self.draw.text((tx, cy - 16), ":", font=f_hm, fill=colon_c)
        tx += (cb[2] - cb[0]) + 18
        self.draw.text((tx, cy), mm, font=f_hm, fill=TEXT)
        tx += (mb[2] - mb[0]) + 34
        self.draw.text((tx, cy + 128), ss, font=f_s, fill=SKY)
        flush_rect(self.fb_arr, self.canvas, dx0, dy0, dx1, dy1)

        date_str = f"{now.year}年{now.month}月{now.day}日"
        if date_str != self.last_date:
            self.last_date = date_str
            wx0, wy0, wx1, wy1 = PAD + C1_W - 260, R1_Y0 + 40, PAD + C1_W - 48, R1_Y0 + 105
            self.draw.rectangle((wx0, wy0, wx1, wy1), fill=CARD)
            wd = WEEKDAYS_CN[now.weekday()]
            wb = self.draw.textbbox((0, 0), wd, font=self.fonts["cjk_md"])
            self.draw.text((PAD + C1_W - 56 - (wb[2] - wb[0]), R1_Y0 + 48), wd, font=self.fonts["cjk_md"], fill=SKY)
            flush_rect(self.fb_arr, self.canvas, wx0, wy0, wx1, wy1)
            yx0, yy0, yx1, yy1 = PAD + 48, R1_Y1 - 110, PAD + 620, R1_Y1 - 36
            self.draw.rectangle((yx0, yy0, yx1, yy1), fill=CARD)
            self.draw.text((PAD + 56, R1_Y1 - 98), date_str, font=self.fonts["cjk_lg"], fill=MUTED)
            flush_rect(self.fb_arr, self.canvas, yx0, yy0, yx1, yy1)

    def update_weather_card(self, bat_status, bat_pwr, bat_cyc):
        x0, y0, x1, y1 = C2_X0 + 40, R1_Y0 + 400, C2_X1 - 40, R1_Y1 - 40
        self.draw.rectangle((x0, y0, x1, y1), fill=CARD_ALT)
        sc = "充电中" if bat_status == "Charging" else ("已充满" if bat_status == "Full" else "未充电")
        self.draw.text((C2_X0 + 52, R1_Y0 + 410), f"电源状态 · {sc} · {bat_pwr}", font=self.fonts["cjk_md"], fill=MUTED)
        self.draw.text((C2_X0 + 52, R1_Y1 - 98), f"循环 {bat_cyc} 次", font=self.fonts["cjk_sm"], fill=DIM)
        bt = f"亮度 {config.get('brightness_pct', 55)}%"
        rb = self.draw.textbbox((0, 0), bt, font=self.fonts["cjk_sm"])
        self.draw.text((C2_X1 - 52 - (rb[2] - rb[0]), R1_Y1 - 98), bt, font=self.fonts["cjk_sm"], fill=SKY)
        if not drawer_open:
            flush_rect(self.fb_arr, self.canvas, x0, y0, x1, y1)

    def update_rings(self, cpu_pct, ram_pct):
        x0, y0, x1, y1 = B1_X0 + 30, R2_Y0 + 110, B1_X1 - 30, R2_Y1 - 30
        self.draw.rectangle((x0, y0, x1, y1), fill=CARD)
        rcy = (R2_Y0 + R2_Y1) // 2 + 28
        draw_ring_on(self.canvas, B1_X0 + 175, rcy, 118, 22, cpu_pct, SKY, "CPU", f"{cpu_pct}%", self.fonts)
        draw_ring_on(self.canvas, B1_X1 - 175, rcy, 118, 22, ram_pct, PURPLE, "RAM", f"{ram_pct}%", self.fonts)
        flush_rect(self.fb_arr, self.canvas, x0, y0, x1, y1)

    def update_trend(self, sampler):
        px0, py0, px1, py1 = B2_X1 - 150, R2_Y0 + 30, B2_X1 - 36, R2_Y0 + 90
        self.draw.rectangle((px0, py0, px1, py1), fill=CARD)
        cp = f"{sampler.cpu_pct}%"
        cb = self.draw.textbbox((0, 0), cp, font=self.fonts["mono_md"])
        self.draw.text((B2_X1 - 44 - (cb[2] - cb[0]), R2_Y0 + 38), cp, font=self.fonts["mono_md"], fill=SKY)
        if not drawer_open:
            flush_rect(self.fb_arr, self.canvas, px0, py0, px1, py1)

        sx0, sy0, sx1, sy1 = B2_X0 + 44, R2_Y0 + 135, B2_X1 - 44, R2_Y1 - 36
        self.draw.rectangle((sx0, sy0, sx1, sy1), fill=CARD)
        gx0, gy0, gx1, gy1 = B2_X0 + 48, R2_Y0 + 145, B2_X1 - 48, R2_Y1 - 130
        sh = gy1 - gy0
        for frac in (0.0, 0.5, 1.0):
            gl = gy0 + int(sh * frac)
            self.draw.line((gx0, gl, gx1, gl), fill=(32, 44, 68), width=2)
        hist = sampler.cpu_hist
        pts = [(gx0 + (gx1 - gx0) * i / max(1, len(hist) - 1), gy1 - (max(2, min(100, v)) / 100.0) * sh) for i, v in enumerate(hist)]
        poly = [(gx0, gy1)] + pts + [(gx1, gy1)]
        sub_w, sub_h = gx1 - gx0 + 2, sh + 4
        ov = Image.new("RGBA", (sub_w, sub_h), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        od.polygon([(px - gx0, py - gy0) for px, py in poly], fill=(56, 189, 248, 42))
        self.canvas.paste(ov, (gx0, gy0), ov)
        self.draw.line(pts, fill=SKY, width=6, joint="curve")
        self.draw.text((B2_X0 + 48, R2_Y1 - 86), f"↓ {fmt_rate(sampler.net_down)}", font=self.fonts["mono_sm"], fill=MUTED)
        ut = f"↑ {fmt_rate(sampler.net_up)}"
        ub = self.draw.textbbox((0, 0), ut, font=self.fonts["mono_sm"])
        self.draw.text((B2_X1 - 48 - (ub[2] - ub[0]), R2_Y1 - 86), ut, font=self.fonts["mono_sm"], fill=MUTED)
        if not drawer_open:
            flush_rect(self.fb_arr, self.canvas, sx0, sy0, sx1, sy1)

    def update_status(self, bat_temp, bat_cap, ram_used, free_str, up_str):
        x0, y0, x1, y1 = B3_X0 + 160, R2_Y0 + 125, B3_X1 - 36, R2_Y1 - 36
        self.draw.rectangle((x0, y0, x1, y1), fill=CARD)
        ry = R2_Y0 + 135
        for v, vc in ((bat_temp, GREEN), (f"{bat_cap}%", TEXT), (f"{ram_used}M", TEXT), (free_str, TEXT), (up_str, MUTED)):
            vb = self.draw.textbbox((0, 0), v, font=self.fonts["cjk_sm"])
            self.draw.text((B3_X1 - 44 - (vb[2] - vb[0]), ry), v, font=self.fonts["cjk_sm"], fill=vc)
            ry += 74
        if not drawer_open:
            flush_rect(self.fb_arr, self.canvas, x0, y0, x1, y1)

    def open_drawer(self):
        self.backup = self.canvas.crop((DRAWER_X0, 0, W, H)).copy()
        self.draw_drawer_full()
        flush_rect(self.fb_arr, self.canvas, DRAWER_X0, 0, W, H)

    def close_drawer(self):
        if self.backup is not None:
            self.canvas.paste(self.backup, (DRAWER_X0, 0))
            self.backup = None
            flush_rect(self.fb_arr, self.canvas, DRAWER_X0, 0, W, H)

    def draw_brightness_bar(self, flush=True):
        sy = 210
        x0, y0, x1, y1 = DRAWER_X0 + 50, sy + 88, W - 50, sy + 248
        self.draw.rectangle((x0, y0, x1, y1), fill=DRAWER_CARD)
        bp = int(config.get("brightness_pct", 55))
        self.draw.text((DRAWER_X0 + 68, sy + 98), f"日间亮度：{bp}%（可直接拖动）", font=self.fonts["cjk_md"], fill=TEXT)
        self.draw.rounded_rectangle((DRAWER_X0 + 68, BAR_Y, DRAWER_X0 + 168, BAR_Y + 76), radius=18, fill=(40, 54, 80))
        self.draw.text((DRAWER_X0 + 102, BAR_Y + 12), "−", font=self.fonts["cjk_lg"], fill=TEXT)
        self.draw.rounded_rectangle((BAR_X0, BAR_Y + 22, BAR_X1, BAR_Y + 54), radius=16, fill=TRACK)
        fx = BAR_X0 + int((BAR_X1 - BAR_X0) * max(0, min(100, bp)) / 100.0)
        self.draw.rounded_rectangle((BAR_X0, BAR_Y + 22, max(BAR_X0 + 32, fx), BAR_Y + 54), radius=16, fill=SKY)
        self.draw.ellipse((fx - 22, BAR_Y + 16, fx + 22, BAR_Y + 60), fill=(255, 255, 255))
        self.draw.rounded_rectangle((W - 168, BAR_Y, W - 68, BAR_Y + 76), radius=18, fill=(40, 54, 80))
        self.draw.text((W - 134, BAR_Y + 12), "+", font=self.fonts["cjk_lg"], fill=TEXT)
        if flush:
            flush_rect(self.fb_arr, self.canvas, x0, y0, x1, y1)

    def draw_drawer_full(self):
        d = self.draw
        dx0 = DRAWER_X0
        d.rectangle((dx0, 0, W, H), fill=DRAWER_BG)
        d.line((dx0, 0, dx0, H), fill=BORDER, width=4)
        d.text((dx0 + 48, 52), "系统设置", font=self.fonts["cjk_xl"], fill=TEXT)
        d.text((dx0 + 48, 118), "可扩展配置中心（config.json）", font=self.fonts["cjk_sm"], fill=DIM)
        d.rounded_rectangle((W - 196, 56, W - 48, 128), radius=20, fill=SKY_DIM, outline=SKY, width=2)
        d.text((W - 160, 72), "完成", font=self.fonts["cjk_md"], fill=SKY)
        d.line((dx0, 178, W, 178), fill=BORDER_SOFT, width=2)

        sy = 210
        d.rounded_rectangle((dx0 + 36, sy, W - 36, sy + 390), radius=28, fill=DRAWER_CARD, outline=BORDER_SOFT, width=2)
        d.text((dx0 + 68, sy + 28), "屏幕与背光策略", font=self.fonts["cjk_md"], fill=SKY)
        self.draw_brightness_bar(flush=False)
        ny = sy + 278
        d.text((dx0 + 68, ny), f"夜间自动息屏 ({config['night_start']}:00-{config['night_end']:02d}:00)", font=self.fonts["cjk_sm"], fill=TEXT)
        draw_toggle(d, W - 178, ny - 6, 110, 56, config.get("night_auto_off", True))

        sy2 = sy + 422
        d.rounded_rectangle((dx0 + 36, sy2, W - 36, sy2 + 196), radius=28, fill=DRAWER_CARD, outline=BORDER_SOFT, width=2)
        d.text((dx0 + 68, sy2 + 28), "电池保护（硬件阈值）", font=self.fonts["cjk_md"], fill=GREEN)
        d.text((dx0 + 68, sy2 + 102), "70% 恢复 → 80% 停充", font=self.fonts["cjk_sm"], fill=TEXT)
        draw_toggle(d, W - 178, sy2 + 94, 110, 56, config.get("battery_limit_enabled", True))

        sy3 = sy2 + 228
        d.rounded_rectangle((dx0 + 36, sy3, W - 36, sy3 + 310), radius=28, fill=DRAWER_CARD, outline=BORDER_SOFT, width=2)
        d.text((dx0 + 68, sy3 + 28), "数据与扩展模块（预留）", font=self.fonts["cjk_md"], fill=AMBER)
        ey = sy3 + 100
        for ek, ev in (("Windows PC 硬件监控", "待接入 ›"), ("天气与日历城市", "待配置 ›"), ("自定义 API / 插件槽位", "预留 ›")):
            d.text((dx0 + 68, ey), ek, font=self.fonts["cjk_sm"], fill=TEXT)
            eb = d.textbbox((0, 0), ev, font=self.fonts["cjk_sm"])
            d.text((W - 68 - (eb[2] - eb[0]), ey), ev, font=self.fonts["cjk_sm"], fill=DIM)
            ey += 66

        bs = sy3 + 342
        d.rounded_rectangle((dx0 + 36, bs, W - 36, bs + 92), radius=24, fill=(44, 54, 76), outline=BORDER, width=2)
        st = "立即息屏（轻触任意位置唤醒）"
        stb = d.textbbox((0, 0), st, font=self.fonts["cjk_md"])
        d.text((dx0 + (820 - (stb[2] - stb[0])) // 2, bs + 24), st, font=self.fonts["cjk_md"], fill=TEXT)


def enqueue(act, val=None):
    with lock:
        if act == "drag_bright":
            pending_actions[:] = [a for a in pending_actions if a[0] != "drag_bright"]
        pending_actions.append((act, val))
    wake_event.set()


def touch_worker():
    EV_KEY, EV_ABS = 0x01, 0x03
    ABS_X, ABS_Y, ABS_MT_X, ABS_MT_Y = 0x00, 0x01, 0x35, 0x36
    BTN_TOUCH = 0x14A
    KEY_HOME, KEY_POWER = 102, 116
    EVENT_FMT = "llHHi"
    EVENT_SIZE = struct.calcsize(EVENT_FMT)

    fds, touch_fd, key_fd = [], None, None
    xmin, xmax, ymin, ymax = 0, 1535, 0, 2047

    try:
        touch_fd = os.open(TOUCH_DEV, os.O_RDONLY | os.O_NONBLOCK)
        fds.append(touch_fd)
        _, xmin, xmax, _, _, _ = struct.unpack("6i", fcntl.ioctl(touch_fd, 0x80184540 + ABS_MT_X, bytes(24)))
        _, ymin, ymax, _, _, _ = struct.unpack("6i", fcntl.ioctl(touch_fd, 0x80184540 + ABS_MT_Y, bytes(24)))
        print(f"touch ready: x={xmin}..{xmax} y={ymin}..{ymax}", flush=True)
    except Exception as e:
        print(f"touch open error: {e}", flush=True)

    try:
        key_fd = os.open(KEY_DEV, os.O_RDONLY | os.O_NONBLOCK)
        fds.append(key_fd)
    except Exception as e:
        print(f"key open error: {e}", flush=True)

    if not fds:
        return

    cur_x = cur_y = 0
    touching = False
    dragging_bar = False
    last_drag_t = 0.0

    def to_landscape(rx, ry):
        nx = (rx - xmin) / max(1, xmax - xmin)
        ny = (ry - ymin) / max(1, ymax - ymin)
        return int((1.0 - ny) * W), int(nx * H)

    while running:
        try:
            rlist, _, _ = select.select(fds, [], [], 0.5)
        except Exception:
            continue
        for fd in rlist:
            while True:
                try:
                    data = os.read(fd, EVENT_SIZE * 16)
                    if not data:
                        break
                except (BlockingIOError, OSError):
                    break
                for off in range(0, len(data) - (len(data) % EVENT_SIZE), EVENT_SIZE):
                    _, _, etype, code, val = struct.unpack_from(EVENT_FMT, data, off)
                    if fd == touch_fd:
                        if etype == EV_ABS:
                            if code in (ABS_MT_X, ABS_X):
                                cur_x = val
                            elif code in (ABS_MT_Y, ABS_Y):
                                cur_y = val
                            if touching and dragging_bar:
                                now_m = time.monotonic()
                                if now_m - last_drag_t >= 0.035:
                                    last_drag_t = now_m
                                    lx, _ = to_landscape(cur_x, cur_y)
                                    pct = max(15, min(100, int(round((lx - BAR_X0) / max(1, BAR_X1 - BAR_X0) * 100))))
                                    enqueue("drag_bright", pct)
                        elif etype == EV_KEY and code == BTN_TOUCH:
                            lx, ly = to_landscape(cur_x, cur_y)
                            if val == 1:
                                touching = True
                                if not screen_is_off and drawer_open and BAR_X0 - 16 <= lx <= BAR_X1 + 16 and BAR_Y - 24 <= ly <= BAR_Y + 96:
                                    dragging_bar = True
                                    pct = max(15, min(100, int(round((lx - BAR_X0) / max(1, BAR_X1 - BAR_X0) * 100))))
                                    enqueue("drag_bright", pct)
                            elif val == 0 and touching:
                                touching = False
                                if dragging_bar:
                                    dragging_bar = False
                                    enqueue("save_config")
                                else:
                                    enqueue("tap", (lx, ly))
                    elif fd == key_fd and etype == EV_KEY and val == 1:
                        if code == KEY_HOME:
                            enqueue("wake")
                        elif code == KEY_POWER:
                            enqueue("toggle_power")

    for fd in fds:
        try:
            os.close(fd)
        except OSError:
            pass


def handle_sig(signum, frame):
    global running
    running = False
    wake_event.set()


def main():
    global drawer_open, manual_sleep
    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    load_config()
    save_config()
    apply_backlight()
    apply_battery_limit()

    fonts = load_fonts()
    sampler = SystemSampler()
    sampler.tick()

    fd = os.open(FB_PATH, os.O_RDWR)
    fb = mmap.mmap(fd, FB_SIZE, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
    fb_arr = np.frombuffer(fb, dtype=np.uint8).reshape((FB_H, FB_W, 4))

    t = threading.Thread(target=touch_worker, daemon=True)
    t.start()

    dash = Dashboard(fb_arr, fonts)
    ip_str = get_wifi_ip()
    bat_cap, bat_status, bat_temp, bat_pwr, bat_cyc = get_battery_info()
    ram_pct, ram_used, _ = get_mem_info()
    free_str = get_free_storage()
    up_str = get_uptime()

    t0 = time.monotonic()
    tz = timezone(timedelta(hours=int(config.get("tz_offset", 8))))
    dash.update_topbar(ip_str, bat_cap, bat_status)
    dash.update_clock(datetime.now(tz))
    dash.update_weather_card(bat_status, bat_pwr, bat_cyc)
    dash.update_rings(sampler.cpu_pct, ram_pct)
    dash.update_trend(sampler)
    dash.update_status(bat_temp, bat_cap, ram_used, free_str, up_str)
    flush_rect(fb_arr, dash.canvas, 0, 0, W, H)
    print(f"initial full frame: {(time.monotonic() - t0) * 1000:.1f} ms", flush=True)

    last_slow = time.monotonic()
    last_ip = time.monotonic()
    last_sec = -1
    logged_ticks = 0

    try:
        while running:
            with lock:
                acts = list(pending_actions)
                pending_actions.clear()

            for act, val in acts:
                ta = time.monotonic()
                if act == "wake":
                    if screen_is_off:
                        manual_sleep = False
                        apply_backlight()
                elif act == "toggle_power":
                    if screen_is_off:
                        manual_sleep = False
                        apply_backlight()
                    else:
                        manual_sleep = True
                        apply_backlight(0)
                elif act == "drag_bright":
                    config["brightness_pct"] = int(val)
                    apply_backlight()
                    if drawer_open:
                        dash.draw_brightness_bar(flush=True)
                elif act == "save_config":
                    save_config()
                    if not drawer_open:
                        dash.update_weather_card(bat_status, bat_pwr, bat_cyc)
                elif act == "tap":
                    lx, ly = val
                    if screen_is_off:
                        manual_sleep = False
                        apply_backlight()
                        continue
                    if not drawer_open:
                        gx, gy = W - PAD - 44, 83
                        if gx - 75 <= lx <= gx + 75 and gy - 65 <= ly <= gy + 65:
                            drawer_open = True
                            dash.open_drawer()
                            print(f"drawer open: {(time.monotonic() - ta) * 1000:.1f} ms", flush=True)
                    else:
                        if lx < DRAWER_X0 or (W - 215 <= lx <= W - 25 and 40 <= ly <= 145):
                            drawer_open = False
                            dash.close_drawer()
                            dash.update_weather_card(bat_status, bat_pwr, bat_cyc)
                            print(f"drawer close: {(time.monotonic() - ta) * 1000:.1f} ms", flush=True)
                        elif DRAWER_X0 + 50 <= lx <= DRAWER_X0 + 182 and BAR_Y - 20 <= ly <= BAR_Y + 96:
                            config["brightness_pct"] = max(15, int(config.get("brightness_pct", 55)) - 10)
                            save_config()
                            apply_backlight()
                            dash.draw_brightness_bar(flush=True)
                        elif W - 182 <= lx <= W - 50 and BAR_Y - 20 <= ly <= BAR_Y + 96:
                            config["brightness_pct"] = min(100, int(config.get("brightness_pct", 55)) + 10)
                            save_config()
                            apply_backlight()
                            dash.draw_brightness_bar(flush=True)
                        elif W - 200 <= lx <= W - 50 and 470 <= ly <= 560:
                            config["night_auto_off"] = not config.get("night_auto_off", True)
                            save_config()
                            apply_backlight()
                            dash.draw_drawer_full()
                            flush_rect(fb_arr, dash.canvas, DRAWER_X0, 460, W, 570)
                        elif W - 200 <= lx <= W - 50 and 710 <= ly <= 800:
                            config["battery_limit_enabled"] = not config.get("battery_limit_enabled", True)
                            save_config()
                            apply_battery_limit()
                            dash.draw_drawer_full()
                            flush_rect(fb_arr, dash.canvas, DRAWER_X0, 700, W, 810)
                            dash.update_topbar(ip_str, bat_cap, bat_status)
                        elif DRAWER_X0 + 36 <= lx <= W - 36 and 1190 <= ly <= 1300:
                            drawer_open = False
                            dash.close_drawer()
                            manual_sleep = True
                            apply_backlight(0)

            now_m = time.monotonic()
            tz = timezone(timedelta(hours=int(config.get("tz_offset", 8))))
            now_dt = datetime.now(tz)

            if not screen_is_off and now_dt.second != last_sec:
                last_sec = now_dt.second
                tt = time.monotonic()
                dash.update_clock(now_dt)
                if logged_ticks < 3:
                    logged_ticks += 1
                    print(f"clock partial tick: {(time.monotonic() - tt) * 1000:.1f} ms", flush=True)

            if not screen_is_off and now_m - last_slow >= 2.0:
                last_slow = now_m
                sampler.tick()
                bat_cap, bat_status, bat_temp, bat_pwr, bat_cyc = get_battery_info()
                ram_pct, ram_used, _ = get_mem_info()
                free_str = get_free_storage()
                up_str = get_uptime()
                if now_m - last_ip >= 15.0:
                    last_ip = now_m
                    ip_str = get_wifi_ip()
                    apply_backlight()
                dash.update_topbar(ip_str, bat_cap, bat_status)
                dash.update_weather_card(bat_status, bat_pwr, bat_cyc)
                dash.update_rings(sampler.cpu_pct, ram_pct)
                dash.update_trend(sampler)
                dash.update_status(bat_temp, bat_cap, ram_used, free_str, up_str)

            wake_event.clear()
            sleep_s = 1.0 - (time.time() % 1.0)
            if sleep_s < 0.03:
                sleep_s = 0.03
            wake_event.wait(timeout=sleep_s)
    finally:
        fb.close()
        os.close(fd)


if __name__ == "__main__":
    main()

