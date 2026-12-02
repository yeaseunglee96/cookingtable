param([string]$Prefix = "s15p31e109-yte2e", [int]$Rounds = 58)
# Prints each new line of the pod's timings.tsv on the network volume; stops after self_stop. Keys come from the user env, never printed.
$env:AWS_ACCESS_KEY_ID = [Environment]::GetEnvironmentVariable('RUNPOD_S3_ACCESS_KEY', 'User')
$env:AWS_SECRET_ACCESS_KEY = [Environment]::GetEnvironmentVariable('RUNPOD_S3_SECRET_KEY', 'User')
$e = 'https://s3api-eu-ro-1.runpod.io/'
$seen = 0
for ($i = 0; $i -lt $Rounds; $i++) {
    $t = aws s3 cp "s3://f1fzlowvs2/$Prefix/logs/timings.tsv" - --region eu-ro-1 --endpoint-url $e 2>$null
    if ($t) {
        $lines = @($t | Where-Object { $_ })
        for ($k = $seen; $k -lt $lines.Count; $k++) { Write-Output $lines[$k] }
        $seen = $lines.Count
        if (($lines -join ' ') -match 'self_stop') { break }
    }
    Start-Sleep 30
}
