# 注册/更新 Windows 计划任务：每 10 分钟触发一次 GitHub Actions
# 用法：右键「使用 PowerShell 运行」，或在 PowerShell 里执行本文件

$ErrorActionPreference = "Stop"

$script = Join-Path $PSScriptRoot "win_trigger.py"
if (-not (Test-Path $script)) { throw "找不到 $script" }

$python = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $python) { $python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source }
if (-not $python) { throw "找不到 Python，请先安装 Python 3.9+" }

$action = New-ScheduledTaskAction -Execute $python -Argument "`"$script`""

# 从现在起每 10 分钟跑一次，持续 10 年（相当于长期）
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 10) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
    -MultipleInstances IgnoreNew

$action | Out-Null
Register-ScheduledTask -TaskName "BML-MdtResourceLibrary-Trigger" `
    -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description "每 10 分钟触发 ch-TinyBook/BML-MdtResourceLibrary 的 Actions 同步" | Out-Null

Write-Host ""
Write-Host "已注册计划任务：BML-MdtResourceLibrary-Trigger（每 10 分钟）" -ForegroundColor Green
Write-Host "立即测试：  Start-ScheduledTask -TaskName BML-MdtResourceLibrary-Trigger"
Write-Host "查看日志：  $env:LOCALAPPDATA\BML-MdtResourceLibrary\trigger.log"
Write-Host '删除任务：  Unregister-ScheduledTask -TaskName BML-MdtResourceLibrary-Trigger -Confirm:$false'
Write-Host ""
