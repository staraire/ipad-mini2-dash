#include "ui_theme.h"

#include <stdio.h>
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

void ui_theme_init_fonts(void) {
    g_f14 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 14);
    g_f16 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 16);
    g_f18 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 18);
    g_f22 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 22);
    g_f26 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 26);
}

void ui_theme_load(const dash_state_t *st) {
    if (strcmp(st->theme_style, "stardew") == 0) g_theme.kind = UI_STYLE_STARDEW;
    else if (strcmp(st->theme_style, "ueg") == 0) g_theme.kind = UI_STYLE_UEG;
    else g_theme.kind = UI_STYLE_BENTO;
    strncpy(g_theme.name, st->theme_name, sizeof(g_theme.name) - 1);
    strncpy(g_theme.wallpaper, st->wallpaper, sizeof(g_theme.wallpaper) - 1);
    g_theme.bg = st->bg; g_theme.card = st->card; g_theme.inner = st->inner;
    g_theme.border = st->border; g_theme.track = st->track;
    g_theme.text = st->text; g_theme.muted = st->muted; g_theme.dim = st->dim;
    g_theme.sky = st->sky; g_theme.purple = st->purple; g_theme.green = st->green;
    g_theme.amber = st->amber; g_theme.red = st->red;
}

static void draw_panel_cb(lv_event_t *e) {
    lv_obj_t *obj = lv_event_get_target(e);
    int thick = (int)(intptr_t)lv_event_get_user_data(e);
    lv_layer_t *layer = lv_event_get_layer(e);
    lv_area_t a;
    lv_obj_get_coords(obj, &a);

    lv_draw_rect_dsc_t rd;
    lv_draw_rect_dsc_init(&rd);

    if (g_theme.kind == UI_STYLE_STARDEW) {
        rd.radius = 0; rd.border_width = 0;
        rd.bg_color = lv_color_hex(0x683700); lv_draw_rect(layer, &rd, &a);
        lv_area_t l2 = { a.x1 + 2, a.y1 + 2, a.x2 - 2, a.y2 - 2 };
        rd.bg_color = lv_color_hex(0xFA9404); lv_draw_rect(layer, &rd, &l2);
        int i3 = thick ? 6 : 4;
        lv_area_t l3 = { a.x1 + i3, a.y1 + i3, a.x2 - i3, a.y2 - i3 };
        rd.bg_color = lv_color_hex(0xB35000); lv_draw_rect(layer, &rd, &l3);
        int i4 = thick ? 10 : 6;
        lv_area_t l4 = { a.x1 + i4, a.y1 + i4, a.x2 - i4, a.y2 - i4 };
        rd.bg_color = lv_color_hex(0xDC9C6C); lv_draw_rect(layer, &rd, &l4);
        int in = thick ? 12 : 8;
        lv_area_t li = { a.x1 + in, a.y1 + in, a.x2 - in, a.y2 - in };
        rd.bg_grad.dir = LV_GRAD_DIR_VER;
        rd.bg_grad.stops_count = 2;
        rd.bg_grad.stops[0].color = lv_color_hex(0xFFD47E);
        rd.bg_grad.stops[0].opa = LV_OPA_COVER; rd.bg_grad.stops[0].frac = 0;
        rd.bg_grad.stops[1].color = lv_color_hex(0xEEAB5E);
        rd.bg_grad.stops[1].opa = LV_OPA_COVER; rd.bg_grad.stops[1].frac = 255;
        lv_draw_rect(layer, &rd, &li);
    } else if (g_theme.kind == UI_STYLE_UEG) {
        rd.radius = 2; rd.bg_color = lv_color_hex(g_theme.card); rd.bg_opa = 225;
        rd.border_color = lv_color_hex(g_theme.border); rd.border_width = 1;
        lv_draw_rect(layer, &rd, &a);
        /* Top accent bar */
        lv_area_t bar = { a.x1, a.y1, a.x1 + 36, a.y1 + 2 };
        rd.border_width = 0; rd.bg_color = lv_color_hex(g_theme.sky); rd.bg_opa = LV_OPA_COVER;
        lv_draw_rect(layer, &rd, &bar);
    } else {
        rd.radius = 12; rd.bg_color = lv_color_hex(g_theme.card); rd.bg_opa = LV_OPA_COVER;
        rd.border_color = lv_color_hex(g_theme.border); rd.border_width = 1;
        lv_draw_rect(layer, &rd, &a);
    }
}

lv_obj_t *ui_panel_create(lv_obj_t *parent, int thick) {
    lv_obj_t *o = lv_obj_create(parent);
    lv_obj_set_style_bg_opa(o, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(o, 0, 0);
    lv_obj_set_style_outline_width(o, 0, 0);
    lv_obj_set_style_radius(o, 0, 0);
    lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_event_cb(o, draw_panel_cb, LV_EVENT_DRAW_MAIN_BEGIN, (void *)(intptr_t)thick);
    return o;
}

lv_obj_t *ui_subcard_create(lv_obj_t *parent) {
    lv_obj_t *o = lv_obj_create(parent);
    lv_obj_set_style_bg_color(o, lv_color_hex(g_theme.inner), 0);
    lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(o, lv_color_hex(g_theme.kind == UI_STYLE_STARDEW ? 0xB86B2B : g_theme.border), 0);
    lv_obj_set_style_border_width(o, g_theme.kind == UI_STYLE_STARDEW ? 2 : 1, 0);
    lv_obj_set_style_radius(o, g_theme.kind == UI_STYLE_STARDEW ? 0 : (g_theme.kind == UI_STYLE_UEG ? 2 : 9), 0);
    lv_obj_clear_flag(o, LV_OBJ_FLAG_SCROLLABLE);
    return o;
}

lv_obj_t *ui_rule_create(lv_obj_t *parent) {
    lv_obj_t *r = lv_obj_create(parent);
    int h = (g_theme.kind == UI_STYLE_STARDEW) ? 4 : 1;
    lv_obj_set_size(r, LV_PCT(100), h);
    lv_obj_set_style_bg_color(r, lv_color_hex(g_theme.kind == UI_STYLE_STARDEW ? 0x823904 : g_theme.border), 0);
    lv_obj_set_style_bg_opa(r, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(r, lv_color_hex(0xD48E48), 0);
    lv_obj_set_style_border_width(r, (g_theme.kind == UI_STYLE_STARDEW) ? 2 : 0, 0);
    lv_obj_set_style_border_side(r, LV_BORDER_SIDE_BOTTOM, 0);
    lv_obj_set_style_pad_all(r, 0, 0);
    lv_obj_set_style_radius(r, 0, 0);
    lv_obj_clear_flag(r, LV_OBJ_FLAG_SCROLLABLE);
    return r;
}

lv_obj_t *ui_row_create(lv_obj_t *parent, int h, int col_gap) {
    lv_obj_t *r = lv_obj_create(parent);
    lv_obj_set_size(r, LV_PCT(100), h);
    lv_obj_set_style_bg_opa(r, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(r, 0, 0);
    lv_obj_set_style_pad_all(r, 0, 0);
    lv_obj_set_flex_flow(r, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(r, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(r, col_gap, 0);
    lv_obj_clear_flag(r, LV_OBJ_FLAG_SCROLLABLE);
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
    lv_obj_clear_flag(c, LV_OBJ_FLAG_SCROLLABLE);
    return c;
}

lv_obj_t *ui_label_create(lv_obj_t *parent, const char *txt, lv_font_t *font, uint32_t color) {
    lv_obj_t *l = lv_label_create(parent);
    lv_label_set_text(l, txt);
    lv_obj_set_style_text_font(l, font, 0);
    lv_obj_set_style_text_color(l, lv_color_hex(color), 0);
    return l;
}

lv_obj_t *ui_bar_create(lv_obj_t *parent, int w, int h, uint32_t col) {
    lv_obj_t *b = lv_bar_create(parent);
    lv_obj_set_size(b, w, h);
    lv_bar_set_range(b, 0, 100);
    int st = (g_theme.kind == UI_STYLE_STARDEW);
    lv_obj_set_style_bg_color(b, lv_color_hex(st ? 0xD49650 : g_theme.track), LV_PART_MAIN);
    lv_obj_set_style_border_color(b, lv_color_hex(st ? 0x683700 : g_theme.border), LV_PART_MAIN);
    lv_obj_set_style_border_width(b, st ? 2 : 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(b, st ? 2 : 0, LV_PART_MAIN);
    lv_obj_set_style_radius(b, st ? 0 : h / 2, LV_PART_MAIN);
    lv_obj_set_style_bg_color(b, lv_color_hex(col), LV_PART_INDICATOR);
    lv_obj_set_style_radius(b, st ? 0 : h / 2, LV_PART_INDICATOR);
    return b;
}

lv_obj_t *ui_checkbox_create(lv_obj_t *parent, int checked) {
    lv_obj_t *cb = lv_obj_create(parent);
    lv_obj_set_size(cb, 18, 18);
    lv_obj_set_style_bg_color(cb, lv_color_hex(0xF7C67A), 0);
    lv_obj_set_style_bg_opa(cb, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(cb, lv_color_hex(0x683700), 0);
    lv_obj_set_style_border_width(cb, 2, 0);
    lv_obj_set_style_outline_color(cb, lv_color_hex(0xFA9404), 0);
    lv_obj_set_style_outline_width(cb, 1, 0);
    lv_obj_set_style_outline_pad(cb, -2, 0);
    lv_obj_set_style_radius(cb, 0, 0);
    lv_obj_set_style_pad_all(cb, 0, 0);
    lv_obj_clear_flag(cb, LV_OBJ_FLAG_SCROLLABLE);
    if (checked) {
        lv_obj_t *x = ui_label_create(cb, "X", g_f14, 0x1D7A1D);
        lv_obj_center(x);
    }
    return cb;
}

void ui_pill_set_role(lv_obj_t *lbl, ui_pill_role_t role) {
    uint32_t bg = 0xDB7B03, fg = 0x3B1701;
    switch (role) {
        case UI_ROLE_ONLINE:   bg = 0x36A836; fg = 0xFFF8E7; break;
        case UI_ROLE_OFFLINE:  bg = 0xB88652; fg = 0x3B1701; break;
        case UI_ROLE_CACHED:   bg = 0xF4A807; fg = 0x3B1701; break;
        case UI_ROLE_RESERVED: bg = 0xF7C67A; fg = 0x3B1701; break;
        case UI_ROLE_BADGE:    bg = 0xDB7B03; fg = 0x3B1701; break;
        case UI_ROLE_WEEKDAY:  bg = 0xF7C67A; fg = 0x3B1701; break;
        case UI_ROLE_HOLIDAY:  bg = 0xFFE7A8; fg = 0xB83818; break;
    }
    lv_obj_set_style_bg_color(lbl, lv_color_hex(bg), 0);
    lv_obj_set_style_bg_opa(lbl, LV_OPA_COVER, 0);
    lv_obj_set_style_text_color(lbl, lv_color_hex(fg), 0);
    lv_obj_set_style_border_color(lbl, lv_color_hex(0x683700), 0);
    lv_obj_set_style_border_width(lbl, 2, 0);
    lv_obj_set_style_pad_hor(lbl, 8, 0);
    lv_obj_set_style_pad_ver(lbl, 3, 0);
    lv_obj_set_style_radius(lbl, 0, 0);
}

lv_obj_t *ui_pill_create(lv_obj_t *parent, const char *txt, lv_font_t *font, ui_pill_role_t role) {
    lv_obj_t *l = ui_label_create(parent, txt, font, 0x3B1701);
    ui_pill_set_role(l, role);
    return l;
}

void ui_btn_set_variant(lv_obj_t *btn, ui_btn_var_t var) {
    uint32_t bg = 0xDB7B03, bd = 0x683700, fg = 0x3B1701;
    if (var == UI_BTN_TAB_OFF) { bg = 0xC48448; bd = 0x683700; }
    else if (var == UI_BTN_TAB_ON) { bg = 0xFFD686; bd = 0xB83818; }
    else if (var == UI_BTN_ACTION) { bg = 0xDB7B03; bd = 0x683700; }
    lv_obj_set_style_bg_color(btn, lv_color_hex(bg), 0);
    lv_obj_set_style_bg_opa(btn, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(btn, lv_color_hex(bd), 0);
    lv_obj_set_style_border_width(btn, 2, 0);
    lv_obj_set_style_radius(btn, 0, 0);
    lv_obj_set_style_text_color(btn, lv_color_hex(fg), 0);
}

lv_obj_t *ui_btn_create(lv_obj_t *parent, const char *txt, lv_font_t *font, int w, int h, ui_btn_var_t var) {
    lv_obj_t *b = lv_button_create(parent);
    if (w > 0 && h > 0) lv_obj_set_size(b, w, h);
    else if (h > 0) lv_obj_set_height(b, h);
    lv_obj_set_style_pad_hor(b, 10, 0);
    lv_obj_set_style_pad_ver(b, 0, 0);
    ui_btn_set_variant(b, var);
    lv_obj_t *l = ui_label_create(b, txt, font, 0x3B1701);
    lv_obj_center(l);
    return b;
}

lv_obj_t *ui_overlay_shell_create(lv_obj_t *scr, const char *title, lv_event_cb_t back_cb, lv_obj_t **hdr_out, lv_obj_t **title_out) {
    lv_obj_t *ov = lv_obj_create(scr);
    lv_obj_set_size(ov, 1024, 768);
    lv_obj_set_pos(ov, 0, 0);
    lv_obj_set_style_bg_color(ov, lv_color_hex(0x2B160B), 0);
    lv_obj_set_style_bg_opa(ov, LV_OPA_COVER, 0);
    lv_obj_set_style_border_width(ov, 0, 0);
    lv_obj_set_style_pad_all(ov, 14, 0);
    lv_obj_set_flex_flow(ov, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(ov, 10, 0);
    lv_obj_clear_flag(ov, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t *hdr = ui_row_create(ov, 44, 10);
    lv_obj_set_flex_align(hdr, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_t *back = ui_btn_create(hdr, "< 返回", g_f16, 92, 36, UI_BTN_NORMAL);
    lv_obj_add_event_cb(back, back_cb, LV_EVENT_CLICKED, NULL);
    lv_obj_t *tl = ui_label_create(hdr, title, g_f22, 0xFFE7A8);
    if (title_out) *title_out = tl;
    lv_obj_t *sp = lv_obj_create(hdr);
    lv_obj_set_size(sp, 1, 1);
    lv_obj_set_flex_grow(sp, 1);
    lv_obj_set_style_bg_opa(sp, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(sp, 0, 0);
    if (hdr_out) *hdr_out = hdr;

    lv_obj_add_flag(ov, LV_OBJ_FLAG_HIDDEN);
    return ov;
}

void ui_set_quota_bar(lv_obj_t *bar, lv_obj_t *lbl, int pct) {
    if (pct < 0) {
        lv_bar_set_value(bar, 0, LV_ANIM_OFF);
        lv_label_set_text(lbl, "--%");
        lv_obj_set_style_text_color(lbl, lv_color_hex(0x89512B), 0);
        return;
    }
    if (pct > 100) pct = 100;
    lv_bar_set_value(bar, pct, LV_ANIM_OFF);
    uint32_t col = (pct < 20) ? 0xC94A38 : ((pct < 50) ? 0xE59600 : 0x36A836);
    lv_obj_set_style_bg_color(bar, lv_color_hex(col), LV_PART_INDICATOR);
    char buf[16];
    snprintf(buf, sizeof(buf), "%d%%", pct);
    lv_label_set_text(lbl, buf);
    lv_obj_set_style_text_color(lbl, lv_color_hex(pct < 20 ? 0xB83818 : (pct < 50 ? 0x984408 : 0x1D7A1D)), 0);
}
