"""Reusable PyQt6 custom-painted widgets for the 2K Bento dashboard."""
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QCheckBox, QFrame, QLabel, QWidget

from .theme import get_theme
from .theme_styles import get_style


class Themed:
    """Paint using semantic colors so switching palettes preserves widget data."""

    theme = get_theme("midnight")

    def apply_theme(self, theme):
        self.theme = theme
        self.update()


def pixel_font(size, bold=False, mono=False):
    font = QFont()
    font.setFamilies(["DejaVu Sans Mono", "Consolas"] if mono else
                     ["WenQuanYi Zen Hei", "Microsoft YaHei UI", "DejaVu Sans"])
    font.setPixelSize(size)
    font.setBold(bold)
    return font


class StyledCard(Themed, QFrame):
    """Non-clickable QFrame delegating custom card chrome to the active ThemeStyle."""

    def __init__(self, object_name: str = "Card", parent=None, *, code: str = "", header_band: bool = False, footer_band: int = 0):
        super().__init__(parent)
        self.setObjectName(object_name)
        self._code = code
        self._header_band = header_band
        self._footer_band = footer_band

    def paintEvent(self, event):
        p = QPainter(self)
        handled = get_style(self.theme).paint_card(
            self, p, self.theme,
            code=self._code,
            header_band=self._header_band,
            footer_band=self._footer_band,
        )
        p.end()
        if not handled:
            super().paintEvent(event)


class ClickableCard(StyledCard):
    """Touch-friendly StyledCard emitting clicked on short taps."""

    clicked = pyqtSignal()

    def __init__(self, object_name: str = "Card", parent=None, *, code: str = "", header_band: bool = False, footer_band: int = 0):
        super().__init__(object_name, parent, code=code, header_band=header_band, footer_band=footer_band)
        self._press_pos = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
            delta = event.position() - self._press_pos
            self._press_pos = None
            if (delta.x() ** 2 + delta.y() ** 2) ** 0.5 < 24.0:
                self.clicked.emit()
                return
        self._press_pos = None
        super().mouseReleaseEvent(event)


class StyledTopBar(Themed, QFrame):
    """Top bar delegating optional custom HUD panel chrome to ThemeStyle."""

    def __init__(self, object_name: str = "TopBar", parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)

    def paintEvent(self, event):
        p = QPainter(self)
        handled = get_style(self.theme).paint_topbar(self, p, self.theme)
        p.end()
        if not handled:
            super().paintEvent(event)


class StyledRule(Themed, QFrame):
    """Horizontal section divider delegating height and painting to ThemeStyle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Rule")
        self.setFixedHeight(2)

    def apply_theme(self, theme):
        self.theme = theme
        self.setFixedHeight(get_style(theme).rule_height())
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        handled = get_style(self.theme).paint_rule(self, p, self.theme)
        p.end()
        if not handled:
            super().paintEvent(event)


class StyledSubCard(Themed, QFrame):
    """Inner tile card delegating optional custom frame painting to ThemeStyle."""

    def __init__(self, object_name: str = "SubCard", parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)

    def paintEvent(self, event):
        p = QPainter(self)
        handled = get_style(self.theme).paint_subcard(self, p, self.theme)
        p.end()
        if not handled:
            super().paintEvent(event)


class HolidayScrollLabel(Themed, QLabel):
    """Holiday countdown pill delegating optional banner chrome to ThemeStyle."""

    def paintEvent(self, event):
        p = QPainter(self)
        get_style(self.theme).paint_holiday_banner(self, p, self.theme)
        p.end()
        super().paintEvent(event)


class MossLensWidget(Themed, QWidget):
    """Iconic 550W / MOSS red-blue optical camera lens indicator (visible in UEG theme)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(46, 46)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        # Outer metallic housing
        p.setPen(QPen(QColor("#5b7b96"), 2.0))
        p.setBrush(QColor("#0d1520"))
        p.drawEllipse(QRectF(3, 3, self.width() - 6, self.height() - 6))
        # Inner red glow halo
        halo = QColor("#ef4444")
        halo.setAlpha(90)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(cx - 12, cy - 12, 24, 24))
        # Bright crimson lens core
        p.setBrush(QColor("#ef4444"))
        p.drawEllipse(QRectF(cx - 6.5, cy - 6.5, 13, 13))
        # Specular cyan glint
        p.setBrush(QColor("#38bdf8"))
        p.drawEllipse(QRectF(cx - 9, cy - 9, 4.5, 4.5))
        p.end()


class BatteryWidget(Themed, QWidget):
    """Crisp iOS-style anti-aliased battery icon with 3-state charging pill and percentage."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cap = 0
        self.charging = False
        self.online = False
        self.setFixedSize(362, 56)

    def set_state(self, cap_str, status, online=False):
        try:
            self.cap = max(0, min(100, int(cap_str)))
        except (TypeError, ValueError):
            self.cap = 0
        self.charging = (status == "Charging")
        self.online = bool(online)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        get_style(self.theme).paint_battery(self, p, self.theme, self.cap, self.charging, self.online)
        p.end()


class RingGauge(Themed, QWidget):
    """Smooth anti-aliased circular gauge widget."""

    def __init__(self, label, role, parent=None):
        super().__init__(parent)
        self.label = label
        self.role = role
        self.value = 0
        self.setMinimumSize(210, 210)

    def set_value(self, val):
        v = max(0, min(100, int(val)))
        if v != self.value:
            self.value = v
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) * 0.88
        x = (self.width() - side) / 2.0
        y = (self.height() - side) / 2.0
        rect = QRectF(x, y, side, side)
        thick = max(16.0, side * 0.095)

        track_pen = QPen(QColor(self.theme.track), thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        p.drawArc(rect, 0, 360 * 16)

        if self.value > 0:
            val_pen = QPen(QColor(getattr(self.theme, self.role)), thick, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(val_pen)
            p.drawArc(rect, 90 * 16, -int(360 * 16 * (self.value / 100.0)))

        use_mono = get_style(self.theme).use_mono_font()
        p.setPen(QColor(self.theme.text))
        p.setFont(pixel_font(42, True, use_mono))
        p.drawText(QRectF(x, y + side * 0.24, side, side * 0.34), Qt.AlignmentFlag.AlignCenter, f"{self.value}%")

        p.setPen(QColor(self.theme.muted))
        p.setFont(pixel_font(28, True, use_mono))
        p.drawText(QRectF(x, y + side * 0.56, side, side * 0.2), Qt.AlignmentFlag.AlignCenter, self.label)


class SparklineWidget(Themed, QWidget):
    """Smooth anti-aliased trend line chart with gradient fill."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = [4] * 28
        self.setMinimumHeight(180)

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

        p.setPen(QPen(QColor(self.theme.border), 1.5))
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
        fill = QColor(self.theme.sky)
        fill.setAlpha(70)
        grad.setColorAt(0.0, fill)
        fill.setAlpha(6)
        grad.setColorAt(1.0, fill)
        p.setBrush(grad)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(area)

        line = QPainterPath()
        line.moveTo(pts[0])
        for pt in pts[1:]:
            line.lineTo(pt)
        p.setPen(QPen(QColor(self.theme.sky), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(line)


class StackedBarWidget(Themed, QWidget):
    """4-segment horizontal bar: input (sky), output (purple), cache_read (green), cache_write (amber)."""

    ROLES = ("sky", "purple", "green", "amber")

    def __init__(self, height_px: int = 18, parent=None):
        super().__init__(parent)
        self.parts = (0.0, 0.0, 0.0, 0.0)
        self.setFixedHeight(height_px)
        self.setMinimumWidth(80)

    def set_values(self, inp=0, out=0, cache_read=0, cache_write=0):
        vals = []
        for v in (inp, out, cache_read, cache_write):
            try:
                vals.append(max(0.0, float(v or 0)))
            except (TypeError, ValueError):
                vals.append(0.0)
        self.parts = tuple(vals)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        get_style(self.theme).paint_stacked_bar(self, p, self.theme, self.parts, self.ROLES)
        p.end()


class QuotaBarWidget(Themed, QWidget):
    """Sleek horizontal progress bar for remaining AI quota percentage (0..100 or None)."""

    def __init__(self, height_px: int = 24, parent=None, *, role=None):
        super().__init__(parent)
        self.role = role
        self.pct = None
        self.setFixedHeight(height_px)
        self.setMinimumWidth(60)

    def set_percent(self, pct):
        if pct is None:
            self.pct = None
        else:
            try:
                self.pct = max(0.0, min(100.0, float(pct)))
            except (TypeError, ValueError):
                self.pct = None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        get_style(self.theme).paint_quota_bar(self, p, self.theme, self.pct, self.role)
        p.end()


class MiniBarChartWidget(Themed, QWidget):
    """Vertical daily bar chart distinguishing None (unknown) vs 0 vs positive values."""

    def __init__(self, role: str = "purple", parent=None):
        super().__init__(parent)
        self.role = role
        self.items = []  # list of (label, value_or_None)
        self.setMinimumHeight(180)

    def set_items(self, items):
        self.items = list(items or [])
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        label_h = 46.0
        pad_top = 12.0
        chart_h = max(20.0, h - label_h - pad_top)

        p.setPen(QPen(QColor(self.theme.border), 1.5))
        p.drawLine(QPointF(0, pad_top + chart_h), QPointF(w, pad_top + chart_h))

        if not self.items:
            p.setPen(QColor(self.theme.dim))
            p.setFont(pixel_font(28))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "暂无趋势数据")
            return

        vals = [v for _, v in self.items if v is not None and v >= 0]
        vmax = max(vals) if vals and max(vals) > 0 else 1.0
        n = len(self.items)
        slot_w = w / max(1, n)
        bar_w = max(6.0, slot_w * 0.58)

        for i, (lbl, val) in enumerate(self.items):
            bx = i * slot_w + (slot_w - bar_w) / 2.0
            if val is None:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(self.theme.track))
                p.drawRoundedRect(QRectF(bx, pad_top + chart_h - 4, bar_w, 4), 2, 2)
            elif val <= 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(self.theme.dim))
                p.drawRoundedRect(QRectF(bx, pad_top + chart_h - 4, bar_w, 4), 2, 2)
            else:
                bh = max(6.0, chart_h * (float(val) / vmax))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(getattr(self.theme, self.role)))
                p.drawRoundedRect(QRectF(bx, pad_top + chart_h - bh, bar_w, bh), 5, 5)

        # Draw first, middle, last date labels
        idxs = {0, n - 1}
        if n >= 5:
            idxs.add(n // 2)
        p.setPen(QColor(self.theme.dim))
        p.setFont(pixel_font(28, mono=get_style(self.theme).use_mono_font()))
        for i in sorted(idxs):
            lbl = self.items[i][0]
            cx = i * slot_w + slot_w / 2.0
            lw = 120.0
            lx = max(0.0, min(w - lw, cx - lw / 2.0))
            p.drawText(QRectF(lx, pad_top + chart_h + 4, lw, label_h - 4), Qt.AlignmentFlag.AlignCenter, lbl)


class ToggleSwitch(Themed, QCheckBox):
    """Touch-friendly iOS-style toggle switch."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setFixedSize(118, 72)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        if get_style(self.theme).paint_toggle(self, p, self.theme, self.isChecked()):
            p.end()
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bg = QColor(self.theme.sky) if self.isChecked() else QColor(self.theme.track)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2.0, h / 2.0)

        r = h - 10
        kx = w - r - 5 if self.isChecked() else 5
        p.setBrush(QColor(self.theme.bg if self.isChecked() else self.theme.text))
        p.drawEllipse(QRectF(kx, 5, r, r))
