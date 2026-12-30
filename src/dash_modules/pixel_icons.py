"""Asset-free dashboard sprites. Call on the Qt GUI thread."""

from functools import lru_cache

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QIcon, QImage, QPixmap

__all__ = [
    "stardew_junimo_icon",
    "stardew_gear_icon",
    "stardew_weather_pixmap",
    "stardew_checkbox_pixmap",
    "stardew_digit_pixmap",
]

_JUNIMO = (
    "...........####.....",
    ".........##lllg#....",
    "........#llggg#.....",
    "........#gg###......",
    "........#g#.........",
    "......######........",
    "....##hhhhhh##......",
    "...#hhhhhhpppp#.....",
    "..#hhhpppppppppp#...",
    "..#hhppppppppppss#..",
    ".#hpppeppppppepps#..",
    "##ppppeppppppepps###",
    "#p#pccppppppppccs#p#",
    ".##ppppppppppppss##.",
    "...#ppppppppppss#...",
    "....#sspppppsss#....",
    ".....##########.....",
    "......#s#..#s#......",
    ".....#ss#..#ss#.....",
    ".....####..####.....",
)

_GEAR = (
    "......####......",
    ".....#HHHH#.....",
    "..##.#HBBs#.##..",
    ".#HH##HBBs##HH#.",
    ".#HBHHHHHHHBss#.",
    "..#BHHssssBBs#..",
    "###HHs####sBs###",
    "#HHHB#....#BBBs#",
    "#HBBB#....#BBss#",
    "###BBs####HBs###",
    "..#sBBHHHHBBs#..",
    ".#HBsBBBBBBsBs#.",
    ".#Bs##sBBs##ss#.",
    "..##.#sBBs#.##..",
    ".....#ssss#.....",
    "......####......",
)

_SUN = (
    ".........rr.........",
    ".........yy.........",
    "...rr....yy....rr...",
    "...ryy........yyr...",
    "....yy..rrrr..yy....",
    "......rrhhhhrr......",
    ".....rhhhhhhhhr.....",
    ".....rhhyyyyyyr.....",
    "....rhhyyyyyyyyr....",
    "ryy.rhyyyyyyyyyr.yyr",
    "ryy.rhyyyyyyyyyr.yyr",
    "....ryyyyyyyyyyr....",
    ".....ryyyyyyyyr.....",
    ".....ryyyyyyyyr.....",
    "......rryyyyrr......",
    "....yy..rrrr..yy....",
    "...ryy........yyr...",
    "...rr....yy....rr...",
    ".........yy.........",
    ".........rr.........",
)

_PEEK = (
    ".....r.....",
    ".r...y...r.",
    "..y.rrr.y..",
    "...rhhhr...",
    "..rhhyyyr..",
    "ryrhyyyyryr",
    "..ryyyyyr..",
    "...ryyyr...",
    "..y.rrr.y..",
    ".r...y...r.",
    ".....r.....",
)

_MOON = (
    ".....mmmm....",
    "...mmHHm.....",
    "..mHHHm......",
    ".mHHHcm......",
    ".mHHHcm....H.",
    "mHHHHcm...HHH",
    "mHHHHccm...H.",
    "mHHHHHccmm...",
    ".mHHHHHcccmmm",
    ".mcHHHHHHHcm.",
    "..mccHHHHcm..",
    "...mmccccm...",
    ".....mmmm....",
)

_CLOUD = (
    ".......ooooo......",
    ".....oowwwwwo.....",
    "....owwwwwwwwo....",
    "..ooowwwwwwwwooo..",
    ".owwwwwwwwwwwdwwo.",
    "owwwwwwwwwwwwdddwo",
    "owwwwwwwwwwwdddddo",
    "owddddwwwdddddddao",
    ".oadddddddddaaaao.",
    "..ooaaaaaaaaaooo..",
    "....ooooooooo.....",
)

_DROP = (
    ".u",
    "vu",
    "u.",
)

_FLAKE = (
    "..i..",
    ".iji.",
    "ijwji",
    ".iji.",
    "..i..",
)

_BOLT = (
    "..rrrrrr",
    "..rhyyr.",
    ".rhyyr..",
    ".rhyyrrr",
    "ryyyyyr.",
    "rrrryr..",
    "..ryr...",
    ".ryr....",
    ".rr.....",
)

_MIST = (
    "....mmmmmmmmmm....",
    "...mccccccccccm...",
    "..................",
    ".mmmmmmmm...mmmm..",
    "mwwwwwwwwm.mwwwwm.",
    "..................",
    "...mmmmmmmmmmmmmm.",
    "..mccccccccccccccm",
    "..................",
    ".mmmmmm..mmmmmm...",
    "mddddddmmddddddm..",
)

_PALETTE = {
    "#": "#3a1d0b", "p": "#f48fb1", "h": "#f8bbd0", "s": "#d86c91",
    "l": "#81c784", "g": "#4caf50", "e": "#000000", "c": "#ef5350",
}
_BRONZE = {
    "#": "#4a220c", "H": "#f5d7a1", "B": "#c88a4b", "s": "#945b28",
}
_SKY = {
    "r": "#d97b18", "y": "#f6c431", "h": "#ffe066",
    "o": "#4a5568", "w": "#ffffff", "d": "#dce8f5", "a": "#9db4c8",
    "m": "#998568", "H": "#fff4bf", "c": "#e9d9b4",
    "u": "#2979c6", "v": "#70caff", "i": "#41adce", "j": "#baf5ff",
}
_CLOUD_TINTS = {
    "rain": {"w": "#e0e9f2", "d": "#b6ccde", "a": "#819cb7"},
    "showers": {"w": "#f5d7a1", "d": "#cfaa70", "a": "#95754d", "o": "#614833"},
    "bolt": {"w": "#8492ad", "d": "#596887", "a": "#424e67", "o": "#303649"},
}
_WEATHER = {
    "sun": "sun", "cloud-sun": "cloud-sun", "cloud": "cloud",
    "moon": "moon", "cloud-moon": "cloud-moon",
    "rain": "rain", "cloud-rain": "rain", "cloud-sun-rain": "rain",
    "showers": "showers", "cloud-showers-heavy": "showers",
    "snow": "snow", "snowflake": "snow", "bolt": "bolt",
    "smog": "fog", "fog": "fog",
}


@lru_cache(maxsize=128)
def _pixmap(key: str, size: int) -> QPixmap:
    side = 16 if key == "gear" else 20
    image = QImage(side, side, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)

    def stamp(rows, x: int, y: int, palette=_SKY):
        # Dots leave earlier layers visible.
        colors = {symbol: QColor(hex_code) for symbol, hex_code in palette.items()}
        for dy, row in enumerate(rows):
            for dx, symbol in enumerate(row):
                if symbol != ".":
                    image.setPixelColor(x + dx, y + dy, colors[symbol])

    if key == "junimo":
        stamp(_JUNIMO, 0, 0, _PALETTE)
    elif key == "gear":
        stamp(_GEAR, 0, 0, _BRONZE)
    elif key == "sun":
        stamp(_SUN, 0, 0)
    elif key == "moon":
        stamp(_MOON, 3, 3)
    elif key == "fog":
        stamp(_MIST, 1, 4)
    else:
        if key == "cloud-sun":
            stamp(_PEEK, 0, 1)
        elif key == "cloud-moon":
            stamp(_MOON, 0, 0)
        top = {"cloud": 4, "cloud-sun": 7, "cloud-moon": 7,
               "rain": 2, "showers": 1, "snow": 2, "bolt": 0}[key]
        stamp(_CLOUD, 1, top, {**_SKY, **_CLOUD_TINTS.get(key, {})})
        if key in ("rain", "showers"):
            columns = (3, 9, 15) if key == "rain" else (2, 5, 8, 11, 14, 17)
            for index, x in enumerate(columns):
                stamp(_DROP, x, 14 + 2 * (index % 2))
        elif key == "snow":
            for x in (1, 8, 14):
                stamp(_FLAKE, x, 15 if x == 8 else 14)
        elif key == "bolt":
            stamp(_BOLT, 6, 10)

    return QPixmap.fromImage(image.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    ))


_CHECK_OFF = (
    "ooooooooo",
    "obbbbbbb.",
    "obssssss.",
    "obsffffb.",
    "obsffffb.",
    "obsffffb.",
    "obsffffb.",
    "obbbbbbb.",
    "ooooooooo",
)

_CHECK_ON = (
    "ooooooooo",
    "obbbbbbb.",
    "obGsssGd.",
    "obdGGdGb.",
    "obsdGGdb.",
    "obdGGdGb.",
    "obGfffGd.",
    "obbbbbbb.",
    "ooooooooo",
)

_CHECK_PAL = {
    "o": "#683700",
    "b": "#FA9404",
    "s": "#B86B2B",
    "f": "#F7C67A",
    "G": "#36C836",
    "d": "#1D7A1D",
    ".": "#B35000",
}


@lru_cache(maxsize=32)
def _checkbox_cached(checked: bool, size: int) -> QPixmap:
    grid = _CHECK_ON if checked else _CHECK_OFF
    image = QImage(9, 9, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            image.setPixelColor(x, y, QColor(_CHECK_PAL[ch]))
    return QPixmap.fromImage(image.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    ))


def stardew_checkbox_pixmap(checked: bool = False, size: int = 36) -> QPixmap:
    return QPixmap(_checkbox_cached(bool(checked), size))


_DIGITS = {
    "0": (
        ".######.",
        "########",
        "###..###",
        "##....##",
        "##....##",
        "##....##",
        "##....##",
        "##....##",
        "###..###",
        "########",
        ".######.",
    ),
    "1": (
        "...###..",
        "..####..",
        ".#####..",
        "###.##..",
        "....##..",
        "....##..",
        "....##..",
        "....##..",
        "....##..",
        ".######.",
        ".######.",
    ),
    "2": (
        ".######.",
        "########",
        "##...###",
        ".....###",
        "....###.",
        "...###..",
        "..###...",
        ".###....",
        "###.....",
        "########",
        "########",
    ),
    "3": (
        ".######.",
        "########",
        "##...###",
        ".....###",
        "..#####.",
        "..#####.",
        ".....###",
        ".....###",
        "##...###",
        "########",
        ".######.",
    ),
    "4": (
        "....###.",
        "...####.",
        "..#####.",
        ".###.##.",
        "###..##.",
        "##...##.",
        "########",
        "########",
        ".....##.",
        ".....##.",
        ".....##.",
    ),
    "5": (
        "########",
        "########",
        "##......",
        "##......",
        "#######.",
        "########",
        ".....###",
        ".....###",
        "##...###",
        "########",
        ".######.",
    ),
    "6": (
        "..#####.",
        ".######.",
        "###.....",
        "##......",
        "#######.",
        "########",
        "##...###",
        "##...###",
        "##...###",
        "########",
        ".######.",
    ),
    "7": (
        "########",
        "########",
        ".....###",
        "....###.",
        "....###.",
        "...###..",
        "...###..",
        "..###...",
        "..###...",
        "..###...",
        "..###...",
    ),
    "8": (
        ".######.",
        "########",
        "##...###",
        "##...###",
        ".######.",
        ".######.",
        "##...###",
        "##...###",
        "##...###",
        "########",
        ".######.",
    ),
    "9": (
        ".######.",
        "########",
        "##...###",
        "##...###",
        "##...###",
        "########",
        ".#######",
        ".....###",
        "....###.",
        ".#####..",
        ".####...",
    ),
    ":": (
        "....",
        "....",
        ".##.",
        ".##.",
        "....",
        "....",
        "....",
        ".##.",
        ".##.",
        "....",
        "....",
    ),
    "°": (
        ".###.",
        "##.##",
        "##.##",
        ".###.",
        ".....",
        ".....",
        ".....",
        ".....",
        ".....",
        ".....",
        ".....",
    ),
    "-": (
        "......",
        "......",
        "......",
        "......",
        "######",
        "######",
        "......",
        "......",
        "......",
        "......",
        "......",
    ),
    " ": (
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
    ),
    ".": (
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "##.",
        "##.",
    ),
    "C": (
        ".######.",
        "########",
        "###..###",
        "##......",
        "##......",
        "##......",
        "##......",
        "##......",
        "###..###",
        "########",
        ".######.",
    ),
}


@lru_cache(maxsize=256)
def _digit_cached(text: str, scale: int, fg: str, shadow: str) -> QPixmap:
    glyphs = [_DIGITS.get(ch, _DIGITS[" "]) for ch in text]
    if not glyphs:
        return QPixmap()
    gap = 1
    gw = sum(len(g[0]) for g in glyphs) + gap * (len(glyphs) - 1) + 1
    gh = 12
    image = QImage(gw, gh, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    fg_c = QColor(fg)
    sh_c = QColor(shadow)
    cx = 0
    for g in glyphs:
        for y, row in enumerate(g):
            for x, ch in enumerate(row):
                if ch == "#":
                    image.setPixelColor(cx + x + 1, y + 1, sh_c)
        cx += len(g[0]) + gap
    cx = 0
    for g in glyphs:
        for y, row in enumerate(g):
            for x, ch in enumerate(row):
                if ch == "#":
                    image.setPixelColor(cx + x, y, fg_c)
        cx += len(g[0]) + gap
    return QPixmap.fromImage(image.scaled(
        gw * scale, gh * scale, Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation,
    ))


def stardew_digit_pixmap(text: str, scale: int = 12, fg: str = "#3B1701", shadow: str = "#C37948") -> QPixmap:
    return QPixmap(_digit_cached(str(text), int(scale), fg, shadow))


def stardew_junimo_icon(size: int = 44) -> QIcon:
    return QIcon(_pixmap("junimo", size))


def stardew_gear_icon(size: int = 42) -> QIcon:
    return QIcon(_pixmap("gear", size))


def stardew_weather_pixmap(icon_name: str, size: int) -> QPixmap:
    name = icon_name.lower().rsplit(".", 1)[-1]
    # An implicitly shared copy keeps caller edits out of the cache.
    return QPixmap(_pixmap(_WEATHER.get(name, "cloud"), size))
