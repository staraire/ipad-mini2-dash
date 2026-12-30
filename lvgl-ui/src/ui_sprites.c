#include "ui_sprites.h"

#include <stdlib.h>
#include <string.h>

typedef struct { char ch; uint8_t w; const char *rows[11]; } glyph_t;

static const glyph_t GLYPHS[] = {
    {'0', 8, {".######.", "########", "###..###", "##....##", "##....##", "##....##", "##....##", "##....##", "###..###", "########", ".######."}},
    {'1', 8, {"...###..", "..####..", ".#####..", "###.##..", "....##..", "....##..", "....##..", "....##..", "....##..", ".######.", ".######."}},
    {'2', 8, {".######.", "########", "##...###", ".....###", "....###.", "...###..", "..###...", ".###....", "###.....", "########", "########"}},
    {'3', 8, {".######.", "########", "##...###", ".....###", "..#####.", "..#####.", ".....###", ".....###", "##...###", "########", ".######."}},
    {'4', 8, {"....###.", "...####.", "..#####.", ".###.##.", "###..##.", "##...##.", "########", "########", ".....##.", ".....##.", ".....##."}},
    {'5', 8, {"########", "########", "##......", "##......", "#######.", "########", ".....###", ".....###", "##...###", "########", ".######."}},
    {'6', 8, {"..#####.", ".######.", "###.....", "##......", "#######.", "########", "##...###", "##...###", "##...###", "########", ".######."}},
    {'7', 8, {"########", "########", ".....###", "....###.", "....###.", "...###..", "...###..", "..###...", "..###...", "..###...", "..###..."}},
    {'8', 8, {".######.", "########", "##...###", "##...###", ".######.", ".######.", "##...###", "##...###", "##...###", "########", ".######."}},
    {'9', 8, {".######.", "########", "##...###", "##...###", "##...###", "########", ".#######", ".....###", "....###.", ".#####..", ".####..."}},
    {':', 4, {"....", "....", ".##.", ".##.", "....", "....", "....", ".##.", ".##.", "....", "...."}},
    {'d', 5, {".###.", "##.##", "##.##", ".###.", ".....", ".....", ".....", ".....", ".....", ".....", "....."}},
    {'-', 6, {"......", "......", "......", "......", "######", "######", "......", "......", "......", "......", "......"}},
    {' ', 3, {"...", "...", "...", "...", "...", "...", "...", "...", "...", "...", "..."}},
};

static const glyph_t *find_glyph(char c) {
    for (size_t i = 0; i < sizeof(GLYPHS) / sizeof(GLYPHS[0]); i++)
        if (GLYPHS[i].ch == c) return &GLYPHS[i];
    return &GLYPHS[sizeof(GLYPHS) / sizeof(GLYPHS[0]) - 1];
}

typedef struct {
    lv_image_dsc_t dsc;
    uint32_t *buf;
    int max_w, h, scale;
    char last[24];
    uint32_t last_fg;
} pix_slot_t;

/* 0=clock HH:MM, 1=clock SS, 2=home temp, 3=overlay temp */
static pix_slot_t g_slots[4];

static void init_slot(pix_slot_t *pt, int max_cols, int scale) {
    pt->scale = scale;
    pt->max_w = max_cols * scale;
    pt->h = 12 * scale;
    pt->buf = (uint32_t *)calloc((size_t)pt->max_w * pt->h, sizeof(uint32_t));
    memset(&pt->dsc, 0, sizeof(pt->dsc));
    pt->dsc.header.cf = LV_COLOR_FORMAT_ARGB8888;
    pt->dsc.header.w = pt->max_w;
    pt->dsc.header.h = pt->h;
    pt->dsc.header.stride = pt->max_w * 4;
    pt->dsc.data = (const uint8_t *)pt->buf;
    pt->dsc.data_size = (uint32_t)((size_t)pt->max_w * pt->h * 4);
}

static void fill_cell(pix_slot_t *pt, int gx, int gy, uint32_t argb) {
    int s = pt->scale, px = gx * s, py = gy * s;
    for (int dy = 0; dy < s && py + dy < pt->h; dy++)
        for (int dx = 0; dx < s && px + dx < pt->max_w; dx++)
            pt->buf[(py + dy) * pt->max_w + (px + dx)] = argb;
}

void ui_pix_digits_set(lv_obj_t *img, int slot, const char *txt, uint32_t fg, uint32_t colon_fg, uint32_t sh) {
    if (slot < 0 || slot >= 4 || !img) return;
    pix_slot_t *pt = &g_slots[slot];
    if (strcmp(pt->last, txt) == 0 && pt->last_fg == fg) return;
    strncpy(pt->last, txt, sizeof(pt->last) - 1);
    pt->last_fg = fg;
    memset(pt->buf, 0, (size_t)pt->max_w * pt->h * 4);
    int cx = 0;
    for (const char *p = txt; *p; p++) {
        const glyph_t *g = find_glyph(*p);
        for (int y = 0; y < 11; y++)
            for (int x = 0; x < g->w; x++)
                if (g->rows[y][x] == '#') fill_cell(pt, cx + x + 1, y + 1, 0xFF000000u | sh);
        cx += g->w + 1;
    }
    cx = 0;
    for (const char *p = txt; *p; p++) {
        const glyph_t *g = find_glyph(*p);
        uint32_t col = (*p == ':') ? (0xFF000000u | colon_fg) : (0xFF000000u | fg);
        for (int y = 0; y < 11; y++)
            for (int x = 0; x < g->w; x++)
                if (g->rows[y][x] == '#') fill_cell(pt, cx + x, y, col);
        cx += g->w + 1;
    }
    lv_image_set_src(img, &pt->dsc);
    lv_obj_invalidate(img);
}

static uint32_t pal_color(char ch) {
    switch (ch) {
        case '#': return 0xFF3A1D0Bu; case 'p': return 0xFFF48FB1u; case 'h': return 0xFFF8BBD0u;
        case 's': return 0xFFD86C91u; case 'l': return 0xFF81C784u; case 'g': return 0xFF4CAF50u;
        case 'e': return 0xFF000000u; case 'c': return 0xFFEF5350u;
        case 'B': return 0xFFC88A4Bu; case 'H': return 0xFFF5D7A1u; case 'S': return 0xFF945B28u;
        case 'o': return 0xFF4A5568u; case 'w': return 0xFFFFFFFFu; case 'd': return 0xFFDCE8F5u;
        case 'a': return 0xFF9DB4C8u; case 'r': return 0xFFD97B18u; case 'y': return 0xFFF6C431u;
        case 'Y': return 0xFFFFE066u; case 'u': return 0xFF2979C6u; case 'i': return 0xFF41ADCEu;
        default: return 0;
    }
}

static void build_sprite(lv_image_dsc_t *dsc, uint32_t *buf, const char **rows, int gw, int gh, int sc) {
    int w = gw * sc, h = gh * sc;
    memset(buf, 0, (size_t)w * h * 4);
    for (int y = 0; y < gh; y++)
        for (int x = 0; x < gw; x++) {
            uint32_t col = pal_color(rows[y][x]);
            if (!col) continue;
            for (int dy = 0; dy < sc; dy++)
                for (int dx = 0; dx < sc; dx++)
                    buf[(y * sc + dy) * w + (x * sc + dx)] = col;
        }
    memset(dsc, 0, sizeof(*dsc));
    dsc->header.cf = LV_COLOR_FORMAT_ARGB8888;
    dsc->header.w = w; dsc->header.h = h; dsc->header.stride = w * 4;
    dsc->data = (const uint8_t *)buf;
    dsc->data_size = (uint32_t)((size_t)w * h * 4);
}

static const char *JUNIMO_ROWS[16] = {
    ".........####...",
    ".......##llg#...",
    "......#llgg#....",
    "......#g###.....",
    "....######......",
    "..##hhhhhh##....",
    ".#hhhhhppppp#...",
    ".#hppppppppps#..",
    ".#hppeppppeps#..",
    "#p#pccpppppccs#.",
    ".##pppppppppss#.",
    "..#sspppppsss#..",
    "...##########...",
    "....#s#..#s#....",
    "...#ss#..#ss#...",
    "...####..####...",
};
static const char *GEAR_ROWS[12] = {
    "....####....",
    ".##.#HH#.##.",
    "#H##HBBs##H#",
    "#HBHHHHHBBs#",
    "##HBs##sBB##",
    "#HBB#..#BBs#",
    "#HBB#..#BBs#",
    "##sBs##HBH##",
    "#sBBHHHHBBs#",
    "#S##sBBs##S#",
    ".##.#SS#.##.",
    "....####....",
};
static const char *CLOUD_ROWS[11] = {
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
};
static const char *SUN_ROWS[12] = {
    ".....yy.....",
    ".r...rr...r.",
    "..y.rYYr.y..",
    "...rYYYYr...",
    "..rYYyyyyy..",
    "ryryyyyyyyyr",
    "ryryyyyyyyyr",
    "..ryyyyyyy..",
    "...ryyyyr...",
    "..y.rrrr.y..",
    ".r...yy...r.",
    ".....rr.....",
};
static const char *RAIN_ROWS[12] = {
    ".....ooooo.....",
    "...oowwwwwo....",
    ".ooowwwwwwooo..",
    "owwwwwwwwwdddwo",
    "owdddddddddddao",
    ".ooaaaaaaaaaoo.",
    "...ooooooooo...",
    "...u...u...u...",
    "..u...u...u....",
    ".....u...u...u.",
    "....u...u...u..",
    "...............",
};
static const char *SNOW_ROWS[12] = {
    ".....ooooo.....",
    "...oowwwwwo....",
    ".ooowwwwwwooo..",
    "owwwwwwwwwdddwo",
    "owdddddddddddao",
    ".ooaaaaaaaaaoo.",
    "...ooooooooo...",
    "..i...i...i....",
    ".iwi.iwi.iwi...",
    "..i...i...i....",
    "...............",
    "...............",
};

static lv_image_dsc_t g_junimo_d, g_gear_d, g_cloud_lg_d, g_cloud_sm_d, g_sun_lg_d, g_sun_sm_d, g_rain_lg_d, g_rain_sm_d, g_snow_lg_d, g_snow_sm_d;
static uint32_t g_junimo[32 * 32], g_gear[24 * 24];
static uint32_t g_cloud_lg[54 * 33], g_cloud_sm[36 * 22];
static uint32_t g_sun_lg[36 * 36], g_sun_sm[24 * 24];
static uint32_t g_rain_lg[45 * 36], g_rain_sm[30 * 24];
static uint32_t g_snow_lg[45 * 36], g_snow_sm[30 * 24];

void ui_sprites_init(void) {
    init_slot(&g_slots[0], 44, 7);
    init_slot(&g_slots[1], 20, 4);
    init_slot(&g_slots[2], 28, 6);
    init_slot(&g_slots[3], 28, 5);
    build_sprite(&g_junimo_d, g_junimo, JUNIMO_ROWS, 16, 16, 2);
    build_sprite(&g_gear_d, g_gear, GEAR_ROWS, 12, 12, 2);
    build_sprite(&g_cloud_lg_d, g_cloud_lg, CLOUD_ROWS, 18, 11, 3);
    build_sprite(&g_cloud_sm_d, g_cloud_sm, CLOUD_ROWS, 18, 11, 2);
    build_sprite(&g_sun_lg_d, g_sun_lg, SUN_ROWS, 12, 12, 3);
    build_sprite(&g_sun_sm_d, g_sun_sm, SUN_ROWS, 12, 12, 2);
    build_sprite(&g_rain_lg_d, g_rain_lg, RAIN_ROWS, 15, 12, 3);
    build_sprite(&g_rain_sm_d, g_rain_sm, RAIN_ROWS, 15, 12, 2);
    build_sprite(&g_snow_lg_d, g_snow_lg, SNOW_ROWS, 15, 12, 3);
    build_sprite(&g_snow_sm_d, g_snow_sm, SNOW_ROWS, 15, 12, 2);
}

const lv_image_dsc_t *ui_weather_icon(const char *name, int large) {
    if (!name) return large ? &g_cloud_lg_d : &g_cloud_sm_d;
    if (strstr(name, "sun") && !strstr(name, "cloud")) return large ? &g_sun_lg_d : &g_sun_sm_d;
    if (strstr(name, "rain") || strstr(name, "shower") || strstr(name, "bolt")) return large ? &g_rain_lg_d : &g_rain_sm_d;
    if (strstr(name, "snow")) return large ? &g_snow_lg_d : &g_snow_sm_d;
    return large ? &g_cloud_lg_d : &g_cloud_sm_d;
}

const lv_image_dsc_t *ui_junimo_icon(void) { return &g_junimo_d; }
const lv_image_dsc_t *ui_gear_icon(void) { return &g_gear_d; }
