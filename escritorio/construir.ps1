<#
.SYNOPSIS
  Genera escritorio\dist\GaleronEnVivo.exe (un solo archivo, sin consola).

.DESCRIPTION
  Uso, desde la raíz del repositorio:   .\escritorio\construir.ps1
  Requisitos: Windows 10/11 con Python 3.11+ en el PATH.

  Se usa un entorno virtual PROPIO (.venv-build) con solo pywebview y
  PyInstaller: así el .exe no arrastra FastAPI, pytest ni nada del servidor,
  y pesa lo mínimo.
#>
$ErrorActionPreference = 'Stop'          # cualquier error detiene el script
Set-Location -Path $PSScriptRoot         # trabaja siempre dentro de escritorio\

$venv = Join-Path $PSScriptRoot '.venv-build'
$python = Join-Path $venv 'Scripts\python.exe'

Write-Host '==> 1/3 Entorno de compilación'
if (-not (Test-Path $python)) { python -m venv $venv }
& $python -m pip install --quiet --upgrade pip
& $python -m pip install --quiet -r requirements.txt

Write-Host '==> 2/3 Ícono'
# Ícono simple generado aquí (círculo rojo "EN VIVO" sobre fondo oscuro) para no
# versionar binarios. Para usar uno propio, basta con dejar un icono.ico en esta carpeta.
$icono = Join-Path $PSScriptRoot 'icono.ico'
if (-not (Test-Path $icono)) {
    Add-Type -AssemblyName System.Drawing
    $bmp = New-Object System.Drawing.Bitmap 64, 64
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $g.Clear([System.Drawing.Color]::FromArgb(14, 17, 22))
    $g.FillEllipse((New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(229, 72, 77))), 14, 14, 36, 36)
    $archivo = [System.IO.File]::Create($icono)
    [System.Drawing.Icon]::FromHandle($bmp.GetHicon()).Save($archivo)
    $archivo.Close(); $g.Dispose(); $bmp.Dispose()
}

Write-Host '==> 3/3 PyInstaller'
& $python -m PyInstaller galeron_escritorio.py `
    --name GaleronEnVivo `
    --onefile `
    --windowed `
    --icon $icono `
    --version-file version.txt `
    --clean --noconfirm
# --onefile: un único .exe fácil de copiar · --windowed: sin ventana de consola negra

$exe = Join-Path $PSScriptRoot 'dist\GaleronEnVivo.exe'
$mb = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "Listo: $exe ($mb MB)"
