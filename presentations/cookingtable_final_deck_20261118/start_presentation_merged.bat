@echo off
rem Cooking Table final deck launcher: phone mirroring (scrcpy) + deck in Chrome.
rem 1) Connect the phone by USB (USB debugging on)  2) double-click this file  3) press F in the deck
start "" "%LOCALAPPDATA%\Microsoft\WinGet\Packages\Genymobile.scrcpy_Microsoft.Winget.Source_8wekyb3d8bbwe\scrcpy-win64-v5.0.1\scrcpy.exe" --window-title=CTMIRROR --window-borderless --no-audio --stay-awake
timeout /t 3 /nobreak >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --user-data-dir="%TEMP%\cookingtable_deck_profile" --no-first-run --no-default-browser-check --auto-select-desktop-capture-source=CTMIRROR "file:///%~dp0index_merged.html?mirror=1"
