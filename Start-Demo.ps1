$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Set-Location -LiteralPath $PSScriptRoot
$bankPython = $env:BANK_PYTHON
if ($bankPython) {
    if (-not (Test-Path -LiteralPath $bankPython -PathType Leaf)) {
        throw 'BANK_PYTHON에 설치된 Python 실행 파일의 경로를 지정해 주세요.'
    }
    $bankPython = (Resolve-Path -LiteralPath $bankPython).Path
} else {
    $bankPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $bankPython)) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.13을 설치하고 다시 실행해 주세요.' }
    }
}
& $bankPython -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 이상이 필요합니다. 기존 가상환경을 보존하고 BANK_PYTHON에 실행 가능한 Python 경로를 지정해 주세요.' }
& $bankPython -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python 의존성 설치에 실패했습니다.' }
$bankPort = if ($env:PORT) { $env:PORT } else { '4173' }
Write-Host ('온결은행 http://127.0.0.1:{0}/ · 종료 Ctrl+C' -f $bankPort)
& $bankPython -m backend
exit $LASTEXITCODE
