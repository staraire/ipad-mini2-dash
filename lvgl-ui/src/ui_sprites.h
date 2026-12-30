#pragma once

#include "lvgl.h"

void ui_sprites_init(void);
void ui_pix_digits_set(lv_obj_t *img, int slot, const char *txt, uint32_t fg, uint32_t colon_fg, uint32_t shadow);
const lv_image_dsc_t *ui_weather_icon(const char *name, int large);
const lv_image_dsc_t *ui_junimo_icon(void);
const lv_image_dsc_t *ui_gear_icon(void);
