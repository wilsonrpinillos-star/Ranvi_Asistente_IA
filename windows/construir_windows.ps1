# Construye Ranvi para Windows: el instalador dist\Ranvi_Asistente_IA-<versión>-windows-setup.exe (el que se reparte)
# y la carpeta autónoma dist\Ranvi\Ranvi.exe (no necesita Python en el equipo de quien lo instala).
# Uso (PowerShell, desde la carpeta del proyecto):   .\windows\construir_windows.ps1
# Requisitos en el equipo que construye: Python 3.9+ (py), conexión para instalar las dependencias e Inno Setup 6
# (https://jrsoftware.org/isdl.php, o:  winget install JRSoftware.InnoSetup).  RANVI_SIN_PRUEBAS=1 omite las pruebas.
$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
Set-Location $Raiz
$Version = (Get-Content VERSION -Raw).Trim()

if (-not $env:RANVI_SIN_PRUEBAS) {
    Write-Host "0/5 Pruebas del motor"
    py -m unittest discover -s tests -p "test_*.py"
    if ($LASTEXITCODE -ne 0) { throw "Hay pruebas que fallan: no se construye nada." }
}

Write-Host "1/5 Dependencias"
py -m pip install --quiet -r windows\requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "No se pudieron instalar las dependencias." }

Write-Host "2/5 Icono"
py windows\generar_icono.py
if ($LASTEXITCODE -ne 0) { throw "No se pudo generar el icono." }

Write-Host "3/5 Empaquetando"
$env:RANVI_BUILD = Get-Date -Format "yyyyMMdd.HHmm"
py -m PyInstaller --noconfirm --clean --windowed --name Ranvi --icon windows\ranvi.ico `
    --add-data "engine;engine" `
    --hidden-import win32com.client --hidden-import pythoncom --hidden-import pystray._win32 `
    windows\ranvi_windows.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló." }

Write-Host "4/5 Copia portátil (.zip)"
New-Item -ItemType Directory -Force dist | Out-Null
Compress-Archive -Force -Path "dist\Ranvi\*" -DestinationPath "dist\Ranvi_Asistente_IA-$Version-windows-portatil.zip"

Write-Host "5/5 Instalador"
$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if (-not $iscc) { $iscc = Get-Item "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 }
if (-not $iscc) { throw "Falta Inno Setup 6 (winget install JRSoftware.InnoSetup). Sin él solo queda la copia portátil." }
$exe = if ($iscc.Source) { $iscc.Source } else { $iscc.FullName }
& $exe "/DVersion=$Version" windows\instalador.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falló." }

Write-Host "Listo: dist\Ranvi_Asistente_IA-$Version-windows-setup.exe"
