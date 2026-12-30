#pragma once

#include <stdint.h>

#define DASH_MAX_POOLS 3
#define DASH_MAX_DAYS 3
#define DASH_MAX_TODOS 24

typedef struct {
    char name[32];
    int p5;
    int pw;
} dash_pool_t;

typedef struct {
    char label[16];
    int has_min;
    int min_t;
    int has_max;
    int max_t;
} dash_day_t;

typedef struct {
    char title[160];
    char category[16];
    char due[24];
    int done_count;
    int total_count;
} dash_todo_t;

typedef struct {
    char theme_name[32];
    char theme_title[32];
    uint32_t bg_hex;
    uint32_t card_hex;
    uint32_t inner_hex;
    uint32_t border_hex;
    uint32_t text_hex;
    uint32_t muted_hex;

    char hh[4], mm[4], ss[4];
    char date[40];
    char weekday[24];
    char lunar[48];
    char holiday[64];
    int hol_urgent;
    char tz_label[48];
    char sunrise[16];
    char sunset[16];

    char city[48];
    char wx_freshness[16];
    int has_temp;
    int temp;
    char feels[16];
    char humidity[16];
    char wind[16];
    char wx_desc[32];
    char wx_updated[16];
    dash_day_t days[DASH_MAX_DAYS];

    int ai_online;
    char ai_updated[16];
    dash_pool_t pools[DASH_MAX_POOLS];
    char today_tokens[32];
    int today_reqs;

    dash_todo_t todos[DASH_MAX_TODOS];
    int todo_count;
    int todo_shown;

    char ip[32];
    char dev_temp[24];
    int bat_pct;
    int bat_charging;
    int bat_online;
    int mem_pct;
    char mem_text[24];
    char disk[24];
    int cpu_pct;
    char uptime[24];
} dash_state_t;

int dash_state_load(dash_state_t *st, double *last_mtime);
void dash_send_cmd(const char *json_cmd);
