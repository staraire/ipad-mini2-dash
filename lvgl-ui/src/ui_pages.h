#pragma once

#include "lvgl.h"
#include "state.h"

typedef enum {
    PAGE_HOME = 0,
    PAGE_TODO,
    PAGE_WEATHER,
    PAGE_AI,
    PAGE_DEVICE,
    PAGE_CALENDAR,
} ui_page_t;

void ui_pages_init(lv_obj_t *scr, lv_event_cb_t back_cb);
void ui_pages_show(ui_page_t page, const dash_state_t *st);
void ui_pages_hide_all(void);
void ui_pages_update(const dash_state_t *st);
ui_page_t ui_pages_active(void);
int ui_pages_is_scrolling(void);
void ui_drawer_open(const dash_state_t *st);
void ui_drawer_close(void);
