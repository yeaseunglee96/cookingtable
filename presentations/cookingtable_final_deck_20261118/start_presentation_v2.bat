@echo off
rem ============================================================
rem  Cooking Table final deck (index_merged_v2.html) launcher - no OBS
rem   - phone frames on demo slides : scrcpy window "CTMIRROR" (USB phone mirroring, with sound)
rem   - external call slide / V key : Discord window (with sound)
rem  Before running: phone on USB (USB debugging allowed), Discord open on this PC.
rem  Guide: 발표_실행_안내.md (same folder)
rem ============================================================
chcp 65001 >nul
setlocal

rem --- find scrcpy (PATH first, then the winget install folder) ---
set "SCRCPY="
for /f "delims=" %%i in ('where scrcpy 2^>nul') do if not defined SCRCPY set "SCRCPY=%%i"
if not defined SCRCPY for /d %%d in ("%LOCALAPPDATA%\Microsoft\WinGet\Packages\Genymobile.scrcpy*") do for /d %%e in ("%%d\scrcpy-win64-*") do set "SCRCPY=%%e\scrcpy.exe"
if not defined SCRCPY (
  echo [!] scrcpy is not installed. Run:  winget install Genymobile.scrcpy
  pause
  exit /b 1
)

rem --- find Chrome ---
set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" (
  echo [!] Chrome not found. Install Google Chrome first.
  pause
  exit /b 1
)

rem --- close an old mirror window so the picker shows only one CTMIRROR ---
taskkill /im scrcpy.exe /f >nul 2>&1

rem --- phone mirroring WITH sound (never add --no-audio) ---
start "" "%SCRCPY%" --window-title=CTMIRROR --stay-awake --max-size=1440 --max-fps=30
timeout /t 3 /nobreak >nul

rem --- deck in its own Chrome profile; no auto-select because there are two sources ---
start "" "%CHROME%" --user-data-dir="%TEMP%\cookingtable_deck_profile" --no-first-run --no-default-browser-check --hide-crash-restore-bubble "file:///%~dp0index_merged_v2.html?mirror=discord"
endlocal
