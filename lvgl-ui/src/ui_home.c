#include "ui_home.h"

#include <stdio.h>
#include <string.h>
#include "lvgl.h"

#define WQY_FONT_PATH "A:/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc"
#define STARDEW_BG_PATH "A:/opt/ipad-dash/dash_modules/wallpapers/stardew_valley.jpg"

static lv_font_t *f14, *f16, *f18, *f22, *f26, *f58;

static lv_obj_t *g_home, *g_todo_ov, *g_todo_list;
static lv_obj_t *g_ip, *g_bat_pill, *g_bat_lbl, *g_bat_bar, *g_theme_lbl;
static lv_obj_t *g_date, *g_weekday, *g_lunar, *g_hol, *g_hhmm, *g_ss, *g_sun;
static lv_obj_t *g_wx_city, *g_wx_pill, *g_wx_temp, *g_wx_desc, *g_wx_upd, *g_wx_meta;
static lv_obj_t *g_wx_day_lbl[3], *g_wx_day_rng[3];
static lv_obj_t *g_ai_pill, *g_ai_p5[3], *g_ai_p5_lbl[3], *g_ai_pw[3], *g_ai_pw_lbl[3], *g_ai_tok, *g_ai_req;
static lv_obj_t *g_td_pill, *g_td_row[4], *g_td_title[4], *g_td_badge[4];
static lv_obj_t *g_dev_temp, *g_dev_bat, *g_dev_mem, *g_dev_mem_bar, *g_dev_disk, *g_dev_cpu, *g_dev_cpu_bar, *g_dev_up;
static int g_todo_sig = 0;

static void style_stardew_panel(lv_obj_t *obj, int thick) {
    lv_obj_set_style_bg_color(obj, lv_color_hex(0xFFD47E), 0);
    lv_obj_set_style_bg_grad_color(obj, lv_color_hex(0xEEAB5E), 0);
    lv_obj_set_style_bg_grad_dir(obj, LV_GRAD_DIR_VER, 0);
    lv_obj_set_style_bg_opa(obj, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(obj, lv_color_hex(0xFA9404), 0);
    lv_obj_set_style_border_width(obj, thick ? 6 : 4, 0);
    lv_obj_set_style_outline_color(obj, lv_color_hex(0x683700), 0);
    lv_obj_set_style_outline_width(obj, 2, 0);
    lv_obj_set_style_radius(obj, 0, 0);
    lv_obj_clear_flag(obj, LV_OBJ_FLAG_SCROLLABLE);
}

static void style_recessed(lv_obj_t *obj) {
    lv_obj_set_style_bg_color(obj, lv_color_hex(0xF7C67A), 0);
    lv_obj_set_style_bg_opa(obj, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(obj, lv_color_hex(0xB86B2B), 0);
    lv_obj_set_style_border_width(obj, 2, 0);
    lv_obj_set_style_radius(obj, 0, 0);
    lv_obj_clear_flag(obj, LV_OBJ_FLAG_SCROLLABLE);
}

static void style_pill(lv_obj_t *lbl, uint32_t bg, uint32_t fg) {
    lv_obj_set_style_bg_color(lbl, lv_color_hex(bg), 0);
    lv_obj_set_style_bg_opa(lbl, LV_OPA_COVER, 0);
    lv_obj_set_style_text_color(lbl, lv_color_hex(fg), 0);
    lv_obj_set_style_border_color(lbl, lv_color_hex(0x683700), 0);
    lv_obj_set_style_border_width(lbl, 2, 0);
    lv_obj_set_style_pad_hor(lbl, 8, 0);
    lv_obj_set_style_pad_ver(lbl, 3, 0);
    lv_obj_set_style_radius(lbl, 0, 0);
}

static void on_theme_click(lv_event_t *e) {
    (void)e;
    dash_send_cmd("{\"cmd\":\"cycle_theme\"}");
}

static void on_wx_click(lv_event_t *e) {
    (void)e;
    dash_send_cmd("{\"cmd\":\"refresh_weather\"}");
}

static void on_todo_open(lv_event_t *e) {
    (void)e;
    lv_obj_add_flag(g_home, LV_OBJ_FLAG_HIDDEN);
    lv_obj_remove_flag(g_todo_ov, LV_OBJ_FLAG_HIDDEN);
}

static void on_todo_close(lv_event_t *e) {
    (void)e;
    lv_obj_add_flag(g_todo_ov, LV_OBJ_FLAG_HIDDEN);
    lv_obj_remove_flag(g_home, LV_OBJ_FLAG_HIDDEN);
}

static lv_obj_t *mk_label(lv_obj_t *parent, const char *txt, lv_font_t *font, uint32_t color) {
    lv_obj_t *l = lv_label_create(parent);
    lv_label_set_text(l, txt);
    lv_obj_set_style_text_font(l, font, 0);
    lv_obj_set_style_text_color(l, lv_color_hex(color), 0);
    return l;
}

static lv_obj_t *mk_bar(lv_obj_t *parent, int w, int h, uint32_t col) {
    lv_obj_t *b = lv_bar_create(parent);
    lv_obj_set_size(b, w, h);
    lv_bar_set_range(b, 0, 100);
    lv_obj_set_style_bg_color(b, lv_color_hex(0xD49650), LV_PART_MAIN);
    lv_obj_set_style_border_color(b, lv_color_hex(0x683700), LV_PART_MAIN);
    lv_obj_set_style_border_width(b, 2, LV_PART_MAIN);
    lv_obj_set_style_radius(b, 0, LV_PART_MAIN);
    lv_obj_set_style_bg_color(b, lv_color_hex(col), LV_PART_INDICATOR);
    lv_obj_set_style_radius(b, 0, LV_PART_INDICATOR);
    return b;
}

static void set_quota_bar(lv_obj_t *bar, lv_obj_t *lbl, int pct) {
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

static void rebuild_todo_overlay(const dash_state_t *st) {
    lv_obj_clean(g_todo_list);
    for (int i = 0; i < st->todo_shown; i++) {
        const dash_todo_t *it = &st->todos[i];
        lv_obj_t *card = lv_obj_create(g_todo_list);
        lv_obj_set_size(card, LV_PCT(100), 66);
        style_stardew_panel(card, 0);
        lv_obj_set_style_pad_hor(card, 14, 0);
        lv_obj_set_flex_flow(card, LV_FLEX_FLOW_ROW);
        lv_obj_set_flex_align(card, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

        lv_obj_t *title = mk_label(card, it->title, f18, 0x3B1701);
        lv_obj_set_flex_grow(title, 1);
        lv_label_set_long_mode(title, LV_LABEL_LONG_DOT);

        char btxt[32];
        if (it->total_count > 0) snprintf(btxt, sizeof(btxt), "%d/%d", it->done_count, it->total_count);
        else if (it->due[0]) snprintf(btxt, sizeof(btxt), "%s", it->due + (strlen(it->due) > 5 ? 5 : 0));
        else snprintf(btxt, sizeof(btxt), "%s", strcmp(it->category, "study") == 0 ? "学习" : "工作");
        lv_obj_t *badge = mk_label(card, btxt, f14, 0x3B1701);
        style_pill(badge, it->total_count > 0 ? 0xF7C67A : 0xDB7B03, 0x3B1701);
    }
    if (st->todo_shown == 0) {
        mk_label(g_todo_list, "暂无未完成待办", f22, 0xFFE7A8);
    }
}

static void build_home(lv_obj_t *scr) {
    /* Optional wallpaper image behind home cards */
    lv_obj_t *bg_img = lv_image_create(scr);
    lv_image_set_src(bg_img, STARDEW_BG_PATH);
    lv_obj_set_size(bg_img, 1024, 768);
    lv_obj_set_pos(bg_img, 0, 0);

    g_home = lv_obj_create(scr);
    lv_obj_set_size(g_home, 1024, 768);
    lv_obj_set_pos(g_home, 0, 0);
    lv_obj_set_style_bg_opa(g_home, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(g_home, 0, 0);
    lv_obj_set_style_pad_all(g_home, 14, 0);
    lv_obj_set_flex_flow(g_home, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(g_home, 10, 0);
    lv_obj_clear_flag(g_home, LV_OBJ_FLAG_SCROLLABLE);

    /* TopBar: 996 x 52 */
    lv_obj_t *top = lv_obj_create(g_home);
    lv_obj_set_size(top, LV_PCT(100), 52);
    style_stardew_panel(top, 0);
    lv_obj_set_style_pad_hor(top, 12, 0);
    lv_obj_set_flex_flow(top, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

    lv_obj_t *tl = lv_obj_create(top);
    lv_obj_set_size(tl, LV_SIZE_CONTENT, LV_PCT(100));
    lv_obj_set_style_bg_opa(tl, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(tl, 0, 0);
    lv_obj_set_style_pad_all(tl, 0, 0);
    lv_obj_set_flex_flow(tl, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(tl, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(tl, 10, 0);
    lv_obj_clear_flag(tl, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t *dash_b = mk_label(tl, "DASHBOARD", f14, 0x3B1701);
    style_pill(dash_b, 0xDB7B03, 0x3B1701);
    g_ip = mk_label(tl, "--", f16, 0x3B1701);

    lv_obj_t *tr = lv_obj_create(top);
    lv_obj_set_size(tr, LV_SIZE_CONTENT, LV_PCT(100));
    lv_obj_set_style_bg_opa(tr, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(tr, 0, 0);
    lv_obj_set_style_pad_all(tr, 0, 0);
    lv_obj_set_flex_flow(tr, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(tr, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(tr, 10, 0);
    lv_obj_clear_flag(tr, LV_OBJ_FLAG_SCROLLABLE);
    g_bat_pill = mk_label(tr, "未插线", f14, 0x3B1701);
    style_pill(g_bat_pill, 0xC48448, 0x3B1701);
    g_bat_lbl = mk_label(tr, "--%", f16, 0x3B1701);
    g_bat_bar = mk_bar(tr, 38, 18, 0x36C836);
    lv_obj_t *tbtn = lv_button_create(tr);
    lv_obj_set_size(tbtn, 102, 34);
    lv_obj_set_style_bg_color(tbtn, lv_color_hex(0xDB7B03), 0);
    lv_obj_set_style_border_color(tbtn, lv_color_hex(0x683700), 0);
    lv_obj_set_style_border_width(tbtn, 2, 0);
    lv_obj_set_style_radius(tbtn, 0, 0);
    lv_obj_add_event_cb(tbtn, on_theme_click, LV_EVENT_CLICKED, NULL);
    g_theme_lbl = mk_label(tbtn, "星露谷", f14, 0x3B1701);
    lv_obj_center(g_theme_lbl);

    /* Row 1: Clock (493x312) + Weather (493x312) */
    lv_obj_t *r1 = lv_obj_create(g_home);
    lv_obj_set_size(r1, LV_PCT(100), 312);
    lv_obj_set_style_bg_opa(r1, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(r1, 0, 0);
    lv_obj_set_style_pad_all(r1, 0, 0);
    lv_obj_set_flex_flow(r1, LV_FLEX_FLOW_ROW);
    lv_obj_set_style_pad_column(r1, 10, 0);
    lv_obj_clear_flag(r1, LV_OBJ_FLAG_SCROLLABLE);

    /* Clock card */
    lv_obj_t *clk = lv_obj_create(r1);
    lv_obj_set_height(clk, LV_PCT(100));
    lv_obj_set_flex_grow(clk, 1);
    style_stardew_panel(clk, 1);
    lv_obj_set_style_pad_all(clk, 18, 0);
    lv_obj_set_flex_flow(clk, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(clk, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START);

    lv_obj_t *c_top = lv_obj_create(clk);
    lv_obj_set_size(c_top, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(c_top, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(c_top, 0, 0);
    lv_obj_set_style_pad_all(c_top, 0, 0);
    lv_obj_set_flex_flow(c_top, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(c_top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_clear_flag(c_top, LV_OBJ_FLAG_SCROLLABLE);
    g_date = mk_label(c_top, "----年--月--日", f22, 0x3B1701);
    g_weekday = mk_label(c_top, "星期-", f16, 0x3B1701);
    style_pill(g_weekday, 0xF7C67A, 0x3B1701);

    lv_obj_t *c_lun = lv_obj_create(clk);
    lv_obj_set_size(c_lun, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(c_lun, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(c_lun, 0, 0);
    lv_obj_set_style_pad_all(c_lun, 0, 0);
    lv_obj_set_flex_flow(c_lun, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(c_lun, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_clear_flag(c_lun, LV_OBJ_FLAG_SCROLLABLE);
    g_lunar = mk_label(c_lun, "--", f16, 0x683700);
    g_hol = mk_label(c_lun, "--", f16, 0xB83818);
    style_pill(g_hol, 0xFFE7A8, 0xB83818);

    lv_obj_t *c_mid = lv_obj_create(clk);
    lv_obj_set_size(c_mid, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(c_mid, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(c_mid, 0, 0);
    lv_obj_set_style_pad_all(c_mid, 0, 0);
    lv_obj_set_flex_flow(c_mid, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(c_mid, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(c_mid, 8, 0);
    lv_obj_clear_flag(c_mid, LV_OBJ_FLAG_SCROLLABLE);
    g_hhmm = mk_label(c_mid, "00:00", f58, 0x3B1701);
    g_ss = mk_label(c_mid, "00", f26, 0xB83818);

    g_sun = mk_label(clk, "北京时间 · UTC+8    日出 --:--  日落 --:--", f14, 0x683700);

    /* Weather card */
    lv_obj_t *wx = lv_obj_create(r1);
    lv_obj_set_height(wx, LV_PCT(100));
    lv_obj_set_flex_grow(wx, 1);
    style_stardew_panel(wx, 1);
    lv_obj_set_style_pad_all(wx, 18, 0);
    lv_obj_set_flex_flow(wx, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(wx, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START);
    lv_obj_add_event_cb(wx, on_wx_click, LV_EVENT_CLICKED, NULL);

    lv_obj_t *w_top = lv_obj_create(wx);
    lv_obj_set_size(w_top, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(w_top, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(w_top, 0, 0);
    lv_obj_set_style_pad_all(w_top, 0, 0);
    lv_obj_set_flex_flow(w_top, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(w_top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_clear_flag(w_top, LV_OBJ_FLAG_SCROLLABLE);
    g_wx_city = mk_label(w_top, "天气 · 南通", f18, 0x3B1701);
    g_wx_pill = mk_label(w_top, "更新中", f14, 0x3B1701);
    style_pill(g_wx_pill, 0xF4A807, 0x3B1701);

    lv_obj_t *w_hero = lv_obj_create(wx);
    lv_obj_set_size(w_hero, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(w_hero, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(w_hero, 0, 0);
    lv_obj_set_style_pad_all(w_hero, 0, 0);
    lv_obj_set_flex_flow(w_hero, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(w_hero, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_clear_flag(w_hero, LV_OBJ_FLAG_SCROLLABLE);
    g_wx_temp = mk_label(w_hero, "--°", f58, 0x3B1701);
    lv_obj_t *wd = lv_obj_create(w_hero);
    lv_obj_set_size(wd, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(wd, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(wd, 0, 0);
    lv_obj_set_style_pad_all(wd, 0, 0);
    lv_obj_set_flex_flow(wd, LV_FLEX_FLOW_COLUMN);
    lv_obj_clear_flag(wd, LV_OBJ_FLAG_SCROLLABLE);
    g_wx_desc = mk_label(wd, "读取中", f22, 0x3B1701);
    g_wx_upd = mk_label(wd, "Open-Meteo", f14, 0x683700);

    g_wx_meta = mk_label(wx, "体感 --°  ·  湿度 --%  ·  风速 -- km/h", f18, 0x3B1701);

    lv_obj_t *w_strip = lv_obj_create(wx);
    lv_obj_set_size(w_strip, LV_PCT(100), 76);
    lv_obj_set_style_bg_opa(w_strip, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(w_strip, 0, 0);
    lv_obj_set_style_pad_all(w_strip, 0, 0);
    lv_obj_set_flex_flow(w_strip, LV_FLEX_FLOW_ROW);
    lv_obj_set_style_pad_column(w_strip, 8, 0);
    lv_obj_clear_flag(w_strip, LV_OBJ_FLAG_SCROLLABLE);
    for (int i = 0; i < 3; i++) {
        lv_obj_t *tile = lv_obj_create(w_strip);
        lv_obj_set_height(tile, LV_PCT(100));
        lv_obj_set_flex_grow(tile, 1);
        style_recessed(tile);
        lv_obj_set_style_pad_all(tile, 8, 0);
        lv_obj_set_flex_flow(tile, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_flex_align(tile, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
        g_wx_day_lbl[i] = mk_label(tile, i == 0 ? "今天" : (i == 1 ? "明天" : "后天"), f14, 0x683700);
        g_wx_day_rng[i] = mk_label(tile, "--° / --°", f16, 0x3B1701);
    }

    /* Row 2: AI (5) + Todo (4) + Device (3) */
    lv_obj_t *r2 = lv_obj_create(g_home);
    lv_obj_set_width(r2, LV_PCT(100));
    lv_obj_set_flex_grow(r2, 1);
    lv_obj_set_style_bg_opa(r2, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(r2, 0, 0);
    lv_obj_set_style_pad_all(r2, 0, 0);
    lv_obj_set_flex_flow(r2, LV_FLEX_FLOW_ROW);
    lv_obj_set_style_pad_column(r2, 10, 0);
    lv_obj_clear_flag(r2, LV_OBJ_FLAG_SCROLLABLE);

    /* AI card */
    lv_obj_t *ai = lv_obj_create(r2);
    lv_obj_set_height(ai, LV_PCT(100));
    lv_obj_set_flex_grow(ai, 5);
    style_stardew_panel(ai, 1);
    lv_obj_set_style_pad_all(ai, 18, 0);
    lv_obj_set_flex_flow(ai, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(ai, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);

    lv_obj_t *ai_top = lv_obj_create(ai);
    lv_obj_set_size(ai_top, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(ai_top, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(ai_top, 0, 0);
    lv_obj_set_style_pad_all(ai_top, 0, 0);
    lv_obj_set_flex_flow(ai_top, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(ai_top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_clear_flag(ai_top, LV_OBJ_FLAG_SCROLLABLE);
    mk_label(ai_top, "AI 额度与用量", f18, 0x3B1701);
    g_ai_pill = mk_label(ai_top, "离线", f14, 0x3B1701);
    style_pill(g_ai_pill, 0xB88652, 0x3B1701);

    const char *pnames[3] = { "Gemini", "Claude & GPT", "Codex" };
    for (int i = 0; i < 3; i++) {
        lv_obj_t *grp = lv_obj_create(ai);
        lv_obj_set_size(grp, LV_PCT(100), LV_SIZE_CONTENT);
        lv_obj_set_style_bg_opa(grp, LV_OPA_TRANSP, 0);
        lv_obj_set_style_border_width(grp, 0, 0);
        lv_obj_set_style_pad_all(grp, 0, 0);
        lv_obj_set_flex_flow(grp, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_style_pad_row(grp, 4, 0);
        lv_obj_clear_flag(grp, LV_OBJ_FLAG_SCROLLABLE);
        mk_label(grp, pnames[i], f16, 0x3B1701);
        lv_obj_t *mr = lv_obj_create(grp);
        lv_obj_set_size(mr, LV_PCT(100), LV_SIZE_CONTENT);
        lv_obj_set_style_bg_opa(mr, LV_OPA_TRANSP, 0);
        lv_obj_set_style_border_width(mr, 0, 0);
        lv_obj_set_style_pad_all(mr, 0, 0);
        lv_obj_set_flex_flow(mr, LV_FLEX_FLOW_ROW);
        lv_obj_set_flex_align(mr, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
        lv_obj_set_style_pad_column(mr, 6, 0);
        lv_obj_clear_flag(mr, LV_OBJ_FLAG_SCROLLABLE);
        mk_label(mr, "5h", f14, 0x683700);
        g_ai_p5[i] = mk_bar(mr, 96, 14, 0x36A836);
        g_ai_p5_lbl[i] = mk_label(mr, "--%", f14, 0x3B1701);
        mk_label(mr, "周", f14, 0x683700);
        g_ai_pw[i] = mk_bar(mr, 96, 14, 0x36A836);
        g_ai_pw_lbl[i] = mk_label(mr, "--%", f14, 0x3B1701);
    }

    lv_obj_t *ai_bot = lv_obj_create(ai);
    lv_obj_set_size(ai_bot, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(ai_bot, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(ai_bot, 0, 0);
    lv_obj_set_style_pad_all(ai_bot, 0, 0);
    lv_obj_set_flex_flow(ai_bot, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(ai_bot, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_clear_flag(ai_bot, LV_OBJ_FLAG_SCROLLABLE);
    g_ai_tok = mk_label(ai_bot, "今日 Token --", f18, 0x3B1701);
    g_ai_req = mk_label(ai_bot, "-- 次", f14, 0x683700);

    /* Todo preview card (tap to open 60 FPS scrollable list) */
    lv_obj_t *td = lv_obj_create(r2);
    lv_obj_set_height(td, LV_PCT(100));
    lv_obj_set_flex_grow(td, 4);
    style_stardew_panel(td, 1);
    lv_obj_set_style_pad_all(td, 18, 0);
    lv_obj_set_flex_flow(td, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(td, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_add_event_cb(td, on_todo_open, LV_EVENT_CLICKED, NULL);

    lv_obj_t *td_top = lv_obj_create(td);
    lv_obj_set_size(td_top, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(td_top, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(td_top, 0, 0);
    lv_obj_set_style_pad_all(td_top, 0, 0);
    lv_obj_set_flex_flow(td_top, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(td_top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_clear_flag(td_top, LV_OBJ_FLAG_SCROLLABLE);
    mk_label(td_top, "待办事项", f18, 0x3B1701);
    g_td_pill = mk_label(td_top, "0 项", f14, 0xFFF8E7);
    style_pill(g_td_pill, 0x36A836, 0xFFF8E7);

    for (int i = 0; i < 4; i++) {
        g_td_row[i] = lv_obj_create(td);
        lv_obj_set_size(g_td_row[i], LV_PCT(100), 48);
        style_recessed(g_td_row[i]);
        lv_obj_set_style_pad_hor(g_td_row[i], 8, 0);
        lv_obj_set_flex_flow(g_td_row[i], LV_FLEX_FLOW_ROW);
        lv_obj_set_flex_align(g_td_row[i], LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
        lv_obj_add_event_cb(g_td_row[i], on_todo_open, LV_EVENT_CLICKED, NULL);
        g_td_title[i] = mk_label(g_td_row[i], "", f14, 0x3B1701);
        lv_obj_set_flex_grow(g_td_title[i], 1);
        lv_label_set_long_mode(g_td_title[i], LV_LABEL_LONG_DOT);
        g_td_badge[i] = mk_label(g_td_row[i], "", f14, 0x3B1701);
        style_pill(g_td_badge[i], 0xFFD47E, 0x3B1701);
    }

    mk_label(td, "点击查看全部待办 ›", f14, 0xB83818);

    /* Device status card */
    lv_obj_t *dv = lv_obj_create(r2);
    lv_obj_set_height(dv, LV_PCT(100));
    lv_obj_set_flex_grow(dv, 3);
    style_stardew_panel(dv, 1);
    lv_obj_set_style_pad_all(dv, 18, 0);
    lv_obj_set_flex_flow(dv, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(dv, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    mk_label(dv, "本机状态", f18, 0x3B1701);

    const char *dnames[6] = { "温度", "电量", "内存", "存储", "CPU", "运行" };
    lv_obj_t **dvals[6] = { &g_dev_temp, &g_dev_bat, &g_dev_mem, &g_dev_disk, &g_dev_cpu, &g_dev_up };
    for (int i = 0; i < 6; i++) {
        lv_obj_t *row = lv_obj_create(dv);
        lv_obj_set_size(row, LV_PCT(100), LV_SIZE_CONTENT);
        lv_obj_set_style_bg_opa(row, LV_OPA_TRANSP, 0);
        lv_obj_set_style_border_width(row, 0, 0);
        lv_obj_set_style_pad_all(row, 0, 0);
        lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
        lv_obj_set_flex_align(row, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
        lv_obj_set_style_pad_column(row, 6, 0);
        lv_obj_clear_flag(row, LV_OBJ_FLAG_SCROLLABLE);
        mk_label(row, dnames[i], f14, 0x683700);
        if (i == 2) g_dev_mem_bar = mk_bar(row, 70, 12, 0x823904);
        if (i == 4) g_dev_cpu_bar = mk_bar(row, 70, 12, 0xB83818);
        *dvals[i] = mk_label(row, "--", f16, (i == 0) ? 0x1D7A1D : ((i == 4) ? 0xB83818 : 0x3B1701));
    }
}

static void build_todo_overlay(lv_obj_t *scr) {
    g_todo_ov = lv_obj_create(scr);
    lv_obj_set_size(g_todo_ov, 1024, 768);
    lv_obj_set_pos(g_todo_ov, 0, 0);
    lv_obj_set_style_bg_color(g_todo_ov, lv_color_hex(0x2B160B), 0);
    lv_obj_set_style_bg_opa(g_todo_ov, LV_OPA_COVER, 0);
    lv_obj_set_style_border_width(g_todo_ov, 0, 0);
    lv_obj_set_style_pad_all(g_todo_ov, 14, 0);
    lv_obj_set_flex_flow(g_todo_ov, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(g_todo_ov, 10, 0);
    lv_obj_clear_flag(g_todo_ov, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t *hdr = lv_obj_create(g_todo_ov);
    lv_obj_set_size(hdr, LV_PCT(100), 52);
    lv_obj_set_style_bg_opa(hdr, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(hdr, 0, 0);
    lv_obj_set_style_pad_all(hdr, 0, 0);
    lv_obj_set_flex_flow(hdr, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(hdr, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(hdr, 12, 0);
    lv_obj_clear_flag(hdr, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t *back = lv_button_create(hdr);
    lv_obj_set_size(back, 108, 42);
    lv_obj_set_style_bg_color(back, lv_color_hex(0xDB7B03), 0);
    lv_obj_set_style_border_color(back, lv_color_hex(0x683700), 0);
    lv_obj_set_style_border_width(back, 3, 0);
    lv_obj_set_style_radius(back, 0, 0);
    lv_obj_add_event_cb(back, on_todo_close, LV_EVENT_CLICKED, NULL);
    lv_obj_t *bl = mk_label(back, "‹ 返回", f18, 0x3B1701);
    lv_obj_center(bl);

    mk_label(hdr, "全部待办（LVGL 60 FPS 滚动）", f22, 0xFFE7A8);

    g_todo_list = lv_obj_create(g_todo_ov);
    lv_obj_set_width(g_todo_list, LV_PCT(100));
    lv_obj_set_flex_grow(g_todo_list, 1);
    lv_obj_set_style_bg_color(g_todo_list, lv_color_hex(0x2B160B), 0);
    lv_obj_set_style_bg_opa(g_todo_list, LV_OPA_COVER, 0);
    lv_obj_set_style_border_width(g_todo_list, 0, 0);
    lv_obj_set_style_pad_all(g_todo_list, 4, 0);
    lv_obj_set_flex_flow(g_todo_list, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(g_todo_list, 10, 0);
    lv_obj_set_scroll_dir(g_todo_list, LV_DIR_VER);

    lv_obj_add_flag(g_todo_ov, LV_OBJ_FLAG_HIDDEN);
}

void ui_init(void) {
    f14 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 14);
    f16 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 16);
    f18 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 18);
    f22 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 22);
    f26 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 26);
    f58 = lv_tiny_ttf_create_file(WQY_FONT_PATH, 58);

    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_style_bg_color(scr, lv_color_hex(0x2B160B), 0);
    lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);
    lv_obj_clear_flag(scr, LV_OBJ_FLAG_SCROLLABLE);

    build_home(scr);
    build_todo_overlay(scr);
}

void ui_apply_state(const dash_state_t *st) {
    char buf[160];

    lv_label_set_text(g_ip, st->ip[0] ? st->ip : "--");
    lv_label_set_text(g_theme_lbl, st->theme_title[0] ? st->theme_title : "星露谷");
    lv_label_set_text(g_bat_pill, st->bat_charging ? "充电中" : (st->bat_online ? "已插线未充" : "未插线"));
    style_pill(g_bat_pill, st->bat_charging ? 0x36A836 : (st->bat_online ? 0xDB7B03 : 0xC48448),
               st->bat_charging ? 0xFFF8E7 : 0x3B1701);
    snprintf(buf, sizeof(buf), "%d%%", st->bat_pct);
    lv_label_set_text(g_bat_lbl, buf);
    lv_bar_set_value(g_bat_bar, st->bat_pct, LV_ANIM_OFF);

    lv_label_set_text(g_date, st->date);
    lv_label_set_text(g_weekday, st->weekday);
    lv_label_set_text(g_lunar, st->lunar);
    lv_label_set_text(g_hol, st->holiday);
    snprintf(buf, sizeof(buf), "%s:%s", st->hh, st->mm);
    lv_label_set_text(g_hhmm, buf);
    lv_label_set_text(g_ss, st->ss);
    snprintf(buf, sizeof(buf), "%s    日出 %s  日落 %s", st->tz_label, st->sunrise, st->sunset);
    lv_label_set_text(g_sun, buf);

    snprintf(buf, sizeof(buf), "天气 · %s", st->city[0] ? st->city : "南通");
    lv_label_set_text(g_wx_city, buf);
    if (strcmp(st->wx_freshness, "current") == 0) {
        lv_label_set_text(g_wx_pill, "实时");
        style_pill(g_wx_pill, 0x36A836, 0xFFF8E7);
    } else if (strcmp(st->wx_freshness, "cached") == 0) {
        lv_label_set_text(g_wx_pill, "已缓存");
        style_pill(g_wx_pill, 0xF4A807, 0x3B1701);
    } else {
        lv_label_set_text(g_wx_pill, "更新中");
        style_pill(g_wx_pill, 0xF4A807, 0x3B1701);
    }
    if (st->has_temp) snprintf(buf, sizeof(buf), "%d°", st->temp);
    else snprintf(buf, sizeof(buf), "--°");
    lv_label_set_text(g_wx_temp, buf);
    lv_label_set_text(g_wx_desc, st->wx_desc[0] ? st->wx_desc : "读取中");
    snprintf(buf, sizeof(buf), st->wx_updated[0] ? "更新 %s" : "Open-Meteo", st->wx_updated);
    lv_label_set_text(g_wx_upd, buf);
    snprintf(buf, sizeof(buf), "体感 %s°  ·  湿度 %s%%  ·  风速 %s km/h", st->feels, st->humidity, st->wind);
    lv_label_set_text(g_wx_meta, buf);
    for (int i = 0; i < 3; i++) {
        if (st->days[i].label[0]) lv_label_set_text(g_wx_day_lbl[i], st->days[i].label);
        if (st->days[i].has_min && st->days[i].has_max)
            snprintf(buf, sizeof(buf), "%d° / %d°", st->days[i].min_t, st->days[i].max_t);
        else
            snprintf(buf, sizeof(buf), "--° / --°");
        lv_label_set_text(g_wx_day_rng[i], buf);
    }

    if (st->ai_online) {
        snprintf(buf, sizeof(buf), "在线 · %s", st->ai_updated);
        lv_label_set_text(g_ai_pill, buf);
        style_pill(g_ai_pill, 0x36A836, 0xFFF8E7);
    } else {
        lv_label_set_text(g_ai_pill, "主机离线");
        style_pill(g_ai_pill, 0xB88652, 0x3B1701);
    }
    for (int i = 0; i < 3; i++) {
        set_quota_bar(g_ai_p5[i], g_ai_p5_lbl[i], st->pools[i].p5);
        set_quota_bar(g_ai_pw[i], g_ai_pw_lbl[i], st->pools[i].pw);
    }
    snprintf(buf, sizeof(buf), "今日 Token  %s", st->today_tokens[0] ? st->today_tokens : "--");
    lv_label_set_text(g_ai_tok, buf);
    snprintf(buf, sizeof(buf), "%d 次", st->today_reqs);
    lv_label_set_text(g_ai_req, buf);

    snprintf(buf, sizeof(buf), "%d 项", st->todo_count);
    lv_label_set_text(g_td_pill, buf);
    for (int i = 0; i < 4; i++) {
        if (i < st->todo_shown) {
            lv_obj_remove_flag(g_td_row[i], LV_OBJ_FLAG_HIDDEN);
            lv_label_set_text(g_td_title[i], st->todos[i].title);
            if (st->todos[i].total_count > 0)
                snprintf(buf, sizeof(buf), "%d/%d", st->todos[i].done_count, st->todos[i].total_count);
            else if (st->todos[i].due[0])
                snprintf(buf, sizeof(buf), "%s", st->todos[i].due + (strlen(st->todos[i].due) > 5 ? 5 : 0));
            else
                snprintf(buf, sizeof(buf), "%s", strcmp(st->todos[i].category, "study") == 0 ? "学习" : "工作");
            lv_label_set_text(g_td_badge[i], buf);
        } else {
            lv_obj_add_flag(g_td_row[i], LV_OBJ_FLAG_HIDDEN);
        }
    }

    int sig = st->todo_count * 131 + st->todo_shown * 17 + (st->todo_shown > 0 ? (int)st->todos[0].title[0] : 0);
    if (sig != g_todo_sig) {
        g_todo_sig = sig;
        rebuild_todo_overlay(st);
    }

    lv_label_set_text(g_dev_temp, st->dev_temp);
    snprintf(buf, sizeof(buf), "%d%%", st->bat_pct);
    lv_label_set_text(g_dev_bat, buf);
    lv_label_set_text(g_dev_mem, st->mem_text);
    lv_bar_set_value(g_dev_mem_bar, st->mem_pct, LV_ANIM_OFF);
    lv_label_set_text(g_dev_disk, st->disk);
    snprintf(buf, sizeof(buf), "%d%%", st->cpu_pct);
    lv_label_set_text(g_dev_cpu, buf);
    lv_bar_set_value(g_dev_cpu_bar, st->cpu_pct, LV_ANIM_OFF);
    lv_label_set_text(g_dev_up, st->uptime);
}
