#include "ui_pages.h"
#include "ui_sprites.h"
#include "ui_theme.h"

#include <stdio.h>
#include <string.h>

static lv_event_cb_t g_back_cb;
static ui_page_t g_active = PAGE_HOME;
static const dash_state_t *g_last_st = NULL;

/* ---------- Todo overlay ---------- */
static lv_obj_t *g_td_ov, *g_td_pill, *g_td_list, *g_td_tabs[4];
static int g_td_filter = 0; /* 0=all, 1=work, 2=study, 3=project */
static uint32_t g_td_sig = 0;
static int g_td_has_sig = 0;

/* ---------- Weather overlay ---------- */
static lv_obj_t *g_wx_ov, *g_wx_title, *g_wx_pill, *g_wx_icon, *g_wx_temp, *g_wx_desc, *g_wx_meta, *g_wx_sun;
static lv_obj_t *g_wx_fc_lbl[5], *g_wx_fc_date[5], *g_wx_fc_ic[5], *g_wx_fc_desc[5], *g_wx_fc_rng[5], *g_wx_fc_rise[5], *g_wx_fc_set[5];
static lv_obj_t *g_wx_city_btns[DASH_MAX_CITIES];

/* ---------- AI overlay ---------- */
static lv_obj_t *g_ai_ov, *g_ai_status;
static lv_obj_t *g_ai_src[3], *g_ai_v5[3], *g_ai_b5[3], *g_ai_r5[3], *g_ai_vw[3], *g_ai_bw[3], *g_ai_rw[3];
static lv_obj_t *g_ai_tabs[3], *g_ai_kpi[3], *g_ai_leg[4], *g_ai_tools;
static lv_obj_t *g_ai_tokens, *g_ai_chart, *g_ai_no_daily, *g_ai_dates, *g_ai_day[DASH_MAX_DAILY];
static lv_chart_series_t *g_ai_daily_ser;
static lv_obj_t *g_ai_no_tools, *g_ai_tool_row[DASH_MAX_TOOLS], *g_ai_tool_name[DASH_MAX_TOOLS], *g_ai_tool_val[DASH_MAX_TOOLS];
static int g_ai_period = 0;

/* ---------- Device overlay ---------- */
static lv_obj_t *g_dv_ov, *g_dv_cpu_arc, *g_dv_cpu_lbl, *g_dv_ram_arc, *g_dv_ram_lbl, *g_dv_chart;
static lv_chart_series_t *g_dv_ser;
static lv_obj_t *g_dv_kv[6];

/* ---------- Calendar overlay ---------- */
static lv_obj_t *g_cal_ov, *g_cal_title;
static lv_obj_t *g_cal_cell[DASH_CAL_CELLS], *g_cal_num[DASH_CAL_CELLS], *g_cal_sub[DASH_CAL_CELLS], *g_cal_bdg[DASH_CAL_CELLS];
static char g_cal_iso[DASH_CAL_CELLS][16];
static lv_obj_t *g_cal_hym, *g_cal_hpill, *g_cal_hday, *g_cal_hwk, *g_cal_hlun, *g_cal_htag, *g_cal_due;
static lv_obj_t *g_cal_hname[4], *g_cal_hdate[4], *g_cal_hdays[4];

/* ---------- Settings drawer ---------- */
static lv_obj_t *g_backdrop, *g_drawer, *g_dr_br_lbl, *g_dr_slider;
static lv_obj_t *g_dr_night_cb, *g_dr_bat_cb, *g_dr_themes[DASH_MAX_THEMES];
static char g_dr_theme_names[DASH_MAX_THEMES][24];

/* ================================================================ */
/* Todo Overlay                                                     */
/* ================================================================ */
static void rebuild_todo_list(const dash_state_t *st) {
    lv_obj_clean(g_td_list);
    int shown = 0;
    for (int i = 0; i < st->todo_shown; i++) {
        const dash_todo_t *it = &st->todos[i];
        int is_proj = (strcmp(it->kind, "project") == 0);
        if (g_td_filter == 1 && strcmp(it->category, "work") != 0) continue;
        if (g_td_filter == 2 && strcmp(it->category, "study") != 0) continue;
        if (g_td_filter == 3 && !is_proj) continue;

        lv_obj_t *card = ui_panel_create(g_td_list, 0);
        lv_obj_set_size(card, LV_PCT(100), is_proj && it->subtask_cnt > 0 ? LV_SIZE_CONTENT : 58);
        lv_obj_set_style_pad_hor(card, 18, 0);
        lv_obj_set_style_pad_ver(card, 12, 0);
        lv_obj_set_flex_flow(card, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_style_pad_row(card, 6, 0);

        lv_obj_t *hdr = ui_row_create(card, LV_SIZE_CONTENT, 10);
        if (!is_proj) ui_checkbox_create(hdr, 0);
        lv_obj_t *title = ui_label_themed_create(hdr, it->title, g_f16, UI_COLOR_TEXT, 1);
        lv_obj_set_flex_grow(title, 1);
        lv_label_set_long_mode(title, LV_LABEL_LONG_WRAP);
        if (it->due[0]) {
            char db[32];
            snprintf(db, sizeof(db), "截止 %s", it->due);
            ui_label_themed_create(hdr, db, g_f14, UI_COLOR_MUTED, 0);
        }
        char btxt[40];
        if (is_proj || it->total_count > 0) snprintf(btxt, sizeof(btxt), "大任务 %d/%d", it->done_count, it->total_count);
        else snprintf(btxt, sizeof(btxt), "%s", strcmp(it->category, "study") == 0 ? "学习" : "工作");
        ui_pill_create(hdr, btxt, g_f14, (is_proj || it->total_count > 0) ? UI_ROLE_RESERVED : UI_ROLE_BADGE);

        if (is_proj && it->subtask_cnt > 0) {
            ui_rule_create(card);
            for (int s = 0; s < it->subtask_cnt && s < 6; s++) {
                lv_obj_t *sr = ui_row_create(card, LV_SIZE_CONTENT, 8);
                lv_obj_set_flex_align(sr, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
                ui_checkbox_create(sr, it->subtasks[s].done);
                lv_obj_t *sl = ui_label_themed_create(sr, it->subtasks[s].title, g_f14, it->subtasks[s].done ? UI_COLOR_MUTED : UI_COLOR_TEXT, 0);
                lv_obj_set_flex_grow(sl, 1);
                lv_label_set_long_mode(sl, LV_LABEL_LONG_DOT);
            }
        }
        shown++;
    }
    if (shown == 0) ui_label_themed_create(g_td_list, "暂无待办", g_f22, UI_COLOR_OVERLAY_TITLE, 0);
}

static void on_td_tab(lv_event_t *e) {
    g_td_filter = (int)(intptr_t)lv_event_get_user_data(e);
    for (int i = 0; i < 4; i++) ui_btn_set_variant(g_td_tabs[i], i == g_td_filter ? UI_BTN_TAB_ON : UI_BTN_TAB_OFF);
    if (g_last_st) rebuild_todo_list(g_last_st);
}

static void on_td_refresh(lv_event_t *e) {
    (void)e;
    dash_send_cmd("{\"cmd\":\"refresh_todos\"}");
}

static void build_todo_ov(lv_obj_t *scr) {
    lv_obj_t *hdr = NULL;
    g_td_ov = ui_overlay_shell_create(scr, "待办事项", g_back_cb, &hdr, NULL);
    g_td_pill = ui_pill_create(hdr, "离线", g_f14, UI_ROLE_OFFLINE);
    lv_obj_t *rbtn = ui_btn_create(hdr, "刷新", g_f14, 68, 32, UI_BTN_NORMAL);
    lv_obj_add_event_cb(rbtn, on_td_refresh, LV_EVENT_CLICKED, NULL);

    lv_obj_t *tabs = ui_row_create(g_td_ov, 36, 8);
    lv_obj_set_flex_align(tabs, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    const char *tn[4] = { "全部", "工作", "学习", "大任务" };
    for (int i = 0; i < 4; i++) {
        g_td_tabs[i] = ui_btn_create(tabs, tn[i], g_f16, 86, 34, i == 0 ? UI_BTN_TAB_ON : UI_BTN_TAB_OFF);
        lv_obj_add_event_cb(g_td_tabs[i], on_td_tab, LV_EVENT_CLICKED, (void *)(intptr_t)i);
    }

    g_td_list = lv_obj_create(g_td_ov);
    lv_obj_set_width(g_td_list, LV_PCT(100));
    lv_obj_set_flex_grow(g_td_list, 1);
    ui_style_overlay_apply(g_td_list);
    lv_obj_set_style_pad_all(g_td_list, 2, 0);
    lv_obj_set_flex_flow(g_td_list, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(g_td_list, 8, 0);
    lv_obj_set_scroll_dir(g_td_list, LV_DIR_VER);
}

/* ================================================================ */
/* Weather Overlay                                                  */
/* ================================================================ */
static void on_wx_refresh(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"refresh_weather\"}"); }

static void on_city_click(lv_event_t *e) {
    int idx = (int)(intptr_t)lv_event_get_user_data(e);
    if (!g_last_st || idx >= g_last_st->city_cnt) return;
    char cmd[128];
    snprintf(cmd, sizeof(cmd), "{\"cmd\":\"set_city\",\"city\":\"%s\",\"lat\":%.4f,\"lon\":%.4f}",
             g_last_st->cities[idx].name, g_last_st->cities[idx].lat, g_last_st->cities[idx].lon);
    dash_send_cmd(cmd);
}

static void build_weather_ov(lv_obj_t *scr) {
    lv_obj_t *hdr = NULL;
    g_wx_ov = ui_overlay_shell_create(scr, "天气预报", g_back_cb, &hdr, &g_wx_title);
    g_wx_pill = ui_pill_create(hdr, "更新中", g_f14, UI_ROLE_CACHED);
    lv_obj_t *ref = ui_btn_create(hdr, "立即刷新", g_f16, 106, 36, UI_BTN_ACTION);
    lv_obj_add_event_cb(ref, on_wx_refresh, LV_EVENT_CLICKED, NULL);

    lv_obj_t *hero = ui_panel_create(g_wx_ov, 0);
    lv_obj_set_size(hero, LV_PCT(100), 148);
    lv_obj_set_style_pad_all(hero, 18, 0);
    lv_obj_set_flex_flow(hero, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(hero, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_set_style_pad_column(hero, 24, 0);
    g_wx_icon = lv_image_create(hero);
    g_wx_temp = lv_image_create(hero);
    lv_obj_t *col = ui_col_create(hero, 6);
    lv_obj_set_flex_grow(col, 1);
    g_wx_desc = ui_label_themed_create(col, "读取中", g_f26, UI_COLOR_TEXT, 1);
    g_wx_meta = ui_label_themed_create(col, "体感 --° · 湿度 --% · 风速 -- km/h", g_f16, UI_COLOR_MUTED, 0);
    g_wx_sun = ui_label_themed_create(col, "日出 --:-- · 日落 --:--", g_f14, UI_COLOR_DIM, 0);

    lv_obj_t *strip = ui_row_create(g_wx_ov, 370, 10);
    for (int i = 0; i < 5; i++) {
        lv_obj_t *fc = ui_subcard_create(strip);
        lv_obj_set_height(fc, LV_PCT(100));
        lv_obj_set_flex_grow(fc, 1);
        lv_obj_set_style_pad_all(fc, 12, 0);
        lv_obj_set_flex_flow(fc, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_flex_align(fc, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
        g_wx_fc_lbl[i] = ui_label_themed_create(fc, "--", g_f18, UI_COLOR_MUTED, 1);
        g_wx_fc_date[i] = ui_label_themed_create(fc, "--/--", g_f14, UI_COLOR_DIM, 1);
        ui_rule_create(fc);
        g_wx_fc_ic[i] = lv_image_create(fc);
        g_wx_fc_desc[i] = ui_label_themed_create(fc, "--", g_f18, UI_COLOR_TEXT, 0);
        g_wx_fc_rng[i] = ui_label_themed_create(fc, "--° / --°", g_f18, UI_COLOR_SKY, 1);
        ui_rule_create(fc);
        g_wx_fc_rise[i] = ui_label_themed_create(fc, "日出 --:--", g_f14, UI_COLOR_AMBER, 0);
        g_wx_fc_set[i] = ui_label_themed_create(fc, "日落 --:--", g_f14, UI_COLOR_PURPLE, 0);
    }

    lv_obj_t *cc = ui_panel_create(g_wx_ov, 0);
    lv_obj_set_width(cc, LV_PCT(100));
    lv_obj_set_flex_grow(cc, 1);
    lv_obj_set_style_pad_all(cc, 16, 0);
    lv_obj_set_flex_flow(cc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(cc, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    ui_label_themed_create(cc, "快捷切换城市", g_f16, UI_COLOR_MUTED, 1);
    lv_obj_t *crow = ui_row_create(cc, 46, 10);
    const char *def_cities[6] = { "南通", "上海", "北京", "深圳", "杭州", "成都" };
    for (int i = 0; i < 6; i++) {
        g_wx_city_btns[i] = ui_btn_create(crow, def_cities[i], g_f16, 0, 42, UI_BTN_NORMAL);
        lv_obj_set_flex_grow(g_wx_city_btns[i], 1);
        lv_obj_add_event_cb(g_wx_city_btns[i], on_city_click, LV_EVENT_CLICKED, (void *)(intptr_t)i);
    }
}

/* ================================================================ */
/* AI Overlay                                                       */
/* ================================================================ */
static void update_ai_daily(const dash_ai_win_t *w) {
    int count = LV_CLAMP(0, w->daily_cnt, DASH_MAX_DAILY);
    lv_obj_set_flag(g_ai_no_daily, LV_OBJ_FLAG_HIDDEN, count > 0);
    lv_obj_set_flag(g_ai_chart, LV_OBJ_FLAG_HIDDEN, count == 0);
    lv_obj_set_flag(g_ai_dates, LV_OBJ_FLAG_HIDDEN, count == 0);
    if (count == 0) return;

    if (lv_chart_get_point_count(g_ai_chart) != (uint32_t)count)
        lv_chart_set_point_count(g_ai_chart, (uint32_t)count);
    int max_tokens = 10;
    for (int i = 0; i < count; i++) max_tokens = LV_MAX(max_tokens, w->daily[i].tokens_k);
    /* LVGL multiplies each value by the plot height in signed 32-bit arithmetic. */
    const int safe_max = INT32_MAX / 768;
    int scale = (max_tokens - 1) / safe_max + 1;
    lv_chart_set_axis_max_value(g_ai_chart, LV_CHART_AXIS_PRIMARY_Y, max_tokens / scale);
    for (int i = 0; i < DASH_MAX_DAILY; i++) {
        lv_obj_set_flag(g_ai_day[i], LV_OBJ_FLAG_HIDDEN, i >= count);
        if (i >= count) continue;
        int tokens = LV_MAX(0, w->daily[i].tokens_k);
        lv_chart_set_value_by_id(g_ai_chart, g_ai_daily_ser, i, tokens / scale);
        lv_label_set_text(g_ai_day[i], w->daily[i].label);
    }
    lv_chart_refresh(g_ai_chart);
}

static void update_ai_window(const dash_state_t *st) {
    const dash_ai_win_t *w = &st->win[g_ai_period];
    char buf[96];
    lv_label_set_text(g_ai_kpi[0], w->total_tokens[0] ? w->total_tokens : "--");
    snprintf(buf, sizeof(buf), "%d 次", w->requests);
    lv_label_set_text(g_ai_kpi[1], buf);
    lv_label_set_text(g_ai_kpi[2], w->cost[0] ? w->cost : "--");
    snprintf(buf, sizeof(buf), "输入 %s", w->input[0] ? w->input : "--"); lv_label_set_text(g_ai_leg[0], buf);
    snprintf(buf, sizeof(buf), "输出 %s", w->output[0] ? w->output : "--"); lv_label_set_text(g_ai_leg[1], buf);
    snprintf(buf, sizeof(buf), "缓读 %s", w->cache_read[0] ? w->cache_read : "--"); lv_label_set_text(g_ai_leg[2], buf);
    snprintf(buf, sizeof(buf), "缓写 %s", w->cache_write[0] ? w->cache_write : "--"); lv_label_set_text(g_ai_leg[3], buf);

    ui_token_bar_set(g_ai_tokens, w->inp_n, w->out_n, w->cr_n, w->cw_n);
    update_ai_daily(w);

    lv_obj_set_flag(g_ai_no_tools, LV_OBJ_FLAG_HIDDEN, w->tool_cnt != 0);
    for (int i = 0; i < DASH_MAX_TOOLS; i++) {
        lv_obj_set_flag(g_ai_tool_row[i], LV_OBJ_FLAG_HIDDEN, i >= w->tool_cnt);
        if (i >= w->tool_cnt) continue;
        lv_label_set_text(g_ai_tool_name[i], w->tools[i].name);
        lv_label_set_text_fmt(g_ai_tool_val[i], "%s · %d次", w->tools[i].tokens, w->tools[i].reqs);
    }
}

static void on_ai_tab(lv_event_t *e) {
    g_ai_period = (int)(intptr_t)lv_event_get_user_data(e);
    for (int i = 0; i < 3; i++) ui_btn_set_variant(g_ai_tabs[i], i == g_ai_period ? UI_BTN_TAB_ON : UI_BTN_TAB_OFF);
    if (g_last_st) update_ai_window(g_last_st);
}

static void build_ai_ov(lv_obj_t *scr) {
    lv_obj_t *hdr = NULL;
    g_ai_ov = ui_overlay_shell_create(scr, "AI 额度 & 用量明细", g_back_cb, &hdr, NULL);
    g_ai_status = ui_pill_create(hdr, "主机离线", g_f14, UI_ROLE_OFFLINE);

    lv_obj_t *prow = ui_row_create(g_ai_ov, 260, 10);
    const char *pnames[3] = { "Gemini", "Claude & GPT", "Codex" };
    for (int i = 0; i < 3; i++) {
        lv_obj_t *pc = ui_panel_create(prow, 0);
        lv_obj_set_height(pc, LV_PCT(100));
        lv_obj_set_flex_grow(pc, 1);
        lv_obj_set_style_pad_all(pc, 18, 0);
        lv_obj_set_flex_flow(pc, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_flex_align(pc, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
        lv_obj_t *ph = ui_row_create(pc, LV_SIZE_CONTENT, 6);
        ui_label_themed_create(ph, pnames[i], g_f18, UI_COLOR_TEXT, 1);
        g_ai_src[i] = ui_label_themed_create(ph, "--", g_f14, UI_COLOR_DIM, 0);

        lv_obj_t *r5 = ui_row_create(pc, LV_SIZE_CONTENT, 6);
        ui_label_themed_create(r5, "5 小时剩余", g_f14, UI_COLOR_MUTED, 0);
        g_ai_v5[i] = ui_label_themed_create(r5, "--%", g_f18, UI_COLOR_TEXT, 1);
        g_ai_b5[i] = ui_bar_create(pc, LV_PCT(100), 16, UI_COLOR_GREEN);
        g_ai_r5[i] = ui_label_themed_create(pc, "重置时间: --", g_f14, UI_COLOR_DIM, 0);

        lv_obj_t *rw = ui_row_create(pc, LV_SIZE_CONTENT, 6);
        ui_label_themed_create(rw, "每周剩余", g_f14, UI_COLOR_MUTED, 0);
        g_ai_vw[i] = ui_label_themed_create(rw, "--%", g_f18, UI_COLOR_TEXT, 1);
        g_ai_bw[i] = ui_bar_create(pc, LV_PCT(100), 16, UI_COLOR_GREEN);
        g_ai_rw[i] = ui_label_themed_create(pc, "重置时间: --", g_f14, UI_COLOR_DIM, 0);
    }

    lv_obj_t *tc = ui_panel_create(g_ai_ov, 0);
    lv_obj_set_width(tc, LV_PCT(100));
    lv_obj_set_flex_grow(tc, 1);
    lv_obj_set_style_pad_all(tc, 18, 0);
    lv_obj_set_flex_flow(tc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(tc, 12, 0);

    lv_obj_t *tr = ui_row_create(tc, 36, 8);
    ui_label_themed_create(tr, "Token 用量统计", g_f18, UI_COLOR_TEXT, 1);
    lv_obj_t *tbtns = ui_row_create(tr, 36, 6);
    lv_obj_set_width(tbtns, LV_SIZE_CONTENT);
    const char *tl[3] = { "今日", "7 天", "30 天" };
    for (int i = 0; i < 3; i++) {
        g_ai_tabs[i] = ui_btn_create(tbtns, tl[i], g_f14, 72, 32, i == 0 ? UI_BTN_TAB_ON : UI_BTN_TAB_OFF);
        lv_obj_add_event_cb(g_ai_tabs[i], on_ai_tab, LV_EVENT_CLICKED, (void *)(intptr_t)i);
    }

    lv_obj_t *krow = ui_row_create(tc, 72, 10);
    const char *kn[3] = { "总 Token", "请求次数", "估算费用" };
    for (int i = 0; i < 3; i++) {
        lv_obj_t *kc = ui_subcard_create(krow);
        lv_obj_set_height(kc, LV_PCT(100));
        lv_obj_set_flex_grow(kc, 1);
        lv_obj_set_style_pad_all(kc, 10, 0);
        lv_obj_set_flex_flow(kc, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_flex_align(kc, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
        ui_label_themed_create(kc, kn[i], g_f14, UI_COLOR_MUTED, 0);
        g_ai_kpi[i] = ui_label_themed_create(kc, "--", g_f22, UI_COLOR_TEXT, 1);
    }

    lv_obj_t *lrow = ui_row_create(tc, LV_SIZE_CONTENT, 12);
    for (int i = 0; i < 4; i++) {
        lv_obj_t *leg = ui_row_create(lrow, LV_SIZE_CONTENT, 6);
        lv_obj_set_width(leg, LV_SIZE_CONTENT);
        ui_token_key_create(leg, i);
        g_ai_leg[i] = ui_label_themed_create(leg, "--", g_f14, UI_COLOR_MUTED, 0);
    }
    g_ai_tokens = ui_token_bar_create(tc, LV_PCT(100), 14);
    ui_rule_create(tc);

    lv_obj_t *bottom = ui_row_create(tc, 0, 12);
    lv_obj_set_flex_grow(bottom, 1);
    lv_obj_t *daily = ui_col_create(bottom, 3);
    lv_obj_set_height(daily, LV_PCT(100));
    lv_obj_set_flex_grow(daily, 6);
    lv_obj_set_flex_align(daily, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    g_ai_chart = lv_chart_create(daily);
    lv_obj_set_width(g_ai_chart, LV_PCT(100));
    lv_obj_set_flex_grow(g_ai_chart, 1);
    lv_obj_clear_flag(g_ai_chart, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    lv_chart_set_type(g_ai_chart, LV_CHART_TYPE_BAR);
    lv_chart_set_axis_range(g_ai_chart, LV_CHART_AXIS_PRIMARY_Y, 0, 10);
    lv_chart_set_div_line_count(g_ai_chart, 4, 0);
    ui_style_chart_apply(g_ai_chart);
    g_ai_daily_ser = lv_chart_add_series(g_ai_chart, lv_color_hex(g_theme.sky), LV_CHART_AXIS_PRIMARY_Y);

    g_ai_dates = ui_row_create(daily, 18, 0);
    lv_obj_set_style_pad_hor(g_ai_dates, 6, LV_PART_MAIN);
    for (int i = 0; i < DASH_MAX_DAILY; i++) {
        g_ai_day[i] = ui_label_themed_create(g_ai_dates, "", g_f14, UI_COLOR_MUTED, 0);
        lv_obj_set_flex_grow(g_ai_day[i], 1);
        lv_obj_set_style_text_align(g_ai_day[i], LV_TEXT_ALIGN_CENTER, LV_PART_MAIN);
        lv_label_set_long_mode(g_ai_day[i], LV_LABEL_LONG_MODE_CLIP);
    }

    g_ai_no_daily = ui_label_themed_create(daily, "暂无日分布数据", g_f14, UI_COLOR_DIM, 0);
    lv_obj_add_flag(g_ai_chart, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(g_ai_dates, LV_OBJ_FLAG_HIDDEN);

    g_ai_tools = ui_col_create(bottom, 3);
    lv_obj_set_height(g_ai_tools, LV_PCT(100));
    lv_obj_set_flex_grow(g_ai_tools, 4);
    g_ai_no_tools = ui_label_themed_create(g_ai_tools, "暂无工具分布明细", g_f14, UI_COLOR_DIM, 0);
    for (int i = 0; i < DASH_MAX_TOOLS; i++) {
        lv_obj_t *r = ui_row_create(g_ai_tools, 24, 8);
        g_ai_tool_row[i] = r;
        g_ai_tool_name[i] = ui_label_themed_create(r, "", g_f14, UI_COLOR_TEXT, 0);
        lv_obj_set_flex_grow(g_ai_tool_name[i], 1);
        lv_label_set_long_mode(g_ai_tool_name[i], LV_LABEL_LONG_MODE_DOTS);
        g_ai_tool_val[i] = ui_label_themed_create(r, "", g_f14, UI_COLOR_MUTED, 0);
        lv_obj_add_flag(r, LV_OBJ_FLAG_HIDDEN);
    }
}

/* ================================================================ */
/* Device Overlay                                                   */
/* ================================================================ */
static void build_device_ov(lv_obj_t *scr) {
    g_dv_ov = ui_overlay_shell_create(scr, "本机状态与趋势", g_back_cb, NULL, NULL);

    lv_obj_t *top = ui_row_create(g_dv_ov, 360, 10);
    lv_obj_t *gc = ui_panel_create(top, 0);
    lv_obj_set_height(gc, LV_PCT(100));
    lv_obj_set_flex_grow(gc, 4);
    lv_obj_set_style_pad_all(gc, 18, 0);
    lv_obj_set_flex_flow(gc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(gc, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START);
    ui_label_themed_create(gc, "实时资源占用", g_f18, UI_COLOR_TEXT, 1);
    lv_obj_t *arcs = ui_row_create(gc, 240, 20);
    lv_obj_set_flex_align(arcs, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

    for (int i = 0; i < 2; i++) {
        lv_obj_t *a = lv_arc_create(arcs);
        lv_obj_set_size(a, 150, 150);
        lv_arc_set_range(a, 0, 100);
        lv_arc_set_bg_angles(a, 0, 360);
        lv_arc_set_rotation(a, 270);
        lv_obj_remove_style(a, NULL, LV_PART_KNOB);
        lv_obj_clear_flag(a, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_set_style_arc_color(a, lv_color_hex(g_theme.track), LV_PART_MAIN);
        lv_obj_set_style_arc_color(a, lv_color_hex(i == 0 ? g_theme.red : g_theme.purple), LV_PART_INDICATOR);
        lv_obj_set_style_arc_width(a, 16, LV_PART_MAIN);
        lv_obj_set_style_arc_width(a, 16, LV_PART_INDICATOR);
        lv_obj_t *lbl = ui_label_themed_create(a, i == 0 ? "CPU\n--" : "RAM\n--", g_f18, UI_COLOR_TEXT, 1);
        lv_obj_set_style_text_align(lbl, LV_TEXT_ALIGN_CENTER, 0);
        lv_obj_center(lbl);
        if (i == 0) { g_dv_cpu_arc = a; g_dv_cpu_lbl = lbl; }
        else { g_dv_ram_arc = a; g_dv_ram_lbl = lbl; }
    }

    lv_obj_t *cc = ui_panel_create(top, 0);
    lv_obj_set_height(cc, LV_PCT(100));
    lv_obj_set_flex_grow(cc, 6);
    lv_obj_set_style_pad_all(cc, 18, 0);
    lv_obj_set_flex_flow(cc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(cc, 10, 0);
    ui_label_themed_create(cc, "CPU 历史趋势（最近 28 次采样）", g_f18, UI_COLOR_TEXT, 1);
    g_dv_chart = lv_chart_create(cc);
    lv_obj_set_width(g_dv_chart, LV_PCT(100));
    lv_obj_set_flex_grow(g_dv_chart, 1);
    lv_chart_set_type(g_dv_chart, LV_CHART_TYPE_LINE);
    lv_chart_set_range(g_dv_chart, LV_CHART_AXIS_PRIMARY_Y, 0, 100);
    lv_chart_set_point_count(g_dv_chart, DASH_CPU_HIST);
    ui_style_chart_apply(g_dv_chart);
    g_dv_ser = lv_chart_add_series(g_dv_chart, lv_color_hex(g_theme.red), LV_CHART_AXIS_PRIMARY_Y);

    lv_obj_t *hw = ui_panel_create(g_dv_ov, 0);
    lv_obj_set_width(hw, LV_PCT(100));
    lv_obj_set_flex_grow(hw, 1);
    lv_obj_set_style_pad_all(hw, 18, 0);
    lv_obj_set_flex_flow(hw, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(hw, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    ui_label_themed_create(hw, "硬件与电池保护", g_f18, UI_COLOR_TEXT, 1);
    const char *kn[6] = { "供电状态", "电池电压", "充电循环", "充电阈值", "内存占用", "剩余存储" };
    for (int r = 0; r < 2; r++) {
        lv_obj_t *rw = ui_row_create(hw, 96, 10);
        for (int c = 0; c < 3; c++) {
            int i = r * 3 + c;
            lv_obj_t *k = ui_subcard_create(rw);
            lv_obj_set_height(k, LV_PCT(100));
            lv_obj_set_flex_grow(k, 1);
            lv_obj_set_style_pad_all(k, 14, 0);
            lv_obj_set_flex_flow(k, LV_FLEX_FLOW_COLUMN);
            lv_obj_set_flex_align(k, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
            ui_label_themed_create(k, kn[i], g_f14, UI_COLOR_MUTED, 0);
            g_dv_kv[i] = ui_label_themed_create(k, "--", g_f22, UI_COLOR_TEXT, 1);
        }
    }
}

/* ================================================================ */
/* Calendar Overlay                                                 */
/* ================================================================ */
static void on_cal_prev(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"cal_shift\",\"delta\":-1}"); }
static void on_cal_next(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"cal_shift\",\"delta\":1}"); }
static void on_cal_today(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"cal_today\"}"); }
static void on_cal_cell(lv_event_t *e) {
    int i = (int)(intptr_t)lv_event_get_user_data(e);
    if (i < 0 || i >= DASH_CAL_CELLS || !g_cal_iso[i][0]) return;
    char cmd[64];
    snprintf(cmd, sizeof(cmd), "{\"cmd\":\"cal_select\",\"iso\":\"%s\"}", g_cal_iso[i]);
    dash_send_cmd(cmd);
}

static void build_calendar_ov(lv_obj_t *scr) {
    lv_obj_t *hdr = NULL;
    g_cal_ov = ui_overlay_shell_create(scr, "日历", g_back_cb, &hdr, &g_cal_title);
    lv_obj_t *bp = ui_btn_create(hdr, "< 上月", g_f14, 82, 34, UI_BTN_NORMAL);
    lv_obj_add_event_cb(bp, on_cal_prev, LV_EVENT_CLICKED, NULL);
    lv_obj_t *bt = ui_btn_create(hdr, "回到今天", g_f14, 96, 34, UI_BTN_ACTION);
    lv_obj_add_event_cb(bt, on_cal_today, LV_EVENT_CLICKED, NULL);
    lv_obj_t *bn = ui_btn_create(hdr, "下月 >", g_f14, 82, 34, UI_BTN_NORMAL);
    lv_obj_add_event_cb(bn, on_cal_next, LV_EVENT_CLICKED, NULL);

    lv_obj_t *body = ui_row_create(g_cal_ov, LV_PCT(100), 10);
    lv_obj_set_flex_grow(body, 1);

    /* Left 6x7 grid */
    lv_obj_t *gc = ui_panel_create(body, 0);
    lv_obj_set_height(gc, LV_PCT(100));
    lv_obj_set_flex_grow(gc, 7);
    lv_obj_set_style_pad_all(gc, 14, 0);
    lv_obj_set_flex_flow(gc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(gc, 6, 0);

    lv_obj_t *wk = ui_row_create(gc, 24, 4);
    const char *wkn[7] = { "周一", "周二", "周三", "周四", "周五", "周六", "周日" };
    for (int i = 0; i < 7; i++) {
        lv_obj_t *wl = ui_label_themed_create(wk, wkn[i], g_f14, i >= 5 ? UI_COLOR_AMBER : UI_COLOR_MUTED, 1);
        lv_obj_set_flex_grow(wl, 1);
        lv_obj_set_style_text_align(wl, LV_TEXT_ALIGN_CENTER, 0);
    }

    for (int r = 0; r < 6; r++) {
        lv_obj_t *row = ui_row_create(gc, 0, 4);
        lv_obj_set_flex_grow(row, 1);
        for (int c = 0; c < 7; c++) {
            int i = r * 7 + c;
            lv_obj_t *cell = ui_subcard_create(row);
            lv_obj_set_height(cell, LV_PCT(100));
            lv_obj_set_flex_grow(cell, 1);
            lv_obj_set_style_pad_all(cell, 4, 0);
            lv_obj_add_flag(cell, LV_OBJ_FLAG_CLICKABLE);
            lv_obj_add_event_cb(cell, on_cal_cell, LV_EVENT_CLICKED, (void *)(intptr_t)i);
            g_cal_cell[i] = cell;
            g_cal_num[i] = ui_label_themed_create(cell, "", g_f22, UI_COLOR_TEXT, 1);
            lv_obj_align(g_cal_num[i], LV_ALIGN_TOP_MID, 0, 12);
            g_cal_sub[i] = ui_label_themed_create(cell, "", g_f14, UI_COLOR_MUTED, 0);
            lv_obj_align(g_cal_sub[i], LV_ALIGN_BOTTOM_MID, 0, -4);
            g_cal_bdg[i] = ui_label_themed_create(cell, "", g_f14, UI_COLOR_GREEN, 1);
            lv_obj_align(g_cal_bdg[i], LV_ALIGN_TOP_RIGHT, -2, 0);
        }
    }

    /* Right sidebar */
    lv_obj_t *side = ui_col_create(body, 10);
    lv_obj_set_height(side, LV_PCT(100));
    lv_obj_set_flex_grow(side, 3);

    lv_obj_t *hc = ui_panel_create(side, 0);
    lv_obj_set_width(hc, LV_PCT(100));
    lv_obj_set_flex_grow(hc, 4);
    lv_obj_set_style_pad_all(hc, 16, 0);
    lv_obj_set_flex_flow(hc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(hc, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_t *ht = ui_row_create(hc, LV_SIZE_CONTENT, 6);
    g_cal_hym = ui_label_themed_create(ht, "", g_f14, UI_COLOR_MUTED, 0);
    g_cal_hpill = ui_pill_create(ht, "今天", g_f14, UI_ROLE_ONLINE);
    g_cal_hday = ui_label_themed_create(hc, "--", g_f26, UI_COLOR_SKY, 1);
    g_cal_hwk = ui_label_themed_create(hc, "--", g_f18, UI_COLOR_TEXT, 1);
    g_cal_hlun = ui_label_themed_create(hc, "--", g_f16, UI_COLOR_AMBER, 0);
    g_cal_htag = ui_label_themed_create(hc, "", g_f14, UI_COLOR_GREEN, 0);

    lv_obj_t *tc = ui_panel_create(side, 0);
    lv_obj_set_width(tc, LV_PCT(100));
    lv_obj_set_flex_grow(tc, 2);
    lv_obj_set_style_pad_all(tc, 14, 0);
    lv_obj_set_flex_flow(tc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(tc, 6, 0);
    ui_label_themed_create(tc, "当日截止待办", g_f16, UI_COLOR_TEXT, 1);
    g_cal_due = ui_label_themed_create(tc, "当日无截止待办", g_f14, UI_COLOR_MUTED, 0);
    lv_label_set_long_mode(g_cal_due, LV_LABEL_LONG_WRAP);

    lv_obj_t *fc = ui_panel_create(side, 0);
    lv_obj_set_width(fc, LV_PCT(100));
    lv_obj_set_flex_grow(fc, 4);
    lv_obj_set_style_pad_all(fc, 14, 0);
    lv_obj_set_flex_flow(fc, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(fc, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    ui_label_themed_create(fc, "近期节日倒计时", g_f16, UI_COLOR_TEXT, 1);
    for (int i = 0; i < 4; i++) {
        lv_obj_t *hr = ui_row_create(fc, LV_SIZE_CONTENT, 6);
        g_cal_hname[i] = ui_label_themed_create(hr, "", g_f14, UI_COLOR_TEXT, 0);
        lv_obj_set_flex_grow(g_cal_hname[i], 1);
        g_cal_hdate[i] = ui_label_themed_create(hr, "", g_f14, UI_COLOR_MUTED, 0);
        g_cal_hdays[i] = ui_label_themed_create(hr, "", g_f14, UI_COLOR_SKY, 1);
    }
}

/* ================================================================ */
/* Settings Drawer                                                  */
/* ================================================================ */
static void on_dr_close(lv_event_t *e) { (void)e; ui_drawer_close(); }
static void on_dr_theme(lv_event_t *e) {
    int i = (int)(intptr_t)lv_event_get_user_data(e);
    if (!g_dr_theme_names[i][0]) return;
    char cmd[64];
    snprintf(cmd, sizeof(cmd), "{\"cmd\":\"set_theme\",\"theme\":\"%s\"}", g_dr_theme_names[i]);
    dash_send_cmd(cmd);
}
static void on_dr_br(lv_event_t *e) {
    static uint32_t last_send = 0;
    static int last_v = -1;
    int v = (int)lv_slider_get_value(lv_event_get_target(e));
    char b[48];
    snprintf(b, sizeof(b), "日间亮度：%d%%", v);
    lv_label_set_text(g_dr_br_lbl, b);
    lv_event_code_t code = lv_event_get_code(e);
    uint32_t now = lv_tick_get();
    if (code == LV_EVENT_RELEASED || (code == LV_EVENT_VALUE_CHANGED && v != last_v && now - last_send >= 80u)) {
        last_send = now;
        last_v = v;
        snprintf(b, sizeof(b), "{\"cmd\":\"set_brightness\",\"pct\":%d}", v);
        dash_send_cmd(b);
    }
}
static void on_dr_night(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"toggle_night_dim\"}"); }
static void on_dr_bat(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"toggle_battery_limit\"}"); }
static void on_dr_sleep(lv_event_t *e) { (void)e; dash_send_cmd("{\"cmd\":\"sleep_toggle\"}"); ui_drawer_close(); }

static void build_drawer(lv_obj_t *scr) {
    g_backdrop = lv_obj_create(scr);
    lv_obj_set_size(g_backdrop, 1024, 768);
    lv_obj_set_pos(g_backdrop, 0, 0);
    lv_obj_set_style_bg_color(g_backdrop, lv_color_hex(0x000000), 0);
    lv_obj_set_style_bg_opa(g_backdrop, 145, 0);
    lv_obj_set_style_border_width(g_backdrop, 0, 0);
    lv_obj_add_event_cb(g_backdrop, on_dr_close, LV_EVENT_CLICKED, NULL);
    lv_obj_add_flag(g_backdrop, LV_OBJ_FLAG_HIDDEN);

    g_drawer = lv_obj_create(scr);
    lv_obj_set_size(g_drawer, 450, 768);
    lv_obj_set_pos(g_drawer, 574, 0);
    ui_style_drawer_apply(g_drawer);
    lv_obj_set_style_pad_all(g_drawer, 16, 0);
    lv_obj_set_flex_flow(g_drawer, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(g_drawer, 12, 0);
    lv_obj_clear_flag(g_drawer, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t *hdr = ui_row_create(g_drawer, 44, 8);
    ui_label_themed_create(hdr, "系统设置", g_f22, UI_COLOR_TEXT, 1);
    lv_obj_t *done = ui_btn_create(hdr, "完成", g_f16, 82, 36, UI_BTN_ACTION);
    lv_obj_add_event_cb(done, on_dr_close, LV_EVENT_CLICKED, NULL);

    /* Theme picker */
    lv_obj_t *ts = ui_panel_create(g_drawer, 0);
    lv_obj_set_size(ts, LV_PCT(100), 258);
    lv_obj_set_style_pad_all(ts, 14, 0);
    lv_obj_set_flex_flow(ts, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(ts, 8, 0);
    ui_label_themed_create(ts, "主题风格（与 PyQt 共享色板）", g_f16, UI_COLOR_TEXT, 1);
    for (int r = 0; r < 5; r++) {
        lv_obj_t *rw = ui_row_create(ts, 36, 8);
        for (int c = 0; c < 2; c++) {
            int i = r * 2 + c;
            g_dr_themes[i] = ui_btn_create(rw, "", g_f14, 0, 34, UI_BTN_NORMAL);
            lv_obj_set_flex_grow(g_dr_themes[i], 1);
            lv_obj_add_event_cb(g_dr_themes[i], on_dr_theme, LV_EVENT_CLICKED, (void *)(intptr_t)i);
        }
    }

    /* Brightness */
    lv_obj_t *bs = ui_panel_create(g_drawer, 0);
    lv_obj_set_size(bs, LV_PCT(100), 96);
    lv_obj_set_style_pad_all(bs, 16, 0);
    lv_obj_set_flex_flow(bs, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(bs, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    g_dr_br_lbl = ui_label_themed_create(bs, "日间亮度：55%", g_f16, UI_COLOR_TEXT, 1);
    g_dr_slider = lv_slider_create(bs);
    ui_style_slider_apply(g_dr_slider);
    lv_obj_set_size(g_dr_slider, LV_PCT(100), 16);
    lv_slider_set_range(g_dr_slider, 20, 100);
    lv_obj_add_event_cb(g_dr_slider, on_dr_br, LV_EVENT_VALUE_CHANGED, NULL);
    lv_obj_add_event_cb(g_dr_slider, on_dr_br, LV_EVENT_RELEASED, NULL);

    /* Toggles */
    lv_obj_t *os = ui_panel_create(g_drawer, 0);
    lv_obj_set_size(os, LV_PCT(100), 120);
    lv_obj_set_style_pad_all(os, 16, 0);
    lv_obj_set_flex_flow(os, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(os, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_t *nr = ui_row_create(os, 32, 8);
    ui_label_themed_create(nr, "夜间降亮 (18:00-07:00 20%)", g_f14, UI_COLOR_TEXT, 0);
    g_dr_night_cb = ui_btn_create(nr, "开", g_f14, 60, 28, UI_BTN_TAB_ON);
    lv_obj_add_event_cb(g_dr_night_cb, on_dr_night, LV_EVENT_CLICKED, NULL);
    ui_rule_create(os);
    lv_obj_t *br = ui_row_create(os, 32, 8);
    ui_label_themed_create(br, "电池保护 (78% -> 80%)", g_f14, UI_COLOR_TEXT, 0);
    g_dr_bat_cb = ui_btn_create(br, "开", g_f14, 60, 28, UI_BTN_TAB_ON);
    lv_obj_add_event_cb(g_dr_bat_cb, on_dr_bat, LV_EVENT_CLICKED, NULL);

    lv_obj_t *slp = ui_btn_create(g_drawer, "立即息屏", g_f18, LV_PCT(100), 46, UI_BTN_NORMAL);
    lv_obj_add_event_cb(slp, on_dr_sleep, LV_EVENT_CLICKED, NULL);

    lv_obj_add_flag(g_drawer, LV_OBJ_FLAG_HIDDEN);
}

/* ================================================================ */
/* Public API                                                       */
/* ================================================================ */
void ui_pages_init(lv_obj_t *scr, lv_event_cb_t back_cb) {
    g_back_cb = back_cb;
    build_todo_ov(scr);
    build_weather_ov(scr);
    build_ai_ov(scr);
    build_device_ov(scr);
    build_calendar_ov(scr);
    build_drawer(scr);
}

void ui_pages_hide_all(void) {
    g_active = PAGE_HOME;
    lv_obj_add_flag(g_td_ov, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(g_wx_ov, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(g_ai_ov, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(g_dv_ov, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(g_cal_ov, LV_OBJ_FLAG_HIDDEN);
}

void ui_pages_show(ui_page_t page, const dash_state_t *st) {
    ui_pages_hide_all();
    g_active = page;
    if (page == PAGE_TODO) lv_obj_remove_flag(g_td_ov, LV_OBJ_FLAG_HIDDEN);
    else if (page == PAGE_WEATHER) lv_obj_remove_flag(g_wx_ov, LV_OBJ_FLAG_HIDDEN);
    else if (page == PAGE_AI) lv_obj_remove_flag(g_ai_ov, LV_OBJ_FLAG_HIDDEN);
    else if (page == PAGE_DEVICE) lv_obj_remove_flag(g_dv_ov, LV_OBJ_FLAG_HIDDEN);
    else if (page == PAGE_CALENDAR) lv_obj_remove_flag(g_cal_ov, LV_OBJ_FLAG_HIDDEN);
    if (st) ui_pages_update(st);
}

void ui_drawer_open(const dash_state_t *st) {
    lv_obj_remove_flag(g_backdrop, LV_OBJ_FLAG_HIDDEN);
    lv_obj_remove_flag(g_drawer, LV_OBJ_FLAG_HIDDEN);
    if (st) ui_pages_update(st);
}

void ui_drawer_close(void) {
    lv_obj_add_flag(g_backdrop, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(g_drawer, LV_OBJ_FLAG_HIDDEN);
}

static void update_calendar_cell(int i, const dash_cal_cell_t *c) {
    uint32_t bg = c->in_month ? g_theme.inner : g_theme.bg;
    uint32_t bd = g_theme.border;
    int bw = 1;
    if (g_theme.kind == UI_STYLE_STARDEW) {
        bg = c->is_selected ? g_theme.card : (c->is_today ? 0xFFE484 : (c->in_month ? g_theme.inner : 0xE6B46A));
        bd = c->is_selected ? g_theme.red : (c->is_today ? g_theme.border : (c->in_month ? g_theme.track : 0xC88A44));
        bw = c->is_selected ? 3 : 2;
    } else {
        if (c->is_today) {
            bg = ui_theme_tint(g_theme.card, g_theme.sky, c->is_selected ? 46 : 31);
            bd = g_theme.sky;
        } else if (c->is_selected) {
            bg = ui_theme_tint(g_theme.card, g_theme.purple, 31);
        }
        if (c->is_selected) bd = g_theme.purple;
    }
    ui_subcard_set_colors(g_cal_cell[i], bg, bd, bw);

    ui_color_role_t day = c->is_today ? UI_COLOR_SKY : !c->in_month ? UI_COLOR_DIM :
                          c->is_weekend ? UI_COLOR_AMBER : UI_COLOR_TEXT;
    ui_color_role_t sub = UI_COLOR_MUTED;
    if (strcmp(c->sub_kind, "holiday") == 0) sub = UI_COLOR_RED;
    else if (strcmp(c->sub_kind, "term") == 0) sub = UI_COLOR_GREEN;
    else if (!c->in_month) sub = UI_COLOR_DIM;

    lv_label_set_text_fmt(g_cal_num[i], "%d", c->day);
    ui_label_set_role(g_cal_num[i], day);
    lv_label_set_text(g_cal_sub[i], c->subtitle);
    ui_label_set_role(g_cal_sub[i], sub);
    lv_label_set_text(g_cal_bdg[i], c->badge);
}

static uint32_t fnv1a_bytes(uint32_t h, const void *data, size_t n) {
    const uint8_t *p = (const uint8_t *)data;
    for (size_t i = 0; i < n; i++) {
        h ^= p[i];
        h *= 16777619u;
    }
    return h;
}

static uint32_t fnv1a_str(uint32_t h, const char *s) {
    return fnv1a_bytes(h, s, strlen(s) + 1);
}

static uint32_t calc_todo_sig(const dash_state_t *st) {
    uint32_t h = 2166136261u;
    h = fnv1a_bytes(h, &st->todo_count, sizeof(st->todo_count));
    h = fnv1a_bytes(h, &st->todo_shown, sizeof(st->todo_shown));
    for (int i = 0; i < st->todo_shown; i++) {
        const dash_todo_t *it = &st->todos[i];
        h = fnv1a_str(h, it->title);
        h = fnv1a_str(h, it->kind);
        h = fnv1a_str(h, it->category);
        h = fnv1a_str(h, it->due);
        h = fnv1a_bytes(h, &it->done_count, sizeof(it->done_count));
        h = fnv1a_bytes(h, &it->total_count, sizeof(it->total_count));
        h = fnv1a_bytes(h, &it->subtask_cnt, sizeof(it->subtask_cnt));
        for (int s = 0; s < it->subtask_cnt && s < 6; s++) {
            h = fnv1a_str(h, it->subtasks[s].title);
            h = fnv1a_bytes(h, &it->subtasks[s].done, sizeof(it->subtasks[s].done));
        }
    }
    return h;
}

ui_page_t ui_pages_active(void) {
    return g_active;
}

int ui_pages_is_scrolling(void) {
    return (g_active == PAGE_TODO && g_td_list && lv_obj_is_scrolling(g_td_list)) ? 1 : 0;
}

void ui_pages_update(const dash_state_t *st) {
    g_last_st = st;
    char buf[160];

    /* Todo */
    if (g_active == PAGE_TODO) {
        if (strcmp(st->todo_freshness, "current") == 0) {
            if (st->todo_updated[0])
                snprintf(buf, sizeof(buf), "在线 · %s · %d 项", st->todo_updated, st->todo_count);
            else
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
        uint32_t sig = calc_todo_sig(st);
        if (!g_td_has_sig || sig != g_td_sig) { g_td_has_sig = 1; g_td_sig = sig; rebuild_todo_list(st); }
    }

    /* Weather */
    if (g_active == PAGE_WEATHER) {
        snprintf(buf, sizeof(buf), "天气预报 · %s", st->city[0] ? st->city : "南通");
        lv_label_set_text(g_wx_title, buf);
        if (strcmp(st->wx_freshness, "current") == 0) {
            snprintf(buf, sizeof(buf), "实时 · %s", st->wx_updated);
            lv_label_set_text(g_wx_pill, buf);
            ui_pill_set_role(g_wx_pill, UI_ROLE_ONLINE);
        } else {
            lv_label_set_text(g_wx_pill, "更新中");
            ui_pill_set_role(g_wx_pill, UI_ROLE_CACHED);
        }
        lv_image_set_src(g_wx_icon, ui_weather_icon(st->wx_icon, 1));
        if (st->has_temp) snprintf(buf, sizeof(buf), "%dd", st->temp); else snprintf(buf, sizeof(buf), "--d");
        ui_theme_digits_set(g_wx_temp, 3, buf, UI_COLOR_TEXT);
        lv_label_set_text(g_wx_desc, st->wx_desc[0] ? st->wx_desc : "读取中");
        snprintf(buf, sizeof(buf), "体感 %s° · 湿度 %s%% · 风速 %s km/h", st->feels, st->humidity, st->wind);
        lv_label_set_text(g_wx_meta, buf);
        snprintf(buf, sizeof(buf), "日出 %s · 日落 %s", st->sunrise, st->sunset);
        lv_label_set_text(g_wx_sun, buf);
        for (int i = 0; i < 5; i++) {
            lv_label_set_text(g_wx_fc_lbl[i], st->days[i].label[0] ? st->days[i].label : "--");
            lv_label_set_text(g_wx_fc_date[i], st->days[i].date[0] ? st->days[i].date : "--/--");
            lv_image_set_src(g_wx_fc_ic[i], ui_weather_icon(st->days[i].icon, 1));
            lv_label_set_text(g_wx_fc_desc[i], st->days[i].desc[0] ? st->days[i].desc : "--");
            if (st->days[i].has_min && st->days[i].has_max)
                snprintf(buf, sizeof(buf), "%d° / %d°", st->days[i].min_t, st->days[i].max_t);
            else snprintf(buf, sizeof(buf), "--° / --°");
            lv_label_set_text(g_wx_fc_rng[i], buf);
            snprintf(buf, sizeof(buf), "日出 %s", st->days[i].sunrise[0] ? st->days[i].sunrise : "--:--");
            lv_label_set_text(g_wx_fc_rise[i], buf);
            snprintf(buf, sizeof(buf), "日落 %s", st->days[i].sunset[0] ? st->days[i].sunset : "--:--");
            lv_label_set_text(g_wx_fc_set[i], buf);
        }
        for (int i = 0; i < st->city_cnt && i < 6; i++) {
            lv_obj_t *cl = lv_obj_get_child(g_wx_city_btns[i], 0);
            if (cl) lv_label_set_text(cl, st->cities[i].name);
            ui_btn_set_variant(g_wx_city_btns[i], strcmp(st->cities[i].name, st->city) == 0 ? UI_BTN_TAB_ON : UI_BTN_NORMAL);
        }
    }

    /* AI */
    if (g_active == PAGE_AI) {
        if (st->ai_online) {
            snprintf(buf, sizeof(buf), "在线 · %s", st->ai_updated);
            lv_label_set_text(g_ai_status, buf);
            ui_pill_set_role(g_ai_status, UI_ROLE_ONLINE);
        } else {
            lv_label_set_text(g_ai_status, "主机离线");
            ui_pill_set_role(g_ai_status, UI_ROLE_OFFLINE);
        }
        for (int i = 0; i < 3; i++) {
            lv_label_set_text(g_ai_src[i], st->pools[i].source[0] ? st->pools[i].source : "--");
            ui_set_quota_bar(g_ai_b5[i], g_ai_v5[i], st->pools[i].p5);
            ui_set_quota_bar(g_ai_bw[i], g_ai_vw[i], st->pools[i].pw);
            snprintf(buf, sizeof(buf), "重置时间: %s", st->pools[i].reset_5h[0] ? st->pools[i].reset_5h : "--");
            lv_label_set_text(g_ai_r5[i], buf);
            snprintf(buf, sizeof(buf), "重置时间: %s", st->pools[i].reset_w[0] ? st->pools[i].reset_w : "--");
            lv_label_set_text(g_ai_rw[i], buf);
        }
        lv_chart_set_series_color(g_ai_chart, g_ai_daily_ser, lv_color_hex(g_theme.sky));
        update_ai_window(st);
    }

    /* Device */
    if (g_active == PAGE_DEVICE) {
        lv_obj_set_style_arc_color(g_dv_cpu_arc, lv_color_hex(g_theme.track), LV_PART_MAIN);
        lv_obj_set_style_arc_color(g_dv_ram_arc, lv_color_hex(g_theme.track), LV_PART_MAIN);
        lv_obj_set_style_arc_color(g_dv_cpu_arc, lv_color_hex(g_theme.red), LV_PART_INDICATOR);
        lv_obj_set_style_arc_color(g_dv_ram_arc, lv_color_hex(g_theme.purple), LV_PART_INDICATOR);
        lv_chart_set_series_color(g_dv_chart, g_dv_ser, lv_color_hex(g_theme.red));
        lv_arc_set_value(g_dv_cpu_arc, st->cpu_pct);
        snprintf(buf, sizeof(buf), "CPU\n%d%%", st->cpu_pct);
        lv_label_set_text(g_dv_cpu_lbl, buf);
        lv_arc_set_value(g_dv_ram_arc, st->mem_pct);
        snprintf(buf, sizeof(buf), "RAM\n%d%%", st->mem_pct);
        lv_label_set_text(g_dv_ram_lbl, buf);
        for (int i = 0; i < DASH_CPU_HIST; i++) lv_chart_set_value_by_id(g_dv_chart, g_dv_ser, i, st->cpu_hist[i]);
        lv_chart_refresh(g_dv_chart);
        lv_label_set_text(g_dv_kv[0], st->power[0] ? st->power : "--");
        lv_label_set_text(g_dv_kv[1], st->voltage[0] ? st->voltage : "--");
        lv_label_set_text(g_dv_kv[2], st->cycles[0] ? st->cycles : "--");
        lv_label_set_text(g_dv_kv[3], st->limit[0] ? st->limit : "--");
        lv_label_set_text(g_dv_kv[4], st->mem_full[0] ? st->mem_full : "--");
        lv_label_set_text(g_dv_kv[5], st->disk[0] ? st->disk : "--");
    }

    /* Calendar */
    if (g_active == PAGE_CALENDAR) {
        snprintf(buf, sizeof(buf), "%d年%d月", st->cal_year, st->cal_month);
        lv_label_set_text(g_cal_title, buf);
        for (int i = 0; i < DASH_CAL_CELLS; i++) {
            const dash_cal_cell_t *c = &st->cal_cells[i];
            strncpy(g_cal_iso[i], c->iso, sizeof(g_cal_iso[i]) - 1);
            update_calendar_cell(i, c);
        }
        lv_label_set_text(g_cal_hym, st->sel_ym);
        lv_label_set_text(g_cal_hpill, st->sel_diff[0] ? st->sel_diff : "今天");
        lv_label_set_text(g_cal_hday, st->sel_day);
        lv_label_set_text(g_cal_hwk, st->sel_weekday);
        lv_label_set_text(g_cal_hlun, st->sel_lunar);
        lv_label_set_text(g_cal_htag, st->sel_tags);
        if (st->sel_due_cnt > 0) {
            buf[0] = '\0';
            for (int i = 0; i < st->sel_due_cnt; i++) {
                strncat(buf, "• ", sizeof(buf) - strlen(buf) - 1);
                strncat(buf, st->sel_dues[i], sizeof(buf) - strlen(buf) - 1);
                if (i + 1 < st->sel_due_cnt) strncat(buf, "\n", sizeof(buf) - strlen(buf) - 1);
            }
            lv_label_set_text(g_cal_due, buf);
        } else lv_label_set_text(g_cal_due, "当日无截止待办");
        for (int i = 0; i < 4; i++) {
            if (i < st->hol_cnt) {
                lv_label_set_text(g_cal_hname[i], st->holidays[i].name);
                lv_label_set_text(g_cal_hdate[i], st->holidays[i].date);
                if (st->holidays[i].days == 0) snprintf(buf, sizeof(buf), "今天");
                else snprintf(buf, sizeof(buf), "%d天", st->holidays[i].days);
                lv_label_set_text(g_cal_hdays[i], buf);
            } else {
                lv_label_set_text(g_cal_hname[i], "");
                lv_label_set_text(g_cal_hdate[i], "");
                lv_label_set_text(g_cal_hdays[i], "");
            }
        }
    }

    /* Drawer */
    if (!lv_obj_has_flag(g_drawer, LV_OBJ_FLAG_HIDDEN)) {
        for (int i = 0; i < st->theme_cnt && i < DASH_MAX_THEMES && i < 10; i++) {
            strncpy(g_dr_theme_names[i], st->themes[i].name, sizeof(g_dr_theme_names[i]) - 1);
            lv_obj_t *tl = lv_obj_get_child(g_dr_themes[i], 0);
            if (tl) lv_label_set_text(tl, st->themes[i].title);
            ui_btn_set_variant(g_dr_themes[i], strcmp(st->themes[i].name, st->theme_name) == 0 ? UI_BTN_TAB_ON : UI_BTN_NORMAL);
        }
        if (!lv_slider_is_dragged(g_dr_slider)) {
            lv_slider_set_value(g_dr_slider, st->brightness_pct, LV_ANIM_OFF);
            snprintf(buf, sizeof(buf), "日间亮度：%d%%", st->brightness_pct);
            lv_label_set_text(g_dr_br_lbl, buf);
        }
        lv_obj_t *nl = lv_obj_get_child(g_dr_night_cb, 0);
        if (nl) lv_label_set_text(nl, st->night_dim_enabled ? "开" : "关");
        ui_btn_set_variant(g_dr_night_cb, st->night_dim_enabled ? UI_BTN_TAB_ON : UI_BTN_TAB_OFF);
        lv_obj_t *bl = lv_obj_get_child(g_dr_bat_cb, 0);
        if (bl) lv_label_set_text(bl, st->battery_limit_enabled ? "开" : "关");
        ui_btn_set_variant(g_dr_bat_cb, st->battery_limit_enabled ? UI_BTN_TAB_ON : UI_BTN_TAB_OFF);
    }
}
