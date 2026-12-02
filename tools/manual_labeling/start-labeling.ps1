$ErrorActionPreference = 'Stop'
$bootstrap = Join-Path $PSScriptRoot 'bootstrap.py'
if (Get-Command python -ErrorAction SilentlyContinue) {
    & python $bootstrap
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 $bootstrap
} else {
    throw 'Python 3.12+ is required. Install Python and start labeling again.'
}
if ($LASTEXITCODE -ne 0) { throw 'Labeling startup failed. See the message above.' }
