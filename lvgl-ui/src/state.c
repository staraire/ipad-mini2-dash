#include "state.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

#define STATE_PATH "/tmp/ipad-dash-state.json"
#define CMD_SOCK_PATH "/tmp/ipad-dash-cmd.sock"

static uint32_t parse_hex(const char *s, uint32_t fb) {
    if (!s || s[0] != '#') return fb;
    char *e = NULL;
    unsigned long v = strtoul(s + 1, &e, 16);
    return (e && e != s + 1) ? (uint32_t)v : fb;
}

static const char *find_key(const char *obj, const char *end, const char *key) {
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\":", key);
    const char *p = strstr(obj, pat);
    if (!p || (end && p >= end)) return NULL;
    p += strlen(pat);
    while (*p == ' ' || *p == '\t') p++;
    return p;
}

static void json_str(const char *obj, const char *end, const char *key, char *out, size_t cap) {
    out[0] = '\0';
    const char *p = find_key(obj, end, key);
    if (!p || *p != '"') return;
    p++;
    size_t i = 0;
    while (*p && *p != '"' && i + 1 < cap) {
        if (*p == '\\' && p[1]) { p++; out[i++] = *p++; }
        else out[i++] = *p++;
    }
    out[i] = '\0';
}

static int json_int(const char *obj, const char *end, const char *key, int fb, int *present) {
    const char *p = find_key(obj, end, key);
    if (!p || strncmp(p, "null", 4) == 0) { if (present) *present = 0; return fb; }
    if (strncmp(p, "true", 4) == 0) { if (present) *present = 1; return 1; }
    if (strncmp(p, "false", 5) == 0) { if (present) *present = 1; return 0; }
    char *e = NULL;
    long v = strtol(p, &e, 10);
    if (e == p) { if (present) *present = 0; return fb; }
    if (present) *present = 1;
    return (int)v;
}

static int64_t json_i64(const char *obj, const char *end, const char *key, int64_t fb) {
    const char *p = find_key(obj, end, key);
    if (!p || strncmp(p, "null", 4) == 0) return fb;
    char *e = NULL;
    long long v = strtoll(p, &e, 10);
    return (e == p) ? fb : (int64_t)v;
}

static float json_float(const char *obj, const char *end, const char *key, float fb) {
    const char *p = find_key(obj, end, key);
    if (!p || strncmp(p, "null", 4) == 0) return fb;
    char *e = NULL;
    float v = strtof(p, &e);
    return (e == p) ? fb : v;
}

static void json_num_str(const char *obj, const char *end, const char *key, char *out, size_t cap) {
    const char *p = find_key(obj, end, key);
    if (!p || strncmp(p, "null", 4) == 0) { snprintf(out, cap, "--"); return; }
    size_t i = 0;
    while (*p && ((*p >= '0' && *p <= '9') || *p == '-' || *p == '.') && i + 1 < cap) out[i++] = *p++;
    out[i] = '\0';
    if (i == 0) snprintf(out, cap, "--");
}

static const char *match_brace(const char *start, char open_c, char close_c) {
    if (!start || *start != open_c) return NULL;
    int depth = 0, in_str = 0;
    for (const char *p = start; *p; p++) {
        if (*p == '\\' && in_str && p[1]) { p++; continue; }
        if (*p == '"') { in_str = !in_str; continue; }
        if (in_str) continue;
        if (*p == open_c) depth++;
        else if (*p == close_c) {
            depth--;
            if (depth == 0) return p + 1;
        }
    }
    return NULL;
}

static void parse_ai_win(const char *obj, const char *end, const char *key, dash_ai_win_t *w) {
    const char *s = find_key(obj, end, key);
    const char *se = s ? match_brace(s, '{', '}') : NULL;
    if (!s || !se) return;
    json_str(s, se, "total_tokens", w->total_tokens, sizeof(w->total_tokens));
    w->requests = json_int(s, se, "requests", 0, NULL);
    json_str(s, se, "cost", w->cost, sizeof(w->cost));
    json_str(s, se, "input", w->input, sizeof(w->input));
    json_str(s, se, "output", w->output, sizeof(w->output));
    json_str(s, se, "cache_read", w->cache_read, sizeof(w->cache_read));
    json_str(s, se, "cache_write", w->cache_write, sizeof(w->cache_write));
    w->inp_n = json_i64(s, se, "inp_n", 0);
    w->out_n = json_i64(s, se, "out_n", 0);
    w->cr_n = json_i64(s, se, "cr_n", 0);
    w->cw_n = json_i64(s, se, "cw_n", 0);
    const char *da = find_key(s, se, "daily");
    const char *de = da ? match_brace(da, '[', ']') : NULL;
    if (da && de) {
        const char *cur = da + 1;
        int n = 0;
        while (n < DASH_MAX_DAILY && cur < de) {
            while (cur < de && *cur != '{') cur++;
            const char *oe = match_brace(cur, '{', '}');
            if (!oe || oe > de) break;
            json_str(cur, oe, "label", w->daily[n].label, sizeof(w->daily[n].label));
            w->daily[n].tokens_k = json_int(cur, oe, "tokens_k", 0, NULL);
            n++;
            cur = oe;
        }
        w->daily_cnt = n;
    }
    const char *ta = find_key(s, se, "tools");
    const char *te = ta ? match_brace(ta, '[', ']') : NULL;
    if (ta && te) {
        const char *cur = ta + 1;
        int n = 0;
        while (n < DASH_MAX_TOOLS && cur < te) {
            while (cur < te && *cur != '{') cur++;
            const char *oe = match_brace(cur, '{', '}');
            if (!oe || oe > te) break;
            json_str(cur, oe, "name", w->tools[n].name, sizeof(w->tools[n].name));
            json_str(cur, oe, "tokens", w->tools[n].tokens, sizeof(w->tools[n].tokens));
            w->tools[n].reqs = json_int(cur, oe, "reqs", 0, NULL);
            n++;
            cur = oe;
        }
        w->tool_cnt = n;
    }
}

int dash_state_load(dash_state_t *st, double *last_mtime) {
    struct stat sb;
    if (stat(STATE_PATH, &sb) != 0) return 0;
    double mt = (double)sb.st_mtim.tv_sec + (double)sb.st_mtim.tv_nsec * 1e-9;
    if (last_mtime && mt <= *last_mtime) return 0;

    FILE *fp = fopen(STATE_PATH, "rb");
    if (!fp) return 0;
    fseek(fp, 0, SEEK_END);
    long sz = ftell(fp);
    fseek(fp, 0, SEEK_SET);
    if (sz <= 0 || sz > 262144) { fclose(fp); return 0; }
    char *buf = (char *)malloc((size_t)sz + 1);
    if (!buf) { fclose(fp); return 0; }
    size_t rd = fread(buf, 1, (size_t)sz, fp);
    fclose(fp);
    buf[rd] = '\0';

    memset(st, 0, sizeof(*st));
    const char *root_end = buf + rd;
    char tmp[32];

    /* theme */
    const char *s = find_key(buf, root_end, "theme");
    const char *se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        json_str(s, se, "name", st->theme_name, sizeof(st->theme_name));
        json_str(s, se, "title", st->theme_title, sizeof(st->theme_title));
        json_str(s, se, "style", st->theme_style, sizeof(st->theme_style));
        json_str(s, se, "wallpaper", st->wallpaper, sizeof(st->wallpaper));
        json_str(s, se, "bg", tmp, sizeof(tmp)); st->bg = parse_hex(tmp, 0x2B160B);
        json_str(s, se, "card", tmp, sizeof(tmp)); st->card = parse_hex(tmp, 0xFFD686);
        json_str(s, se, "inner", tmp, sizeof(tmp)); st->inner = parse_hex(tmp, 0xF7C67A);
        json_str(s, se, "border", tmp, sizeof(tmp)); st->border = parse_hex(tmp, 0x683700);
        json_str(s, se, "track", tmp, sizeof(tmp)); st->track = parse_hex(tmp, 0xB86B2B);
        json_str(s, se, "text", tmp, sizeof(tmp)); st->text = parse_hex(tmp, 0x3B1701);
        json_str(s, se, "muted", tmp, sizeof(tmp)); st->muted = parse_hex(tmp, 0x683700);
        json_str(s, se, "dim", tmp, sizeof(tmp)); st->dim = parse_hex(tmp, 0x89512B);
        json_str(s, se, "sky", tmp, sizeof(tmp)); st->sky = parse_hex(tmp, 0xB83818);
        json_str(s, se, "purple", tmp, sizeof(tmp)); st->purple = parse_hex(tmp, 0x823904);
        json_str(s, se, "green", tmp, sizeof(tmp)); st->green = parse_hex(tmp, 0x1D7A1D);
        json_str(s, se, "amber", tmp, sizeof(tmp)); st->amber = parse_hex(tmp, 0x984408);
        json_str(s, se, "red", tmp, sizeof(tmp)); st->red = parse_hex(tmp, 0xB83818);
    }

    /* themes_list */
    s = find_key(buf, root_end, "themes_list");
    se = s ? match_brace(s, '[', ']') : NULL;
    if (s && se) {
        const char *cur = s + 1;
        int n = 0;
        while (n < DASH_MAX_THEMES && cur < se) {
            while (cur < se && *cur != '{') cur++;
            const char *oe = match_brace(cur, '{', '}');
            if (!oe || oe > se) break;
            json_str(cur, oe, "name", st->themes[n].name, sizeof(st->themes[n].name));
            json_str(cur, oe, "title", st->themes[n].title, sizeof(st->themes[n].title));
            n++; cur = oe;
        }
        st->theme_cnt = n;
    }

    /* settings */
    s = find_key(buf, root_end, "settings");
    se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        st->brightness_pct = json_int(s, se, "brightness_pct", 55, NULL);
        st->night_dim_enabled = json_int(s, se, "night_dim_enabled", 1, NULL);
        st->battery_limit_enabled = json_int(s, se, "battery_limit_enabled", 1, NULL);
        st->manual_sleep = json_int(s, se, "sleep", 0, NULL);
    }

    /* clock */
    s = find_key(buf, root_end, "clock");
    se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        json_str(s, se, "hh", st->hh, sizeof(st->hh));
        json_str(s, se, "mm", st->mm, sizeof(st->mm));
        json_str(s, se, "ss", st->ss, sizeof(st->ss));
        json_str(s, se, "date", st->date, sizeof(st->date));
        json_str(s, se, "weekday", st->weekday, sizeof(st->weekday));
        json_str(s, se, "lunar", st->lunar, sizeof(st->lunar));
        json_str(s, se, "holiday", st->holiday, sizeof(st->holiday));
        json_str(s, se, "hol_name", st->hol_name, sizeof(st->hol_name));
        st->hol_days = json_int(s, se, "hol_days", 0, NULL);
        st->hol_urgent = json_int(s, se, "hol_urgent", 0, NULL);
        json_str(s, se, "tz_label", st->tz_label, sizeof(st->tz_label));
        json_str(s, se, "sunrise", st->sunrise, sizeof(st->sunrise));
        json_str(s, se, "sunset", st->sunset, sizeof(st->sunset));
    }

    /* weather */
    s = find_key(buf, root_end, "weather");
    se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        json_str(s, se, "city", st->city, sizeof(st->city));
        json_str(s, se, "freshness", st->wx_freshness, sizeof(st->wx_freshness));
        st->temp = json_int(s, se, "temp", 0, &st->has_temp);
        json_num_str(s, se, "feels_like", st->feels, sizeof(st->feels));
        json_num_str(s, se, "humidity", st->humidity, sizeof(st->humidity));
        json_num_str(s, se, "wind_kmh", st->wind, sizeof(st->wind));
        json_str(s, se, "desc", st->wx_desc, sizeof(st->wx_desc));
        json_str(s, se, "icon", st->wx_icon, sizeof(st->wx_icon));
        json_str(s, se, "updated_hhmm", st->wx_updated, sizeof(st->wx_updated));
        const char *da = find_key(s, se, "daily");
        const char *de = da ? match_brace(da, '[', ']') : NULL;
        if (da && de) {
            const char *cur = da + 1;
            for (int i = 0; i < DASH_MAX_DAYS && cur < de; i++) {
                while (cur < de && *cur != '{') cur++;
                const char *oe = match_brace(cur, '{', '}');
                if (!oe || oe > de) break;
                json_str(cur, oe, "label", st->days[i].label, sizeof(st->days[i].label));
                json_str(cur, oe, "date", st->days[i].date, sizeof(st->days[i].date));
                json_str(cur, oe, "desc", st->days[i].desc, sizeof(st->days[i].desc));
                json_str(cur, oe, "icon", st->days[i].icon, sizeof(st->days[i].icon));
                st->days[i].min_t = json_int(cur, oe, "min", 0, &st->days[i].has_min);
                st->days[i].max_t = json_int(cur, oe, "max", 0, &st->days[i].has_max);
                json_str(cur, oe, "sunrise", st->days[i].sunrise, sizeof(st->days[i].sunrise));
                json_str(cur, oe, "sunset", st->days[i].sunset, sizeof(st->days[i].sunset));
                cur = oe;
            }
        }
    }

    /* preset_cities */
    s = find_key(buf, root_end, "preset_cities");
    se = s ? match_brace(s, '[', ']') : NULL;
    if (s && se) {
        const char *cur = s + 1;
        int n = 0;
        while (n < DASH_MAX_CITIES && cur < se) {
            while (cur < se && *cur != '{') cur++;
            const char *oe = match_brace(cur, '{', '}');
            if (!oe || oe > se) break;
            json_str(cur, oe, "name", st->cities[n].name, sizeof(st->cities[n].name));
            st->cities[n].lat = json_float(cur, oe, "lat", 32.0f);
            st->cities[n].lon = json_float(cur, oe, "lon", 120.9f);
            n++; cur = oe;
        }
        st->city_cnt = n;
    }

    /* ai */
    s = find_key(buf, root_end, "ai");
    se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        st->ai_online = json_int(s, se, "online", 0, NULL);
        json_str(s, se, "updated", st->ai_updated, sizeof(st->ai_updated));
        json_str(s, se, "today_tokens", st->today_tokens, sizeof(st->today_tokens));
        st->today_reqs = json_int(s, se, "today_reqs", 0, NULL);
        const char *pa = find_key(s, se, "pools");
        const char *pe = pa ? match_brace(pa, '[', ']') : NULL;
        if (pa && pe) {
            const char *cur = pa + 1;
            for (int i = 0; i < DASH_MAX_POOLS && cur < pe; i++) {
                while (cur < pe && *cur != '{') cur++;
                const char *oe = match_brace(cur, '{', '}');
                if (!oe || oe > pe) break;
                json_str(cur, oe, "name", st->pools[i].name, sizeof(st->pools[i].name));
                json_str(cur, oe, "source", st->pools[i].source, sizeof(st->pools[i].source));
                st->pools[i].p5 = json_int(cur, oe, "p5", -1, NULL);
                st->pools[i].pw = json_int(cur, oe, "pw", -1, NULL);
                json_str(cur, oe, "reset_5h", st->pools[i].reset_5h, sizeof(st->pools[i].reset_5h));
                json_str(cur, oe, "reset_w", st->pools[i].reset_w, sizeof(st->pools[i].reset_w));
                cur = oe;
            }
        }
        const char *wa = find_key(s, se, "windows");
        const char *we = wa ? match_brace(wa, '{', '}') : NULL;
        if (wa && we) {
            parse_ai_win(wa, we, "today", &st->win[0]);
            parse_ai_win(wa, we, "7d", &st->win[1]);
            parse_ai_win(wa, we, "30d", &st->win[2]);
        }
    }

    /* todos */
    st->todo_count = json_int(buf, root_end, "todo_count", 0, NULL);
    json_str(buf, root_end, "todo_freshness", st->todo_freshness, sizeof(st->todo_freshness));
    json_str(buf, root_end, "todo_updated", st->todo_updated, sizeof(st->todo_updated));
    const char *ta = find_key(buf, root_end, "todos");
    const char *te = ta ? match_brace(ta, '[', ']') : NULL;
    if (ta && te) {
        const char *cur = ta + 1;
        int n = 0;
        while (n < DASH_MAX_TODOS && cur < te) {
            while (cur < te && *cur != '{') cur++;
            if (cur >= te) break;
            const char *oe = match_brace(cur, '{', '}');
            if (!oe || oe > te) break;
            json_str(cur, oe, "title", st->todos[n].title, sizeof(st->todos[n].title));
            json_str(cur, oe, "kind", st->todos[n].kind, sizeof(st->todos[n].kind));
            json_str(cur, oe, "category", st->todos[n].category, sizeof(st->todos[n].category));
            json_str(cur, oe, "due", st->todos[n].due, sizeof(st->todos[n].due));
            st->todos[n].done_count = json_int(cur, oe, "done_count", 0, NULL);
            st->todos[n].total_count = json_int(cur, oe, "total_count", 0, NULL);
            const char *sa = find_key(cur, oe, "subtasks");
            const char *sae = sa ? match_brace(sa, '[', ']') : NULL;
            if (sa && sae) {
                const char *sc = sa + 1;
                int sn = 0;
                while (sn < DASH_MAX_SUBTASKS && sc < sae) {
                    while (sc < sae && *sc != '{') sc++;
                    const char *soe = match_brace(sc, '{', '}');
                    if (!soe || soe > sae) break;
                    json_str(sc, soe, "title", st->todos[n].subtasks[sn].title, sizeof(st->todos[n].subtasks[sn].title));
                    st->todos[n].subtasks[sn].done = json_int(sc, soe, "done", 0, NULL);
                    sn++; sc = soe;
                }
                st->todos[n].subtask_cnt = sn;
            }
            n++; cur = oe;
        }
        st->todo_shown = n;
    }

    /* device */
    s = find_key(buf, root_end, "device");
    se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        json_str(s, se, "ip", st->ip, sizeof(st->ip));
        json_str(s, se, "temp", st->dev_temp, sizeof(st->dev_temp));
        st->bat_pct = json_int(s, se, "bat_pct", 0, NULL);
        st->bat_charging = json_int(s, se, "bat_charging", 0, NULL);
        st->bat_online = json_int(s, se, "bat_online", 0, NULL);
        json_str(s, se, "power", st->power, sizeof(st->power));
        json_str(s, se, "voltage", st->voltage, sizeof(st->voltage));
        json_str(s, se, "cycles", st->cycles, sizeof(st->cycles));
        json_str(s, se, "limit", st->limit, sizeof(st->limit));
        st->mem_pct = json_int(s, se, "mem_pct", 0, NULL);
        json_str(s, se, "mem_text", st->mem_text, sizeof(st->mem_text));
        json_str(s, se, "mem_full", st->mem_full, sizeof(st->mem_full));
        json_str(s, se, "disk", st->disk, sizeof(st->disk));
        st->cpu_pct = json_int(s, se, "cpu_pct", 0, NULL);
        json_str(s, se, "uptime", st->uptime, sizeof(st->uptime));
        const char *ha = find_key(s, se, "cpu_hist");
        const char *he = ha ? match_brace(ha, '[', ']') : NULL;
        if (ha && he) {
            const char *p = ha + 1;
            for (int i = 0; i < DASH_CPU_HIST && p < he; i++) {
                while (p < he && (*p == ' ' || *p == ',')) p++;
                char *e = NULL;
                long v = strtol(p, &e, 10);
                if (e == p) break;
                st->cpu_hist[i] = (int)v;
                p = e;
            }
        }
    }

    /* calendar */
    s = find_key(buf, root_end, "calendar");
    se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        st->cal_year = json_int(s, se, "year", 2026, NULL);
        st->cal_month = json_int(s, se, "month", 12, NULL);
        const char *ca = find_key(s, se, "cells");
        const char *ce = ca ? match_brace(ca, '[', ']') : NULL;
        if (ca && ce) {
            const char *cur = ca + 1;
            for (int i = 0; i < DASH_CAL_CELLS && cur < ce; i++) {
                while (cur < ce && *cur != '{') cur++;
                const char *oe = match_brace(cur, '{', '}');
                if (!oe || oe > ce) break;
                json_str(cur, oe, "iso", st->cal_cells[i].iso, sizeof(st->cal_cells[i].iso));
                st->cal_cells[i].day = json_int(cur, oe, "day", 1, NULL);
                st->cal_cells[i].in_month = json_int(cur, oe, "in_month", 0, NULL);
                st->cal_cells[i].is_today = json_int(cur, oe, "is_today", 0, NULL);
                st->cal_cells[i].is_selected = json_int(cur, oe, "is_selected", 0, NULL);
                st->cal_cells[i].is_weekend = json_int(cur, oe, "is_weekend", 0, NULL);
                json_str(cur, oe, "subtitle", st->cal_cells[i].subtitle, sizeof(st->cal_cells[i].subtitle));
                json_str(cur, oe, "sub_kind", st->cal_cells[i].sub_kind, sizeof(st->cal_cells[i].sub_kind));
                json_str(cur, oe, "badge", st->cal_cells[i].badge, sizeof(st->cal_cells[i].badge));
                st->cal_cells[i].todo_count = json_int(cur, oe, "todo_count", 0, NULL);
                cur = oe;
            }
        }
        const char *sl = find_key(s, se, "selected");
        const char *sle = sl ? match_brace(sl, '{', '}') : NULL;
        if (sl && sle) {
            json_str(sl, sle, "ym", st->sel_ym, sizeof(st->sel_ym));
            json_str(sl, sle, "day", st->sel_day, sizeof(st->sel_day));
            json_str(sl, sle, "weekday", st->sel_weekday, sizeof(st->sel_weekday));
            json_str(sl, sle, "lunar", st->sel_lunar, sizeof(st->sel_lunar));
            json_str(sl, sle, "tags", st->sel_tags, sizeof(st->sel_tags));
            json_str(sl, sle, "diff_label", st->sel_diff, sizeof(st->sel_diff));
            const char *da = find_key(sl, sle, "due_titles");
            const char *de = da ? match_brace(da, '[', ']') : NULL;
            if (da && de) {
                const char *p = da + 1;
                int n = 0;
                while (n < 4 && p < de) {
                    while (p < de && *p != '"') p++;
                    if (p >= de) break;
                    p++;
                    size_t i = 0;
                    while (p < de && *p != '"' && i + 1 < sizeof(st->sel_dues[0])) {
                        if (*p == '\\' && p[1]) { p++; st->sel_dues[n][i++] = *p++; }
                        else st->sel_dues[n][i++] = *p++;
                    }
                    st->sel_dues[n][i] = '\0';
                    if (p < de) p++;
                    n++;
                }
                st->sel_due_cnt = n;
            }
        }
        const char *ha = find_key(s, se, "holidays");
        const char *he = ha ? match_brace(ha, '[', ']') : NULL;
        if (ha && he) {
            const char *cur = ha + 1;
            int n = 0;
            while (n < DASH_MAX_HOLIDAYS && cur < he) {
                while (cur < he && *cur != '{') cur++;
                const char *oe = match_brace(cur, '{', '}');
                if (!oe || oe > he) break;
                json_str(cur, oe, "name", st->holidays[n].name, sizeof(st->holidays[n].name));
                json_str(cur, oe, "date", st->holidays[n].date, sizeof(st->holidays[n].date));
                st->holidays[n].days = json_int(cur, oe, "days", 0, NULL);
                n++; cur = oe;
            }
            st->hol_cnt = n;
        }
    }

    free(buf);
    if (last_mtime) *last_mtime = mt;
    return 1;
}

void dash_send_cmd(const char *json_cmd) {
    int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (fd < 0) return;
    struct sockaddr_un addr;
    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, CMD_SOCK_PATH, sizeof(addr.sun_path) - 1);
    (void)sendto(fd, json_cmd, strlen(json_cmd), 0, (struct sockaddr *)&addr, sizeof(addr));
    close(fd);
}
