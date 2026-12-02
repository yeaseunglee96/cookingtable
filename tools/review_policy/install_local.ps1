param(
    [Parameter(Mandatory=$true)][string]$PythonExecutable,
    [string]$InstallDirectory = (Join-Path $env:LOCALAPPDATA 'Robotable\research-review')
)
$ErrorActionPreference = 'Stop'
$policySource = Join-Path $PSScriptRoot '..\..\.gitlab\review_policy.json'
$policy = Get-Content -LiteralPath $policySource -Raw -Encoding UTF8 | ConvertFrom-Json
if ($policy.enabled -eq $false) {
    throw 'The research MR review policy is retired. Do not install the automatic review service.'
}
if (-not (Test-Path -LiteralPath (Join-Path $InstallDirectory 'token.dpapi'))) {
    throw 'Create and approve the dedicated project bot token before installing the service.'
}
New-Item -ItemType Directory -Path $InstallDirectory -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'guard.py') -Destination (Join-Path $InstallDirectory 'guard.py')
Copy-Item -LiteralPath $policySource -Destination (Join-Path $InstallDirectory 'review_policy.json')
$taskPython = Join-Path (Split-Path $PythonExecutable) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $taskPython)) { throw 'pythonw.exe is required for background execution.' }
$taskArguments = '"{0}" --config "{1}" --state-dir "{2}" --token-file "{3}" --log-file "{4}"' -f `
    (Join-Path $InstallDirectory 'guard.py'), (Join-Path $InstallDirectory 'review_policy.json'), `
    (Join-Path $InstallDirectory 'state'), (Join-Path $InstallDirectory 'token.dpapi'), `
    (Join-Path $InstallDirectory 'service.log')
$action = New-ScheduledTaskAction -Execute $taskPython -Argument $taskArguments -WorkingDirectory $InstallDirectory
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Robotable-E109-ResearchReview' -Action $action -Trigger $trigger -Settings $settings -Description 'Assign a teammate and validate the required 60-character research MR comment.' -Force | Out-Null
Start-ScheduledTask -TaskName 'Robotable-E109-ResearchReview'
Write-Output 'Installed Robotable-E109-ResearchReview (once per minute while this Windows account is available).'
