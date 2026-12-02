param([switch]$Stop)
$ErrorActionPreference = 'Stop'
$taskTool = $PSScriptRoot
$taskOutput = Join-Path $taskTool 'output'
$taskPython = Join-Path $taskTool '.venv\Scripts\python.exe'
$taskWatcher = Join-Path $taskTool 'watch.py'
$taskPidFile = Join-Path $taskOutput '.watch-process.json'
if (Test-Path -LiteralPath $taskPidFile) {
    $taskSaved = Get-Content -Raw -LiteralPath $taskPidFile | ConvertFrom-Json
    $taskProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $([int]$taskSaved.pid)" -ErrorAction SilentlyContinue
    $taskMatches = $taskProcess -and $taskProcess.ExecutablePath -eq $taskPython -and $taskProcess.CommandLine.Contains($taskWatcher)
    if ($taskMatches) {
        if ($Stop) {
            Stop-Process -Id $taskProcess.ProcessId
            Write-Output 'Storage watcher stopped. The last report is retained.'
        } else {
            Write-Output 'Storage watcher is already running.'
        }
        return
    }
}
if ($Stop) { Write-Output 'No matching storage watcher is running.'; return }
if (-not (Test-Path -LiteralPath $taskPython)) {
    throw 'Create tools/storage_audit/.venv and install requirements.txt first. See README.md.'
}
if (-not (Test-Path -LiteralPath (Join-Path $taskOutput 'data.json'))) {
    throw 'Create the initial report with scan.py first.'
}
$taskArguments = @('-u', ('"' + $taskWatcher + '"'))
$taskNewProcess = Start-Process -FilePath $taskPython -ArgumentList $taskArguments -WindowStyle Hidden -PassThru -WorkingDirectory $taskTool -RedirectStandardOutput (Join-Path $taskOutput 'watch.log') -RedirectStandardError (Join-Path $taskOutput 'watch-error.log')
@{ pid = $taskNewProcess.Id } | ConvertTo-Json | Set-Content -LiteralPath $taskPidFile -Encoding UTF8
Write-Output "Storage watcher started (PID $($taskNewProcess.Id))."
