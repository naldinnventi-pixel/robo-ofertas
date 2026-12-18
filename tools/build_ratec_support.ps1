$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root '.venv-ratec\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Crie o ambiente .venv-ratec primeiro.' }
# Dependências apenas no ambiente exclusivo RATEC.
& $python -m pip install 'cryptography' 'pyinstaller'
if ($LASTEXITCODE -ne 0) { throw 'Falha na instalação de dependências.' }
& $python -m unittest discover -s tests -p test_ratec_support.py -v
if ($LASTEXITCODE -ne 0) { throw 'Testes de atendimento falharam; build interrompido.' }
$dist = Join-Path $root 'saida\atendimento'
$work = Join-Path $dist 'build'
$spec = Join-Path $dist 'spec'
New-Item -ItemType Directory -Force $dist,$work,$spec | Out-Null
& $python -m PyInstaller --noconfirm --onefile --windowed --name RATEC-Atendimento-Teste --distpath $dist --workpath $work --specpath $spec ratec_support_desktop.py
if ($LASTEXITCODE -ne 0) { throw 'Falha no empacotamento.' }
$file = Join-Path $dist 'RATEC-Atendimento-Teste.exe'
if (!(Test-Path $file)) { throw 'Executável não encontrado.' }
$qa = Start-Process -FilePath $file -ArgumentList '--self-test' -Wait -PassThru
if ($qa.ExitCode -ne 0) { throw "Teste do executavel falhou: $($qa.ExitCode)" }
Write-Output 'Self-test do EXE: aprovado (Tcl, servidor HTTP, formulario, relatorio, SQLite/Fernet).'
Get-Item $file | Select-Object FullName,Length
Get-FileHash -Algorithm SHA256 $file
