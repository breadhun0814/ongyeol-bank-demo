param([switch]$DownloadModels)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Set-Location -LiteralPath $PSScriptRoot
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw 'Ollama를 설치하고 앱을 실행한 뒤 다시 시작해 주세요. https://ollama.com/download/windows'
}
$env:BANK_AI_MODE = 'local'
if (-not $env:BANK_CHAT_MODEL) { $env:BANK_CHAT_MODEL = 'qwen3:4b' }
if (-not $env:BANK_EMBED_MODEL) { $env:BANK_EMBED_MODEL = 'qwen3-embedding:0.6b' }
if ($env:BANK_CHAT_MODEL -match 'cloud' -or $env:BANK_EMBED_MODEL -match 'cloud') {
    throw '이 실행기는 로컬 모델만 지원합니다.'
}
if ($DownloadModels) {
    $env:OLLAMA_HOST = '127.0.0.1:11434'
    ollama pull $env:BANK_CHAT_MODEL
    if ($LASTEXITCODE -ne 0) { throw '로컬 채팅 모델 다운로드에 실패했습니다.' }
    ollama pull $env:BANK_EMBED_MODEL
    if ($LASTEXITCODE -ne 0) { throw '로컬 임베딩 모델 다운로드에 실패했습니다.' }
}
& (Join-Path $PSScriptRoot 'Start-Demo.ps1')
exit $LASTEXITCODE
