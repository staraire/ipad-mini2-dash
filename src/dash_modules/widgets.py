"""Reusable PyQt6 custom-painted widgets for the 2K Dark Bento dashboard."""
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QCheckBox, QFrame, QWidget

from .theme import (
    C_AMBER,
    C_BG,
    C_DIM,
    C_GREEN,
    C_MUTED,
    C_PURPLE,
    C_RED,
    C_SKY,
    C_TEXT,
    C_TRACK,
    quota_color,
)


class ClickableCard(QFrame):
    """Touch-friendly QFrame that emits clicked() only on clean taps (drag < 24 px)."""

    clicked = pyqtSignal()

    def __init__(self, object_name: str = "Card", parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)
        self._press_pos = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position()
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


class BatteryWidget(QWidget):
    """Crisp iOS-style anti-aliased battery icon with 3-state charging pill and percentage."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cap = 0
        self.charging = False
        self.online = False
        self.setFixedSize(330, 50)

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
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.charging:
            pill_text, pill_bg, pill_fg, pill_border = "充电中", QColor("#0f382a"), QColor(C_GREEN), QColor(C_GREEN)
        elif self.online:
            pill_text, pill_bg, pill_fg, pill_border = "已插线未充", QColor("#142b42"), QColor(C_SKY), QColor(C_SKY)
        else:
            pill_text, pill_bg, pill_fg, pill_border = "未插线", QColor("#1e293b"), QColor(C_MUTED), QColor("#334155")

        if self.charging or self.cap >= 40:
            fill_c = QColor(C_GREEN)
        elif self.cap >= 20:
            fill_c = QColor(C_AMBER)
        else:
            fill_c = QColor(C_RED)

        p.setBrush(pill_bg)
        p.setPen(QPen(pill_border, 1.8))
        p.drawRoundedRect(QRectF(0, 7, 146, 36), 18, 18)
        p.setPen(pill_fg)
        fp = QFont("WenQuanYi Zen Hei", 15)
        fp.setBold(True)
        p.setFont(fp)
        p.drawText(QRectF(0, 7, 146, 36), Qt.AlignmentFlag.AlignCenter, pill_text)

        p.setPen(fill_c)
        f = QFont("DejaVu Sans Mono", 18)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRect(154, 0, 80, self.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{self.cap}%")

        bx, by, bw, bh = 246, 9, 68, 32
        p.setPen(QPen(QColor(C_MUTED), 2.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 7, 7)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C_MUTED))
        p.drawRoundedRect(QRectF(bx + bw + 3, by + 9, 5, 14), 2.5, 2.5)

        pad = 4.5
        max_w = bw - pad * 2
        inner_w = max_w * (self.cap / 100.0)
        if inner_w > 0:
            p.setBrush(fill_c)
            p.drawRoundedRect(QRectF(bx + pad, by + pad, max(6.0, inner_w), bh - pad * 2), 4, 4)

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
        self.setMinimumSize(210, 210)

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


class StackedBarWidget(QWidget):
    """4-segment horizontal bar: input (sky), output (purple), cache_read (green), cache_write (amber)."""

    COLORS = (C_SKY, C_PURPLE, C_GREEN, C_AMBER)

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
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        rad = h / 2.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C_TRACK))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)

        total = sum(self.parts)
        if total <= 0:
            return

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), rad, rad)
        p.setClipPath(clip)

        x = 0.0
        for val, col in zip(self.parts, self.COLORS):
            if val <= 0:
                continue
            seg_w = w * (val / total)
            p.setBrush(QColor(col))
            p.drawRect(QRectF(x, 0, seg_w + 0.5, h))
            x += seg_w


class QuotaBarWidget(QWidget):
    """Sleek horizontal progress bar for remaining AI quota percentage (0..100 or None)."""

    def __init__(self, height_px: int = 16, parent=None):
        super().__init__(parent)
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
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = float(self.height())
        rad = h / 2.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C_TRACK))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)

        if self.pct is None:
            return
        fill_w = max(h if self.pct > 0 else 0.0, w * (self.pct / 100.0))
        if fill_w > 0:
            p.setBrush(QColor(quota_color(self.pct)))
            p.drawRoundedRect(QRectF(0, 0, min(w, fill_w), h), rad, rad)


class MiniBarChartWidget(QWidget):
    """Vertical daily bar chart distinguishing None (unknown) vs 0 vs positive values."""

    def __init__(self, bar_color: str = C_PURPLE, parent=None):
        super().__init__(parent)
        self.bar_color = QColor(bar_color)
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
        label_h = 30.0
        pad_top = 12.0
        chart_h = max(20.0, h - label_h - pad_top)

        p.setPen(QPen(QColor("#202c44"), 1.5))
        p.drawLine(QPointF(0, pad_top + chart_h), QPointF(w, pad_top + chart_h))

        if not self.items:
            p.setPen(QColor(C_DIM))
            p.setFont(QFont("WenQuanYi Zen Hei", 16))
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
                p.setBrush(QColor("#1c2638"))
                p.drawRoundedRect(QRectF(bx, pad_top + chart_h - 4, bar_w, 4), 2, 2)
            elif val <= 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#334155"))
                p.drawRoundedRect(QRectF(bx, pad_top + chart_h - 4, bar_w, 4), 2, 2)
            else:
                bh = max(6.0, chart_h * (float(val) / vmax))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(self.bar_color)
                p.drawRoundedRect(QRectF(bx, pad_top + chart_h - bh, bar_w, bh), 5, 5)

        # Draw first, middle, last date labels
        idxs = {0, n - 1}
        if n >= 5:
            idxs.add(n // 2)
        p.setPen(QColor(C_DIM))
        p.setFont(QFont("DejaVu Sans Mono", 13))
        for i in sorted(idxs):
            lbl = self.items[i][0]
            cx = i * slot_w + slot_w / 2.0
            lw = 90.0
            lx = max(0.0, min(w - lw, cx - lw / 2.0))
            p.drawText(QRectF(lx, pad_top + chart_h + 4, lw, label_h - 4), Qt.AlignmentFlag.AlignCenter, lbl)


class ToggleSwitch(QCheckBox):
    """Touch-friendly iOS-style toggle switch."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setFixedSize(98, 52)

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
