param(
  [string]$BuildRoot = "C:/a",
  [string]$SdkRoot = "$env:TEMP/robotable-apk-20261111/sdk",
  [string]$GradleHome = "C:/r573j",
  [string]$JdkHome = "C:/Users/rlead/.jdks/temurin-21.0.11",
  [string]$Architectures = "arm64-v8a",
  [long]$ReserveBytes = 1073741824
)
$ErrorActionPreference = 'Stop'
if ($Architectures -notmatch '^(arm64-v8a|armeabi-v7a|x86_64|x86)(,(arm64-v8a|armeabi-v7a|x86_64|x86))*$') { throw 'Invalid ABI list' }
$android = Join-Path (Resolve-Path -LiteralPath $BuildRoot).Path 'android'
if (-not (Test-Path -LiteralPath (Join-Path $android 'gradlew.bat'))) { throw 'Missing prepared native build copy' }
$env:JAVA_HOME = $JdkHome
$env:ANDROID_HOME = $SdkRoot
$env:ANDROID_SDK_ROOT = $SdkRoot
$env:GRADLE_USER_HOME = $GradleHome
$env:EXPO_NO_TELEMETRY = '1'
$disk = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($android))
if ($disk.AvailableFreeSpace -lt 2*$ReserveBytes) { throw 'Insufficient free space; no build started' }
$logBase = Join-Path $env:TEMP ('robotable-apk-20261111/root-source-build-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
$command = 'gradlew.bat :app:assembleRelease --no-daemon --max-workers=1 -PreactNativeArchitectures=' + $Architectures
$process = Start-Process -FilePath $env:ComSpec -ArgumentList @('/d','/c',$command) -WorkingDirectory $android -WindowStyle Hidden -RedirectStandardOutput ($logBase+'.stdout.log') -RedirectStandardError ($logBase+'.stderr.log') -PassThru
Write-Output "Build PID $($process.Id); logs $logBase; ABI $Architectures"
$spaceAbort = $false
while (-not $process.WaitForExit(2000)) {
  if ($disk.AvailableFreeSpace -lt $ReserveBytes) {
    $spaceAbort = $true
    $process.Kill($true)
    $process.WaitForExit()
    break
  }
}
$process.Refresh()
[pscustomobject]@{exit_code=$process.ExitCode;space_abort=$spaceAbort;free_bytes=$disk.AvailableFreeSpace;log_base=$logBase} | ConvertTo-Json -Compress
if ($spaceAbort) { exit 90 }
exit $process.ExitCode
