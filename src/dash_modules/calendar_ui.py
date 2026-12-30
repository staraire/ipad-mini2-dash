"""Custom-painted 2K Bento Calendar overlay with Chinese lunar dates and holidays."""
import calendar
from datetime import date, timedelta

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .holidays import day_holiday_info, lunar_full_text, upcoming_holidays
from .theme import C_TEXT, FONT_MONO, get_theme
from .theme_styles import get_style
from .widgets import StyledCard

WEEKDAYS_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


class CalendarDayCell(QWidget):
    """Custom-painted rounded calendar cell with solar day, lunar/holiday subtitle, 休/班 badge & todo dot."""

    clicked = pyqtSignal(object)  # emits datetime.date

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme = get_theme("midnight")
        self.day_date = None
        self.in_month = True
        self.is_today = False
        self.is_selected = False
        self.todo_count = 0
        self.info = {}
        self._press_pos = None
        self.setMinimumSize(100, 96)

    def apply_theme(self, theme):
        self.theme = theme
        self.update()

    def set_data(self, d: date, in_month: bool, is_today: bool, is_selected: bool, todo_count: int):
        self.day_date = d
        self.in_month = in_month
        self.is_today = is_today
        self.is_selected = is_selected
        self.todo_count = todo_count
        self.info = day_holiday_info(d)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
            delta = event.position() - self._press_pos
            self._press_pos = None
            if (delta.x() ** 2 + delta.y() ** 2) ** 0.5 < 24.0 and self.day_date is not None:
                self.clicked.emit(self.day_date)
                return
        self._press_pos = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        if self.day_date is None:
            return
        t = self.theme
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0)

        # Card fill & border
        if self.is_today and self.is_selected:
            bg = QColor(t.sky)
            bg.setAlpha(42)
            border_c = QColor(t.purple)
            border_w = 3.2
        elif self.is_today:
            bg = QColor(t.sky)
            bg.setAlpha(28)
            border_c = QColor(t.sky)
            border_w = 2.6
        elif self.is_selected:
            bg = QColor(t.purple)
            bg.setAlpha(30)
            border_c = QColor(t.purple)
            border_w = 3.0
        elif self.in_month:
            bg = QColor(t.inner)
            border_c = QColor(t.border)
            border_w = 1.6
        else:
            bg = QColor(t.bg)
            border_c = QColor(t.border)
            border_c.setAlpha(70)
            border_w = 1.0

        rad, bg_ov, border_ov, bw_ov = get_style(t).calendar_cell_style(
            t, self.in_month, self.is_today, self.is_selected
        )
        p.setRenderHint(QPainter.RenderHint.Antialiasing, rad > 0.0)
        if bg_ov is not None:
            bg = bg_ov
        if border_ov is not None:
            border_c = border_ov
        if bw_ov is not None:
            border_w = bw_ov
        if rad == 0.0:
            p.setPen(Qt.PenStyle.NoPen)
            w_i, h_i = int(self.width()), int(self.height())
            p.fillRect(0, 0, w_i, h_i, bg)
            if self.is_selected:
                p.fillRect(0, 0, w_i, 4, border_c)
                p.fillRect(0, h_i - 4, w_i, 4, border_c)
                p.fillRect(0, 0, 4, h_i, border_c)
                p.fillRect(w_i - 4, 0, 4, h_i, border_c)
            else:
                p.fillRect(0, 0, w_i, 4, border_c)
                p.fillRect(0, 0, 4, h_i, border_c)
                hi_c = QColor("#FFE5A6") if self.in_month else QColor("#F5CB80")
                p.fillRect(0, h_i - 4, w_i, 4, hi_c)
                p.fillRect(w_i - 4, 0, 4, h_i, hi_c)
        else:
            p.setBrush(bg)
            p.setPen(QPen(border_c, border_w))
            p.drawRoundedRect(r, rad, rad)

        # Solar day number color
        is_weekend = self.day_date.weekday() >= 5
        if not self.in_month:
            num_color = QColor(t.dim)
        elif self.is_today:
            num_color = QColor(t.sky)
        elif is_weekend:
            num_color = QColor(t.amber)
        else:
            num_color = QColor(t.text)

        fn = QFont("WenQuanYi Zen Hei" if not get_style(t).use_mono_font() else "DejaVu Sans Mono")
        fn.setPixelSize(52)
        fn.setBold(True)
        p.setFont(fn)
        p.setPen(num_color)
        num_rect = QRectF(8, 22, self.width() - 16, self.height() * 0.50)
        p.drawText(num_rect, Qt.AlignmentFlag.AlignCenter, str(self.day_date.day))

        # Top-right badge: 休 / 班
        badge = self.info.get("badge", "")
        if badge and self.in_month:
            bx = self.width() - 48
            by = 10
            bc = QColor(t.green if badge == "休" else t.muted)
            bf = QColor(bc)
            bf.setAlpha(38)
            p.setBrush(bf)
            p.setPen(QPen(bc, 1.4))
            if rad == 0.0:
                p.drawRect(QRectF(bx, by, 40, 30))
            else:
                p.drawRoundedRect(QRectF(bx, by, 40, 30), 8, 8)
            fb = QFont("WenQuanYi Zen Hei")
            fb.setPixelSize(19)
            fb.setBold(True)
            p.setFont(fb)
            p.setPen(bc)
            p.drawText(QRectF(bx, by, 40, 30), Qt.AlignmentFlag.AlignCenter, badge)

        # Todo due indicator dot in top-left corner
        if self.todo_count > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.purple))
            if rad == 0.0:
                p.drawRect(QRectF(14, 16, 12, 12))
            else:
                p.drawEllipse(QRectF(14, 16, 14, 14))

        # Subtitle: holiday > solar term > lunar day
        sub = self.info.get("subtitle", "")
        sub_kind = self.info.get("subtitle_kind", "lunar")
        if sub:
            if not self.in_month:
                sc = QColor(t.dim)
                bold = False
            elif sub_kind == "holiday":
                sc = QColor(t.red)
                bold = True
            elif sub_kind == "term":
                sc = QColor(t.green)
                bold = True
            elif sub.endswith("月") or sub.startswith("闰"):
                sc = QColor(t.sky)
                bold = True
            else:
                sc = QColor(t.muted)
                bold = False
            fs = QFont("WenQuanYi Zen Hei")
            fs.setPixelSize(24)
            fs.setBold(bold)
            p.setFont(fs)
            p.setPen(sc)
            sub_rect = QRectF(6, self.height() - 48, self.width() - 12, 36)
            p.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, sub)


class CalendarOverlay(QFrame):
    """2K Bento Month Calendar with Lunar dates, 24 solar terms, holidays & countdowns."""

    back_requested = pyqtSignal()

    def __init__(self, theme, tz_getter, todos_getter, parent=None):
        super().__init__(parent)
        self.setObjectName("DetailOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.theme = theme
        self.tz_getter = tz_getter
        self.todos_getter = todos_getter
        today = self._today()
        self.cal_year = today.year
        self.cal_month = today.month
        self.cal_selected = today
        self.cells = []
        self._build_ui()
        self.hide()

    def _today(self) -> date:
        from datetime import datetime, timedelta, timezone
        return datetime.now(timezone(timedelta(hours=int(self.tz_getter())))).date()

    def _mk_lbl(self, text: str, size: int, tone: str = "text", bold: bool = False, mono: bool = False, center: bool = False):
        lbl = QLabel(text)
        lbl.setProperty("tone", tone)
        if mono:
            lbl.setProperty("mono", "true")
        font = lbl.font()
        font.setPixelSize(size)
        font.setBold(bold)
        lbl.setFont(font)
        if center:
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return lbl

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 26, 28, 28)
        root.setSpacing(20)

        # Header bar
        hdr = QHBoxLayout()
        hdr.setSpacing(18)
        back_btn = QPushButton("‹ 返回")
        back_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        back_btn.clicked.connect(self.back_requested.emit)
        hdr.addWidget(back_btn)

        self.title_lbl = self._mk_lbl("日历", 44, "sky", bold=True)
        hdr.addWidget(self.title_lbl)
        hdr.addStretch(1)

        prev_btn = QPushButton("‹ 上月")
        prev_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        prev_btn.clicked.connect(lambda: self.shift_month(-1))
        today_btn = QPushButton("回到今天")
        today_btn.setObjectName("ActionBtn")
        today_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        today_btn.clicked.connect(self.go_today)
        next_btn = QPushButton("下月 ›")
        next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        next_btn.clicked.connect(lambda: self.shift_month(1))
        for b in (prev_btn, today_btn, next_btn):
            hdr.addWidget(b)
        root.addLayout(hdr)

        # Two-column Bento body (7:3)
        body = QHBoxLayout()
        body.setSpacing(22)

        # Left: 6x7 Month Grid card
        grid_card = StyledCard("Card")
        gl = QVBoxLayout(grid_card)
        gl.setContentsMargins(22, 20, 22, 22)
        gl.setSpacing(12)

        wk_row = QHBoxLayout()
        wk_row.setSpacing(10)
        for idx, name in enumerate(("周一", "周二", "周三", "周四", "周五", "周六", "周日")):
            wk_row.addWidget(self._mk_lbl(name, 30, "amber" if idx >= 5 else "muted", bold=True, center=True), 1)
        gl.addLayout(wk_row)

        grid = QGridLayout()
        grid.setSpacing(10)
        for i in range(42):
            cell = CalendarDayCell()
            cell.clicked.connect(self.select_date)
            grid.addWidget(cell, i // 7, i % 7)
            self.cells.append(cell)
        for r in range(6):
            grid.setRowStretch(r, 1)
        for c in range(7):
            grid.setColumnStretch(c, 1)
        gl.addLayout(grid, 1)
        body.addWidget(grid_card, 7)

        # Right sidebar: Hero Date + Selected Todos + Upcoming Holidays
        side = QVBoxLayout()
        side.setSpacing(20)

        # 1. Selected date hero card
        hero_card = StyledCard("CardAlt")
        hl = QVBoxLayout(hero_card)
        hl.setContentsMargins(28, 24, 28, 24)
        hl.setSpacing(10)

        h_top = QHBoxLayout()
        self.hero_ym_lbl = self._mk_lbl("", 28, "muted", bold=True)
        self.hero_pill = QLabel()
        h_top.addWidget(self.hero_ym_lbl, 1)
        h_top.addWidget(self.hero_pill)
        hl.addLayout(h_top)

        self.hero_day_lbl = self._mk_lbl("", 116, "sky", bold=True, mono=True)
        hl.addWidget(self.hero_day_lbl)

        self.hero_week_lbl = self._mk_lbl("", 34, "text", bold=True)
        hl.addWidget(self.hero_week_lbl)

        self.hero_lunar_lbl = self._mk_lbl("", 32, "amber", bold=True)
        hl.addWidget(self.hero_lunar_lbl)

        self.hero_tag_lbl = self._mk_lbl("", 26, "green", bold=True)
        hl.addWidget(self.hero_tag_lbl)
        side.addWidget(hero_card, 4)

        # 2. Selected day todos
        todo_card = StyledCard("Card")
        tl = QVBoxLayout(todo_card)
        tl.setContentsMargins(26, 20, 26, 20)
        tl.setSpacing(10)
        tl.addWidget(self._mk_lbl("当日截止待办", 30, "text", bold=True))
        self.todo_body_lbl = self._mk_lbl("当日无截止待办", 26, "muted")
        self.todo_body_lbl.setWordWrap(True)
        tl.addWidget(self.todo_body_lbl, 1)
        side.addWidget(todo_card, 2)

        # 3. Upcoming holidays countdown
        hol_card = StyledCard("Card")
        fcl = QVBoxLayout(hol_card)
        fcl.setContentsMargins(26, 20, 26, 22)
        fcl.setSpacing(12)
        fcl.addWidget(self._mk_lbl("近期节日倒计时", 30, "text", bold=True))
        self.hol_rows = []
        for _ in range(4):
            row = QHBoxLayout()
            row.setSpacing(10)
            name_l = self._mk_lbl("", 28, "text", bold=True)
            date_l = self._mk_lbl("", 24, "muted", mono=True)
            days_l = self._mk_lbl("", 28, "sky", bold=True, mono=True)
            row.addWidget(name_l, 1)
            row.addWidget(date_l)
            row.addSpacing(8)
            row.addWidget(days_l)
            fcl.addLayout(row)
            self.hol_rows.append((name_l, date_l, days_l))
        fcl.addStretch(1)
        side.addWidget(hol_card, 4)

        body.addLayout(side, 3)
        root.addLayout(body, 1)

    def apply_theme(self, theme):
        self.theme = theme
        for cell in self.cells:
            cell.apply_theme(theme)
        self.render()

    def go_today(self):
        today = self._today()
        self.cal_year, self.cal_month, self.cal_selected = today.year, today.month, today
        self.render()

    def shift_month(self, delta: int):
        m = self.cal_month + delta
        y = self.cal_year
        if m < 1:
            m = 12
            y -= 1
        elif m > 12:
            m = 1
            y += 1
        self.cal_year, self.cal_month = y, m
        self.render()

    def select_date(self, d: date):
        self.cal_selected = d
        self.cal_year, self.cal_month = d.year, d.month
        self.render()

    def _due_map(self):
        by_due = {}
        snap = self.todos_getter() or {}
        for item in snap.get("journal_items") or []:
            if item.get("done"):
                continue
            due = item.get("due")
            if due:
                by_due.setdefault(due, []).append(item)
        return by_due

    def render(self):
        today = self._today()
        self.title_lbl.setText(f"{self.cal_year}年{self.cal_month}月")
        cal = calendar.Calendar(firstweekday=0)
        days = list(cal.itermonthdates(self.cal_year, self.cal_month))
        while len(days) < 42:
            days.append(days[-1] + timedelta(days=1))
        days = days[:42]

        by_due = self._due_map()
        for cell, d in zip(self.cells, days):
            cell.set_data(
                d,
                in_month=(d.month == self.cal_month and d.year == self.cal_year),
                is_today=(d == today),
                is_selected=(d == self.cal_selected),
                todo_count=len(by_due.get(d.isoformat()) or []),
            )

        sel = self.cal_selected
        self.hero_ym_lbl.setText(f"{sel.year}年{sel.month}月 · 第{sel.isocalendar()[1]}周")
        self.hero_day_lbl.setText(f"{sel.day:02d}")
        self.hero_week_lbl.setText(WEEKDAYS_CN[sel.weekday()])
        self.hero_lunar_lbl.setText(lunar_full_text(sel))

        info = day_holiday_info(sel)
        tags = []
        if info["lunar_holiday"]:
            tags.append(info["lunar_holiday"])
        if info["solar_holiday"] and info["solar_holiday"] != info["lunar_holiday"]:
            tags.append(info["solar_holiday"])
        if info["solar_term"]:
            tags.append(f"节气: {info['solar_term']}")
        if info["badge"] == "休":
            tags.append("法定休")
        elif info["badge"] == "班":
            tags.append("调休班")
        self.hero_tag_lbl.setText(" · ".join(tags) if tags else " ")

        diff = (sel - today).days
        if diff == 0:
            pill_txt, pill_obj = "今天", "PillOnline"
        elif diff > 0:
            pill_txt, pill_obj = f"{diff} 天后", "BadgePill"
        else:
            pill_txt, pill_obj = f"{-diff} 天前", "PillOffline"
        self.hero_pill.setText(pill_txt)
        if self.hero_pill.objectName() != pill_obj:
            self.hero_pill.setObjectName(pill_obj)
            self.hero_pill.style().unpolish(self.hero_pill)
            self.hero_pill.style().polish(self.hero_pill)

        due_items = by_due.get(sel.isoformat()) or []
        if due_items:
            lines = [f"• {item['title']}" for item in due_items[:3]]
            if len(due_items) > 3:
                lines.append(f"… 共 {len(due_items)} 项")
            self.todo_body_lbl.setText("\n".join(lines))
        else:
            self.todo_body_lbl.setText("当日无截止待办")

        hols = upcoming_holidays(today, count=4)
        for idx, (name_l, date_l, days_l) in enumerate(self.hol_rows):
            if idx < len(hols):
                h = hols[idx]
                name_l.setText(h["name"])
                date_l.setText(h["date"].strftime("%m-%d"))
                days_l.setText("今天" if h["days"] == 0 else f"{h['days']}天")
                tone = "red" if h["days"] == 0 else ("amber" if h["days"] <= 7 else "sky")
                days_l.setProperty("tone", tone)
                days_l.style().unpolish(days_l)
                days_l.style().polish(days_l)
            else:
                name_l.setText("")
                date_l.setText("")
                days_l.setText("")
