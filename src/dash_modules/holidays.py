"""Chinese lunar calendar, 24 solar terms, holidays, and countdown helpers (stdlib only)."""
import math
from datetime import date, timedelta

# Standard LUNAR_INFO bitmasks for years 2020..2035 (from canonical 1900-2049 table).
# Bit layout:
#   bits 0..3: leap month number (0 if none)
#   bits 4..15: 12 regular months (bit 15 = month 1 ... bit 4 = month 12; 1 = 30d, 0 = 29d)
#   bit 16: leap month length (1 = 30d, 0 = 29d)
LUNAR_BASE_YEAR = 2020
LUNAR_BASE_DATE = date(2020, 1, 25)  # 2020-01-25 = 庚子年 正月初一
LUNAR_INFO = [
    0x07954,  # 2020 (leap 4)
    0x06AA0,  # 2021
    0x0AD50,  # 2022
    0x05B52,  # 2023 (leap 2)
    0x04B60,  # 2024
    0x0A6E6,  # 2025 (leap 6)
    0x0A4E0,  # 2026
    0x0D260,  # 2027
    0x0EA65,  # 2028 (leap 5)
    0x0D530,  # 2029
    0x05AA0,  # 2030
    0x076A3,  # 2031 (leap 3)
    0x096D0,  # 2032
    0x04AFB,  # 2033 (leap 11)
    0x04AD0,  # 2034
    0x0A4D0,  # 2035
]

HEAVENLY_STEMS = "甲乙丙丁戊己庚辛壬癸"
EARTHLY_BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
LUNAR_MONTHS = ["正月", "二月", "三月", "四月", "五月", "六月", "七月", "八月", "九月", "十月", "冬月", "腊月"]
LUNAR_DAYS = [
    "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
]

SOLAR_TERMS = [
    "小寒", "大寒", "立春", "雨水", "惊蛰", "春分",
    "清明", "谷雨", "立夏", "小满", "芒种", "夏至",
    "小暑", "大暑", "立秋", "处暑", "白露", "秋分",
    "寒露", "霜降", "立冬", "小雪", "大雪", "冬至",
]

# 21st-century C values for the 24 solar terms formula: int(y * 0.2422 + C) - int((y - 1) / 4)
_TERM_C_21 = [
    5.4055, 20.12, 3.87, 18.73, 5.63, 20.646,
    4.81, 20.1, 5.52, 21.04, 5.678, 21.37,
    7.108, 22.83, 7.5, 23.13, 7.646, 23.042,
    8.318, 23.438, 7.438, 22.36, 7.18, 21.94,
]
_TERM_OFFSET_FIX = {
    (2026, "雨水"): -1,
}

SOLAR_HOLIDAYS = {
    (1, 1): "元旦",
    (2, 14): "情人节",
    (3, 8): "妇女节",
    (3, 12): "植树节",
    (5, 1): "劳动节",
    (5, 4): "青年节",
    (6, 1): "儿童节",
    (7, 1): "建党节",
    (8, 1): "建军节",
    (9, 10): "教师节",
    (10, 1): "国庆节",
    (12, 24): "平安夜",
    (12, 25): "圣诞节",
}

LUNAR_HOLIDAYS = {
    (1, 1): "春节",
    (1, 15): "元宵节",
    (2, 2): "龙抬头",
    (5, 5): "端午节",
    (7, 7): "七夕",
    (7, 15): "中元节",
    (8, 15): "中秋节",
    (9, 9): "重阳节",
    (12, 8): "腊八",
    (12, 23): "小年",
}

MAJOR_HOLIDAYS = {"元旦", "春节", "清明", "劳动节", "端午节", "中秋节", "国庆节"}
LISTED_HOLIDAYS = MAJOR_HOLIDAYS | {"除夕", "元宵节", "七夕", "圣诞节"}

# Statutory rest / makeup workday badges (best-effort 2026 / 2027)
STATUTORY_BADGES = {
    # 2026
    date(2026, 1, 1): "休", date(2026, 1, 2): "休", date(2026, 1, 3): "休",
    date(2026, 1, 4): "班",
    date(2026, 2, 14): "班",
    date(2026, 2, 15): "休", date(2026, 2, 16): "休", date(2026, 2, 17): "休",
    date(2026, 2, 18): "休", date(2026, 2, 19): "休", date(2026, 2, 20): "休",
    date(2026, 2, 21): "休", date(2026, 2, 22): "休", date(2026, 2, 23): "休",
    date(2026, 2, 28): "班",
    date(2026, 4, 4): "休", date(2026, 4, 5): "休", date(2026, 4, 6): "休",
    date(2026, 5, 1): "休", date(2026, 5, 2): "休", date(2026, 5, 3): "休",
    date(2026, 5, 4): "休", date(2026, 5, 5): "休",
    date(2026, 5, 9): "班",
    date(2026, 6, 19): "休", date(2026, 6, 20): "休", date(2026, 6, 21): "休",
    date(2026, 9, 25): "休", date(2026, 9, 26): "休", date(2026, 9, 27): "休",
    date(2026, 9, 20): "班",
    date(2026, 10, 1): "休", date(2026, 10, 2): "休", date(2026, 10, 3): "休",
    date(2026, 10, 4): "休", date(2026, 10, 5): "休", date(2026, 10, 6): "休",
    date(2026, 10, 7): "休",
    date(2026, 10, 10): "班",
    # 2027
    date(2027, 1, 1): "休", date(2027, 1, 2): "休", date(2027, 1, 3): "休",
    date(2027, 2, 5): "休", date(2027, 2, 6): "休", date(2027, 2, 7): "休",
    date(2027, 2, 8): "休", date(2027, 2, 9): "休", date(2027, 2, 10): "休",
    date(2027, 2, 11): "休",
    date(2027, 4, 4): "休", date(2027, 4, 5): "休",
    date(2027, 5, 1): "休", date(2027, 5, 2): "休", date(2027, 5, 3): "休",
    date(2027, 6, 9): "休",
    date(2027, 9, 15): "休",
    date(2027, 10, 1): "休", date(2027, 10, 2): "休", date(2027, 10, 3): "休",
    date(2027, 10, 4): "休", date(2027, 10, 5): "休", date(2027, 10, 6): "休",
    date(2027, 10, 7): "休",
}


def _leap_month(year: int) -> int:
    return LUNAR_INFO[year - LUNAR_BASE_YEAR] & 0xF


def _leap_days(year: int) -> int:
    if _leap_month(year):
        return 30 if (LUNAR_INFO[year - LUNAR_BASE_YEAR] & 0x10000) else 29
    return 0


def _month_days(year: int, month: int) -> int:
    return 30 if (LUNAR_INFO[year - LUNAR_BASE_YEAR] & (0x10000 >> month)) else 29


def _year_days(year: int) -> int:
    total = 348
    info = LUNAR_INFO[year - LUNAR_BASE_YEAR]
    mask = 0x8000
    while mask > 0x8:
        total += 1 if (info & mask) else 0
        mask >>= 1
    return total + _leap_days(year)


def solar_to_lunar(d: date):
    """Return (lunar_year, lunar_month, lunar_day, is_leap) or None if out of range."""
    offset = (d - LUNAR_BASE_DATE).days
    if offset < 0:
        return None
    year = LUNAR_BASE_YEAR
    while year < LUNAR_BASE_YEAR + len(LUNAR_INFO):
        days_in_year = _year_days(year)
        if offset < days_in_year:
            break
        offset -= days_in_year
        year += 1
    else:
        return None

    leap = _leap_month(year)
    is_leap = False
    leap_done = False
    month = 1
    while month <= 12:
        if leap > 0 and month == leap + 1 and not is_leap and not leap_done:
            month -= 1
            is_leap = True
            dim = _leap_days(year)
        else:
            dim = _month_days(year, month)
        if offset < dim:
            break
        offset -= dim
        if is_leap and month == leap:
            is_leap = False
            leap_done = True
        month += 1
    return (year, month, offset + 1, is_leap)


def lunar_day_text(month: int, day: int, is_leap: bool = False) -> str:
    if day == 1:
        prefix = "闰" if is_leap else ""
        return f"{prefix}{LUNAR_MONTHS[month - 1]}"
    return LUNAR_DAYS[day - 1]


def ganzhi_year(lunar_year: int) -> str:
    return HEAVENLY_STEMS[(lunar_year - 4) % 10] + EARTHLY_BRANCHES[(lunar_year - 4) % 12]


def lunar_full_text(d: date) -> str:
    lu = solar_to_lunar(d)
    if not lu:
        return ""
    ly, lm, ld, is_leap = lu
    prefix = "闰" if is_leap else ""
    return f"{ganzhi_year(ly)}年 {prefix}{LUNAR_MONTHS[lm - 1]}{LUNAR_DAYS[ld - 1]}"


def solar_term(d: date):
    """Return 24 solar term name if date d is a solar term, else None."""
    y = d.year % 100
    m = d.month
    idx1 = (m - 1) * 2
    idx2 = idx1 + 1
    for idx in (idx1, idx2):
        name = SOLAR_TERMS[idx]
        c = _TERM_C_21[idx]
        # For Jan/Feb terms (index < 4), adjust leap year subtraction using y-1
        leap_adj = math.floor((y - 1) / 4) if idx < 4 else math.floor(y / 4)
        day = math.floor(y * 0.2422 + c) - leap_adj + _TERM_OFFSET_FIX.get((d.year, name), 0)
        if d.day == day:
            return name
    return None


def _is_chuxi(d: date, lu) -> bool:
    if not lu:
        return False
    ly, lm, ld, is_leap = lu
    if is_leap or lm != 12:
        return False
    return ld == _month_days(ly, 12)


def day_holiday_info(d: date) -> dict:
    lu = solar_to_lunar(d)
    s_hol = SOLAR_HOLIDAYS.get((d.month, d.day))
    l_hol = None
    lunar_txt = ""
    if lu:
        ly, lm, ld, is_leap = lu
        lunar_txt = lunar_day_text(lm, ld, is_leap)
        if _is_chuxi(d, lu):
            l_hol = "除夕"
        elif not is_leap:
            l_hol = LUNAR_HOLIDAYS.get((lm, ld))
    term = solar_term(d)
    badge = STATUTORY_BADGES.get(d, "")

    holiday = l_hol or s_hol
    if holiday:
        subtitle = holiday
        subtitle_kind = "holiday"
    elif term:
        subtitle = term
        subtitle_kind = "term"
    else:
        subtitle = lunar_txt
        subtitle_kind = "lunar"

    return {
        "lunar": lu,
        "lunar_text": lunar_txt,
        "solar_holiday": s_hol,
        "lunar_holiday": l_hol,
        "holiday": holiday,
        "solar_term": term,
        "badge": badge,
        "subtitle": subtitle,
        "subtitle_kind": subtitle_kind,
    }


def upcoming_holidays(today: date, count: int = 4) -> list:
    found = []
    seen_names = set()
    for offset in range(0, 380):
        d = today + timedelta(days=offset)
        info = day_holiday_info(d)
        candidates = []
        if info["lunar_holiday"] in LISTED_HOLIDAYS:
            candidates.append(info["lunar_holiday"])
        if info["solar_holiday"] in LISTED_HOLIDAYS:
            candidates.append(info["solar_holiday"])
        if info["solar_term"] in LISTED_HOLIDAYS:
            candidates.append(info["solar_term"])
        for name in candidates:
            if name in seen_names:
                continue
            seen_names.add(name)
            found.append({
                "name": name,
                "date": d,
                "days": offset,
                "major": name in MAJOR_HOLIDAYS,
            })
            if len(found) >= count:
                return found
    return found


def next_major_countdown(today: date):
    """Return (holiday_name, days_away) for the nearest major holiday."""
    for offset in range(0, 380):
        d = today + timedelta(days=offset)
        info = day_holiday_info(d)
        for name in (info["lunar_holiday"], info["solar_holiday"], info["solar_term"]):
            if name in MAJOR_HOLIDAYS:
                return (name, offset)
    return ("元旦", 0)
