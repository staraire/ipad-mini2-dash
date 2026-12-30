#pragma once

#include <stdint.h>

#define DASH_MAX_POOLS 3
#define DASH_MAX_DAYS 5
#define DASH_MAX_TODOS 24
#define DASH_MAX_SUBTASKS 12
#define DASH_MAX_TOOLS 5
#define DASH_MAX_DAILY 14
#define DASH_MAX_THEMES 12
#define DASH_MAX_CITIES 6
#define DASH_CAL_CELLS 42
#define DASH_MAX_HOLIDAYS 4
#define DASH_CPU_HIST 28

typedef struct {
    char name[24];
    char title[24];
} dash_theme_opt_t;

typedef struct {
    char name[24];
    float lat;
    float lon;
} dash_city_t;

typedef struct {
    char name[32];
    char source[32];
    int p5;
    int pw;
    char reset_5h[20];
    char reset_w[24];
} dash_pool_t;

typedef struct {
    char name[48];
    char tokens[20];
    int reqs;
} dash_tool_t;

typedef struct {
    char label[12];
    int tokens_k;
} dash_daily_t;

typedef struct {
    char total_tokens[20];
    int requests;
    char cost[20];
    char input[16];
    char output[16];
    char cache_read[16];
    char cache_write[16];
    int64_t inp_n, out_n, cr_n, cw_n;
    dash_daily_t daily[DASH_MAX_DAILY];
    int daily_cnt;
    dash_tool_t tools[DASH_MAX_TOOLS];
    int tool_cnt;
} dash_ai_win_t;

typedef struct {
    char label[16];
    char date[12];
    char desc[24];
    char icon[20];
    int has_min, min_t;
    int has_max, max_t;
    char sunrise[12];
    char sunset[12];
} dash_day_t;

typedef struct {
    char title[128];
    int done;
} dash_subtask_t;

typedef struct {
    char title[160];
    char kind[16];
    char category[16];
    char due[24];
    int done_count;
    int total_count;
    dash_subtask_t subtasks[DASH_MAX_SUBTASKS];
    int subtask_cnt;
} dash_todo_t;

typedef struct {
    char iso[16];
    int day;
    int in_month;
    int is_today;
    int is_selected;
    int is_weekend;
    char subtitle[24];
    char sub_kind[16];
    char badge[8];
    int todo_count;
} dash_cal_cell_t;

typedef struct {
    char name[32];
    char date[12];
    int days;
} dash_hol_t;

typedef struct {
    char theme_name[24];
    char theme_title[24];
    char theme_style[16];
    char wallpaper[48];
    uint32_t bg, card, inner, border, track;
    uint32_t text, muted, dim;
    uint32_t sky, purple, green, amber, red;

    dash_theme_opt_t themes[DASH_MAX_THEMES];
    int theme_cnt;

    int brightness_pct;
    int night_dim_enabled;
    int battery_limit_enabled;
    int manual_sleep;

    char hh[4], mm[4], ss[4];
    char date[40];
    char weekday[24];
    char lunar[48];
    char holiday[64];
    char hol_name[32];
    int hol_days;
    int hol_urgent;
    char tz_label[48];
    char sunrise[16];
    char sunset[16];

    char city[48];
    char wx_freshness[16];
    int has_temp, temp;
    char feels[16], humidity[16], wind[16];
    char wx_desc[32], wx_icon[20], wx_updated[16];
    dash_day_t days[DASH_MAX_DAYS];
    dash_city_t cities[DASH_MAX_CITIES];
    int city_cnt;

    int ai_online;
    char ai_updated[16];
    dash_pool_t pools[DASH_MAX_POOLS];
    char today_tokens[24];
    int today_reqs;
    dash_ai_win_t win[3]; /* 0=today, 1=7d, 2=30d */

    dash_todo_t todos[DASH_MAX_TODOS];
    int todo_count;
    int todo_shown;
    char todo_freshness[16];
    char todo_updated[16];

    char ip[32];
    char dev_temp[24];
    int bat_pct, bat_charging, bat_online;
    char power[40], voltage[16], cycles[24], limit[24];
    int mem_pct;
    char mem_text[24], mem_full[32], disk[24];
    int cpu_pct;
    int cpu_hist[DASH_CPU_HIST];
    char uptime[24];

    int cal_year, cal_month;
    dash_cal_cell_t cal_cells[DASH_CAL_CELLS];
    char sel_ym[48], sel_day[8], sel_weekday[24], sel_lunar[48], sel_tags[64], sel_diff[24];
    char sel_dues[4][96];
    int sel_due_cnt;
    dash_hol_t holidays[DASH_MAX_HOLIDAYS];
    int hol_cnt;
} dash_state_t;

int dash_state_load(dash_state_t *st, double *last_mtime);
void dash_send_cmd(const char *json_cmd);
