@echo off
setlocal DisableDelayedExpansion
set "app=%~dp0..\build\Rawfold010b17Release\dist\Rawfold\Rawfold.exe"
if not exist "%app%" set "app=%~dp0..\build\Rawfold010b17\dist\Rawfold\Rawfold.exe"
if exist "%app%" (
  start "" /wait "%app%" %*
  exit /b
)
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" "%~dp0studio.py" %*
) else (
  py -3 "%~dp0studio.py" %*
)
if errorlevel 1 pause
