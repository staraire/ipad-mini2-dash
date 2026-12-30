"""Pluggable theme-style registry so adding new themes stays self-contained.

NOTE: Keep this module free of top-level PyQt6 imports so Windows host tools
(which import dash_modules.theme without PyQt6) continue to work cleanly.
"""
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

    def paint_subcard(self, widget, painter, theme) -> bool:
        return False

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
    """Stardew Valley chunky 16-bit pixel-art wood & golden parchment style (4px virtual grid)."""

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

    def qss_spec(self, theme) -> dict:
        t = theme
        extra = """
QFrame#TopBar QLabel#BadgePill {
    background: #543018; color: #F8DFB0; border: 4px solid #331808;
    border-radius: 0px; padding: 4px 16px; font-size: 24px; font-weight: 700;
}
QFrame#TopBar QLabel[tone="muted"] { color: #F3DAB0; }
QFrame#TopBar QPushButton {
    background: #C8742B; color: #FFF4DA; border-radius: 0px;
    border-top: 4px solid #FFC16B; border-left: 4px solid #FFC16B;
    border-bottom: 8px solid #78330F; border-right: 4px solid #48200F;
    padding-top: 0px; padding-bottom: 0px;
}
QFrame#TopBar QPushButton:pressed {
    background: #A85B1E;
    border-top: 4px solid #48200F; border-left: 4px solid #48200F;
    border-bottom: 4px solid #FFC16B; border-right: 4px solid #FFC16B;
    padding-top: 4px;
}
QFrame#Rule { background: #CC9144; border: none; min-height: 4px; max-height: 4px; }
QLabel#PillOnline { background: #2E7D32; color: #FFF8E7; border: 4px solid #1B4D1E; border-radius: 0px; padding: 4px 16px; font-size: 24px; font-weight: 700; }
QLabel#PillReserved { background: #F2B84A; color: #3A1708; border: 4px solid #713713; border-radius: 0px; padding: 6px 16px; min-width: 72px; font-size: 24px; font-weight: 700; }
QLabel#PillCached { background: #EFA52A; color: #3A1708; border: 4px solid #713713; border-radius: 0px; padding: 6px 16px; min-width: 72px; font-size: 24px; font-weight: 700; }
QLabel#BadgePill { background: #C95B22; color: #FFF8E7; border: 4px solid #6B2A0A; border-radius: 0px; padding: 6px 16px; min-width: 72px; font-size: 24px; font-weight: 700; }
QLabel#Weekday { background: #E5A24C; color: #3A1708; border: 4px solid #5E2E10; border-radius: 0px; padding: 4px 18px; font-size: 32px; font-weight: 700; }
QLabel#HolidayUrgent, QLabel#HolidayToday, QLabel#HolidayNormal { background: transparent; border: none; color: #3A1708; padding: 8px 36px; font-size: 30px; font-weight: 700; }
QFrame#SubCard { background: transparent; border: none; }
QFrame#DetailOverlay { background: #2B160B; border: none; }
QFrame#DetailOverlay QFrame#SubCard { background: #F4B948; border-top: 4px solid #874316; border-left: 4px solid #874316; border-bottom: 4px solid #FFE082; border-right: 4px solid #FFE082; border-radius: 0px; }
QFrame#Drawer { background: #482816; border-left: 12px solid #843B16; }
QFrame#Drawer QLabel { color: #F7DCA8; }
QFrame#DrawerSection { background: #FFD362; border-top: 8px solid #FFBB61; border-left: 8px solid #FFBB61; border-bottom: 8px solid #48200F; border-right: 8px solid #48200F; border-radius: 0px; }
QFrame#DrawerSection QLabel { color: #3A1708; }
"""
        return {
            "card_rad": 0,
            "sub_rad": 0,
            "btn_rad": 0,
            "pill_rad": 0,
            "font_cn": '"WenQuanYi Zen Hei Sharp", "WenQuanYi Zen Hei", "Microsoft YaHei UI", sans-serif',
            "font_mono": '"DejaVu Serif", "WenQuanYi Zen Hei Sharp", serif',
            "home_card_qss": "QFrame#Card, QFrame#CardAlt { background: transparent; border: none; }",
            "overlay_card_qss": "QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt { background: transparent; border: none; }",
            "topbar_qss": (
                "QFrame#TopBar { background: rgba(128, 67, 31, 242); "
                "border-top: 4px solid #FFC16B; border-left: 4px solid #FFC16B; "
                "border-bottom: 4px solid #48200F; border-right: 4px solid #48200F; border-radius: 0px; }"
            ),
            "btn_extra": (
                "border-top: 4px solid #FFC16B; border-left: 4px solid #FFC16B; "
                "border-bottom: 8px solid #78330F; border-right: 4px solid #48200F;"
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
            fg = "#C94E18" if role == "sky" else "#3A1708"
            return stardew_digit_pixmap(text, scale, fg=fg, shadow="#D6912C")
        except Exception:
            return None

    def paint_card(self, widget, p, theme, *, code="", header_band=False, footer_band=0) -> bool:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor, QLinearGradient

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)

        # 5-layer chunky 20px oak pixel frame (1 virtual pixel = 4px)
        # 1. Outer dark outline (4px, stepped cut=12)
        self._fill_stepped(p, 0, 0, w, h, 12, QColor("#48200F"))
        # 2. Outer bevel (4px, cut=8): shadow base + bright top/left
        self._fill_stepped(p, 4, 4, w - 8, h - 8, 8, QColor("#843B16"))
        p.fillRect(12, 4, w - 24, 4, QColor("#FFBB61"))
        p.fillRect(4, 12, 4, h - 24, QColor("#FFBB61"))
        p.fillRect(8, 8, 4, 4, QColor("#FFBB61"))
        # 3. Oak body (4px, cut=4) + sparse deterministic wood-grain ticks
        self._fill_stepped(p, 8, 8, w - 16, h - 16, 4, QColor("#D98232"))
        dark_g, light_g = QColor("#B65C22"), QColor("#F09B43")
        gx = 64
        idx = 0
        while gx < w - 72:
            glen = 24 if idx % 2 == 0 else 16
            p.fillRect(gx, 8, glen, 4, dark_g if idx % 2 == 0 else light_g)
            p.fillRect(gx + 16, h - 12, 20, 4, light_g if idx % 2 == 0 else dark_g)
            gx += 112
            idx += 1
        gy = 72
        idx = 0
        while gy < h - 72:
            glen = 20 if idx % 2 == 0 else 28
            p.fillRect(8, gy, 4, glen, light_g if idx % 2 == 0 else dark_g)
            p.fillRect(w - 12, gy + 12, 4, 20, dark_g if idx % 2 == 0 else light_g)
            gy += 120
            idx += 1
        # 4. Inner recessed bevel (4px, cut=4): bright base + dark top/left
        self._fill_stepped(p, 12, 12, w - 24, h - 24, 4, QColor("#EDA047"))
        p.fillRect(16, 12, w - 32, 4, QColor("#A94E1D"))
        p.fillRect(12, 16, 4, h - 32, QColor("#A94E1D"))
        # 5. Inner dark outline (4px, cut=4)
        self._fill_stepped(p, 16, 16, w - 32, h - 32, 4, QColor("#6B3014"))

        # High-chroma Stardew golden-yellow parchment interior (20px inset)
        ix, iy, iw, ih = 20, 20, w - 40, h - 40
        grad = QLinearGradient(0, iy, 0, iy + ih)
        grad.setColorAt(0.0, QColor(255, 217, 102, 254))
        grad.setColorAt(1.0, QColor(245, 184, 65, 254))
        p.fillRect(ix, iy, iw, ih, grad)
        # Subtle horizontal wooden-plank lines (evokes Stardew title board)
        plank_c = QColor(210, 140, 32, 42)
        py = iy + 44
        while py < iy + ih - 24:
            p.fillRect(ix, py, iw, 4, plank_c)
            py += 44
        # Subtle 4px top & left inner drop shadow
        p.fillRect(ix, iy, iw, 4, QColor("#D4912A"))
        p.fillRect(ix, iy, 4, ih, QColor("#D4912A"))

        # Optional header & footer bands
        if header_band:
            p.fillRect(ix, iy, iw, 68, QColor("#EFA834"))
            if code == "MET-02 // ENV":
                p.fillRect(ix, iy + 68, iw, 4, QColor("#B87330"))
        if footer_band > 0:
            fy = iy + ih - int(footer_band)
            p.fillRect(ix, fy, iw, int(footer_band), QColor("#ECA432"))

        # 4 chunky 16x16px brass corner studs
        for sx, sy in ((8, 8), (w - 24, 8), (8, h - 24), (w - 24, h - 24)):
            p.fillRect(sx, sy, 16, 16, QColor("#633015"))
            p.fillRect(sx + 4, sy + 4, 8, 8, QColor("#D99A45"))
            p.fillRect(sx + 4, sy + 4, 4, 4, QColor("#FFE49A"))

        p.restore()
        return True

    def paint_subcard(self, widget, p, theme) -> bool:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)

        # 16px chunky pixel-wood frame for 3-day Weather tiles (4px virtual pixel grid)
        self._fill_stepped(p, 0, 0, w, h, 8, QColor("#48200F"))
        self._fill_stepped(p, 4, 4, w - 8, h - 8, 4, QColor("#843B16"))
        p.fillRect(8, 4, w - 16, 4, QColor("#FFBB61"))
        p.fillRect(4, 8, 4, h - 16, QColor("#FFBB61"))
        self._fill_stepped(p, 8, 8, w - 16, h - 16, 4, QColor("#D98232"))
        p.fillRect(12, 12, w - 24, h - 24, QColor("#6B3014"))
        # Warm golden inner fill with subtle top/left inner shadow
        p.fillRect(16, 16, w - 32, h - 32, QColor("#F6BD49"))
        p.fillRect(16, 16, w - 32, 4, QColor("#D4912A"))
        p.fillRect(16, 16, 4, h - 32, QColor("#D4912A"))

        p.restore()
        return True

    def paint_holiday_banner(self, widget, p, theme) -> None:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)

        # Center parchment strip with 4px hard pixel outline
        self._fill_stepped(p, 16, 4, w - 32, h - 8, 0, QColor("#743812"))
        p.fillRect(20, 8, w - 40, h - 16, QColor("#FFD56B"))
        p.fillRect(20, 8, w - 40, 4, QColor("#FFF2B2"))
        p.fillRect(20, h - 12, w - 40, 4, QColor("#D9962E"))

        # Left & right 20px stepped rolled scroll ends
        for rx, crease in ((0, 12), (w - 20, w - 16)):
            self._fill_stepped(p, rx, 0, 20, h, 4, QColor("#743812"))
            p.fillRect(rx + 4, 4, 12, h - 8, QColor("#E5A438"))
            p.fillRect(rx + 4, 4, 12, 4, QColor("#FFF2B2"))
            p.fillRect(crease, 4, 4, h - 8, QColor("#B56D28"))

        p.restore()

    def paint_battery(self, widget, p, theme, cap, charging, online) -> None:
        from PyQt6.QtCore import QRect, Qt
        from PyQt6.QtGui import QColor

        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        if charging:
            pill_text, pill_bg, pill_fg = "充电中", QColor("#2E7D32"), QColor("#FFF8E7")
        elif online:
            pill_text, pill_bg, pill_fg = "已插线未充", QColor("#E4A14C"), QColor("#3A1D0B")
        else:
            pill_text, pill_bg, pill_fg = "未插线", QColor("#8F6239"), QColor("#FFF3D6")

        if charging or cap >= 40:
            fill_c, hi_c = QColor("#68C94F"), QColor("#9BDD68")
        elif cap >= 20:
            fill_c, hi_c = QColor("#FDE68A"), QColor("#FFF6C4")
        else:
            fill_c, hi_c = QColor("#FCA5A5"), QColor("#FFD0D0")

        # Hard-edged pixel status pill
        self._fill_stepped(p, 0, 4, 166, 48, 4, QColor("#48200F"))
        p.fillRect(4, 8, 158, 40, pill_bg)
        p.fillRect(4, 8, 158, 4, QColor(255, 255, 255, 65))
        p.setPen(pill_fg)
        p.setFont(_pixel_font(25, True))
        p.drawText(QRect(0, 4, 166, 48), Qt.AlignmentFlag.AlignCenter, pill_text)

        # Percentage readout
        p.setPen(fill_c)
        p.setFont(_pixel_font(30, True, True))
        p.drawText(QRect(172, 0, 94, widget.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{cap}%")

        # Square pixel battery housing (4px border, 8x16 terminal nub)
        p.setPen(Qt.PenStyle.NoPen)
        bx, by, bw, bh = 280, 12, 68, 32
        p.fillRect(bx, by, bw, bh, QColor("#F3DAB0"))
        p.fillRect(bx + 4, by + 4, bw - 8, bh - 8, QColor("#3A1D0B"))
        p.fillRect(bx + bw, by + 8, 8, 16, QColor("#F3DAB0"))

        max_w = bw - 8
        inner_w = int(round(max_w * (cap / 100.0)))
        if inner_w > 0:
            p.fillRect(bx + 4, by + 4, max(4, inner_w), bh - 8, fill_c)
            p.fillRect(bx + 4, by + 4, max(4, inner_w), 4, hi_c)

        if charging:
            cx, cy = bx + 28, by + 4
            bolt = ((8, 0), (4, 4), (4, 8), (0, 12), (8, 12), (8, 16), (12, 16), (12, 12), (16, 8), (8, 8), (8, 4))
            for ox, oy in bolt:
                p.fillRect(cx + ox - 2, cy + oy, 6, 4, QColor("#48200F"))
            for ox, oy in bolt:
                p.fillRect(cx + ox, cy + oy, 4, 4, QColor("#FFDC55"))
        p.restore()

    def paint_quota_bar(self, widget, p, theme, pct, role) -> None:
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QColor

        w, h = int(widget.width()), int(widget.height())
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        # 4px dark espresso border + empty recessed groove
        p.fillRect(0, 0, w, h, QColor("#48200F"))
        iw, ih = max(0, w - 8), max(0, h - 8)
        p.fillRect(4, 4, iw, ih, QColor("#B87939"))
        if ih >= 8:
            p.fillRect(4, h - 8, iw, 4, QColor("#DCA45E"))
        if pct is not None and iw > 0 and ih > 0:
            fw = int(round(iw * max(0.0, min(100.0, float(pct))) / 100.0))
            if fw > 0:
                role_key = role or quota_role(pct)
                palette = {
                    "green": ("#54AD43", "#9BDD68"),
                    "amber": ("#EFA52A", "#FFDC67"),
                    "red": ("#D94C35", "#FF8960"),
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
        p.fillRect(0, 0, w, h, QColor("#48200F"))
        iw, ih = max(0, w - 8), max(0, h - 8)
        p.fillRect(4, 4, iw, ih, QColor("#B87939"))
        if ih >= 8:
            p.fillRect(4, h - 8, iw, 4, QColor("#DCA45E"))
        total = sum(parts)
        if total > 0 and iw > 0 and ih > 0:
            seg_colors = {
                "sky": "#397BB5",
                "purple": "#9252A5",
                "green": "#489344",
                "amber": "#D88B24",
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
            return 0.0, QColor("#FFE066"), QColor("#713713"), 4.0
        if is_selected:
            return 0.0, QColor("#FFF0A6"), QColor("#AB4425"), 6.0
        if in_month:
            return 0.0, QColor("#F5BC48"), QColor("#713713"), 4.0
        bg = QColor(222, 174, 86, 175)
        border = QColor(156, 102, 36, 140)
        return 0.0, bg, border, 2.0


register_style(ThemeStyle())
register_style(UegStyle())
register_style(StardewStyle())
