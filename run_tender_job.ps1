<#
Windows Task Scheduler Setup
1. Open Task Scheduler and create a new task, not a basic task.
2. On General:
   - Name: Eproc Daily Tender Digest
   - Select "Run whether user is logged on or not" if you want background execution.
   - Select "Run with highest privileges" if your browser/driver setup needs it.
3. On Triggers:
   - Add a Daily trigger at the desired local run time.
4. On Actions:
   - Program/script: powershell.exe
   - Add arguments:
     -ExecutionPolicy Bypass -NoProfile -File "E:\VS CODE Backup\Trae\Eproc\eprocure_app\run_tender_job.ps1"
5. On Conditions:
   - Disable "Start the task only if the computer is on AC power" if you want it on battery too.
6. On Settings:
   - Enable "Run task as soon as possible after a scheduled start is missed".
   - Allow the task to be run on demand for manual checks.
7. Verify the SQLite schedule in the app is enabled, or pass `--force` in this script if Task Scheduler should ignore the DB toggle.
#>

param(
    [switch]$Force,
    [switch]$SkipScrape,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$AppRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $AppRoot "backend"
$LogsDir = Join-Path $AppRoot "logs"
$PythonExe = Join-Path $BackendDir "venv\Scripts\python.exe"
$ScriptPath = Join-Path $BackendDir "run_scheduled_digest.py"

if (-not (Test-Path $LogsDir)) {
    New-Item -Path $LogsDir -ItemType Directory | Out-Null
}

if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$LogPath = Join-Path $LogsDir "scheduled_digest_$Timestamp.log"
$Arguments = @($ScriptPath)

if ($Force) {
    $Arguments += "--force"
}
if ($SkipScrape) {
    $Arguments += "--skip-scrape"
}
if ($DryRun) {
    $Arguments += "--dry-run"
}

"[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Starting scheduled digest job." | Tee-Object -FilePath $LogPath
"[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Command: $PythonExe $($Arguments -join ' ')" | Tee-Object -FilePath $LogPath -Append

& $PythonExe @Arguments 2>&1 | Tee-Object -FilePath $LogPath -Append
$ExitCode = $LASTEXITCODE

"[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Job finished with exit code $ExitCode." | Tee-Object -FilePath $LogPath -Append
exit $ExitCode
