# Run daily reports: stats report and DB backup
Set-StrictMode -Version Latest
$here = Split-Path -Parent $MyInvocation.MyCommand.Definition
Write-Output "Running daily reports from $here"

$py = Join-Path $env:USERPROFILE ".virtualenvs\.venv-1\Scripts\python.exe"
$report = Join-Path $here 'stats_report.py'
$backup = Join-Path $here 'backup_db.py'

$logdir = Join-Path $here 'logs'
If (!(Test-Path $logdir)) { New-Item -ItemType Directory -Path $logdir | Out-Null }
$ts = Get-Date -Format 'yyyyMMdd_HHmmss'
$log = Join-Path $logdir "daily_report_$ts.log"

Write-Output "Starting stats_report.py" | Tee-Object -FilePath $log -Append
& $py $report 2>&1 | Tee-Object -FilePath $log -Append

Write-Output "Starting backup_db.py" | Tee-Object -FilePath $log -Append
& $py $backup 2>&1 | Tee-Object -FilePath $log -Append

Write-Output "Done. Logs: $log"
