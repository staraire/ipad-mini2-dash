param(
    [string]$HostName = "192.168.66.7",
    [string]$User = "tablet",
    [string]$OutDir = "",
    [int]$IntervalSeconds = 300,
    [switch]$Once
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) {
    $OutDir = Join-Path $RepoRoot "logs"
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$RemotePy = @'
import json, os, re, subprocess
from datetime import datetime, timezone

def rd(p, d=""):
    try:
        with open(p, "r") as f:
            return f.read().strip()
    except OSError:
        return d

def rdi(p, d=None):
    try:
        return int(rd(p))
    except (TypeError, ValueError):
        return d

def statvfs_gb(path):
    try:
        s = os.statvfs(path)
        return round((s.f_bavail * s.f_frsize) / (1024 ** 3), 2)
    except OSError:
        return None

def statvfs_pct(path):
    try:
        s = os.statvfs(path)
        tot = s.f_blocks * s.f_frsize
        if tot <= 0:
            return None
        used = (s.f_blocks - s.f_bfree) * s.f_frsize
        return round(used * 100.0 / tot, 1)
    except OSError:
        return None

mem = {}
try:
    with open("/proc/meminfo") as f:
        for line in f:
            p = line.split()
            if len(p) >= 2:
                mem[p[0].rstrip(":")] = int(p[1])
except OSError:
    pass

total_mb = round(mem.get("MemTotal", 0) / 1024, 1)
avail_mb = round(mem.get("MemAvailable", mem.get("MemFree", 0)) / 1024, 1)
swap_used_mb = round((mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)) / 1024, 1)

dash_pid, dash_rss_mb = None, None
try:
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        cmd = rd(f"/proc/{pid}/cmdline", "")
        if "dash_qt.py" in cmd:
            dash_pid = int(pid)
            st = rd(f"/proc/{pid}/status", "")
            m = re.search(r"VmRSS:\s+(\d+)\s+kB", st)
            if m:
                dash_rss_mb = round(int(m.group(1)) / 1024, 1)
            break
except OSError:
    pass

alerts = []
try:
    dm = subprocess.check_output(["dmesg"], stderr=subprocess.DEVNULL, timeout=4).decode("utf-8", "replace")
    pat = re.compile(r"I/O error|RTKit crashed|I/O stuck|EXT4-fs|tristar|charger|Out of memory|oom-kill|panic", re.I)
    alerts = [ln for ln in dm.splitlines() if pat.search(ln) and "PANICLOG not yet written" not in ln][-15:]
except Exception:
    pass

dash_log = []
try:
    with open("/var/log/ipad-dash.log", "r", encoding="utf-8", errors="replace") as f:
        dash_log = [ln.rstrip() for ln in f.readlines() if ln.strip()][-5:]
except OSError:
    pass

up_s = None
try:
    up_s = round(float(rd("/proc/uptime", "0").split()[0]), 1)
except ValueError:
    pass

bat = "/sys/class/power_supply/battery"
chg = "/sys/class/power_supply/lightning"
obj = {
    "ts": datetime.now(timezone.utc).isoformat(),
    "reachable": True,
    "uptime_s": up_s,
    "loadavg": rd("/proc/loadavg", ""),
    "battery": {
        "capacity": rdi(f"{bat}/capacity"),
        "status": rd(f"{bat}/status"),
        "voltage_uv": rdi(f"{bat}/voltage_now"),
        "current_ua": rdi(f"{bat}/current_now"),
        "temp_deci_c": rdi(f"{bat}/temp"),
        "start_thr": rdi(f"{bat}/charge_control_start_threshold"),
        "end_thr": rdi(f"{bat}/charge_control_end_threshold"),
    },
    "charger": {
        "online": rdi(f"{chg}/online"),
        "usb_type": rd(f"{chg}/usb_type"),
        "input_limit_ua": rdi(f"{chg}/input_current_limit"),
    },
    "mem": {
        "total_mb": total_mb,
        "avail_mb": avail_mb,
        "swap_used_mb": swap_used_mb,
    },
    "dash": {
        "pid": dash_pid,
        "rss_mb": dash_rss_mb,
    },
    "disk": {
        "root_free_gb": statvfs_gb("/"),
        "tmp_used_pct": statvfs_pct("/tmp"),
        "log_used_pct": statvfs_pct("/var/log"),
    },
    "dmesg_alerts": alerts,
    "dash_log_tail": dash_log,
}
print(json.dumps(obj, ensure_ascii=False))
'@

$RemoteB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($RemotePy.Replace("`r`n", "`n")))
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Invoke-CollectOnce {
    $now = Get-Date
    $tsLocal = $now.ToString("yyyy-MM-ddTHH:mm:ssK")
    $logFile = Join-Path $OutDir ("telemetry-" + $now.ToString("yyyy-MM-dd") + ".jsonl")
    $alertFile = Join-Path $OutDir "alerts.log"

    $raw = $null
    $sshErr = $null
    $prevEap = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $target = "$User@$HostName"
        $raw = & ssh -o ConnectTimeout=5 -o BatchMode=yes -o LogLevel=ERROR -o StrictHostKeyChecking=no -o UserKnownHostsFile=NUL $target "echo $RemoteB64 | base64 -d | python3 -" 2>&1
        $exitCode = $LASTEXITCODE
    } catch {
        $exitCode = 1
        $sshErr = $_.Exception.Message
    } finally {
        $ErrorActionPreference = $prevEap
    }

    $jsonLine = $null
    if ($exitCode -eq 0 -and $raw) {
        $candidate = ($raw | Where-Object { $_ -is [string] -and $_.Trim().StartsWith("{") } | Select-Object -Last 1)
        if ($candidate) {
            try {
                $parsed = $candidate | ConvertFrom-Json
                $parsed | Add-Member -NotePropertyName "ts_local" -NotePropertyValue $tsLocal -Force
                $jsonLine = ($parsed | ConvertTo-Json -Depth 6 -Compress)

                $critical = @($parsed.dmesg_alerts | Where-Object { $_ -match "I/O error|RTKit crashed|EXT4-fs error|Out of memory" })
                if ($critical.Count -gt 0) {
                    $alertMsg = "[$tsLocal] CRITICAL: " + ($critical -join " | ") + "`n"
                    [System.IO.File]::AppendAllText($alertFile, $alertMsg, $Utf8NoBom)
                }
            } catch {
                $exitCode = 1
                $sshErr = "JSON parse error: $($_.Exception.Message)"
            }
        } else {
            $exitCode = 1
            $sshErr = "Empty JSON output"
        }
    }

    if (-not $jsonLine) {
        if (-not $sshErr) { $sshErr = (($raw | Out-String).Trim()) }
        $failObj = [ordered]@{
            ts_local  = $tsLocal
            reachable = $false
            error     = $sshErr
        }
        $jsonLine = ($failObj | ConvertTo-Json -Compress)
        [System.IO.File]::AppendAllText($alertFile, "[$tsLocal] UNREACHABLE: $sshErr`n", $Utf8NoBom)
    }

    [System.IO.File]::AppendAllText($logFile, $jsonLine + "`n", $Utf8NoBom)
    Write-Output $jsonLine
}

if ($Once) {
    Invoke-CollectOnce
} else {
    while ($true) {
        Invoke-CollectOnce
        Start-Sleep -Seconds $IntervalSeconds
    }
}
