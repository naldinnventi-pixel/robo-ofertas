# Instalador de dependências do renderizador local. Não conecta contas nem publica.
param([switch]$InstalarWinGet)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Install-Dependency([string]$Id) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "O WinGet nao esta disponivel. Instale a dependencia pelo site oficial."
    }
    & winget install --id $Id --exact --source winget
    if ($LASTEXITCODE -ne 0) { throw "WinGet nao concluiu $Id. Codigo $LASTEXITCODE." }
    Refresh-Path
}
function Python312 {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.12 --version 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { return $true }
    }
    return $false
}

if (-not (Python312)) {
    if (-not $InstalarWinGet) { throw "Python 3.12 ausente. Rode novamente com -InstalarWinGet ou instale do site oficial." }
    Install-Dependency "Python.Python.3.12"
    if (-not (Python312)) { throw "Reabra o PowerShell para recarregar o PATH e rode este script novamente." }
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or
    -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    if (-not $InstalarWinGet) { throw "FFmpeg completo ausente. Rode novamente com -InstalarWinGet ou instale do site oficial." }
    Install-Dependency "Gyan.FFmpeg"
    if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -or
        -not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
        throw "Reabra o PowerShell e execute este script novamente para recarregar o PATH."
    }
}
$venv = Join-Path $root ".venv-ratec"
& py -3.12 -m venv $venv
if ($LASTEXITCODE -ne 0) { throw "Falha ao criar ambiente virtual." }
$python = Join-Path $venv "Scripts\python.exe"
& $python -m pip install "Pillow>=10,<13" imageio-ffmpeg
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar dependencias Python." }
& $python ratec_local.py --help
if ($LASTEXITCODE -ne 0) { throw "Falha ao verificar o renderizador local." }

Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    Write-Host "Vozes portuguesas encontradas:"
    $synth.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -like "pt-*"
    } | ForEach-Object { Write-Host $_.VoiceInfo.Name }
} finally {
    $synth.Dispose()
}
Write-Host "RATEC local pronto. Consulte RATEC_LOCAL.md. Nenhuma publicacao foi realizada."
