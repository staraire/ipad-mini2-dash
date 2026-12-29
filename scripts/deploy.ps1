param(
    [string]$HostName = "192.168.66.7",
    [string]$User = "tablet",
    [switch]$UpdateServices
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Target = "$User@$HostName"

$DoasPw = $env:IPAD_DOAS_PW
if (-not $DoasPw) {
    $sec = Read-Host "Enter doas password for $Target" -AsSecureString
    $ptr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try { $DoasPw = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($ptr) }
    finally { [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

Write-Host "==> Uploading src/dash_qt.py and src/dash_modules/*.py to $Target ..."
ssh -o StrictHostKeyChecking=no $Target "rm -rf /home/$User/dash-deploy && mkdir -p /home/$User/dash-deploy/dash_modules"

$dashContent = (Get-Content -Raw -Encoding UTF8 "$RepoRoot\src\dash_qt.py").Replace("`r`n", "`n")
$dashContent | ssh -o StrictHostKeyChecking=no $Target "tr -d '\r' > /home/$User/dash-deploy/dash_qt.py"

$wdContent = (Get-Content -Raw -Encoding UTF8 "$RepoRoot\src\dash_watchdog.py").Replace("`r`n", "`n")
$wdContent | ssh -o StrictHostKeyChecking=no $Target "tr -d '\r' > /home/$User/dash-deploy/dash_watchdog.py"

Get-ChildItem -Path "$RepoRoot\src\dash_modules" -Filter "*.py" | ForEach-Object {
    Write-Host "    -> dash_modules/$($_.Name)"
    $modContent = (Get-Content -Raw -Encoding UTF8 $_.FullName).Replace("`r`n", "`n")
    $modContent | ssh -o StrictHostKeyChecking=no $Target "tr -d '\r' > /home/$User/dash-deploy/dash_modules/$($_.Name)"
}

$wpDir = "$RepoRoot\src\dash_modules\wallpapers"
$hasWallpapers = $false
if (Test-Path $wpDir) {
    $wpFiles = Get-ChildItem -Path $wpDir -File | Where-Object { $_.Extension -match '\.(jpg|jpeg|png)$' }
    if ($wpFiles.Count -gt 0) {
        $hasWallpapers = $true
        ssh -o StrictHostKeyChecking=no $Target "mkdir -p /home/$User/dash-deploy/dash_modules/wallpapers"
        foreach ($wf in $wpFiles) {
            Write-Host "    -> dash_modules/wallpapers/$($wf.Name) (binary b64)"
            $wfB64 = [Convert]::ToBase64String([System.IO.File]::ReadAllBytes($wf.FullName))
            $wfB64 | ssh -o StrictHostKeyChecking=no $Target "tr -d '\r\n' | base64 -d > /home/$User/dash-deploy/dash_modules/wallpapers/$($wf.Name)"
        }
    }
}

$wpCopy = if ($hasWallpapers) { "mkdir -p /opt/ipad-dash/dash_modules/wallpapers && cp -f /home/$User/dash-deploy/dash_modules/wallpapers/* /opt/ipad-dash/dash_modules/wallpapers/ && " } else { "" }
$installCmd = "mkdir -p /opt/ipad-dash/dash_modules && " +
    "cp -f /home/$User/dash-deploy/dash_qt.py /opt/ipad-dash/dash_qt.py && " +
    "cp -f /home/$User/dash-deploy/dash_watchdog.py /opt/ipad-dash/dash_watchdog.py && " +
    "cp -f /home/$User/dash-deploy/dash_modules/*.py /opt/ipad-dash/dash_modules/ && " +
    $wpCopy +
    "chmod +x /opt/ipad-dash/dash_qt.py /opt/ipad-dash/dash_watchdog.py && " +
    "rm -rf /home/$User/dash-deploy && rc-service ipad-dash restart"

if ($UpdateServices) {
    Write-Host "==> Uploading OpenRC services ..."
    foreach ($svc in @("ipad-dash", "orchard-a7-wifi", "battery-limit")) {
        $svcContent = (Get-Content -Raw -Encoding UTF8 "$RepoRoot\openrc\$svc").Replace("`r`n", "`n")
        $svcContent | ssh -o StrictHostKeyChecking=no $Target "tr -d '\r' > /home/$User/dash-deploy/$svc"
    }
    $installCmd = 'mkdir -p /opt/ipad-dash/dash_modules && ' +
        'cp -f /home/' + $User + '/dash-deploy/dash_qt.py /opt/ipad-dash/dash_qt.py && ' +
        'cp -f /home/' + $User + '/dash-deploy/dash_watchdog.py /opt/ipad-dash/dash_watchdog.py && ' +
        'cp -f /home/' + $User + '/dash-deploy/dash_modules/*.py /opt/ipad-dash/dash_modules/ && ' +
        $wpCopy +
        'chmod +x /opt/ipad-dash/dash_qt.py /opt/ipad-dash/dash_watchdog.py && ' +
        'for s in ipad-dash orchard-a7-wifi battery-limit; do cp -f "/home/' + $User + '/dash-deploy/$s" "/etc/init.d/$s" && chmod +x "/etc/init.d/$s"; done && ' +
        'rm -rf /home/' + $User + '/dash-deploy && rc-service ipad-dash restart'
}

Write-Host "==> Installing and restarting ipad-dash ..."
$py = @"
import pty, os, time, select, sys
pw = sys.argv[1].encode() + b"\n"
cmd = ["doas", "sh", "-c", sys.argv[2]]
pid, fd = pty.fork()
if pid == 0:
    os.execvp(cmd[0], cmd)
else:
    sent = False
    deadline = time.time() + 25
    while time.time() < deadline:
        r, _, _ = select.select([fd], [], [], 0.5)
        if r:
            try:
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                sys.stdout.write(chunk.decode("utf-8", "replace"))
                sys.stdout.flush()
                if not sent and b"password" in chunk.lower():
                    os.write(fd, pw)
                    sent = True
            except OSError:
                break
        else:
            wp, _ = os.waitpid(pid, os.WNOHANG)
            if wp != 0:
                break
    os.close(fd)
"@
$b64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($py.Replace("`r`n", "`n")))
$pwB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($DoasPw))
$cmdB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($installCmd))
ssh -o StrictHostKeyChecking=no $Target "echo $b64 | base64 -d | python3 - `"`$(echo $pwB64 | base64 -d)`" `"`$(echo $cmdB64 | base64 -d)`""

Write-Host "==> Done! Checking log tail ..."
ssh -o StrictHostKeyChecking=no $Target "tail -n 10 /var/log/ipad-dash.log"
