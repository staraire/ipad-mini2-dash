# ipad-mini2-dash

Lightweight 2K touch dashboard for **iPad mini 2 (Wi-Fi / `j85`)** running **Orchard Linux (Minimal Alpine)**.

- Partial-refresh (`dirty rectangle`) + zero-copy `numpy` `mmap` rendering directly to `/dev/fb0` (`2048×1536`, **~14 ms** per second tick)
- Dark Bento card layout with crisp FreeType/Pillow vector CJK & sans/mono typography
- Touch-driven slide-over Settings drawer (`/dev/input/event1` + Home/Power keys on `/dev/input/event0`)
- Live hardware brightness drag slider, night auto-off schedule (`23:00–07:00`), and manual sleep / touch-to-wake
- Hardware battery charge protection (`70%` start → `80%` stop) persisted via OpenRC
- Extensible `config.json` slots reserved for Windows PC telemetry, weather API, and custom plugins

## Repository Structure

```text
ipad-mini2-dash/
├── docs/
│   └── SETUP.md                 # Complete Orchard Linux flashing & setup guide
├── src/
│   └── dash.py                  # Main 2K partial-refresh Bento dashboard + touch drawer
├── config/
│   └── config.example.json      # Default configuration template
├── openrc/
│   ├── ipad-dash                # OpenRC service for the dashboard
│   ├── orchard-a7-wifi          # Auto-start A7 HSIC Wi-Fi (BCM43241 / a7-wifi-start)
│   └── battery-limit            # Persist 70%-80% hardware charge thresholds
└── scripts/
    └── deploy.ps1               # One-command deploy from Windows over SSH
```

## Flashing & Setup Guide

See [docs/SETUP.md](docs/SETUP.md) for the complete step-by-step guide: Ubuntu persistent USB creation, DFU/Orchard Linux installation, handling double APFS snapshots, enabling A7 HSIC Wi-Fi, configuring 70%–80% battery protection, and re-booting with `orchard launch`.

## Hardware & OS

- **Device**: iPad mini 2 Wi-Fi (`j85` / `iPad4,4`, Apple A7 `S5L8960X`, 952 MB RAM, 32 GB split `22 GB iPadOS + 10 GB Alpine`)
- **OS**: Orchard Linux Minimal Alpine (`7.4.0-orchard-apple-4k`, `aarch64`)
- **Display**: `/dev/fb0` (native `1536×2048` BGRA 32bpp, rotated 180° landscape `2048×1536`)
- **Touch**: `/dev/input/event1` (`apple_z2`, `0..1535 × 0..2047`)

## Dependencies on iPad (Alpine)

```sh
apk add --no-cache py3-pillow py3-numpy font-wqy-zenhei font-dejavu
```

## Deploy from Windows

```powershell
# Deploy src/dash.py and restart ipad-dash (prompts for doas password)
.\scripts\deploy.ps1 -HostName 192.168.66.7 -User tablet

# Also sync OpenRC service files
.\scripts\deploy.ps1 -HostName 192.168.66.7 -User tablet -UpdateServices
```

## Roadmap

- [x] Partial-refresh 2K Dark Bento clock + live CPU/RAM rings + sparkline + device status
- [x] Touch Settings drawer with draggable brightness slider & night schedule
- [x] 70%–80% hardware battery charge protection & A7 HSIC Wi-Fi auto-start
- [ ] Windows PC hardware monitor JSON feed (CPU / GPU / RAM / temp / net)
- [ ] Weather card integration
- [ ] Theme switcher (StandBy / Dark Bento / Telemetry HUD / Warm Paper)
