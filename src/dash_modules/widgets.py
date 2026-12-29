"""Reusable PyQt6 custom-painted widgets for the 2K Bento dashboard."""
from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QCheckBox, QFrame, QWidget

from .theme import get_theme, quota_role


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


class ClickableCard(Themed, QFrame):
    """Touch-friendly QFrame with custom UEG HUD / Stardew wood-parchment chrome."""

    clicked = pyqtSignal()

    def __init__(self, object_name: str = "Card", parent=None, *, code: str = "", header_band: bool = False):
        super().__init__(parent)
        self.setObjectName(object_name)
        self._press_pos = None
        self._code = code
        self._header_band = header_band

    def paintEvent(self, event):
        style = getattr(self.theme, "style", "bento")
        if style == "bento":
            super().paintEvent(event)
            return

        p = QPainter(self)
        w, h = float(self.width()), float(self.height())
        if style == "ueg":
            # UEG / 550W industrial HUD frame: sharp 2px corners, targeting reticles, module code
            bg = QColor(self.theme.card)
            bg.setAlpha(self.theme.card_alpha)
            p.setBrush(bg)
            p.setPen(QPen(QColor(self.theme.border), 1.5))
            p.drawRect(QRectF(1, 1, w - 2, h - 2))

            # Top-left engineering accent bar
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.theme.purple if self.objectName() == "CardAlt" else self.theme.sky))
            p.drawRect(QRectF(1, 1, 72, 4))

            # Corner L-shaped targeting reticles
            arm = 18.0
            ret = QColor(self.theme.sky)
            p.setPen(QPen(ret, 3.0))
            # top-left
            p.drawLine(QPointF(1.5, 1.5), QPointF(1.5 + arm, 1.5))
            p.drawLine(QPointF(1.5, 1.5), QPointF(1.5, 1.5 + arm))
            # top-right
            p.drawLine(QPointF(w - 1.5, 1.5), QPointF(w - 1.5 - arm, 1.5))
            p.drawLine(QPointF(w - 1.5, 1.5), QPointF(w - 1.5, 1.5 + arm))
            # bottom-left
            p.drawLine(QPointF(1.5, h - 1.5), QPointF(1.5 + arm, h - 1.5))
            p.drawLine(QPointF(1.5, h - 1.5), QPointF(1.5, h - 1.5 - arm))
            # bottom-right
            p.drawLine(QPointF(w - 1.5, h - 1.5), QPointF(w - 1.5 - arm, h - 1.5))
            p.drawLine(QPointF(w - 1.5, h - 1.5), QPointF(w - 1.5, h - 1.5 - arm))

            if self._code:
                p.setPen(QColor(self.theme.dim))
                p.setFont(pixel_font(16, True, True))
                p.drawText(QRectF(w - 220, 8, 198, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._code)
            p.end()
            return

        if style == "stardew":
            # Refined warm wood-parchment Stardew card frame matching reference mockup
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            # 1. Outer dark espresso border
            p.setBrush(QColor("#b86a2c"))
            p.setPen(QPen(QColor("#4a240c"), 2.5))
            p.drawRoundedRect(QRectF(1.25, 1.25, w - 2.5, h - 2.5), 10, 10)
            # 2. Subtle warm bevel highlights along top/left and shadow along bottom/right
            p.setPen(QPen(QColor("#e6a75c"), 2.0))
            p.drawLine(QPointF(10, 3.5), QPointF(w - 10, 3.5))
            p.drawLine(QPointF(3.5, 10), QPointF(3.5, h - 10))
            p.setPen(QPen(QColor("#7c4016"), 2.0))
            p.drawLine(QPointF(10, h - 3.5), QPointF(w - 10, h - 3.5))
            p.drawLine(QPointF(w - 3.5, 10), QPointF(w - 3.5, h - 10))
            # 3. Inner warm parchment fill with crisp brown border
            inner = QRectF(7.5, 7.5, w - 15.0, h - 15.0)
            parch = QColor(self.theme.card)
            parch.setAlpha(self.theme.card_alpha)
            p.setBrush(parch)
            p.setPen(QPen(QColor("#8a4e22"), 2.0))
            p.drawRoundedRect(inner, 6, 6)
            # 4. Optional subtle caramel top header band
            if self._header_band:
                clip = QPainterPath()
                clip.addRoundedRect(QRectF(8.5, 8.5, w - 17.0, h - 17.0), 5, 5)
                p.save()
                p.setClipPath(clip)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(239, 208, 152, 235))
                p.drawRect(QRectF(8.5, 8.5, w - 17.0, 64.0))
                p.setPen(QPen(QColor("#d4a668"), 1.5))
                p.drawLine(QPointF(8.5, 72.5), QPointF(w - 8.5, 72.5))
                p.restore()
            # 5. Tiny crisp 4x4 corner dots
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#6b3714"))
            for rx, ry in ((11, 11), (w - 15, 11), (11, h - 15), (w - 15, h - 15)):
                p.drawRect(QRectF(rx, ry, 4, 4))
            p.end()
            return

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
        style = getattr(self.theme, "style", "bento")
        is_sd = (style == "stardew")
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p_rad = 8 if is_sd else 18
        b_rad = 5 if is_sd else 7

        if self.charging:
            pill_text, role = "充电中", "green"
        elif self.online:
            pill_text, role = "已插线未充", "sky"
        else:
            pill_text, role = "未插线", "muted"
        if is_sd:
            if self.charging:
                pill_bg, pill_fg = QColor("#2e7d32"), QColor("#fff8e7")
            elif self.online:
                pill_bg, pill_fg = QColor("#d89242"), QColor("#3a1d0b")
            else:
                pill_bg, pill_fg = QColor("#8f6239"), QColor("#fff3d6")
        else:
            pill_bg = QColor(self.theme.tint(role))
            pill_fg = QColor(getattr(self.theme, role))

        if self.charging or self.cap >= 40:
            fill_c = QColor("#86efac" if is_sd else self.theme.green)
        elif self.cap >= 20:
            fill_c = QColor("#fde68a" if is_sd else self.theme.amber)
        else:
            fill_c = QColor("#fca5a5" if is_sd else self.theme.red)

        p.setBrush(pill_bg)
        p.setPen(QPen(QColor("#4a240c"), 2.0) if is_sd else Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(0, 4, 166, 48), p_rad, p_rad)
        p.setPen(pill_fg)
        p.setFont(pixel_font(26, True))
        p.drawText(QRectF(0, 4, 166, 48), Qt.AlignmentFlag.AlignCenter, pill_text)

        p.setPen(fill_c)
        p.setFont(pixel_font(30, True, True))
        p.drawText(QRect(172, 0, 94, self.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{self.cap}%")

        bx, by, bw, bh = 280, 12, 68, 32
        frame_c = QColor("#f0d4a4" if is_sd else self.theme.muted)
        p.setPen(QPen(frame_c, 2.5))
        p.setBrush(QColor("#3a1d0b") if is_sd else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(bx, by, bw, bh), b_rad, b_rad)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(frame_c)
        p.drawRoundedRect(QRectF(bx + bw + 3, by + 9, 5, 14), 2.0 if is_sd else 2.5, 2.0 if is_sd else 2.5)

        pad = 4.5
        max_w = bw - pad * 2
        inner_w = max_w * (self.cap / 100.0)
        if inner_w > 0:
            bar_c = QColor("#4ade80" if is_sd and (self.charging or self.cap >= 40) else fill_c)
            p.setBrush(bar_c)
            p.drawRoundedRect(QRectF(bx + pad, by + pad, max(6.0, inner_w), bh - pad * 2), 2.5 if is_sd else 4, 2.5 if is_sd else 4)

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
            p.setBrush(QColor(self.theme.bg))
            p.drawPolygon(bolt)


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

        p.setPen(QColor(self.theme.text))
        p.setFont(pixel_font(42, True, True))
        p.drawText(QRectF(x, y + side * 0.24, side, side * 0.34), Qt.AlignmentFlag.AlignCenter, f"{self.value}%")

        p.setPen(QColor(self.theme.muted))
        p.setFont(pixel_font(28, True, True))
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
        style = getattr(self.theme, "style", "bento")
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        rad = 2.0 if style == "ueg" else (6.0 if style == "stardew" else h / 2.0)

        p.setPen(QPen(QColor("#8c5628"), 2.0) if style == "stardew" else Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)

        total = sum(self.parts)
        if total <= 0:
            return

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(1.5, 1.5, w - 3.0, h - 3.0) if style == "stardew" else QRectF(0, 0, w, h),
                            max(0.0, rad - 1.5), max(0.0, rad - 1.5))
        p.setClipPath(clip)

        pad = 2.0 if style == "stardew" else 0.0
        x = pad
        usable_w = max(0.0, w - pad * 2)
        for val, col in zip(self.parts, self.ROLES):
            if val <= 0:
                continue
            seg_w = usable_w * (val / total)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(getattr(self.theme, col)))
            p.drawRect(QRectF(x, pad, seg_w + 0.5, h - pad * 2))
            x += seg_w
        if style == "stardew":
            p.setBrush(QColor(255, 255, 255, 75))
            p.drawRect(QRectF(pad, pad, usable_w, max(2.0, (h - pad * 2) * 0.30)))
        elif style == "ueg":
            p.setClipping(False)
            p.setPen(QPen(QColor(self.theme.card), 1.5))
            for i in range(1, 10):
                tx = w * i / 10.0
                p.drawLine(QPointF(tx, 0), QPointF(tx, h))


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
        style = getattr(self.theme, "style", "bento")
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        rad = 2.0 if style == "ueg" else (6.0 if style == "stardew" else h / 2.0)

        p.setPen(QPen(QColor("#8c5628"), 2.0) if style == "stardew" else Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.theme.track))
        p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)

        if self.pct is None:
            return
        fill_w = w * self.pct / 100.0
        if fill_w > 0:
            fill_c = QColor(getattr(self.theme, self.role or quota_role(self.pct)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill_c)
            pad = 2.0 if style == "stardew" else 0.0
            fw = max(0.0, min(w - pad * 2, fill_w - pad))
            p.drawRoundedRect(QRectF(pad, pad, fw, h - pad * 2), max(0.0, rad - 1.5), max(0.0, rad - 1.5))
            if style == "stardew":
                p.setBrush(QColor(255, 255, 255, 80))
                p.drawRoundedRect(QRectF(pad + 1, pad + 1, max(0.0, fw - 2), max(2.0, (h - pad * 2) * 0.30)), 2, 2)
            elif style == "ueg":
                p.setPen(QPen(QColor(self.theme.card), 2.0))
                step = w / 8.0
                x = step
                while x < w - 4:
                    p.drawLine(QPointF(x, 0), QPointF(x, h))
                    x += step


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
        p.setFont(pixel_font(28, mono=True))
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
