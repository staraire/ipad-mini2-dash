#include <signal.h>
#include <stdio.h>
#include <unistd.h>

#include "disp_drm.h"
#include "lvgl.h"
#include "state.h"
#include "ui_home.h"
#include "ui_pages.h"

static volatile sig_atomic_t g_running = 1;
static void on_sig(int sig) { (void)sig; g_running = 0; }

int main(void) {
    signal(SIGINT, on_sig);
    signal(SIGTERM, on_sig);

    lv_init();
    if (!dash_disp_init()) {
        fprintf(stderr, "[main] display init failed\n");
        return 1;
    }

    ui_init();

    dash_state_t st;
    double last_mtime = 0.0;
    if (dash_state_load(&st, &last_mtime)) {
        ui_apply_state(&st);
    }

    uint32_t last_poll = 0;
    while (g_running) {
        uint32_t delay = lv_timer_handler();
        uint32_t now = lv_tick_get();
        if (now - last_poll >= 250u && !ui_pages_is_scrolling()) {
            last_poll = now;
            if (dash_state_load(&st, &last_mtime)) {
                ui_apply_state(&st);
            }
        }
        uint32_t after = lv_tick_get();
        uint32_t spent = after - now;
        if (delay > spent) delay -= spent;
        else delay = 1;
        if (delay > 16) delay = 16;
        if (delay < 1) delay = 1;
        usleep(delay * 1000);
    }

    dash_disp_shutdown();
    return 0;
}
