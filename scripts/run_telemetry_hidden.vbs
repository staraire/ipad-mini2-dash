Set shell = CreateObject("WScript.Shell")
shell.Run "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""D:\gitea\ipad-mini2-dash\scripts\collect_telemetry.ps1"" -Once", 0, False
