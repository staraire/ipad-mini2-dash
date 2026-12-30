#define _GNU_SOURCE
#include "disp_drm.h"

#include <arm_neon.h>
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

typedef struct {
    int use_drm;
    int fd;
    uint32_t conn_id;
    uint32_t crtc_id;
    struct drm_mode_modeinfo mode;
    uint32_t fb_id[2];
    uint32_t handle[2];
    uint32_t pitch;
    size_t size;
    uint32_t *map[2];
    int front;
    int flip_pending;
    int flip_supported;
    uint32_t *shadow;
} disp_ctx_t;

typedef struct {
    int fd;
    int min_x, max_x;
    int min_y, max_y;
    int raw_x, raw_y;
    int pressed;
} touch_ctx_t;

typedef struct {
    const uint32_t *src;
    uint32_t *dst;
    int dst_stride;
    int y0;
    int y1;
} rot_job_t;

static disp_ctx_t g_disp = { .fd = -1 };
static touch_ctx_t g_touch = { .fd = -1, .min_x = 0, .max_x = 1535, .min_y = 0, .max_y = 2047 };
static pthread_t g_worker;
static int g_worker_started = 0;
static pthread_mutex_t g_mtx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_cv_go = PTHREAD_COND_INITIALIZER;
static pthread_cond_t g_cv_done = PTHREAD_COND_INITIALIZER;
static int g_job_ready = 0;
static int g_worker_stop = 0;
static volatile sig_atomic_t g_dump_shot = 0;
static rot_job_t g_worker_job;

static void on_sigusr1(int sig) {
    (void)sig;
    g_dump_shot = 1;
}

static uint32_t tick_cb(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000u + ts.tv_nsec / 1000000u);
}

static void wait_drm_flip(void) {
    if (!g_disp.use_drm || !g_disp.flip_pending) return;
    struct pollfd pfd = { .fd = g_disp.fd, .events = POLLIN };
    if (poll(&pfd, 1, 100) > 0 && (pfd.revents & POLLIN)) {
        uint8_t buf[256];
        (void)read(g_disp.fd, buf, sizeof(buf));
    }
    g_disp.flip_pending = 0;
}

static int init_drm(void) {
    int fd = open("/dev/dri/card1", O_RDWR | O_CLOEXEC);
    if (fd < 0) return -1;
    (void)ioctl(fd, DRM_IOCTL_SET_MASTER, 0);

    struct drm_mode_card_res res;
    memset(&res, 0, sizeof(res));
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0) {
        close(fd);
        return -1;
    }
    uint32_t conns[16] = {0}, crtcs[16] = {0}, encs[16] = {0};
    res.count_connectors = res.count_connectors > 16 ? 16 : res.count_connectors;
    res.count_crtcs = res.count_crtcs > 16 ? 16 : res.count_crtcs;
    res.count_encoders = res.count_encoders > 16 ? 16 : res.count_encoders;
    res.connector_id_ptr = (uintptr_t)conns;
    res.crtc_id_ptr = (uintptr_t)crtcs;
    res.encoder_id_ptr = (uintptr_t)encs;
    res.count_fbs = 0;
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0) {
        close(fd);
        return -1;
    }

    uint32_t chosen_conn = 0, chosen_enc = 0;
    struct drm_mode_modeinfo chosen_mode;
    memset(&chosen_mode, 0, sizeof(chosen_mode));
    for (uint32_t i = 0; i < res.count_connectors; i++) {
        struct drm_mode_get_connector conn;
        memset(&conn, 0, sizeof(conn));
        conn.connector_id = conns[i];
        if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0) continue;
        if (conn.connection != 1 || conn.count_modes == 0) continue;
        struct drm_mode_modeinfo modes[16];
        uint32_t props[32]; uint64_t pvals[32]; uint32_t cencs[8];
        conn.count_modes = conn.count_modes > 16 ? 16 : conn.count_modes;
        conn.count_props = conn.count_props > 32 ? 32 : conn.count_props;
        conn.count_encoders = conn.count_encoders > 8 ? 8 : conn.count_encoders;
        conn.modes_ptr = (uintptr_t)modes;
        conn.props_ptr = (uintptr_t)props;
        conn.prop_values_ptr = (uintptr_t)pvals;
        conn.encoders_ptr = (uintptr_t)cencs;
        if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0) continue;
        chosen_conn = conn.connector_id;
        chosen_enc = conn.encoder_id ? conn.encoder_id : (conn.count_encoders ? cencs[0] : 0);
        chosen_mode = modes[0];
        break;
    }
    if (!chosen_conn || !chosen_mode.hdisplay) {
        close(fd);
        return -1;
    }

    uint32_t chosen_crtc = 0;
    if (chosen_enc) {
        struct drm_mode_get_encoder enc;
        memset(&enc, 0, sizeof(enc));
        enc.encoder_id = chosen_enc;
        if (ioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc) == 0 && enc.crtc_id) {
            chosen_crtc = enc.crtc_id;
        }
    }
    if (!chosen_crtc && res.count_crtcs > 0) chosen_crtc = crtcs[0];
    if (!chosen_crtc) {
        close(fd);
        return -1;
    }

    for (int i = 0; i < 2; i++) {
        struct drm_mode_create_dumb creq;
        memset(&creq, 0, sizeof(creq));
        creq.width = chosen_mode.hdisplay;
        creq.height = chosen_mode.vdisplay;
        creq.bpp = 32;
        if (ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &creq) < 0) {
            close(fd);
            return -1;
        }
        struct drm_mode_fb_cmd fcmd;
        memset(&fcmd, 0, sizeof(fcmd));
        fcmd.width = creq.width;
        fcmd.height = creq.height;
        fcmd.pitch = creq.pitch;
        fcmd.bpp = 32;
        fcmd.depth = 24;
        fcmd.handle = creq.handle;
        if (ioctl(fd, DRM_IOCTL_MODE_ADDFB, &fcmd) < 0) {
            close(fd);
            return -1;
        }
        struct drm_mode_map_dumb mreq;
        memset(&mreq, 0, sizeof(mreq));
        mreq.handle = creq.handle;
        if (ioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &mreq) < 0) {
            close(fd);
            return -1;
        }
        void *map = mmap(NULL, creq.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, mreq.offset);
        if (map == MAP_FAILED) {
            close(fd);
            return -1;
        }
        memset(map, 0, creq.size);
        g_disp.handle[i] = creq.handle;
        g_disp.fb_id[i] = fcmd.fb_id;
        g_disp.map[i] = (uint32_t *)map;
        g_disp.pitch = creq.pitch;
        g_disp.size = creq.size;
    }

    struct drm_mode_crtc crtc;
    memset(&crtc, 0, sizeof(crtc));
    crtc.crtc_id = chosen_crtc;
    crtc.fb_id = g_disp.fb_id[0];
    crtc.set_connectors_ptr = (uintptr_t)&chosen_conn;
    crtc.count_connectors = 1;
    crtc.mode = chosen_mode;
    crtc.mode_valid = 1;
    if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, &crtc) < 0) {
        close(fd);
        return -1;
    }

    g_disp.use_drm = 1;
    g_disp.fd = fd;
    g_disp.conn_id = chosen_conn;
    g_disp.crtc_id = chosen_crtc;
    g_disp.mode = chosen_mode;
    g_disp.front = 0;
    g_disp.flip_pending = 0;
    g_disp.flip_supported = 1;
    fprintf(stderr, "[disp] DRM double-buffer active: %ux%u pitch=%u\n",
            chosen_mode.hdisplay, chosen_mode.vdisplay, g_disp.pitch);
    return 0;
}

static int init_fbdev_fallback(void) {
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fd < 0) return -1;
    struct fb_fix_screeninfo finfo;
    if (ioctl(fd, FBIOGET_FSCREENINFO, &finfo) < 0) {
        close(fd);
        return -1;
    }
    size_t sz = finfo.line_length * DASH_PHYS_H;
    void *map = mmap(NULL, sz, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (map == MAP_FAILED) {
        close(fd);
        return -1;
    }
    g_disp.use_drm = 0;
    g_disp.fd = fd;
    g_disp.pitch = finfo.line_length;
    g_disp.size = sz;
    g_disp.map[0] = (uint32_t *)map;
    g_disp.map[1] = (uint32_t *)map;
    g_disp.front = 0;
    fprintf(stderr, "[disp] /dev/fb0 fallback active: pitch=%u\n", g_disp.pitch);
    return 0;
}

/* Fused 2x pixel-doubled NEON 90 deg rotation: 1024x768 -> 1536x2048 */
static void run_rot_2x_neon(const rot_job_t *j) {
    const int dst_s = j->dst_stride;
    for (int y = j->y0; y < j->y1; y += 2) {
        const uint32_t *r0 = j->src + (y + 0) * DASH_LOG_W;
        const uint32_t *r1 = j->src + (y + 1) * DASH_LOG_W;
        int dx = y * 2;
        for (int x = 0; x < DASH_LOG_W; x += 2) {
            uint32_t p00 = r0[x + 0], p01 = r0[x + 1];
            uint32_t p10 = r1[x + 0], p11 = r1[x + 1];
            uint32x4_t v0 = { p00, p00, p10, p10 };
            uint32x4_t v1 = { p01, p01, p11, p11 };
            int base_dy = (DASH_PHYS_H - 1) - x * 2;
            vst1q_u32(j->dst + (base_dy - 0) * dst_s + dx, v0);
            vst1q_u32(j->dst + (base_dy - 1) * dst_s + dx, v0);
            vst1q_u32(j->dst + (base_dy - 2) * dst_s + dx, v1);
            vst1q_u32(j->dst + (base_dy - 3) * dst_s + dx, v1);
        }
    }
}

static void *rot_worker_fn(void *arg) {
    (void)arg;
    pthread_mutex_lock(&g_mtx);
    while (!g_worker_stop) {
        while (!g_job_ready && !g_worker_stop) {
            pthread_cond_wait(&g_cv_go, &g_mtx);
        }
        if (g_worker_stop) break;
        rot_job_t job = g_worker_job;
        pthread_mutex_unlock(&g_mtx);
        run_rot_2x_neon(&job);
        pthread_mutex_lock(&g_mtx);
        g_job_ready = 0;
        pthread_cond_signal(&g_cv_done);
    }
    pthread_mutex_unlock(&g_mtx);
    return NULL;
}

static void flush_cb(lv_display_t *disp, const lv_area_t *area, uint8_t *px_map) {
    (void)area;
    (void)px_map;
    if (!lv_display_flush_is_last(disp)) {
        lv_display_flush_ready(disp);
        return;
    }

    int back = g_disp.use_drm ? (g_disp.front ^ 1) : 0;
    if (g_dump_shot) {
        g_dump_shot = 0;
        FILE *sf = fopen("/tmp/lvgl-shot.raw", "wb");
        if (sf) {
            (void)fwrite(g_disp.shadow, 4, (size_t)DASH_LOG_W * DASH_LOG_H, sf);
            fclose(sf);
        }
    }
    if (g_disp.use_drm) wait_drm_flip();

    int mid = (DASH_LOG_H / 2) & ~1;
    rot_job_t j_main = {
        .src = g_disp.shadow,
        .dst = g_disp.map[back],
        .dst_stride = (int)(g_disp.pitch / 4),
        .y0 = 0,
        .y1 = mid,
    };
    g_worker_job = j_main;
    g_worker_job.y0 = mid;
    g_worker_job.y1 = DASH_LOG_H;

    pthread_mutex_lock(&g_mtx);
    g_job_ready = 1;
    pthread_cond_signal(&g_cv_go);
    pthread_mutex_unlock(&g_mtx);

    run_rot_2x_neon(&j_main);

    pthread_mutex_lock(&g_mtx);
    while (g_job_ready) pthread_cond_wait(&g_cv_done, &g_mtx);
    pthread_mutex_unlock(&g_mtx);

    if (g_disp.use_drm) {
        if (g_disp.flip_supported) {
            struct drm_mode_crtc_page_flip pf;
            memset(&pf, 0, sizeof(pf));
            pf.crtc_id = g_disp.crtc_id;
            pf.fb_id = g_disp.fb_id[back];
            pf.flags = DRM_MODE_PAGE_FLIP_EVENT;
            pf.user_data = (uint64_t)(uintptr_t)&g_disp;
            if (ioctl(g_disp.fd, DRM_IOCTL_MODE_PAGE_FLIP, &pf) == 0) {
                g_disp.front = back;
                g_disp.flip_pending = 1;
            } else {
                g_disp.flip_supported = 0;
            }
        }
        if (!g_disp.flip_supported) {
            struct drm_mode_crtc crtc;
            memset(&crtc, 0, sizeof(crtc));
            crtc.crtc_id = g_disp.crtc_id;
            crtc.fb_id = g_disp.fb_id[back];
            crtc.set_connectors_ptr = (uintptr_t)&g_disp.conn_id;
            crtc.count_connectors = 1;
            crtc.mode = g_disp.mode;
            crtc.mode_valid = 1;
            (void)ioctl(g_disp.fd, DRM_IOCTL_MODE_SETCRTC, &crtc);
            g_disp.front = back;
        }
    }
    lv_display_flush_ready(disp);
}

static void touch_init(void) {
    int fd = open("/dev/input/event1", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return;
    struct input_absinfo ax = {0}, ay = {0};
    if (ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &ax) == 0 && ax.maximum > ax.minimum) {
        g_touch.min_x = ax.minimum; g_touch.max_x = ax.maximum;
    } else if (ioctl(fd, EVIOCGABS(ABS_X), &ax) == 0 && ax.maximum > ax.minimum) {
        g_touch.min_x = ax.minimum; g_touch.max_x = ax.maximum;
    }
    if (ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &ay) == 0 && ay.maximum > ay.minimum) {
        g_touch.min_y = ay.minimum; g_touch.max_y = ay.maximum;
    } else if (ioctl(fd, EVIOCGABS(ABS_Y), &ay) == 0 && ay.maximum > ay.minimum) {
        g_touch.min_y = ay.minimum; g_touch.max_y = ay.maximum;
    }
    g_touch.fd = fd;
    fprintf(stderr, "[touch] event1 ready: X=[%d..%d] Y=[%d..%d]\n",
            g_touch.min_x, g_touch.max_x, g_touch.min_y, g_touch.max_y);
}

static void touch_read_cb(lv_indev_t *indev, lv_indev_data_t *data) {
    (void)indev;
    if (g_touch.fd >= 0) {
        struct input_event ev;
        while (read(g_touch.fd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
            if (ev.type == EV_ABS) {
                if (ev.code == ABS_MT_POSITION_X || ev.code == ABS_X) g_touch.raw_x = ev.value;
                else if (ev.code == ABS_MT_POSITION_Y || ev.code == ABS_Y) g_touch.raw_y = ev.value;
                else if (ev.code == ABS_MT_TRACKING_ID) g_touch.pressed = (ev.value >= 0);
            } else if (ev.type == EV_KEY && ev.code == BTN_TOUCH) {
                g_touch.pressed = (ev.value != 0);
            }
        }
    }
    double nx = (double)(g_touch.raw_x - g_touch.min_x) / (double)(g_touch.max_x - g_touch.min_x);
    double ny = (double)(g_touch.raw_y - g_touch.min_y) / (double)(g_touch.max_y - g_touch.min_y);
    if (nx < 0.0) nx = 0.0; else if (nx > 1.0) nx = 1.0;
    if (ny < 0.0) ny = 0.0; else if (ny > 1.0) ny = 1.0;
    data->point.x = (int32_t)((1.0 - ny) * (DASH_LOG_W - 1));
    data->point.y = (int32_t)(nx * (DASH_LOG_H - 1));
    data->state = g_touch.pressed ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
}

lv_display_t *dash_disp_init(void) {
    if (init_drm() != 0 && init_fbdev_fallback() != 0) {
        return NULL;
    }
    size_t shadow_bytes = (size_t)DASH_LOG_W * DASH_LOG_H * 4;
    g_disp.shadow = (uint32_t *)aligned_alloc(64, shadow_bytes);
    if (!g_disp.shadow) return NULL;
    memset(g_disp.shadow, 0, shadow_bytes);

    signal(SIGUSR1, on_sigusr1);
    pthread_create(&g_worker, NULL, rot_worker_fn, NULL);
    g_worker_started = 1;

    lv_tick_set_cb(tick_cb);
    lv_display_t *disp = lv_display_create(DASH_LOG_W, DASH_LOG_H);
    lv_display_set_color_format(disp, LV_COLOR_FORMAT_ARGB8888);
    lv_display_set_buffers(disp, g_disp.shadow, NULL, shadow_bytes, LV_DISPLAY_RENDER_MODE_DIRECT);
    lv_display_set_flush_cb(disp, flush_cb);

    touch_init();
    lv_indev_t *indev = lv_indev_create();
    lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
    lv_indev_set_display(indev, disp);
    lv_indev_set_read_cb(indev, touch_read_cb);
    lv_timer_t *rt = lv_indev_get_read_timer(indev);
    if (rt) lv_timer_set_period(rt, 8);
    return disp;
}

void dash_disp_shutdown(void) {
    wait_drm_flip();
    if (g_worker_started) {
        pthread_mutex_lock(&g_mtx);
        g_worker_stop = 1;
        pthread_cond_signal(&g_cv_go);
        pthread_mutex_unlock(&g_mtx);
        pthread_join(g_worker, NULL);
        g_worker_started = 0;
    }
    free(g_disp.shadow);
    g_disp.shadow = NULL;
    if (g_touch.fd >= 0) { close(g_touch.fd); g_touch.fd = -1; }
    if (g_disp.fd >= 0) { close(g_disp.fd); g_disp.fd = -1; }
}

int dash_disp_is_drm(void) {
    return g_disp.use_drm;
}
