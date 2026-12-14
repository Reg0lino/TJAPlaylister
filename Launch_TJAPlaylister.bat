@echo off
setlocal
cd /d "%~dp0"
title TJAPlaylister

REM Remove one-time patch helpers left behind by earlier development bundles.
del /q "%~dp0Apply_TJAPlaylister_Branding.ps1" 2>nul
del /q "%~dp0Apply_TJAPlaylister_Readme_Addendum.ps1" 2>nul
del /q "%~dp0README_Launcher_Addendum.md" 2>nul
del /q "%~dp0patch_tjaplaylister_other_count.py" 2>nul
del /q "%~dp0patch_tjaplaylister_test_expectations.py" 2>nul

REM Check GitHub before launching. Offline or failed checks never block local startup.
if exist "%~dp0Update-TJAPlaylister.ps1" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Update-TJAPlaylister.ps1"
)

REM Create or refresh the Desktop shortcut on every launch. This is safe and idempotent.
if exist "%~dp0Create_Desktop_Shortcut.ps1" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Create_Desktop_Shortcut.ps1"
    if errorlevel 1 echo WARNING: TJAPlaylister could not refresh its Desktop shortcut.
)

REM Create the project virtual environment on first launch.
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Creating TJAPlaylister virtual environment...
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -m venv "%~dp0.venv"
    ) else (
        python -m venv "%~dp0.venv"
    )
    if errorlevel 1 goto :venv_error
)

REM Install dependencies only when requirements.txt has changed.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install_TJAPlaylister_Dependencies.ps1"
if errorlevel 1 goto :dependency_error

"%~dp0.venv\Scripts\python.exe" "%~dp0main.py"
set "APP_EXIT=%ERRORLEVEL%"
if not "%APP_EXIT%"=="0" (
    echo.
    echo TJAPlaylister exited with code %APP_EXIT%.
    pause
)
exit /b %APP_EXIT%

:venv_error
echo.
echo Could not create .venv. Install Python 3.10 or newer and try again.
pause
exit /b 1

:dependency_error
echo.
echo Could not install the required Python packages.
pause
exit /b 1
