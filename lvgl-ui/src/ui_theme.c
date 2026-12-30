#include "ui_theme.h"
#include "ui_sprites.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define WQY_FONT_PATH "A:/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc"

ui_theme_t g_theme = {
    .kind = UI_STYLE_STARDEW,
    .name = "stardew",
    .bg = 0x2B160B, .card = 0xFFD686, .inner = 0xF7C67A, .border = 0x683700, .track = 0xB86B2B,
    .text = 0x3B1701, .muted = 0x683700, .dim = 0x89512B,
    .sky = 0xB83818, .purple = 0x823904, .green = 0x1D7A1D, .amber = 0x984408, .red = 0xB83818,
};

lv_font_t *g_f14, *g_f16, *g_f18, *g_f22, *g_f26;

static lv_style_t st_text, st_muted, st_dim, st_sky, st_green, st_amber, st_purple, st_red;
static lv_style_t st_on_accent, st_overlay_title, st_overlay_bg, st_drawer_bg, st_rule, st_bar_main;
static lv_style_t st_checkbox, st_slider_main, st_slider_ind, st_slider_knob;
static lv_style_t st_chart, st_chart_grid, st_chart_items;
static lv_style_t st_pill[UI_ROLE_HOLIDAY + 1], st_bar_fill[UI_COLOR_OVERLAY_TITLE + 1], st_token_key[4];
static lv_style_t st_button_text[UI_BTN_ACTION + 1];

static lv_style_t *const text_styles[] = {
    &st_text, &st_muted, &st_dim, &st_sky, &st_green, &st_amber, &st_purple, &st_red,
    &st_on_accent, &st_overlay_title,
};

static const ui_color_role_t token_roles[] = { UI_COLOR_SKY, UI_COLOR_PURPLE, UI_COLOR_GREEN, UI_COLOR_AMBER };

static bool stardew(void) { return g_theme.kind == UI_STYLE_STARDEW; }

static int radius(int bento) {
    return stardew() ? 0 : (g_theme.kind == UI_STYLE_UEG ? 2 : bento);
}

uint32_t ui_theme_tint(uint32_t surface, uint32_t accent, lv_opa_t amount) {
    return lv_color_to_u32(lv_color_mix(lv_color_hex(accent), lv_color_hex(surface), amount)) & 0xFFFFFFu;
}

static uint32_t color_for(ui_color_role_t role) {
    switch (role) {
        case UI_COLOR_MUTED: return g_theme.muted;
        case UI_COLOR_DIM: return g_theme.dim;
        case UI_COLOR_SKY: return g_theme.sky;
        case UI_COLOR_GREEN: return g_theme.green;
        case UI_COLOR_AMBER: return g_theme.amber;
        case UI_COLOR_PURPLE: return g_theme.purple;
        case UI_COLOR_RED: return g_theme.red;
        case UI_COLOR_ON_ACCENT:
            return stardew() ? 0xFFF8E7 : g_theme.bg;
        case UI_COLOR_OVERLAY_TITLE: return stardew() ? 0xFFE7A8 : g_theme.text;
        default: return g_theme.text;
    }
}

static uint32_t bar_fill(ui_color_role_t role) {
    if (stardew()) {
        switch (role) {
            case UI_COLOR_GREEN: return 0x36A836;
            case UI_COLOR_AMBER: return 0xF4A807;
            case UI_COLOR_RED: return 0xC94A38;
            default: break;
        }
    }
    return color_for(role);
}

static uint32_t token_color(unsigned index) {
    static const uint32_t parchment[] = { 0x397BB5, 0x9252A5, 0x36A836, 0xDB7B03 };
    return stardew() ? parchment[index] : color_for(token_roles[index]);
}

static void surface(lv_style_t *style, uint32_t bg, uint32_t bd, int width, int rad) {
    lv_style_set_bg_color(style, lv_color_hex(bg));
    lv_style_set_bg_opa(style, LV_OPA_COVER);
    lv_style_set_border_color(style, lv_color_hex(bd));
    lv_style_set_border_width(style, width);
    lv_style_set_radius(style, rad);
}

static void update_styles(void) {
    static bool inited;
    const bool sd = stardew();

    if (!inited) {
        lv_style_t *const surfaces[] = {
            &st_overlay_bg, &st_drawer_bg, &st_rule, &st_bar_main, &st_checkbox,
            &st_slider_main, &st_slider_ind, &st_slider_knob, &st_chart, &st_chart_grid, &st_chart_items,
        };
        for (unsigned i = 0; i < sizeof(surfaces) / sizeof(surfaces[0]); i++) lv_style_init(surfaces[i]);
        for (unsigned i = 0; i <= UI_COLOR_OVERLAY_TITLE; i++) {
            lv_style_init(text_styles[i]);
            lv_style_init(&st_bar_fill[i]);
        }
        for (unsigned i = 0; i <= UI_ROLE_HOLIDAY; i++) lv_style_init(&st_pill[i]);
        for (unsigned i = 0; i <= UI_BTN_ACTION; i++) lv_style_init(&st_button_text[i]);
        for (unsigned i = 0; i < 4; i++) lv_style_init(&st_token_key[i]);
        inited = true;
    }

    for (unsigned i = 0; i <= UI_COLOR_OVERLAY_TITLE; i++) {
        lv_style_set_text_color(text_styles[i], lv_color_hex(color_for(i)));
        surface(&st_bar_fill[i], bar_fill(i), g_theme.border, 0, radius(LV_RADIUS_CIRCLE));
    }
    surface(&st_overlay_bg, g_theme.bg, g_theme.border, 0, 0);
    surface(&st_drawer_bg, sd ? 0xD89852 : g_theme.bg, g_theme.border, sd ? 4 : 1, 0);
    lv_style_set_border_side(&st_drawer_bg, LV_BORDER_SIDE_LEFT);
    surface(&st_rule, sd ? g_theme.purple : g_theme.border, 0xD48E48, sd ? 2 : 0, 0);
    lv_style_set_border_side(&st_rule, LV_BORDER_SIDE_BOTTOM);
    lv_style_set_height(&st_rule, sd ? 4 : 1);
    surface(&st_bar_main, sd ? 0xD49650 : g_theme.track, g_theme.border, sd ? 2 : 0, radius(LV_RADIUS_CIRCLE));
    lv_style_set_pad_all(&st_bar_main, sd ? 2 : 0);
    surface(&st_checkbox, g_theme.inner, g_theme.border, sd ? 2 : 1, radius(4));
    lv_style_set_outline_color(&st_checkbox, lv_color_hex(sd ? 0xFA9404 : g_theme.track));
    lv_style_set_outline_width(&st_checkbox, sd ? 1 : 0);
    lv_style_set_outline_pad(&st_checkbox, -2);

    uint32_t slider_accent = sd ? 0xDB7B03 : g_theme.sky;
    surface(&st_slider_main, sd ? 0xD4A060 : g_theme.track, g_theme.border, sd ? 2 : 0, radius(LV_RADIUS_CIRCLE));
    surface(&st_slider_ind, slider_accent, g_theme.border, 0, radius(LV_RADIUS_CIRCLE));
    surface(&st_slider_knob, sd ? slider_accent : g_theme.card, sd ? g_theme.border : slider_accent,
            2, radius(LV_RADIUS_CIRCLE));
    lv_style_set_pad_all(&st_slider_knob, 3);
    surface(&st_chart, g_theme.inner, g_theme.border, sd ? 2 : 1, radius(9));
    lv_style_set_pad_all(&st_chart, 5);
    lv_style_set_pad_column(&st_chart, 5);
    lv_style_set_line_color(&st_chart_grid, lv_color_hex(g_theme.track));
    lv_style_set_line_width(&st_chart_grid, 1);
    lv_style_set_radius(&st_chart_items, radius(3));

    static const ui_color_role_t pill_roles[] = {
        UI_COLOR_GREEN, UI_COLOR_MUTED, UI_COLOR_AMBER, UI_COLOR_PURPLE,
        UI_COLOR_SKY, UI_COLOR_SKY, UI_COLOR_RED,
    };
    static const uint32_t pill_parchment[] = {
        0x36A836, 0xB88652, 0xF4A807, 0xF7C67A, 0xDB7B03, 0xF7C67A, 0xFFE7A8,
    };
    for (unsigned i = 0; i <= UI_ROLE_HOLIDAY; i++) {
        uint32_t accent = color_for(pill_roles[i]);
        uint32_t bg = sd ? pill_parchment[i] : ui_theme_tint(g_theme.card, accent, 33);
        uint32_t bd = sd && i == UI_ROLE_ONLINE ? 0x1D5E1D : g_theme.border;
        uint32_t fg = accent;
        if (sd) fg = i == UI_ROLE_ONLINE ? color_for(UI_COLOR_ON_ACCENT) :
                     i == UI_ROLE_HOLIDAY ? g_theme.red : g_theme.text;
        int border = sd ? 2 : (g_theme.kind == UI_STYLE_UEG ? 1 : 0);
        surface(&st_pill[i], bg, bd, border, radius(12));
        lv_style_set_text_color(&st_pill[i], lv_color_hex(fg));
        lv_style_set_pad_hor(&st_pill[i], 8);
        lv_style_set_pad_ver(&st_pill[i], 3);
    }

    for (unsigned i = 0; i < 4; i++) surface(&st_token_key[i], token_color(i), g_theme.border, 0, radius(2));
    for (unsigned i = 0; i <= UI_BTN_ACTION; i++) {
        uint32_t fg = g_theme.text;
        if (!sd && i == UI_BTN_TAB_ON) fg = g_theme.purple;
        if (!sd && i == UI_BTN_ACTION) fg = g_theme.sky;
        lv_style_set_text_color(&st_button_text[i], lv_color_hex(fg));
    }
}

void ui_theme_init_fonts(void) {
    g_f14 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 14);
    g_f16 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 16);
    g_f18 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 18);
    g_f22 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 22);
    g_f26 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 26);
    /* The deployed font is preferred. Keep the UI usable if it is unavailable. */
    if (!g_f14) g_f14 = (lv_font_t *)LV_FONT_DEFAULT;
    if (!g_f16) g_f16 = g_f14;
    if (!g_f18) g_f18 = g_f14;
    if (!g_f22) g_f22 = g_f14;
    if (!g_f26) g_f26 = g_f14;
    update_styles();
}

void ui_theme_load(const dash_state_t *st) {
    static bool loaded;
    if (!st->theme_name[0]) return;

    ui_style_kind_t kind = UI_STYLE_BENTO;
    if (strcmp(st->theme_style, "stardew") == 0) kind = UI_STYLE_STARDEW;
    else if (strcmp(st->theme_style, "ueg") == 0) kind = UI_STYLE_UEG;

    /* The current theme is also the previous palette for change detection. */
    bool changed = !loaded || g_theme.kind != kind || strcmp(g_theme.name, st->theme_name) != 0 ||
        g_theme.bg != st->bg || g_theme.card != st->card || g_theme.inner != st->inner ||
        g_theme.border != st->border || g_theme.track != st->track ||
        g_theme.text != st->text || g_theme.muted != st->muted || g_theme.dim != st->dim ||
        g_theme.sky != st->sky || g_theme.purple != st->purple || g_theme.green != st->green ||
        g_theme.amber != st->amber || g_theme.red != st->red;
    snprintf(g_theme.wallpaper, sizeof(g_theme.wallpaper), "%s", st->wallpaper);
    if (!changed) return;

    loaded = true;
    g_theme.kind = kind;
    snprintf(g_theme.name, sizeof(g_theme.name), "%s", st->theme_name);
    g_theme.bg = st->bg; g_theme.card = st->card; g_theme.inner = st->inner;
    g_theme.border = st->border; g_theme.track = st->track;
    g_theme.text = st->text; g_theme.muted = st->muted; g_theme.dim = st->dim;
    g_theme.sky = st->sky; g_theme.purple = st->purple; g_theme.green = st->green;
    g_theme.amber = st->amber; g_theme.red = st->red;
    update_styles();
    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_style_bg_color(scr, lv_color_hex(g_theme.bg), LV_PART_MAIN);
    lv_obj_report_style_change(NULL);
    lv_obj_invalidate(scr);
}

void ui_theme_digits_set(lv_obj_t *img, int slot, const char *txt, ui_color_role_t fg) {
    static uint32_t accents[4], shadows[4];
    if (slot < 0 || slot >= 4) return;
    uint32_t accent = g_theme.sky;
    uint32_t shadow = stardew() ? 0xC37948 : g_theme.border;

    /* The sprite cache keys on text and foreground. Clear it on accent-only changes. */
    if (accents[slot] != accent || shadows[slot] != shadow) {
        ui_pix_digits_set(img, slot, "", color_for(fg), accent, shadow);
        accents[slot] = accent;
        shadows[slot] = shadow;
    }
    ui_pix_digits_set(img, slot, txt, color_for(fg), accent, shadow);
}

static void draw_box(lv_layer_t *layer, lv_area_t area, uint32_t bg, uint32_t bd, int width, int rad) {
    if (area.x1 > area.x2 || area.y1 > area.y2) return;
    lv_draw_rect_dsc_t dsc;
    lv_draw_rect_dsc_init(&dsc);
    dsc.bg_color = lv_color_hex(bg);
    dsc.border_color = lv_color_hex(bd);
    dsc.border_width = width;
    dsc.radius = rad;
    lv_draw_rect(layer, &dsc, &area);
}

static void fill(lv_layer_t *layer, int x, int y, int w, int h, uint32_t color) {
    draw_box(layer, (lv_area_t){x, y, x + w - 1, y + h - 1}, color, 0, 0, 0);
}

static lv_area_t inset(lv_area_t a, int pad) {
    return (lv_area_t){a.x1 + pad, a.y1 + pad, a.x2 - pad, a.y2 - pad};
}

static void stepped_box(lv_layer_t *layer, lv_area_t a, int cut, uint32_t col) {
    int w = lv_area_get_width(&a), h = lv_area_get_height(&a);
    fill(layer, a.x1 + cut, a.y1, w - 2 * cut, h, col);
    fill(layer, a.x1, a.y1 + cut, w, h - 2 * cut, col);
    for (int off = 2; off < cut; off += 2) {
        int side = cut - off;
        fill(layer, a.x1 + side, a.y1 + off, w - 2 * side, 2, col);
        fill(layer, a.x1 + side, a.y2 - off - 1, w - 2 * side, 2, col);
    }
}

#define PANEL_CACHE_SLOTS 12
#define PANEL_CACHE_MAX_PIXELS 360000

typedef struct {
    int w, h, thick;
    uint32_t border_col;
    uint32_t lru_tick;
    uint32_t *pixels;
    lv_image_dsc_t dsc;
} panel_skin_t;

static panel_skin_t g_panel_cache[PANEL_CACHE_SLOTS];
static uint32_t g_panel_lru = 0;

static void pix_fill(uint32_t *buf, int stride, int x, int y, int w, int h, uint32_t argb) {
    if (w <= 0 || h <= 0) return;
    int x0 = x < 0 ? 0 : x;
    int y0 = y < 0 ? 0 : y;
    int x1 = x + w;
    int y1 = y + h;
    for (int row = y0; row < y1; row++) {
        uint32_t *p = buf + row * stride;
        for (int col = x0; col < x1; col++) p[col] = argb;
    }
}

static void pix_stepped(uint32_t *buf, int stride, int x1, int y1, int x2, int y2, int cut, uint32_t rgb) {
    int w = x2 - x1 + 1, h = y2 - y1 + 1;
    uint32_t argb = 0xFF000000u | (rgb & 0x00FFFFFFu);
    pix_fill(buf, stride, x1 + cut, y1, w - 2 * cut, h, argb);
    pix_fill(buf, stride, x1, y1 + cut, w, h - 2 * cut, argb);
    for (int off = 2; off < cut; off += 2) {
        int side = cut - off;
        pix_fill(buf, stride, x1 + side, y1 + off, w - 2 * side, 2, argb);
        pix_fill(buf, stride, x1 + side, y2 - off - 1, w - 2 * side, 2, argb);
    }
}

static uint32_t lerp_rgb(uint32_t c0, uint32_t c1, int num, int den) {
    if (den <= 0) return 0xFF000000u | (c0 & 0x00FFFFFFu);
    uint32_t r0 = (c0 >> 16) & 0xFF, g0 = (c0 >> 8) & 0xFF, b0 = c0 & 0xFF;
    uint32_t r1 = (c1 >> 16) & 0xFF, g1 = (c1 >> 8) & 0xFF, b1 = c1 & 0xFF;
    uint32_t r = (uint32_t)(r0 + ((int)r1 - (int)r0) * num / den);
    uint32_t g = (uint32_t)(g0 + ((int)g1 - (int)g0) * num / den);
    uint32_t b = (uint32_t)(b0 + ((int)b1 - (int)b0) * num / den);
    return 0xFF000000u | (r << 16) | (g << 8) | b;
}

static const lv_image_dsc_t *panel_skin_get(int w, int h, int thick, uint32_t border_col) {
    if (w <= 24 || h <= 24 || (int64_t)w * (int64_t)h > PANEL_CACHE_MAX_PIXELS) return NULL;
    g_panel_lru++;
    int victim = 0;
    uint32_t oldest = g_panel_cache[0].lru_tick;
    for (int i = 0; i < PANEL_CACHE_SLOTS; i++) {
        panel_skin_t *s = &g_panel_cache[i];
        if (s->pixels && s->w == w && s->h == h && s->thick == thick && s->border_col == border_col) {
            s->lru_tick = g_panel_lru;
            return &s->dsc;
        }
        if (!s->pixels) {
            victim = i;
            oldest = 0;
        } else if (oldest != 0 && s->lru_tick < oldest) {
            oldest = s->lru_tick;
            victim = i;
        }
    }

    panel_skin_t *s = &g_panel_cache[victim];
    uint32_t *px = (uint32_t *)calloc((size_t)w * (size_t)h, sizeof(uint32_t));
    if (!px) return NULL;

    int x2 = w - 1, y2 = h - 1;
    pix_stepped(px, w, 0, 0, x2, y2, thick ? 6 : 4, border_col);
    pix_stepped(px, w, 2, 2, x2 - 2, y2 - 2, thick ? 4 : 2, 0xFA9404);
    int i3 = thick ? 6 : 4;
    pix_stepped(px, w, i3, i3, x2 - i3, y2 - i3, 2, 0xB35000);
    int i4 = thick ? 10 : 6;
    pix_fill(px, w, i4, i4, w - 2 * i4, h - 2 * i4, 0xFFDC9C6Cu);

    int in = thick ? 12 : 8;
    int ih = h - 2 * in;
    int iw = w - 2 * in;
    int mid = ih / 2;
    for (int row = 0; row < ih; row++) {
        uint32_t col;
        if (row < mid) {
            col = lerp_rgb(0xFFD47E, 0xF8C479, row, mid > 1 ? mid - 1 : 1);
        } else {
            int rem = ih - mid;
            col = lerp_rgb(0xF8C479, 0xEEAB5E, row - mid, rem > 1 ? rem - 1 : 1);
        }
        uint32_t *dst = px + (in + row) * w + in;
        for (int c = 0; c < iw; c++) dst[c] = col;
    }

    free(s->pixels);
    s->w = w;
    s->h = h;
    s->thick = thick;
    s->border_col = border_col;
    s->lru_tick = g_panel_lru;
    s->pixels = px;
    memset(&s->dsc, 0, sizeof(s->dsc));
    s->dsc.header.magic = LV_IMAGE_HEADER_MAGIC;
    s->dsc.header.cf = LV_COLOR_FORMAT_ARGB8888;
    s->dsc.header.w = (uint32_t)w;
    s->dsc.header.h = (uint32_t)h;
    s->dsc.header.stride = (uint32_t)(w * 4);
    s->dsc.data_size = (uint32_t)(w * h * 4);
    s->dsc.data = (const uint8_t *)px;
    return &s->dsc;
}

static void draw_panel_cb(lv_event_t *e) {
    lv_obj_t *obj = lv_event_get_current_target(e);
    lv_layer_t *layer = lv_event_get_layer(e);
    bool thick = (intptr_t)lv_event_get_user_data(e) != 0;
    lv_area_t a;
    lv_obj_get_coords(obj, &a);

    if (stardew()) {
        int w = lv_area_get_width(&a), h = lv_area_get_height(&a);
        const lv_image_dsc_t *skin = panel_skin_get(w, h, thick ? 1 : 0, g_theme.border);
        if (skin) {
            lv_draw_image_dsc_t id;
            lv_draw_image_dsc_init(&id);
            id.src = skin;
            lv_draw_image(layer, &id, &a);
            return;
        }
        stepped_box(layer, a, thick ? 6 : 4, g_theme.border);
        stepped_box(layer, inset(a, 2), thick ? 4 : 2, 0xFA9404);
        stepped_box(layer, inset(a, thick ? 6 : 4), 2, 0xB35000);
        draw_box(layer, inset(a, thick ? 10 : 6), 0xDC9C6C, 0, 0, 0);
        lv_area_t inner = inset(a, thick ? 12 : 8);
        lv_draw_rect_dsc_t dsc;
        lv_draw_rect_dsc_init(&dsc);
        dsc.bg_grad.dir = LV_GRAD_DIR_VER;
        dsc.bg_grad.stops_count = 2;
        dsc.bg_grad.stops[0] = (lv_grad_stop_t){.color = lv_color_hex(0xFFD47E), .opa = LV_OPA_COVER, .frac = 0};
        dsc.bg_grad.stops[1] = (lv_grad_stop_t){.color = lv_color_hex(0xF8C479), .opa = LV_OPA_COVER, .frac = 255};
        int mid = inner.y1 + lv_area_get_height(&inner) / 2;
        lv_area_t upper = {inner.x1, inner.y1, inner.x2, mid - 1};
        lv_draw_rect(layer, &dsc, &upper);
        dsc.bg_grad.stops[0].color = dsc.bg_grad.stops[1].color;
        dsc.bg_grad.stops[1].color = lv_color_hex(0xEEAB5E);
        inner.y1 = mid;
        lv_draw_rect(layer, &dsc, &inner);
    } else {
        lv_draw_rect_dsc_t dsc;
        lv_draw_rect_dsc_init(&dsc);
        dsc.radius = radius(12);
        dsc.bg_color = lv_color_hex(g_theme.card);
        dsc.bg_opa = g_theme.kind == UI_STYLE_UEG ? 225 : LV_OPA_COVER;
        dsc.border_color = lv_color_hex(g_theme.border);
        dsc.border_width = 1;
        lv_draw_rect(layer, &dsc, &a);
        if (g_theme.kind == UI_STYLE_UEG) fill(layer, a.x1 + 2, a.y1, 35, 3, g_theme.sky);
    }
}

static void transparent_surface(lv_obj_t *obj) {
    lv_obj_set_style_bg_opa(obj, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_border_width(obj, 0, LV_PART_MAIN);
    lv_obj_set_style_outline_width(obj, 0, LV_PART_MAIN);
    lv_obj_set_style_shadow_width(obj, 0, LV_PART_MAIN);
    lv_obj_set_style_radius(obj, 0, LV_PART_MAIN);
}

lv_obj_t *ui_panel_create(lv_obj_t *parent, int thick) {
    lv_obj_t *o = lv_obj_create(parent);
    transparent_surface(o);
    lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_event_cb(o, draw_panel_cb, LV_EVENT_DRAW_MAIN_BEGIN, (void *)(intptr_t)thick);
    return o;
}

/* The first two and last two edges have separate colors on the pixel grid. */
static void bevel(lv_layer_t *layer, lv_area_t a, uint32_t bg, uint32_t top, uint32_t bottom) {
    int w = lv_area_get_width(&a), h = lv_area_get_height(&a);
    if (w < 4 || h < 4) {
        draw_box(layer, a, bg, 0, 0, 0);
        return;
    }
    fill(layer, a.x1, a.y1, w - 2, 2, top);
    fill(layer, a.x1, a.y1 + 2, 2, h - 4, top);
    fill(layer, a.x1 + 2, a.y2 - 1, w - 2, 2, bottom);
    fill(layer, a.x2 - 1, a.y1, 2, h - 2, bottom);
    fill(layer, a.x1, a.y2 - 1, 2, 2, top);
    draw_box(layer, inset(a, 2), bg, 0, 0, 0);
}

static void draw_subcard_cb(lv_event_t *e) {
    lv_obj_t *obj = lv_event_get_current_target(e);
    lv_layer_t *layer = lv_event_get_layer(e);
    int width = (int)(intptr_t)lv_obj_get_user_data(obj);
    uint32_t bg = g_theme.inner, bd = g_theme.border;
    if (width) {
        bg = lv_color_to_u32(lv_obj_get_style_bg_color(obj, LV_PART_MAIN));
        bd = lv_color_to_u32(lv_obj_get_style_border_color(obj, LV_PART_MAIN));
    }
    lv_area_t a;
    lv_obj_get_coords(obj, &a);
    if (stardew()) {
        draw_box(layer, a, bd, 0, 0, 0);
        bevel(layer, inset(a, width ? width : 2), bg, g_theme.track, 0xFFE5A6);
    } else {
        draw_box(layer, a, bg, bd, width ? width : 1, radius(9));
    }
}

lv_obj_t *ui_subcard_create(lv_obj_t *parent) {
    lv_obj_t *o = lv_obj_create(parent);
    transparent_surface(o);
    lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    lv_obj_add_event_cb(o, draw_subcard_cb, LV_EVENT_DRAW_MAIN_BEGIN, NULL);
    return o;
}

void ui_subcard_set_colors(lv_obj_t *o, uint32_t bg, uint32_t bd, int bd_w) {
    lv_obj_set_style_bg_color(o, lv_color_hex(bg), LV_PART_MAIN);
    lv_obj_set_style_border_color(o, lv_color_hex(bd), LV_PART_MAIN);
    lv_obj_set_user_data(o, (void *)(intptr_t)bd_w);
    lv_obj_invalidate(o);
}

lv_obj_t *ui_rule_create(lv_obj_t *parent) {
    lv_obj_t *r = lv_obj_create(parent);
    lv_obj_remove_style_all(r);
    lv_obj_set_width(r, LV_PCT(100));
    lv_obj_add_style(r, &st_rule, LV_PART_MAIN);
    lv_obj_clear_flag(r, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    return r;
}

lv_obj_t *ui_row_create(lv_obj_t *parent, int h, int col_gap);
lv_obj_t *ui_col_create(lv_obj_t *parent, int row_gap);
lv_obj_t *ui_row_create(lv_obj_t *parent, int h, int col_gap) {
    lv_obj_t *r = lv_obj_create(parent);
    lv_obj_set_size(r, LV_PCT(100), h);
    lv_obj_set_style_bg_opa(r, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(r, 0, 0);
    lv_obj_set_style_pad_all(r, 0, 0);
    lv_obj_set_flex_flow(r, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(r, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(r, col_gap, 0);
    lv_obj_clear_flag(r, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    return r;
}

lv_obj_t *ui_col_create(lv_obj_t *parent, int row_gap) {
    lv_obj_t *c = lv_obj_create(parent);
    lv_obj_set_size(c, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(c, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(c, 0, 0);
    lv_obj_set_style_pad_all(c, 0, 0);
    lv_obj_set_flex_flow(c, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(c, row_gap, 0);
    lv_obj_clear_flag(c, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    return c;
}

static lv_obj_t *make_label(lv_obj_t *parent, const char *txt, const lv_font_t *font) {
    lv_obj_t *l = lv_label_create(parent);
    lv_obj_set_style_text_font(l, font, LV_PART_MAIN);
    lv_label_set_text(l, txt);
    return l;
}

static void draw_bold_cb(lv_event_t *e) {
    lv_obj_t *lbl = lv_event_get_current_target(e);
    lv_label_long_mode_t mode = lv_label_get_long_mode(lbl);
    if (mode == LV_LABEL_LONG_MODE_SCROLL || mode == LV_LABEL_LONG_MODE_SCROLL_CIRCULAR) return;

    lv_layer_t *layer = lv_event_get_layer(e);
    lv_draw_label_dsc_t dsc;
    lv_draw_label_dsc_init(&dsc);
    dsc.base.layer = layer;
    dsc.text = lv_label_get_text(lbl); /* LVGL supplies the displayed, elided text for Dots. */
    lv_obj_init_draw_label_dsc(lbl, LV_PART_MAIN, &dsc);
    if (dsc.opa <= LV_OPA_MIN || !dsc.text[0]) return;
    if (lv_label_get_recolor(lbl)) dsc.flag |= LV_TEXT_FLAG_RECOLOR;
    if (mode == LV_LABEL_LONG_MODE_CLIP) dsc.flag |= LV_TEXT_FLAG_EXPAND;

    lv_area_t coords;
    lv_obj_get_content_coords(lbl, &coords);
    bool fit = lv_obj_get_style_width(lbl, LV_PART_MAIN) == LV_SIZE_CONTENT &&
               lv_obj_get_style_max_width(lbl, LV_PART_MAIN) == LV_COORD_MAX &&
               !lv_obj_get_style_flex_grow(lbl, LV_PART_MAIN);
    if (fit) dsc.flag |= LV_TEXT_FLAG_FIT;

    lv_area_t saved = layer->_clip_area;
    int right = coords.x2 + (fit && mode == LV_LABEL_LONG_MODE_WRAP);
    lv_area_t clip = {
        LV_MAX(saved.x1, coords.x1), LV_MAX(saved.y1, coords.y1),
        LV_MIN(saved.x2, right), LV_MIN(saved.y2, coords.y2),
    };
    if (clip.x1 > clip.x2 || clip.y1 > clip.y2) return;
    if (mode == LV_LABEL_LONG_MODE_WRAP) {
        lv_area_t bounds;
        lv_obj_get_coords(lbl, &bounds);
        coords.y1 -= lv_obj_get_scroll_top(lbl);
        coords.y2 = bounds.y2;
    }
    coords.x1++;
    coords.x2++;
    layer->_clip_area = clip;
    lv_draw_label(layer, &dsc, &coords);
    layer->_clip_area = saved;
}

void ui_label_set_bold(lv_obj_t *lbl) {
    lv_obj_add_event_cb(lbl, draw_bold_cb, LV_EVENT_DRAW_POST, NULL);
}

lv_obj_t *ui_label_themed_create(lv_obj_t *parent, const char *txt, lv_font_t *font, ui_color_role_t role, int bold) {
    lv_obj_t *l = make_label(parent, txt, font);
    ui_label_set_role(l, role);
    if (bold) ui_label_set_bold(l);
    return l;
}

void ui_label_set_role(lv_obj_t *lbl, ui_color_role_t role) {
    intptr_t old = (intptr_t)lv_obj_get_user_data(lbl);
    if (old == (intptr_t)role + 1) return;
    if (old) lv_obj_remove_style(lbl, text_styles[old - 1], LV_PART_MAIN);
    lv_obj_add_style(lbl, text_styles[role], LV_PART_MAIN);
    lv_obj_set_user_data(lbl, (void *)(intptr_t)(role + 1));
}

static void draw_bar_highlight_cb(lv_event_t *e) {
    if (!stardew()) return;
    lv_obj_t *bar = lv_event_get_current_target(e);
    lv_area_t a;
    lv_obj_get_coords(bar, &a);
    a = inset(a, 2);
    /* These horizontal bars use a 0–100 range with no animated transitions. */
    int filled = lv_area_get_width(&a) * lv_bar_get_value(bar) / 100;
    uint32_t color = lv_color_to_u32(lv_obj_get_style_bg_color(bar, LV_PART_INDICATOR));
    fill(lv_event_get_layer(e), a.x1, a.y1, filled, 2, ui_theme_tint(color, 0xFFFFFF, 85));
}

static void bar_set_role(lv_obj_t *bar, ui_color_role_t role) {
    intptr_t old = (intptr_t)lv_obj_get_user_data(bar);
    if (old == (intptr_t)role + 1) return;
    if (old) lv_obj_remove_style(bar, &st_bar_fill[old - 1], LV_PART_INDICATOR);
    lv_obj_add_style(bar, &st_bar_fill[role], LV_PART_INDICATOR);
    lv_obj_set_user_data(bar, (void *)(intptr_t)(role + 1));
}

lv_obj_t *ui_bar_create(lv_obj_t *parent, int w, int h, ui_color_role_t role) {
    lv_obj_t *b = lv_bar_create(parent);
    lv_obj_remove_style_all(b);
    lv_obj_set_size(b, w, h);
    lv_obj_set_style_base_dir(b, LV_BASE_DIR_LTR, LV_PART_MAIN);
    lv_bar_set_orientation(b, LV_BAR_ORIENTATION_HORIZONTAL);
    lv_bar_set_range(b, 0, 100);
    lv_obj_add_style(b, &st_bar_main, LV_PART_MAIN);
    bar_set_role(b, role);
    lv_obj_add_event_cb(b, draw_bar_highlight_cb, LV_EVENT_DRAW_POST, NULL);
    return b;
}

lv_obj_t *ui_checkbox_create(lv_obj_t *parent, int checked) {
    lv_obj_t *cb = lv_obj_create(parent);
    lv_obj_remove_style_all(cb);
    lv_obj_set_size(cb, 18, 18);
    lv_obj_add_style(cb, &st_checkbox, LV_PART_MAIN);
    lv_obj_clear_flag(cb, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    if (checked) lv_obj_center(ui_label_themed_create(cb, "X", g_f14, UI_COLOR_GREEN, 1));
    return cb;
}

void ui_pill_set_role(lv_obj_t *lbl, ui_pill_role_t role) {
    intptr_t old = (intptr_t)lv_obj_get_user_data(lbl);
    if (old == (intptr_t)role + 1) return;
    if (old) lv_obj_remove_style(lbl, &st_pill[old - 1], LV_PART_MAIN);
    lv_obj_add_style(lbl, &st_pill[role], LV_PART_MAIN);
    lv_obj_set_user_data(lbl, (void *)(intptr_t)(role + 1));
}

lv_obj_t *ui_pill_create(lv_obj_t *parent, const char *txt, lv_font_t *font, ui_pill_role_t role) {
    lv_obj_t *l = make_label(parent, txt, font);
    ui_pill_set_role(l, role);
    ui_label_set_bold(l);
    return l;
}

static void draw_button_cb(lv_event_t *e) {
    lv_obj_t *btn = lv_event_get_current_target(e);
    lv_layer_t *layer = lv_event_get_layer(e);
    ui_btn_var_t var = (ui_btn_var_t)((intptr_t)lv_obj_get_user_data(btn) - 1);
    bool pressed = lv_obj_has_state(btn, LV_STATE_PRESSED);
    lv_area_t a;
    lv_obj_get_coords(btn, &a);
    uint32_t bd = g_theme.border;
    if (stardew()) {
        uint32_t bg = 0xDB7B03, hi = 0xF4A807, lo = 0xB34D03;
        if (var == UI_BTN_TAB_OFF) {
            bg = 0xC48448; hi = 0xE5A456; lo = 0xC47834;
        } else if (var == UI_BTN_TAB_ON) {
            bg = 0xFFD686; hi = 0xFFEAB5; lo = 0xC47834; bd = 0xB83818;
        }
        draw_box(layer, a, bd, 0, 0, 0);
        bevel(layer, inset(a, 2), bg, pressed ? lo : hi, pressed ? hi : lo);
    } else {
        uint32_t bg = var == UI_BTN_TAB_OFF ? g_theme.inner : g_theme.card;
        if (var == UI_BTN_TAB_ON || var == UI_BTN_ACTION) {
            bd = var == UI_BTN_TAB_ON ? g_theme.purple : g_theme.sky;
            bg = ui_theme_tint(g_theme.card, bd, 28);
        }
        if (pressed) bg = ui_theme_tint(bg, g_theme.track, 55);
        draw_box(layer, a, bg, bd, 1, radius(9));
    }
}

void ui_btn_set_variant(lv_obj_t *btn, ui_btn_var_t var) {
    intptr_t old = (intptr_t)lv_obj_get_user_data(btn);
    if (old == (intptr_t)var + 1) return;
    if (old) lv_obj_remove_style(btn, &st_button_text[old - 1], LV_PART_MAIN);
    lv_obj_add_style(btn, &st_button_text[var], LV_PART_MAIN);
    lv_obj_set_user_data(btn, (void *)(intptr_t)(var + 1));
    lv_obj_invalidate(btn);
}

static void redraw_on_press_cb(lv_event_t *e) {
    lv_obj_invalidate(lv_event_get_current_target(e));
}

void ui_btn_apply_bevel(lv_obj_t *btn, ui_btn_var_t var) {
    transparent_surface(btn);
    ui_btn_set_variant(btn, var);
    lv_obj_add_event_cb(btn, draw_button_cb, LV_EVENT_DRAW_MAIN_BEGIN, NULL);
    lv_obj_add_event_cb(btn, redraw_on_press_cb, LV_EVENT_PRESSED, NULL);
    lv_obj_add_event_cb(btn, redraw_on_press_cb, LV_EVENT_RELEASED, NULL);
    lv_obj_add_event_cb(btn, redraw_on_press_cb, LV_EVENT_PRESS_LOST, NULL);
}

lv_obj_t *ui_btn_create(lv_obj_t *parent, const char *txt, lv_font_t *font, int w, int h, ui_btn_var_t var) {
    lv_obj_t *b = lv_button_create(parent);
    lv_obj_remove_style_all(b);
    lv_obj_set_size(b, w > 0 ? w : LV_SIZE_CONTENT, h > 0 ? h : LV_SIZE_CONTENT);
    lv_obj_set_style_pad_hor(b, 10, LV_PART_MAIN);
    ui_btn_apply_bevel(b, var);
    lv_obj_t *l = make_label(b, txt, font);
    ui_label_set_bold(l);
    lv_obj_center(l);
    return b;
}

static ui_color_role_t holiday_role(int hol_days, int urgent) {
    if (stardew() || hol_days == 0) return UI_COLOR_RED;
    return urgent ? UI_COLOR_AMBER : UI_COLOR_SKY;
}

static void draw_holiday_cb(lv_event_t *e) {
    lv_obj_t *obj = lv_event_get_current_target(e);
    lv_layer_t *layer = lv_event_get_layer(e);
    lv_area_t a;
    lv_obj_get_coords(obj, &a);
    if (!stardew()) {
        uint32_t accent = color_for((ui_color_role_t)(intptr_t)lv_obj_get_user_data(obj));
        draw_box(layer, a, ui_theme_tint(g_theme.card, accent, 38), accent, 1, radius(14));
        return;
    }

    int x = a.x1, y = a.y1, w = lv_area_get_width(&a), h = lv_area_get_height(&a);
    fill(layer, x + 8, y + 2, w - 16, h - 4, g_theme.border);
    fill(layer, x + 10, y + 4, w - 20, h - 8, 0xFFE7A8);
    fill(layer, x + 10, y + 4, w - 20, 2, 0xFFF6D4);
    fill(layer, x + 10, y + h - 6, w - 20, 2, 0xE5A456);
    for (int side = 0; side < 2; side++) {
        int roll = side ? x + w - 10 : x;
        stepped_box(layer, (lv_area_t){roll, y, roll + 9, y + h - 1}, 2, g_theme.border);
        fill(layer, roll + 2, y + 2, 6, h - 4, 0xE5A456);
        fill(layer, roll + 2, y + 2, 6, 2, 0xFFE7A8);
        fill(layer, roll + (side ? 2 : 6), y + 2, 2, h - 4, 0xC47834);
    }
}

lv_obj_t *ui_holiday_banner_create(lv_obj_t *parent) {
    lv_obj_t *obj = ui_row_create(parent, 30, 2);
    lv_obj_set_width(obj, LV_SIZE_CONTENT);
    lv_obj_set_style_pad_hor(obj, 16, LV_PART_MAIN);
    lv_obj_set_flex_align(obj, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_add_event_cb(obj, draw_holiday_cb, LV_EVENT_DRAW_MAIN_BEGIN, NULL);
    ui_label_themed_create(obj, "", g_f14, UI_COLOR_TEXT, 0);
    ui_label_themed_create(obj, "", g_f14, UI_COLOR_RED, 1);
    ui_label_themed_create(obj, "", g_f14, UI_COLOR_TEXT, 0);
    ui_label_themed_create(obj, "", g_f14, UI_COLOR_RED, 1);
    ui_holiday_banner_set(obj, "", 0, 0);
    return obj;
}

void ui_holiday_banner_set(lv_obj_t *obj, const char *hol_name, int hol_days, int urgent) {
    if (!hol_name[0]) {
        lv_obj_add_flag(obj, LV_OBJ_FLAG_HIDDEN);
        return;
    }
    lv_obj_remove_flag(obj, LV_OBJ_FLAG_HIDDEN);
    ui_color_role_t role = holiday_role(hol_days, urgent);
    lv_obj_set_user_data(obj, (void *)(intptr_t)role);
    lv_obj_t *name = lv_obj_get_child(obj, 1);
    lv_obj_t *days = lv_obj_get_child(obj, 3);
    /* Older snapshots supply the whole countdown as a single string. */
    lv_label_set_text(lv_obj_get_child(obj, 0), hol_days < 0 ? "" : (hol_days == 0 ? "今日 " : "距 "));
    lv_label_set_text(name, hol_name);
    ui_label_set_role(name, role);
    lv_label_set_text(lv_obj_get_child(obj, 2), hol_days < 0 ? "" : (hol_days == 0 ? " 快乐" : " 还有 "));
    if (hol_days <= 0) {
        lv_obj_add_flag(days, LV_OBJ_FLAG_HIDDEN);
    } else {
        lv_obj_remove_flag(days, LV_OBJ_FLAG_HIDDEN);
        lv_label_set_text_fmt(days, "%d 天", hol_days);
        ui_label_set_role(days, role);
    }
    lv_obj_invalidate(obj);
}

static ui_color_role_t percent_role(int pct) {
    return pct < 20 ? UI_COLOR_RED : (pct < 50 ? UI_COLOR_AMBER : UI_COLOR_GREEN);
}

static void draw_battery_cb(lv_event_t *e) {
    lv_obj_t *obj = lv_event_get_current_target(e);
    lv_layer_t *layer = lv_event_get_layer(e);
    intptr_t packed = (intptr_t)lv_obj_get_user_data(obj);
    int pct = (int)(packed >> 1);
    bool charging = (packed & 1) != 0;
    lv_area_t a;
    lv_obj_get_coords(obj, &a);
    int x = a.x1, y = a.y1;
    uint32_t bd = g_theme.border;
    fill(layer, x, y, 39, 18, bd);
    fill(layer, x + 39, y + 5, 3, 8, bd);
    fill(layer, x + 2, y + 2, 35, 14, g_theme.inner);
    int filled = (35 * pct + 50) / 100;
    uint32_t bg = pct >= 50 && stardew() ? 0x36C836 : bar_fill(percent_role(pct));
    fill(layer, x + 2, y + 2, filled, 14, bg);
    fill(layer, x + 2, y + 2, filled, 2, ui_theme_tint(bg, 0xFFFFFF, 96));

    if (charging) {
        static const int bolt[][3] = {{5, 0, 3}, {3, 2, 4}, {1, 4, 9}, {4, 6, 5}, {3, 8, 4}, {2, 10, 3}};
        uint32_t edge = stardew() ? g_theme.text : 0x171318;
        uint32_t spark = stardew() ? 0xFFE066 : 0xFFF3CA;
        for (unsigned i = 0; i < sizeof(bolt) / sizeof(bolt[0]); i++)
            fill(layer, x + 13 + bolt[i][0], y + 2 + bolt[i][1], bolt[i][2] + 2, 4, edge);
        for (unsigned i = 0; i < sizeof(bolt) / sizeof(bolt[0]); i++)
            fill(layer, x + 14 + bolt[i][0], y + 3 + bolt[i][1], bolt[i][2], 2, spark);
    }
}

static lv_obj_t *draw_widget(lv_obj_t *parent, int w, int h, lv_event_cb_t draw) {
    lv_obj_t *obj = lv_obj_create(parent);
    lv_obj_remove_style_all(obj);
    lv_obj_set_size(obj, w, h);
    lv_obj_clear_flag(obj, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    if (draw) lv_obj_add_event_cb(obj, draw, LV_EVENT_DRAW_MAIN_BEGIN, NULL);
    return obj;
}

lv_obj_t *ui_battery_create(lv_obj_t *parent) {
    return draw_widget(parent, 42, 18, draw_battery_cb);
}

void ui_battery_set(lv_obj_t *obj, int pct, int charging) {
    intptr_t packed = 2 * LV_CLAMP(0, pct, 100) + (charging != 0);
    if ((intptr_t)lv_obj_get_user_data(obj) == packed) return;
    lv_obj_set_user_data(obj, (void *)packed);
    lv_obj_invalidate(obj);
}

typedef struct {
    int64_t count[4];
} token_parts_t;

static void draw_token_bar_cb(lv_event_t *e) {
    lv_obj_t *obj = lv_event_get_current_target(e);
    const token_parts_t *parts = lv_event_get_user_data(e);
    lv_layer_t *layer = lv_event_get_layer(e);
    lv_area_t a;
    lv_obj_get_coords(obj, &a);
    int border = stardew() ? 2 : 1;
    draw_box(layer, a, g_theme.border, 0, 0, 0);
    a = inset(a, border);
    int width = lv_area_get_width(&a), height = lv_area_get_height(&a);
    fill(layer, a.x1, a.y1, width, height, stardew() ? 0xD49650 : g_theme.track);

    /* Scale cumulative boundaries, avoiding overflow even for four INT64_MAX counts. */
    double total = 0;
    for (unsigned i = 0; i < 4; i++) total += (double)parts->count[i];
    if (total <= 0 || width <= 0 || height <= 0) return;

    double cumulative = 0;
    int left = 0;
    for (unsigned i = 0; i < 4; i++) {
        cumulative += (double)parts->count[i];
        int right = (int)(width * (cumulative / total) + 0.5);
        fill(layer, a.x1 + left, a.y1, right - left, height, token_color(i));
        if (stardew())
            fill(layer, a.x1 + left, a.y1, right - left, LV_MIN(2, height),
                 ui_theme_tint(token_color(i), 0xFFFFFF, 85));
        left = right;
    }
}

static void free_token_bar_cb(lv_event_t *e) {
    lv_free(lv_event_get_user_data(e));
}

lv_obj_t *ui_token_bar_create(lv_obj_t *parent, int w, int h) {
    lv_obj_t *obj = draw_widget(parent, w, h, NULL);
    token_parts_t *parts = lv_malloc_zeroed(sizeof(*parts));
    LV_ASSERT_MALLOC(parts);
    if (parts) {
        lv_obj_set_user_data(obj, parts);
        lv_obj_add_event_cb(obj, draw_token_bar_cb, LV_EVENT_DRAW_MAIN_BEGIN, parts);
        lv_obj_add_event_cb(obj, free_token_bar_cb, LV_EVENT_DELETE, parts);
    }
    return obj;
}

void ui_token_bar_set(lv_obj_t *obj, int64_t inp, int64_t out, int64_t cr, int64_t cw) {
    token_parts_t *parts = lv_obj_get_user_data(obj);
    token_parts_t next = {{ LV_MAX(inp, 0), LV_MAX(out, 0), LV_MAX(cr, 0), LV_MAX(cw, 0) }};
    if (!parts || memcmp(parts->count, next.count, sizeof(next.count)) == 0) return;
    *parts = next;
    lv_obj_invalidate(obj);
}

lv_obj_t *ui_token_key_create(lv_obj_t *parent, unsigned index) {
    lv_obj_t *key = draw_widget(parent, 8, 8, NULL);
    lv_obj_add_style(key, &st_token_key[index], LV_PART_MAIN);
    return key;
}

void ui_style_overlay_apply(lv_obj_t *obj) { lv_obj_add_style(obj, &st_overlay_bg, LV_PART_MAIN); }
void ui_style_drawer_apply(lv_obj_t *obj) { lv_obj_add_style(obj, &st_drawer_bg, LV_PART_MAIN); }

void ui_style_slider_apply(lv_obj_t *obj) {
    lv_obj_remove_style_all(obj);
    lv_obj_add_style(obj, &st_slider_main, LV_PART_MAIN);
    lv_obj_add_style(obj, &st_slider_ind, LV_PART_INDICATOR);
    lv_obj_add_style(obj, &st_slider_knob, LV_PART_KNOB);
}

void ui_style_chart_apply(lv_obj_t *obj) {
    lv_obj_add_style(obj, &st_chart, LV_PART_MAIN);
    lv_obj_add_style(obj, &st_chart_grid, LV_PART_MAIN);
    lv_obj_add_style(obj, &st_chart_items, LV_PART_ITEMS);
}

lv_obj_t *ui_overlay_shell_create(lv_obj_t *scr, const char *title, lv_event_cb_t back_cb, lv_obj_t **hdr_out, lv_obj_t **title_out) {
    lv_obj_t *ov = lv_obj_create(scr);
    lv_obj_set_size(ov, 1024, 768);
    lv_obj_set_pos(ov, 0, 0);
    ui_style_overlay_apply(ov);
    lv_obj_set_style_pad_all(ov, 14, 0);
    lv_obj_set_flex_flow(ov, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(ov, 10, 0);
    lv_obj_clear_flag(ov, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t *hdr = ui_row_create(ov, 44, 10);
    lv_obj_set_flex_align(hdr, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_t *back = ui_btn_create(hdr, "< 返回", g_f16, 92, 36, UI_BTN_NORMAL);
    lv_obj_add_event_cb(back, back_cb, LV_EVENT_CLICKED, NULL);
    lv_obj_t *tl = ui_label_themed_create(hdr, title, g_f22, UI_COLOR_OVERLAY_TITLE, 1);
    if (title_out) *title_out = tl;
    lv_obj_t *sp = draw_widget(hdr, 1, 1, NULL);
    lv_obj_set_flex_grow(sp, 1);
    if (hdr_out) *hdr_out = hdr;

    lv_obj_add_flag(ov, LV_OBJ_FLAG_HIDDEN);
    return ov;
}

void ui_set_quota_bar(lv_obj_t *bar, lv_obj_t *lbl, int pct) {
    if (pct < 0) {
        lv_bar_set_value(bar, 0, LV_ANIM_OFF);
        lv_label_set_text(lbl, "--%");
        ui_label_set_role(lbl, UI_COLOR_DIM);
        return;
    }
    pct = LV_MIN(pct, 100);
    ui_color_role_t role = percent_role(pct);
    lv_bar_set_value(bar, pct, LV_ANIM_OFF);
    bar_set_role(bar, role);
    lv_label_set_text_fmt(lbl, "%d%%", pct);
    ui_label_set_role(lbl, role);
}
