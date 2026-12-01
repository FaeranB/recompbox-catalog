@echo off
rem RecompBox: build a psxrecomp game from the player's disc and BIOS without its setup wizard, then point the game at them.
rem   %1 disc copy in the install (disc\...; an .m3u lists the discs of a multi-disc game, disc 1 first)
rem   %2 BIOS in the install (bios\<STEM>.BIN), empty for a game that runs on the OpenBIOS it ships with
rem   %3 compiler pack   %4 generated marker file   %5 game exe name   %6 build folder
rem Exit 10: the port doesn't know this dump of the game (a different version of the disc).
rem File names often hold brackets, so nothing that expands one sits inside a bracketed block.
rem The pack's env.bat has Unix line endings, which cmd misreads, so its settings are made here.
setlocal
set "PACK_ROOT=%~3"
set "PATH=%PACK_ROOT%\bin;%PACK_ROOT%\python;%PATH%"
set "CC=%PACK_ROOT%\bin\clang.exe"
set "CXX=%PACK_ROOT%\bin\clang++.exe"
set "AR=%PACK_ROOT%\bin\llvm-ar.exe"
set "RANLIB=%PACK_ROOT%\bin\llvm-ranlib.exe"
set "RETCOMM_TOOLCHAIN_DIR=%PACK_ROOT%"
set "RETCOMM_PYTHON=%PACK_ROOT%\python\python.exe"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
if exist "%PACK_ROOT%\deps\include\zlib.h" set "ZLIB_ROOT=%PACK_ROOT%\deps"
if exist "%PACK_ROOT%\deps\lib\cmake\SDL3\SDL3Config.cmake" set "SDL3_DIR=%PACK_ROOT%\deps\lib\cmake\SDL3"
if exist "%PACK_ROOT%\deps\lib\cmake\SDL3\SDL3-config.cmake" set "SDL3_DIR=%PACK_ROOT%\deps\lib\cmake\SDL3"
cd /d "%~dp0"
set "BOOT=%~1"
set "DISCS="
set "COUNT=0"
if /i not "%~x1"==".m3u" goto :discs_ready
set "BOOT="
for /f "usebackq eol=# delims=" %%L in ("%~1") do call :add_disc "%~dp1%%L"
if not defined BOOT exit /b 11
rem The game swaps discs from game.toml's list, so it has to name these copies.
if %COUNT% GTR 1 "%RETCOMM_PYTHON%" psxrecomp\tools\new_project_layout\update_disc_set.py --game-toml "%~dp0game.toml" %DISCS% || exit /b 14
:discs_ready
rem A CHD turned into BIN/CUE comes out as one file; older ports check the data track's file alone, as Redump has it.
if /i "%~x1"==".cue" if exist "%~dp0recompbox-split-cue.py" "%RETCOMM_PYTHON%" -I "%~dp0recompbox-split-cue.py" "%~1" || exit /b 15
set "BIOS_ARGS="
if not "%~2"=="" set BIOS_ARGS=--bios "%~2" --bios-stem "%~n2"
"%RETCOMM_PYTHON%" psxrecomp\psxrecomp_cli.py generate --project-root "%~dp0." --config game.toml --disc "%BOOT%" %BIOS_ARGS% --gen-marker "%~4" --json-progress
if errorlevel 3 if not errorlevel 4 exit /b 10
if errorlevel 1 exit /b 11
"%RETCOMM_PYTHON%" psxrecomp\psxrecomp_cli.py rebuild --project-root "%~dp0." --config game.toml --build-dir "%~dp0%~6" --target psx-runtime --exe-basename "%~5" --no-pgo --prune-after build-intermediates || exit /b 12
if not exist "%~dp0%~6\%~5.exe" exit /b 13
rem The game reads its disc and BIOS from files beside it; paths relative to the game folder survive the install being moved.
rem disc.cfg takes one disc per line, disc 1 first; the game mounts the first.
if /i not "%~x1"==".m3u" goto :one_disc
> "%~dp0%~6\disc.cfg" (for /f "usebackq eol=# delims=" %%L in ("%~1") do echo ../disc/%%L)
goto :disc_written
:one_disc
> "%~dp0%~6\disc.cfg" echo ../disc/%~nx1
:disc_written
for %%B in ("%BOOT%") do set "DISC_REL=../disc/%%~nxB"
set "BIOS_REL="
if not "%~2"=="" set "BIOS_REL=../bios/%~nx2"
rem An empty bios.cfg and no [bios] path leave the game on OpenBIOS.
if defined BIOS_REL goto :retail_bios
type nul > "%~dp0%~6\bios.cfg"
> "%~dp0%~6\settings.toml" (
  echo [disc]
  echo path = "%DISC_REL%"
  echo.
  echo [launcher]
  echo skip_launcher = true
)
exit /b 0
:retail_bios
> "%~dp0%~6\bios.cfg" echo %BIOS_REL%
> "%~dp0%~6\settings.toml" (
  echo [bios]
  echo path = "%BIOS_REL%"
  echo.
  echo [disc]
  echo path = "%DISC_REL%"
  echo.
  echo [launcher]
  echo skip_launcher = true
)
exit /b 0

:add_disc
if not defined BOOT set "BOOT=%~1"
set DISCS=%DISCS% "%~1"
set /a COUNT+=1
exit /b 0
