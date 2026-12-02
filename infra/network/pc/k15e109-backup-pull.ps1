# S15P31E109-339 (진미리): pull the encrypted DB backups of k15e109 to the infra PC and check that each one opens.
# Runs daily from the Task Scheduler (task "k15e109-backup-pull"); safe to run by hand any time.
#
# The server writes /var/backups/k15e109-db-offsite/k15e109-db-<UTC stamp>.tar.age (age, encrypted to the public key in
# /etc/k15e109-backup/recipients.txt). This copies the ones not here yet, decrypts each new file in memory with the
# private key and lists the tar (nothing plain is written to disk), and keeps $KeepDays days like the server.
# Restoring: age -d -i <key> <file> | tar -xf -   then   pg_restore -d <db> <db>-<stamp>.dump   (see infra/network/README.md)
param(
    [string]$Server = 'ubuntu@k15e109.p.ssafy.io',
    [string]$SshKey = "$env:USERPROFILE\Downloads\K15E109T.pem",
    [string]$AgeKey = "$env:USERPROFILE\.k15e109-backup\key.txt",
    [string]$Dest = "$env:USERPROFILE\k15e109-backups",
    [int]$KeepDays = 14,
    # Git for Windows' OpenSSH, which accepts the team .pem as it is (Windows' own ssh.exe refuses its file permissions)
    [string]$SshDir = "$env:ProgramFiles\Git\usr\bin"
)
$ErrorActionPreference = 'Stop'
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
New-Item -ItemType Directory -Force $Dest | Out-Null
$logFile = Join-Path $Dest 'pull.log'
function Log($m) { $line = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $m; Write-Output $line; Add-Content -Encoding utf8 $logFile $line }

$ssh = @('-i', $SshKey, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20')
# S15P31E109-405: the 09:30 run on 11-04 failed with ssh exit 255 and the server saw no connection at all; the PC had
# just woken and its network was not up yet. Try up to three times, a minute apart, before giving up.
for ($try = 1; $try -le 3; $try++) {
    $remote = & (Join-Path $SshDir 'ssh.exe') @ssh $Server 'ls /var/backups/k15e109-db-offsite' | Where-Object { $_ -match '^k15e109-db-\d{8}-\d{6}\.tar\.age$' }
    if ($LASTEXITCODE -eq 0) { break }
    if ($try -lt 3) { Log "listing the server failed (ssh exit $LASTEXITCODE), retry $try in 60 s"; Start-Sleep -Seconds 60 }
}
if ($LASTEXITCODE -ne 0) { Log "FAILED listing the server (ssh exit $LASTEXITCODE)"; exit 1 }
$failed = 0; $new = 0
foreach ($name in $remote) {
    $file = Join-Path $Dest $name
    if (Test-Path $file) { continue }
    & (Join-Path $SshDir 'scp.exe') @ssh -q "${Server}:/var/backups/k15e109-db-offsite/$name" "$file.part"
    if ($LASTEXITCODE -ne 0) { Remove-Item -Force -ErrorAction SilentlyContinue "$file.part"; Log "FAILED copy $name"; $failed = 1; continue }
    # decrypt only to NUL or a pipe. The first pass gives age's own exit code (it checks every chunk's authentication tag);
    # in the pipe only tar's code survives, and tar can list the first entries of a stream age cut off.
    cmd.exe /c "age -d -i `"$AgeKey`" -o NUL `"$file.part`" 2>NUL"
    $ageExit = $LASTEXITCODE
    $list = cmd.exe /c "age -d -i `"$AgeKey`" `"$file.part`" | tar -tf - 2>&1"
    if ($ageExit -ne 0 -or $LASTEXITCODE -ne 0 -or -not ($list -match '\.dump$')) { Remove-Item -Force "$file.part"; Log "FAILED check $name"; $failed = 1; continue }
    Move-Item "$file.part" $file
    $new++
    Log ("ok {0} {1:N0} KB, {2} files: {3}" -f $name, ((Get-Item $file).Length / 1KB), @($list).Count, (($list | ForEach-Object { ($_ -split '/')[0] }) -join ' '))
}
Get-ChildItem $Dest -Filter 'k15e109-db-*.tar.age' | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$KeepDays) } | ForEach-Object {
    Remove-Item -Force $_.FullName; Log "removed old $($_.Name)"
}
if ($new -eq 0 -and $failed -eq 0) { Log 'nothing new' }
exit $failed
