# Builds dist\StickyNotes-windows.zip (one-folder app: StickyNotes.exe + _internal).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path .venv)) { py -3 -m venv .venv }
.\.venv\Scripts\python -m pip install --quiet -r requirements.txt pyinstaller
.\.venv\Scripts\python -m PyInstaller --noconfirm --clean StickyNotes.spec

Compress-Archive -Path dist\StickyNotes -DestinationPath dist\StickyNotes-windows.zip -Force
Write-Host "Done: dist\StickyNotes\StickyNotes.exe and dist\StickyNotes-windows.zip"
