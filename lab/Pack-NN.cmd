@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" (
  echo Drag one or more Canon EOS CR2 originals onto this file.
  pause
  exit /b 2
)
set "failed=0"
:next
echo Processing "%~nx1"
"%~dp0cr2c-lab.exe" pack-nn "%~f1"
if errorlevel 1 set "failed=1"
shift
if not "%~1"=="" goto next
if "%failed%"=="1" echo One or more operations failed. Keep all originals.
if "%failed%"=="0" echo Finished. Keep your originals and backups.
pause
exit /b %failed%
