@echo off
setlocal
pushd "%~dp0" || exit /b 1
where pyw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pyw.exe -3 "%CD%\find_large_folders.py"
    goto done
)
where pythonw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pythonw.exe "%CD%\find_large_folders.py"
    goto done
)
echo Open DiskSpaceScanner.exe in the parent folder, or install Python 3.11 or newer with Tk.
pause
:done
popd
