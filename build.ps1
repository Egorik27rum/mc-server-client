$ErrorActionPreference = 'Stop'
$previousTcl = $env:TCL_LIBRARY
$previousTk = $env:TK_LIBRARY
Push-Location $PSScriptRoot
try {
    if (!(Test-Path '.venv/Scripts/python.exe')) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed' }
    }

    $buildPython = '.venv/Scripts/python.exe'
    $tkInfo = & $buildPython -c 'import sys, _tkinter; print(sys.base_prefix); print(_tkinter.TCL_VERSION); print(_tkinter.TK_VERSION)'
    if ($LASTEXITCODE -ne 0) { throw 'Install Python with Tcl/Tk support' }

    # Some Windows virtual environments do not discover Tcl/Tk from base Python.
    $tclRoot = Join-Path $tkInfo[0] 'tcl'
    $tclLibrary = Join-Path $tclRoot ("tcl" + $tkInfo[1])
    $tkLibrary = Join-Path $tclRoot ("tk" + $tkInfo[2])
    if (!$env:TCL_LIBRARY -and (Test-Path $tclLibrary)) { $env:TCL_LIBRARY = $tclLibrary }
    if (!$env:TK_LIBRARY -and (Test-Path $tkLibrary)) { $env:TK_LIBRARY = $tkLibrary }
    & $buildPython -c 'import tkinter; tkinter.Tcl()'
    if ($LASTEXITCODE -ne 0) { throw 'Tcl initialization failed' }

    & $buildPython -m pip install 'PyInstaller==6.22.3'
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller installation failed' }

    & $buildPython -m PyInstaller --clean --noconfirm --onefile --windowed --name MinecraftServerClient client.py
    if ($LASTEXITCODE -ne 0) { throw 'Executable build failed' }
} finally {
    $env:TCL_LIBRARY = $previousTcl
    $env:TK_LIBRARY = $previousTk
    Pop-Location
}
