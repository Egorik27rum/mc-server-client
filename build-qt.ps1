param([string]$DistPath = 'dist')

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (!(Test-Path '.venv-qt/Scripts/python.exe')) {
        python -m venv .venv-qt
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed' }
    }

    $buildPython = '.venv-qt/Scripts/python.exe'
    & $buildPython -m pip install -r requirements-qt.txt 'PyInstaller==6.22.3'
    if ($LASTEXITCODE -ne 0) { throw 'Qt build dependencies could not be installed' }

    & $buildPython -m PyInstaller --noconfirm --onefile --windowed --distpath $DistPath --name MinecraftServerClientQt --icon 'mc_client/assets/app.ico' --add-data 'mc_client/assets:mc_client/assets' client_qt.py
    if ($LASTEXITCODE -ne 0) { throw 'Qt executable build failed' }
} finally {
    Pop-Location
}
