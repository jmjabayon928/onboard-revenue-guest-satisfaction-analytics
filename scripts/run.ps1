$ErrorActionPreference = 'Stop'
if (Test-Path variable:PSNativeCommandUseErrorActionPreference) {
    $PSNativeCommandUseErrorActionPreference = $false
}
$code = 1
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $uv = (Get-Command uv -CommandType Application -ErrorAction Stop).Source
    & $uv run --frozen python -m scripts.cli @args
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
