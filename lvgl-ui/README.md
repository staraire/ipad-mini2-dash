# lvgl-ui — Performance Dashboard Frontend (LVGL 9.6.0)

This directory contains **only our own LVGL application source code**.
Upstream LVGL 9.6.0 source is **NOT** vendored into this repository — keep it in WSL (e.g. `~/lvgl-bench/lvgl`).

## Architecture
- Fixed logical resolution: **`1024×768`** (2× integer pixel-doubled via dual-core ARM64 NEON transpose to native `1536×2048` portrait display).
- Display backend: Linux KMS/DRM double-buffered VSync page-flipping on `/dev/dri/card1` (zero tearing; automatic `/dev/fb0` fallback).
- Touch input: direct `/dev/input/event1` rotated to match landscape coordinates.
- Fonts & Wallpaper: LVGL built-in `tiny_ttf` reading iPad's `/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc`, and `tjpgd` reading `/opt/ipad-dash/dash_modules/wallpapers/stardew_valley.jpg`.
- Shared Python backend: `src/dash_backend.py` (port `17832` HTTP API + `/tmp/ipad-dash-state.json` + `/tmp/ipad-dash-cmd.sock`, zero PyQt6 imports, zero NAND wear).

## Cross-Compile in WSL (Ubuntu-22.04)
Prerequisites inside WSL:
- `~/lvgl-bench/zig/zig` (Zig `0.13.0` Linux x86_64)
- `~/lvgl-bench/lvgl` (LVGL `v9.6.0` tarball extracted)

```bash
python3 /mnt/d/gitea/ipad-mini2-dash/lvgl-ui/build_wsl.py
# Output: ~/lvgl-bench/out/ipad-dash-lvgl (static aarch64-linux-musl)
```
