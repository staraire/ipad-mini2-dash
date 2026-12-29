"""Dashboard palettes, Qt styles and formatting helpers."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class Theme:
    name: str
    title: str
    bg: str
    card: str
    inner: str
    border: str
    track: str
    text: str
    muted: str
    dim: str
    sky: str
    purple: str
    green: str
    amber: str
    red: str
    wallpaper: str = ""
    card_alpha: int = 255
    style: str = "bento"

    def tint(self, role, percent=13):
        """Blend a role into the card for readable dark and light chip surfaces."""
        accent = getattr(self, role)
        channels = [
            (int(accent[i:i+2], 16) * percent + int(self.card[i:i+2], 16) * (100 - percent)) // 100
            for i in (1, 3, 5)
        ]
        return "#%02x%02x%02x" % tuple(channels)


THEMES = {
    "midnight": Theme("midnight", "深海午夜", "#0b0f19", "#131b2e", "#0e1628",
                      "#28364e", "#30415e", "#edf3ff", "#adbed5", "#91a5c2",
                      "#38bdf8", "#a78bfa", "#34d399", "#fbbf24", "#f87171"),
    "obsidian": Theme("obsidian", "曜石琥珀", "#0c0c0f", "#17171c", "#101014",
                      "#393431", "#443e39", "#fff6e9", "#c6bbb2", "#aaa19b",
                      "#f59e0b", "#34d399", "#6ee7b7", "#facc66", "#fb8080"),
    "nord": Theme("nord", "极地冰蓝", "#19202a", "#232c3b", "#1d2633",
                  "#39485c", "#455670", "#f1f5fb", "#c2cede", "#a5b6cf",
                  "#88c0d0", "#a3be8c", "#8fd5bb", "#ebcb8b", "#f39999"),
    "daylight": Theme("daylight", "日光纸白", "#edf1f7", "#ffffff", "#f4f7fb",
                      "#cbd5e1", "#dce4ef", "#0f172a", "#475569", "#586981",
                      "#0284c7", "#7c3aed", "#047857", "#995000", "#be123c"),
    "emerald": Theme("emerald", "翠竹森林", "#081410", "#10221c", "#0b1a15",
                     "#2b4a3d", "#355e4d", "#edf9f2", "#afcabb", "#92b3a2",
                     "#10b981", "#fbbf24", "#34d399", "#fde68a", "#fb8d91"),
    "cyber": Theme("cyber", "赛博霓虹", "#0b0716", "#17112b", "#110c21",
                   "#39285a", "#4b3772", "#f6f0ff", "#c6b7df", "#ac9cc9",
                   "#22d3ee", "#a78bfa", "#4adea6", "#facc76", "#f472b6"),
    "espresso": Theme("espresso", "焦糖拿铁", "#14100d", "#211a15", "#1a1511",
                      "#4a372c", "#604838", "#f5efe6", "#d6beac", "#bfa695",
                      "#f59e0b", "#fb923c", "#a3d18b", "#fcd38b", "#ff9891"),
    "sakura": Theme("sakura", "樱花暖白", "#faf5f7", "#ffffff", "#fcf0f5",
                    "#e4ccd8", "#eddce6", "#1e1624", "#57435a", "#6d536c",
                    "#e11d48", "#7c3aed", "#047857", "#935106", "#ad1649"),
    "wandering": Theme("wandering", "流浪地球", "#060a0f", "#0a111a", "#070d14",
                       "#27496b", "#162638", "#e6f2ff", "#8ab0cc", "#5b7b96",
                       "#38bdf8", "#ff6a00", "#22c55e", "#f59e0b", "#ef4444",
                       wallpaper="wandering_earth.jpg", card_alpha=208, style="ueg"),
    "stardew": Theme("stardew", "星露谷", "#1f1722", "#f9e6ba", "#f1cf8e",
                     "#9c5924", "#e3c188", "#3a1d0b", "#6b4423", "#8c5f36",
                     "#c85a1c", "#c85a1c", "#2e7d32", "#d98628", "#c94a38",
                     wallpaper="stardew_valley.jpg", card_alpha=246, style="stardew"),
}


def hex_rgba(color_hex, alpha):
    r, g, b = (int(color_hex[i:i+2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {max(0, min(255, int(alpha)))})"


def get_theme(name):
    return THEMES.get(name, THEMES["midnight"]) if isinstance(name, str) else THEMES["midnight"]


# Weather snapshots store the original WMO palette. Resolve it only at paint time.
_default = THEMES["midnight"]
C_AMBER, C_DIM, C_MUTED = _default.amber, _default.dim, _default.muted
C_PURPLE, C_SKY, C_TEXT = _default.purple, _default.sky, _default.text
WEATHER_ROLES = {getattr(_default, role): role for role in ("amber", "dim", "muted", "purple", "sky", "text")}

FONT_CN = '"WenQuanYi Zen Hei", "Microsoft YaHei UI", "DejaVu Sans", sans-serif'
FONT_MONO = '"DejaVu Sans Mono", "Consolas", monospace'


def build_qss(theme):
    t = theme
    central_bg = "transparent" if t.wallpaper else t.bg
    if t.style == "ueg":
        card_rad, sub_rad, btn_rad, pill_rad = 3, 2, 3, 3
        home_card_qss = "QFrame#Card, QFrame#CardAlt { background: transparent; border: none; }"
        overlay_card_qss = f"QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt {{ background: {t.card}; border: 2px solid {t.border}; border-radius: 3px; }}"
        topbar_qss = f"QFrame#TopBar {{ background: {hex_rgba(t.card, 200)}; border: 1px solid {t.border}; border-radius: 3px; }}"
        btn_extra = "border-width: 2px;"
    elif t.style == "stardew":
        card_rad, sub_rad, btn_rad, pill_rad = 10, 10, 8, 8
        home_card_qss = "QFrame#Card, QFrame#CardAlt { background: transparent; border: none; }"
        overlay_card_qss = (
            f"QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt {{ "
            f"background: {t.card}; border: 4px solid {t.border}; border-radius: 10px; }}"
        )
        topbar_qss = (
            "QFrame#TopBar { background: rgba(107, 66, 38, 238); "
            "border: 3px solid #3b1c0a; border-radius: 6px; }"
        )
        btn_extra = (
            "border-top: 2px solid #d49048; border-left: 2px solid #d49048; "
            "border-bottom: 2px solid #4a240c; border-right: 2px solid #4a240c;"
        )
    else:
        card_rad, sub_rad, btn_rad, pill_rad = 24, 18, 18, 19
        card_bg = hex_rgba(t.card, t.card_alpha) if t.wallpaper else t.card
        home_card_qss = f"QFrame#Card, QFrame#CardAlt {{ background: {card_bg}; border: 2px solid {t.border}; border-radius: 24px; }}"
        overlay_card_qss = f"QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt {{ background: {t.card}; border: 2px solid {t.border}; border-radius: 24px; }}"
        topbar_qss = "QFrame#TopBar { background: transparent; border: none; }"
        btn_extra = ""
    sub_bg = hex_rgba(t.inner, min(240, t.card_alpha)) if t.wallpaper else t.inner
    stardew_overrides = ""
    if t.style == "stardew":
        stardew_overrides = """
QFrame#TopBar QLabel#BadgePill {
    background: #4a2913; color: #f7dca8; border: 2px solid #331908;
    border-radius: 6px; padding: 6px 16px; font-size: 24px; font-weight: 700;
}
QFrame#TopBar QLabel[tone="muted"] { color: #f0d4a4; }
QFrame#TopBar QPushButton {
    background: #8c5226; color: #fff3d6; border-radius: 8px;
    border-top: 2px solid #d49048; border-left: 2px solid #d49048;
    border-bottom: 2px solid #4a240c; border-right: 2px solid #4a240c;
}
QFrame#TopBar QPushButton:pressed { background: #6b3b19; }
QLabel#PillOnline { background: #2e7d32; color: #fff8e7; border: 1.5px solid #1b4d1e; border-radius: 8px; padding: 6px 18px; font-size: 25px; font-weight: 700; }
QLabel#PillReserved { background: #ebd09b; color: #3a1d0b; border: 2px solid #9c5924; border-radius: 8px; padding: 6px 16px; font-size: 25px; font-weight: 700; }
QLabel#BadgePill { background: #c85a1c; color: #fff8e7; border: 1.5px solid #7c330d; border-radius: 8px; padding: 6px 16px; font-size: 25px; font-weight: 700; }
QLabel#Weekday { background: #e09c48; color: #3a1d0b; border: 2px solid #8c4d1e; border-radius: 8px; padding: 6px 20px; font-size: 32px; font-weight: 700; }
QLabel#HolidayUrgent { background: #f3d598; color: #3a1d0b; border: 2.5px solid #8c4d1e; border-radius: 8px; padding: 6px 22px; font-size: 30px; font-weight: 700; }
QFrame#SubCard { background: #f1cf8e; border: 2.5px solid #9c5924; border-radius: 10px; }
QFrame#Drawer { background: #3a2212; border-left: 3px solid #9c5924; }
QFrame#Drawer QLabel { color: #f7dca8; }
QFrame#DrawerSection { background: #f9e6ba; border: 3px solid #9c5924; border-radius: 10px; }
QFrame#DrawerSection QLabel { color: #3a1d0b; }
"""
    tones = "".join(
        f'QLabel[tone="{role}"] {{ color: {getattr(t, role)}; }}\n'
        for role in ("muted", "dim", "sky", "purple", "green", "amber", "red")
    )
    pills = "".join(
        f"QLabel#{name} {{ background: {t.tint(role)}; color: {getattr(t, role)}; "
        f"border-radius: {pill_rad}px; padding: 6px 18px; font-size: 26px; font-weight: 600; }}\n"
        for name, role in (("PillOnline", "green"), ("PillOffline", "muted"),
                           ("PillCached", "amber"), ("PillReserved", "purple"), ("BadgePill", "sky"))
    )
    return f"""
QWidget {{ font-family: {FONT_CN}; font-size: 28px; color: {t.text}; }}
#CentralWidget {{ background: {central_bg}; border: none; }}
QFrame#DetailOverlay, QGraphicsView {{ background: {t.bg}; border: none; }}
{topbar_qss}
{home_card_qss}
{overlay_card_qss}
QFrame#DrawerSection {{
    background: {t.card}; border: 2px solid {t.border}; border-radius: {card_rad}px;
}}
QFrame#SubCard, QFrame#DetailBannerOffline {{
    background: {sub_bg}; border: 2px solid {t.border}; border-radius: {sub_rad}px;
}}
QFrame#DetailBannerOffline {{ background: {t.tint("amber", 8)}; }}
QFrame#Rule {{ background: {t.border}; border: none; }}
QLabel#Weekday {{
    background: {t.tint("sky")}; color: {t.sky}; font-size: 34px; font-weight: 700;
    border-radius: {pill_rad}px; padding: 8px 22px;
}}
QLabel#HolidayUrgent {{
    background: {t.tint("amber", 22)}; color: {t.amber}; border: 2.5px solid {t.amber};
    border-radius: {pill_rad}px; padding: 6px 24px; font-size: 32px; font-weight: 700;
}}
QLabel#HolidayToday {{
    background: {t.tint("red", 24)}; color: {t.red}; border: 2.5px solid {t.red};
    border-radius: {pill_rad}px; padding: 6px 24px; font-size: 32px; font-weight: 700;
}}
QLabel#HolidayNormal {{
    background: {t.tint("sky", 18)}; color: {t.sky}; border: 2.5px solid {t.sky};
    border-radius: {pill_rad}px; padding: 6px 24px; font-size: 30px; font-weight: 700;
}}
QLabel#Check {{ border: 3px solid {t.dim}; border-radius: {max(2, sub_rad // 2)}px; }}
QLabel#Checked {{ background: {t.tint("green")}; border: 3px solid {t.green};
                  border-radius: {max(2, sub_rad // 2)}px; color: {t.green}; font-weight: 700; }}
{tones}
{pills}
QPushButton, QAbstractButton, QSlider {{ outline: none; }}
QPushButton {{
    background: {t.card}; border: 2px solid {t.border}; border-radius: {btn_rad}px;
    padding: 0 24px; min-height: 72px; font-size: 28px; font-weight: 600; {btn_extra}
}}
QPushButton#GearBtn {{ padding: 0; font-size: 38px; }}
QPushButton#CityBtn, QPushButton#TabBtn, QPushButton#SleepBtn, QPushButton#Swatch {{
    background: {t.inner};
}}
QPushButton#CityBtnActive, QPushButton#ActionBtn, QPushButton#DoneBtn {{
    background: {t.tint("sky", 10)}; color: {t.sky}; border-color: {t.sky};
}}
QPushButton#Swatch, QPushButton#SwatchActive {{ padding: 0 16px; border-width: 3px; }}
QPushButton#SwatchActive {{ background: {t.tint("sky", 10)}; border-color: {t.sky}; }}
QPushButton#Swatch:focus {{ border-color: {t.dim}; border-style: dashed; }}
QPushButton#SwatchActive:focus {{ background: {t.tint("sky", 16)}; }}
QPushButton#TabBtnActive {{
    background: {t.tint("purple")}; color: {t.purple}; border-color: {t.purple};
}}
QPushButton#CalDay, QPushButton#CalDayMuted, QPushButton#CalDayWeekend,
QPushButton#CalDayToday, QPushButton#CalDaySelected, QPushButton#CalDayTodaySelected {{
    min-height: 0px; padding: 6px; border-radius: 18px; border-width: 2px;
    font-family: {FONT_MONO}; font-size: 32px; font-weight: 700;
}}
QPushButton#CalDay {{ background: {t.inner}; color: {t.text}; border-color: {t.border}; }}
QPushButton#CalDayMuted {{ background: {t.bg}; color: {t.dim}; border-color: transparent; font-weight: 500; }}
QPushButton#CalDayWeekend {{ background: {t.inner}; color: {t.amber}; border-color: {t.border}; }}
QPushButton#CalDayToday {{ background: {t.tint("sky", 12)}; color: {t.sky}; border-color: {t.sky}; }}
QPushButton#CalDaySelected {{ background: {t.tint("purple", 12)}; color: {t.text}; border-color: {t.purple}; }}
QPushButton#CalDayTodaySelected {{ background: {t.tint("sky", 18)}; color: {t.sky}; border-color: {t.purple}; }}
QPushButton:pressed {{ border-color: {t.sky}; background: {t.track}; }}
QFrame#Drawer {{ background: {t.bg}; border-left: 2px solid {t.border}; }}
#Backdrop {{ background: rgba(0, 0, 0, 145); }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {t.track}; border-radius: 5px; min-height: 40px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QSlider::groove:horizontal {{ height: 18px; background: {t.track}; border-radius: 9px; }}
QSlider::sub-page:horizontal {{ background: {t.sky}; border-radius: 9px; }}
QSlider::handle:horizontal {{
    background: {t.card}; border: 4px solid {t.sky}; width: 42px; height: 42px;
    margin: -16px 0; border-radius: 25px;
}}
{stardew_overrides}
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


def quota_role(pct) -> str:
    if pct is None:
        return "dim"
    try:
        p = float(pct)
    except (TypeError, ValueError):
        return "dim"
    if p < 20:
        return "red"
    if p < 50:
        return "amber"
    return "green"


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
