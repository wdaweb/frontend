# 建立 Windows 工作排程：每天 21:00 執行 scheduler\daily-batch-sync.ps1（只需執行一次）
# 用法：在專案根目錄的 PowerShell 執行
#   powershell -ExecutionPolicy Bypass -File scheduler\register-daily-batch-sync.ps1
# 改時間：加上 -At 12:00；重新執行會覆蓋舊設定
param([string]$At = '21:00')

$TaskName = 'WDA 招生網 - 每日同步報名人數'
$Script   = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'daily-batch-sync.ps1'

$Action   = New-ScheduledTaskAction -Execute 'powershell.exe' `
            -Argument ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $Script)
$Trigger  = New-ScheduledTaskTrigger -Daily -At $At
# StartWhenAvailable：錯過時間（關機或睡眠）時，開機或喚醒後補跑一次
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable `
            -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Description '從台灣就業通同步招生期別與報名人數，有變更才 commit 並 push（紀錄：scheduler\logs）' -Force | Out-Null

Write-Host "已建立排程「$TaskName」：每天 $At 執行"
Write-Host "立即測試一次：Start-ScheduledTask -TaskName '$TaskName'"
