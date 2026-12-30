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

static uint32_t parse_hex(const char *s, uint32_t fallback) {
    if (!s || s[0] != '#') return fallback;
    char *end = NULL;
    unsigned long v = strtoul(s + 1, &end, 16);
    return (end && end != s + 1) ? (uint32_t)v : fallback;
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
        if (*p == '\\' && p[1]) {
            p++;
            out[i++] = *p++;
        } else {
            out[i++] = *p++;
        }
    }
    out[i] = '\0';
}

static int json_int(const char *obj, const char *end, const char *key, int fallback, int *present) {
    const char *p = find_key(obj, end, key);
    if (!p || strncmp(p, "null", 4) == 0) {
        if (present) *present = 0;
        return fallback;
    }
    if (strncmp(p, "true", 4) == 0) { if (present) *present = 1; return 1; }
    if (strncmp(p, "false", 5) == 0) { if (present) *present = 1; return 0; }
    char *e = NULL;
    long v = strtol(p, &e, 10);
    if (e == p) {
        if (present) *present = 0;
        return fallback;
    }
    if (present) *present = 1;
    return (int)v;
}

static void json_num_str(const char *obj, const char *end, const char *key, char *out, size_t cap) {
    const char *p = find_key(obj, end, key);
    if (!p || strncmp(p, "null", 4) == 0) {
        snprintf(out, cap, "--");
        return;
    }
    size_t i = 0;
    while (*p && ((*p >= '0' && *p <= '9') || *p == '-' || *p == '.') && i + 1 < cap) {
        out[i++] = *p++;
    }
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

    const char *s = find_key(buf, root_end, "theme");
    const char *se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        json_str(s, se, "name", st->theme_name, sizeof(st->theme_name));
        json_str(s, se, "title", st->theme_title, sizeof(st->theme_title));
        json_str(s, se, "bg", tmp, sizeof(tmp)); st->bg_hex = parse_hex(tmp, 0x2B160B);
        json_str(s, se, "card", tmp, sizeof(tmp)); st->card_hex = parse_hex(tmp, 0xFFD686);
        json_str(s, se, "inner", tmp, sizeof(tmp)); st->inner_hex = parse_hex(tmp, 0xF7C67A);
        json_str(s, se, "border", tmp, sizeof(tmp)); st->border_hex = parse_hex(tmp, 0x683700);
        json_str(s, se, "text", tmp, sizeof(tmp)); st->text_hex = parse_hex(tmp, 0x3B1701);
        json_str(s, se, "muted", tmp, sizeof(tmp)); st->muted_hex = parse_hex(tmp, 0x683700);
    }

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
        st->hol_urgent = json_int(s, se, "hol_urgent", 0, NULL);
        json_str(s, se, "tz_label", st->tz_label, sizeof(st->tz_label));
        json_str(s, se, "sunrise", st->sunrise, sizeof(st->sunrise));
        json_str(s, se, "sunset", st->sunset, sizeof(st->sunset));
    }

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
                st->days[i].min_t = json_int(cur, oe, "min", 0, &st->days[i].has_min);
                st->days[i].max_t = json_int(cur, oe, "max", 0, &st->days[i].has_max);
                cur = oe;
            }
        }
    }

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
                st->pools[i].p5 = json_int(cur, oe, "p5", -1, NULL);
                st->pools[i].pw = json_int(cur, oe, "pw", -1, NULL);
                cur = oe;
            }
        }
    }

    st->todo_count = json_int(buf, root_end, "todo_count", 0, NULL);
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
            json_str(cur, oe, "category", st->todos[n].category, sizeof(st->todos[n].category));
            json_str(cur, oe, "due", st->todos[n].due, sizeof(st->todos[n].due));
            st->todos[n].done_count = json_int(cur, oe, "done_count", 0, NULL);
            st->todos[n].total_count = json_int(cur, oe, "total_count", 0, NULL);
            n++;
            cur = oe;
        }
        st->todo_shown = n;
    }

    s = find_key(buf, root_end, "device");
    se = s ? match_brace(s, '{', '}') : NULL;
    if (s && se) {
        json_str(s, se, "ip", st->ip, sizeof(st->ip));
        json_str(s, se, "temp", st->dev_temp, sizeof(st->dev_temp));
        st->bat_pct = json_int(s, se, "bat_pct", 0, NULL);
        st->bat_charging = json_int(s, se, "bat_charging", 0, NULL);
        st->bat_online = json_int(s, se, "bat_online", 0, NULL);
        st->mem_pct = json_int(s, se, "mem_pct", 0, NULL);
        json_str(s, se, "mem_text", st->mem_text, sizeof(st->mem_text));
        json_str(s, se, "disk", st->disk, sizeof(st->disk));
        st->cpu_pct = json_int(s, se, "cpu_pct", 0, NULL);
        json_str(s, se, "uptime", st->uptime, sizeof(st->uptime));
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
