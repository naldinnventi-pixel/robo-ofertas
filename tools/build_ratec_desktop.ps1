# Empacota somente a interface de teste, sem publicar ou alterar PATH global.
param([switch]$SelfTest)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv-ratec\Scripts\python.exe"
$saida = Join-Path $root "saida"
$work = Join-Path $saida "ratec-runtime\build"
if (!(Test-Path $python)) { throw "O ambiente RATEC nao foi instalado." }
New-Item -ItemType Directory -Force -Path $saida,$work | Out-Null
Push-Location $root
try {
    & $python -m PyInstaller --noconfirm --onefile --windowed --name "RATEC-Teste"  --distpath $saida --workpath $work --specpath $work ratec_desktop.py
    if ($LASTEXITCODE -ne 0) { throw "Falha ao empacotar o executavel." }
    $exe = Join-Path $saida "RATEC-Teste.exe"
    if (!(Test-Path $exe)) { throw "Executavel nao encontrado." }
    if ($SelfTest) {
        $process = Start-Process -FilePath $exe -ArgumentList "--self-test" -Wait -PassThru
        if ($process.ExitCode -ne 0) { throw "O teste de ponta a ponta falhou; consulte saida\ratec-desktop-smoke.json." }
    }
    Write-Output $exe
} finally { Pop-Location }
