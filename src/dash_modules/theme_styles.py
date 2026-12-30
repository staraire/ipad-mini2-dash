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

    def paint_card(self, widget, painter, theme, *, code="", header_band=False, footer_band=0) -> bool:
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
    """Stardew Valley warm buttery-cream parchment & cinnamon wood style."""

    name = "stardew"

    def qss_spec(self, theme) -> dict:
        t = theme
        extra = """
QFrame#TopBar QLabel#BadgePill {
    background: #543018; color: #f8dfb0; border: 2px solid #331808;
    border-radius: 6px; padding: 6px 16px; font-size: 24px; font-weight: 700;
}
QFrame#TopBar QLabel[tone="muted"] { color: #f3dab0; }
QFrame#TopBar QPushButton {
    background: #9a5a28; color: #fff4da; border-radius: 8px;
    border-top: 2.5px solid #df9c50; border-left: 2.5px solid #df9c50;
    border-bottom: 2.5px solid #4a220c; border-right: 2.5px solid #4a220c;
}
QFrame#TopBar QPushButton:pressed { background: #75401a; }
QFrame#Rule { background: #d4a656; border: none; }
QLabel#PillOnline { background: #2e7d32; color: #fff8e7; border: 1.5px solid #1b4d1e; border-radius: 8px; padding: 6px 18px; font-size: 25px; font-weight: 700; }
QLabel#PillReserved { background: #e8bf72; color: #3a1d0b; border: 2px solid #9c5924; border-radius: 8px; padding: 6px 16px; font-size: 25px; font-weight: 700; }
QLabel#BadgePill { background: #c95b22; color: #fff8e7; border: 1.5px solid #7c330d; border-radius: 8px; padding: 6px 16px; font-size: 25px; font-weight: 700; }
QLabel#Weekday { background: #e5a24c; color: #3a1d0b; border: 2px solid #6b3714; border-radius: 8px; padding: 6px 20px; font-size: 32px; font-weight: 700; }
QLabel#HolidayUrgent, QLabel#HolidayToday, QLabel#HolidayNormal { background: transparent; border: none; color: #3a1d0b; padding: 8px 34px; font-size: 30px; font-weight: 700; }
QFrame#SubCard { background: #ecc16e; border-top: 3px solid #e6a856; border-left: 3px solid #e6a856; border-bottom: 3px solid #8a4718; border-right: 3px solid #8a4718; border-radius: 10px; }
QFrame#Drawer { background: #3a2212; border-left: 3px solid #9c5924; }
QFrame#Drawer QLabel { color: #f7dca8; }
QFrame#DrawerSection { background: #f8d88e; border: 3px solid #c8742b; border-radius: 10px; }
QFrame#DrawerSection QLabel { color: #3a1d0b; }
"""
        return {
            "card_rad": 10,
            "sub_rad": 10,
            "btn_rad": 8,
            "pill_rad": 8,
            "home_card_qss": "QFrame#Card, QFrame#CardAlt { background: transparent; border: none; }",
            "overlay_card_qss": (
                f"QFrame#DetailOverlay QFrame#Card, QFrame#DetailOverlay QFrame#CardAlt {{ "
                f"background: {t.card}; border: 4px solid {t.border}; border-radius: 10px; }}"
            ),
            "topbar_qss": (
                "QFrame#TopBar { background: rgba(120, 73, 42, 232); "
                "border: 2.5px solid #3d1d0b; border-top: 2.5px solid #a86d42; border-radius: 8px; }"
            ),
            "btn_extra": (
                "border-top: 2.5px solid #df9c50; border-left: 2.5px solid #df9c50; "
                "border-bottom: 2.5px solid #4a220c; border-right: 2.5px solid #4a220c;"
            ),
            "extra_qss": extra,
        }

    def theme_button_icon(self, theme, swatch_fn):
        try:
            from .pixel_icons import stardew_junimo_icon
            return stardew_junimo_icon(44), (44, 44)
        except Exception:
            return super().theme_button_icon(theme, swatch_fn)

    def gear_button_icon(self, theme, qta_mod):
        try:
            from .pixel_icons import stardew_gear_icon
            return stardew_gear_icon(42), (42, 42)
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

    def paint_card(self, widget, p, theme, *, code="", header_band=False, footer_band=0) -> bool:
        from PyQt6.QtCore import QPointF, QRectF, Qt
        from PyQt6.QtGui import QColor, QLinearGradient, QPainterPath, QPen

        w, h = float(widget.width()), float(widget.height())
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        # 1. Outer cinnamon wood border with dark espresso outline
        p.setBrush(QColor("#c8742b"))
        p.setPen(QPen(QColor("#4a220c"), 2.5))
        p.drawRoundedRect(QRectF(1.25, 1.25, w - 2.5, h - 2.5), 10, 10)
        # 2. Warm bevel highlight (top/left) & shadow (bottom/right)
        p.setPen(QPen(QColor("#f2b96a"), 2.0))
        p.drawLine(QPointF(10, 3.5), QPointF(w - 10, 3.5))
        p.drawLine(QPointF(3.5, 10), QPointF(3.5, h - 10))
        p.setPen(QPen(QColor("#7a3b12"), 2.0))
        p.drawLine(QPointF(10, h - 3.5), QPointF(w - 10, h - 3.5))
        p.drawLine(QPointF(w - 3.5, 10), QPointF(w - 3.5, h - 10))
        # 3. Inner bright golden-yellow parchment gradient
        inner = QRectF(7.5, 7.5, w - 15.0, h - 15.0)
        grad = QLinearGradient(0, 8, 0, h - 8)
        grad.setColorAt(0.0, QColor(252, 228, 162, 252))
        grad.setColorAt(1.0, QColor(244, 206, 128, 252))
        p.setBrush(grad)
        p.setPen(QPen(QColor("#6e3714"), 1.5))
        p.drawRoundedRect(inner, 6, 6)
        # 4. Clipped header & footer caramel bands
        if header_band or footer_band > 0:
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(8.5, 8.5, w - 17.0, h - 17.0), 5, 5)
            p.save()
            p.setClipPath(clip)
            if header_band:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(238, 194, 110, 245))
                p.drawRect(QRectF(8.5, 8.5, w - 17.0, 66.0))
                p.setPen(QPen(QColor("#c99242"), 1.5))
                p.drawLine(QPointF(8.5, 74.5), QPointF(w - 8.5, 74.5))
            if footer_band > 0:
                fb_h = float(footer_band)
                fy = h - 8.5 - fb_h
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(238, 196, 114, 240))
                p.drawRect(QRectF(8.5, fy, w - 17.0, fb_h))
                p.setPen(QPen(QColor("#c99242"), 1.5))
                p.drawLine(QPointF(8.5, fy), QPointF(w - 8.5, fy))
            p.restore()
        # 5. Tiny crisp 4x4 corner rivets
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#6e3714"))
        for rx, ry in ((11, 11), (w - 15, 11), (11, h - 15), (w - 15, h - 15)):
            p.drawRect(QRectF(rx, ry, 4, 4))
        return True

    def paint_holiday_banner(self, widget, p, theme) -> None:
        from PyQt6.QtCore import QPointF, QRectF
        from PyQt6.QtGui import QColor, QPen

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        w, h = float(widget.width()), float(widget.height())
        p.setBrush(QColor("#f2cb7c"))
        p.setPen(QPen(QColor("#7a4018"), 2.0))
        p.drawRoundedRect(QRectF(14, 3, w - 28, h - 6), 4, 4)
        p.setPen(QPen(QColor("#fce9be"), 1.5))
        p.drawLine(QPointF(16, 5.5), QPointF(w - 16, 5.5))
        for cx, crease_x in ((3.0, 10.5), (w - 16.0, w - 11.5)):
            p.setBrush(QColor("#dca44c"))
            p.setPen(QPen(QColor("#7a4018"), 2.0))
            p.drawRoundedRect(QRectF(cx, 1.0, 13.0, h - 2.0), 5, 5)
            p.setPen(QPen(QColor("#b8843c"), 1.5))
            p.drawLine(QPointF(crease_x, 5.0), QPointF(crease_x, h - 5.0))

    def paint_battery(self, widget, p, theme, cap, charging, online) -> None:
        from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
        from PyQt6.QtGui import QColor, QPen, QPolygonF

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        if charging:
            pill_text, pill_bg, pill_fg = "充电中", QColor("#2e7d32"), QColor("#fff8e7")
        elif online:
            pill_text, pill_bg, pill_fg = "已插线未充", QColor("#e4a14c"), QColor("#3a1d0b")
        else:
            pill_text, pill_bg, pill_fg = "未插线", QColor("#8f6239"), QColor("#fff3d6")

        if charging or cap >= 40:
            fill_c = QColor("#84cc5c")
        elif cap >= 20:
            fill_c = QColor("#fde68a")
        else:
            fill_c = QColor("#fca5a5")

        p.setBrush(pill_bg)
        p.setPen(QPen(QColor("#4a220c"), 2.0))
        p.drawRoundedRect(QRectF(0, 4, 166, 48), 8, 8)
        p.setPen(pill_fg)
        p.setFont(_pixel_font(26, True))
        p.drawText(QRectF(0, 4, 166, 48), Qt.AlignmentFlag.AlignCenter, pill_text)

        p.setPen(fill_c)
        p.setFont(_pixel_font(30, True, True))
        p.drawText(QRect(172, 0, 94, widget.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{cap}%")

        bx, by, bw, bh = 280, 12, 68, 32
        frame_c = QColor("#f3dab0")
        p.setPen(QPen(frame_c, 2.5))
        p.setBrush(QColor("#3a1d0b"))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 5, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(frame_c)
        p.drawRoundedRect(QRectF(bx + bw + 3, by + 9, 5, 14), 2.0, 2.0)

        pad = 4.5
        inner_w = (bw - pad * 2) * (cap / 100.0)
        if inner_w > 0:
            bar_c = QColor("#68c94f" if (charging or cap >= 40) else fill_c)
            p.setBrush(bar_c)
            p.drawRoundedRect(QRectF(bx + pad, by + pad, max(6.0, inner_w), bh - pad * 2), 2.5, 2.5)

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
        from PyQt6.QtGui import QColor, QPen

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        w, h = float(widget.width()), float(widget.height())
        rad = 8.0
        p.setPen(QPen(QColor("#9c622b"), 2.0))
        p.setBrush(QColor(theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)
        if pct is None:
            return
        fill_w = w * pct / 100.0
        if fill_w > 0:
            role_key = role or quota_role(pct)
            sd_colors = {"green": "#4ca644", "amber": "#e6a932", "red": "#df6348"}
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(sd_colors.get(role_key, getattr(theme, role_key))))
            pad = 2.0
            fw = max(0.0, min(w - pad * 2, fill_w - pad))
            p.drawRoundedRect(QRectF(pad, pad, fw, h - pad * 2), max(0.0, rad - 1.5), max(0.0, rad - 1.5))
            p.setBrush(QColor(255, 255, 255, 90))
            p.drawRoundedRect(QRectF(pad + 1, pad + 1, max(0.0, fw - 2), max(2.0, (h - pad * 2) * 0.32)), 3, 3)

    def paint_stacked_bar(self, widget, p, theme, parts, roles) -> None:
        from PyQt6.QtCore import QRectF, Qt
        from PyQt6.QtGui import QColor, QPainterPath, QPen

        p.setRenderHint(p.RenderHint.Antialiasing, True)
        w, h = float(widget.width()), float(widget.height())
        rad = 8.0
        p.setPen(QPen(QColor("#9c622b"), 2.0))
        p.setBrush(QColor(theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)
        total = sum(parts)
        if total <= 0:
            return
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(1.5, 1.5, w - 3.0, h - 3.0), max(0.0, rad - 1.5), max(0.0, rad - 1.5))
        p.setClipPath(clip)
        pad = 2.0
        x = pad
        usable_w = max(0.0, w - pad * 2)
        for val, col in zip(parts, roles):
            if val <= 0:
                continue
            seg_w = usable_w * (val / total)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(getattr(theme, col)))
            p.drawRect(QRectF(x, pad, seg_w + 0.5, h - pad * 2))
            x += seg_w
        p.setBrush(QColor(255, 255, 255, 75))
        p.drawRect(QRectF(pad, pad, usable_w, max(2.0, (h - pad * 2) * 0.30)))

    def calendar_cell_style(self, theme, in_month, is_today, is_selected):
        from PyQt6.QtGui import QColor

        if in_month and not (is_today or is_selected):
            return 8.0, QColor("#ecc16e"), QColor("#9c5924"), 2.0
        if not in_month:
            bg = QColor("#e8d3aa")
            bg.setAlpha(180)
            border = QColor("#b88a56")
            border.setAlpha(120)
            return 8.0, bg, border, 1.2
        return 8.0, None, None, None


register_style(ThemeStyle())
register_style(UegStyle())
register_style(StardewStyle())
