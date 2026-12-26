@echo off
setlocal DisableDelayedExpansion
set "A=%~dp0example\RPU771.CR2C.JPG"
set "EXE=%~dp0cr2c-lab.exe"
set "T=%TEMP%\cr2c-%RANDOM%-%RANDOM%"
mkdir "%T%" || goto fail
"%EXE%" verify "%A%" || goto fail
"%EXE%" unpack "%A%" "%T%\test.CR2" || goto fail
powershell.exe -NoProfile -Command "if ((Get-FileHash -LiteralPath (Join-Path $env:T 'test.CR2') -Algorithm SHA256).Hash -ne 'ec069b178b9383d80c72f8cdc1b79bd54ca451e7c20793b109d8ad73bef6bdf6') { exit 1 }" || goto fail
"%EXE%" pack "%T%\test.CR2" "%T%\repack.CR2C.JPG" || goto fail
"%EXE%" unpack "%T%\repack.CR2C.JPG" "%T%\restored.CR2" || goto fail
fc.exe /b "%T%\test.CR2" "%T%\restored.CR2" >nul || goto fail
"%EXE%" pack-nn "%T%\test.CR2" "%T%\nn.CR2C.JPG" || goto fail
"%EXE%" unpack "%T%\nn.CR2C.JPG" "%T%\restored-nn.CR2" || goto fail
fc.exe /b "%T%\test.CR2" "%T%\restored-nn.CR2" >nul || goto fail
echo PASS - sample hash verified. Both rANS and NN + rANS restored identical bytes.
del "%T%\restored-nn.CR2" "%T%\nn.CR2C.JPG"
del "%T%\restored.CR2" "%T%\repack.CR2C.JPG" "%T%\test.CR2"
rmdir "%T%"
pause
exit /b 0
:fail
echo FAILED - keep your originals. Test location: "%T%"
pause
exit /b 1
