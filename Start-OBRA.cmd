@echo off
setlocal
where pwsh.exe >nul 2>&1
if errorlevel 1 (
  echo PowerShell 7 is required. Install it, then run Start-OBRA.cmd again.
  pause
  exit /b 1
)
pwsh.exe -NoProfile -File "%~dp0scripts\start-local.ps1" %*
set "obraExit=%errorlevel%"
if not "%obraExit%"=="0" pause
exit /b %obraExit%
