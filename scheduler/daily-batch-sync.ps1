# 每日自動同步台灣就業通期別與報名人數（由 Windows 工作排程器執行）
# 流程：抓取台灣就業通 → 更新 cms_data_backup.json 與前台快照的期別 → 有變更才 commit、push
# 紀錄檔：scheduler\logs\batch-sync-日期.log（已列入 .gitignore）

$ErrorActionPreference = 'Continue'
$Repo   = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Server = Join-Path $Repo 'server'
$LogDir = Join-Path $Repo 'scheduler\logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log = Join-Path $LogDir ('batch-sync-{0}.log' -f (Get-Date -Format 'yyyyMMdd'))
$Utf8 = New-Object System.Text.UTF8Encoding $false

function Write-Log([string]$Message) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
    [System.IO.File]::AppendAllText($Log, $line + [Environment]::NewLine, $Utf8)
}

$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = $Utf8

$Python = Join-Path $Server 'venv\Scripts\python.exe'
if (-not (Test-Path $Python)) { $Python = 'python' }

Write-Log '===== 開始每日同步 ====='
Set-Location $Server

# 0. 套件與資料表跟上程式碼版本（requirements.txt 或 migration 有更新時，避免排程因缺套件而失敗）
& $Python -m pip install -q --disable-pip-version-check -r requirements.txt 2>&1 | ForEach-Object { Write-Log ([string]$_) }
& $Python -Xutf8 manage.py migrate --noinput 2>&1 | Where-Object { $_ -notmatch '^\s*(No migrations to apply|Operations to perform|Running migrations|Apply all migrations)' } | ForEach-Object { Write-Log ([string]$_) }

# 1. 抓取台灣就業通（開機後網路可能尚未就緒，連線失敗最多重試 3 次，每次間隔 2 分鐘）
$exitCode = 1
for ($i = 1; $i -le 3; $i++) {
    & $Python -Xutf8 manage.py sync_batches_daily 2>&1 | ForEach-Object { Write-Log ([string]$_) }
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 2) { break }
    Write-Log "台灣就業通連線失敗，第 $i 次；2 分鐘後重試"
    Start-Sleep -Seconds 120
}
if ($exitCode -ne 0) {
    Write-Log "同步失敗（代碼 $exitCode），本次不 commit"
    exit $exitCode
}

# 2. 只 commit 期別相關的兩個檔案，不影響工作區其他未提交的修改
Set-Location $Repo
$Files = @('cms_data_backup.json', 'client/src/data/cmsDefaultSnapshots.ts')
git add -- $Files 2>&1 | ForEach-Object { Write-Log ([string]$_) }
git diff --cached --quiet -- $Files
if ($LASTEXITCODE -eq 0) {
    Write-Log '期別資料無變更，結束'
    exit 0
}

$MsgFile = Join-Path $LogDir 'commit-message.txt'
[System.IO.File]::WriteAllText($MsgFile, ('chore(batches): 每日自動同步台灣就業通報名人數 {0}' -f (Get-Date -Format 'yyyy-MM-dd')), $Utf8)
git commit -F $MsgFile -- $Files 2>&1 | ForEach-Object { Write-Log ([string]$_) }
if ($LASTEXITCODE -ne 0) { Write-Log 'commit 失敗'; exit 1 }

# 3. 先合併遠端更新再推送，避免因其他電腦推送過而被拒絕
git pull --rebase --autostash 2>&1 | ForEach-Object { Write-Log ([string]$_) }
if ($LASTEXITCODE -ne 0) {
    git rebase --abort 2>&1 | Out-Null
    Write-Log 'pull 失敗（可能有衝突），已保留本機 commit，請手動處理後再 push'
    exit 1
}
git push 2>&1 | ForEach-Object { Write-Log ([string]$_) }
if ($LASTEXITCODE -ne 0) { Write-Log 'push 失敗，請檢查 GitHub 登入狀態'; exit 1 }

Write-Log '已推送；GitHub Pages 與 Render 將自動部署'
exit 0
