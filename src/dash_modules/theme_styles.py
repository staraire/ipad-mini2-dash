"""Pluggable theme-style registry so adding new themes stays self-contained.

NOTE: Keep this module free of top-level PyQt6 imports so Windows host tools
(which import dash_modules.theme without PyQt6) continue to work cleanly.
"""
from functools import lru_cache

from .theme import hex_rgba, quota_role

THEME_STYLES = {}


def register_style(style_obj):
    THEME_STYLES[style_obj.name] = style_obj
    return style_obj


def get_style(theme):
    style_name = getattr(theme, "style", "bento")
    return THEME_STYLES.get(style_name, THEME_STYLES["bento"])


def _pixel_font(size, bold=False, mono=False):
    from PyQt6.QtGui import QFont

    font = QFont()
    font.setFamilies(
        ["DejaVu Sans Mono", "Consolas"]
        if mono
        else ["WenQuanYi Zen Hei", "Microsoft YaHei UI", "DejaVu Sans"]
    )
    font.setPixelSize(size)
    font.setBold(bold)
    return font


class ThemeStyle:
    """Default Bento theme style hooks. Subclass and register to add custom chrome."""

    name = "bento"

    def qss_spec(self, theme) -> dict:
        t = theme
        card_bg = hex_rgba(t.card, t.card_alpha) if t.wallpaper else t.card
        return {
            "card_rad": 24,
            "sub_rad": 18,
            "btn_rad": 18,
            "pill_rad": 19,
            "home_card_qss": f"QFrame#Card, QFrame#CardAlt {{ background: {card_bg}; border: 2px solid {t.border}; border-radius: 24px; }}",
            "overlay_card_qss": f"QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt {{ background: {t.card}; border: 2px solid {t.border}; border-radius: 24px; }}",
            "topbar_qss": "QFrame#TopBar { background: transparent; border: none; }",
            "btn_extra": "",
            "extra_qss": "",
        }

    def badge_text(self, theme) -> str:
        return "DASHBOARD"

    def show_moss_lens(self) -> bool:
        return False

    def theme_button_icon(self, theme, swatch_fn):
        return swatch_fn(theme), (72, 40)

    def gear_button_icon(self, theme, qta_mod):
        if qta_mod:
            try:
                return qta_mod.icon("fa5s.cog", color=theme.text), (38, 38)
            except Exception:
                pass
        return None, (38, 38)

    def weather_pixmap(self, icon_name: str, theme, size: int):
        return None

    def checkbox_pixmap(self, checked: bool, size: int = 36):
        return None

    def big_digit_pixmap(self, text: str, scale: int, role: str = "text"):
        return None

    def paint_card(self, widget, painter, theme, *, code="", header_band=False, footer_band=0) -> bool:
        return False

    def paint_topbar(self, widget, painter, theme) -> bool:
        return False

    def paint_subcard(self, widget, painter, theme) -> bool:
        return False

    def paint_rule(self, widget, painter, theme) -> bool:
        return False

    def rule_height(self) -> int:
        return 2

    def paint_toggle(self, widget, painter, theme, checked: bool) -> bool:
        return False

    def use_mono_font(self) -> bool:
        return True

    def smooth_pixmap_transform(self) -> bool:
        return True

    def paint_holiday_banner(self, widget, painter, theme) -> None:
        return

    def paint_battery(self, widget, p, theme, cap, charging, online) -> None:
        from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
        from PyQt6.QtGui import QColor, QPen, QPolygonF

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        if charging:
            pill_text, role = "充电中", "green"
        elif online:
            pill_text, role = "已插线未充", "sky"
        else:
            pill_text, role = "未插线", "muted"
        pill_bg = QColor(theme.tint(role))
        pill_fg = QColor(getattr(theme, role))
        fill_c = QColor(theme.green if (charging or cap >= 40) else (theme.amber if cap >= 20 else theme.red))

        p.setBrush(pill_bg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(0, 4, 166, 48), 18, 18)
        p.setPen(pill_fg)
        p.setFont(_pixel_font(26, True))
        p.drawText(QRectF(0, 4, 166, 48), Qt.AlignmentFlag.AlignCenter, pill_text)

        p.setPen(fill_c)
        p.setFont(_pixel_font(30, True, True))
        p.drawText(QRect(172, 0, 94, widget.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{cap}%")

        bx, by, bw, bh = 280, 12, 68, 32
        p.setPen(QPen(QColor(theme.muted), 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 7, 7)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.muted))
        p.drawRoundedRect(QRectF(bx + bw + 3, by + 9, 5, 14), 2.5, 2.5)

        pad = 4.5
        inner_w = (bw - pad * 2) * (cap / 100.0)
        if inner_w > 0:
            p.setBrush(fill_c)
            p.drawRoundedRect(QRectF(bx + pad, by + pad, max(6.0, inner_w), bh - pad * 2), 4, 4)

        if charging:
            cx, cy = bx + bw / 2.0, by + bh / 2.0
            bolt = QPolygonF([
                QPointF(cx + 3, cy - 10), QPointF(cx - 6, cy + 1), QPointF(cx - 1, cy + 1),
                QPointF(cx - 3, cy + 10), QPointF(cx + 6, cy - 1), QPointF(cx + 1, cy - 1),
            ])
            p.setBrush(QColor(theme.bg))
            p.drawPolygon(bolt)

    def paint_quota_bar(self, widget, p, theme, pct, role) -> None:
        from PyQt6.QtCore import QRectF, Qt
        from PyQt6.QtGui import QColor

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        w, h = float(widget.width()), float(widget.height())
        rad = h / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)
        if pct is None:
            return
        fill_w = w * pct / 100.0
        if fill_w > 0:
            p.setBrush(QColor(getattr(theme, role or quota_role(pct))))
            p.drawRoundedRect(QRectF(0, 0, fill_w, h), rad, rad)

    def paint_stacked_bar(self, widget, p, theme, parts, roles) -> None:
        from PyQt6.QtCore import QRectF, Qt
        from PyQt6.QtGui import QColor, QPainterPath

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        w, h = float(widget.width()), float(widget.height())
        rad = h / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)
        total = sum(parts)
        if total <= 0:
            return
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), rad, rad)
        p.setClipPath(clip)
        x = 0.0
        for val, col in zip(parts, roles):
            if val <= 0:
                continue
            seg_w = w * (val / total)
            p.setBrush(QColor(getattr(theme, col)))
            p.drawRect(QRectF(x, 0, seg_w + 0.5, h))
            x += seg_w

    def calendar_cell_style(self, theme, in_month, is_today, is_selected):
        return 18.0, None, None, None


class UegStyle(ThemeStyle):
    """Wandering Earth / 550W industrial HUD chrome."""

    name = "ueg"

    def qss_spec(self, theme) -> dict:
        t = theme
        return {
            "card_rad": 3,
            "sub_rad": 2,
            "btn_rad": 3,
            "pill_rad": 3,
            "home_card_qss": "QFrame#Card, QFrame#CardAlt { background: transparent; border: none; }",
            "overlay_card_qss": f"QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt {{ background: {t.card}; border: 2px solid {t.border}; border-radius: 3px; }}",
            "topbar_qss": f"QFrame#TopBar {{ background: {hex_rgba(t.card, 200)}; border: 1px solid {t.border}; border-radius: 3px; }}",
            "btn_extra": "border-width: 2px;",
            "extra_qss": "",
        }

    def badge_text(self, theme) -> str:
        return "UEG // 550W"

    def show_moss_lens(self) -> bool:
        return True

    def paint_card(self, widget, p, theme, *, code="", header_band=False, footer_band=0) -> bool:
        from PyQt6.QtCore import QPointF, QRectF, Qt
        from PyQt6.QtGui import QColor, QPen

        w, h = float(widget.width()), float(widget.height())
        bg = QColor(theme.card)
        bg.setAlpha(theme.card_alpha)
        p.setBrush(bg)
        p.setPen(QPen(QColor(theme.border), 1.5))
        p.drawRect(QRectF(1, 1, w - 2, h - 2))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.purple if widget.objectName() == "CardAlt" else theme.sky))
        p.drawRect(QRectF(1, 1, 72, 4))

        arm = 18.0
        p.setPen(QPen(QColor(theme.sky), 3.0))
        for (x0, y0, dx, dy) in (
            (1.5, 1.5, arm, arm),
            (w - 1.5, 1.5, -arm, arm),
            (1.5, h - 1.5, arm, -arm),
            (w - 1.5, h - 1.5, -arm, -arm),
        ):
            p.drawLine(QPointF(x0, y0), QPointF(x0 + dx, y0))
            p.drawLine(QPointF(x0, y0), QPointF(x0, y0 + dy))

        if code:
            p.setPen(QColor(theme.dim))
            p.setFont(_pixel_font(16, True, True))
            p.drawText(QRectF(w - 220, 8, 198, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, code)
        return True

    def paint_quota_bar(self, widget, p, theme, pct, role) -> None:
        from PyQt6.QtCore import QPointF, QRectF, Qt
        from PyQt6.QtGui import QColor, QPen

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        w, h = float(widget.width()), float(widget.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), 2.0, 2.0)
        if pct is None:
            return
        fill_w = w * pct / 100.0
        if fill_w > 0:
            p.setBrush(QColor(getattr(theme, role or quota_role(pct))))
            p.drawRoundedRect(QRectF(0, 0, fill_w, h), 1.0, 1.0)
            p.setPen(QPen(QColor(theme.card), 2.0))
            step = w / 8.0
            x = step
            while x < w - 4:
                p.drawLine(QPointF(x, 0), QPointF(x, h))
                x += step

    def paint_stacked_bar(self, widget, p, theme, parts, roles) -> None:
        from PyQt6.QtCore import QPointF, QRectF, Qt
        from PyQt6.QtGui import QColor, QPainterPath, QPen

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        w, h = float(widget.width()), float(widget.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), 2.0, 2.0)
        total = sum(parts)
        if total <= 0:
            return
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), 2.0, 2.0)
        p.setClipPath(clip)
        x = 0.0
        for val, col in zip(parts, roles):
            if val <= 0:
                continue
            seg_w = w * (val / total)
            p.setBrush(QColor(getattr(theme, col)))
            p.drawRect(QRectF(x, 0, seg_w + 0.5, h))
            x += seg_w
        p.setClipping(False)
        p.setPen(QPen(QColor(theme.card), 1.5))
        for i in range(1, 10):
            tx = w * i / 10.0
            p.drawLine(QPointF(tx, 0), QPointF(tx, h))

    def calendar_cell_style(self, theme, in_month, is_today, is_selected):
        return 2.0, None, None, None


class StardewStyle(ThemeStyle):
    """Authentic 16-bit Stardew Valley UI chrome (4px virtual pixel grid)."""

    name = "stardew"

    @staticmethod
    def _fill_stepped(p, x: int, y: int, w: int, h: int, cut: int, color):
        """Fill an axis-aligned rectangle with crisp 4px-stepped pixel corner notches."""
        p.fillRect(x + cut, y, w - cut * 2, h, color)
        if cut > 0:
            p.fillRect(x, y + cut, w, h - cut * 2, color)
            step = 4
            row = step
            while row < cut:
                inset = cut - row
                p.fillRect(x + inset, y + row, w - inset * 2, step, color)
                p.fillRect(x + inset, y + h - row - step, w - inset * 2, step, color)
                row += step

    @classmethod
    def _paint_panel_9slice(cls, p, w: int, h: int, thick: bool = False):
        """Clean Stardew menu panel: orange-gold 9-slice border + apricot-gold gradient."""
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor, QLinearGradient

        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)

        if thick:
            # Home-page chunky 24px border (4px virtual grid)
            cls._fill_stepped(p, 0, 0, w, h, 12, QColor("#683700"))
            cls._fill_stepped(p, 4, 4, w - 8, h - 8, 8, QColor("#FA9404"))
            cls._fill_stepped(p, 12, 12, w - 24, h - 24, 4, QColor("#B35000"))
            p.fillRect(20, 20, w - 40, h - 40, QColor("#DC9C6C"))
            inset = 24
        else:
            # Sub-pages & TopBar 16px border
            cls._fill_stepped(p, 0, 0, w, h, 8, QColor("#683700"))
            cls._fill_stepped(p, 4, 4, w - 8, h - 8, 4, QColor("#FA9404"))
            cls._fill_stepped(p, 8, 8, w - 16, h - 16, 4, QColor("#B35000"))
            p.fillRect(12, 12, w - 24, h - 24, QColor("#DC9C6C"))
            inset = 16

        # Clean vertical apricot-gold gradient (boosted slightly for cool 63% sRGB LCD)
        ix, iy, iw, ih = inset, inset, max(0, w - inset * 2), max(0, h - inset * 2)
        grad = QLinearGradient(0, iy, 0, iy + ih)
        grad.setColorAt(0.0, QColor("#FFD47E"))
        grad.setColorAt(0.5, QColor("#F8C479"))
        grad.setColorAt(1.0, QColor("#EEAB5E"))
        p.fillRect(ix, iy, iw, ih, grad)
        p.restore()

    def use_mono_font(self) -> bool:
        return False

    def smooth_pixmap_transform(self) -> bool:
        return False

    def rule_height(self) -> int:
        return 8

    def qss_spec(self, theme) -> dict:
        font_sans = '"WenQuanYi Zen Hei", "Microsoft YaHei UI", "DejaVu Sans", sans-serif'
        extra = """
QFrame#TopBar QLabel#BadgePill {
    background: #DB7B03; color: #3B1701; border: 4px solid #683700;
    border-radius: 0px; padding: 4px 16px; font-size: 24px; font-weight: 700;
}
QFrame#TopBar QLabel[tone="muted"] { color: #3B1701; font-weight: 700; }
QFrame#TopBar QPushButton {
    background: #DB7B03; color: #3B1701; border-radius: 0px;
    border-top: 4px solid #F4A807; border-left: 4px solid #F4A807;
    border-bottom: 4px solid #B34D03; border-right: 4px solid #683700;
    padding-top: 0px; padding-bottom: 0px; font-weight: 700;
}
QFrame#TopBar QPushButton:pressed {
    background: #C26602;
    border-top: 4px solid #622A1B; border-left: 4px solid #622A1B;
    border-bottom: 4px solid #F4A807; border-right: 4px solid #F4A807;
    padding-top: 4px;
}
QPushButton#ActionBtn, QPushButton#BackBtn, QPushButton#DoneBtn,
QPushButton#SleepBtn, QPushButton#GearBtn, QPushButton#CityBtn, QPushButton#Swatch {
    background: #DB7B03; color: #3B1701; border-radius: 0px;
    border-top: 4px solid #F4A807; border-left: 4px solid #F4A807;
    border-bottom: 4px solid #B34D03; border-right: 4px solid #683700;
    font-weight: 700;
}
QPushButton#CityBtnActive, QPushButton#SwatchActive {
    background: #FFD686; color: #3B1701; border-radius: 0px;
    border: 4px solid #B83818; font-weight: 700;
}
QPushButton#TabBtn {
    background: #C48448; color: #3B1701; border-radius: 0px;
    border-top: 4px solid #E5A456; border-left: 4px solid #E5A456;
    border-bottom: 4px solid #683700; border-right: 4px solid #683700;
    font-weight: 700;
}
QPushButton#TabBtnActive {
    background: #FFD686; color: #3B1701; border-radius: 0px;
    border-top: 4px solid #FA9404; border-left: 4px solid #FA9404;
    border-right: 4px solid #B35000; border-bottom: 4px solid #FFD686;
    font-weight: 700;
}
QPushButton:pressed {
    background: #C26602;
    border-top: 4px solid #622A1B; border-left: 4px solid #622A1B;
    border-bottom: 4px solid #F4A807; border-right: 4px solid #F4A807;
}
QFrame#Rule { background: transparent; border: none; min-height: 8px; max-height: 8px; }
QLabel#PillOnline { background: #36A836; color: #FFF8E7; border: 4px solid #1D5E1D; border-radius: 0px; padding: 4px 16px; font-size: 24px; font-weight: 700; }
QLabel#PillOffline { background: #B88652; color: #3B1701; border: 4px solid #683700; border-radius: 0px; padding: 4px 16px; font-size: 24px; font-weight: 700; }
QLabel#PillReserved { background: #F7C67A; color: #3B1701; border: 4px solid #683700; border-radius: 0px; padding: 6px 16px; min-width: 72px; font-size: 24px; font-weight: 700; }
QLabel#PillCached { background: #F4A807; color: #3B1701; border: 4px solid #683700; border-radius: 0px; padding: 6px 16px; min-width: 72px; font-size: 24px; font-weight: 700; }
QLabel#BadgePill { background: #DB7B03; color: #3B1701; border: 4px solid #683700; border-radius: 0px; padding: 6px 16px; min-width: 72px; font-size: 24px; font-weight: 700; }
QLabel#Weekday { background: #F7C67A; color: #3B1701; border: 4px solid #683700; border-radius: 0px; padding: 4px 18px; font-size: 32px; font-weight: 700; }
QLabel#HolidayUrgent, QLabel#HolidayToday, QLabel#HolidayNormal { background: transparent; border: none; color: #3B1701; padding: 8px 36px; font-size: 30px; font-weight: 700; }
QFrame#SubCard { background: transparent; border: none; }
QFrame#DetailOverlay { background: #2B160B; border: none; }
QFrame#DetailOverlay > QLabel { color: #FFE7A8; }
QFrame#DetailOverlay QFrame#SubCard { background: transparent; border: none; }
QFrame#DetailBannerOffline { background: #F7C67A; border: 4px solid #683700; border-radius: 0px; }
QFrame#Drawer { background: #D89852; border-left: 8px solid #683700; }
QFrame#Drawer > QLabel { color: #3B1701; font-weight: 700; }
QFrame#DrawerSection { background: #FFD47E; border: 4px solid #683700; border-top-color: #FA9404; border-left-color: #FA9404; border-radius: 0px; }
QFrame#DrawerSection QLabel { color: #3B1701; }
QScrollBar:vertical { background: #D4A060; width: 36px; border: 4px solid #683700; border-radius: 0px; }
QScrollBar::handle:vertical {
    background: #DB7B03; min-height: 56px; border-radius: 0px;
    border-top: 4px solid #F4A807; border-left: 4px solid #F4A807;
    border-bottom: 4px solid #B34D03; border-right: 4px solid #683700;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QSlider::groove:horizontal { height: 24px; background: #D4A060; border: 4px solid #683700; border-radius: 0px; }
QSlider::sub-page:horizontal { background: #DB7B03; border: 4px solid #683700; border-radius: 0px; }
QSlider::handle:horizontal {
    background: #DB7B03; width: 44px; height: 44px; margin: -14px 0; border-radius: 0px;
    border-top: 4px solid #F4A807; border-left: 4px solid #F4A807;
    border-bottom: 4px solid #B34D03; border-right: 4px solid #683700;
}
"""
        return {
            "card_rad": 0,
            "sub_rad": 0,
            "btn_rad": 0,
            "pill_rad": 0,
            "font_cn": font_sans,
            "font_mono": font_sans,
            "home_card_qss": "QFrame#Card, QFrame#CardAlt { background: transparent; border: none; }",
            "overlay_card_qss": "QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt { background: transparent; border: none; }",
            "topbar_qss": "QFrame#TopBar { background: transparent; border: none; }",
            "btn_extra": (
                "background: #DB7B03; color: #3B1701; font-weight: 700; "
                "border-top: 4px solid #F4A807; border-left: 4px solid #F4A807; "
                "border-bottom: 4px solid #B34D03; border-right: 4px solid #683700;"
            ),
            "extra_qss": extra,
        }

    def theme_button_icon(self, theme, swatch_fn):
        try:
            from .pixel_icons import stardew_junimo_icon
            return stardew_junimo_icon(40), (40, 40)
        except Exception:
            return super().theme_button_icon(theme, swatch_fn)

    def gear_button_icon(self, theme, qta_mod):
        try:
            from .pixel_icons import stardew_gear_icon
            return stardew_gear_icon(48), (48, 48)
        except Exception:
            return super().gear_button_icon(theme, qta_mod)

    def weather_pixmap(self, icon_name: str, theme, size: int):
        if not icon_name:
            return None
        try:
            from .pixel_icons import stardew_weather_pixmap
            return stardew_weather_pixmap(icon_name, size)
        except Exception:
            return None

    def checkbox_pixmap(self, checked: bool, size: int = 36):
        try:
            from .pixel_icons import stardew_checkbox_pixmap
            return stardew_checkbox_pixmap(checked, size)
        except Exception:
            return None

    def big_digit_pixmap(self, text: str, scale: int, role: str = "text"):
        try:
            from .pixel_icons import stardew_digit_pixmap
            fg = "#B83818" if role == "sky" else "#3B1701"
            return stardew_digit_pixmap(text, scale, fg=fg, shadow="#C37948")
        except Exception:
            return None

    @staticmethod
    @lru_cache(maxsize=12)
    def _cached_panel(w: int, h: int, thick: bool):
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QPainter, QPixmap

        pix = QPixmap(w, h)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        try:
            StardewStyle._paint_panel_9slice(p, w, h, thick=thick)
        finally:
            p.end()
        return pix

    def paint_card(self, widget, p, theme, *, code="", header_band=False, footer_band=0) -> bool:
        w, h = int(widget.width()), int(widget.height())
        if w <= 0 or h <= 0:
            return True
        if w * h <= 800_000:
            pix = self._cached_panel(w, h, bool(code))
            p.drawPixmap(0, 0, pix)
        else:
            self._paint_panel_9slice(p, w, h, thick=bool(code))
        return True

    def paint_topbar(self, widget, p, theme) -> bool:
        self._paint_panel_9slice(p, int(widget.width()), int(widget.height()))
        return True

    def paint_subcard(self, widget, p, theme) -> bool:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        # Authentic recessed Stardew inventory slot
        p.fillRect(0, 0, w, h, QColor("#F7C67A"))
        p.fillRect(0, 0, w, 4, QColor("#B86B2B"))
        p.fillRect(0, 0, 4, h, QColor("#B86B2B"))
        p.fillRect(0, h - 4, w, 4, QColor("#FFE5A6"))
        p.fillRect(w - 4, 0, 4, h, QColor("#FFE5A6"))
        p.restore()
        return True

    def paint_rule(self, widget, p, theme) -> bool:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w = int(widget.width())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(0, 0, w, 4, QColor("#823904"))
        p.fillRect(0, 4, w, 4, QColor("#D48E48"))
        p.restore()
        return True

    def paint_toggle(self, widget, p, theme, checked: bool) -> bool:
        pix = self.checkbox_pixmap(checked, 64)
        if pix is None:
            return False
        x = (int(widget.width()) - pix.width()) // 2
        y = (int(widget.height()) - pix.height()) // 2
        p.drawPixmap(x, y, pix)
        return True

    def paint_holiday_banner(self, widget, p, theme) -> None:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)

        # Center cream parchment strip (#FFE7A8) matching Map title scroll
        self._fill_stepped(p, 16, 4, w - 32, h - 8, 0, QColor("#683700"))
        p.fillRect(20, 8, w - 40, h - 16, QColor("#FFE7A8"))
        p.fillRect(20, 8, w - 40, 4, QColor("#FFF6D4"))
        p.fillRect(20, h - 12, w - 40, 4, QColor("#E5A456"))

        # Left & right stepped curled scroll ends
        for rx, crease in ((0, 12), (w - 20, w - 16)):
            self._fill_stepped(p, rx, 0, 20, h, 4, QColor("#683700"))
            p.fillRect(rx + 4, 4, 12, h - 8, QColor("#E5A456"))
            p.fillRect(rx + 4, 4, 12, 4, QColor("#FFE7A8"))
            p.fillRect(crease, 4, 4, h - 8, QColor("#C47834"))

        p.restore()

    def paint_battery(self, widget, p, theme, cap, charging, online) -> None:
        from PyQt6.QtCore import QRect, Qt
        from PyQt6.QtGui import QColor

        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        if charging:
            pill_text, pill_bg, pill_fg = "充电中", QColor("#36A836"), QColor("#FFF8E7")
        elif online:
            pill_text, pill_bg, pill_fg = "已插线未充", QColor("#DB7B03"), QColor("#3B1701")
        else:
            pill_text, pill_bg, pill_fg = "未插线", QColor("#C48448"), QColor("#3B1701")

        if charging or cap >= 40:
            fill_c, hi_c = QColor("#36C836"), QColor("#7CE87C")
        elif cap >= 20:
            fill_c, hi_c = QColor("#F4A807"), QColor("#FFE066")
        else:
            fill_c, hi_c = QColor("#C94A38"), QColor("#F27C6B")

        # Hard-edged pixel status pill
        self._fill_stepped(p, 0, 4, 166, 48, 4, QColor("#683700"))
        p.fillRect(4, 8, 158, 40, pill_bg)
        p.fillRect(4, 8, 158, 4, QColor(255, 255, 255, 70))
        p.setPen(pill_fg)
        p.setFont(_pixel_font(25, True))
        p.drawText(QRect(0, 4, 166, 48), Qt.AlignmentFlag.AlignCenter, pill_text)

        # Dark brown percentage readout (high contrast on apricot-gold TopBar)
        p.setPen(QColor("#3B1701"))
        p.setFont(_pixel_font(30, True, False))
        p.drawText(QRect(172, 0, 94, widget.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{cap}%")

        # Square pixel battery housing (dark brown outline + recessed cream interior)
        p.setPen(Qt.PenStyle.NoPen)
        bx, by, bw, bh = 280, 12, 68, 32
        p.fillRect(bx, by, bw, bh, QColor("#683700"))
        p.fillRect(bx + 4, by + 4, bw - 8, bh - 8, QColor("#F7C67A"))
        p.fillRect(bx + bw, by + 8, 8, 16, QColor("#683700"))

        max_w = bw - 8
        inner_w = int(round(max_w * (cap / 100.0)))
        if inner_w > 0:
            p.fillRect(bx + 4, by + 4, max(4, inner_w), bh - 8, fill_c)
            p.fillRect(bx + 4, by + 4, max(4, inner_w), 4, hi_c)

        if charging:
            cx, cy = bx + 28, by + 4
            bolt = ((8, 0), (4, 4), (4, 8), (0, 12), (8, 12), (8, 16), (12, 16), (12, 12), (16, 8), (8, 8), (8, 4))
            for ox, oy in bolt:
                p.fillRect(cx + ox - 2, cy + oy, 6, 4, QColor("#3B1701"))
            for ox, oy in bolt:
                p.fillRect(cx + ox, cy + oy, 4, 4, QColor("#FFE066"))
        p.restore()

    def paint_quota_bar(self, widget, p, theme, pct, role) -> None:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(0, 0, w, h, QColor("#683700"))
        iw, ih = max(0, w - 8), max(0, h - 8)
        p.fillRect(4, 4, iw, ih, QColor("#D49650"))
        if ih >= 8:
            p.fillRect(4, 4, iw, 4, QColor("#B86B2B"))
        if pct is not None and iw > 0 and ih > 0:
            fw = int(round(iw * max(0.0, min(100.0, float(pct))) / 100.0))
            if fw > 0:
                role_key = role or quota_role(pct)
                palette = {
                    "green": ("#36A836", "#7CE87C"),
                    "amber": ("#F4A807", "#FFE066"),
                    "red": ("#C94A38", "#F27C6B"),
                }
                main_c, hi_c = palette.get(role_key, (getattr(theme, role_key), "#FFEBB1"))
                p.fillRect(4, 4, fw, ih, QColor(main_c))
                p.fillRect(4, 4, fw, min(4, ih), QColor(hi_c))
        p.restore()

    def paint_stacked_bar(self, widget, p, theme, parts, roles) -> None:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        p.fillRect(0, 0, w, h, QColor("#683700"))
        iw, ih = max(0, w - 8), max(0, h - 8)
        p.fillRect(4, 4, iw, ih, QColor("#D49650"))
        if ih >= 8:
            p.fillRect(4, 4, iw, 4, QColor("#B86B2B"))
        total = sum(parts)
        if total > 0 and iw > 0 and ih > 0:
            seg_colors = {
                "sky": "#397BB5",
                "purple": "#9252A5",
                "green": "#36A836",
                "amber": "#DB7B03",
            }
            x = 4
            for idx, (val, col) in enumerate(zip(parts, roles)):
                if val <= 0:
                    continue
                seg_w = (4 + iw - x) if idx == len(parts) - 1 else int(round(iw * (val / total)))
                seg_w = min(seg_w, 4 + iw - x)
                if seg_w <= 0:
                    continue
                p.fillRect(x, 4, seg_w, ih, QColor(seg_colors.get(col, getattr(theme, col))))
                x += seg_w
            p.fillRect(4, 4, x - 4, min(4, ih), QColor(255, 255, 255, 85))
        p.restore()

    def calendar_cell_style(self, theme, in_month, is_today, is_selected):
        from PyQt6.QtGui import QColor

        if is_today and not is_selected:
            return 0.0, QColor("#FFE484"), QColor("#683700"), 4.0
        if is_selected:
            return 0.0, QColor("#FFD686"), QColor("#B83818"), 4.0
        if in_month:
            return 0.0, QColor("#F7C67A"), QColor("#B86B2B"), 4.0
        return 0.0, QColor("#E6B46A"), QColor("#C88A44"), 2.0


register_style(ThemeStyle())
register_style(UegStyle())
register_style(StardewStyle())
