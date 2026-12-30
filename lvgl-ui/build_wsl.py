#!/usr/bin/env python3
"""Cross-compile our LVGL 9.6.0 dashboard UI inside WSL using external LVGL & Zig.

Upstream LVGL source is NEVER copied into this repository.
Override paths via env vars: LVGL_DIR, ZIG_BIN, OUT_DIR.
"""
import os
import pathlib
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
SRC_DIR = HERE / "src"
LVGL_DIR = pathlib.Path(os.environ.get("LVGL_DIR", str(pathlib.Path.home() / "lvgl-bench" / "lvgl")))
ZIG_BIN = os.environ.get("ZIG_BIN", str(pathlib.Path.home() / "lvgl-bench" / "zig" / "zig"))
OUT_DIR = pathlib.Path(os.environ.get("OUT_DIR", str(pathlib.Path.home() / "lvgl-bench" / "out")))
OBJ_DIR = OUT_DIR / "obj"
CONF_DIR = OUT_DIR / "conf"

if not LVGL_DIR.is_dir():
    sys.exit(f"LVGL_DIR not found: {LVGL_DIR}")
if not pathlib.Path(ZIG_BIN).is_file():
    sys.exit(f"ZIG_BIN not found: {ZIG_BIN}")

OBJ_DIR.mkdir(parents=True, exist_ok=True)
CONF_DIR.mkdir(parents=True, exist_ok=True)

# Generate lv_conf.h from upstream lv_conf_template.h into OUT_DIR (never inside repo)
tpl = (LVGL_DIR / "lv_conf_template.h").read_text(encoding="utf-8")
tpl = tpl.replace('#if 0 /* Set this to "1" to enable content */', "#if 1 /* Enabled by build_wsl.py */", 1)
overrides = {
    "LV_MEM_SIZE": "(32U * 1024U * 1024U)",
    "LV_USE_OS": "LV_OS_PTHREAD",
    "LV_DEF_REFR_PERIOD": "16",
    "LV_DRAW_SW_DRAW_UNIT_CNT": "2",
    "LV_USE_DRAW_SW_ASM": "LV_DRAW_SW_ASM_NEON",
    "LV_USE_TINY_TTF": "1",
    "LV_TINY_TTF_FILE_SUPPORT": "1",
    "LV_TINY_TTF_CACHE_GLYPH_CNT": "512",
    "LV_TINY_TTF_CACHE_KERNING_CNT": "512",
    "LV_USE_TJPGD": "1",
    "LV_USE_FS_POSIX": "1",
    "LV_FS_POSIX_LETTER": "'A'",
    "LV_USE_SYSMON": "1",
    "LV_USE_PERF_MONITOR": "0",
    "LV_FONT_MONTSERRAT_14": "1",
    "LV_FONT_MONTSERRAT_20": "1",
    "LV_FONT_MONTSERRAT_24": "1",
    "LV_FONT_MONTSERRAT_32": "1",
    "LV_FONT_MONTSERRAT_48": "1",
    "LV_FONT_DEFAULT": "LV_FONT_DEFAULT_MONTSERRAT_24",
    "LV_USE_DEMO_BENCHMARK": "0",
    "LV_USE_DEMO_WIDGETS": "0",
}
for k, v in overrides.items():
    tpl, n = re.subn(rf"^(#define\s+{k}\s+).*$", rf"\g<1>{v}", tpl, flags=re.M)
    if n == 0:
        print(f"WARN: macro {k} not found in template")
conf_path = CONF_DIR / "lv_conf.h"
if not conf_path.exists() or conf_path.read_text(encoding="utf-8") != tpl:
    conf_path.write_text(tpl, encoding="utf-8")
conf_mtime = conf_path.stat().st_mtime

sources = sorted(SRC_DIR.glob("*.c"))
for p in (LVGL_DIR / "src").rglob("*"):
    if p.suffix not in (".c", ".S"):
        continue
    s = str(p).lower()
    if p.suffix == ".S" and ("neon" not in s and "arm64" not in s and "aarch64" not in s):
        continue
    if any(skip in s for skip in (
        "helium", "riscv", "x86", "pxp", "vg_lite", "nxp", "renesas",
        "dave2d", "dma2d", "nema", "sdl", "glfw", "x11", "wayland",
        "drivers/display/fb", "drivers/evdev",
    )):
        continue
    sources.append(p)

print(f"Compiling {len(sources)} source files -> {OUT_DIR / 'ipad-dash-lvgl'}...", flush=True)

CFLAGS = [
    ZIG_BIN, "cc", "-target", "aarch64-linux-musl", "-O3",
    "-DLV_CONF_INCLUDE_SIMPLE",
    f"-I{CONF_DIR}",
    f"-I{SRC_DIR}",
    f"-I{LVGL_DIR}",
    "-pthread",
    "-Wno-everything",
]


def compile_one(src: pathlib.Path):
    is_app = src.is_relative_to(SRC_DIR)
    tag = "app_" + src.name if is_app else "lv_" + src.relative_to(LVGL_DIR).as_posix().replace("/", "_")
    out = OBJ_DIR / (tag + ".o")
    if not is_app and out.exists() and out.stat().st_mtime >= src.stat().st_mtime and out.stat().st_mtime >= conf_mtime:
        return out, None
    res = subprocess.run(CFLAGS + ["-c", str(src), "-o", str(out)], capture_output=True, text=True)
    if res.returncode != 0:
        return out, f"{src}:\n{res.stderr[:1200]}"
    return out, None


objs = []
errors = []
with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
    for out, err in ex.map(compile_one, sources):
        if err:
            errors.append(err)
        else:
            objs.append(str(out))

if errors:
    print(f"BUILD FAILED ({len(errors)} errors):")
    for e in errors[:5]:
        print(e)
    sys.exit(1)

out_bin = OUT_DIR / "ipad-dash-lvgl"
link_cmd = [ZIG_BIN, "cc", "-target", "aarch64-linux-musl", "-static", "-O3"] + objs + ["-lm", "-lpthread", "-o", str(out_bin)]
res = subprocess.run(link_cmd, capture_output=True, text=True)
if res.returncode != 0:
    print("LINK FAILED:")
    print(res.stderr[:2500])
    sys.exit(1)

print(f"SUCCESS: {out_bin} ({out_bin.stat().st_size / 1048576:.2f} MiB)")
