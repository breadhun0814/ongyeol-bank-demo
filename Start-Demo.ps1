$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Set-Location -LiteralPath $PSScriptRoot
$bankPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $bankPython)) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.13을 설치하고 다시 실행해 주세요.' }
}
& $bankPython -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python 의존성 설치에 실패했습니다.' }
$bankPort = if ($env:PORT) { $env:PORT } else { '4173' }
Write-Host ('온결은행 http://127.0.0.1:{0}/ · 종료 Ctrl+C' -f $bankPort)
& $bankPython -m backend
exit $LASTEXITCODE
