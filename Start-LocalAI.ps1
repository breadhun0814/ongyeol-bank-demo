param([switch]$DownloadModels)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Set-Location -LiteralPath $PSScriptRoot
$env:BANK_AI_MODE = 'local'
if (-not $env:BANK_CHAT_MODEL) { $env:BANK_CHAT_MODEL = 'qwen3:4b' }
if (-not $env:BANK_EMBED_MODEL) { $env:BANK_EMBED_MODEL = 'qwen3-embedding:0.6b' }
if ($env:BANK_CHAT_MODEL -match 'cloud' -or $env:BANK_EMBED_MODEL -match 'cloud') {
    throw '이 실행기는 로컬 모델만 지원합니다.'
}
if ($DownloadModels) {
    $bankOllama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
    if (-not $bankOllama) {
        $bankOllama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
        if (-not (Test-Path -LiteralPath $bankOllama -PathType Leaf)) {
            throw '모델을 받으려면 Ollama를 설치해 주세요. 기존 로컬 서비스 사용에는 이 다운로드 옵션이 필요하지 않습니다.'
        }
    }
    $env:OLLAMA_HOST = '127.0.0.1:11434'
    & $bankOllama pull $env:BANK_CHAT_MODEL
    if ($LASTEXITCODE -ne 0) { throw '로컬 채팅 모델 다운로드에 실패했습니다.' }
    & $bankOllama pull $env:BANK_EMBED_MODEL
    if ($LASTEXITCODE -ne 0) { throw '로컬 임베딩 모델 다운로드에 실패했습니다.' }
}
& (Join-Path $PSScriptRoot 'Start-Demo.ps1')
exit $LASTEXITCODE
