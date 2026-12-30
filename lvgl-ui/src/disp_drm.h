#pragma once

#include "lvgl.h"

#define DASH_LOG_W 1024
#define DASH_LOG_H 768
#define DASH_PHYS_W 1536
#define DASH_PHYS_H 2048

lv_display_t *dash_disp_init(void);
void dash_disp_shutdown(void);
int dash_disp_is_drm(void);
