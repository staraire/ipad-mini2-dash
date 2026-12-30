#pragma once

#include "lvgl.h"
#include "state.h"

typedef enum {
    UI_STYLE_BENTO = 0,
    UI_STYLE_UEG = 1,
    UI_STYLE_STARDEW = 2,
} ui_style_kind_t;

typedef enum {
    UI_ROLE_ONLINE = 0,
    UI_ROLE_OFFLINE,
    UI_ROLE_CACHED,
    UI_ROLE_RESERVED,
    UI_ROLE_BADGE,
    UI_ROLE_WEEKDAY,
    UI_ROLE_HOLIDAY,
} ui_pill_role_t;

typedef enum {
    UI_BTN_NORMAL = 0,
    UI_BTN_TAB_OFF,
    UI_BTN_TAB_ON,
    UI_BTN_ACTION,
} ui_btn_var_t;

typedef struct {
    ui_style_kind_t kind;
    char name[24];
    char wallpaper[48];
    uint32_t bg, card, inner, border, track;
    uint32_t text, muted, dim;
    uint32_t sky, purple, green, amber, red;
} ui_theme_t;

extern ui_theme_t g_theme;
extern lv_font_t *g_f14, *g_f16, *g_f18, *g_f22, *g_f26;

void ui_theme_init_fonts(void);
void ui_theme_load(const dash_state_t *st);

lv_obj_t *ui_panel_create(lv_obj_t *parent, int thick);
lv_obj_t *ui_subcard_create(lv_obj_t *parent);
lv_obj_t *ui_rule_create(lv_obj_t *parent);
lv_obj_t *ui_row_create(lv_obj_t *parent, int h, int col_gap);
lv_obj_t *ui_col_create(lv_obj_t *parent, int row_gap);
lv_obj_t *ui_label_create(lv_obj_t *parent, const char *txt, lv_font_t *font, uint32_t color);
lv_obj_t *ui_bar_create(lv_obj_t *parent, int w, int h, uint32_t col);
lv_obj_t *ui_checkbox_create(lv_obj_t *parent, int checked);
lv_obj_t *ui_pill_create(lv_obj_t *parent, const char *txt, lv_font_t *font, ui_pill_role_t role);
void ui_pill_set_role(lv_obj_t *lbl, ui_pill_role_t role);
lv_obj_t *ui_btn_create(lv_obj_t *parent, const char *txt, lv_font_t *font, int w, int h, ui_btn_var_t var);
void ui_btn_set_variant(lv_obj_t *btn, ui_btn_var_t var);
lv_obj_t *ui_overlay_shell_create(lv_obj_t *scr, const char *title, lv_event_cb_t back_cb, lv_obj_t **hdr_out, lv_obj_t **title_out);
void ui_set_quota_bar(lv_obj_t *bar, lv_obj_t *lbl, int pct);
