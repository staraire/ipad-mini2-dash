#include "ui_home.h"
#include "ui_pages.h"
#include "ui_sprites.h"
#include "ui_theme.h"

#include <stdio.h>
#include <string.h>
#include "lvgl.h"

#define BG_STARDEW "A:/opt/ipad-dash/dash_modules/wallpapers/stardew_valley_1024.jpg"
#define BG_WANDERING "A:/opt/ipad-dash/dash_modules/wallpapers/wandering_earth_1024.jpg"

static lv_obj_t *g_bg_img, *g_home;
static lv_obj_t *g_ip, *g_bat_pill, *g_bat_lbl, *g_battery, *g_theme_lbl;
static lv_obj_t *g_date, *g_weekday, *g_lunar, *g_hol, *g_img_hhmm, *g_img_ss, *g_sun_l, *g_sun_r;
static lv_obj_t *g_wx_city, *g_wx_pill, *g_img_temp, *g_wx_icon, *g_wx_desc, *g_wx_upd, *g_wx_meta;
static lv_obj_t *g_wx_day_lbl[3], *g_wx_day_ic[3], *g_wx_day_rng[3];
static lv_obj_t *g_ai_pill, *g_ai_p5[3], *g_ai_p5_lbl[3], *g_ai_pw[3], *g_ai_pw_lbl[3], *g_ai_tok, *g_ai_req, *g_ai_tokens;
static lv_obj_t *g_td_pill, *g_td_empty, *g_td_div[4], *g_td_row[4], *g_td_title[4], *g_td_badge[4];
static lv_obj_t *g_dev_temp, *g_dev_bat, *g_dev_mem, *g_dev_mem_bar, *g_dev_disk, *g_dev_cpu, *g_dev_cpu_bar, *g_dev_up;
static const dash_state_t *g_last_st = NULL;
static char g_last_wp[48] = "";
static int g_home_dirty = 1;

static void on_theme_click(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"cycle_theme\"}"); }
static void on_gear_click(lv_event_t *e) { (void)e; ui_drawer_open(g_last_st); }

static void open_page_cb(lv_event_t *e) {
    ui_page_t page = (ui_page_t)(intptr_t)lv_event_get_user_data(e);
    lv_obj_add_flag(g_home, LV_OBJ_FLAG_HIDDEN);
    ui_pages_show(page, g_last_st);
}

static void back_home_cb(lv_event_t *e) {
    (void)e;
    ui_pages_hide_all();
    lv_obj_remove_flag(g_home, LV_OBJ_FLAG_HIDDEN);
    if (g_home_dirty && g_last_st) ui_apply_state(g_last_st);
}

static void build_home(lv_obj_t *scr) {
    g_bg_img = lv_image_create(scr);
    lv_image_set_src(g_bg_img, BG_STARDEW);
    lv_obj_set_pos(g_bg_img, 0, 0);
    lv_obj_set_size(g_bg_img, 1024, 768);
    strcpy(g_last_wp, "stardew_valley.jpg");

    g_home = lv_obj_create(scr);
    lv_obj_set_size(g_home, 1024, 768);
    lv_obj_set_pos(g_home, 0, 0);
    lv_obj_set_style_bg_opa(g_home, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(g_home, 0, 0);
    lv_obj_set_style_pad_all(g_home, 14, 0);
    lv_obj_set_flex_flow(g_home, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(g_home, 10, 0);
    lv_obj_clear_flag(g_home, LV_OBJ_FLAG_SCROLLABLE);

    /* TopBar: 996 x 56 */
    lv_obj_t *top = ui_panel_create(g_home, 0);
    lv_obj_set_size(top, LV_PCT(100), 56);
    lv_obj_set_style_pad_hor(top, 16, 0);
    lv_obj_set_style_pad_ver(top, 0, 0);
    lv_obj_set_flex_flow(top, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

    lv_obj_t *tl = ui_row_create(top, LV_PCT(100), 10);
    lv_obj_set_width(tl, LV_SIZE_CONTENT);
    ui_pill_create(tl, "DASHBOARD", g_f14, UI_ROLE_BADGE);
    g_ip = ui_label_themed_create(tl, "--", g_f16, UI_COLOR_TEXT, 0);

    lv_obj_t *tr = ui_row_create(top, LV_PCT(100), 10);
    lv_obj_set_width(tr, LV_SIZE_CONTENT);
    g_bat_pill = ui_pill_create(tr, "未插线", g_f14, UI_ROLE_BADGE);
    g_bat_lbl = ui_label_themed_create(tr, "--%", g_f16, UI_COLOR_TEXT, 1);
    g_battery = ui_battery_create(tr);

    lv_obj_t *tbtn = ui_btn_create(tr, "星露谷", g_f14, 118, 34, UI_BTN_NORMAL);
    g_theme_lbl = lv_obj_get_child(tbtn, 0);
    lv_obj_set_style_pad_hor(tbtn, 8, 0);
    lv_obj_set_style_pad_ver(tbtn, 0, 0);
    lv_obj_set_flex_flow(tbtn, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(tbtn, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(tbtn, 6, 0);
    lv_obj_add_event_cb(tbtn, on_theme_click, LV_EVENT_CLICKED, NULL);
    lv_obj_t *ji = lv_image_create(tbtn);
    lv_image_set_src(ji, ui_junimo_icon());
    lv_obj_move_to_index(ji, 0);

    lv_obj_t *gbtn = lv_button_create(tr);
    lv_obj_remove_style_all(gbtn);
    lv_obj_set_size(gbtn, 36, 34);
    lv_obj_set_style_pad_all(gbtn, 0, 0);
    ui_btn_apply_bevel(gbtn, UI_BTN_NORMAL);
    lv_obj_add_event_cb(gbtn, on_gear_click, LV_EVENT_CLICKED, NULL);
    lv_obj_t *gi = lv_image_create(gbtn);
    lv_image_set_src(gi, ui_gear_icon());
    lv_obj_center(gi);

    /* Row 1: Clock + Weather */
    lv_obj_t *r1 = ui_row_create(g_home, 312, 10);

    lv_obj_t *clk = ui_panel_create(r1, 1);
    lv_obj_set_height(clk, LV_PCT(100));
    lv_obj_set_flex_grow(clk, 1);
    lv_obj_set_style_pad_all(clk, 22, 0);
    lv_obj_set_flex_flow(clk, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(clk, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START);
    lv_obj_add_event_cb(clk, open_page_cb, LV_EVENT_CLICKED, (void *)(intptr_t)PAGE_CALENDAR);

    lv_obj_t *c_top = ui_row_create(clk, LV_SIZE_CONTENT, 8);
    g_date = ui_label_themed_create(c_top, "----年--月--日", g_f22, UI_COLOR_TEXT, 1);
    g_weekday = ui_pill_create(c_top, "星期-", g_f16, UI_ROLE_WEEKDAY);

    lv_obj_t *c_lun = ui_row_create(clk, LV_SIZE_CONTENT, 8);
    g_lunar = ui_label_themed_create(c_lun, "--", g_f14, UI_COLOR_MUTED, 0);
    g_hol = ui_holiday_banner_create(c_lun);

    lv_obj_t *c_mid = ui_row_create(clk, LV_SIZE_CONTENT, 8);
    lv_obj_set_flex_align(c_mid, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_CENTER);
    g_img_hhmm = lv_image_create(c_mid);
    g_img_ss = lv_image_create(c_mid);
    ui_theme_digits_set(g_img_hhmm, 0, "00:00", UI_COLOR_TEXT);
    ui_theme_digits_set(g_img_ss, 1, "00", UI_COLOR_SKY);

    ui_rule_create(clk);
    lv_obj_t *c_bot = ui_row_create(clk, LV_SIZE_CONTENT, 8);
    g_sun_l = ui_label_themed_create(c_bot, "北京时间 · UTC+8", g_f14, UI_COLOR_MUTED, 0);
    g_sun_r = ui_label_themed_create(c_bot, "日出 --:--  日落 --:--  日历 >", g_f14, UI_COLOR_SKY, 0);

    lv_obj_t *wx = ui_panel_create(r1, 1);
    lv_obj_set_height(wx, LV_PCT(100));
    lv_obj_set_flex_grow(wx, 1);
    lv_obj_set_style_pad_all(wx, 22, 0);
    lv_obj_set_flex_flow(wx, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(wx, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START);
    lv_obj_add_event_cb(wx, open_page_cb, LV_EVENT_CLICKED, (void *)(intptr_t)PAGE_WEATHER);

    lv_obj_t *w_top = ui_row_create(wx, LV_SIZE_CONTENT, 8);
    g_wx_city = ui_label_themed_create(w_top, "天气 · 南通", g_f18, UI_COLOR_TEXT, 1);
    g_wx_pill = ui_pill_create(w_top, "更新中", g_f14, UI_ROLE_CACHED);

    lv_obj_t *w_hero = ui_row_create(wx, LV_SIZE_CONTENT, 12);
    lv_obj_set_flex_align(w_hero, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    g_img_temp = lv_image_create(w_hero);
    ui_theme_digits_set(g_img_temp, 2, "--d", UI_COLOR_TEXT);
    g_wx_icon = lv_image_create(w_hero);
    lv_image_set_src(g_wx_icon, ui_weather_icon("cloud", 1));
    lv_obj_t *wd = ui_col_create(w_hero, 2);
    lv_obj_set_size(wd, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    g_wx_desc = ui_label_themed_create(wd, "读取中", g_f22, UI_COLOR_TEXT, 1);
    g_wx_upd = ui_label_themed_create(wd, "Open-Meteo", g_f14, UI_COLOR_MUTED, 0);

    g_wx_meta = ui_label_themed_create(wx, "体感 --°  ·  湿度 --%  ·  风速 -- km/h", g_f18, UI_COLOR_TEXT, 0);

    lv_obj_t *w_strip = ui_row_create(wx, 74, 8);
    for (int i = 0; i < 3; i++) {
        lv_obj_t *tile = ui_subcard_create(w_strip);
        lv_obj_set_height(tile, LV_PCT(100));
        lv_obj_set_flex_grow(tile, 1);
        lv_obj_set_style_pad_all(tile, 6, 0);
        lv_obj_set_flex_flow(tile, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_flex_align(tile, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
        lv_obj_t *trw = ui_row_create(tile, LV_SIZE_CONTENT, 6);
        lv_obj_set_width(trw, LV_SIZE_CONTENT);
        g_wx_day_lbl[i] = ui_label_themed_create(trw, i == 0 ? "今天" : (i == 1 ? "明天" : "后天"), g_f14, UI_COLOR_MUTED, 0);
        g_wx_day_ic[i] = lv_image_create(trw);
        lv_image_set_src(g_wx_day_ic[i], ui_weather_icon("cloud", 0));
        g_wx_day_rng[i] = ui_label_themed_create(tile, "--° / --°", g_f16, UI_COLOR_TEXT, 1);
    }

    /* Row 2: AI (5) + Todo (4) + Device (3) */
    lv_obj_t *r2 = ui_row_create(g_home, 0, 10);
    lv_obj_set_flex_grow(r2, 1);

    lv_obj_t *ai = ui_panel_create(r2, 1);
    lv_obj_set_height(ai, LV_PCT(100));
    lv_obj_set_flex_grow(ai, 5);
    lv_obj_set_style_pad_all(ai, 22, 0);
    lv_obj_set_flex_flow(ai, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(ai, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_add_event_cb(ai, open_page_cb, LV_EVENT_CLICKED, (void *)(intptr_t)PAGE_AI);

    lv_obj_t *ai_top = ui_row_create(ai, LV_SIZE_CONTENT, 8);
    ui_label_themed_create(ai_top, "AI 额度与用量", g_f18, UI_COLOR_TEXT, 1);
    g_ai_pill = ui_pill_create(ai_top, "离线", g_f14, UI_ROLE_OFFLINE);

    const char *pnames[3] = { "Gemini", "Claude & GPT", "Codex" };
    for (int i = 0; i < 3; i++) {
        ui_rule_create(ai);
        lv_obj_t *grp = ui_col_create(ai, 4);
        lv_obj_set_size(grp, LV_PCT(100), LV_SIZE_CONTENT);
        ui_label_themed_create(grp, pnames[i], g_f16, UI_COLOR_TEXT, 1);
        lv_obj_t *mr = ui_row_create(grp, LV_SIZE_CONTENT, 6);
        lv_obj_set_flex_align(mr, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
        lv_obj_t *l5 = ui_label_themed_create(mr, "5h", g_f14, UI_COLOR_MUTED, 0);
        lv_obj_set_width(l5, 22);
        g_ai_p5[i] = ui_bar_create(mr, 0, 14, UI_COLOR_GREEN);
        lv_obj_set_flex_grow(g_ai_p5[i], 1);
        g_ai_p5_lbl[i] = ui_label_themed_create(mr, "--%", g_f14, UI_COLOR_TEXT, 1);
        lv_obj_set_width(g_ai_p5_lbl[i], 42);
        lv_obj_set_style_text_align(g_ai_p5_lbl[i], LV_TEXT_ALIGN_RIGHT, 0);
        lv_obj_t *lw = ui_label_themed_create(mr, "周", g_f14, UI_COLOR_MUTED, 0);
        lv_obj_set_width(lw, 22);
        lv_obj_set_style_text_align(lw, LV_TEXT_ALIGN_RIGHT, 0);
        g_ai_pw[i] = ui_bar_create(mr, 0, 14, UI_COLOR_GREEN);
        lv_obj_set_flex_grow(g_ai_pw[i], 1);
        g_ai_pw_lbl[i] = ui_label_themed_create(mr, "--%", g_f14, UI_COLOR_TEXT, 1);
        lv_obj_set_width(g_ai_pw_lbl[i], 42);
        lv_obj_set_style_text_align(g_ai_pw_lbl[i], LV_TEXT_ALIGN_RIGHT, 0);
    }

    ui_rule_create(ai);
    lv_obj_t *ai_bot = ui_row_create(ai, LV_SIZE_CONTENT, 8);
    g_ai_tok = ui_label_themed_create(ai_bot, "今日 Token --", g_f18, UI_COLOR_TEXT, 1);
    g_ai_req = ui_label_themed_create(ai_bot, "-- 次", g_f14, UI_COLOR_MUTED, 0);
    g_ai_tokens = ui_token_bar_create(ai, LV_PCT(100), 12);

    lv_obj_t *td = ui_panel_create(r2, 1);
    lv_obj_set_height(td, LV_PCT(100));
    lv_obj_set_flex_grow(td, 4);
    lv_obj_set_style_pad_all(td, 22, 0);
    lv_obj_set_flex_flow(td, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(td, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_add_event_cb(td, open_page_cb, LV_EVENT_CLICKED, (void *)(intptr_t)PAGE_TODO);

    lv_obj_t *td_top = ui_row_create(td, LV_SIZE_CONTENT, 8);
    ui_label_themed_create(td_top, "待办事项", g_f18, UI_COLOR_TEXT, 1);
    g_td_pill = ui_pill_create(td_top, "0 项", g_f14, UI_ROLE_ONLINE);

    for (int i = 0; i < 4; i++) {
        g_td_div[i] = ui_rule_create(td);
        g_td_row[i] = ui_row_create(td, 38, 8);
        lv_obj_add_flag(g_td_row[i], LV_OBJ_FLAG_CLICKABLE);
        lv_obj_add_event_cb(g_td_row[i], open_page_cb, LV_EVENT_CLICKED, (void *)(intptr_t)PAGE_TODO);
        ui_checkbox_create(g_td_row[i], 0);
        g_td_title[i] = ui_label_themed_create(g_td_row[i], "", g_f14, UI_COLOR_TEXT, 0);
        lv_obj_set_height(g_td_title[i], 20);
        lv_obj_set_flex_grow(g_td_title[i], 1);
        lv_label_set_long_mode(g_td_title[i], LV_LABEL_LONG_DOT);
        g_td_badge[i] = ui_pill_create(g_td_row[i], "", g_f14, UI_ROLE_RESERVED);
    }

    g_td_empty = ui_label_themed_create(td, "暂无待办", g_f16, UI_COLOR_DIM, 0);
    lv_obj_add_flag(g_td_empty, LV_OBJ_FLAG_HIDDEN);

    ui_rule_create(td);
    lv_obj_t *td_bot = ui_row_create(td, LV_SIZE_CONTENT, 8);
    ui_label_themed_create(td_bot, "实时同步", g_f14, UI_COLOR_MUTED, 0);
    ui_label_themed_create(td_bot, "全部待办 >", g_f14, UI_COLOR_SKY, 0);

    lv_obj_t *dv = ui_panel_create(r2, 1);
    lv_obj_set_height(dv, LV_PCT(100));
    lv_obj_set_flex_grow(dv, 3);
    lv_obj_set_style_pad_all(dv, 22, 0);
    lv_obj_set_flex_flow(dv, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(dv, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_add_event_cb(dv, open_page_cb, LV_EVENT_CLICKED, (void *)(intptr_t)PAGE_DEVICE);
    lv_obj_t *dv_top = ui_row_create(dv, LV_SIZE_CONTENT, 8);
    ui_label_themed_create(dv_top, "本机状态", g_f18, UI_COLOR_TEXT, 1);
    ui_label_themed_create(dv_top, "趋势 >", g_f14, UI_COLOR_SKY, 0);

    const char *dnames[6] = { "温度", "电量", "内存", "存储", "CPU", "运行" };
    lv_obj_t **dvals[6] = { &g_dev_temp, &g_dev_bat, &g_dev_mem, &g_dev_disk, &g_dev_cpu, &g_dev_up };
    for (int i = 0; i < 6; i++) {
        ui_rule_create(dv);
        lv_obj_t *row = ui_row_create(dv, LV_SIZE_CONTENT, (i == 2 || i == 4) ? 8 : 6);
        lv_obj_t *dl = ui_label_themed_create(row, dnames[i], g_f14, UI_COLOR_MUTED, 0);
        if (i == 2 || i == 4) {
            lv_obj_set_flex_align(row, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
            lv_obj_set_width(dl, 38);
            lv_obj_t *bar = ui_bar_create(row, 0, 12, i == 2 ? UI_COLOR_PURPLE : UI_COLOR_RED);
            lv_obj_set_flex_grow(bar, 1);
            if (i == 2) g_dev_mem_bar = bar;
            else g_dev_cpu_bar = bar;
        }
        *dvals[i] = ui_label_themed_create(row, "--", g_f16, i == 0 ? UI_COLOR_GREEN : (i == 4 ? UI_COLOR_RED : UI_COLOR_TEXT), 1);
        if (i == 2 || i == 4) {
            lv_obj_set_width(*dvals[i], 54);
            lv_obj_set_style_text_align(*dvals[i], LV_TEXT_ALIGN_RIGHT, 0);
        }
    }
}

void ui_init(void) {
    ui_theme_init_fonts();
    ui_sprites_init();
    lv_obj_t *scr = lv_screen_active();
    lv_obj_set_style_bg_color(scr, lv_color_hex(g_theme.bg), 0);
    lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);
    lv_obj_clear_flag(scr, LV_OBJ_FLAG_SCROLLABLE);

    build_home(scr);
    ui_pages_init(scr, back_home_cb);
}

void ui_apply_state(const dash_state_t *st) {
    g_last_st = st;
    ui_theme_load(st);
    char buf[160];

    if (strcmp(g_last_wp, st->wallpaper) != 0) {
        strncpy(g_last_wp, st->wallpaper, sizeof(g_last_wp) - 1);
        if (strcmp(st->wallpaper, "stardew_valley.jpg") == 0) {
            lv_obj_remove_flag(g_bg_img, LV_OBJ_FLAG_HIDDEN);
            lv_image_set_src(g_bg_img, BG_STARDEW);
        } else if (strcmp(st->wallpaper, "wandering_earth.jpg") == 0) {
            lv_obj_remove_flag(g_bg_img, LV_OBJ_FLAG_HIDDEN);
            lv_image_set_src(g_bg_img, BG_WANDERING);
        } else {
            lv_obj_add_flag(g_bg_img, LV_OBJ_FLAG_HIDDEN);
        }
    }

    if (ui_pages_active() != PAGE_HOME) {
        g_home_dirty = 1;
        ui_pages_update(st);
        return;
    }
    g_home_dirty = 0;

    lv_label_set_text(g_ip, st->ip[0] ? st->ip : "--");
    lv_label_set_text(g_theme_lbl, st->theme_title[0] ? st->theme_title : "星露谷");
    lv_label_set_text(g_bat_pill, st->bat_charging ? "充电中" : (st->bat_online ? "已插线未充" : "未插线"));
    ui_pill_set_role(g_bat_pill, st->bat_charging ? UI_ROLE_ONLINE : (st->bat_online ? UI_ROLE_BADGE : UI_ROLE_OFFLINE));
    snprintf(buf, sizeof(buf), "%d%%", st->bat_pct);
    lv_label_set_text(g_bat_lbl, buf);
    ui_battery_set(g_battery, st->bat_pct, st->bat_charging);

    lv_label_set_text(g_date, st->date);
    lv_label_set_text(g_weekday, st->weekday);
    lv_label_set_text(g_lunar, st->lunar);
    if (st->hol_name[0]) ui_holiday_banner_set(g_hol, st->hol_name, st->hol_days, st->hol_urgent);
    else ui_holiday_banner_set(g_hol, st->holiday, -1, 0);
    snprintf(buf, sizeof(buf), "%s:%s", st->hh, st->mm);
    ui_theme_digits_set(g_img_hhmm, 0, buf, UI_COLOR_TEXT);
    ui_theme_digits_set(g_img_ss, 1, st->ss, UI_COLOR_SKY);
    lv_label_set_text(g_sun_l, st->tz_label);
    snprintf(buf, sizeof(buf), "日出 %s  日落 %s  日历 >", st->sunrise, st->sunset);
    lv_label_set_text(g_sun_r, buf);

    snprintf(buf, sizeof(buf), "天气 · %s", st->city[0] ? st->city : "南通");
    lv_label_set_text(g_wx_city, buf);
    if (strcmp(st->wx_freshness, "current") == 0) {
        lv_label_set_text(g_wx_pill, "实时");
        ui_pill_set_role(g_wx_pill, UI_ROLE_ONLINE);
    } else {
        lv_label_set_text(g_wx_pill, "更新中");
        ui_pill_set_role(g_wx_pill, UI_ROLE_CACHED);
    }
    if (st->has_temp) snprintf(buf, sizeof(buf), "%dd", st->temp); else snprintf(buf, sizeof(buf), "--d");
    ui_theme_digits_set(g_img_temp, 2, buf, UI_COLOR_TEXT);
    lv_image_set_src(g_wx_icon, ui_weather_icon(st->wx_icon, 1));
    lv_label_set_text(g_wx_desc, st->wx_desc[0] ? st->wx_desc : "读取中");
    snprintf(buf, sizeof(buf), st->wx_updated[0] ? "更新 %s" : "Open-Meteo", st->wx_updated);
    lv_label_set_text(g_wx_upd, buf);
    snprintf(buf, sizeof(buf), "体感 %s°  ·  湿度 %s%%  ·  风速 %s km/h", st->feels, st->humidity, st->wind);
    lv_label_set_text(g_wx_meta, buf);
    for (int i = 0; i < 3; i++) {
        if (st->days[i].label[0]) lv_label_set_text(g_wx_day_lbl[i], st->days[i].label);
        lv_image_set_src(g_wx_day_ic[i], ui_weather_icon(st->days[i].icon, 0));
        if (st->days[i].has_min && st->days[i].has_max)
            snprintf(buf, sizeof(buf), "%d° / %d°", st->days[i].min_t, st->days[i].max_t);
        else snprintf(buf, sizeof(buf), "--° / --°");
        lv_label_set_text(g_wx_day_rng[i], buf);
    }

    if (st->ai_online) {
        snprintf(buf, sizeof(buf), "在线 · %s", st->ai_updated);
        lv_label_set_text(g_ai_pill, buf);
        ui_pill_set_role(g_ai_pill, UI_ROLE_ONLINE);
    } else {
        lv_label_set_text(g_ai_pill, "主机离线");
        ui_pill_set_role(g_ai_pill, UI_ROLE_OFFLINE);
    }
    for (int i = 0; i < 3; i++) {
        ui_set_quota_bar(g_ai_p5[i], g_ai_p5_lbl[i], st->pools[i].p5);
        ui_set_quota_bar(g_ai_pw[i], g_ai_pw_lbl[i], st->pools[i].pw);
    }
    snprintf(buf, sizeof(buf), "今日 Token  %s", st->today_tokens[0] ? st->today_tokens : "--");
    lv_label_set_text(g_ai_tok, buf);
    snprintf(buf, sizeof(buf), "%d 次", st->today_reqs);
    lv_label_set_text(g_ai_req, buf);
    const dash_ai_win_t *today = &st->win[0];
    ui_token_bar_set(g_ai_tokens, today->inp_n, today->out_n, today->cr_n, today->cw_n);

    if (strcmp(st->todo_freshness, "current") == 0) {
        snprintf(buf, sizeof(buf), "在线 · %d 项", st->todo_count);
        ui_pill_set_role(g_td_pill, UI_ROLE_ONLINE);
    } else if (strcmp(st->todo_freshness, "cached") == 0) {
        snprintf(buf, sizeof(buf), "已缓存 · %d 项", st->todo_count);
        ui_pill_set_role(g_td_pill, UI_ROLE_CACHED);
    } else {
        snprintf(buf, sizeof(buf), "离线");
        ui_pill_set_role(g_td_pill, UI_ROLE_OFFLINE);
    }
    lv_label_set_text(g_td_pill, buf);
    if (st->todo_shown > 0) lv_obj_add_flag(g_td_empty, LV_OBJ_FLAG_HIDDEN);
    else lv_obj_remove_flag(g_td_empty, LV_OBJ_FLAG_HIDDEN);
    for (int i = 0; i < 4; i++) {
        if (i < st->todo_shown) {
            lv_obj_remove_flag(g_td_div[i], LV_OBJ_FLAG_HIDDEN);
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
            lv_obj_add_flag(g_td_div[i], LV_OBJ_FLAG_HIDDEN);
            lv_obj_add_flag(g_td_row[i], LV_OBJ_FLAG_HIDDEN);
        }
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

    ui_pages_update(st);
}
