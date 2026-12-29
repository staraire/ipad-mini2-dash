"""Dark Bento theme constants, QSS stylesheet, and formatting helpers."""
from datetime import datetime, timedelta, timezone

# Colors (Dark Bento palette)
C_BG = "#0b0f19"
C_CARD = "#131b2e"
C_CARD_ALT = "#16233d"
C_CARD_INNER = "#0f172a"
C_BORDER = "#202c42"
C_BORDER_HI = "#2e3f5e"
C_TEXT = "#e6edf7"
C_MUTED = "#94a3b8"
C_DIM = "#64748b"
C_SKY = "#38bdf8"
C_PURPLE = "#a78bfa"
C_GREEN = "#34d399"
C_AMBER = "#fbbf24"
C_RED = "#f87171"
C_TRACK = "#263147"

FONT_CN = '"WenQuanYi Zen Hei", "DejaVu Sans", sans-serif'
FONT_MONO = '"DejaVu Sans Mono", monospace'

APP_QSS = f"""
QWidget {{
    font-family: {FONT_CN};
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
QFrame#Card:hover {{
    border: 2px solid {C_BORDER_HI};
}}
QFrame#CardAlt {{
    background-color: {C_CARD_ALT};
    border: 2px solid {C_BORDER};
    border-radius: 32px;
}}
QFrame#CardAlt:hover {{
    border: 2px solid {C_BORDER_HI};
}}
QFrame#CardReserved {{
    background-color: #101727;
    border: 2px dashed #293852;
    border-radius: 32px;
}}
QFrame#SubCard {{
    background-color: {C_CARD_INNER};
    border: 2px solid {C_BORDER};
    border-radius: 22px;
}}
QFrame#DetailOverlay {{
    background-color: {C_BG};
}}
QFrame#DetailBannerOffline {{
    background-color: #1f2937;
    border: 2px solid #374151;
    border-radius: 18px;
}}
QLabel#BadgePill {{
    background-color: #143852;
    color: {C_SKY};
    border-radius: 24px;
    padding: 8px 24px;
    font-family: "DejaVu Sans", sans-serif;
    font-weight: 700;
    font-size: 22px;
}}
QLabel#PillOnline {{
    background-color: #0f382a;
    color: {C_GREEN};
    border: 1.5px solid #1f6b51;
    border-radius: 18px;
    padding: 4px 16px;
    font-size: 20px;
    font-weight: 600;
}}
QLabel#PillOffline {{
    background-color: #1e293b;
    color: {C_MUTED};
    border: 1.5px solid #334155;
    border-radius: 18px;
    padding: 4px 16px;
    font-size: 20px;
    font-weight: 600;
}}
QLabel#PillCached {{
    background-color: #3a2d12;
    color: {C_AMBER};
    border: 1.5px solid #75581d;
    border-radius: 18px;
    padding: 4px 16px;
    font-size: 20px;
    font-weight: 600;
}}
QLabel#PillReserved {{
    background-color: #1b2436;
    color: {C_DIM};
    border: 1.5px solid #2b3850;
    border-radius: 18px;
    padding: 4px 16px;
    font-size: 20px;
    font-weight: 600;
}}
QLabel#IpLabel {{
    color: {C_MUTED};
    font-family: {FONT_MONO};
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
QPushButton#BackBtn {{
    background-color: #1a2438;
    color: {C_TEXT};
    border: 2px solid #2f405e;
    border-radius: 22px;
    padding: 12px 34px;
    font-size: 28px;
    font-weight: 600;
    min-height: 64px;
}}
QPushButton#BackBtn:pressed {{
    background-color: #283856;
}}
QPushButton#CityBtn {{
    background-color: #1a2438;
    color: {C_MUTED};
    border: 2px solid #2b3954;
    border-radius: 20px;
    padding: 12px 24px;
    font-size: 26px;
    font-weight: 600;
    min-height: 58px;
}}
QPushButton#CityBtn:pressed {{
    background-color: #263552;
}}
QPushButton#CityBtnActive {{
    background-color: #143852;
    color: {C_SKY};
    border: 2px solid {C_SKY};
    border-radius: 20px;
    padding: 12px 24px;
    font-size: 26px;
    font-weight: 700;
    min-height: 58px;
}}
QPushButton#TabBtn {{
    background-color: #1a2438;
    color: {C_MUTED};
    border: 2px solid #2b3954;
    border-radius: 18px;
    padding: 10px 26px;
    font-size: 24px;
    font-weight: 600;
    min-height: 52px;
}}
QPushButton#TabBtnActive {{
    background-color: #1f2b52;
    color: {C_PURPLE};
    border: 2px solid {C_PURPLE};
    border-radius: 18px;
    padding: 10px 26px;
    font-size: 24px;
    font-weight: 700;
    min-height: 52px;
}}
QPushButton#ActionBtn {{
    background-color: #143852;
    color: {C_SKY};
    border: 2px solid {C_SKY};
    border-radius: 20px;
    padding: 12px 28px;
    font-size: 25px;
    font-weight: 600;
    min-height: 58px;
}}
QPushButton#ActionBtn:pressed {{
    background-color: #1d4e70;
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


def fmt_tokens(n) -> str:
    if n is None:
        return "—"
    try:
        v = float(n)
    except (TypeError, ValueError):
        return "—"
    if v < 0:
        return "—"
    if v >= 1_000_000_000:
        return f"{v / 1_000_000_000:.2f}B"
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f}M" if v >= 10_000_000 else f"{v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"{v / 1_000:.1f}K"
    return f"{int(round(v))}"


def fmt_cost(v) -> str:
    if v is None:
        return "—"
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    if f <= 0:
        return "$0.00"
    if f < 0.01:
        return f"${f:.4f}"
    return f"${f:.2f}"


def quota_color(pct) -> str:
    if pct is None:
        return C_DIM
    try:
        p = float(pct)
    except (TypeError, ValueError):
        return C_DIM
    if p < 20:
        return C_RED
    if p < 50:
        return C_AMBER
    return C_GREEN


def fmt_reset_ts(ts_sec, tz_offset: int = 8, include_date: bool = False) -> str:
    if ts_sec is None:
        return "—"
    try:
        sec = float(ts_sec)
        if sec > 1e12:
            sec /= 1000.0
        tz = timezone(timedelta(hours=int(tz_offset)))
        dt = datetime.fromtimestamp(sec, tz)
        if include_date:
            return dt.strftime("%m-%d %H:%M")
        return dt.strftime("%H:%M")
    except Exception:
        return "—"
