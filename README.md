# ipad-mini2-dash

2K touch desktop dashboard for **iPad mini 2 (Wi-Fi / `j85`)** running **Orchard Linux (Minimal Alpine)** + **PyQt6 (`linuxfb`)**, paired with a unified **Windows System Tray + Local Web Console** host companion.

## Highlights

- **Modular PyQt6 2K Bento UI (`2048×1536`)** rotated `-90°` onto native `1536×2048` `linuxfb` with `evdevtouch` input and focus-rect-free touch controls (`NoFocus`)
- **8 Live-Switchable Themes** (persisted in `config.json`, switchable via Settings drawer, top bar, Windows console, or `PUT /v1/theme`):
  - `midnight` 深海午夜 · `obsidian` 曜石琥珀 · `nord` 极地冰蓝 · `daylight` 日光纸白
  - `emerald` 翠竹森林 · `cyber` 赛博霓虹 · `espresso` 焦糖拿铁 · `sakura` 樱花暖白
- **Weather Card (Open-Meteo, no API key required)**: home 3-day mini forecast + tap-to-open 5-day detail overlay + 6 preset cities and custom city API (`PUT /v1/weather/city`), refreshed every 20 min
- **AI 5h & Weekly Quotas + Token Usage**: always-visible 3-pool bars (`Gemini`, `Claude & GPT`, `Codex`) + today/7d/30d token breakdown & daily chart; automatically shows offline state while preserving cached data when the Windows host is away
- **MCP Todo Board (Zero-Secret Setup)**: directly polls a LAN note MCP server every 5 min (caches in memory / `/tmp` tmpfs); supports completing active journal tasks (`- [x]` + `✅ YYYY-MM-DD`) while keeping project checklists strictly read-only
- **Hardware Power & Display Protection**:
  - 3-state battery indicator (`未插线` / `已插线未充` / `充电中`)
  - Hardware charge window **`78%` start → `80%` stop** (persisted via OpenRC `battery-limit`)
  - Night auto-off **`18:00–07:00`** (`0%` backlight) with 5-minute tap-to-wake; manual brightness slider clamped to **`40%–100%`**

## Repository Structure

```text
ipad-mini2-dash/
├── config/
│   ├── config.example.json          # Default dashboard config template
│   └── mcp.example.json             # Placeholder MCP Todo config (never commit real secrets)
├── docs/
│   ├── SETUP.md                     # Complete Orchard Linux flashing & setup guide
│   └── AI_RUNBOOK.md                # End-to-end DFU-only AI-guided flashing & recovery runbook
├── openrc/
│   ├── ipad-dash                    # OpenRC service for the PyQt6 dashboard
│   ├── orchard-a7-wifi              # Auto-start A7 HSIC Wi-Fi (BCM43241 / a7-wifi-start)
│   └── battery-limit                # Persist 78%-80% hardware charge thresholds
├── scripts/
│   ├── ipad_host_agent.py           # Unified Windows host companion (AI push + SSH telemetry + Web console)
│   ├── host_ui.html                 # Self-contained Dark Bento GUI for http://127.0.0.1:17833
│   ├── win_tray.py                  # Native Win32 system tray icon & context menu (stdlib ctypes)
│   ├── run_host_agent_hidden.vbs    # Silent logon launcher (tray ON, no console window)
│   ├── open_console.vbs             # Silent Desktop shortcut launcher (opens Edge --app window)
│   ├── collect_telemetry.ps1        # Standalone fallback SSH telemetry script
│   └── deploy.ps1                   # One-command deploy from Windows over SSH
└── src/
    ├── dash_qt.py                   # Main 2K PyQt6 dashboard + detail overlays + settings drawer
    ├── dash.py                      # Legacy Pillow/numpy framebuffer renderer
    └── dash_modules/
        ├── theme.py                 # 8 palettes, dynamic QSS builder, formatting helpers
        ├── weather.py               # Open-Meteo async worker & city geocoding
        ├── mcp_todos.py             # LAN MCP note client, Gantt-compatible parser & worker
        ├── http_api.py              # Local LAN HTTP API server (:17832)
        └── widgets.py               # Custom-painted widgets (Battery, Ring, Sparkline, QuotaBar, etc.)
```

## Windows Host Companion (`iPadMini2HostAgent`)

The Windows companion runs silently as a **single unified service** (zero pip dependencies, zero console flashes):

- **AI Quota & Token Push** (default every **120 s**): reads Antigravity `usage-monitor` CLI quotas, Codex session `rate_limits`, and read-only `cc-switch.db` token stats, pushing to `PUT http://<IPAD_IP>:17832/v1/ai-usage` (bypasses local proxy).
- **SSH Hardware Telemetry** (default every **300 s**): pulls battery %, voltage, current, temp, RAM, disk, and filtered `dmesg` alerts via SSH into local gitignored `logs/telemetry-YYYY-MM-DD.jsonl` and `logs/alerts.log`.
- **Local Web Console (`http://127.0.0.1:17833`)**: view live iPad status, AI 5h/weekly quotas, push/collect immediately, switch all 8 themes, change weather city, tune intervals, and inspect logs.

### How to Open the GUI
- **Desktop shortcut**: run `scripts/open_console.vbs` via `wscript.exe //B` (opens standalone Edge `--app=` window; starts daemon if not running).
- **System Tray icon**: left-click/double-click opens the console; right-click offers *打开控制台 / 立即推送 AI 额度 / 立即抓取遥测 / 打开日志目录 / 退出后台程序*.
- **Direct browser**: `http://127.0.0.1:17833` (loopback only).

### Register Auto-Start Scheduled Task (Windows)

```powershell
$action = New-ScheduledTaskAction -Execute "wscript.exe" -Argument '//B "D:\gitea\ipad-mini2-dash\scripts\run_host_agent_hidden.vbs"' -WorkingDirectory "D:\gitea\ipad-mini2-dash"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Seconds 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "iPadMini2HostAgent" -Action $action -Trigger $trigger -Settings $settings -Force
Start-ScheduledTask -TaskName "iPadMini2HostAgent"
```

## iPad LAN HTTP API (`:17832`)

| Method & Path | Purpose |
| --- | --- |
| `GET /v1/health` | Live status (`theme`, `city`, `weather_freshness`, `ai_usage_online`, `quota_pools`, `todo_freshness`, `todo_count`) |
| `PUT /v1/ai-usage` | Receive AI 5h/weekly quotas & token usage windows (cached in `/tmp` tmpfs) |
| `PUT /v1/theme` | Switch theme live (`{"theme": "nord"}`) and persist to `config.json` |
| `PUT /v1/weather/city` | Change weather city (`{"city": "..."}`) and trigger Open-Meteo fetch |
| `GET / PUT /v1/todos` | Push/read fallback todo items when MCP is not configured |

## MCP Todo Board Privacy Setup

Real MCP URLs, Bearer tokens, and vault names are **never committed to Git** (`.gitignore` excludes `config/local*.json`, `*secrets*.json`, `.desktop-secrets.json`, and `logs/`).

Copy [config/mcp.example.json](config/mcp.example.json) directly to `/opt/ipad-dash/secrets.json` on the iPad with `chmod 600` and fill in your real endpoint and token. Restart `ipad-dash` to enable live sync.

## Hardware & OS

- **Device**: iPad mini 2 Wi-Fi (`j85` / `iPad4,4`, Apple A7 `S5L8960X`, 952 MB RAM, 32 GB split `22 GB iPadOS + 10 GB Alpine`)
- **OS**: Orchard Linux Minimal Alpine (`7.4.0-orchard-apple-4k`, `aarch64`)
- **Display**: `/dev/fb0` (native `1536×2048` BGRA 32bpp, rotated `-90°` landscape `2048×1536`)
- **Touch**: `/dev/input/event1` (`apple_z2`)

## Dependencies on iPad (Alpine)

```sh
apk add --no-cache py3-qt6 qt6-qtsvg py3-qtawesome font-wqy-zenhei font-dejavu
```

## Deploy from Windows

```powershell
# Deploy src/dash_qt.py + src/dash_modules/*.py and restart ipad-dash
.\scripts\deploy.ps1 -HostName <IPAD_IP> -User tablet

# Also sync OpenRC service files
.\scripts\deploy.ps1 -HostName <IPAD_IP> -User tablet -UpdateServices
```

## Desktop Preview

```powershell
python .\src\dash_qt.py --desktop
```

## Guides

- [docs/SETUP.md](docs/SETUP.md) — Orchard Linux flashing, Wi-Fi, and battery protection guide
- [docs/AI_RUNBOOK.md](docs/AI_RUNBOOK.md) — Repeatable DFU-only AI-guided flashing & recovery runbook

## Roadmap

- [x] Modular PyQt6 2K Bento dashboard with detail overlays and touch-friendly `NoFocus` controls
- [x] 8 live-switchable themes persisted across restarts
- [x] Open-Meteo weather card (3-day home strip, 5-day forecast, editable city)
- [x] AI 5h/weekly quotas + Token usage stats with offline cache tolerance
- [x] MCP Todo Board (Gantt-compatible scan, linked project deduplication, read-only big tasks)
- [x] Unified Windows System Tray + Local Web Console + SSH hardware telemetry
- [x] `78%–80%` hardware charge protection & `18:00–07:00` night auto-off (`40%` min manual brightness)
- [ ] Optional OpenRC `supervise-daemon` watchdog for `ipad-dash`
