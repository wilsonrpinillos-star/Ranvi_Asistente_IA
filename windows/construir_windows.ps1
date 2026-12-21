# Construye Ranvi para Windows: dist\Ranvi\Ranvi.exe (carpeta autónoma, no necesita Python en el equipo de quien lo instala).
# Uso (PowerShell, desde la carpeta del proyecto):   .\windows\construir_windows.ps1
# Requisitos en el equipo que construye: Python 3.9+ (py), conexión para instalar las dependencias. Opcional: Inno Setup para el instalador.
$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
Set-Location $Raiz

Write-Host "0/4 Pruebas del motor"
py -m unittest discover -s tests -p "test_*.py" 2>&1 | Select-Object -Last 5
if ($LASTEXITCODE -ne 0) { throw "Hay pruebas que fallan: no se construye nada." }

Write-Host "1/4 Dependencias"
py -m pip install --quiet -r windows\requirements.txt pyinstaller

Write-Host "2/4 Empaquetando"
$build = Get-Date -Format "yyyyMMdd.HHmm"
$env:RANVI_BUILD = $build
py -m PyInstaller --noconfirm --clean --windowed --name Ranvi `
    --add-data "engine;engine" `
    --hidden-import win32com.client --hidden-import pythoncom --hidden-import pystray._win32 `
    windows\ranvi_windows.py

Write-Host "3/4 Copia comprimida"
New-Item -ItemType Directory -Force dist | Out-Null
Compress-Archive -Force -Path "dist\Ranvi\*" -DestinationPath "dist\Ranvi_Asistente_IA_Windows.zip"

Write-Host "4/4 Instalador (opcional)"
$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if ($iscc) { & $iscc.Source windows\instalador.iss } else { Write-Host "   (sin Inno Setup: se omite; el .zip ya se puede compartir)" }

Write-Host "Listo: dist\Ranvi\Ranvi.exe  ·  dist\Ranvi_Asistente_IA_Windows.zip"
